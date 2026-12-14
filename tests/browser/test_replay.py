"""Step 7.1 replay against independently authored fixture expectations."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

import pytest

from focuswitness.browser import BrowserWorkerClient
from focuswitness.contracts import (
    ActionPlan,
    Anchor,
    BrowserObservation,
    CaseSpec,
    CompiledNavigationAction,
    ConfirmedIntent,
    ControlObservation,
    ExpectedBehavior,
    ProviderDisclosure,
    SemanticTarget,
    SubjectBinding,
    canonical_json_bytes,
)
from focuswitness.errors import BrowserBoundaryError, ContractValidationError, PolicyViolationError
from focuswitness.fixtures import snapshot
from focuswitness.replay import run_build, validate
from focuswitness.verdict import finalize, preclassify

ROOT = Path(__file__).resolve().parents[2]
ORACLE = json.loads((ROOT / "cases/oracle/step31_matrix.json").read_text())["variants"]
BASELINE = ORACLE[0]
STAMP = "2026-12-14T12:00:00Z"
pytestmark = pytest.mark.browser


def _button(name, anchor=None):
    return SemanticTarget(role="button", name=name, anchor=anchor)


def _control(control_id, target):
    return ControlObservation(
        id=control_id, target=target, visible=True, enabled=True, focused=False, matches=1
    )


def _grounded_plan(case, row, *, dismissal="escape", reported_wrong=None, alternative=None):
    subject = Anchor(kind=row["subject_kind"], name=row["subject_name"])
    trigger = _button(row["trigger_name"], subject)
    dismiss = _button(row["dismiss_name"], Anchor(kind="dialog_name", name=row["dialog_name"]))
    expected = ExpectedBehavior(
        subject=subject,
        trigger_name=trigger.name,
        activation="Enter",
        dialog_name=row["dialog_name"],
        dismissal=dismissal,
        dismiss_name=dismiss.name if dismissal == "button" else None,
        return_rule="invoker_or_alternative" if alternative else "invoker",
        alternative=alternative,
        reported_wrong=reported_wrong,
        confirmed_at=STAMP,
    )
    builds = (case.candidate.id, case.reference.id) if case.reference else (case.candidate.id,)
    intent = ConfirmedIntent.from_expected(
        case_id=case.case_id,
        expected=expected,
        actor="human",
        approved_build_ids=builds,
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
        trigger=trigger,
        dialog_name=row["dialog_name"],
        subject_proof="heading_exact_subject",
        before=(CompiledNavigationAction(op="tab_until", target=trigger),),
        activate="Enter",
        inside=(CompiledNavigationAction(op="tab_until", target=dismiss),)
        if dismissal == "button"
        else (),
        dismiss="Space" if dismissal == "button" else "Escape",
        dismiss_target=dismiss if dismissal == "button" else None,
        evidence_ids=("obs_initial", "obs_open"),
    )
    ledger = (
        BrowserObservation(
            obs_id="obs_initial",
            snapshot_id="snap_initial",
            stage="initial",
            controls=(_control("ctrl_trigger", trigger),),
            active="body",
            inside_dialog=False,
            complete=True,
        ),
        BrowserObservation(
            obs_id="obs_open",
            snapshot_id="snap_open",
            stage="open",
            controls=(_control("ctrl_dismiss", dismiss),),
            active=dismiss,
            dialog=plan.dialog_name,
            inside_dialog=True,
            complete=True,
            subject_binding=SubjectBinding(
                kind=plan.subject_proof, observed_name=subject.name, subject=subject.name
            ),
        ),
    )
    return plan, ledger, intent


def _case(build, reference=None):
    return CaseSpec(
        case_id="step-71",
        report="Focus should return after dismissing the dialog.",
        candidate=build.build_ref,
        reference=reference.build_ref if reference else None,
    )


def _replay(build, *, row=BASELINE, alternative=None, reported_wrong=None, dismissal="escape"):
    case = _case(build)
    plan = validate(
        *_grounded_plan(
            case, row, dismissal=dismissal, reported_wrong=reported_wrong, alternative=alternative
        )
    )
    return run_build(plan, build, case=case, role="candidate", run_id=str(uuid.uuid4()))


@pytest.mark.parametrize("row", ORACLE, ids=[row["variant_id"] for row in ORACLE])
def test_replay_fixture_oracle(row):
    build = snapshot(ROOT / row["build_root"], build_id=row["variant_id"], project_root=ROOT)
    alternative = _button(row["alternative_name"]) if row["alternative_name"] else None
    replay = _replay(build, row=row, alternative=alternative)
    assert (replay.result.status, replay.result.stage, replay.result.reason) == (
        row["expected_outcome"],
        row["expected_failed_stage"] or "final",
        row["expected_reason"],
    )
    assert replay.trace and replay.trace.build_hash == build.build_ref.tree_hash
    if replay.result.status in ("PASS", "FOCUS_MISMATCH", "REMOVED"):
        assert replay.trace.complete and not replay.trace.faults
        stages = {event.stage: event for event in replay.trace.events}
        assert stages["activate"].active.name == row["trigger_name"]
        assert stages["activate"].active.anchor.name == row["subject_name"]
        assert stages["open"].subject_binding.subject == row["subject_name"]
        assert stages["open"].inside
        assert stages["dismiss"].inside and stages["dismiss"].key == "Escape"
        assert stages["closed"].visible_dialog is None and not stages["closed"].inside
        assert replay.samples[-1].elapsed_ms >= 200
        assert replay.samples[-1].invoker_connected == row["expected_invoker_connected"]
    else:
        assert not replay.trace.complete
        assert not replay.samples


CORPUS_TRUTH = json.loads((ROOT / "evidence/fixtures/step-3.2-corpus-truth.json").read_text())[
    "cases"
]


@pytest.mark.parametrize("record", CORPUS_TRUTH, ids=[record["case_id"] for record in CORPUS_TRUTH])
def test_replay_sealed_corpus_pair(record):
    case_id = record["case_id"]
    intake = json.loads((ROOT / "cases" / record["split"] / f"{case_id}.json").read_text())
    expected = json.loads((ROOT / "cases/oracle" / f"{case_id}.json").read_text())["expected"]
    candidate = snapshot(
        ROOT / intake["candidate"]["root"], build_id="candidate", project_root=ROOT
    )
    reference = snapshot(
        ROOT / intake["reference"]["root"], build_id="reference", project_root=ROOT
    )
    case = _case(candidate, reference)
    row = {
        "subject_kind": expected["subject"]["kind"],
        "subject_name": expected["subject"]["name"],
        "trigger_name": expected["trigger_name"],
        "dialog_name": expected["dialog_name"],
        "dismiss_name": "Close" if expected["dismissal"] == "button" else "Cancel",
    }
    wrong = (
        SemanticTarget.model_validate(expected["reported_wrong"])
        if expected["reported_wrong"]
        else None
    )
    compiled = validate(
        *_grounded_plan(case, row, dismissal=expected["dismissal"], reported_wrong=wrong)
    )
    run_id = str(uuid.uuid4())
    for kind, build in (("candidate", candidate), ("reference", reference)):
        actual = run_build(compiled, build, case=case, role=kind, run_id=run_id)
        want = record[kind]
        assert (actual.result.status, actual.result.stage, actual.result.reason) == (
            want["status"],
            want["stage"],
            want["reason"],
        )
        if expected_focus := want.get("active"):
            assert actual.result.actual.name == expected_focus["name"]
            assert actual.result.actual.anchor.name == expected_focus["context"]


def test_wrong_opener_aborts_before_activation():
    build = snapshot(ROOT / "fixtures/dev/reference", build_id="reference", project_root=ROOT)
    case = _case(build)
    plan, ledger, intent = _grounded_plan(case, BASELINE)
    plan = plan.model_copy(update={"before": (CompiledNavigationAction(op="key", key="Tab"),)})
    result = run_build(
        validate(plan, {page.obs_id: page for page in ledger}, intent),
        build,
        case=case,
        role="candidate",
        run_id=str(uuid.uuid4()),
    )
    assert (result.result.status, result.result.stage, result.result.reason) == (
        "UNREACHED",
        "activate",
        "off-target-activation",
    )
    assert result.trace and not any(event.stage == "activate" for event in result.trace.events)


def test_pair_uses_fresh_contexts_and_named_wrong_destination():
    candidate = snapshot(ROOT / "fixtures/dev/candidate", build_id="candidate", project_root=ROOT)
    reference = snapshot(ROOT / "fixtures/dev/reference", build_id="reference", project_root=ROOT)
    case = _case(candidate, reference)
    wrong = _button("Edit", Anchor(kind="row_header", name="Alpha"))
    plan, ledger, intent = _grounded_plan(case, BASELINE, dismissal="button", reported_wrong=wrong)
    compiled = validate(plan, ledger, intent)
    run_id = str(uuid.uuid4())
    before = canonical_json_bytes(intent)
    failed = run_build(compiled, candidate, case=case, role="candidate", run_id=run_id)
    passed = run_build(compiled, reference, case=case, role="reference", run_id=run_id)
    assert failed.result.status == "FOCUS_MISMATCH" and failed.result.actual == wrong
    assert passed.result.status == "PASS" and passed.result.actual == plan.trigger
    assert failed.trace.context_id != passed.trace.context_id
    assert failed.trace.run_id == passed.trace.run_id == run_id
    assert failed.trace.build_hash != passed.trace.build_hash
    assert all(
        next(
            event for event in run.trace.events if event.stage == "dismiss" and event.key == "Space"
        )
        for run in (failed, passed)
    )
    assert canonical_json_bytes(intent) == before
    decision = preclassify(intent, failed, True, passed, run_id=run_id, plan=plan, case=case)
    assert decision.disposition == "eligible_pair"
    pending = finalize(decision, ())
    assert (pending.verdict, pending.reason) == ("INCONCLUSIVE", "export-disagreement")
    if destination := os.environ.get("FOCUSWITNESS_PHASE72_TRACE"):
        Path(destination).write_bytes(
            canonical_json_bytes(
                {
                    "mode": "replay",
                    "case": case,
                    "confirmed_intent": intent,
                    "plan": plan,
                    "candidate_trace": failed.trace,
                    "reference_trace": passed.trace,
                    "replay_disposition": decision.disposition,
                    "finalization_without_detached_checks": pending,
                }
            )
        )
    if destination := os.environ.get("FOCUSWITNESS_PHASE7_EVIDENCE"):
        Path(destination).write_bytes(
            canonical_json_bytes(
                {
                    "mode": "replay",
                    "intent_hash": intent.intent_hash,
                    "cases": {
                        role: {
                            "result": run.result,
                            "trace": run.trace,
                            "samples": run.samples,
                            "physical_keys_used": run.physical_keys_used,
                        }
                        for role, run in (("candidate", failed), ("reference", passed))
                    },
                }
            )
        )
    reported_elsewhere = _button("Add booking")
    different = _replay(candidate, reported_wrong=reported_elsewhere)
    assert different.result.reason == "different-mismatch"
    assert different.result.actual == wrong
    with pytest.raises(PolicyViolationError):
        run_build(compiled, candidate, case=case, role="reference", run_id=run_id)
    unavailable = run_build(compiled, None, case=case, role="reference", run_id=run_id)
    assert unavailable.result.reason == "reference-invalid"
    assert unavailable.result.build_hash == reference.build_ref.tree_hash


@pytest.mark.parametrize(
    "change,reason",
    [
        ("dialog.hidden = true; dialog.close();", "focus-restored"),
        ("invokerButton.replaceWith(invokerButton.cloneNode(true));", "identity-unstable"),
        (
            "const other = findTrigger('Alpha'); let n = 0; setInterval(() => (n++ % 2 ? invokerButton : other).focus(), 30);",
            "identity-unstable",
        ),
    ],
)
def test_close_and_focus_identity_guards(tmp_path, change, reason):
    target = tmp_path / "variant"
    shutil.copytree(ROOT / "fixtures/dev/reference", target)
    app = target / "app.js"
    script = app.read_text()
    if reason == "focus-restored":
        script = script.replace("dialog.close();", change)
    else:
        script = script.replace("invokerButton.focus();", change)
    app.write_text(script)
    build = snapshot(target, build_id="variant", project_root=tmp_path)
    outcome = _replay(build)
    assert outcome.result.reason == reason
    assert outcome.result.status == ("PASS" if reason == "focus-restored" else "ERROR")


def test_crash_preserves_specific_reference_failure(monkeypatch):
    candidate = snapshot(ROOT / "fixtures/dev/candidate", build_id="candidate", project_root=ROOT)
    reference = snapshot(ROOT / "fixtures/dev/reference", build_id="reference", project_root=ROOT)
    case = _case(candidate, reference)

    def crash(*_args, **_kwargs):
        raise BrowserBoundaryError("Injected worker crash", stage="closed", code="page-crash")

    monkeypatch.setattr(BrowserWorkerClient, "replay", crash)
    plan = validate(*_grounded_plan(case, BASELINE))
    outcome = run_build(plan, reference, case=case, role="reference", run_id=str(uuid.uuid4()))
    assert (outcome.result.status, outcome.result.stage, outcome.result.reason) == (
        "ERROR",
        "closed",
        "page-crash",
    )
    assert outcome.result.build_hash == reference.build_ref.tree_hash


def test_validation_requires_exact_same_stage_evidence():
    build = snapshot(ROOT / "fixtures/dev/reference", build_id="reference", project_root=ROOT)
    plan, (initial, opened), intent = _grounded_plan(_case(build), BASELINE, dismissal="button")
    with pytest.raises(ContractValidationError):
        validate(plan, (initial,), intent)
    with pytest.raises(ContractValidationError):
        validate(plan, (initial, opened, opened), intent)
    with pytest.raises(ContractValidationError, match="ledger key"):
        validate(plan, {"foreign-id": initial, opened.obs_id: opened}, intent)
    with pytest.raises(ContractValidationError):
        validate(plan.model_copy(update={"intent_hash": "a" * 64}), (initial, opened), intent)
    with pytest.raises(ContractValidationError, match="referenced open observations"):
        validate(plan.model_copy(update={"inside": plan.before}), (initial, opened), intent)
    with pytest.raises(ContractValidationError):
        validate(plan, (initial, opened.model_copy(update={"controls": initial.controls})), intent)
