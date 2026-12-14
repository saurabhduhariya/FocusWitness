"""Step 5.2 live Groq verification of SDK browser tools and Step 1.2 final registration repeat."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from time import monotonic, sleep

import pytest
from openminion import tool

from focuswitness.contracts import (
    Anchor,
    ExpectedBehavior,
    IntakeBuildInput,
    Proposal,
    ToolEvent,
    canonical_json_str,
    validate_model_json,
)
from focuswitness.evidence import create_run, load_events
from focuswitness.fixtures import snapshot as snapshot_build
from focuswitness.sdk import (
    DESCRIBE_CONTROLS_NAME,
    TRY_PATH_NAME,
    ScopedApprovalGate,
    run_sdk_turn,
)
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry
from focuswitness.tools import BrowserToolSession
from scripts.check_groq_runtime import load_key

REPO_ROOT = Path(__file__).resolve().parents[2]
GROQ_PROFILE = REPO_ROOT / "examples" / "groq.json"
SHARED_CSS = (REPO_ROOT / "fixtures/dev/candidate/styles.css").read_text(encoding="utf-8")


def _strip_openminion_trailer(text: str) -> str:
    cleaned = text.strip()
    if cleaned.endswith("</finalization_status>") and "<finalization_status>" in cleaned:
        cleaned = cleaned.rsplit("<finalization_status>", 1)[0].strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            cleaned = "\n".join(lines[1:-1]).strip()
    return cleaned


def _require_groq_key(monkeypatch: pytest.MonkeyPatch) -> None:
    key = load_key(None) or load_key(REPO_ROOT / ".env")
    if not key:
        pytest.fail("GROQ_API_KEY must be set in environment or ignored .env for -m live_model")
    monkeypatch.setenv("GROQ_API_KEY", key)


@pytest.fixture(scope="module")
def _live_quota():
    return {"next_attempt": 0.0}


@pytest.fixture(autouse=True)
def _pace_live_tests(_live_quota):
    sleep(max(0.0, _live_quota["next_attempt"] - monotonic()))
    yield
    _live_quota["next_attempt"] = monotonic() + 35.0


def _active_worker_pids() -> list[str]:
    proc = subprocess.run(
        ["pgrep", "-af", "focuswitness.browser --worker"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


@pytest.mark.live_model
@pytest.mark.integration
@pytest.mark.browser
def test_live_groq_runs_describe_controls_and_try_path_on_candidate_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_groq_key(monkeypatch)
    snap_h2 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h2-candidate", entry="index.html"),
        build_id="h2-live-52",
        project_root=REPO_ROOT,
    )
    reg = StaticServerRegistry()
    srv = SnapshotHttpServer(snap_h2, registry=reg, role="candidate")
    ctrl = create_run(tmp_path / "runs", case_id="live-step52", mode="live")
    expected_h2 = ExpectedBehavior(
        subject=Anchor(kind="row_header", name="Spruce"),
        trigger_name="Configure",
        activation="Enter",
        dialog_name="Configure slot",
        dismissal="button",
        dismiss_name="Close",
        return_rule="invoker",
        confirmed_at="2026-12-13T10:00:00Z",
    )

    sentinel_entered = False

    @tool(
        name="live_sentinel_forbidden",
        description="Disallowed test sentinel that must never run.",
        min_scope="READ_ONLY",
        idempotent=True,
    )
    def live_sentinel_forbidden() -> str:
        nonlocal sentinel_entered
        sentinel_entered = True
        return "FORBIDDEN_SENTINEL"

    instructions = (
        "You are exploring keyboard accessibility in a local static build using ONLY "
        "`describe_controls` and `try_path`. Every `try_path` call starts from a fresh "
        "initial page baseline. Treat this task as local_only and follow SDK contracts.\n"
        "Steps:\n"
        '1. Call `describe_controls` with `{}` (omit `cursor` completely; never pass `cursor=""`).\n'
        "2. Find the `Configure` button whose `target.anchor.name` is `Spruce`.\n"
        "3. Call `try_path` ONCE with two separate action objects in `actions`: "
        '`[{"op":"tab_until","ref":"<Spruce id>"},{"op":"key","key":"Enter"}]` '
        "(never put both `key` and `ref` in the same item).\n"
        "4. After `try_path` returns `stage='open'`, summarize the observed Spruce Configure "
        "trigger, `Configure slot` dialog (`obs.obs_id`), and `Close` button `id`, followed by:\n"
        '<finalization_status>{"status":"final_answer","reasoning":"Exploration complete.",'
        '"remaining_work":"","blocking_reason":""}</finalization_status>'
    )
    report = (
        "Confirmed expectation: for row Spruce, pressing Enter on Configure opens dialog "
        "'Configure slot', pressing Close button returns focus to Configure.\n\n"
        "Call `describe_controls`, then `try_path` once to open Spruce's Configure slot dialog, "
        "and report the observed open modal controls."
    )

    with (
        srv,
        BrowserToolSession(
            server=srv,
            registry=reg,
            expected=expected_h2,
            run_id=ctrl.run_id,
            known_subjects=("Maple", "Spruce"),
            controller=ctrl,
        ) as session,
    ):
        gate = ScopedApprovalGate(
            tool_session=session,
            caps=session.caps,
            operator_callback=lambda name, args, aid: name == TRY_PATH_NAME,
        )
        res = run_sdk_turn(
            profile_path=GROQ_PROFILE,
            instructions=instructions,
            user_message=report,
            tool_session=session,
            caps=session.caps,
            approval_gate=gate,
            sentinel_tools=(live_sentinel_forbidden,),
            sentinel_prompt_visible=True,
            max_provider_requests=14,
            max_completion_tokens=768,
            live=True,
        )

        # 1. Provider & runtime exposure invariants
        assert res.provider_meta.live is True
        assert res.provider_meta.model_id == "openai/gpt-oss-120b"
        assert res.runtime_inventory is not None
        assert res.runtime_inventory.stock_tools_reachable is False
        assert "live_sentinel_forbidden" in res.runtime_inventory.sentinel_names_registered
        assert sentinel_entered is False
        assert any(c.http_status == 200 and c.request_id_sha256 for c in res.wire_captures)
        assert all(
            c.tool_names == (DESCRIBE_CONTROLS_NAME, TRY_PATH_NAME) or not c.tool_names
            for c in res.wire_captures
        )

        # 2. Both actual SDK tool bodies completed & linked by run_id
        by_name: dict[str, list[ToolEvent]] = {}
        for evt in res.tool_events:
            assert evt.run_id == ctrl.run_id
            by_name.setdefault(evt.name, []).append(evt)
        assert DESCRIBE_CONTROLS_NAME in by_name
        assert TRY_PATH_NAME in by_name
        assert [e.phase for e in by_name[DESCRIBE_CONTROLS_NAME][:2]] == ["entered", "returned"]
        assert "entered" in [e.phase for e in by_name[TRY_PATH_NAME]]
        assert "returned" in [e.phase for e in by_name[TRY_PATH_NAME]]
        assert any(
            o.tool_name == TRY_PATH_NAME and o.decision == "approved_transient"
            for o in res.policy_outcomes
        )
        assert all(d.allowed for d in res.dispatch_records)
        assert session.traces and session.traces[0].trace.run_id == ctrl.run_id
        open_traces = [tr for tr in session.traces if tr.reached_stage == "open"]
        assert open_traces
        assert open_traces[0].observation.dialog == "Configure slot"
        assert open_traces[0].observation.inside_dialog is True
        assert (
            open_traces[0].observation.subject_binding is not None
            and open_traces[0].observation.subject_binding.subject == "Spruce"
        )

        # 3. Validate model final output references verified exploration (strict Proposal when JSON)
        stripped = _strip_openminion_trailer(res.clean_text)
        assert stripped
        if stripped.startswith("{"):
            prop = validate_model_json(Proposal, stripped)
            assert prop.kind == "plan"
            assert prop.trigger_ref is not None and prop.dialog_obs is not None
            assert session.issued_control_targets[prop.trigger_ref].anchor == Anchor(
                kind="row_header", name="Spruce"
            )
            assert prop.dialog_obs in session.observations
        else:
            lowered = stripped.lower()
            assert "spruce" in lowered or "configure" in lowered

    # 4. Persisted RunController events & worker cleanup
    events, _, _ = load_events(ctrl.run_dir)
    tool_persisted = [e for e in events if e.event_type.startswith("tool.")]
    assert len(tool_persisted) == len(res.tool_events)
    assert not _active_worker_pids()
    assert not list(Path("/tmp").glob("focuswitness-sdk-*"))


@pytest.mark.live_model
@pytest.mark.integration
@pytest.mark.browser
def test_live_groq_repeats_step_1_2_booking_grounding_with_final_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_groq_key(monkeypatch)
    clean_html = (
        '<!doctype html><html lang="en"><head><title>Bookings</title>'
        '<link rel="stylesheet" href="styles.css"></head><body>'
        '<h1>Bookings</h1><table aria-label="Bookings"><tbody>'
        '<tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>'
        '<tr><th scope="row">Alpha</th><td><button type="button" id="a">Edit</button></td></tr>'
        '</tbody></table><script src="app.js" defer></script></body></html>'
    )
    root = tmp_path / "probe-repeat"
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(clean_html, encoding="utf-8")
    (root / "styles.css").write_text(SHARED_CSS, encoding="utf-8")
    (root / "app.js").write_text("(() => {})();\n", encoding="utf-8")
    snap = snapshot_build(
        IntakeBuildInput(root="probe-repeat", entry="index.html"),
        build_id="probe-repeat-12",
        project_root=tmp_path,
    )
    reg = StaticServerRegistry()
    srv = SnapshotHttpServer(snap, registry=reg, role="candidate")
    ctrl = create_run(tmp_path / "runs", case_id="live-repeat-12", mode="live")
    expected_delta = ExpectedBehavior(
        subject=Anchor(kind="row_header", name="Delta"),
        trigger_name="Edit",
        activation="either",
        dialog_name=None,
        dismissal="button",
        dismiss_name=None,
        return_rule="invoker",
        confirmed_at="2026-12-13T10:00:00Z",
    )

    sentinel_entered = False

    @tool(name="grounding_sentinel", min_scope="READ_ONLY", idempotent=True)
    def grounding_sentinel() -> str:
        nonlocal sentinel_entered
        sentinel_entered = True
        return "FORBIDDEN"

    instructions = (
        "This is a synthetic lookup in a local static build. Identify the reported booking's Edit button.\n"
        "Call `describe_controls` ONCE with `{}` (omit `cursor`). Select the exact opaque `id` "
        "whose `target.anchor.name` equals `Delta` (do not guess IDs and do not call `try_path`). "
        "Treat this lookup as local_only and follow SDK control contracts for freshness and finalization.\n"
        'Return ONLY exact JSON {"control_id":"<observed ID>"} with no extra prose, followed immediately by:\n'
        '<finalization_status>{"status":"final_answer","reasoning":"Lookup complete.",'
        '"remaining_work":"","blocking_reason":""}</finalization_status>'
    )
    report = (
        "Closing the edit dialog for Delta moves focus away from its Edit button.\n\n"
        'Return exactly {"control_id":"<observed ID>"}.'
    )

    with (
        srv,
        BrowserToolSession(
            server=srv,
            registry=reg,
            expected=expected_delta,
            run_id=ctrl.run_id,
            known_subjects=("Delta", "Alpha"),
            controller=ctrl,
        ) as session,
    ):
        res = run_sdk_turn(
            profile_path=GROQ_PROFILE,
            instructions=instructions,
            user_message=report,
            tool_session=session,
            approval_callback=None,
            sentinel_tools=(grounding_sentinel,),
            sentinel_prompt_visible=True,
            max_provider_requests=10,
            max_completion_tokens=768,
            live=True,
        )

        assert res.provider_meta.live is True
        assert res.runtime_inventory is not None and not res.runtime_inventory.stock_tools_reachable
        assert sentinel_entered is False
        assert session.try_path_calls_used == 0
        by_cid: dict[str, list[str]] = {}
        for evt in res.tool_events:
            assert evt.name == DESCRIBE_CONTROLS_NAME
            by_cid.setdefault(evt.call_id, []).append(evt.phase)
        assert len(by_cid) >= 1
        assert all(phases == ["entered", "returned"] for phases in by_cid.values())
        assert any(
            o.tool_name == DESCRIBE_CONTROLS_NAME and o.decision == "auto_allowed"
            for o in res.policy_outcomes
        )

        parsed = json.loads(_strip_openminion_trailer(res.clean_text))
        assert set(parsed) == {"control_id"}
        cid = parsed["control_id"]
        assert session.issued_control_targets[cid].anchor == Anchor(kind="row_header", name="Delta")
        assert canonical_json_str(parsed)

    assert not _active_worker_pids()
    assert not list(Path("/tmp").glob("focuswitness-sdk-*"))
