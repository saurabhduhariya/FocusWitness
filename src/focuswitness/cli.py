"""Command-line argparse entry point for FocusWitness."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from focuswitness.contracts import (
    CanonicalModel,
    IdentifierName,
    Slug,
    canonical_json_str,
)
from focuswitness.errors import SCHEMA_VERSION, StrictSchemaVersion

_SUBCOMMAND_DESCRIPTIONS: tuple[tuple[str, str], ...] = (
    ("author", "Run live investigation and test authoring from a case JSON (Phase 10)"),
    ("investigate", "Run inline complaint investigation without external export (Phase 10)"),
    ("fixtures", "Serve reviewed bundled fixture builds locally (Phase 10)"),
    ("doctor", "Verify local environment and optional live SDK profile (Phase 10)"),
    ("inspect", "Verify and summarize a recorded run bundle offline (Phase 10)"),
    ("verify", "Replay a recorded run in fresh isolated Chromium (Phase 10)"),
    ("check-export", "Execute generated test in isolated export environment (Phase 10)"),
    ("export", "Approve and atomically write a verified test to a destination (Phase 10)"),
    ("evaluate", "Run or summarize frozen benchmark cohort (Phase 12)"),
)


class CliEnvelope(CanonicalModel):
    """Machine-readable single JSON output envelope for global --json mode."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    mode: IdentifierName
    run_id: str | None = None
    status: IdentifierName
    reason: Slug
    paths: dict[str, str]
    verdict: str | None = None


_UNSAFE_PATH_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")


class _FocusWitnessArgumentParser(argparse.ArgumentParser):
    """ArgumentParser supporting optional stdout/stderr redirection for deterministic testing."""

    def __init__(
        self,
        *args: object,
        out_stream: TextIO | None = None,
        err_stream: TextIO | None = None,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._out_stream = out_stream
        self._err_stream = err_stream

    def _print_message(self, message: str, file: TextIO | None = None) -> None:
        if not message:
            return
        if file is None or file is sys.stderr:
            target = self._err_stream if self._err_stream is not None else sys.stderr
        elif file is sys.stdout:
            target = self._out_stream if self._out_stream is not None else sys.stdout
        else:
            target = file
        target.write(message)


def build_parser(
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> argparse.ArgumentParser:
    """Construct the FocusWitness argparse parser without SDK or browser imports."""
    parser = _FocusWitnessArgumentParser(
        prog="focuswitness",
        description=(
            "FocusWitness: turn keyboard accessibility complaints into independently "
            "verified Playwright regression tests."
        ),
        out_stream=stdout,
        err_stream=stderr,
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit one UTF-8 JSON object to stdout; progress and diagnostics go to stderr.",
    )
    parser.add_argument(
        "--run-root",
        type=str,
        default="runs",
        help="Private host-owned directory for run artifacts (default: ./runs).",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        title="commands",
        metavar="COMMAND",
    )
    for name, help_text in _SUBCOMMAND_DESCRIPTIONS:
        subparsers.add_parser(
            name,
            help=help_text,
            description=help_text,
            out_stream=stdout,
            err_stream=stderr,
        )

    return parser


def _emit_output(
    *,
    json_output: bool,
    mode: str,
    status: str,
    reason: str,
    message: str,
    run_id: str | None = None,
    paths: dict[str, str] | None = None,
    verdict: str | None = None,
    stdout: TextIO,
    stderr: TextIO,
) -> None:
    if json_output:
        envelope = CliEnvelope(
            mode=mode,
            run_id=run_id,
            status=status,
            reason=reason,
            paths=paths or {},
            verdict=verdict,
        )
        stdout.write(canonical_json_str(envelope) + "\n")
    else:
        stderr.write(message + "\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entry point returning documented process exit codes."""
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr

    raw_args = list(sys.argv[1:] if argv is None else argv)
    want_json = "--json" in raw_args
    parser = build_parser(stdout=out, stderr=err)

    try:
        args = parser.parse_args(raw_args)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        if code != 0 and want_json:
            _emit_output(
                json_output=True,
                mode="cli",
                status="FAILED",
                reason="invalid-input",
                message="Invalid CLI arguments",
                stdout=out,
                stderr=err,
            )
        return code

    command: str | None = getattr(args, "command", None)
    if command is None:
        if args.json_output:
            _emit_output(
                json_output=True,
                mode="cli",
                status="FAILED",
                reason="invalid-input",
                message="A subcommand is required. Run focuswitness --help for usage.",
                stdout=out,
                stderr=err,
            )
        else:
            parser.print_usage(err)
        return 2

    raw_run_root: str = args.run_root
    if not raw_run_root or not raw_run_root.strip() or _UNSAFE_PATH_RE.search(raw_run_root):
        _emit_output(
            json_output=args.json_output,
            mode=command,
            status="FAILED",
            reason="invalid-input",
            message="run_root must be a non-empty path without control characters",
            stdout=out,
            stderr=err,
        )
        return 2
    run_root = Path(raw_run_root)
    if run_root.is_symlink():
        _emit_output(
            json_output=args.json_output,
            mode=command,
            status="FAILED",
            reason="scope-denied",
            message="run_root must not be a symlink",
            stdout=out,
            stderr=err,
        )
        return 2

    # Subcommand dispatch handlers are wired in Phases 10 and 12.
    _emit_output(
        json_output=args.json_output,
        mode=command,
        status="FAILED",
        reason="not-implemented",
        message=f"Subcommand {command} is not yet implemented in this phase",
        paths={"run_root": str(run_root)},
        stdout=out,
        stderr=err,
    )
    return 7


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
