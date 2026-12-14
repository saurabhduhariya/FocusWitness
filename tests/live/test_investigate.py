"""Focused host/model/browser qualification for Step 6.2."""

import os
import time
from pathlib import Path

import pytest

from focuswitness.contracts import Anchor, CaseSpec, IntentDraft, canonical_json_bytes
from focuswitness.evidence import create_run, load_events
from focuswitness.fixtures import snapshot
from focuswitness.intent import confirm, load_confirmed
from focuswitness.investigate import investigate

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.live_model
@pytest.mark.browser
@pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE6_LIVE") != "1", reason="explicit live opt-in"
)
@pytest.mark.parametrize("ambiguous", [False, True], ids=["new-cancel", "ambiguous"])
def test_live_grounded_proposal(tmp_path, phase6_groq, ambiguous):
    profile, models = phase6_groq
    if ambiguous:
        source = ROOT / "fixtures/heldout/h5-candidate"
        report = "Escape should return focus to Bramble's Inspect button."
        draft = IntentDraft(
            subject=Anchor(kind="row_header", name="Bramble"),
            trigger_name="Inspect",
            activation="either",
            dismissal="escape",
            return_rule="invoker",
        )
    else:
        source = tmp_path / "approved-static"
        source.mkdir()
        for asset in (ROOT / "fixtures/heldout/h2-candidate").iterdir():
            body = (
                asset.read_text(encoding="utf-8")
                .replace("Spruce", "Tamarack")
                .replace("Maple", "Larch")
            )
            if asset.suffix == ".html":
                body = body.replace(">Close</button>", ">Cancel</button>")
            (source / asset.name).write_text(body, encoding="utf-8")
        report = "After opening Tamarack's configuration with Enter, cancel from inside the dialog."
        draft = IntentDraft(
            subject=Anchor(kind="row_header", name="Tamarack"),
            trigger_name="Configure",
            activation="Enter",
            dismissal="button",
            return_rule="invoker",
        )
    build = snapshot(source, build_id="candidate", project_root=source.parent)
    case = CaseSpec(case_id="phase-six", candidate=build.build_ref, report=report)
    run = create_run(tmp_path / "runs", case_id=case.case_id)
    confirmed = confirm(
        case,
        profile,
        run,
        supplied_draft=draft,
        allow_fallback=len(models) > 1,
        ask=lambda _: "yes",
        show=lambda _: None,
    )
    assert confirmed is not None
    result = investigate(
        case, confirmed, time.monotonic() + 160, run=run, candidate=build, profile=profile
    )
    events, _, _ = load_events(run.run_dir)
    evidence_dir = os.environ.get("FOCUSWITNESS_PHASE6_EVIDENCE_DIR")
    if evidence_dir:
        output = Path(evidence_dir)
        output.mkdir(parents=True, exist_ok=True)
        selected = [
            event.model_dump(mode="json")
            for event in events
            if event.event_type.startswith(("exploration.", "tool."))
        ]
        (output / ("ambiguous.json" if ambiguous else "new-cancel.json")).write_bytes(
            canonical_json_bytes(
                {
                    "schema_version": 1,
                    "intent_hash": confirmed.intent_hash,
                    "result": result,
                    "events": selected,
                }
            )
        )

    assert load_confirmed(case, run) == confirmed
    sdk_receipts = [event.payload for event in events if event.event_type == "exploration.sdk"]
    assert sdk_receipts and sdk_receipts[-1]["http_ok"], (
        result.reason,
        [event.event_type for event in events],
    )
    assert sdk_receipts[-1]["mode"] == "live"
    assert set(sdk_receipts[-1]["models"]) <= set(models)
    assert sdk_receipts[-1]["provider_request_digests"]
    observations = [
        event.payload for event in events if event.event_type == "exploration.observation"
    ]
    if ambiguous:
        assert run.state.investigation_state == "NEEDS_CLARIFICATION", result
        assert result.reason == "ambiguous-subject" and result.question
        assert not (run.run_dir / "plan.json").exists()
        assert not any(
            event.event_type == "tool.entered" and event.payload["name"] == "try_path"
            for event in events
        )
        assert any(control["matches"] > 1 for obs in observations for control in obs["controls"])
    else:
        assert run.state.investigation_state == "PLAN_VALIDATED", result
        assert result.plan is not None and result.plan.intent_hash == confirmed.intent_hash
        assert result.plan.trigger.anchor.name == "Tamarack"
        assert result.plan.dismiss_target.name == "Cancel"
        assert (run.run_dir / "plan.json").read_bytes() == canonical_json_bytes(result.plan)
        assert set(result.evidence_ids) == {obs["obs_id"] for obs in observations}
        prefix = next(event.payload for event in events if event.event_type == "exploration.prefix")
        returned = [event.payload for event in events if event.event_type == "tool.returned"]
        assert any(
            tool["name"] == "try_path"
            and tool["obs_id"] == prefix["obs_id"]
            and tool["call_id"] == prefix["call_id"]
            for tool in returned
        )
        assert {obs["stage"] for obs in observations} == {"initial", "open"}
        assert all(
            control["target"]["name"] != "Cancel"
            for obs in observations
            if obs["stage"] == "initial"
            for control in obs["controls"]
        )
