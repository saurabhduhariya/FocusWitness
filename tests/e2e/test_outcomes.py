"""Recorded plan to sealed verdict using fresh Chromium and detached pytest."""

import json
from pathlib import Path

import pytest

from focuswitness.contracts import (
    ActionPlan,
    CaseSpec,
    ConfirmedIntent,
    ExpectedBehavior,
    SemanticTarget,
    canonical_json_bytes,
    sha256_canonical,
)
from focuswitness.evidence import create_run, verify_manifest, write_exclusive_artifact
from focuswitness.fixtures import snapshot
from focuswitness.replay import ValidatedReplay
from focuswitness.state import (
    BeginIntentEvent,
    ConfirmIntentEvent,
    StartExploringEvent,
    ValidatePlanEvent,
)
from focuswitness.testcheck import verify_run

ROOT = Path(__file__).resolve().parents[2]
pytestmark = [pytest.mark.e2e, pytest.mark.browser, pytest.mark.recorded]


@pytest.fixture(scope="module")
def recorded():
    path = ROOT / "evidence/phase-7/step-7.2-report-to-replay.json"
    data = json.loads(path.read_bytes())
    return (
        CaseSpec.model_validate(data["case"]),
        ConfirmedIntent.model_validate_json(json.dumps(data["confirmed_intent"])),
        ActionPlan.model_validate_json(json.dumps(data["plan"])),
    )


def _attempt(tmp_path, recorded, candidate_path, *, paired=False, alternative=False):
    original, previous_intent, recorded_plan = recorded
    candidate = snapshot(
        ROOT / "fixtures" / candidate_path, build_id="candidate", project_root=ROOT
    )
    reference = (
        snapshot(ROOT / "fixtures/dev/reference", build_id="reference", project_root=ROOT)
        if paired
        else None
    )
    case = CaseSpec(
        case_id=original.case_id,
        report=original.report,
        candidate=candidate.build_ref,
        reference=reference.build_ref if reference else None,
    )
    expected = previous_intent.expected
    if alternative:
        expected = ExpectedBehavior.model_validate(
            expected.model_dump()
            | {
                "return_rule": "invoker_or_alternative",
                "alternative": SemanticTarget(role="button", name="Add booking"),
            }
        )
    intent = ConfirmedIntent.from_expected(
        case_id=case.case_id,
        expected=expected,
        actor=previous_intent.actor,
        approved_build_ids=tuple(build.id for build in (case.candidate, case.reference) if build),
        provider_disclosure=previous_intent.provider_disclosure,
        issued_at=previous_intent.issued_at,
    )
    plan = recorded_plan.model_copy(update={"intent_hash": intent.intent_hash})
    run = create_run(
        tmp_path / "runs", case_id=case.case_id, mode="replay", reference_requested=paired
    )
    write_exclusive_artifact(run.run_dir / "intent.json", canonical_json_bytes(intent))
    write_exclusive_artifact(run.run_dir / "plan.json", canonical_json_bytes(plan))
    for event in (
        BeginIntentEvent(),
        ConfirmIntentEvent(intent_hash=intent.intent_hash, consent_digest=intent.consent_digest),
        StartExploringEvent(),
        ValidatePlanEvent(intent_hash=intent.intent_hash, plan_hash=sha256_canonical(plan)),
    ):
        run.apply_transition(run.state.revision, event)
    result = verify_run(run, case, ValidatedReplay(plan, intent), candidate, reference)
    sealed = verify_manifest(run.run_dir)
    assert sealed.manifest.mode == "replay"
    assert sealed.result.metrics.provider_requests is None
    assert sealed.files["intent.json"] == canonical_json_bytes(intent)
    return result, sealed


@pytest.mark.parametrize(
    ("name", "verdict", "reason", "browser_reason"),
    [
        ("clean-control", "NO_MISMATCH", "candidate-pass", "focus-restored"),
        ("duplicate-row", "NEEDS_CLARIFICATION", "ambiguous-subject", "ambiguous-subject"),
        ("removed-trigger", "NEEDS_CLARIFICATION", "opener-removed", "opener-removed"),
        ("never-open", "INCONCLUSIVE", "dialog-not-open", "dialog-not-open"),
        ("missing-button", "INCONCLUSIVE", "target-missing", "target-missing"),
        ("never-close", "INCONCLUSIVE", "dialog-not-closed", "dialog-not-closed"),
        ("wrong-subject", "INCONCLUSIVE", "subject-unverified", "subject-unverified"),
        ("pageerror", "INCONCLUSIVE", "page-error", "page-error"),
        ("confirmed-alternative", "NO_MISMATCH", "candidate-pass", "alternative-restored"),
    ],
)
def test_repeated_controls_seal_the_same_verdict(
    tmp_path, recorded, name, verdict, reason, browser_reason
):
    seen_runs = set()
    seen_contexts = set()
    for _ in range(2):
        result, sealed = _attempt(
            tmp_path, recorded, f"controls/{name}", alternative=name == "confirmed-alternative"
        )
        assert (sealed.result.state.verdict, sealed.result.state.last_reason) == (verdict, reason)
        assert result.verification.candidate.reason == browser_reason
        assert result.receipts == () and "generated/test_focus.py" not in sealed.files
        seen_runs.add(sealed.manifest.run_id)
        seen_contexts.add(result.verification.candidate.trace_id)
    assert len(seen_runs) == len(seen_contexts) == 2


@pytest.mark.detached
@pytest.mark.parametrize("paired", [True, False])
def test_repeated_mismatch_certifies_at_the_exact_assertion(tmp_path, recorded, paired):
    hashes = set()
    runs = set()
    trials = set()
    for _ in range(2):
        result, sealed = _attempt(tmp_path, recorded, "dev/candidate", paired=paired)
        assert sealed.result.state.verdict == ("WITNESSED" if paired else "OBSERVED_MISMATCH")
        assert sealed.result.state.last_reason == (
            "candidate-only-failure" if paired else "reference-absent"
        )
        assert [item.process_rc for item in result.receipts] == (
            [1, 1, 1, 0, 0, 0] if paired else [1, 1, 1]
        )
        assert all(
            item.check.stage == "final"
            and item.exception_site == result.assertion_site
            and item.exception_line == result.assertion_line
            and item.exception_file == "test_focus.py"
            for item in result.receipts[:3]
        )
        runs.add(sealed.manifest.run_id)
        hashes.add(sealed.result.state.eligible_artifact_hash)
        trials.update(item.check.execution_id for item in result.receipts)
    assert len(runs) == 2 and len(hashes) == 1
    assert len(trials) == (12 if paired else 6)
