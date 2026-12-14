"""Decision-table and detached verification checks without browser or model calls."""

from __future__ import annotations

import os
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from focuswitness.contracts import (
    ActionPlan,
    Anchor,
    BuildRef,
    CaseSpec,
    ConfirmedIntent,
    ExecutionTrace,
    ExpectedBehavior,
    ProviderDisclosure,
    ReplayResult,
    SemanticTarget,
    SubjectBinding,
    TraceEvent,
    VerificationBinding,
    VerificationResult,
    canonical_json_bytes,
    sha256_canonical,
)
from focuswitness.contracts import TestCheck as Check
from focuswitness.errors import ContractValidationError
from focuswitness.replay import BuildReplay
from focuswitness.verdict import finalize, preclassify

pytestmark = pytest.mark.unit

RUN_ID = "7bd0cc48-0e47-46cb-a590-9201f8a286a0"
SUBJECT = Anchor(kind="row_header", name="Delta")
OPENER = SemanticTarget(role="button", name="Edit", anchor=SUBJECT)
WRONG = SemanticTarget(role="button", name="Edit", anchor=Anchor(kind="row_header", name="Alpha"))
ALTERNATIVE = SemanticTarget(role="button", name="Add booking")
STAMP = "2026-12-14T12:00:00Z"
STATUSES = (None, "PASS", "FOCUS_MISMATCH", "AMBIGUOUS", "REMOVED", "UNREACHED", "ERROR")

# Columns are a missing reference followed by the six replay statuses.
REQUESTED_TABLE = {
    None: ("FAILED",) * 7,
    "PASS": (
        "reference-invalid",
        "both-pass",
        "control-mismatch",
        "reference-invalid",
        "reference-invalid",
        "reference-invalid",
        "reference-invalid",
    ),
    "FOCUS_MISMATCH": (
        "reference-invalid",
        "eligible_pair",
        "shared-mismatch",
        "reference-invalid",
        "reference-invalid",
        "reference-invalid",
        "reference-invalid",
    ),
    "AMBIGUOUS": ("ambiguous-subject",) * 7,
    "REMOVED": ("opener-removed",) * 7,
    "UNREACHED": ("dialog-not-open",) * 7,
    "ERROR": ("page-error",) * 7,
}
SINGLE_TABLE = {
    None: "FAILED",
    "PASS": "candidate-pass",
    "FOCUS_MISMATCH": "eligible_single",
    "AMBIGUOUS": "ambiguous-subject",
    "REMOVED": "opener-removed",
    "UNREACHED": "dialog-not-open",
    "ERROR": "page-error",
}


def _inputs(*, requested=True, reported_wrong=None, alternative=None):
    candidate = BuildRef(id="candidate", tree_hash="a" * 64, entry="index.html", asset_count=3)
    reference = BuildRef(id="reference", tree_hash="b" * 64, entry="index.html", asset_count=3)
    case = CaseSpec(
        case_id="verdict-case",
        report="Focus is lost after dismissal.",
        candidate=candidate,
        reference=reference if requested else None,
    )
    expected = ExpectedBehavior(
        subject=SUBJECT,
        trigger_name="Edit",
        activation="Enter",
        dismissal="escape",
        return_rule="invoker_or_alternative" if alternative else "invoker",
        reported_wrong=reported_wrong,
        alternative=alternative,
        confirmed_at=STAMP,
    )
    intent = ConfirmedIntent.from_expected(
        case_id=case.case_id,
        expected=expected,
        actor="fixture",
        approved_build_ids=("candidate", "reference") if requested else ("candidate",),
        provider_disclosure=ProviderDisclosure(
            provider_id="fixture",
            model_id="hand-authored",
            disclosed_fields=("report",),
            consented=True,
        ),
        issued_at=STAMP,
    )
    plan = ActionPlan(
        intent_hash=intent.intent_hash,
        trigger=OPENER,
        dialog_name="Edit booking",
        subject_proof="heading_exact_subject",
        before=(),
        activate="Enter",
        inside=(),
        dismiss="Escape",
        evidence_ids=("obs_initial", "obs_open"),
    )
    binding = VerificationBinding(
        run_id=RUN_ID, intent_hash=intent.intent_hash, plan_hash=sha256_canonical(plan)
    )
    return case, intent, plan, binding


def _replay(status, binding, build, *, actual=None, expected=OPENER, reason=None):
    if status is None:
        return None
    build_hash, context = build.tree_hash, f"ctx-{build.id}"
    if status in ("PASS", "FOCUS_MISMATCH"):
        actual = actual if actual is not None else expected if status == "PASS" else WRONG
        reason = reason or (
            "wrong-focus"
            if status == "FOCUS_MISMATCH"
            else "focus-restored"
            if expected == OPENER
            else "alternative-restored"
        )
        subject_binding = SubjectBinding(
            kind="heading_exact_subject", observed_name="Delta", subject="Delta"
        )
        events = tuple(
            TraceEvent(
                seq=i,
                elapsed_ms=20 * i,
                stage=stage,
                active=focus,
                key=key,
                visible_dialog="Edit booking" if stage in ("open", "dismiss") else None,
                subject_binding=subject_binding if stage in ("open", "dismiss") else None,
                inside=stage in ("open", "dismiss"),
                invoker_connected=(
                    False if expected == ALTERNATIVE and stage in ("closed", "final") else True
                ),
            )
            for i, (stage, focus, key) in enumerate(
                (
                    ("initial", "body", None),
                    ("activate", OPENER, "Enter"),
                    ("open", "body", None),
                    ("dismiss", "body", "Escape"),
                    ("closed", actual, None),
                    ("final", actual, None),
                )
            )
        )
        trace = ExecutionTrace(
            run_id=binding.run_id,
            build_hash=build_hash,
            context_id=context,
            events=events,
            complete=True,
        )
        return BuildReplay(
            result=ReplayResult(
                build_hash=build_hash,
                binding=binding,
                trace_id=context,
                status=status,
                stage="final",
                actual=actual,
                expected=expected,
                stable=True,
                reason=reason,
            ),
            trace=trace,
        )
    stage, default_reason = {
        "AMBIGUOUS": ("initial", "ambiguous-subject"),
        "REMOVED": ("final", "opener-removed"),
        "UNREACHED": ("open", "dialog-not-open"),
        "ERROR": ("closed", "page-error"),
    }[status]
    return BuildReplay(
        result=ReplayResult(
            build_hash=build_hash,
            binding=binding,
            status=status,
            stage=stage,
            reason=reason or default_reason,
            actual=actual,
            stable=False,
        )
    )


def _classify(inputs, candidate, reference=None, *, requested=True):
    case, intent, plan, _ = inputs
    return preclassify(intent, candidate, requested, reference, run_id=RUN_ID, plan=plan, case=case)


def _checks(pre):
    return tuple(
        Check(
            binding=pre.binding,
            execution_id=str(uuid.uuid4()),
            file_hash="d" * 64,
            build_hash=item.build_hash,
            trial=trial,
            rc=rc,
            outcome=outcome,
            node_id="test_focus.py::test_focus_return",
            stage="final",
            duration_ms=0,
            diagnostic=diagnostic,
            actual=item.actual,
            expected=item.expected,
        )
        for item, rc, outcome, diagnostic in (
            (pre.candidate, 1, "focus-fail", "wrong-focus"),
            (pre.reference, 0, "pass", "ok"),
        )
        if item is not None
        for trial in (1, 2, 3)
    )


def _check_cell(requested, cand_status, ref_status):
    # Construct a supplied reference even for contradictory inputs so the guard is exercised.
    inputs = _inputs(requested=requested or ref_status is not None)
    case, _, _, binding = inputs
    cand = _replay(cand_status, binding, case.candidate)
    ref = _replay(ref_status, binding, case.reference)
    if ref_status is not None and not requested:
        with pytest.raises(ContractValidationError, match="authorized case"):
            _classify(inputs, cand, ref, requested=False)
        return {"disposition": "rejected-input"}
    pre = _classify(inputs, cand, ref, requested=requested)
    want = (
        REQUESTED_TABLE[cand_status][STATUSES.index(ref_status)]
        if requested
        else SINGLE_TABLE[cand_status]
    )
    assert want in (pre.disposition, pre.reason)
    if not want.startswith("eligible"):
        assert pre.disposition == {
            "FAILED": "FAILED",
            "ambiguous-subject": "NEEDS_CLARIFICATION",
            "opener-removed": "NEEDS_CLARIFICATION",
            "candidate-pass": "NO_MISMATCH",
            "both-pass": "NO_MISMATCH",
        }.get(want, "INCONCLUSIVE")
    empty = finalize(pre, ())
    checked = finalize(pre, _checks(pre))
    if want == "FAILED":
        assert empty is checked is None
    elif want.startswith("eligible"):
        assert pre.disposition == want
        assert (empty.verdict, empty.reason) == ("INCONCLUSIVE", "export-disagreement")
        assert checked.verdict == ("WITNESSED" if want == "eligible_pair" else "OBSERVED_MISMATCH")
    else:
        assert empty == checked
        assert checked.reason == want
    return {
        "disposition": pre.disposition,
        "reason": pre.reason,
        "without_checks": empty.verdict if empty else None,
        "with_checks": checked.verdict if checked else None,
    }


@pytest.mark.parametrize("requested", (False, True))
@pytest.mark.parametrize("candidate", STATUSES)
@pytest.mark.parametrize("reference", STATUSES)
def test_replay_decision_cross_product(requested, candidate, reference):
    _check_cell(requested, candidate, reference)


def test_write_machine_readable_decision_matrix():
    rows = [
        {
            "requested": requested,
            "candidate": candidate,
            "reference": reference,
            **_check_cell(requested, candidate, reference),
        }
        for requested in (False, True)
        for candidate in STATUSES
        for reference in STATUSES
    ]
    assert sum(row.get("with_checks") == "WITNESSED" for row in rows) == 1
    if destination := os.environ.get("FOCUSWITNESS_VERDICT_MATRIX"):
        Path(destination).write_bytes(canonical_json_bytes({"schema_version": 1, "rows": rows}))


def _replace_first(checks, **updates):
    return (checks[0].model_copy(update=updates), *checks[1:])


CHECK_CHANGES = (
    "empty",
    "missing",
    "extra",
    "duplicate",
    "trial-gap",
    "same-process",
    "different-file",
    "different-node",
    "foreign-build",
    "unbound",
    "different-run",
    "different-intent",
    "different-plan",
    "wrong-stage",
    "wrong-actual",
    "wrong-expected",
    "missing-actual",
    "bad-rc",
    "wrong-failure",
    "wrong-diagnostic",
    "reference-fails",
    "timeout",
)


@pytest.mark.parametrize(
    "requested,change",
    [
        (requested, change)
        for requested in (False, True)
        for change in CHECK_CHANGES
        if requested or change != "reference-fails"
    ],
)
def test_bad_detached_receipts_never_certify(change, requested):
    inputs = _inputs(requested=requested)
    case, _, _, binding = inputs
    pre = _classify(
        inputs,
        _replay("FOCUS_MISMATCH", binding, case.candidate),
        _replay("PASS", binding, case.reference) if requested else None,
        requested=requested,
    )
    checks = _checks(pre)
    changes = {
        "empty": (),
        "missing": checks[1:],
        "extra": (*checks, checks[0].model_copy(update={"trial": 4})),
        "duplicate": (checks[1], *checks[1:]),
        "trial-gap": _replace_first(checks, trial=4),
        "same-process": _replace_first(checks, execution_id=checks[1].execution_id),
        "different-file": _replace_first(checks, file_hash="e" * 64),
        "different-node": _replace_first(checks, node_id="other.py::test_focus_return"),
        "foreign-build": _replace_first(checks, build_hash="e" * 64),
        "unbound": _replace_first(checks, binding=None),
        "different-run": _replace_first(
            checks, binding=binding.model_copy(update={"run_id": str(uuid.uuid4())})
        ),
        "different-intent": _replace_first(
            checks, binding=binding.model_copy(update={"intent_hash": "e" * 64})
        ),
        "different-plan": _replace_first(
            checks, binding=binding.model_copy(update={"plan_hash": "e" * 64})
        ),
        "wrong-stage": _replace_first(checks, stage="closed"),
        "wrong-actual": _replace_first(checks, actual=ALTERNATIVE),
        "wrong-expected": _replace_first(checks, expected=ALTERNATIVE),
        "missing-actual": _replace_first(checks, actual=None),
        "bad-rc": _replace_first(checks, rc=0),
        "wrong-failure": _replace_first(checks, outcome="other-fail"),
        "wrong-diagnostic": _replace_first(checks, diagnostic="other-assertion"),
        "reference-fails": (
            *checks[:-1],
            checks[-1].model_copy(
                update={"outcome": "focus-fail", "rc": 1, "diagnostic": "wrong-focus"}
            ),
        ),
        "timeout": _replace_first(checks, outcome="error", rc=None, diagnostic="timeout"),
    }
    result = finalize(pre, changes[change])
    assert (result.verdict, result.reason) == ("INCONCLUSIVE", "export-disagreement")
    assert result.candidate.actual == WRONG


def test_alternative_return_can_pass_a_differential_reference():
    inputs = _inputs(alternative=ALTERNATIVE, reported_wrong=WRONG)
    case, _, _, binding = inputs
    pre = _classify(
        inputs,
        _replay("FOCUS_MISMATCH", binding, case.candidate),
        _replay("PASS", binding, case.reference, expected=ALTERNATIVE),
    )
    result = finalize(pre, _checks(pre))
    assert result.verdict == "WITNESSED"
    assert result.candidate.expected == OPENER
    assert result.reference.actual == ALTERNATIVE


def test_named_different_destination_and_unproved_open_defer():
    inputs = _inputs(reported_wrong=WRONG, requested=False)
    case, _, _, binding = inputs
    cand = _replay("FOCUS_MISMATCH", binding, case.candidate, actual=ALTERNATIVE)
    pre = _classify(inputs, cand, requested=False)
    assert pre.reason == "different-mismatch"
    assert finalize(pre, ()).candidate.actual == ALTERNATIVE
    cand = _replay("FOCUS_MISMATCH", binding, case.candidate)
    missing = replace(cand, trace=None)
    wrong_modal = cand.trace.events[2].model_copy(update={"visible_dialog": "Wrong dialog"})
    wrong = replace(
        cand,
        trace=cand.trace.model_copy(
            update={"events": (*cand.trace.events[:2], wrong_modal, *cand.trace.events[3:])}
        ),
    )
    for invalid in (missing, wrong):
        pre = _classify(inputs, invalid, requested=False)
        assert finalize(pre, ()).reason == "invalid-output"


def test_shared_failure_preserves_both_actual_focus_observations():
    inputs = _inputs()
    case, _, _, binding = inputs
    pre = _classify(
        inputs,
        _replay("FOCUS_MISMATCH", binding, case.candidate),
        _replay("FOCUS_MISMATCH", binding, case.reference, actual="body"),
    )
    result = finalize(pre, ())
    assert result.reason == "shared-mismatch"
    assert result.candidate.actual == WRONG and result.reference.actual == "body"


def test_reference_failure_precedes_different_mismatch_but_not_an_early_fault():
    inputs = _inputs(reported_wrong=WRONG)
    case, _, _, binding = inputs
    candidate = _replay("FOCUS_MISMATCH", binding, case.candidate, actual=ALTERNATIVE)
    bad_reference = _replay("UNREACHED", binding, case.reference)
    assert _classify(inputs, candidate, bad_reference).reason == "reference-invalid"
    good_reference = _replay("PASS", binding, case.reference)
    assert _classify(inputs, candidate, good_reference).reason == "different-mismatch"
    candidate_fault = _replay("ERROR", binding, case.candidate)
    assert _classify(inputs, candidate_fault, bad_reference).reason == "page-error"


def test_operational_cancel_and_alternative_needed():
    inputs = _inputs(alternative=ALTERNATIVE)
    case, _, _, binding = inputs
    removed = _replay("REMOVED", binding, case.candidate)
    reference = _replay("ERROR", binding, case.reference, reason="user-cancelled")
    cancelled = _classify(inputs, removed, reference)
    assert cancelled.disposition == "CANCELLED" and finalize(cancelled, ()) is None
    assert _classify(inputs, removed).reason == "reference-invalid"
    passing_control = _replay("PASS", binding, case.reference)
    assert _classify(inputs, removed, passing_control).reason == "unsupported-target"


def test_reject_foreign_replay_bindings_and_reused_context():
    inputs = _inputs()
    case, _, _, binding = inputs
    cand = _replay("FOCUS_MISMATCH", binding, case.candidate)
    ref = _replay("PASS", binding, case.reference)
    for item in (
        replace(cand, result=cand.result.model_copy(update={"binding": None})),
        _replay(
            "FOCUS_MISMATCH",
            binding.model_copy(update={"run_id": str(uuid.uuid4())}),
            case.candidate,
        ),
        _replay("FOCUS_MISMATCH", binding, case.reference),
        replace(cand, trace=cand.trace.model_copy(update={"run_id": str(uuid.uuid4())})),
    ):
        with pytest.raises(ContractValidationError, match="outside the run"):
            _classify(inputs, item, ref)
    repeat = replace(
        ref,
        result=ref.result.model_copy(update={"trace_id": cand.result.trace_id}),
        trace=ref.trace.model_copy(update={"context_id": cand.trace.context_id}),
    )
    with pytest.raises(ContractValidationError, match="independent contexts"):
        _classify(inputs, cand, repeat)


def test_verified_contract_checks_bindings_when_constructed_directly():
    inputs = _inputs()
    case, _, _, binding = inputs
    pre = _classify(
        inputs,
        _replay("FOCUS_MISMATCH", binding, case.candidate),
        _replay("PASS", binding, case.reference),
    )
    verified = finalize(pre, _checks(pre))
    bad = verified.model_copy(update={"checks": _replace_first(verified.checks, binding=None)})
    with pytest.raises(ValidationError, match="three matching detached checks"):
        VerificationResult.model_validate(bad.model_dump())


def test_verified_contract_revalidates_nested_replay_and_check():
    inputs = _inputs()
    case, _, _, binding = inputs
    pre = _classify(
        inputs,
        _replay("FOCUS_MISMATCH", binding, case.candidate),
        _replay("PASS", binding, case.reference),
    )
    verified = finalize(pre, _checks(pre))
    fields = dict(verified)
    with pytest.raises(ValidationError, match="stage='final'"):
        VerificationResult(
            **(fields | {"candidate": verified.candidate.model_copy(update={"stage": "open"})})
        )
    with pytest.raises(ValidationError, match="rc == 0"):
        VerificationResult(
            **(
                fields
                | {
                    "checks": (
                        *verified.checks[:-1],
                        verified.checks[-1].model_copy(update={"rc": 1}),
                    )
                }
            )
        )
