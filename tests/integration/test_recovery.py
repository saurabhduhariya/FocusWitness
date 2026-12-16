"""Fault injection at provider, browser, detached runner and publication boundaries."""

import errno
import functools
import json
import multiprocessing
import os
import tempfile
import threading
import time
from pathlib import Path

import pytest

from focuswitness import browser, cli, publish, testcheck
from focuswitness._cli_assets import packaged_fixture, recorded_path
from focuswitness.contracts import (
    ActionPlan,
    CaseSpec,
    ConfirmedIntent,
    IntentDraft,
    KeyboardAction,
)
from focuswitness.errors import BrowserBoundaryError
from focuswitness.evidence import create_linked_retry, create_run, finalize, verify_manifest
from focuswitness.intent import confirm
from focuswitness.investigate import investigate
from focuswitness.replay import ValidatedReplay, run_build
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "examples/groq.json"
RECORDED = ROOT / "examples/recorded-run"
pytestmark = pytest.mark.integration


@pytest.fixture
def expected():
    with recorded_path(RECORDED) as root:
        bundle = verify_manifest(root)
    return ConfirmedIntent.model_validate_json(bundle.files["intent.json"]).expected


def _provider_fault(mode, _request_id, _payload):
    if mode == "dead-worker":
        os._exit(23)
    if mode == "unexpected":
        raise RuntimeError("Synthetic provider failure")
    if mode == "malformed":
        return {
            "model": "openai/gpt-oss-120b",
            "choices": [
                {
                    "message": {"role": "assistant", "content": "invalid proposal"},
                    "finish_reason": "stop",
                }
            ],
        }
    time.sleep(30)
    raise AssertionError("The investigation deadline should stop this transport")


@pytest.mark.sdk_offline
@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("dead-worker", "application-error"),
        ("unexpected", "provider-unavailable"),
        ("malformed", "invalid-input"),
        ("timeout", "timeout"),
    ],
)
def test_provider_faults_seal_an_inconclusive_mock_run(
    tmp_path, expected, monkeypatch, fault, reason
):
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    build = packaged_fixture("dev/candidate", "candidate")
    case = CaseSpec(
        case_id="phase11-recovery",
        report="Closing the editor loses focus.",
        candidate=build.build_ref,
    )
    run = create_run(tmp_path / "runs", case_id=case.case_id, mode="mock")
    draft = IntentDraft.model_validate(expected.model_dump(exclude={"confirmed_at"}))
    confirmed = confirm(
        case, PROFILE, run, supplied_draft=draft, ask=lambda _: "yes", show=lambda _: None
    )
    assert confirmed
    known_children = {child.pid for child in multiprocessing.active_children()}
    result = investigate(
        case,
        confirmed,
        time.monotonic() + (4 if fault == "timeout" else 20),
        run=run,
        candidate=build,
        profile=PROFILE,
        transport=functools.partial(_provider_fault, fault),
        max_provider_requests=4,
    )
    assert result.reason == reason and result.plan is None
    finalize(run, case=case, candidate_manifest=build.manifest)
    bundle = verify_manifest(run.run_dir)
    assert bundle.manifest.mode == "mock"
    assert bundle.result.state.verdict == "INCONCLUSIVE"
    assert bundle.result.state.last_reason == reason
    if fault == "timeout":
        assert any(
            event.event_type == "exploration.sdk-diagnostic"
            and event.payload["category"] == "investigation-deadline"
            for event in bundle.events
        )
    assert "plan.json" not in bundle.files and "generated/test_focus.py" not in bundle.files
    assert {child.pid for child in multiprocessing.active_children()} <= known_children
    assert not list(scratch.iterdir())
    retry = create_linked_retry(run.run_dir.parent, run)
    assert retry.run_id != run.run_id and retry.state.parent_run == run.run_id


@pytest.mark.browser
def test_cancellation_during_browser_rpc_reaps_the_worker(expected, monkeypatch):
    write_request = browser._write_pipe_line
    cancelled = threading.Event()

    def cancel_after_request(fd, request):
        write_request(fd, request)
        if isinstance(request, browser.ExecutePrefixRequest):
            cancelled.set()

    monkeypatch.setattr(browser, "_write_pipe_line", cancel_after_request)
    build = packaged_fixture("dev/candidate", "candidate")
    registry = StaticServerRegistry()
    with SnapshotHttpServer(build, registry=registry, role="candidate") as server:
        with browser.BrowserWorkerClient() as worker:
            worker.open_session(server.entry_url, registry=registry)
            pid = worker.pid
            assert pid is not None
            with pytest.raises(BrowserBoundaryError) as stopped:
                worker.execute_prefix(
                    resolved_actions=(KeyboardAction(op="key", key="Tab"),),
                    expected=expected,
                    cancel_event=cancelled,
                )
            assert cancelled.is_set() and stopped.value.failure.code == "user-cancelled"
            assert worker.pid is None
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
    assert registry.active_origins() == ()


@pytest.mark.browser
@pytest.mark.parametrize("operation", ["open_session", "close_session"])
def test_browser_boundary_fault_invalidates_replay(monkeypatch, operation):
    with recorded_path(RECORDED) as root:
        bundle = verify_manifest(root)
    case = CaseSpec.model_validate_json(bundle.files["case.json"])
    plan = ActionPlan.model_validate_json(bundle.files["plan.json"])
    intent = ConfirmedIntent.model_validate_json(bundle.files["intent.json"])
    build = packaged_fixture("dev/candidate", case.candidate.id)
    original = getattr(browser.BrowserWorkerClient, operation)
    pids = []

    def fail(worker, *args, **kwargs):
        if operation == "close_session":
            pids.append(worker.pid)
            original(worker, *args, **kwargs)
        raise BrowserBoundaryError("Synthetic browser boundary fault", code="application-error")

    monkeypatch.setattr(browser.BrowserWorkerClient, operation, fail)
    verified = run_build(
        ValidatedReplay(plan, intent),
        build,
        case=case,
        role="candidate",
        run_id=bundle.manifest.run_id,
    )
    assert (verified.result.status, verified.result.reason) == ("ERROR", "application-error")
    if operation == "close_session":
        (pid,) = pids
        assert pid is not None
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)


@pytest.mark.browser
@pytest.mark.detached
def test_cancelled_detached_run_is_sealed_without_publication(tmp_path, monkeypatch, capsys):
    def interrupt(_artifact, _validated, _pre, _server, _trial, _python, cwd, _timeout):
        assert cwd.stat().st_mode & 0o777 == 0o700
        raise KeyboardInterrupt

    monkeypatch.setattr(testcheck, "_trial", interrupt)
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    runs = tmp_path / "runs"
    code = cli.main(["--json", "--run-root", str(runs), "check-export", str(RECORDED)])
    reply = json.loads(capsys.readouterr().out)
    assert (code, reply["status"], reply["reason"]) == (130, "CANCELLED", "user-cancelled")
    (run_dir,) = runs.iterdir()
    state = verify_manifest(run_dir).result.state
    assert state.investigation_state == "CANCELLED" and state.eligible_artifact_hash is None
    assert not list(scratch.iterdir())


@pytest.mark.parametrize("fault", ["cancel", "disk-full"])
def test_publication_interruption_before_link_leaves_project_empty(
    sealed_fixture, tmp_path, monkeypatch, fault
):
    run_dir = sealed_fixture()
    project = tmp_path / "project"
    project.mkdir()
    write_private = publish.write_private

    def reject_staging(directory, name, content):
        if name == "staged.json":
            if fault == "cancel":
                raise KeyboardInterrupt
            raise OSError(errno.ENOSPC, "Synthetic disk full")
        return write_private(directory, name, content)

    monkeypatch.setattr(publish, "write_private", reject_staging)
    receipt = publish.approve_and_write(run_dir, project, "test_focus.py", confirm=lambda _: "yes")
    assert (receipt.status, receipt.reason) == (
        ("skipped", "user-cancelled") if fault == "cancel" else ("error", "publish-io-error")
    )
    assert not list(project.iterdir())
    assert verify_manifest(run_dir).result.state.verdict == "WITNESSED"
