"""Run interactive CLI jobs without access to the curses terminal."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from multiprocessing.connection import Connection
from queue import Empty

from focuswitness.cli import CommandResult
from focuswitness.contracts import IntentDraft
from focuswitness.tui.app import Job, execute_cli

_POLL_INTERVAL = 0.05


def worker_command(fd: int) -> list[str]:
    return [sys.executable, "-m", "focuswitness.tui.worker", str(fd)]


def run_isolated_cli(job: Job, argv: list[str], draft: IntentDraft | None) -> CommandResult:
    # Only the trusted Python worker gets the private control socket. Its
    # standard descriptors and those of its subprocesses point to /dev/null.
    parent, child = socket.socketpair()
    with parent, child:
        with subprocess.Popen(
            worker_command(child.fileno()),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            pass_fds=(child.fileno(),),
            start_new_session=True,
        ):
            child.close()
            with Connection(parent.detach()) as channel:
                try:
                    channel.send((argv, draft))
                    return relay(job, channel)
                except (EOFError, OSError):
                    return CommandResult(7, "FAILED", "application-error")


def relay(job: Job, channel: Connection) -> CommandResult:
    cancellation_sent = False
    while True:
        if channel.poll(_POLL_INTERVAL):
            kind, value = channel.recv()
            if kind == "finished":
                return value
            job.send(kind, value)
        if job.cancelled.is_set() and not cancellation_sent:
            channel.send(("cancel", None))
            cancellation_sent = True
        try:
            reply = job.replies.get_nowait()
        except Empty:
            pass
        else:
            channel.send(("reply", reply))


def serve(fd: int) -> None:
    # Do not pass the control socket on to browser, verifier or SDK children.
    os.set_inheritable(fd, False)
    with Connection(fd) as channel:
        argv, draft = channel.recv()
        job = Job(argv[0], lambda job: execute_cli(job, argv, draft))
        try:
            while True:
                if channel.poll():
                    kind, value = channel.recv()
                    if kind == "cancel":
                        job.cancelled.set()
                    elif kind == "reply":
                        job.replies.put(value)
                try:
                    event = job.events.get(timeout=_POLL_INTERVAL)
                except Empty:
                    continue
                channel.send(event)
                if event[0] == "finished":
                    break
        except (EOFError, OSError):
            job.cancelled.set()
        finally:
            job.thread.join()


if __name__ == "__main__":
    serve(int(sys.argv[1]))
