"""Offline input, rendering and orchestration contracts for the terminal workspace."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from rich.cells import cell_len

from focuswitness.cli import build_parser, main
from focuswitness.evidence import EvidenceEvent
from focuswitness.testcheck import _launch
from focuswitness.tui.app import DEMO, OFFLINE, RECORDING, Workspace, read_run
from focuswitness.tui.reports import benchmarks
from focuswitness.tui.terminal import frame
from focuswitness.tui.views import VERDICTS, Progress, aligned_events, safe, text

pytestmark = pytest.mark.unit


@pytest.fixture
def workspace(tmp_path):
    app = Workspace(build_parser().parse_args(["tui", "--run-root", str(tmp_path / "runs")]))
    yield app
    app.close()


@pytest.fixture
def recorded():
    return read_run(DEMO)


def rendered(app, width=78, height=24):
    rows = ["".join(segment.text for segment in row) for row in frame(app, width, height)]
    assert len(rows) == height
    assert all(cell_len(row) <= width for row in rows)
    return "\n".join(rows)


def wait(app, *, prompt=False, step=None):
    limit = time.monotonic() + 6
    while time.monotonic() < limit:
        app.tick()
        ready = (
            app.prompt is not None
            if prompt
            else app.setup_step == step
            if step
            else app.job is None
        )
        if ready:
            return
        time.sleep(0.01)
    pytest.fail("TUI worker did not reach expected state")


def enter(app, value):
    for char in value:
        app.handle(char)
    app.handle("enter")


def test_dashboard_startup_is_keyless(workspace, monkeypatch):
    from focuswitness import sdk

    def forbidden(**_options):
        pytest.fail("Provider was called by the dashboard")

    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sdk, "run_sdk_turn", forbidden)
    # The environment probe uses the real offline CLI interface in this test.
    output = io.StringIO()
    assert main(["tui", "--plain"], stdin=io.StringIO(), stdout=output) == 0
    assert "0.1.26" in output.getvalue()
    assert "gemini-3.5-flash-lite" in output.getvalue()
    assert "Investigations & evidence" in output.getvalue()
    assert "Quick-start demonstration" in output.getvalue()
    assert "WORKSPACE" in output.getvalue() and "RESOURCES" in output.getvalue()
    assert "\x1b" not in output.getvalue()
    workspace.handle("down")
    workspace.handle("enter")
    assert workspace.screen == "library"
    workspace.handle("esc")
    workspace.handle("4")
    wait(workspace)
    assert workspace.screen == "recorded"
    assert RECORDING in rendered(workspace)
    assert "Event 9/9 · Complete" in rendered(workspace)
    assert "Expected behavior" in rendered(workspace)
    workspace.handle("r")
    workspace.handle("right")
    assert "Event 1/9" in rendered(workspace)
    workspace.handle(" ")
    workspace.tick(time.monotonic() + 1)
    assert workspace.recorded_index == 2
    workspace.handle(" ")
    assert workspace.play_at is None
    workspace.handle("1")
    assert "WITNESSED" in rendered(workspace)
    workspace.handle("esc")
    assert workspace.screen == "recorded"
    workspace.handle("?")
    assert "Keyboard help" in rendered(workspace)
    workspace.handle("esc")
    assert workspace.screen == "recorded"
    workspace.handle("esc")
    assert workspace.screen == "dashboard"
    assert RECORDING not in rendered(workspace)


def test_dashboard_groups_and_highlights_across_terminal_sizes(workspace):
    for width, height in ((52, 22), (78, 24), (118, 36)):
        visible = rendered(workspace, width, height)
        assert visible.index("WORKSPACE") < visible.index("New investigation")
        assert visible.index("RESOURCES") < visible.index("Quick-start demonstration")
        assert "Workspace readiness" in visible and "Quick start" in visible
        assert "Evaluation dashboard" not in visible and "SDK engineering findings" not in visible
        assert visible.count("›") == 1
        assert "› 1  New investigation" in visible
    wide_header = next(
        line for line in rendered(workspace, 118, 36).splitlines() if "WORKSPACE" in line
    )
    assert wide_header.index("WORKSPACE") < wide_header.index("Workspace readiness")


def test_project_insights_preserve_both_reports(workspace):
    workspace.handle("5")
    assert workspace.screen == "insights"
    assert "Evaluation dashboard" in rendered(workspace)
    assert "SDK engineering findings" in rendered(workspace)
    workspace.handle("enter")
    assert "20/24" in rendered(workspace)
    workspace.handle("esc")
    workspace.handle("tab")
    workspace.handle("enter")
    assert "Tested with OpenMinion 0.1.26" in rendered(workspace)
    workspace.handle("esc")
    workspace.handle("esc")
    assert "› 5  Project insights" in rendered(workspace)


def test_recorded_pipeline_does_not_invent_tools_or_usage(recorded, workspace):
    progress = Progress()
    for event in recorded.bundle.events:
        progress.apply(event)
    assert progress.state == "WITNESSED"
    assert progress.stages == {
        0: "done",
        1: "done",
        2: "active",
        3: "done",
        5: "done",
        6: "done",
        7: "active",
    }
    assert progress.starts is progress.http is progress.tool_completions is None
    assert progress.prompt_tokens is progress.completion_tokens is None
    assert "Evidence sealed" not in [note for _, note in progress.activity]
    workspace.view, workspace.mode, workspace.screen = recorded, RECORDING, "recorded"
    workspace.recorded_index = len(recorded.bundle.events)
    screen = rendered(workspace)
    assert "Evidence seal" in screen and "provider telemetry unavailable" in screen.lower()


def test_live_metrics_are_based_on_actual_receipt_shapes(recorded):
    progress = Progress()
    seed = recorded.bundle.events[0]

    def apply(kind, **payload):
        event = EvidenceEvent.model_validate(
            seed.model_dump() | {"event_type": kind, "payload": payload}
        )
        progress.apply(event)

    apply("exploration.sdk-diagnostic", category="request-started")
    assert progress.starts == 1 and progress.http is None
    apply("exploration.wire", http_status=200, prompt_tokens=12, completion_tokens=0)
    apply("tool.entered", name="describe_controls")
    assert progress.tool_completions is None
    apply("tool.returned", name="describe_controls", obs_id="obs_001")
    assert progress.tool_completions == 1 and progress.stages[2] == "done"
    assert (progress.http, progress.prompt_tokens, progress.completion_tokens) == (1, 12, 0)
    apply("exploration.sdk-diagnostic", category="request-started")
    apply("exploration.wire", http_status=503, prompt_tokens=None, completion_tokens=None)
    assert (progress.starts, progress.http, progress.prompt_tokens) == (2, 2, None)


def test_compare_real_recorded_evidence_and_missing_reference(recorded, workspace):
    workspace.view = recorded
    workspace.screen = "compare"
    screen = rendered(workspace)
    assert "FOCUS MISMATCH" in screen and "PASS" in screen
    assert "Alpha" in screen and "Delta" in screen and "dismissed" in screen
    assert "Confirmed target" in screen and "wrong-focus" in screen
    workspace.screen = "trace"
    assert "navigate" in rendered(workspace) and "Space" in rendered(workspace)
    workspace.screen = "controls"
    assert "No SDK observation pages" in rendered(workspace)
    workspace.screen = "compare"
    recorded.verified = recorded.verified.model_copy(update={"reference": None})
    recorded.traces["reference"] = None
    result = recorded.bundle.result
    recorded.bundle = replace(
        recorded.bundle,
        result=result.model_copy(
            update={"state": result.state.model_copy(update={"reference_requested": False})}
        ),
    )
    assert "Missing reference" in rendered(workspace)
    assert "Unavailable" in rendered(workspace)
    assert "Missing reference" in rendered(workspace, 49, 42)


@pytest.mark.parametrize("status", tuple(VERDICTS))
def test_verdict_presentation_never_claims_certification_without_evidence(
    status, recorded, workspace
):
    workspace.view = recorded
    workspace.screen = "result"
    state = recorded.bundle.result.state
    # Presentation variants only. The real witness above came through verify_manifest.
    recorded.bundle = replace(
        recorded.bundle,
        result=recorded.bundle.result.model_copy(
            update={"state": state.model_copy(update={"investigation_state": status})}
        ),
        files=recorded.bundle.files if status == "WITNESSED" else {},
    )
    visible = rendered(workspace, 118, 36)
    assert status in visible
    if status == "WITNESSED":
        assert "3 candidate focus failures · 3 reference passes" in visible
        assert "final · focus-return-v1 · line 785" in visible
        assert "FOCUS MISMATCH" not in visible
        details = next(action for name, action in workspace.actions() if name == "Evidence details")
        details()
        inventory = rendered(workspace, 118, 36)
        assert "generated/test_focus.py" in inventory
        assert state.eligible_artifact_hash not in inventory
        workspace.handle("2")
        assert state.eligible_artifact_hash in rendered(workspace, 118, 36)
        workspace.handle("esc")
        workspace.handle("1")
        assert "No SDK observation pages" in rendered(workspace)
    else:
        assert "Test  Certified" not in visible


def test_unsealed_and_corrupt_bundles_do_not_offer_export(workspace, tmp_path):
    from shutil import copytree

    from focuswitness._cli_assets import recorded_path

    with recorded_path(DEMO) as source:
        copytree(source, tmp_path / "tampered")
    (tmp_path / "tampered" / "generated" / "test_focus.py").write_text("raise SystemExit(99)\n")
    for name in ("tampered", "missing"):
        workspace.load(str(tmp_path / name))
        wait(workspace)
        assert workspace.screen == "result" and workspace.view is None
        assert "Verified bundle unavailable" in rendered(workspace)
        assert not workspace.actions()


def test_live_cancellation_seals_and_reaps_worker_without_provider(workspace):
    workspace.demo_live()
    wait(workspace, step="consent")
    assert "Authorize hosted disclosure" in rendered(workspace)
    assert "Supplied draft" in rendered(workspace)
    workspace.handle("?")
    workspace.handle("esc")
    assert "Authorize hosted disclosure" in rendered(workspace)
    workspace.handle("3")
    assert "fixture:dev/candidate" in rendered(workspace)
    workspace.handle("esc")
    job = workspace.job
    workspace.handle("esc")
    wait(workspace)
    assert not job.thread.is_alive()
    workspace.load(str(workspace.run_dir))
    wait(workspace)
    assert workspace.view.status == "CANCELLED"
    assert all(not event.event_type.endswith(".wire") for event in workspace.view.bundle.events)


def test_cancel_kills_detached_worker(tmp_path):
    from threading import Event, Timer

    cancelled = Event()
    satisfied = tmp_path / "completed"
    timer = Timer(0.2, cancelled.set)
    timer.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            _launch(
                [
                    sys.executable,
                    "-c",
                    "import time; time.sleep(4); open('completed', 'w').close()",
                ],
                tmp_path,
                {},
                5,
                cancel_event=cancelled,
            )
    finally:
        timer.cancel()
        timer.join()
    assert not satisfied.exists()


@pytest.mark.parametrize("approve", [False, True])
def test_export_uses_separate_trusted_approval(workspace, recorded, tmp_path, approve):
    workspace.view, workspace.screen = recorded, "result"
    workspace.export(str(tmp_path / "test_focus.py"))
    wait(workspace, prompt=True)
    displayed = rendered(workspace)
    assert "Type yes to approve this file and destination" in displayed
    assert str(tmp_path / "test_focus.py") in "".join(displayed.split())
    destination = tmp_path / "test_focus.py"
    assert not destination.exists()
    enter(workspace, "yes" if approve else "no")
    wait(workspace)
    if approve:
        assert destination.read_bytes() == recorded.artifact
    else:
        assert not destination.exists()
    assert workspace.view.bundle.manifest == recorded.bundle.manifest


def test_terminal_controls_and_markup_remain_inert(workspace):
    malicious = "[bold]Label[/bold]\x1b]52;c;c2VjcmV0\x07\x1b[2J\u202e\x9b\x00"
    assert safe(malicious).strip() == "[bold]Label[/bold]"
    assert safe("gsk_" + "syntheticplaceholder") == "[redacted credential-shaped text]"
    assert text(malicious).spans == []
    workspace.notice = malicious
    assert "[bold]Label[/bold]" in rendered(workspace, 49, 20)
    assert "\x1b" not in rendered(workspace, 49, 20)
    for width, height in [(48, 20), (78, 24), (118, 36)]:
        for screen in ("setup", "verify", "evaluation", "findings", "diagnostics", "help"):
            workspace.screen = screen
            rendered(workspace, width, height)


def test_evaluation_projection_matches_archived_reporting():
    for view in benchmarks():
        for name, sha in view.sources.items():
            assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == sha
        source = next(Path(name) for name in view.sources if name.endswith("summary.json"))
        summary = json.loads(source.read_bytes())
        audit = json.loads(source.with_name("audit.json").read_bytes())
        groups = (*summary["by_arm"].values(), summary["reordered_author_controls"])
        scores = tuple(
            tuple(group["correct_disposition"][field] for field in ("numerator", "denominator"))
            for group in groups
        )
        assert view.groups == scores
        assert view.sealed == (
            sum(attempt["sealed"] for attempt in audit["attempts"]),
            summary["scheduled"],
        )
        assert view.reorder_survived == sum(
            group["reorder_portability"]["numerator"] for group in groups[:3]
        )
        assert view.false_witnesses == tuple(
            sum(group["false_witness_rate"][field] for group in groups)
            for field in ("numerator", "denominator")
        )
        assert (view.requests, view.http_200, view.http_503) == (
            audit["wire_requests"],
            audit["http_statuses"]["200"],
            audit["http_statuses"]["503"],
        )
        if view.starts is not None:
            assert (
                view.starts
                == json.loads(source.with_name("operations.json").read_bytes())["request_starts"]
            )


def test_cli_json_contract_is_unchanged(workspace, capsys):
    assert main(["inspect", "--json", str(DEMO)]) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply.keys() == {
        "schema_version",
        "mode",
        "run_id",
        "status",
        "reason",
        "paths",
        "verdict",
        "details",
    }
    assert (reply["mode"], reply["verdict"], reply["details"]["test_status"]) == (
        "recorded",
        "WITNESSED",
        "verified",
    )
    assert main(["tui", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "invalid-input"


def test_recording_opens_while_local_diagnostics_are_waiting(workspace):
    from focuswitness.cli import CommandResult

    def wait_for_cancellation(job):
        job.cancelled.wait(5)
        return CommandResult(130, "CANCELLED", "user-cancelled")

    workspace.start("doctor", wait_for_cancellation)
    workspace.handle("2")
    workspace.handle("1")
    wait(workspace)
    assert workspace.screen == "recorded"
    assert workspace.health_job.thread.is_alive()


@pytest.mark.browser
@pytest.mark.detached
@pytest.mark.parametrize("reordered", [False, True])
def test_ui_requests_fresh_offline_browser_verification(workspace, recorded, reordered):
    command = "check-export" if reordered else "verify"
    workspace.replay(command, recorded.source, reordered=reordered)
    deadline = time.monotonic() + 45
    while workspace.job is not None and time.monotonic() < deadline:
        workspace.tick()
        time.sleep(0.025)
    assert workspace.job is None
    assert workspace.view is not None and workspace.view.status == "WITNESSED"
    assert workspace.view.bundle.manifest.parent == recorded.bundle.manifest.run_id
    assert workspace.view.artifact == recorded.artifact
    assert "FRESH OFFLINE REPLAY" in rendered(workspace)
    assert workspace.view.reorder_checked is reordered
    assert ("Reorder portability" in rendered(workspace, 118, 36)) is reordered
    events = [message for _, message in workspace.progress.activity]
    assert "Candidate dialog dismissed" in events
    assert "Reference dialog dismissed" in events
    assert "Detached Playwright check · reference 3 · pass" in events


def test_saved_run_browser_verifies_and_distinguishes_bad_entries(workspace):
    from shutil import copytree
    from uuid import uuid4

    from focuswitness._cli_assets import recorded_path

    root = workspace.options.run_root
    root.mkdir()
    with recorded_path(DEMO) as source:
        copytree(source, root / source.name)
        invalid = root / str(uuid4())
        copytree(source, invalid)
        (invalid / "generated" / "test_focus.py").write_text("raise SystemExit(99)\n")
        (root / str(uuid4())).mkdir()
        (root / str(uuid4())).symlink_to(source, target_is_directory=True)
    workspace.handle("2")
    workspace.library_job.thread.join(timeout=6)
    workspace.tick()
    visible = rendered(workspace, 118, 36)
    assert "Verified" in visible and "WITNESSED" in visible
    assert "Invalid" in visible and "Incomplete" in visible
    assert len(workspace.saved_runs) == 3
    workspace.handle("3")
    wait(workspace)
    assert RECORDING in rendered(workspace)


def test_trace_alignment_preserves_unmatched_navigation_and_final_assertion(recorded, workspace):
    candidate, reference = recorded.traces.values()
    shortened = reference.model_copy(update={"events": reference.events[:1] + reference.events[2:]})
    pairs = list(aligned_events(candidate, shortened))
    assert pairs[1][0].stage == "navigate" and pairs[1][1] is None
    assert pairs[-1][0].stage == pairs[-1][1].stage == "final"
    workspace.view = recorded
    workspace.mode = RECORDING
    workspace.screen = "trace"
    visible = rendered(workspace, 78, 24)
    assert "First divergence" in visible and "Final assertion" in visible
    assert "Space" in visible
    workspace.handle("1")
    assert "Trace timestamps" in rendered(workspace)
    assert "+ 0." in rendered(workspace)


def test_offline_progress_tracks_local_work_without_provider_metrics(workspace):
    workspace.begin_progress(OFFLINE)
    progress = workspace.progress
    progress.stages.update({0: "done", 3: "done", 5: "active"})
    progress.replay_status["candidate"] = "FOCUS_MISMATCH"
    progress.detached["candidate"] = 2
    visible = rendered(workspace)
    assert "Saved plan validation" in visible and "Candidate replay  FOCUS MISMATCH" in visible
    assert "2 candidate · 0 reference" in visible
    assert "Request starts" not in visible and "Explore keyboard" not in visible
    assert "Certified" not in visible
    workspace.next_mode = "LIVE"
    assert "Request starts" in rendered(workspace)


def begin_setup(workspace):
    workspace.handle("1")
    assert workspace.screen == "setup"
    assert "Choose a source" in rendered(workspace)


def replace_input(workspace, value):
    workspace.prompt.value = value
    workspace.prompt.cursor = len(value)
    workspace.handle("enter")


def test_setup_inputs_wrap_use_example_and_keep_values_on_back(workspace):
    begin_setup(workspace)
    assert "Try the booking example" in rendered(workspace)
    assert "Uses the bundled builds" in rendered(workspace)
    workspace.handle("3")
    assert workspace.prompt.title == "Accessibility complaint"
    workspace.handle("example")
    assert workspace.prompt.value == read_run(DEMO).case().report
    assert "Accessibility complaint" in rendered(workspace)
    long_report = "When I dismiss the booking editor, focus returns to the wrong button. " * 5
    for char in long_report:
        workspace.handle(char)
    assert "wrong button" in rendered(workspace)
    workspace.handle("enter")
    assert workspace.prompt.title == "Candidate build"
    enter(workspace, "./fixtures/dev/candidate")
    assert "optional" in workspace.prompt.title
    workspace.handle("esc")
    assert workspace.prompt.value == "./fixtures/dev/candidate"
    workspace.handle("esc")
    assert workspace.prompt.value.endswith(long_report)
    workspace.handle("esc")
    assert workspace.prompt is None and workspace.screen == "setup"


def test_case_validation_and_consent_without_provider(workspace, tmp_path, monkeypatch):
    from focuswitness import intent, investigate

    calls = []

    def fake_draft(*args, **options):
        calls.append("draft")
        raise intent.SdkBoundaryError("Offline test stops hosted drafting")

    def forbidden_exploration(*args, **options):
        pytest.fail("Exploration must not run before human confirmation")

    monkeypatch.setattr(intent, "draft", fake_draft)
    monkeypatch.setattr(investigate, "investigate", forbidden_exploration)
    begin_setup(workspace)
    workspace.handle("2")
    enter(workspace, str(tmp_path / "missing.json"))
    assert "Error" in rendered(workspace) and workspace.prompt is not None
    case = json.loads(Path("examples/booking.json").read_text())
    case["draft"] = None
    valid = tmp_path / "case.json"
    valid.write_text(json.dumps(case))
    replace_input(workspace, str(valid))
    wait(workspace, step="consent")
    assert "Needed" in rendered(workspace) and calls == []
    workspace.handle("enter")
    wait(workspace)
    assert calls == []
    assert workspace.view.bundle.result.state.last_reason == "user-denied"

    workspace.handle("esc")
    begin_setup(workspace)
    workspace.handle("2")
    enter(workspace, str(valid))
    wait(workspace, step="consent")
    workspace.handle("esc")
    wait(workspace)
    assert workspace.prompt.value == str(valid) and calls == []
    workspace.handle("enter")
    wait(workspace, step="consent")
    workspace.handle("2")
    wait(workspace, step="review")
    assert calls == ["draft"]
    assert "Hosted drafting failed" in rendered(workspace)
    workspace.handle("4")
    wait(workspace)


def test_intent_review_edits_fields_and_advanced_json(workspace, monkeypatch):
    from focuswitness import intent

    def forbidden(*args, **options):
        pytest.fail("Bundled draft must skip provider drafting")

    monkeypatch.setattr(intent, "draft", forbidden)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    begin_setup(workspace)
    workspace.handle("1")
    wait(workspace, step="consent")
    assert "OpenMinion 0.1.26" in rendered(workspace)
    workspace.handle("2")
    wait(workspace, step="review")
    visible = rendered(workspace)
    assert "Expected final focus" in visible and "Reported incorrect focus" in visible
    assert "Delta" in visible and "Alpha" in visible and '"anchor"' not in visible
    workspace.handle("1")
    workspace.handle("3")
    replace_input(workspace, "Wrong key")
    wait(workspace, step="review")
    assert "Correction error" in rendered(workspace)
    workspace.handle("1")
    workspace.handle("1")
    replace_input(workspace, "group_name")
    replace_input(workspace, "Delta")
    wait(workspace, step="review")
    assert "Delta (group name)" in rendered(workspace)

    workspace.handle("3")
    original = json.loads(workspace.prompt.value)
    replace_input(workspace, "{")
    assert "Error" in rendered(workspace)
    original.update(
        dismissal="escape",
        dismiss_name=None,
        return_rule="invoker_or_alternative",
        alternative={
            "role": "button",
            "name": "Bookings",
            "anchor": {"kind": "dialog_name", "name": "Booking tools"},
        },
    )
    replace_input(workspace, json.dumps(original))
    wait(workspace, step="review")
    assert "Bookings" in rendered(workspace)
    workspace.handle("2")
    wait(workspace)
    assert workspace.view.intent.expected.dismissal == "escape"
    assert workspace.view.intent.expected.alternative.anchor.kind == "dialog_name"
    assert all(not event.event_type.endswith(".wire") for event in workspace.view.bundle.events)
