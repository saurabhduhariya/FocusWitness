"""Run the interactive entry point on an xterm-compatible pseudo-terminal."""

from __future__ import annotations

import fcntl
import io
import json
import logging
import os
import pty
import select
import signal
import socket
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path

import pytest

CLEAR = b"\x1b[H\x1b[2J"
HTTP_FIXTURE = "FOCUSWITNESS_PTY_HTTP_FIXTURE"


def synthetic_worker(root: Path, outcome: str, fd: int) -> None:
    """Run on the actual worker side of the detached process boundary."""
    from openminion.base.logging import configure_logging
    from playwright._impl.transport import _get_stderr_fileno

    from focuswitness.cli import CommandResult
    from focuswitness.contracts import SdkDiagnostic
    from focuswitness.intent import DISCLOSURE_QUESTION, REVIEW_QUESTION
    from focuswitness.tui import app, worker

    assert all(not os.isatty(descriptor) for descriptor in (0, 1, 2))
    with pytest.raises(OSError):
        os.open("/dev/tty", os.O_WRONLY)
    if outcome.startswith("http-"):
        from focuswitness.cli import CommandResult

        status = int(outcome.removeprefix("http-"))
        os.environ[HTTP_FIXTURE] = json.dumps([str(root), status])
        os.environ["GEMINI_API_KEY"] = "synthetic-gemini-pty-key"
        mock_provider(root, status)
        execute_cli = app._execute

        def execute_hosted(session):
            if session.args.command == "doctor":
                return CommandResult(0, "OK", "synthetic")
            return execute_cli(session)

        app._execute = execute_hosted
        worker.serve(fd)
        return

    private_logger = logging.getLogger("openminion.gateway")
    private_logger.addHandler(logging.StreamHandler(sys.__stdout__))
    private_logger.propagate = False
    view = app.read_run(app.DEMO)
    source = root / str(view.bundle.events[0].run_id)

    def execute(session):
        command = session.args.command
        if command == "doctor":
            return CommandResult(0, "OK", "synthetic")
        assert command == "investigate"
        source.mkdir(mode=0o700)
        session.on_progress(
            "disclosure", ("gemini", ("gemini-3.5-flash-lite",), ("report", "expected"), False, 4)
        )
        assert session.ask(DISCLOSURE_QUESTION) == "yes"
        session.on_progress("intent-review", (session.supplied_draft, (), "synthetic"))
        assert session.ask(REVIEW_QUESTION) == "yes"

        sdk_logger = configure_logging()
        for component in ("storage.sqlite", "runtime", "gateway"):
            sdk_logger.getChild(component).info("TERMINAL_LEAK %s", component)
        print("TERMINAL_LEAK stdout", flush=True)
        sys.stderr.write("TERMINAL_LEAK stderr\n")
        os.write(2, b"TERMINAL_LEAK native stderr\n")
        subprocess.run(
            [sys.executable, "-c", "import os; os.write(1, b'TERMINAL_LEAK inherited stdout\\n')"],
            check=True,
        )
        subprocess.run(
            [sys.executable, "-c", "import os; os.write(2, b'TERMINAL_LEAK driver stderr\\n')"],
            stderr=_get_stderr_fileno(),
            check=True,
        )

        events = view.bundle.files["events.jsonl"].splitlines(keepends=True)
        (source / "events.jsonl").write_bytes(b"".join(events[:4]))
        session.on_run(source)
        session.on_progress("intent-diagnostic", SdkDiagnostic(category="request-started"))

        def await_gate(name):
            deadline = time.monotonic() + 15
            while not (root / name).exists():
                if session.cancel_event.wait(0.02):
                    # Cleanup can still use handlers bound before curses started.
                    private_logger.warning("TERMINAL_LEAK cancellation cleanup")
                    (root / "worker-cleaned").touch()
                    raise KeyboardInterrupt
                if time.monotonic() > deadline:
                    raise TimeoutError("Synthetic test did not advance")

        await_gate("verify")
        with (source / "events.jsonl").open("ab") as stream:
            stream.writelines(events[4:7])
        candidate = view.verified.candidate
        session.on_progress("detached", ("candidate", view.verified.checks[0]))
        assert candidate.status == "FOCUS_MISMATCH"
        await_gate("finish")
        if outcome == "error":
            raise OSError("TERMINAL_LEAK raw exception")
        # The existing certified recording supplies the result-screen data.
        return CommandResult(
            0, "WITNESSED", "candidate-only-failure", paths={"bundle": str(app.DEMO)}
        )

    app._execute = execute
    worker.serve(fd)


def mock_provider(root: Path, status: int) -> None:
    import httpx

    from focuswitness.config import GEMINI_BASE_URL, GEMINI_MODEL

    repo = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(repo), str(repo / "tests/integration")]
    from test_gemini import _fixture_provider, _response

    draft = json.loads(Path("examples/booking.json").read_text())["draft"]
    index = 0

    def send(_transport, request):
        nonlocal index
        assert str(request.url) == f"{GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent"
        assert request.headers["x-goog-api-key"] == "synthetic-gemini-pty-key"
        index += 1
        data = json.loads(request.content)
        drafting = not any((root / "runs").glob("*/intent.json"))
        with (root / "synthetic-requests").open("a") as stream:
            stream.write("draft\n" if drafting else "explore\n")
        os.write(2, b"TERMINAL_LEAK native provider diagnostic\n")
        if status == 503:
            body = {"error": {"message": "TERMINAL_LEAK raw provider body"}}
        elif drafting and not data.get("tools"):
            body = _response({"text": json.dumps(draft)})
        else:
            body = _fixture_provider(index, data)
        return httpx.Response(status, json=body, request=request)

    httpx.HTTPTransport.handle_request = send


def forbid_external_network() -> None:
    resolve = socket.getaddrinfo
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    loopback = ("127.0.0.1", "::1", "localhost")

    def local_resolution(host, *args, **kwargs):
        assert host is None or host in loopback, "Synthetic PTY worker attempted external DNS"
        return resolve(host, *args, **kwargs)

    def local_connection(original):
        def guarded(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                assert address[0] in loopback, "Synthetic PTY worker attempted external TCP"
            return original(sock, address)

        return guarded

    socket.getaddrinfo = local_resolution
    socket.socket.connect = local_connection(connect)
    socket.socket.connect_ex = local_connection(connect_ex)


def synthetic_session(root: Path, outcome: str) -> int:
    from focuswitness.cli import CommandResult, main
    from focuswitness.tui import app, worker

    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    assert os.isatty(1)
    worker.worker_command = lambda fd: [sys.executable, __file__, str(root), outcome, str(fd)]
    app._execute = lambda _session: CommandResult(0, "OK", "synthetic")

    stdout, stderr = sys.stdout, sys.stderr
    logger = logging.getLogger()
    cached = logging.StreamHandler(stderr)
    logger.handlers = [cached]
    logger.setLevel(logging.WARNING)
    original_handlers = logger.handlers
    status = main(["tui", "--run-root", str(root / "runs")])
    assert sys.stdout is stdout and sys.stderr is stderr
    assert logger.handlers is original_handlers and logger.level == logging.WARNING
    assert cached.stream is stderr and cached.formatter is None
    plain, structured = io.StringIO(), io.StringIO()
    assert main(["tui", "--plain"], stdout=plain) == 0
    assert "New investigation" in plain.getvalue()
    assert main(["inspect", "--json", str(app.DEMO)], stdout=structured) == 0
    result = json.loads(structured.getvalue())
    assert result["verdict"] == "WITNESSED" and result["details"]["test_status"] == "verified"
    logger.warning("ORIGINAL_HANDLER_RESTORED")
    print("ORIGINAL_STDOUT_RESTORED", flush=True)
    return status


class Terminal:
    def __init__(self, root, outcome):
        self.master, self.slave = pty.openpty()
        self.resize(36, 120)
        self.original_settings = termios.tcgetattr(self.slave)
        env = {key: value for key, value in os.environ.items() if not key.endswith("_API_KEY")}
        self.proc = subprocess.Popen(
            [sys.executable, __file__, str(root), outcome],
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            env={**env, "TERM": "xterm-256color"},
        )
        self.data = bytearray()

    def resize(self, rows, columns):
        size = struct.pack("HHHH", rows, columns, 0, 0)
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, size)
        if hasattr(self, "proc"):
            self.proc.send_signal(signal.SIGWINCH)

    def key(self, key):
        os.write(self.master, key)

    def expect(self, *markers, start=0, timeout=10):
        deadline = time.monotonic() + timeout
        while not all(marker in self.data[start:] for marker in markers):
            remaining = max(0, deadline - time.monotonic())
            if not select.select([self.master], [], [], remaining)[0]:
                pytest.fail(f"Missing {markers!r} in PTY output tail {self.data[start:][-3500:]!r}")
            self.data.extend(os.read(self.master, 65536))

    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait(timeout=5)
        finally:
            os.close(self.slave)
            os.close(self.master)


@pytest.mark.unit
@pytest.mark.parametrize("outcome", ["result", "cancel", "error"])
def test_interactive_worker_output_and_screen_transitions(tmp_path, outcome):
    terminal = Terminal(tmp_path, outcome)
    try:
        terminal.expect(b"New investigation")
        terminal.key(b"1")
        terminal.expect(b"Try the booking example")
        terminal.key(b"1")
        terminal.expect(b"Authorize hosted disclosure")
        terminal.key(b"2")
        terminal.expect(b"Expected final focus", b"Reported incorrect focus")
        terminal.key(b"2")
        terminal.expect(b"EXPLORING", b"Provider request started")
        assert b"TERMINAL_LEAK" not in terminal.data

        if outcome != "cancel":
            before = len(terminal.data)
            (tmp_path / "verify").touch()
            terminal.expect(
                CLEAR, b"CHECKING_TEST", b"Standalone test checks started", start=before
            )
            before = len(terminal.data)
            terminal.resize(24, 80)
            terminal.expect(CLEAR, b"CHECKING_TEST", start=before)

        before = len(terminal.data)
        if outcome == "cancel":
            terminal.key(b"\x1b")
            terminal.expect(CLEAR, b"Results", b"CANCELLED", start=before)
            assert (tmp_path / "worker-cleaned").is_file()
        else:
            (tmp_path / "finish").touch()
            terminal.expect(CLEAR, b"Results", start=before)
            if outcome == "result":
                terminal.expect(
                    b"WITNESSED", b"3 candidate focus failures", b"3 reference passes", start=before
                )
            else:
                terminal.expect(b"FAILED", b"invalid-or-unavailable-data", start=before)

        result_frame = terminal.data.rsplit(CLEAR, 1)[-1]
        assert b"Activity" not in result_frame
        assert b"Provider request started" not in result_frame
        assert b"CHECKING_TEST" not in result_frame

        terminal.key(b"q")
        terminal.expect(b"ORIGINAL_HANDLER_RESTORED", b"ORIGINAL_STDOUT_RESTORED")
        assert terminal.proc.wait(timeout=5) == 0
        assert b"TERMINAL_LEAK" not in terminal.data
        assert b"\x1b[?1049l" in terminal.data
        assert termios.tcgetattr(terminal.slave) == terminal.original_settings
    finally:
        terminal.close()


@pytest.mark.browser
@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.parametrize("status", [200, 503])
def test_hosted_http_outcome_in_pty(tmp_path, status):
    from focuswitness.contracts import IntentDraft
    from focuswitness.evidence import verify_manifest
    from focuswitness.tui.setup import FIELD_NAMES

    case = json.loads(Path("examples/booking.json").read_text())
    manual_draft = case.pop("draft")
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps(case))
    terminal = Terminal(tmp_path, f"http-{status}")
    try:
        terminal.expect(b"New investigation")
        terminal.key(b"1")
        terminal.expect(b"Open an existing case")
        terminal.key(b"2")
        terminal.expect(b"Case file path")
        terminal.key(os.fsencode(case_path) + b"\n")
        terminal.expect(b"Authorize hosted disclosure")
        terminal.key(b"2")
        terminal.expect(b"Expected final focus", timeout=35)
        if status == 503:
            terminal.expect(b"http-503", b"HTTP 503", b"Review or enter the fields manually")
            terminal.key(b"3")
            terminal.expect(b"Advanced intent JSON")
            empty = {
                key: value
                for key, value in IntentDraft().model_dump(mode="json").items()
                if key in FIELD_NAMES
            }
            start = len(terminal.data)
            terminal.key(
                b"\x7f" * len(json.dumps(empty)) + json.dumps(manual_draft).encode() + b"\n"
            )
            terminal.expect(b"Expected final focus", b"Delta", start=start)
        else:
            assert b"Hosted drafting failed" not in terminal.data
        terminal.key(b"2")
        if status == 503:
            terminal.expect(b"INCONCLUSIVE", b"The hosted provider was unavailable", timeout=40)
            terminal.expect(b"The complaint remains unresolved.", b"Verified seal and file hashes")
        else:
            terminal.expect(b"WITNESSED", b"Certified", timeout=50)
        terminal.key(b"q")
        terminal.expect(b"ORIGINAL_STDOUT_RESTORED")
        assert terminal.proc.wait(timeout=5) == 0
        assert b"TERMINAL_LEAK" not in terminal.data

        (bundle_path,) = (tmp_path / "runs").glob("*/manifest.json")
        bundle = verify_manifest(bundle_path.parent)
        receipts = [
            event
            for event in bundle.events
            if event.event_type in ("intent.wire", "exploration.wire")
        ]
        assert {event.event_type for event in receipts} == {"intent.wire", "exploration.wire"}
        assert all(event.payload["http_status"] == status for event in receipts)
        assert bundle.result.state.verdict == ("INCONCLUSIVE" if status == 503 else "WITNESSED")
        if status == 503:
            assert bundle.result.state.last_reason == "provider-unavailable"
            assert (tmp_path / "synthetic-requests").read_text().splitlines() == [
                "draft",
                "explore",
            ]
            assert "intent.json" in bundle.files and "generated/test_focus.py" not in bundle.files
    finally:
        terminal.close()


if __name__ == "__mp_main__":
    # The application spawns a fresh exploration interpreter. Install the
    # network guard before its target starts, then reapply the HTTP fixture.
    forbid_external_network()
    fixture_root, fixture_status = json.loads(os.environ[HTTP_FIXTURE])
    mock_provider(Path(fixture_root), fixture_status)
elif __name__ == "__main__":
    root, outcome = Path(sys.argv[1]), sys.argv[2]
    if len(sys.argv) == 4:
        forbid_external_network()
        synthetic_worker(root, outcome, int(sys.argv[3]))
    else:
        sys.exit(synthetic_session(root, outcome))
