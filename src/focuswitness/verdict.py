"""Pure replay decisions and certification of independently executed test receipts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from focuswitness.contracts import (
    ActionPlan,
    CaseSpec,
    ConfirmedIntent,
    ExecutionTrace,
    ExpectedBehavior,
    ReplayResult,
    Slug,
    TestCheck,
    Uuid4Str,
    VerificationBinding,
    VerificationResult,
    canonical_json_bytes,
    detached_checks_agree,
    replay_matches_expectation,
    sha256_canonical,
    validate_action_plan,
    validate_model_json,
)
from focuswitness.errors import ContractValidationError
from focuswitness.replay import BuildReplay

Disposition = Literal[
    "FAILED",
    "CANCELLED",
    "NEEDS_CLARIFICATION",
    "INCONCLUSIVE",
    "NO_MISMATCH",
    "eligible_single",
    "eligible_pair",
]


@dataclass(frozen=True, slots=True)
class Preclassification:
    """Internal replay decision. A reached discrepancy still needs detached checks."""

    binding: VerificationBinding
    expected: ExpectedBehavior
    candidate: ReplayResult | None
    reference_requested: bool
    reference: ReplayResult | None
    disposition: Disposition
    reason: Slug


def _bound_replay(
    replay: BuildReplay | None, binding: VerificationBinding, build_hash: str | None
) -> BuildReplay | None:
    if replay is None:
        return None
    result = validate_model_json(ReplayResult, canonical_json_bytes(replay.result))
    trace = (
        validate_model_json(ExecutionTrace, canonical_json_bytes(replay.trace))
        if replay.trace is not None
        else None
    )
    if (
        result.binding != binding
        or result.build_hash != build_hash
        or (
            trace is not None
            and (
                trace.run_id != binding.run_id
                or trace.build_hash != build_hash
                or trace.context_id != result.trace_id
            )
        )
    ):
        raise ContractValidationError(
            "Replay evidence is outside the run, intent, plan or authorized build", stage="validate"
        )
    return replace(replay, result=result, trace=trace)


def _proved_lifecycle(replay: BuildReplay, plan: ActionPlan, expected: ExpectedBehavior) -> bool:
    result, trace = replay.result, replay.trace
    if trace is None or not trace.complete or trace.faults or replay.failure is not None:
        return False
    # The worker records navigation in the dismiss stage too. The actual dismissal
    # is the event carrying the frozen dismissal key.
    activations = [event for event in trace.events if event.stage == "activate"]
    openings = [event for event in trace.events if event.stage == "open"]
    dismissals = [
        event for event in trace.events if event.stage == "dismiss" and event.key == plan.dismiss
    ]
    if len(activations) != 1 or len(openings) != 1 or len(dismissals) != 1:
        return False
    activation, opened, dismissal = activations[0], openings[0], dismissals[0]
    initial, final = trace.events[0], trace.events[-1]
    binding = opened.subject_binding
    alternate = result.status == "PASS" and result.expected != plan.trigger
    return (
        not any(event.code is not None for event in trace.events)
        and initial.visible_dialog is None
        and activation.visible_dialog is None
        and activation.key == plan.activate
        and activation.active == plan.trigger
        and activation.invoker_connected is True
        and opened.visible_dialog == dismissal.visible_dialog == plan.dialog_name
        and opened.inside
        and dismissal.inside
        and binding is not None
        and binding.kind == plan.subject_proof
        and binding.subject == expected.subject.name
        and dismissal.subject_binding == binding
        and (plan.dismiss_target is None or dismissal.active == plan.dismiss_target)
        and final.active == result.actual
        and (final.invoker_connected is True or (alternate and final.invoker_connected is False))
        and result.reason
        == (
            "wrong-focus"
            if result.status == "FOCUS_MISMATCH"
            else "alternative-restored"
            if alternate
            else "focus-restored"
        )
    )


def _unproved_reason(
    replay: BuildReplay, plan: ActionPlan, expected: ExpectedBehavior
) -> Slug | None:
    result = replay.result
    if not replay_matches_expectation(result, expected):
        if (
            result.status == "FOCUS_MISMATCH"
            and expected.reported_wrong is not None
            and result.actual != expected.reported_wrong
        ):
            return "different-mismatch"
        return "invalid-output"
    if not _proved_lifecycle(replay, plan, expected):
        return "invalid-output"
    return None


def _decide(
    expected: ExpectedBehavior,
    plan: ActionPlan,
    candidate: BuildReplay | None,
    reference_requested: bool,
    reference: BuildReplay | None,
) -> tuple[Disposition, Slug]:
    if any(
        item is not None
        and item.result.status == "ERROR"
        and item.result.reason == "user-cancelled"
        for item in (candidate, reference)
    ):
        return "CANCELLED", "user-cancelled"
    if candidate is None:
        return "FAILED", "candidate-unavailable"
    result = candidate.result
    if result.status == "AMBIGUOUS":
        return "NEEDS_CLARIFICATION", "ambiguous-subject"
    if result.status == "REMOVED" and expected.alternative is None:
        return "NEEDS_CLARIFICATION", "opener-removed"

    deferred: Slug | None = None
    if result.status == "REMOVED":
        deferred = "unsupported-target"
    elif (
        result.status == "ERROR"
        and result.stage == "final"
        and (
            result.reason == "different-mismatch"
            or (result.stable and result.reason == "identity-unstable")
            or (
                expected.alternative is not None
                and result.reason in ("ambiguous-subject", "target-missing", "unsupported-target")
            )
        )
    ):
        deferred = result.reason
    elif result.status in ("UNREACHED", "ERROR"):
        return "INCONCLUSIVE", result.reason
    elif reason := _unproved_reason(candidate, plan, expected):
        if reason != "different-mismatch":
            return "INCONCLUSIVE", reason
        deferred = reason

    if reference_requested and (
        reference is None
        or reference.result.status not in ("PASS", "FOCUS_MISMATCH")
        or _unproved_reason(reference, plan, expected)
    ):
        return "INCONCLUSIVE", "reference-invalid"
    if deferred is not None:
        return "INCONCLUSIVE", deferred
    if not reference_requested:
        if result.status == "PASS":
            return "NO_MISMATCH", "candidate-pass"
        return "eligible_single", "reference-absent"
    assert reference is not None

    if result.status == "PASS":
        if reference.result.status == "PASS":
            return "NO_MISMATCH", "both-pass"
        return "INCONCLUSIVE", "control-mismatch"
    if reference.result.status == "FOCUS_MISMATCH":
        return "INCONCLUSIVE", "shared-mismatch"
    if result.build_hash == reference.result.build_hash:
        return "INCONCLUSIVE", "reference-invalid"
    return "eligible_pair", "candidate-only-failure"


def preclassify(
    intent: ConfirmedIntent,
    candidate: BuildReplay | None,
    reference_requested: bool,
    reference: BuildReplay | None,
    *,
    run_id: Uuid4Str,
    plan: ActionPlan,
    case: CaseSpec,
) -> Preclassification:
    """Bind independent replay to the trusted run and apply the ordered decision table."""
    intent = validate_model_json(ConfirmedIntent, canonical_json_bytes(intent))
    plan = validate_model_json(ActionPlan, canonical_json_bytes(plan))
    validate_action_plan(plan, intent)
    approved = {case.candidate.id}
    if case.reference is not None:
        approved.add(case.reference.id)
    if (
        type(reference_requested) is not bool
        or case.case_id != intent.case_id
        or approved != set(intent.approved_build_ids)
        or (not reference_requested and (reference is not None or case.reference is not None))
    ):
        raise ContractValidationError(
            "Replay request differs from the authorized case", stage="validate"
        )
    binding = VerificationBinding(
        run_id=run_id, intent_hash=intent.intent_hash, plan_hash=sha256_canonical(plan)
    )
    candidate = _bound_replay(candidate, binding, case.candidate.tree_hash)
    reference = _bound_replay(
        reference, binding, case.reference.tree_hash if case.reference else None
    )
    cand = candidate.result if candidate else None
    ref = reference.result if reference else None
    if cand and ref and cand.trace_id is not None and cand.trace_id == ref.trace_id:
        raise ContractValidationError(
            "Candidate and reference must use independent contexts", stage="validate"
        )
    disposition, reason = _decide(intent.expected, plan, candidate, reference_requested, reference)
    return Preclassification(
        binding, intent.expected, cand, reference_requested, ref, disposition, reason
    )


def finalize(pre: Preclassification, checks: Sequence[TestCheck]) -> VerificationResult | None:
    """Finalize a public product verdict. Operational stops have no product verdict."""
    if pre.disposition in ("CANCELLED", "FAILED"):
        return None

    recorded: tuple[TestCheck, ...] = ()
    if pre.disposition in ("eligible_pair", "eligible_single"):
        try:
            recorded = tuple(
                validate_model_json(TestCheck, canonical_json_bytes(check)) for check in checks
            )
        except ContractValidationError:
            # Contradictory wire records cannot be carried as validated TestCheck receipts.
            pass
        if pre.candidate is None or not detached_checks_agree(
            pre.binding, pre.candidate, pre.reference, recorded
        ):
            verdict, reason = "INCONCLUSIVE", "export-disagreement"
        elif pre.disposition == "eligible_pair":
            verdict, reason = "WITNESSED", "candidate-only-failure"
        else:
            verdict, reason = "OBSERVED_MISMATCH", "reference-absent"
    else:
        verdict, reason = pre.disposition, pre.reason

    return VerificationResult(
        run_id=pre.binding.run_id,
        intent_hash=pre.binding.intent_hash,
        plan_hash=pre.binding.plan_hash,
        expected_behavior=pre.expected,
        candidate=pre.candidate,
        reference=pre.reference,
        reference_requested=pre.reference_requested,
        checks=recorded,
        verdict=verdict,
        reason=reason,
    )
