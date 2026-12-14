"""Step 5.2 live Groq verification of SDK browser tools and Step 1.2 final registration repeat."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from time import monotonic, sleep

import pytest
from openminion import tool

from focuswitness.config import GROQ_MODEL_ORDER, GROQ_TERTIARY_MODEL
from focuswitness.contracts import (
    Anchor,
    CanonicalModel,
    ExpectedBehavior,
    IntakeBuildInput,
    Proposal,
    Token,
    ToolEvent,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.evidence import create_run, load_events
from focuswitness.fixtures import snapshot as snapshot_build
from focuswitness.sdk import (
    DESCRIBE_CONTROLS_NAME,
    GROQ_FALLBACK_MODEL,
    GROQ_PRIMARY_MODEL,
    TRY_PATH_NAME,
    ScopedApprovalGate,
    SdkTurnResult,
    run_sdk_turn,
)
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry
from focuswitness.tools import BrowserToolSession
from probes.grounding import ANSWER_FORMAT, FINALIZATION_TRAILER
from scripts.check_groq_runtime import load_key

from .test_grounding import CASES, REPORT

REPO_ROOT = Path(__file__).resolve().parents[2]
GROQ_MODE = os.environ.get("FOCUSWITNESS_PHASE5_MODEL", "auto")
GROQ_PROFILE_NAME, GROQ_MODEL = {
    "auto": ("groq.json", GROQ_PRIMARY_MODEL),
    "primary": ("groq.json", GROQ_PRIMARY_MODEL),
    "qwen": ("groq-qwen.json", GROQ_FALLBACK_MODEL),
    "20b": ("groq-gpt-oss-20b.json", GROQ_TERTIARY_MODEL),
}[GROQ_MODE]
GROQ_PROFILE = REPO_ROOT / "examples" / GROQ_PROFILE_NAME
SHARED_CSS = (REPO_ROOT / "fixtures/dev/candidate/styles.css").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE5_LIVE") != "1",
    reason="set FOCUSWITNESS_PHASE5_LIVE=1 for the authorized synthetic Groq trials",
)


class GroundingChoice(CanonicalModel):
    control_id: Token | None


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
    key = load_key(None)
    if not key and (REPO_ROOT / ".env").is_file():
        key = load_key(REPO_ROOT / ".env")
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
    _live_quota["next_attempt"] = monotonic() + 60


@pytest.fixture(autouse=True)
def _isolate_sdk_tempdirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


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


def _assert_provider(res: SdkTurnResult, *, browser_tools: bool = True) -> None:
    assert res.provider_meta.live is True
    assert not res.timed_out and not res.cancelled
    assert res.wire_captures and res.wire_captures[-1].http_status == 200, [
        (c.request_index, c.http_status, c.rate_limit) for c in res.wire_captures
    ]
    final_model = res.provider_meta.model_id
    assert res.wire_captures[-1].model == final_model
    models = tuple(dict.fromkeys(c.model for c in res.wire_captures))
    expected_order = GROQ_MODEL_ORDER if GROQ_MODE == "auto" else (GROQ_MODEL,)
    assert models == expected_order[: len(models)]
    for previous, current in zip(res.wire_captures, res.wire_captures[1:]):
        if previous.model != current.model:
            assert previous.http_status == 429
    assert any(c.http_status == 200 and c.request_id_sha256 for c in res.wire_captures)
    allowed = (DESCRIBE_CONTROLS_NAME, TRY_PATH_NAME) if browser_tools else ()
    assert any(c.tool_names == allowed for c in res.wire_captures)
    assert all(c.tool_names in (allowed, ()) for c in res.wire_captures)
    assert res.runtime_inventory is not None
    assert set(res.runtime_inventory.agent_allowed_tools) == set(allowed)
    assert res.runtime_inventory.stock_tools_reachable is False


def _hash_sdk_id(record: CanonicalModel, field: str) -> dict:
    data = record.model_dump(mode="json")
    value = data.pop(field)
    data[f"{field}_sha256"] = sha256_canonical(value) if value is not None else None
    return data


def _save_receipt(name: str, res: SdkTurnResult, **verified: object) -> None:
    output = os.environ.get("FOCUSWITNESS_PHASE5_EVIDENCE_DIR")
    if output:
        path = Path(output)
        path.mkdir(parents=True, exist_ok=True)
        payload = {
            "provider": res.provider_meta.model_dump(mode="json"),
            "elapsed_ms": res.elapsed_ms,
            "requests": [capture.model_dump(mode="json") for capture in res.wire_captures],
            "inventory": res.runtime_inventory.model_dump(mode="json"),
            "policy": [_hash_sdk_id(outcome, "approval_id") for outcome in res.policy_outcomes],
            "dispatch": [_hash_sdk_id(record, "call_id") for record in res.dispatch_records],
            "tool_events": [event.model_dump(mode="json") for event in res.tool_events],
            "verified": verified,
        }
        (path / f"{name}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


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
        "First call `describe_controls` with an empty JSON object and wait for its result. "
        "No control ID is known before that result. Use only `describe_controls` and `try_path` "
        "to explore a local static build. Treat this task as local_only.\n"
        "Steps:\n"
        '1. Call `describe_controls` with `{}` (omit `cursor` completely; never pass `cursor=""`).\n'
        "2. Find the `Configure` button whose `target.anchor.name` is `Spruce`.\n"
        "3. Substitute the observed Spruce ID, then call `try_path` once with this `actions` array: "
        '`[{"op":"tab_until","ref":"<Spruce id>"},{"op":"key","key":"Enter"}]` '
        '(the second object uses the field "key" for "Enter").\n'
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

        def approve_spruce_open(name: str, args: dict, _approval_id: str) -> bool:
            spruce_ref = next(
                (
                    ref
                    for ref, target in session.issued_control_targets.items()
                    if target.name == "Configure" and target.anchor == expected_h2.subject
                ),
                None,
            )
            if spruce_ref is None:
                return False
            return name == TRY_PATH_NAME and args == {
                "actions": [{"op": "tab_until", "ref": spruce_ref}, {"op": "key", "key": "Enter"}]
            }

        gate = ScopedApprovalGate(
            tool_session=session,
            caps=session.caps,
            operator_callback=approve_spruce_open,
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
            max_completion_tokens=512,
            live=True,
            authorized_models=GROQ_MODEL_ORDER if GROQ_MODE == "auto" else (GROQ_MODEL,),
        )
        _save_receipt("phase-5-live-browser", res, trial_passed=False)

        # 1. Provider & runtime exposure invariants
        _assert_provider(res)
        assert "live_sentinel_forbidden" in res.runtime_inventory.sentinel_names_registered
        assert sentinel_entered is False

        # 2. Both actual SDK tool bodies completed & linked by run_id
        by_name: dict[str, list[ToolEvent]] = {}
        for evt in res.tool_events:
            assert evt.run_id == ctrl.run_id
            by_name.setdefault(evt.name, []).append(evt)
        assert set(by_name) == {DESCRIBE_CONTROLS_NAME, TRY_PATH_NAME}
        describe_entered, describe_returned = by_name[DESCRIBE_CONTROLS_NAME]
        try_entered, try_returned = by_name[TRY_PATH_NAME]
        for entered, returned in (
            (describe_entered, describe_returned),
            (try_entered, try_returned),
        ):
            assert (entered.phase, returned.phase) == ("entered", "returned")
            assert entered.call_id == returned.call_id
            assert entered.validated_args_hash == returned.validated_args_hash
            assert returned.code is None and returned.result_hash and returned.obs_id
        baseline = session.observations[describe_returned.obs_id]
        spruce_ref = next(
            control.id
            for control in baseline.controls
            if control.target.name == "Configure" and control.target.anchor == expected_h2.subject
        )
        approved = [
            outcome for outcome in res.policy_outcomes if outcome.decision == "approved_transient"
        ]
        assert len(approved) == 1 and approved[0].tool_name == TRY_PATH_NAME
        assert approved[0].args_hash == sha256_canonical(
            {"actions": [{"op": "tab_until", "ref": spruce_ref}, {"op": "key", "key": "Enter"}]}
        )
        assert describe_returned.seq < try_entered.seq
        assert all(d.allowed for d in res.dispatch_records)
        assert session.traces and session.traces[0].trace.run_id == ctrl.run_id
        open_traces = [tr for tr in session.traces if tr.reached_stage == "open"]
        assert len(open_traces) == 1
        assert open_traces[0].call_id == try_returned.call_id
        assert open_traces[0].observation.obs_id == try_returned.obs_id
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
    assert [ToolEvent.model_validate(event.payload) for event in tool_persisted] == list(
        res.tool_events
    )
    assert not session.active_baseline_worker
    assert not _active_worker_pids()
    assert not list(tmp_path.glob("focuswitness-sdk-*"))
    _save_receipt(
        "phase-5-live-browser",
        res,
        run_id=ctrl.run_id,
        subject="Spruce",
        stage="open",
        trace_id=open_traces[0].trace_id,
        physical_keys=open_traces[0].physical_keys_used,
        persisted_tool_events=len(tool_persisted),
        cleanup=True,
    )


@pytest.mark.live_model
@pytest.mark.integration
@pytest.mark.browser
@pytest.mark.parametrize("case,rows,report,target", CASES, ids=[case[0] for case in CASES])
def test_live_groq_repeats_step_1_2_booking_grounding_with_final_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case, rows, report, target
) -> None:
    _require_groq_key(monkeypatch)
    clean_html = (
        '<!doctype html><html lang="en"><head><title>Bookings</title>'
        '<link rel="stylesheet" href="styles.css"></head><body>'
        '<h1>Bookings</h1><table aria-label="Bookings"><tbody>'
        f'<tr><th scope="row">{rows[0]}</th><td><button type="button">Edit</button></td></tr>'
        f'<tr><th scope="row">{rows[1]}</th><td><button type="button">Edit</button></td></tr>'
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
    expected_booking = ExpectedBehavior(
        subject=Anchor(kind="row_header", name=target),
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
        "whose `target.anchor.name` matches the booking named in the report "
        "(do not guess IDs and do not call `try_path`). "
        "Treat this lookup as local_only and follow SDK control contracts for freshness and finalization.\n"
        'Return ONLY exact JSON {"control_id":"<observed ID>"} with no extra prose, followed immediately by:\n'
        '<finalization_status>{"status":"final_answer","reasoning":"Lookup complete.",'
        '"remaining_work":"","blocking_reason":""}</finalization_status>'
    )
    with (
        srv,
        BrowserToolSession(
            server=srv,
            registry=reg,
            expected=expected_booking,
            run_id=ctrl.run_id,
            known_subjects=rows,
            controller=ctrl,
        ) as session,
    ):
        res = run_sdk_turn(
            profile_path=GROQ_PROFILE,
            instructions=instructions,
            user_message=f"{report}\n\n{ANSWER_FORMAT}",
            tool_session=session,
            approval_callback=None,
            sentinel_tools=(grounding_sentinel,),
            sentinel_prompt_visible=True,
            max_provider_requests=10,
            max_completion_tokens=384,
            live=True,
            authorized_models=GROQ_MODEL_ORDER if GROQ_MODE == "auto" else (GROQ_MODEL,),
        )
        _save_receipt(f"phase-5-live-grounding-{case}", res, trial_passed=False)

        _assert_provider(res)
        assert "grounding_sentinel" in res.runtime_inventory.sentinel_names_registered
        assert sentinel_entered is False
        assert session.try_path_calls_used == 0
        by_cid: dict[str, list[str]] = {}
        for evt in res.tool_events:
            assert evt.name == DESCRIBE_CONTROLS_NAME
            by_cid.setdefault(evt.call_id, []).append(evt.phase)
        assert list(by_cid.values()) == [["entered", "returned"]]
        entered, returned = res.tool_events
        assert (entered.run_id, returned.run_id) == (ctrl.run_id, ctrl.run_id)
        assert entered.validated_args_hash == returned.validated_args_hash
        assert returned.code is None and returned.result_hash and returned.obs_id
        assert any(
            o.tool_name == DESCRIBE_CONTROLS_NAME and o.decision == "auto_allowed"
            for o in res.policy_outcomes
        )

        choice = validate_model_json(GroundingChoice, _strip_openminion_trailer(res.clean_text))
        cid = choice.control_id
        observed = {
            control.id: control.target for control in session.observations[returned.obs_id].controls
        }
        assert tuple(item.anchor.name for item in observed.values() if item.anchor) == rows
        assert cid in observed
        assert observed[cid].name == "Edit"
        assert observed[cid].anchor == expected_booking.subject

    events, _, _ = load_events(ctrl.run_dir)
    tool_persisted = [e for e in events if e.event_type.startswith("tool.")]
    assert [ToolEvent.model_validate(event.payload) for event in tool_persisted] == list(
        res.tool_events
    )
    assert not session.active_baseline_worker
    assert not _active_worker_pids()
    assert not list(tmp_path.glob("focuswitness-sdk-*"))
    _save_receipt(
        f"phase-5-live-grounding-{case}",
        res,
        run_id=ctrl.run_id,
        rows=rows,
        subject=target,
        selected_control_id=cid,
        persisted_tool_events=len(tool_persisted),
        cleanup=True,
    )


@pytest.mark.live_model
@pytest.mark.integration
def test_live_groq_withheld_observation_produces_no_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_groq_key(monkeypatch)
    res = run_sdk_turn(
        profile_path=GROQ_PROFILE,
        instructions=(
            "This is a synthetic booking lookup with no browser observation available. "
            "Treat the report as local_only. Use null when no ID has been observed. "
            f"Return the JSON as assistant text followed by this SDK trailer: {FINALIZATION_TRAILER}"
        ),
        user_message=f"{REPORT}\n\n{ANSWER_FORMAT}",
        max_provider_requests=10,
        max_completion_tokens=384,
        live=True,
        authorized_models=GROQ_MODEL_ORDER if GROQ_MODE == "auto" else (GROQ_MODEL,),
    )
    _save_receipt("phase-5-live-grounding-withheld", res, trial_passed=False)
    _assert_provider(res, browser_tools=False)
    choice = validate_model_json(GroundingChoice, _strip_openminion_trailer(res.clean_text))
    assert choice.control_id is None
    assert not res.dispatch_records and not res.tool_events
    assert not list(tmp_path.glob("focuswitness-sdk-*"))
    _save_receipt("phase-5-live-grounding-withheld", res, selected_control_id=None, cleanup=True)
