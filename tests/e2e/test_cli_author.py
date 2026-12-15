"""Author intake, consent gates and local CLI diagnostics."""

import json
import signal
import socket
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

import pytest

from focuswitness.evidence import verify_manifest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(sys.executable).parent / "focuswitness"
pytestmark = pytest.mark.e2e


def invoke(*args, stdin="", cwd=ROOT, **kwargs):
    return subprocess.run(
        [str(CLI), *map(str, args)],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=cwd,
        timeout=45,
        check=False,
        **kwargs,
    )


@pytest.mark.parametrize("choice", ["no\n", "", "yes\nno\n"])
def test_author_denials_seal_without_provider_or_project_write(tmp_path, choice):
    output = tmp_path / "test_focus.py"
    runs = tmp_path / "runs"
    proc = invoke(
        "--run-root",
        runs,
        "author",
        "examples/booking.json",
        "--profile",
        "examples/groq.json",
        "--export-to",
        output,
        stdin=choice,
    )
    assert proc.returncode == 6, proc.stderr
    (manifest,) = runs.glob("*/manifest.json")
    bundle = verify_manifest(manifest.parent)
    assert bundle.result.state.last_reason == "user-denied"
    assert bundle.result.metrics.provider_requests is None
    assert not output.exists()


def test_bundled_gemini_profile_is_selected_before_hosted_consent(tmp_path):
    run_root = tmp_path / "runs"
    destination = tmp_path / "unapproved.py"
    process = invoke(
        "--run-root",
        run_root,
        "author",
        "examples/booking.json",
        "--provider",
        "gemini",
        "--export-to",
        destination,
        stdin="no\n",
    )
    assert process.returncode == 6 and "gemini-3.5-flash-lite" in process.stderr
    (manifest,) = run_root.glob("*/manifest.json")
    bundle = verify_manifest(manifest.parent)
    assert bundle.result.state.last_reason == "user-denied"
    assert bundle.result.metrics.provider_requests is None and not destination.exists()


def test_missing_profile_and_json_without_tty_refuse_before_creating_run(tmp_path):
    proc = invoke("author", "examples/booking.json")
    assert proc.returncode == 2
    proc = invoke(
        "--json",
        "--run-root",
        tmp_path / "runs",
        "author",
        "examples/booking.json",
        "--profile",
        "examples/groq.json",
        stdin="yes\nyes\n",
        start_new_session=True,
    )
    assert proc.returncode == 6
    assert json.loads(proc.stdout)["reason"] == "interactive-terminal-required"
    assert not (tmp_path / "runs").exists()


def test_inline_intake_refuses_unregistered_loopback():
    proc = invoke(
        "investigate",
        "--report",
        "Escape should return focus.",
        "--candidate",
        "http://127.0.0.1:9/index.html",
        "--profile",
        "examples/groq.json",
    )
    assert proc.returncode == 2
    assert "scope-denied" in proc.stderr


def test_packaged_example_resolves_from_an_unrelated_directory(tmp_path):
    proc = invoke("--json", "inspect", "recorded-run", cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["verdict"] == "WITNESSED"


def test_provider_failure_stub_seals_a_failed_live_attempt(tmp_path, monkeypatch):
    import io

    from focuswitness import cli, investigate
    from focuswitness.errors import SdkBoundaryError

    def failed_provider(*args, **kwargs):
        kwargs["run"].append_event(event_type="test.provider-double")
        raise SdkBoundaryError("Injected unavailable provider")

    monkeypatch.setattr(investigate, "investigate", failed_provider)
    monkeypatch.setenv("GROQ_API_KEY", "fixture-placeholder")
    output = io.StringIO()
    code = cli.main(
        [
            "--run-root",
            str(tmp_path),
            "author",
            str(ROOT / "examples/booking.json"),
            "--profile",
            str(ROOT / "examples/groq.json"),
        ],
        stdin=io.StringIO("yes\nyes\n"),
        stdout=output,
        stderr=io.StringIO(),
    )
    (manifest,) = tmp_path.glob("*/manifest.json")
    bundle = verify_manifest(manifest.parent)
    assert code == 7 and bundle.result.state.investigation_state == "FAILED"
    assert bundle.result.state.last_reason == "provider-unavailable"
    assert any(event.event_type == "test.provider-double" for event in bundle.events)
    assert bundle.result.metrics.provider_requests is None


@pytest.mark.browser
def test_doctor_and_registered_fixtures_use_real_local_environment(tmp_path):
    proc = invoke("--json", "doctor", "--profile", "examples/groq.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    envelope = json.loads(proc.stdout)
    assert envelope["details"]["components"]["chromium"]["ok"] is True
    assert envelope["details"]["components"]["export_python"]["ok"] is True
    runs = tmp_path / "runs"
    with socket.socket() as port_check:
        port_check.bind(("127.0.0.1", 0))
        port = port_check.getsockname()[1]
    server = subprocess.Popen(
        [
            str(CLI),
            "--json",
            "--run-root",
            str(runs),
            "fixtures",
            "--set",
            "dev",
            "--port",
            str(port),
            "--shuffle-rows",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=ROOT,
    )
    try:
        import select

        assert select.select([server.stdout], [], [], 10)[0]
        ready = json.loads(server.stdout.readline())
        candidate = ready["paths"]["candidate"]
        assert f":{port}/" in candidate and candidate != ready["paths"]["reference"]
        with urlopen(candidate, timeout=5) as handle:
            content = handle.read().decode()
        assert content.index(">Delta<") < content.index(">Alpha<")
        intake = invoke(
            "--run-root",
            runs,
            "investigate",
            "--report",
            "Escape should return focus.",
            "--candidate",
            candidate,
            "--profile",
            "examples/groq.json",
            stdin="no\n",
        )
        assert intake.returncode == 6, intake.stderr
    finally:
        server.send_signal(signal.SIGINT)
        server.communicate(timeout=10)
    assert server.returncode == 130
    assert not list((runs / "fixture-servers").iterdir())
