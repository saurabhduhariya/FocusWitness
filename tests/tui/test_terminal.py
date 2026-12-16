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
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path

import pytest

from focuswitness.tui.terminal import quiet_terminal

pytestmark = pytest.mark.unit
CLEAR = b"\x1b[H\x1b[2J"


def synthetic_session(root: Path, outcome: str) -> int:
    """Run in the PTY child. Use replayable receipts and synthetic provider activity."""
    from openminion.base.logging import configure_logging
    from playwright._impl.transport import _get_stderr_fileno

    from focuswitness.cli import CommandResult, main
    from focuswitness.contracts import SdkDiagnostic
    from focuswitness.intent import DISCLOSURE_QUESTION, REVIEW_QUESTION
    from focuswitness.tui import app

    stdout, stderr = sys.stdout, sys.stderr
    logger = logging.getLogger()
    cached = logging.StreamHandler(stderr)
    logger.handlers = [cached]
    logger.setLevel(logging.WARNING)
    original_handlers = logger.handlers
    private_logger = logging.getLogger("openminion.gateway")
    private_logger.addHandler(logging.StreamHandler(stdout))
    private_logger.propagate = False
    view = app.read_run(app.DEMO)
    source = root / str(view.bundle.events[0].run_id)
    source.mkdir(mode=0o700)

    def execute(session):
        command = session.args.command
        if command == "doctor":
            return CommandResult(0, "OK", "synthetic")
        assert command == "investigate"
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
    status = main(["tui", "--run-root", str(root)])
    assert sys.stdout is stdout and sys.stderr is stderr
    assert logger.handlers is original_handlers and logger.level == logging.WARNING
    assert cached.stream is stderr and cached.formatter is None
    plain, structured = io.StringIO(), io.StringIO()
    assert main(["tui", "--plain"], stdout=plain) == 0
    assert "New investigation" in plain.getvalue()
    assert main(["inspect", "--json", str(app.DEMO)], stdout=structured) == 0
    result = json.loads(structured.getvalue())
    assert result["verdict"] == "WITNESSED" and result["details"]["test_status"] == "verified"
    private_logger.warning("ORIGINAL_HANDLER_RESTORED")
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

    def expect(self, *markers, start=0):
        deadline = time.monotonic() + 8
        while not all(marker in self.data[start:] for marker in markers):
            remaining = max(0, deadline - time.monotonic())
            if not select.select([self.master], [], [], remaining)[0]:
                pytest.fail(f"Missing {markers!r} in PTY output {self.data[start:]!r}")
            self.data.extend(os.read(self.master, 65536))

    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait(timeout=5)
        finally:
            os.close(self.slave)
            os.close(self.master)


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


def test_logging_and_streams_are_restored_after_exception():
    from openminion.base.logging import configure_logging

    root = logging.getLogger()
    sdk = logging.getLogger("openminion")
    root_before = root.handlers, root.level, root.manager.disable
    sdk_before = sdk.level
    handler_configs = [
        (handler.level, handler.formatter, handler.filters[:]) for handler in root.handlers
    ]
    streams = sys.stdout, sys.stderr
    with pytest.raises(RuntimeError, match="synthetic terminal failure"), quiet_terminal():
        configure_logging("INFO")
        assert root.handlers is not root_before[0]
        assert not sdk.isEnabledFor(logging.CRITICAL)
        assert sys.stdout is not streams[0] and sys.stderr is not streams[1]
        raise RuntimeError("synthetic terminal failure")
    assert root.handlers is root_before[0]
    assert (root.level, root.manager.disable, sdk.level) == (*root_before[1:], sdk_before)
    assert [
        (handler.level, handler.formatter, handler.filters) for handler in root.handlers
    ] == handler_configs
    assert sys.stdout is streams[0] and sys.stderr is streams[1]


if __name__ == "__main__":
    sys.exit(synthetic_session(Path(sys.argv[1]), sys.argv[2]))
