"""Command-line interface for live authoring and independent recorded checks."""

from __future__ import annotations

import argparse
import os
import platform
import re
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from importlib import metadata, resources
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any, TextIO

from pydantic import ValidationError

from focuswitness._storage import open_directory, read_regular
from focuswitness.contracts import (
    CanonicalModel,
    IdentifierName,
    IntentDraft,
    Slug,
    canonical_json_str,
)
from focuswitness.errors import (
    SCHEMA_VERSION,
    ContractValidationError,
    FocusWitnessError,
    IntegrityError,
    PolicyViolationError,
    StrictSchemaVersion,
)

_DESCRIPTIONS = {
    "author": "Author and verify a test from an authorized case JSON using a live model",
    "investigate": "Investigate an inline complaint and keep the result in a private run",
    "fixtures": "Serve reviewed bundled static fixtures on loopback",
    "doctor": "Check the local environment and optionally verify a live profile",
    "inspect": "Check and summarize an immutable run offline",
    "verify": "Independently replay a recorded plan in fresh Chromium",
    "check-export": "Certify the exact recorded test bytes using isolated pytest",
    "export": "Review and approve a no-replace write into an existing directory",
    "evaluate": "Freeze, execute, or audit the A/B/C benchmark",
    "tui": "Open the FocusWitness terminal workspace",
}
_UNSAFE_PATH = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")
_PACKAGE_RESOURCES = (
    "resources/cli-assets.zip",
    "resources/requirements-export.lock",
    "templates/test_focus.py.tmpl",
    "tui/evaluation.json",
)
_CHROMIUM_PROBE = """
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(chromium_sandbox=True, timeout=5000)
    try:
        context = browser.new_context(service_workers="block")
        try:
            page = context.new_page()
            page.goto("data:text/html,<title>FocusWitness</title>", timeout=5000)
            assert page.title() == "FocusWitness"
            print(browser.version)
        finally:
            context.close()
    finally:
        browser.close()
"""


class CliEnvelope(CanonicalModel):
    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    mode: IdentifierName
    run_id: str | None = None
    status: IdentifierName
    reason: Slug
    paths: dict[str, str]
    verdict: str | None = None
    details: dict[str, Any] = {}


@dataclass(slots=True)
class CommandResult:
    code: int
    status: str
    reason: str
    details: dict[str, Any] = field(default_factory=dict)
    paths: dict[str, str] = field(default_factory=dict)
    run_id: str | None = None
    verdict: str | None = None


class _ArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, out_stream=None, err_stream=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.out_stream = out_stream
        self.err_stream = err_stream

    def _print_message(self, message: str, file: TextIO | None = None) -> None:
        if message:
            target = self.out_stream if file is sys.stdout else self.err_stream
            (target if target is not None else file or sys.stderr).write(message)


def _path(text: str) -> Path:
    if not text.strip() or _UNSAFE_PATH.search(text) or ".." in Path(text).parts:
        raise argparse.ArgumentTypeError("Expected a local path without controls or traversal")
    return Path(text).absolute()


def _port(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("Expected a numeric port") from None
    if not 0 <= value <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 0 and 65535")
    return value


def build_parser(
    *, stdout: TextIO | None = None, stderr: TextIO | None = None
) -> argparse.ArgumentParser:
    """Build the parser without loading browser or provider code."""
    parser = _ArgumentParser(
        prog="focuswitness",
        description="Verify keyboard focus regressions.",
        out_stream=stdout,
        err_stream=stderr,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {metadata.version('focuswitness')}"
    )

    def common(target, *, inherited=False):
        target.add_argument(
            "--json",
            action="store_true",
            dest="json_output",
            default=argparse.SUPPRESS if inherited else False,
            help="Emit one JSON object on stdout",
        )
        target.add_argument(
            "--run-root",
            type=_path,
            default=argparse.SUPPRESS if inherited else "runs",
            help="Private evidence root (default ./runs)",
        )

    common(parser)
    subs = parser.add_subparsers(dest="command", metavar="COMMAND")

    def command(name):
        sub = subs.add_parser(
            name,
            help=_DESCRIPTIONS[name],
            description=_DESCRIPTIONS[name],
            out_stream=stdout,
            err_stream=stderr,
        )
        common(sub, inherited=True)
        return sub

    def project(sub):
        sub.add_argument(
            "--project-root", type=_path, default=".", help="Root of authorized local builds"
        )

    author = command("author")
    author.add_argument("case", type=_path)
    author.add_argument("--export-to", type=_path)
    author.add_argument(
        "--provisional", action="store_true", help="Permit a provisional export after approval"
    )
    inline = command("investigate")
    inline.add_argument("--report", required=True)
    inline.add_argument("--candidate", required=True)
    inline.add_argument("--reference")
    inline.add_argument("--entry", default="index.html")
    for sub in (author, inline):
        provider = sub.add_mutually_exclusive_group(required=True)
        provider.add_argument("--profile", type=_path)
        provider.add_argument("--provider", choices=("gemini", "groq"))
        sub.add_argument("--max-provider-requests", type=int, choices=range(1, 13), default=8)
        project(sub)

    fixtures = command("fixtures")
    fixtures.add_argument("--set", choices=("dev", "controls"), default="dev", dest="fixture_set")
    fixtures.add_argument("--port", type=_port, default=0)
    fixtures.add_argument("--shuffle-rows", action="store_true")

    doctor = command("doctor")
    provider = doctor.add_mutually_exclusive_group()
    provider.add_argument("--profile", type=_path)
    provider.add_argument("--provider", choices=("gemini", "groq"))
    doctor.add_argument("--live", action="store_true", help="Ask to run one bounded model request")
    for name in ("inspect", "verify", "check-export", "export"):
        sub = command(name)
        sub.add_argument("bundle", type=_path)
        if name == "verify":
            sub.add_argument("--fresh-browser", action="store_true", required=True)
            sub.add_argument("--candidate", type=_path)
            sub.add_argument("--reference", type=_path)
            project(sub)
        if name == "check-export":
            sub.add_argument("--shuffle-rows", action="store_true")
        if name == "export":
            sub.add_argument("--to", type=_path, required=True)
        if name in ("check-export", "export"):
            sub.add_argument("--provisional", action="store_true")

    evaluate = command("evaluate")
    mode = evaluate.add_mutually_exclusive_group(required=True)
    mode.add_argument("--manifest", type=_path)
    mode.add_argument("--summarize", type=_path)
    mode.add_argument("--resume", type=_path)
    evaluate.add_argument("--plan-only", action="store_true")
    evaluate.add_argument("--mock", action="store_true")
    evaluate.add_argument("--live", action="store_true")
    evaluate.add_argument("--profile", type=_path)
    evaluate.add_argument("--out", type=_path)
    evaluate.add_argument("--arms", default="A,B,C")
    evaluate.add_argument("--dev-case", help="Select one case from the frozen development split")
    evaluate.add_argument("--repetitions", type=int, choices=(1, 2, 3), default=3)
    evaluate.add_argument("--seed", type=int, default=17)
    project(evaluate)

    tui = command("tui")
    profile = tui.add_mutually_exclusive_group()
    profile.add_argument("--profile", type=_path)
    profile.add_argument("--provider", choices=("gemini", "groq"))
    tui.add_argument("--plain", action="store_true", help="Print the offline dashboard")
    project(tui)
    return parser


@dataclass(slots=True)
class _Session:
    args: argparse.Namespace
    input_stream: TextIO
    out: TextIO
    err: TextIO
    mode: str
    emitted: bool = False
    cancel_event: Event | None = None
    on_run: Callable[[Path], None] | None = None
    on_progress: Callable[[str, Any], None] | None = None
    supplied_draft: IntentDraft | None = None

    def see(self, message: str) -> None:
        self.err.write(message + "\n")
        self.err.flush()

    def ask(self, prompt: str) -> str:
        self.err.write(prompt)
        self.err.flush()
        answer = self.input_stream.readline()
        if not answer:
            raise EOFError
        return answer

    def approve(self, prompt: str) -> str:
        try:
            return self.ask(prompt)
        except EOFError:
            return "no"

    def emit(self, result: CommandResult) -> None:
        self.emitted = True
        details = {"command": self.args.command, **result.details}
        envelope = CliEnvelope(
            mode=self.mode,
            status=result.status,
            reason=result.reason,
            run_id=result.run_id,
            paths=result.paths,
            verdict=result.verdict,
            details=details,
        )
        if self.args.json_output:
            self.out.write(canonical_json_str(envelope) + "\n")
            self.out.flush()
            return
        self.out.write(f"{result.status} ({result.reason})\n")
        if result.run_id:
            self.out.write(f"Run {result.run_id}\n")
        if result.verdict and result.verdict != result.status:
            self.out.write(f"Verdict {result.verdict}\n")
        for key, val in result.paths.items():
            self.out.write(f"{key.replace('_', ' ').capitalize()} {val}\n")
        for key, val in result.details.items():
            self.out.write(f"{key.replace('_', ' ').capitalize()} {canonical_json_str(val)}\n")
        self.out.flush()


def _read(path: Path, limit: int = 65536) -> bytes:
    try:
        with open_directory(path.parent) as fd:
            return read_regular(fd, path.name, limit)
    except (OSError, ValueError) as exc:
        raise ContractValidationError(
            "Expected an existing bounded regular input file", stage="intake"
        ) from exc


def _failure(error: FocusWitnessError) -> CommandResult:
    failure = error.failure
    if failure.code == "user-cancelled":
        code = 130
    elif failure.stage == "publish" or failure.code == "user-denied":
        code = 6
    elif (
        failure.code in ("invalid-input", "scope-denied", "secret-detected")
        and failure.stage == "intake"
    ):
        code = 2
    else:
        code = 7
    status = "CANCELLED" if code == 130 else "FAILED"
    return CommandResult(code, status, failure.code, {"stage": failure.stage})


def _run_result(run_dir: Path, *, inspect_only=False) -> CommandResult:
    from focuswitness.contracts import VerificationResult, validate_model_json
    from focuswitness.evidence import verify_manifest
    from focuswitness.state import resolve_cli_exit_code

    bundle = verify_manifest(run_dir)
    state = bundle.result.state
    paths = {"bundle": str(run_dir), "manifest": str(run_dir / "manifest.json")}
    if "generated/test_focus.py" in bundle.files:
        paths["test"] = str(run_dir / "generated/test_focus.py")
    details = {
        "recorded_mode": state.mode,
        "case": state.case_id,
        "parent_run": state.parent_run,
        "metrics": bundle.result.metrics.model_dump(mode="json"),
        "models": [],
    }
    if bundle.manifest.provider:
        details["provider"] = bundle.manifest.provider.provider_id
        details["actual_model"] = bundle.manifest.provider.model_id
    events = bundle.events
    wire = [
        event.payload for event in events if event.event_type in ("intent.wire", "exploration.wire")
    ]
    details["models"] = list(dict.fromkeys(item.get("model") for item in wire if item.get("model")))
    details["wire"] = [
        {
            "model": item.get("model"),
            "http_status": item.get("http_status"),
            "rate_limit": item.get("rate_limit"),
        }
        for item in wire
    ]
    details["tools_entered"] = [
        event.payload.get("name") for event in events if event.event_type == "tool.entered"
    ]
    if "verification.json" in bundle.files:
        verification = validate_model_json(VerificationResult, bundle.files["verification.json"])
        for role in ("candidate", "reference"):
            replay = getattr(verification, role)
            if replay:
                details[role] = {
                    "status": replay.status,
                    "stage": replay.stage,
                    "reason": replay.reason,
                    "expected": replay.model_dump(mode="json")["expected"],
                    "actual": replay.model_dump(mode="json")["actual"],
                    "opened_and_closed": replay.stable and replay.stage == "final",
                }
    if "checks/receipts.json" in bundle.files:
        from focuswitness.contracts import parse_strict_json

        receipt = parse_strict_json(bundle.files["checks/receipts.json"])
        details["checks"] = [
            {
                "rc": trial["process_rc"],
                "stage": trial["check"]["stage"],
                "outcome": trial["check"]["outcome"],
                "diagnostic": trial["check"]["diagnostic"],
                "build_hash": trial["check"]["build_hash"],
            }
            for trial in receipt["trials"]
        ]
        if receipt["blocker"]:
            details["check_blocker"] = receipt["blocker"]
    details["test_status"] = {
        "WITNESSED": "verified",
        "OBSERVED_MISMATCH": "provisional",
    }.get(state.verdict, "unavailable")
    code = resolve_cli_exit_code(state)
    if state.investigation_state == "CANCELLED" and state.last_reason == "user-denied":
        code = 6
    return CommandResult(
        0 if inspect_only else code,
        state.investigation_state,
        state.last_reason or "ok",
        details,
        paths,
        state.run_id,
        state.verdict,
    )


def _publish(
    session: _Session, run_dir: Path, target: Path, result: CommandResult
) -> CommandResult:
    from focuswitness.publish import approve_and_write

    if result.verdict not in ("WITNESSED", "OBSERVED_MISMATCH"):
        return CommandResult(
            6,
            "FAILED",
            "export-ineligible",
            result.details,
            result.paths,
            result.run_id,
            result.verdict,
        )
    if result.verdict == "OBSERVED_MISMATCH" and not session.args.provisional:
        return CommandResult(
            6,
            "FAILED",
            "provisional-opt-in-required",
            result.details,
            result.paths,
            result.run_id,
            result.verdict,
        )
    try:
        receipt = approve_and_write(run_dir, target.parent, target.name, confirm=session.approve)
    except FocusWitnessError as exc:
        return CommandResult(
            6,
            "FAILED",
            exc.failure.code,
            result.details | {"stage": exc.failure.stage},
            result.paths,
            result.run_id,
            result.verdict,
        )
    success = receipt.status in ("written", "identical")
    if success:
        result.paths["destination"] = str(target)
    result.details["publication"] = receipt.model_dump(mode="json")
    result.status = receipt.status.upper()
    result.reason = receipt.reason
    result.code = 0 if success else 130 if receipt.decision == "cancelled" else 6
    return result


def _profile_bytes(args: argparse.Namespace) -> bytes:
    if args.profile is not None:
        return _read(args.profile)
    from focuswitness._cli_assets import packaged_profile

    return packaged_profile(args.provider)


def _author(session: _Session) -> CommandResult:
    from focuswitness._cli_assets import intake_snapshot
    from focuswitness.config import DEFAULT_CAPS, load_case_intake, validate_sdk_profile_file
    from focuswitness.contracts import CaseSpec, canonical_json_bytes
    from focuswitness.evidence import create_run, finalize
    from focuswitness.intent import confirm
    from focuswitness.investigate import investigate
    from focuswitness.replay import ValidatedReplay
    from focuswitness.state import TERMINAL_INVESTIGATION_STATES
    from focuswitness.testcheck import verify_run

    args = session.args
    if args.command == "author":
        intake = load_case_intake(_read(args.case))
    else:

        def build_input(value):
            name = "url" if value.startswith("http://") else "root"
            return {name: value, "entry": args.entry}

        intake = load_case_intake(
            canonical_json_bytes(
                {
                    "case_id": "inline",
                    "report": args.report,
                    "candidate": build_input(args.candidate),
                    "reference": build_input(args.reference)
                    if args.reference is not None
                    else None,
                }
            )
        )
    with TemporaryDirectory(prefix="focuswitness-cli-profile-") as temp:
        profile = Path(temp) / "profile.json"
        profile.write_bytes(_profile_bytes(args))
        profile.chmod(0o600)
        summary = validate_sdk_profile_file(profile)
        session.see(f"Live mode · {summary.provider_id} · {summary.model_id}")
        candidate = intake_snapshot(
            intake.candidate,
            f"{intake.case_id[:58]}-cand",
            project_root=args.project_root,
            run_root=args.run_root,
        )
        reference = (
            intake_snapshot(
                intake.reference,
                f"{intake.case_id[:58]}-ref",
                project_root=args.project_root,
                run_root=args.run_root,
            )
            if intake.reference
            else None
        )
        case = CaseSpec(
            case_id=intake.case_id,
            report=intake.report,
            candidate=candidate.build_ref,
            reference=reference.build_ref if reference else None,
            parent_run=intake.parent_run,
            locale=intake.locale,
        )
        run = create_run(
            args.run_root,
            case_id=case.case_id,
            mode="live",
            parent_run=case.parent_run,
            reference_requested=reference is not None,
        )
        if session.on_run is not None:
            session.on_run(run.run_dir)
        if session.on_progress is not None:
            session.on_progress("intake", (case, intake))
        session.see(f"Run {run.run_id}")
        manifests = {
            "case": case,
            "candidate_manifest": candidate.manifest,
            "reference_manifest": reference.manifest if reference else None,
        }
        stage_error = None
        try:
            options = {}
            supplied_draft = intake.draft or session.supplied_draft
            if session.cancel_event is not None:
                options["cancel_event"] = session.cancel_event
            if session.on_progress is not None:
                options["diagnostic_observer"] = lambda item: session.on_progress(
                    "intent-diagnostic", item
                )
                options["on_draft_failure"] = lambda detail: session.on_progress(
                    "draft-failure", detail
                )
                options["on_disclosure"] = lambda *details: session.on_progress(
                    "disclosure", (*details, args.max_provider_requests)
                )
                options["on_review"] = lambda *details: session.on_progress(
                    "intent-review", details
                )
            intent = confirm(
                case,
                profile,
                run,
                supplied_draft=supplied_draft,
                ask=session.ask,
                show=session.see,
                **options,
            )
            if intent is not None:
                if not summary.api_key_env or not os.environ.get(summary.api_key_env, "").strip():
                    raise ContractValidationError(
                        "Set the credential for the selected profile", stage="intake"
                    )
                result = investigate(
                    case,
                    intent,
                    time.monotonic() + DEFAULT_CAPS.total_investigation_timeout_s,
                    run=run,
                    candidate=candidate,
                    profile=profile,
                    max_provider_requests=args.max_provider_requests,
                    **_verification_options(session),
                )
                if result.plan is not None:
                    verify_run(
                        run,
                        case,
                        ValidatedReplay(result.plan, intent),
                        candidate,
                        reference,
                        **_verification_options(session),
                    )
        except (FocusWitnessError, OSError, KeyboardInterrupt) as exc:
            if run.state.investigation_state in TERMINAL_INVESTIGATION_STATES:
                raise
            stage_error, _ = run.record_error(exc)
        if not os.path.lexists(run.run_dir / "manifest.json"):
            finalize(run, **manifests)
        outcome = _run_result(run.run_dir)
        if stage_error is not None:
            outcome.code = stage_error.cli_exit_code
            outcome.details["stage"] = stage_error.failure.stage
        if outcome.reason == "provider-unavailable":
            session.see("The hosted model did not complete. See the recorded provider receipts.")
        destination = getattr(args, "export_to", None)
        if destination is not None and outcome.verdict in ("WITNESSED", "OBSERVED_MISMATCH"):
            return _publish(session, run.run_dir, destination, outcome)
        return outcome


def _doctor(session: _Session) -> CommandResult:
    from focuswitness.config import DEFAULT_CAPS, validate_sdk_profile_file
    from focuswitness.testcheck import (
        _audit_interpreter,
        _environment,
        _launch,
        export_interpreter,
        export_lock_bytes,
    )

    args = session.args
    cancellation = (
        {"cancel_event": session.cancel_event} if session.cancel_event is not None else {}
    )
    if args.live and args.profile is None and args.provider is None:
        raise ContractValidationError("--live requires --provider or --profile", stage="intake")
    machine = platform.machine()
    supported_platform = sys.platform == "linux" and machine == "x86_64"
    components = {
        "python": {"version": sys.version.split()[0], "ok": sys.version_info[:2] == (3, 11)},
        "platform": {
            "system": sys.platform,
            "machine": machine,
            "ok": supported_platform,
            "remedy": None if supported_platform else "Use Ubuntu 24.04 LTS on Linux x86-64",
        },
    }
    package = resources.files("focuswitness")
    missing = [path for path in _PACKAGE_RESOURCES if not package.joinpath(path).is_file()]
    components["package_resources"] = {
        "ok": not missing,
        "missing": missing,
        "remedy": "Reinstall FocusWitness from the verified wheel" if missing else None,
    }
    for package, pinned in (
        ("focuswitness", None),
        ("pydantic", None),
        ("playwright", "1.66.0"),
        ("openminion", "0.1.26"),
        ("rich", "15.0.0"),
    ):
        try:
            current = metadata.version(package)
        except metadata.PackageNotFoundError:
            current = None
        components[package] = {
            "version": current,
            "ok": current is not None and (pinned is None or current == pinned),
        }
    with TemporaryDirectory(prefix="focuswitness-doctor-") as temp:
        root = Path(temp)
        (root / "probe").write_bytes(b"focuswitness")
        components["temporary_directory"] = {"ok": (root / "probe").read_bytes() == b"focuswitness"}
        try:
            exported = _audit_interpreter(
                export_interpreter(),
                root,
                export_lock_bytes(),
                DEFAULT_CAPS.startup_timeout_ms // 1000,
                **cancellation,
            )
        except (OSError, FocusWitnessError):
            exported = False
        components["export_python"] = {
            "ok": exported,
            "remedy": None
            if exported
            else "Set FOCUSWITNESS_EXPORT_PYTHON to the export-only venv",
        }
        report = root / "chromium.txt"
        try:
            with report.open("xb") as record:
                exit_status = _launch(
                    [sys.executable, "-I", "-c", _CHROMIUM_PROBE],
                    root,
                    _environment(root),
                    15,
                    stdout=record,
                    **cancellation,
                )
            browser_version = (
                _read(report, limit=128).decode("ascii").strip() if exit_status == 0 else ""
            )
        except (OSError, UnicodeError, FocusWitnessError):
            browser_version = ""
        components["chromium"] = {
            "ok": bool(browser_version),
            "version": browser_version or None,
            "remedy": None
            if browser_version
            else "Install Playwright Chromium and enable the sandbox",
        }
        if args.profile is not None or args.provider is not None:
            profile = root / "profile.json"
            profile.write_bytes(_profile_bytes(args))
            profile.chmod(0o600)
            summary = validate_sdk_profile_file(profile)
            components["profile"] = {
                "ok": True,
                "provider": summary.provider_id,
                "model": summary.model_id,
            }
            if args.live:
                from focuswitness.intent import draft

                if (
                    session.approve(
                        f"Authorize one hosted request to {summary.model_id}? Enter yes or no. "
                    )
                    .strip()
                    .lower()
                    != "yes"
                ):
                    return CommandResult(6, "DENIED", "user-denied", components)
                receipts = []
                try:
                    value, model = draft(
                        "When I open Delta's Edit booking dialog and dismiss with Escape, focus should return to Delta's Edit button.",
                        profile,
                        authorized_models=(summary.model_id,),
                        max_provider_requests=1,
                        wire_observer=lambda item: receipts.append(
                            {
                                "model": item.model,
                                "http_status": item.http_status,
                                "rate_limit": item.rate_limit,
                            }
                        ),
                    )
                    ok = (
                        value.subject is not None
                        and value.subject.name == "Delta"
                        and bool(receipts)
                        and receipts[-1]["http_status"] == 200
                    )
                except FocusWitnessError:
                    ok, model = False, summary.model_id
                components["live"] = {"ok": ok, "model": model, "wire": receipts}
    ok = all(component["ok"] for component in components.values())
    return CommandResult(
        0 if ok else 7,
        "OK" if ok else "FAILED",
        "ok" if ok else "preflight-failed",
        {"components": components},
    )


def _fixtures(session: _Session) -> CommandResult:
    from focuswitness._cli_assets import (
        FIXTURE_SETS,
        SHUFFLED,
        fixture_registration,
        packaged_fixture,
    )
    from focuswitness.server import SnapshotHttpServer, StaticServerRegistry

    args = session.args
    if args.shuffle_rows and args.fixture_set != "dev":
        raise ContractValidationError(
            "Row reordering requires the dev fixture pair", stage="intake"
        )
    names = SHUFFLED if args.shuffle_rows else FIXTURE_SETS[args.fixture_set]
    registry = StaticServerRegistry()
    try:
        with ExitStack() as stack:
            candidate, reference = (
                stack.enter_context(
                    SnapshotHttpServer(
                        packaged_fixture(name, role),
                        registry=registry,
                        role=role,
                        port=args.port if role == "candidate" else 0,
                    )
                )
                for name, role in zip(names, ("candidate", "reference"), strict=True)
            )
            urls = dict(zip((candidate.entry_url, reference.entry_url), names, strict=True))
            stack.enter_context(fixture_registration(args.run_root, urls))
            session.emit(
                CommandResult(
                    0,
                    "READY",
                    "ok",
                    {"set": args.fixture_set},
                    {"candidate": candidate.entry_url, "reference": reference.entry_url},
                )
            )
            while True:
                time.sleep(60)
    except KeyboardInterrupt:
        return CommandResult(130, "CANCELLED", "user-cancelled")
    except OSError as exc:
        session.see("Unable to start the fixture servers. Check that the selected port is free.")
        raise IntegrityError("Unable to bind the fixture server", stage="intake") from exc


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run a single command and emit a single JSON result when requested."""
    out, err = sys.stdout if stdout is None else stdout, sys.stderr if stderr is None else stderr
    raw = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser(stdout=out, stderr=err)
    try:
        args = parser.parse_args(raw)
    except SystemExit as exc:
        if exc.code and "--json" in raw:
            out.write(
                canonical_json_str(
                    CliEnvelope(mode="cli", status="FAILED", reason="invalid-input", paths={})
                )
                + "\n"
            )
        return int(exc.code)
    if args.command is None:
        if args.json_output:
            out.write(
                canonical_json_str(
                    CliEnvelope(mode="cli", status="FAILED", reason="invalid-input", paths={})
                )
                + "\n"
            )
        else:
            parser.print_usage(err)
        return 2

    command = args.command
    mode = {
        "author": "live",
        "investigate": "live",
        "inspect": "recorded",
        "verify": "replay",
        "check-export": "replay",
        "export": "recorded",
    }.get(command, command)
    session = _Session(args, sys.stdin if stdin is None else stdin, out, err, mode)
    if command == "tui" and not args.json_output:
        from focuswitness.tui.app import launch

        return launch(session)
    result = _execute(session)
    if not session.emitted:
        session.emit(result)
    return result.code


def _execute(session: _Session) -> CommandResult:
    args = session.args
    command = args.command
    interactive = command in ("author", "investigate", "export") or (
        command == "doctor" and args.live
    )
    try:
        ancestor = args.run_root
        while not os.path.lexists(ancestor):
            ancestor = ancestor.parent
        try:
            with open_directory(ancestor):
                pass
        except (OSError, ValueError) as exc:
            raise PolicyViolationError(
                "Run root must use existing non-symlink ancestors", stage="intake"
            ) from exc
        with ExitStack() as stack:
            if args.json_output and interactive:
                try:
                    session.input_stream = stack.enter_context(open("/dev/tty", encoding="utf-8"))
                except OSError:
                    session.see(
                        "This command requires a separate terminal for approval in JSON mode."
                    )
                    result = CommandResult(6, "DENIED", "interactive-terminal-required")
                else:
                    result = _dispatch(session)
            else:
                result = _dispatch(session)
    except FocusWitnessError as exc:
        result = _failure(exc)
        session.see(f"{exc.failure.code} at {exc.failure.stage}.")
    except ValidationError:
        result = CommandResult(2, "FAILED", "invalid-input", {"stage": "intake"})
    except KeyboardInterrupt:
        result = CommandResult(130, "CANCELLED", "user-cancelled")
    except OSError:
        result = CommandResult(7, "FAILED", "application-error", {"stage": "io"})
    return result


def _dispatch(session: _Session) -> CommandResult:
    command = session.args.command
    if command in ("author", "investigate"):
        return _author(session)
    if command == "doctor":
        return _doctor(session)
    if command == "fixtures":
        return _fixtures(session)
    if command == "tui":
        return CommandResult(2, "FAILED", "invalid-input", {"stage": "intake"})
    return _offline(session)


def _verification_options(session: _Session) -> dict[str, Any]:
    options = {}
    if session.cancel_event is not None:
        options["cancel_event"] = session.cancel_event
    if session.on_progress is not None:
        options["on_progress"] = session.on_progress
    return options


def _verify(session: _Session, original) -> CommandResult:
    from focuswitness._cli_assets import DEV, SHUFFLED, fixture_name, packaged_fixture
    from focuswitness.contracts import (
        ActionPlan,
        CaseSpec,
        ConfirmedIntent,
        canonical_json_bytes,
        sha256_canonical,
        validate_model_json,
    )
    from focuswitness.evidence import create_linked_retry, finalize, write_exclusive_artifact
    from focuswitness.export import render
    from focuswitness.fixtures import snapshot
    from focuswitness.replay import ValidatedReplay
    from focuswitness.state import TERMINAL_INVESTIGATION_STATES, ValidatePlanEvent
    from focuswitness.testcheck import verify_run

    args = session.args
    checking = args.command == "check-export"
    prior = original.result.state
    if checking and prior.verdict == "OBSERVED_MISMATCH" and not args.provisional:
        return CommandResult(4, "FAILED", "provisional-opt-in-required", verdict=prior.verdict)
    required = ("case.json", "intent.json", "plan.json")
    if any(name not in original.files for name in required):
        raise ContractValidationError("The recorded run has no replayable plan", stage="intake")
    case = validate_model_json(CaseSpec, original.files["case.json"])
    intent = validate_model_json(ConfirmedIntent, original.files["intent.json"])
    plan = validate_model_json(ActionPlan, original.files["plan.json"])
    recorded_bytes = original.files.get("generated/test_focus.py")
    if checking and (
        prior.verdict not in ("WITNESSED", "OBSERVED_MISMATCH")
        or recorded_bytes is None
        or recorded_bytes != render(intent, ValidatedReplay(plan, intent))
    ):
        raise IntegrityError(
            "Recorded test is missing or differs from trusted generation", stage="evidence"
        )
    shuffled = checking and args.shuffle_rows
    overrides = {role: getattr(args, role, None) for role in ("candidate", "reference")}

    def resolve(role: str, index: int):
        declared = getattr(case, role)
        override = overrides[role]
        if override is not None:
            return snapshot(
                override,
                build_id=declared.id if declared else f"replay-{role}",
                project_root=args.project_root,
            )
        if declared is None:
            return None
        name = fixture_name(declared.tree_hash)
        if shuffled:
            if name not in (DEV[index], SHUFFLED[index]):
                raise ContractValidationError(
                    "Row reordering requires the packaged dev comparison", stage="intake"
                )
            name = SHUFFLED[index]
        if name is None:
            session.see(f"Authorize the recorded {role} build directory with --{role} on verify.")
            raise PolicyViolationError(
                "Recorded build is unavailable from the trusted fixture inventory",
                stage="intake",
                code="scope-denied",
            )
        return packaged_fixture(name, declared.id)

    candidate = resolve("candidate", 0)
    reference = resolve("reference", 1)
    assert candidate is not None
    case = CaseSpec(
        case_id=case.case_id,
        report=case.report,
        candidate=candidate.build_ref,
        reference=reference.build_ref if reference else None,
        locale=case.locale,
        parent_run=prior.run_id,
    )
    intent = ConfirmedIntent.from_expected(
        case_id=case.case_id,
        expected=intent.expected,
        actor=intent.actor,
        approved_build_ids=tuple(build.id for build in (case.candidate, case.reference) if build),
        provider_disclosure=intent.provider_disclosure,
        issued_at=intent.issued_at,
    )
    replay = ValidatedReplay(plan, intent)
    run = create_linked_retry(
        args.run_root, prior, mode="replay", reference_requested=reference is not None
    )
    if session.on_run is not None:
        session.on_run(run.run_dir)
    write_exclusive_artifact(run.run_dir / "intent.json", canonical_json_bytes(intent))
    write_exclusive_artifact(run.run_dir / "plan.json", canonical_json_bytes(plan))
    run.append_event(
        event_type="replay.inputs",
        payload={
            "parent": prior.run_id,
            "shuffled": shuffled,
            "changed": shuffled or any(overrides.values()),
            "candidate": candidate.build_ref.tree_hash,
            "reference": reference.build_ref.tree_hash if reference else None,
        },
    )
    run.apply_transition(
        run.state.revision,
        ValidatePlanEvent(
            intent_hash=intent.intent_hash,
            consent_digest=intent.consent_digest,
            plan_hash=sha256_canonical(plan),
        ),
    )
    session.see(f"Replay mode · Run {run.run_id}")
    try:
        verify_run(run, case, replay, candidate, reference, **_verification_options(session))
    except KeyboardInterrupt as exc:
        if run.state.investigation_state in TERMINAL_INVESTIGATION_STATES:
            raise
        error, _ = run.record_error(exc)
        finalize(
            run,
            case=case,
            candidate_manifest=candidate.manifest,
            reference_manifest=reference.manifest if reference is not None else None,
        )
        outcome = _run_result(run.run_dir)
        outcome.code = error.cli_exit_code
        return outcome
    outcome = _run_result(run.run_dir)
    outcome.details["comparison"] = (
        "shuffled" if shuffled else "changed" if any(overrides.values()) else "recorded"
    )
    if checking:
        has_expected = (
            outcome.verdict == prior.verdict
            and outcome.verdict in ("WITNESSED", "OBSERVED_MISMATCH")
            and "test" in outcome.paths
            and _read(Path(outcome.paths["test"])) == recorded_bytes
        )
        outcome.code = 0 if has_expected else 4
        if not has_expected:
            outcome.reason = "export-disagreement"
    return outcome


def _evaluate(session: _Session) -> CommandResult:
    from focuswitness import benchmark
    from focuswitness.benchmark_metrics import summarize

    args = session.args
    if args.summarize is not None:
        if args.out or args.profile or args.live or args.plan_only or args.mock or args.dev_case:
            raise ContractValidationError(
                "Summary mode accepts an existing ledger only", stage="intake"
            )
        summary = summarize(args.project_root, args.summarize)
        return CommandResult(
            0 if summary["finished"] == summary["scheduled"] else 7,
            "OK" if summary["finished"] == summary["scheduled"] else "INCOMPLETE",
            "benchmark-summary",
            summary,
        )
    if args.resume is not None:
        if args.out or args.plan_only or args.mock or args.dev_case:
            raise ContractValidationError(
                "Resume mode uses the frozen output and protocol", stage="intake"
            )
        out = args.resume
    else:
        out = args.out
        if out is None:
            raise ContractValidationError("Benchmark runs require --out", stage="intake")
        if os.path.lexists(out):
            return CommandResult(6, "FAILED", "path-conflict")
        arms = tuple(args.arms.split(","))
        if set(arms) - {"A"} and not any((args.mock, args.live, args.plan_only)):
            raise PolicyViolationError(
                "Select --plan-only before separately authorizing live inference", stage="benchmark"
            )
        if args.mock and args.live:
            raise PolicyViolationError(
                "Synthetic responses are exclusive to mock runs", stage="benchmark"
            )
        protocol = benchmark.prepare(
            args.project_root,
            args.manifest,
            args.profile,
            out,
            arms=arms,
            repetitions=args.repetitions,
            seed=args.seed,
            mock=args.mock,
            dev_case=args.dev_case,
        )
        if args.plan_only:
            return CommandResult(
                0,
                "OK",
                "benchmark-frozen",
                protocol.model_dump(mode="json"),
                paths={"benchmark": str(out)},
            )
        if not args.json_output:
            session.see(
                f"Frozen {len(protocol.schedule)} attempts. Provider request ceiling {protocol.request_ceiling}.",
            )
            for item in protocol.schedule:
                session.see(f"{item.attempt} {item.case_id} {item.arm} {item.rep}")
    result = benchmark.execute(args.project_root, out, args.profile, allow_live=args.live)
    return CommandResult(
        7 if result["unrun"] else 0,
        "INCOMPLETE" if result["unrun"] else "OK",
        "benchmark-incomplete" if result["unrun"] else "benchmark-accounted",
        result,
        paths={"benchmark": str(out)},
    )


def _offline(session: _Session) -> CommandResult:
    from focuswitness._cli_assets import recorded_path
    from focuswitness.evidence import verify_manifest

    args = session.args
    if args.command == "evaluate":
        return _evaluate(session)
    persist = args.run_root if args.command == "export" else None
    with recorded_path(args.bundle, persist_at=persist) as path:
        bundle = verify_manifest(path)
        if args.command in ("verify", "check-export"):
            return _verify(session, bundle)
        outcome = _run_result(path, inspect_only=True)
        if args.command == "export":
            return _publish(session, path, args.to, outcome)
        if path != args.bundle:
            outcome.paths = {"bundle": str(args.bundle)}
        return outcome


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
