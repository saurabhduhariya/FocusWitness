"""Unit tests for Phase 2 Step 2.2 (state machine, evidence event log, CLI shell)."""

from __future__ import annotations

import ast
import errno
import io
import json
import stat
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from focuswitness import cli, evidence
from focuswitness.contracts import (
    Anchor,
    Approval,
    ExpectedBehavior,
    ExportResult,
    ReplayResult,
    SemanticTarget,
    VerificationBinding,
    VerificationResult,
    canonical_json_bytes,
    compute_intent_hash,
    parse_strict_json,
)
from focuswitness.contracts import TestCheck as ContractTestCheck
from focuswitness.errors import (
    BrowserBoundaryError,
    ContractValidationError,
    ExportError,
    Failure,
    IntakeError,
    IntegrityError,
    PolicyViolationError,
    SdkBoundaryError,
    SecretDetectedError,
    StateConflict,
    StateConflictError,
    VerifierError,
)
from focuswitness.evidence import (
    EVENT_LOG_VERSION,
    EVENTS_FILENAME,
    MANIFEST_VERSION,
    RUN_DIR_MODE,
    RUN_FILE_MODE,
    SUPPORTED_MANIFEST_VERSIONS,
    EvidenceEvent,
    RunController,
    allocate_run_dir,
    create_linked_retry,
    create_run,
    load_events,
    make_safe_payload,
    restore_run,
)
from focuswitness.state import (
    ALLOWED_EXPORT_TRANSITIONS,
    ALLOWED_INVESTIGATION_TRANSITIONS,
    NONTERMINAL_INVESTIGATION_STATES,
    TERMINAL_INVESTIGATION_STATES,
    ApproveExportEvent,
    BeginIntentEvent,
    CancelExportEvent,
    CancelInvestigationEvent,
    CompleteExportEvent,
    CompleteInconclusiveEvent,
    CompleteNoMismatchEvent,
    CompleteObservedMismatchEvent,
    CompleteWitnessedEvent,
    ConfirmIntentEvent,
    DenyExportEvent,
    FailExportEvent,
    FailInvestigationEvent,
    RequestClarificationEvent,
    RetryExploringEvent,
    RunState,
    StageExportEvent,
    StartCheckingTestEvent,
    StartExploringEvent,
    StartReplayEvent,
    ValidatePlanEvent,
    map_error_to_disposition,
    resolve_cli_exit_code,
    transition,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG_ROOT = REPO_ROOT / "src" / "focuswitness"

EXPECTED = ExpectedBehavior(
    subject=Anchor(kind="row_header", name="Delta"),
    trigger_name="Edit",
    activation="Enter",
    dismissal="escape",
    return_rule="invoker",
    confirmed_at="2026-12-13T08:00:00Z",
)
H_INTENT = compute_intent_hash(EXPECTED)
H_CONSENT = "b" * 64
H_PLAN = "c" * 64
H_ARTIFACT = "d" * 64
H_OTHER = "e" * 64
H_CAND = "1" * 64
H_REF = "2" * 64
H_DEST = "3" * 64

U_RUN = "11111111-1111-4111-8111-111111111111"
U_RUN_2 = "22222222-2222-4222-9222-222222222222"
U_TX1 = "33333333-3333-4333-a333-333333333333"
U_TX2 = "44444444-4444-4444-b444-444444444444"

T_ISSUED = "2026-12-13T08:00:00Z"
T_NOW_OK = "2026-12-13T08:03:00Z"
T_EXPIRES = "2026-12-13T08:05:00Z"
T_BEFORE = "2026-12-13T07:59:59Z"
T_EXPIRED = "2026-12-13T08:05:01Z"


def _base_state(
    *,
    run_id: str = U_RUN,
    mode: str = "live",
    parent_run: str | None = None,
    reference_requested: bool = True,
) -> RunState:
    return RunState(
        run_id=run_id,
        case_id="booking-delta",
        mode=mode,
        parent_run=parent_run,
        reference_requested=reference_requested,
    )


def _advance_to(target_state: str, *, reference_requested: bool = True) -> RunState:
    s = _base_state(reference_requested=reference_requested)
    if target_state == "CREATED":
        return s
    s = transition(s, s.revision, BeginIntentEvent())
    if target_state == "INTENT_PENDING":
        return s
    s = transition(
        s,
        s.revision,
        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
    )
    if target_state == "INTENT_CONFIRMED":
        return s
    s = transition(s, s.revision, StartExploringEvent())
    if target_state == "EXPLORING":
        return s
    s = transition(
        s,
        s.revision,
        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
    )
    if target_state == "PLAN_VALIDATED":
        return s
    s = transition(s, s.revision, StartReplayEvent())
    if target_state == "REPLAYING":
        return s
    s = transition(s, s.revision, StartCheckingTestEvent(artifact_hash=H_ARTIFACT))
    if target_state == "CHECKING_TEST":
        return s
    if target_state == "WITNESSED":
        assert reference_requested
        return transition(
            s,
            s.revision,
            CompleteWitnessedEvent(artifact_hash=H_ARTIFACT, verification=_make_verification()),
        )
    if target_state == "OBSERVED_MISMATCH":
        assert not reference_requested
        return transition(
            s,
            s.revision,
            CompleteObservedMismatchEvent(
                artifact_hash=H_ARTIFACT,
                verification=_make_verification(
                    verdict="OBSERVED_MISMATCH", reference_requested=False
                ),
            ),
        )
    raise AssertionError(f"Unsupported helper target_state: {target_state}")


def _make_verification(
    *,
    run_id: str = U_RUN,
    verdict: str = "WITNESSED",
    reference_requested: bool = True,
    file_hash: str = H_ARTIFACT,
) -> VerificationResult:
    binding = VerificationBinding(run_id=run_id, intent_hash=H_INTENT, plan_hash=H_PLAN)
    expected = SemanticTarget(role="button", name="Edit", anchor=EXPECTED.subject)
    wrong = SemanticTarget(role="button", name="Alpha")
    cand = ReplayResult(
        build_hash=H_CAND,
        trace_id="tr1",
        binding=binding,
        status="FOCUS_MISMATCH",
        stage="final",
        reason="wrong-focus",
        actual=wrong,
        expected=expected,
        stable=True,
    )
    ref = (
        ReplayResult(
            build_hash=H_REF,
            trace_id="tr2",
            binding=binding,
            status="PASS",
            stage="final",
            reason="focus-restored",
            actual=expected,
            expected=expected,
            stable=True,
        )
        if reference_requested
        else None
    )
    cand_checks = [
        ContractTestCheck(
            file_hash=file_hash,
            build_hash=H_CAND,
            binding=binding,
            execution_id=f"10000000-1111-4111-8111-{i:012d}",
            actual=wrong,
            expected=expected,
            trial=i,
            rc=1,
            node_id="test_focus.py::test_focus_return",
            outcome="focus-fail",
            stage="final",
            duration_ms=100,
            diagnostic="wrong-focus",
        )
        for i in (1, 2, 3)
    ]
    ref_checks = (
        [
            ContractTestCheck(
                file_hash=file_hash,
                build_hash=H_REF,
                binding=binding,
                execution_id=f"20000000-1111-4111-8111-{i:012d}",
                actual=expected,
                expected=expected,
                trial=i,
                rc=0,
                node_id="test_focus.py::test_focus_return",
                outcome="pass",
                stage="final",
                duration_ms=100,
                diagnostic="focus-restored",
            )
            for i in (1, 2, 3)
        ]
        if reference_requested
        else []
    )
    return VerificationResult(
        run_id=run_id,
        intent_hash=H_INTENT,
        plan_hash=H_PLAN,
        expected_behavior=EXPECTED,
        candidate=cand,
        reference=ref,
        reference_requested=reference_requested,
        checks=tuple(cand_checks + ref_checks),
        verdict=verdict,
        reason="candidate-only-failure" if verdict == "WITNESSED" else "reference-absent",
    )


def _make_approval(
    *,
    transaction: str = U_TX1,
    run_id: str = U_RUN,
    artifact_hash: str = H_ARTIFACT,
    decision: str = "approved",
) -> Approval:
    return Approval(
        transaction=transaction,
        run_id=run_id,
        artifact_hash=artifact_hash,
        basename="test_delta.py",
        destination_id=H_DEST,
        decision=decision,
        issued_at=T_ISSUED,
        expires_at=T_EXPIRES,
    )


def _make_export_result(
    *,
    transaction: str = U_TX1,
    run_id: str = U_RUN,
    artifact_hash: str = H_ARTIFACT,
    decision: str = "approved",
    status: str = "written",
    reason: str = "candidate-only-failure",
) -> ExportResult:
    return ExportResult(
        transaction=transaction,
        run_id=run_id,
        artifact_hash=artifact_hash,
        basename="test_delta.py",
        destination_id=H_DEST,
        decision=decision,
        status=status,
        reason=reason,
        at=T_NOW_OK,
    )


# ---------------------------------------------------------------------------
# 1. Isolation & Manifest-Version Constants
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    "filename",
    ["errors.py", "contracts.py", "config.py", "state.py", "evidence.py", "cli.py"],
)
def test_no_sdk_or_playwright_imports_in_step22_modules(filename: str) -> None:
    path = PKG_ROOT / filename
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    forbidden_roots = {"openminion", "playwright"}
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] in forbidden_roots:
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".", 1)[0] in forbidden_roots:
                found.append(node.module)
    assert found == []


@pytest.mark.unit
def test_fresh_subprocess_imports_zero_sdk_or_playwright() -> None:
    code = (
        "import json, sys; "
        "import focuswitness.state, focuswitness.evidence, focuswitness.cli; "
        "bad = sorted(m for m in sys.modules "
        "if m == 'openminion' or m.startswith('openminion.') "
        "or m == 'playwright' or m.startswith('playwright.')); "
        "print(json.dumps(bad))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout) == []


@pytest.mark.unit
def test_manifest_version_and_permission_constants() -> None:
    assert MANIFEST_VERSION == 1
    assert EVENT_LOG_VERSION == 1
    assert SUPPORTED_MANIFEST_VERSIONS == frozenset({1})
    assert EVENTS_FILENAME == "events.jsonl"
    assert RUN_DIR_MODE == 0o700
    assert RUN_FILE_MODE == 0o600
    assert StateConflict is StateConflictError


# ---------------------------------------------------------------------------
# 2. Investigation Graph Edges (Valid & Invalid)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_full_witnessed_and_observed_mismatch_paths() -> None:
    s = _advance_to("CHECKING_TEST", reference_requested=True)
    v_w = _make_verification(verdict="WITNESSED", reference_requested=True)
    witnessed = transition(
        s,
        s.revision,
        CompleteWitnessedEvent(artifact_hash=H_ARTIFACT, verification=v_w),
    )
    assert witnessed.investigation_state == "WITNESSED"
    assert witnessed.verdict == "WITNESSED"
    assert witnessed.eligible_artifact_hash == H_ARTIFACT
    assert witnessed.pending_artifact_hash is None
    assert witnessed.export_state == "UNAVAILABLE"
    assert witnessed.revision == 7

    s2 = _advance_to("CHECKING_TEST", reference_requested=False)
    v_o = _make_verification(verdict="OBSERVED_MISMATCH", reference_requested=False)
    observed = transition(
        s2,
        s2.revision,
        CompleteObservedMismatchEvent(artifact_hash=H_ARTIFACT, verification=v_o),
    )
    assert observed.investigation_state == "OBSERVED_MISMATCH"
    assert observed.verdict == "OBSERVED_MISMATCH"
    assert observed.eligible_artifact_hash == H_ARTIFACT
    assert observed.export_state == "UNAVAILABLE"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("ref_req", "reason"),
    [(True, "both-pass"), (False, "candidate-pass")],
)
def test_no_mismatch_paths_and_reason_guards(ref_req: bool, reason: str) -> None:
    s = _advance_to("REPLAYING", reference_requested=ref_req)
    done = transition(s, s.revision, CompleteNoMismatchEvent(reason=reason))
    assert done.investigation_state == "NO_MISMATCH"
    assert done.verdict == "NO_MISMATCH"
    assert done.last_reason == reason

    wrong_reason = "candidate-pass" if ref_req else "both-pass"
    with pytest.raises(StateConflictError):
        transition(s, s.revision, CompleteNoMismatchEvent(reason=wrong_reason))


@pytest.mark.unit
@pytest.mark.parametrize("source_state", ["INTENT_PENDING", "EXPLORING", "REPLAYING"])
def test_needs_clarification_edges(source_state: str) -> None:
    s = _advance_to(source_state)
    done = transition(
        s,
        s.revision,
        RequestClarificationEvent(reason="ambiguous-subject", question="Which Delta row?"),
    )
    assert done.investigation_state == "NEEDS_CLARIFICATION"
    assert done.verdict == "NEEDS_CLARIFICATION"
    assert done.export_state == "UNAVAILABLE"


@pytest.mark.unit
@pytest.mark.parametrize("source_state", ["EXPLORING", "REPLAYING", "CHECKING_TEST"])
def test_inconclusive_edges(source_state: str) -> None:
    s = _advance_to(source_state)
    done = transition(
        s,
        s.revision,
        CompleteInconclusiveEvent(reason="dialog-not-open"),
    )
    assert done.investigation_state == "INCONCLUSIVE"
    assert done.verdict == "INCONCLUSIVE"
    assert done.pending_artifact_hash is None


@pytest.mark.unit
def test_exploring_allows_single_correction_retry_only() -> None:
    s = _advance_to("EXPLORING")
    retried = transition(s, s.revision, RetryExploringEvent(reason="invalid-output"))
    assert retried.investigation_state == "EXPLORING"
    assert retried.exploring_correction_used is True
    assert retried.revision == s.revision + 1

    with pytest.raises(StateConflictError):
        transition(retried, retried.revision, RetryExploringEvent(reason="invalid-output"))

    # After single retry, normal advancement still works
    validated = transition(
        retried,
        retried.revision,
        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
    )
    assert validated.investigation_state == "PLAN_VALIDATED"


@pytest.mark.unit
def test_linked_replay_can_start_at_plan_validated() -> None:
    replay = _base_state(mode="replay", parent_run=U_RUN_2)
    validated = transition(
        replay,
        replay.revision,
        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
    )
    assert validated.investigation_state == "PLAN_VALIDATED"
    assert validated.intent_hash == H_INTENT
    assert validated.plan_hash == H_PLAN

    # Disallowed when mode != replay or parent_run is None
    with pytest.raises(StateConflictError):
        transition(
            _base_state(mode="live", parent_run=U_RUN_2),
            0,
            ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
        )
    with pytest.raises(StateConflictError):
        transition(
            _base_state(mode="replay", parent_run=None),
            0,
            ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
        )


@pytest.mark.unit
@pytest.mark.parametrize("source_state", sorted(NONTERMINAL_INVESTIGATION_STATES))
def test_cancel_and_fail_from_every_nonterminal_state(source_state: str) -> None:
    s = _advance_to(source_state)
    cancelled = transition(s, s.revision, CancelInvestigationEvent())
    assert cancelled.investigation_state == "CANCELLED"
    assert cancelled.verdict is None
    assert cancelled.pending_artifact_hash is None

    failed = transition(s, s.revision, FailInvestigationEvent(reason="integrity-error"))
    assert failed.investigation_state == "FAILED"
    assert failed.verdict is None
    assert failed.pending_artifact_hash is None


def _build_event_for_target(target: str) -> Any:
    events = {
        "INTENT_PENDING": BeginIntentEvent(),
        "INTENT_CONFIRMED": ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
        "EXPLORING": StartExploringEvent(),
        "PLAN_VALIDATED": ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
        "REPLAYING": StartReplayEvent(),
        "CHECKING_TEST": StartCheckingTestEvent(artifact_hash=H_ARTIFACT),
        "WITNESSED": CompleteWitnessedEvent(artifact_hash=H_ARTIFACT),
        "OBSERVED_MISMATCH": CompleteObservedMismatchEvent(artifact_hash=H_ARTIFACT),
        "NO_MISMATCH": CompleteNoMismatchEvent(reason="both-pass"),
        "NEEDS_CLARIFICATION": RequestClarificationEvent(reason="ambiguous-subject"),
        "INCONCLUSIVE": CompleteInconclusiveEvent(reason="dialog-not-open"),
        "CANCELLED": CancelInvestigationEvent(),
        "FAILED": FailInvestigationEvent(reason="integrity-error"),
    }
    return events[target]


@pytest.mark.unit
def test_all_disallowed_investigation_edges_raise_state_conflict(tmp_path: Path) -> None:
    all_targets = [
        "INTENT_PENDING",
        "INTENT_CONFIRMED",
        "EXPLORING",
        "PLAN_VALIDATED",
        "REPLAYING",
        "CHECKING_TEST",
        "WITNESSED",
        "OBSERVED_MISMATCH",
        "NO_MISMATCH",
        "NEEDS_CLARIFICATION",
        "INCONCLUSIVE",
        "CANCELLED",
        "FAILED",
    ]
    for source in sorted(NONTERMINAL_INVESTIGATION_STATES | TERMINAL_INVESTIGATION_STATES):
        for target in all_targets:
            if target in ALLOWED_INVESTIGATION_TRANSITIONS[source]:
                continue
            if source == "WITNESSED":
                ref_req = True
            elif source == "OBSERVED_MISMATCH":
                ref_req = False
            else:
                ref_req = target != "OBSERVED_MISMATCH"
            ctrl = create_run(
                tmp_path,
                case_id="booking-delta",
                mode="live",
                reference_requested=ref_req,
            )
            # Advance controller to `source`
            if source in (
                "WITNESSED",
                "OBSERVED_MISMATCH",
                "NO_MISMATCH",
                "NEEDS_CLARIFICATION",
                "INCONCLUSIVE",
                "CANCELLED",
                "FAILED",
            ):
                if source == "WITNESSED":
                    path_events = [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
                        StartReplayEvent(),
                        StartCheckingTestEvent(artifact_hash=H_ARTIFACT),
                        CompleteWitnessedEvent(
                            artifact_hash=H_ARTIFACT,
                            verification=_make_verification(run_id=ctrl.run_id),
                        ),
                    ]
                elif source == "OBSERVED_MISMATCH":
                    path_events = [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
                        StartReplayEvent(),
                        StartCheckingTestEvent(artifact_hash=H_ARTIFACT),
                        CompleteObservedMismatchEvent(
                            artifact_hash=H_ARTIFACT,
                            verification=_make_verification(
                                run_id=ctrl.run_id,
                                verdict="OBSERVED_MISMATCH",
                                reference_requested=False,
                            ),
                        ),
                    ]
                elif source == "NO_MISMATCH":
                    path_events = [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
                        StartReplayEvent(),
                        CompleteNoMismatchEvent(
                            reason="both-pass" if ref_req else "candidate-pass"
                        ),
                    ]
                elif source == "NEEDS_CLARIFICATION":
                    path_events = [
                        BeginIntentEvent(),
                        RequestClarificationEvent(reason="ambiguous-subject"),
                    ]
                elif source == "INCONCLUSIVE":
                    path_events = [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        CompleteInconclusiveEvent(reason="dialog-not-open"),
                    ]
                elif source == "CANCELLED":
                    path_events = [CancelInvestigationEvent()]
                else:
                    path_events = [FailInvestigationEvent(reason="integrity-error")]
            else:
                chain = {
                    "CREATED": [],
                    "INTENT_PENDING": [BeginIntentEvent()],
                    "INTENT_CONFIRMED": [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                    ],
                    "EXPLORING": [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                    ],
                    "PLAN_VALIDATED": [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
                    ],
                    "REPLAYING": [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
                        StartReplayEvent(),
                    ],
                    "CHECKING_TEST": [
                        BeginIntentEvent(),
                        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
                        StartExploringEvent(),
                        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
                        StartReplayEvent(),
                        StartCheckingTestEvent(artifact_hash=H_ARTIFACT),
                    ],
                }
                path_events = chain[source]

            for ev in path_events:
                transition(ctrl, ctrl.state.revision, ev)

            seq_before = ctrl.next_seq
            rev_before = ctrl.state.revision
            with pytest.raises(StateConflictError):
                transition(ctrl, ctrl.state.revision, _build_event_for_target(target))
            assert ctrl.next_seq == seq_before
            assert ctrl.state.revision == rev_before
            events_loaded, _, _ = load_events(ctrl.run_dir)
            assert len(events_loaded) == seq_before


@pytest.mark.unit
def test_revision_and_contract_mismatch_guards(tmp_path: Path) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta", reference_requested=True)

    for bad_rev in (-1, 1, 99, True, False):
        with pytest.raises(StateConflictError):
            transition(ctrl, bad_rev, BeginIntentEvent())  # type: ignore[arg-type]
    assert ctrl.state.revision == 0
    assert ctrl.next_seq == 1

    # Intent mutation at PLAN_VALIDATED rejected
    s = _advance_to("EXPLORING")
    with pytest.raises(StateConflictError):
        transition(s, s.revision, ValidatePlanEvent(intent_hash=H_OTHER, plan_hash=H_PLAN))

    # Checking -> Witnessed rejects wrong artifact_hash, wrong reference_requested, or bad verification
    chk = _advance_to("CHECKING_TEST", reference_requested=True)
    with pytest.raises(StateConflictError):
        transition(chk, chk.revision, CompleteWitnessedEvent(artifact_hash=H_OTHER))
    with pytest.raises(StateConflictError):
        transition(chk, chk.revision, CompleteObservedMismatchEvent(artifact_hash=H_ARTIFACT))
    bad_ver = _make_verification(file_hash=H_OTHER)
    with pytest.raises(StateConflictError):
        transition(
            chk,
            chk.revision,
            CompleteWitnessedEvent(artifact_hash=H_ARTIFACT, verification=bad_ver),
        )


# ---------------------------------------------------------------------------
# 3. Export Axis & Stale Approval Guards
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_export_lifecycle_independence_and_reapproval_after_denial_or_error() -> None:
    witnessed = _advance_to("WITNESSED", reference_requested=True)
    rev0 = witnessed.revision

    # 1. Stage -> Deny
    s1 = transition(
        witnessed,
        witnessed.revision,
        StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT),
    )
    assert s1.export_state == "PENDING"
    assert s1.investigation_state == "WITNESSED"
    assert s1.verdict == "WITNESSED"

    s2 = transition(s1, s1.revision, DenyExportEvent(transaction=U_TX1))
    assert s2.export_state == "DENIED"
    assert s2.investigation_state == "WITNESSED"

    # Reusing TX1 after denial fails
    with pytest.raises(StateConflictError):
        transition(s2, s2.revision, StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT))

    # 2. New transaction TX2 -> Approved -> Error
    s3 = transition(s2, s2.revision, StageExportEvent(transaction=U_TX2, artifact_hash=H_ARTIFACT))
    s4 = transition(
        s3,
        s3.revision,
        ApproveExportEvent(approval=_make_approval(transaction=U_TX2), now=T_NOW_OK),
    )
    assert s4.export_state == "APPROVED"

    s5 = transition(
        s4,
        s4.revision,
        FailExportEvent(transaction=U_TX2, reason="path-conflict"),
    )
    assert s5.export_state == "ERROR"
    assert s5.investigation_state == "WITNESSED"

    # 3. New transaction TX3 -> Approved -> Exported
    u_tx3 = "55555555-5555-4555-8555-555555555555"
    s6 = transition(s5, s5.revision, StageExportEvent(transaction=u_tx3, artifact_hash=H_ARTIFACT))
    s7 = transition(
        s6,
        s6.revision,
        ApproveExportEvent(approval=_make_approval(transaction=u_tx3), now=T_NOW_OK),
    )
    s8 = transition(
        s7,
        s7.revision,
        CompleteExportEvent(export_result=_make_export_result(transaction=u_tx3), now=T_NOW_OK),
    )
    assert s8.export_state == "EXPORTED"
    assert s8.investigation_state == "WITNESSED"
    assert s8.verdict == "WITNESSED"
    assert s8.revision == rev0 + 8

    # Duplicate export finalization or re-staging after EXPORTED is rejected
    with pytest.raises(StateConflictError):
        transition(
            s8,
            s8.revision,
            CompleteExportEvent(export_result=_make_export_result(transaction=u_tx3), now=T_NOW_OK),
        )
    u_tx4 = "66666666-6666-4666-8666-666666666666"
    with pytest.raises(StateConflictError):
        transition(s8, s8.revision, StageExportEvent(transaction=u_tx4, artifact_hash=H_ARTIFACT))


@pytest.mark.unit
def test_export_rejects_ineligible_runs_and_stale_or_mismatched_approvals() -> None:
    # Cannot stage export from nonterminal or NO_MISMATCH
    for non_eligible in ("CREATED", "CHECKING_TEST"):
        st = _advance_to(non_eligible)
        with pytest.raises(StateConflictError):
            transition(
                st, st.revision, StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT)
            )

    no_mismatch = transition(
        _advance_to("REPLAYING"),
        5,
        CompleteNoMismatchEvent(reason="both-pass"),
    )
    with pytest.raises(StateConflictError):
        transition(
            no_mismatch,
            no_mismatch.revision,
            StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT),
        )

    # Stale/expired/mismatched approvals at PENDING -> APPROVED
    w = _advance_to("WITNESSED")
    pending = transition(
        w, w.revision, StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT)
    )

    for bad_approval, bad_now in (
        (_make_approval(transaction=U_TX1), T_EXPIRED),
        (_make_approval(transaction=U_TX1), T_BEFORE),
        (_make_approval(transaction=U_TX2), T_NOW_OK),
        (_make_approval(transaction=U_TX1, run_id=U_RUN_2), T_NOW_OK),
        (_make_approval(transaction=U_TX1, artifact_hash=H_OTHER), T_NOW_OK),
        (_make_approval(transaction=U_TX1, decision="denied"), T_NOW_OK),
    ):
        with pytest.raises(StateConflictError):
            transition(
                pending, pending.revision, ApproveExportEvent(approval=bad_approval, now=bad_now)
            )

    # Approval valid at approve time, expires before CompleteExportEvent
    approved = transition(
        pending,
        pending.revision,
        ApproveExportEvent(approval=_make_approval(transaction=U_TX1), now=T_NOW_OK),
    )
    with pytest.raises(StateConflictError):
        transition(
            approved,
            approved.revision,
            CompleteExportEvent(
                export_result=_make_export_result(transaction=U_TX1), now=T_EXPIRED
            ),
        )

    # Export cancellation is terminal on export axis
    cancelled = transition(approved, approved.revision, CancelExportEvent(transaction=U_TX1))
    assert cancelled.export_state == "CANCELLED"
    assert cancelled.investigation_state == "WITNESSED"
    with pytest.raises(StateConflictError):
        transition(
            cancelled,
            cancelled.revision,
            StageExportEvent(transaction=U_TX2, artifact_hash=H_ARTIFACT),
        )


# ---------------------------------------------------------------------------
# 4. Central Error -> State & Exit Code Mapping
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_error_mapping_and_cli_exit_codes() -> None:
    # Pre-exploration intake/config errors -> FAILED (exit 2)
    d_intake = map_error_to_disposition(
        IntakeError("Missing entry asset"),
        investigation_state="CREATED",
    )
    assert d_intake.axis == "investigation"
    assert d_intake.target_state == "FAILED"
    assert d_intake.cli_exit_code == 2

    d_secret = map_error_to_disposition(
        SecretDetectedError("Credential found"),
        investigation_state="INTENT_PENDING",
    )
    assert d_secret.target_state == "FAILED"
    assert d_secret.cli_exit_code == 2

    # Integrity error -> FAILED (exit 7)
    d_io = map_error_to_disposition(
        IntegrityError("Corrupt manifest"),
        investigation_state="EXPLORING",
    )
    assert d_io.target_state == "FAILED"
    assert d_io.cli_exit_code == 7

    # Ambiguous subject in exploring/replaying -> NEEDS_CLARIFICATION (exit 3)
    d_amb = map_error_to_disposition(
        IntakeError("Multiple Delta rows", stage="explore", code="ambiguous-subject"),
        investigation_state="EXPLORING",
    )
    assert d_amb.target_state == "NEEDS_CLARIFICATION"
    assert d_amb.cli_exit_code == 3

    # Provider/browser/verifier errors during active investigation -> INCONCLUSIVE (exit 4)
    for err in (
        SdkBoundaryError("Provider rate limited"),
        BrowserBoundaryError("Dialog stuck", stage="open", code="dialog-not-open"),
        VerifierError("Unstable focus", stage="final", code="identity-unstable"),
        ExportError("Detached disagreement", stage="export", code="export-disagreement"),
    ):
        disp = map_error_to_disposition(err, investigation_state="CHECKING_TEST")
        assert disp.axis == "investigation"
        assert disp.target_state == "INCONCLUSIVE"
        assert disp.cli_exit_code == 4

    # Cancellation & explicit intent refusal
    d_cancel = map_error_to_disposition(KeyboardInterrupt(), investigation_state="REPLAYING")
    assert d_cancel.target_state == "CANCELLED"
    assert d_cancel.cli_exit_code == 130

    d_refuse = map_error_to_disposition(
        PolicyViolationError("Refused intent", stage="intent", code="user-denied"),
        investigation_state="INTENT_PENDING",
    )
    assert d_refuse.target_state == "CANCELLED"
    assert d_refuse.cli_exit_code == 6

    # Export failures act on export axis only
    d_exp_deny = map_error_to_disposition(
        PolicyViolationError("Denied", stage="publish", code="user-denied"),
        investigation_state="WITNESSED",
        export_state="PENDING",
    )
    assert d_exp_deny.axis == "export"
    assert d_exp_deny.target_state == "DENIED"
    assert d_exp_deny.cli_exit_code == 6

    d_exp_err = map_error_to_disposition(
        ExportError("Path exists", stage="publish", code="path-conflict"),
        investigation_state="WITNESSED",
        export_state="APPROVED",
    )
    assert d_exp_err.axis == "export"
    assert d_exp_err.target_state == "ERROR"
    assert d_exp_err.cli_exit_code == 6

    # StateConflict never mutates state
    d_conflict = map_error_to_disposition(
        StateConflictError("Bad transition"),
        investigation_state="EXPLORING",
    )
    assert d_conflict.axis == "none"
    assert d_conflict.target_state is None
    assert d_conflict.cli_exit_code == 7

    # Exit codes from RunState
    w = _advance_to("WITNESSED")
    assert resolve_cli_exit_code(w) == 0
    w_pending = transition(
        w, w.revision, StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT)
    )
    w_denied = transition(w_pending, w_pending.revision, DenyExportEvent(transaction=U_TX1))
    assert resolve_cli_exit_code(w_denied) == 6
    obs = _advance_to("OBSERVED_MISMATCH", reference_requested=False)
    assert resolve_cli_exit_code(obs) == 5


@pytest.mark.unit
def test_every_mapped_error_disposition_is_a_legal_transition() -> None:
    sample_failures = [
        Failure(owner="intake", stage="intake", code="invalid-input", retryable=False),
        Failure(owner="intake", stage="intent", code="ambiguous-subject", retryable=False),
        Failure(owner="policy", stage="intent", code="user-denied", retryable=False),
        Failure(owner="policy", stage="intake", code="secret-detected", retryable=False),
        Failure(owner="sdk", stage="explore", code="provider-unavailable", retryable=True),
        Failure(owner="browser", stage="open", code="dialog-not-open", retryable=False),
        Failure(owner="verifier", stage="final", code="identity-unstable", retryable=False),
        Failure(owner="export", stage="export", code="export-disagreement", retryable=False),
        Failure(owner="io", stage="evidence", code="integrity-error", retryable=False),
        Failure(owner="intake", stage="intake", code="user-cancelled", retryable=False),
    ]
    for inv in sorted(NONTERMINAL_INVESTIGATION_STATES):
        for failure in sample_failures:
            disp = map_error_to_disposition(
                failure,
                investigation_state=inv,
                export_state="UNAVAILABLE",
            )
            if disp.axis == "investigation":
                assert disp.target_state in ALLOWED_INVESTIGATION_TRANSITIONS[inv]

    for exp in ("PENDING", "APPROVED"):
        for code in ("user-denied", "user-cancelled", "path-conflict", "expired-approval"):
            f = Failure(owner="export", stage="publish", code=code, retryable=False)
            disp = map_error_to_disposition(f, investigation_state="WITNESSED", export_state=exp)
            assert disp.axis == "export"
            assert disp.target_state in ALLOWED_EXPORT_TRANSITIONS[exp]


# ---------------------------------------------------------------------------
# 5. Exclusive UUID4 Allocation, Event Log, Concurrency, Failures, Recovery
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_exclusive_run_allocation_permissions_and_isolation(tmp_path: Path) -> None:
    c1 = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
    c2 = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
    assert c1.run_id != c2.run_id
    assert c1.run_dir != c2.run_dir
    assert stat.S_IMODE(c1.run_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(c1.events_path.stat().st_mode) == 0o600

    # Advancing c1 does not affect c2
    transition(c1, 0, BeginIntentEvent())
    assert c1.state.investigation_state == "INTENT_PENDING"
    assert c2.state.investigation_state == "CREATED"
    assert c2.state.revision == 0

    # Duplicate explicit UUID allocation fails
    with pytest.raises(StateConflictError):
        allocate_run_dir(tmp_path, run_id=c1.run_id)

    # Symlink run_root rejected
    sym_root = tmp_path / "sym-runs"
    sym_root.symlink_to(tmp_path)
    with pytest.raises(PolicyViolationError):
        create_run(sym_root, case_id="booking-delta")


@pytest.mark.unit
def test_event_payload_safety_and_secret_rejection(tmp_path: Path) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta")
    with pytest.raises(SecretDetectedError):
        EvidenceEvent(
            seq=1,
            run_id=ctrl.run_id,
            utc="2026-12-13T08:00:00Z",
            monotonic_ms=10,
            actor="host",
            event_type="bad.secret",
            payload={"token": "gsk_supersecretvalue123456"},
        )

    with pytest.raises(ContractValidationError):
        EvidenceEvent(
            seq=1,
            run_id=ctrl.run_id,
            utc="2026-12-13T08:00:00Z",
            monotonic_ms=10,
            actor="host",
            event_type="bad.nul",
            payload={"msg": "abc\x00def"},
        )

    safe = make_safe_payload({"msg": "ERR gsk_supersecretvalue123456\n<script>"})
    ev = ctrl.append_event(event_type="diagnostic.note", actor="host", payload=safe)
    assert "gsk_" not in ev.payload["msg"]
    assert "<script>" not in ev.payload["msg"]


@pytest.mark.unit
def test_concurrent_duplicate_finalization_only_one_succeeds(tmp_path: Path) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
    for ev in (
        BeginIntentEvent(),
        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
        StartExploringEvent(),
        ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
        StartReplayEvent(),
        StartCheckingTestEvent(artifact_hash=H_ARTIFACT),
    ):
        transition(ctrl, ctrl.state.revision, ev)

    target_rev = ctrl.state.revision
    barrier = threading.Barrier(8)
    successes: list[RunState] = []
    conflicts: list[Exception] = []

    def _finalize() -> None:
        barrier.wait()
        try:
            res = transition(
                ctrl,
                target_rev,
                CompleteWitnessedEvent(
                    artifact_hash=H_ARTIFACT, verification=_make_verification(run_id=ctrl.run_id)
                ),
            )
            successes.append(res)
        except StateConflictError as exc:
            conflicts.append(exc)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_finalize) for _ in range(8)]
        for fut in futures:
            fut.result()

    assert len(successes) == 1
    assert len(conflicts) == 7
    assert ctrl.state.investigation_state == "WITNESSED"
    assert ctrl.state.revision == target_rev + 1

    events, _, _ = load_events(ctrl.run_dir)
    terminal_events = [
        e
        for e in events
        if e.event_type == "state.transition"
        and e.payload.get("to_investigation_state") == "WITNESSED"
    ]
    assert len(terminal_events) == 1


@pytest.mark.unit
def test_failed_disk_write_never_advances_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
    transition(ctrl, 0, BeginIntentEvent())
    raw_before = ctrl.events_path.read_bytes()

    def _boom_write(fd: int, data: bytes | memoryview) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr("focuswitness.evidence.os.write", _boom_write)
    with pytest.raises(IntegrityError):
        transition(
            ctrl,
            1,
            ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
        )

    assert ctrl.state.investigation_state == "INTENT_PENDING"
    assert ctrl.state.revision == 1
    assert ctrl.events_path.read_bytes() == raw_before


@pytest.mark.unit
def test_restore_run_recovers_last_durable_event_and_creates_linked_retry(tmp_path: Path) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
    transition(ctrl, 0, BeginIntentEvent())
    transition(
        ctrl,
        1,
        ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
    )

    # Cannot create linked retry before terminal state
    with pytest.raises(StateConflictError):
        create_linked_retry(tmp_path, ctrl)

    # Simulate abrupt crash mid-line after seq=2
    with ctrl.events_path.open("ab") as fh:
        fh.write(b'{"schema_version":1,"seq":3,"run_id":"truncated')

    # Strict load rejects unterminated tail
    with pytest.raises(IntegrityError):
        load_events(ctrl.run_dir, allow_partial_tail=False)

    # Recovery drops broken tail, restores INTENT_CONFIRMED rev=2, and lets run continue
    restored = restore_run(ctrl.run_dir, recover_partial_tail=True)
    assert restored.state.investigation_state == "INTENT_CONFIRMED"
    assert restored.state.revision == 2
    assert restored.next_seq == 3

    # Advance recovered run to terminal CANCELLED via record_error
    disp, cancelled = restored.record_error(KeyboardInterrupt())
    assert disp.target_state == "CANCELLED"
    assert cancelled.investigation_state == "CANCELLED"

    # Linked retry creates a fresh UUID4 directory linked to parent_run
    retry = create_linked_retry(tmp_path, restored)
    assert retry.run_id != restored.run_id
    assert retry.run_dir != restored.run_dir
    assert retry.state.parent_run == restored.run_id
    assert retry.state.revision == 0
    assert retry.state.investigation_state == "CREATED"
    assert (
        restore_run(restored.run_dir, recover_partial_tail=False).state.investigation_state
        == "CANCELLED"
    )


@pytest.mark.unit
def test_restore_run_rejects_corrupt_interior_or_tampered_transition(tmp_path: Path) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
    transition(ctrl, 0, BeginIntentEvent())

    # Tamper recorded summary in seq=1
    lines = ctrl.events_path.read_text(encoding="utf-8").splitlines()
    ev1 = parse_strict_json(lines[1])
    ev1["payload"]["to_investigation_state"] = "WITNESSED"
    lines[1] = canonical_json_bytes(ev1).decode("utf-8")
    ctrl.events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(IntegrityError):
        restore_run(ctrl.run_dir, recover_partial_tail=True)


# ---------------------------------------------------------------------------
# 6. CLI Entry Point & Help / JSON Mode
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_cli_help_json_and_usage_errors(tmp_path: Path) -> None:
    # Installed script works with --help
    script_path = Path(sys.executable).parent / "focuswitness"
    assert script_path.is_file()
    proc = subprocess.run(
        [str(script_path), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "focuswitness" in proc.stdout
    for cmd in (
        "author",
        "investigate",
        "fixtures",
        "doctor",
        "inspect",
        "verify",
        "check-export",
        "export",
        "evaluate",
    ):
        assert cmd in proc.stdout

    # The deferred benchmark engine gives a typed nonzero response after parsing.
    out = io.StringIO()
    err = io.StringIO()
    (tmp_path / "protocol.json").write_text('{"schema_version":1}')
    (tmp_path / "attempts.jsonl").write_bytes(b"")
    rc = cli.main(["--json", "evaluate", "--summarize", str(tmp_path)], stdout=out, stderr=err)
    assert rc == 7
    assert err.getvalue() == ""
    envelope = json.loads(out.getvalue())
    assert envelope["mode"] == "evaluate"
    assert envelope["status"] == "UNAVAILABLE"
    assert envelope["reason"] == "benchmark-engine-unavailable"
    assert envelope["details"]["attempts"] == 0

    # Missing subcommand returns usage error 2
    out2 = io.StringIO()
    err2 = io.StringIO()
    assert cli.main([], stdout=out2, stderr=err2) == 2
    assert out2.getvalue() == ""

    # Symlink run_root rejected cleanly
    sym_root = tmp_path / "sym"
    sym_root.symlink_to(tmp_path)
    out3 = io.StringIO()
    err3 = io.StringIO()
    assert (
        cli.main(["--json", "--run-root", str(sym_root), "doctor"], stdout=out3, stderr=err3) == 2
    )
    assert json.loads(out3.getvalue())["reason"] == "scope-denied"

    # Unknown flag in --json mode returns rc=2 and clean JSON envelope on stdout
    out4 = io.StringIO()
    err4 = io.StringIO()
    assert cli.main(["--json", "--unknown-flag"], stdout=out4, stderr=err4) == 2
    assert json.loads(out4.getvalue())["reason"] == "invalid-input"

    # Empty --run-root rejected cleanly
    out5 = io.StringIO()
    err5 = io.StringIO()
    assert cli.main(["--json", "--run-root", "", "doctor"], stdout=out5, stderr=err5) == 2
    assert json.loads(out5.getvalue())["reason"] == "invalid-input"


@pytest.mark.unit
def test_all_disallowed_export_edges_raise_state_conflict(tmp_path: Path) -> None:
    u_tx3 = "55555555-5555-4555-8555-555555555555"
    export_states = [
        "UNAVAILABLE",
        "PENDING",
        "APPROVED",
        "DENIED",
        "ERROR",
        "CANCELLED",
        "EXPORTED",
    ]
    export_targets = ["PENDING", "APPROVED", "EXPORTED", "DENIED", "CANCELLED", "ERROR"]

    def _ctrl_in_export_state(target_exp: str) -> RunController:
        ctrl = create_run(tmp_path, case_id="booking-delta", reference_requested=True)
        for ev in (
            BeginIntentEvent(),
            ConfirmIntentEvent(intent_hash=H_INTENT, consent_digest=H_CONSENT),
            StartExploringEvent(),
            ValidatePlanEvent(intent_hash=H_INTENT, plan_hash=H_PLAN),
            StartReplayEvent(),
            StartCheckingTestEvent(artifact_hash=H_ARTIFACT),
            CompleteWitnessedEvent(
                artifact_hash=H_ARTIFACT, verification=_make_verification(run_id=ctrl.run_id)
            ),
        ):
            transition(ctrl, ctrl.state.revision, ev)
        if target_exp == "UNAVAILABLE":
            return ctrl
        transition(
            ctrl, ctrl.state.revision, StageExportEvent(transaction=U_TX1, artifact_hash=H_ARTIFACT)
        )
        if target_exp == "PENDING":
            return ctrl
        if target_exp == "DENIED":
            transition(ctrl, ctrl.state.revision, DenyExportEvent(transaction=U_TX1))
            return ctrl
        if target_exp == "CANCELLED":
            transition(ctrl, ctrl.state.revision, CancelExportEvent(transaction=U_TX1))
            return ctrl
        transition(
            ctrl,
            ctrl.state.revision,
            ApproveExportEvent(
                approval=_make_approval(transaction=U_TX1, run_id=ctrl.run_id),
                now=T_NOW_OK,
            ),
        )
        if target_exp == "APPROVED":
            return ctrl
        if target_exp == "ERROR":
            transition(
                ctrl,
                ctrl.state.revision,
                FailExportEvent(transaction=U_TX1, reason="path-conflict"),
            )
            return ctrl
        transition(
            ctrl,
            ctrl.state.revision,
            CompleteExportEvent(
                export_result=_make_export_result(transaction=U_TX1, run_id=ctrl.run_id),
                now=T_NOW_OK,
            ),
        )
        return ctrl

    for src in export_states:
        for dst in export_targets:
            if dst in ALLOWED_EXPORT_TRANSITIONS[src]:
                continue
            ctrl = _ctrl_in_export_state(src)
            active_tx = ctrl.state.active_export_transaction or u_tx3
            event_map = {
                "PENDING": StageExportEvent(transaction=u_tx3, artifact_hash=H_ARTIFACT),
                "APPROVED": ApproveExportEvent(
                    approval=_make_approval(transaction=active_tx, run_id=ctrl.run_id),
                    now=T_NOW_OK,
                ),
                "EXPORTED": CompleteExportEvent(
                    export_result=_make_export_result(transaction=active_tx, run_id=ctrl.run_id),
                    now=T_NOW_OK,
                ),
                "DENIED": DenyExportEvent(transaction=active_tx),
                "CANCELLED": CancelExportEvent(transaction=active_tx),
                "ERROR": FailExportEvent(transaction=active_tx, reason="path-conflict"),
            }
            seq_before = ctrl.next_seq
            with pytest.raises(StateConflictError):
                transition(ctrl, ctrl.state.revision, event_map[dst])
            assert ctrl.next_seq == seq_before


@pytest.mark.unit
def test_restore_run_rejects_tampered_run_created_seq_gap_and_monotonic_regression(
    tmp_path: Path,
) -> None:
    # 1. Tampered run.created
    c1 = create_run(tmp_path, case_id="booking-delta")
    ev0 = parse_strict_json(c1.events_path.read_text(encoding="utf-8").splitlines()[0])
    ev0["payload"]["investigation_state"] = "WITNESSED"
    c1.events_path.write_text(canonical_json_bytes(ev0).decode("utf-8") + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        restore_run(c1.run_dir)

    # 2. Sequence gap
    c2 = create_run(tmp_path, case_id="booking-delta")
    transition(c2, 0, BeginIntentEvent())
    lines2 = c2.events_path.read_text(encoding="utf-8").splitlines()
    ev1 = parse_strict_json(lines2[1])
    ev1["seq"] = 2
    lines2[1] = canonical_json_bytes(ev1).decode("utf-8")
    c2.events_path.write_text("\n".join(lines2) + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        restore_run(c2.run_dir)

    # 3. Monotonic clock regression
    c3 = create_run(tmp_path, case_id="booking-delta")
    transition(c3, 0, BeginIntentEvent())
    lines3 = c3.events_path.read_text(encoding="utf-8").splitlines()
    ev0_3 = parse_strict_json(lines3[0])
    ev1_3 = parse_strict_json(lines3[1])
    ev0_3["monotonic_ms"] = 500
    ev1_3["monotonic_ms"] = 100
    lines3[0] = canonical_json_bytes(ev0_3).decode("utf-8")
    lines3[1] = canonical_json_bytes(ev1_3).decode("utf-8")
    c3.events_path.write_text("\n".join(lines3) + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        restore_run(c3.run_dir)

    # 4. Complete newline-terminated invalid tail is rejected even with recover_partial_tail=True
    c4 = create_run(tmp_path, case_id="booking-delta")
    with c4.events_path.open("ab") as fh:
        fh.write(b'{"tampered":true}\n')
    with pytest.raises(IntegrityError):
        restore_run(c4.run_dir, recover_partial_tail=True)


@pytest.mark.unit
@pytest.mark.parametrize("paired", [True, False])
def test_checked_mismatch_requires_verifier_and_evidence(paired: bool) -> None:
    state = _advance_to("CHECKING_TEST", reference_requested=paired)
    event_type = CompleteWitnessedEvent if paired else CompleteObservedMismatchEvent
    proof = _make_verification(
        verdict="WITNESSED" if paired else "OBSERVED_MISMATCH", reference_requested=paired
    )
    with pytest.raises(StateConflictError, match="requires VerificationResult"):
        transition(state, state.revision, event_type(artifact_hash=H_ARTIFACT))
    with pytest.raises(StateConflictError, match="verifier actor"):
        transition(
            state,
            state.revision,
            event_type(artifact_hash=H_ARTIFACT, verification=proof, actor="sdk"),
        )


@pytest.mark.unit
def test_recovery_keeps_newly_appended_durable_event(tmp_path: Path, monkeypatch) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta")
    durable = ctrl.events_path.read_bytes()
    ctrl.events_path.write_bytes(durable + b'{"partial":')
    read_snapshot = evidence._load_event_snapshot

    def interleave(*args, **kwargs):
        snapshot = read_snapshot(*args, **kwargs)
        ctrl.events_path.write_bytes(durable)
        transition(ctrl, 0, BeginIntentEvent())
        return snapshot

    monkeypatch.setattr(evidence, "_load_event_snapshot", interleave)
    with pytest.raises(IntegrityError, match="changed during recovery"):
        restore_run(ctrl.run_dir)
    monkeypatch.undo()
    assert restore_run(ctrl.run_dir).state.investigation_state == "INTENT_PENDING"


@pytest.mark.unit
@pytest.mark.parametrize("name", ["run.created", "state.transition"])
def test_diagnostic_writer_rejects_reserved_event_types(tmp_path: Path, name: str) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta")
    with pytest.raises(StateConflictError):
        ctrl.append_event(event_type=name)
    assert ctrl.next_seq == 1


@pytest.mark.unit
def test_restore_rejects_inconsistent_source_state(tmp_path: Path) -> None:
    ctrl = create_run(tmp_path, case_id="booking-delta")
    transition(ctrl, 0, BeginIntentEvent())
    created, changed = ctrl.events_path.read_text(encoding="utf-8").splitlines()
    event = json.loads(changed)
    event["payload"]["from_investigation_state"] = "EXPLORING"
    ctrl.events_path.write_text(created + "\n" + json.dumps(event) + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError, match="source state"):
        restore_run(ctrl.run_dir)
