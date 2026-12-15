"""Independent, provider-free replay against authorized static build snapshots."""

from __future__ import annotations

import threading
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, cast

from focuswitness.browser import BrowserWorkerClient, ReplayedResponse
from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    ActionPlan,
    BrowserObservation,
    CaseSpec,
    ConfirmedIntent,
    ExecutionTrace,
    KeyboardAction,
    ReplayResult,
    ReplayStatus,
    Sha256Hex,
    TraceStage,
    Uuid4Str,
    VerificationBinding,
    canonical_json_bytes,
    sha256_canonical,
    validate_action_plan,
    validate_model_json,
)
from focuswitness.errors import (
    BrowserBoundaryError,
    ContractValidationError,
    Failure,
    FocusWitnessError,
    PolicyViolationError,
)
from focuswitness.fixtures import BuildSnapshot
from focuswitness.keyboard import SettleSample, validate_prefix_actions
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry


@dataclass(frozen=True, slots=True)
class ValidatedReplay:
    """Portable plan and frozen intent. No observation pages or browser handles."""

    plan: ActionPlan
    intent: ConfirmedIntent


@dataclass(frozen=True, slots=True)
class BuildReplay:
    """One independent build outcome and its available browser evidence."""

    result: ReplayResult
    trace: ExecutionTrace | None = None
    samples: tuple[SettleSample, ...] = ()
    physical_keys_used: int | None = None
    failure: Failure | None = None


def _invalid(message: str) -> ContractValidationError:
    return ContractValidationError(message, stage="validate", code="invalid-input")


def validate(
    plan: ActionPlan,
    ledger: Sequence[BrowserObservation] | Mapping[str, BrowserObservation],
    intent: ConfirmedIntent,
) -> ValidatedReplay:
    """Bind a compiled plan to its original, host-recorded observation pages."""
    plan = validate_model_json(ActionPlan, canonical_json_bytes(plan))
    intent = validate_model_json(ConfirmedIntent, canonical_json_bytes(intent))
    if isinstance(ledger, Mapping):
        if any(obs_id != page.obs_id for obs_id, page in ledger.items()):
            raise _invalid("Replay ledger key differs from the observation ID")
        ledger = tuple(ledger.values())
    pages = {page.obs_id: page for page in ledger}
    if len(pages) != len(ledger):
        raise _invalid("Replay ledger contains conflicting observation IDs")
    validate_action_plan(plan, intent, tuple(pages.values()))
    validate_prefix_actions(
        (
            *plan.before,
            KeyboardAction(op="key", key=plan.activate),
            *plan.inside,
            KeyboardAction(op="key", key=plan.dismiss),
        ),
        activation_allowed=(plan.activate,),
        dismissal_allowed=(plan.dismiss,),
    )

    selected = tuple(pages[obs_id] for obs_id in plan.evidence_ids)
    initial = tuple(page for page in selected if page.stage == "initial")
    modal = tuple(page for page in selected if page.stage == "open")
    if (
        len({page.snapshot_id for page in initial}) != 1
        or len({page.snapshot_id for page in modal}) != 1
        or len(initial) + len(modal) != len(selected)
        or initial[0].snapshot_id == modal[0].snapshot_id
        or any(page.dialog is not None for page in initial)
        or any(
            not page.inside_dialog
            or page.dialog != plan.dialog_name
            or page.subject_binding is None
            or page.subject_binding.kind != plan.subject_proof
            or page.subject_binding.subject != intent.expected.subject.name
            or page.subject_binding != modal[0].subject_binding
            for page in modal
        )
    ):
        raise _invalid("Replay evidence must bind a closed baseline and one proved open modal")

    for stage_pages, actions, target in (
        (initial, plan.before, plan.trigger),
        (modal, plan.inside, plan.dismiss_target),
    ):
        controls = tuple(item for page in stage_pages for item in page.controls)
        if len({item.id for item in controls}) != len(controls):
            raise _invalid("Replay ledger repeats a control ID within a snapshot")
        counts = Counter(item.target for item in controls)
        eligible = {
            item.target
            for item in controls
            if item.visible and item.enabled and item.matches == counts[item.target] == 1
        }
        if (target is not None and target not in eligible) or any(
            action.target is not None and action.target not in eligible for action in actions
        ):
            raise _invalid("Replay target lacks unique, enabled evidence at its required stage")
    return ValidatedReplay(plan=plan, intent=intent)


def _failure_result(
    build_hash: Sha256Hex, context_id: str, exc: FocusWitnessError, binding: VerificationBinding
) -> BuildReplay:
    failure = exc.failure
    stage = (
        cast(TraceStage, failure.stage)
        if failure.stage
        in ("initial", "navigate", "activate", "open", "dismiss", "closed", "final")
        else "initial"
    )
    status: ReplayStatus = "ERROR"
    if failure.code == "ambiguous-subject" and stage in ("initial", "navigate", "activate"):
        status = "AMBIGUOUS"
    elif stage != "final" and failure.code in (
        "target-missing",
        "cycle",
        "action-limit",
        "dialog-not-open",
        "subject-unverified",
        "dialog-not-closed",
        "off-target-activation",
        "focus-indicator-missing",
        "focus-not-inside-dialog",
        "preexisting-dialog",
        "multiple-dialogs",
    ):
        status = "UNREACHED"

    trace = getattr(exc, "partial_trace", None)
    if trace is not None and (
        trace.run_id != binding.run_id
        or trace.build_hash != build_hash
        or trace.context_id != context_id
    ):
        raise BrowserBoundaryError(
            "Replay error trace belongs to another attempt", code="integrity-error"
        )
    return BuildReplay(
        result=ReplayResult(
            build_hash=build_hash,
            binding=binding,
            trace_id=context_id if trace is not None else None,
            status=status,
            stage=stage,
            reason=failure.code,
            actual=trace.events[-1].active if trace and trace.events[-1].stage == stage else None,
            stable=False,
        ),
        trace=trace,
        failure=failure,
    )


def _compare(
    replay: ValidatedReplay, response: ReplayedResponse, binding: VerificationBinding
) -> BuildReplay:
    plan, expected = replay.plan, replay.intent.expected
    actual = response.active
    destination = plan.trigger
    status: ReplayStatus
    if response.matches_invoker:
        if actual != destination or not response.invoker_connected:
            status, reason = "ERROR", "identity-unstable"
        else:
            status, reason = "PASS", "focus-restored"
    elif response.matches_alternative and expected.alternative is not None:
        destination = expected.alternative
        status, reason = "PASS", "alternative-restored"
    elif not response.invoker_connected:
        if expected.alternative is None:
            status, reason = "REMOVED", "opener-removed"
        else:
            status, reason = "ERROR", "unsupported-target"
    elif actual == destination:
        status, reason = "ERROR", "identity-unstable"
    elif expected.reported_wrong is not None and actual != expected.reported_wrong:
        status, reason = "ERROR", "different-mismatch"
    else:
        status, reason = "FOCUS_MISMATCH", "wrong-focus"
    return BuildReplay(
        result=ReplayResult(
            build_hash=response.trace.build_hash,
            binding=binding,
            trace_id=response.trace.context_id,
            status=status,
            stage="final",
            reason=reason,
            actual=actual,
            expected=destination,
            stable=True,
        ),
        trace=response.trace,
        samples=response.samples,
        physical_keys_used=response.physical_keys_used,
    )


def run_build(
    replay: ValidatedReplay,
    build: BuildSnapshot | None,
    *,
    case: CaseSpec,
    role: Literal["candidate", "reference"],
    run_id: Uuid4Str,
    caps: RuntimeCaps = DEFAULT_CAPS,
    cancel_event: threading.Event | None = None,
) -> BuildReplay:
    """Use a fresh worker and context to replay one authorized build."""
    build_ref = case.candidate if role == "candidate" else case.reference
    if (
        role not in ("candidate", "reference")
        or build_ref is None
        or case.case_id != replay.intent.case_id
        or build_ref.id not in replay.intent.approved_build_ids
        or (build is not None and build.build_ref != build_ref)
    ):
        raise PolicyViolationError("Replay build is outside the approved case", stage="validate")

    binding = VerificationBinding(
        run_id=run_id,
        intent_hash=replay.intent.intent_hash,
        plan_hash=sha256_canonical(replay.plan),
    )
    context_id = f"ctx_{uuid.uuid4().hex}"
    try:
        if build is None:
            raise BrowserBoundaryError(
                "Authorized build snapshot unavailable",
                code="reference-invalid" if role == "reference" else "target-missing",
            )
        registry = StaticServerRegistry()
        with (
            SnapshotHttpServer(build, registry=registry, role=role) as server,
            BrowserWorkerClient(caps=caps) as worker,
        ):
            worker.open_session(
                server.entry_url,
                registry=registry,
                expected_tree_hash=build_ref.tree_hash,
                session_id=context_id,
                cancel_event=cancel_event,
            )
            response = worker.replay(
                replay.plan,
                expected=replay.intent.expected,
                run_id=run_id,
                cancel_event=cancel_event,
            )
            worker.close_session()
        trace = response.trace
        if (
            trace.run_id != run_id
            or trace.build_hash != build_ref.tree_hash
            or trace.context_id != context_id
            or not trace.complete
            or trace.faults
            or trace.events[-1].active != response.active
            or trace.events[-1].invoker_connected != response.invoker_connected
        ):
            raise BrowserBoundaryError("Invalid replay trace", code="integrity-error")
        return _compare(replay, response, binding)
    except FocusWitnessError as exc:
        return _failure_result(build_ref.tree_hash, context_id, exc, binding)
    except OSError:
        return _failure_result(
            build_ref.tree_hash,
            context_id,
            BrowserBoundaryError(
                "Unable to start the registered local build", code="application-error"
            ),
            binding,
        )
