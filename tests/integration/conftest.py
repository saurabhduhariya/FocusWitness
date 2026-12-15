"""Synthetic Phase 9 fixtures based on the reviewed replay and detached receipts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from focuswitness import evidence
from focuswitness.contracts import (
    ActionPlan,
    CaseSpec,
    CompiledNavigationAction,
    ConfirmedIntent,
    VerificationResult,
    canonical_json_bytes,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.export import render
from focuswitness.fixtures import snapshot
from focuswitness.replay import ValidatedReplay
from focuswitness.state import (
    BeginIntentEvent,
    CompleteObservedMismatchEvent,
    CompleteWitnessedEvent,
    ConfirmIntentEvent,
    StartCheckingTestEvent,
    StartExploringEvent,
    StartReplayEvent,
    ValidatePlanEvent,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def sealed_fixture(tmp_path):
    """Construct valid typed storage inputs. No browser or provider is invoked here."""
    recorded = json.loads((ROOT / "evidence/phase-7/step-7.2-report-to-replay.json").read_bytes())
    detached = json.loads((ROOT / "evidence/phase-8/step-8.2-first-witness.json").read_bytes())

    def make(*, paired=True, extra_tab=False, source_override=None):
        case = validate_model_json(CaseSpec, json.dumps(recorded["case"]))
        intent = validate_model_json(ConfirmedIntent, json.dumps(recorded["confirmed_intent"]))
        plan = validate_model_json(ActionPlan, json.dumps(recorded["plan"]))
        if not paired:
            case = case.model_copy(update={"reference": None})
            intent = ConfirmedIntent.from_expected(
                case_id=case.case_id,
                expected=intent.expected,
                actor=intent.actor,
                approved_build_ids=(case.candidate.id,),
                provider_disclosure=intent.provider_disclosure,
                issued_at=intent.issued_at,
            )
        if extra_tab:
            plan = plan.model_copy(
                update={
                    "before": (CompiledNavigationAction(op="key", key="Tab"), *plan.before),
                }
            )
        plan = plan.model_copy(update={"intent_hash": intent.intent_hash})
        source = (
            render(intent, ValidatedReplay(plan, intent))
            if source_override is None
            else source_override
        )
        digest = sha256_bytes(source)
        run = evidence.create_run(
            tmp_path / "runs",
            case_id=case.case_id,
            mode="mock",
            reference_requested=paired,
        )
        plan_hash = sha256_canonical(plan)
        old = detached["verification"]
        values = dict(old, run_id=run.run_id, plan_hash=plan_hash, reference_requested=paired)
        if not paired:
            values.update(reference=None, verdict="OBSERVED_MISMATCH", reason="reference-absent")
        binding = {"run_id": run.run_id, "intent_hash": intent.intent_hash, "plan_hash": plan_hash}
        receipt_record = dict(
            detached["certification"], artifact_hash=digest, run_id=run.run_id, trials=[]
        )
        for trial in detached["certification"]["trials"][: 6 if paired else 3]:
            receipt_record["trials"].append(
                dict(
                    trial,
                    check=dict(trial["check"], file_hash=digest, binding=binding),
                )
            )
        values["checks"] = [trial["check"] for trial in receipt_record["trials"]]
        for role in ("candidate", "reference") if paired else ("candidate",):
            values[role] = dict(
                values[role], binding=binding, trace_id=recorded[f"{role}_trace"]["context_id"]
            )
        verification = validate_model_json(VerificationResult, canonical_json_bytes(values))
        for group in ("generated", "checks", "traces"):
            (run.run_dir / group).mkdir(mode=0o700)
        files = {
            "intent.json": canonical_json_bytes(intent),
            "plan.json": canonical_json_bytes(plan),
            "generated/test_focus.py": source,
            "checks/receipts.json": canonical_json_bytes(receipt_record),
            "verification.json": canonical_json_bytes(verification),
        }
        for role in ("candidate", "reference") if paired else ("candidate",):
            files[f"traces/{role}.json"] = canonical_json_bytes(
                dict(recorded[f"{role}_trace"], run_id=run.run_id)
            )
        for name, data in files.items():
            evidence.write_exclusive_artifact(run.run_dir / name, data)
        terminal = CompleteWitnessedEvent if paired else CompleteObservedMismatchEvent
        for event in (
            BeginIntentEvent(),
            ConfirmIntentEvent(
                intent_hash=intent.intent_hash, consent_digest=intent.consent_digest
            ),
            StartExploringEvent(),
            ValidatePlanEvent(intent_hash=intent.intent_hash, plan_hash=plan_hash),
            StartReplayEvent(),
            StartCheckingTestEvent(artifact_hash=digest),
            terminal(artifact_hash=digest, verification=verification),
        ):
            run.apply_transition(run.state.revision, event)

        manifests = {
            f"{role}_manifest": snapshot(
                ROOT / "fixtures/dev" / role,
                build_id=getattr(case, role).id,
                project_root=ROOT,
            ).manifest
            for role in ("candidate", "reference")
            if paired or role == "candidate"
        }
        evidence.finalize(run, case=case, **manifests)
        return run.run_dir

    return make
