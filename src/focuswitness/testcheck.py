"""Run only freshly regenerated tests in an isolated, export-only interpreter."""

from __future__ import annotations

import ast
import os
import signal
import stat
import subprocess
import tempfile
import time
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path
from threading import Event
from typing import Any, Literal

from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    BuildRef,
    CanonicalModel,
    CaseSpec,
    NonNegInt,
    PosInt,
    ReplayResult,
    SemanticTarget,
    SentinelKind,
    Sha256Hex,
    Slug,
    TestCheck,
    TraceStage,
    Uuid4Str,
    VerificationResult,
    canonical_json_bytes,
    parse_strict_json,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.errors import (
    SCHEMA_VERSION,
    FocusWitnessError,
    IntegrityError,
    StateConflictError,
)
from focuswitness.evidence import RunController, write_exclusive_artifact
from focuswitness.evidence import finalize as seal_run
from focuswitness.export import render
from focuswitness.fixtures import BuildSnapshot
from focuswitness.intent import load_confirmed
from focuswitness.replay import ValidatedReplay, run_build
from focuswitness.server import RegisteredServer, SnapshotHttpServer, StaticServerRegistry
from focuswitness.state import (
    CancelInvestigationEvent,
    CompleteInconclusiveEvent,
    CompleteNoMismatchEvent,
    CompleteObservedMismatchEvent,
    CompleteWitnessedEvent,
    FailInvestigationEvent,
    RequestClarificationEvent,
    StartCheckingTestEvent,
    StartReplayEvent,
)
from focuswitness.verdict import Preclassification, finalize, preclassify

_NODE = "test_focus.py::test_focus_return"
_LIFECYCLE = ("initial", "activate", "open", "dismiss", "closed", "final")
_LIMIT = 65_536
_PACKAGE_ROOT = Path(__file__).resolve().parents[2]
_DIGEST_LOCK = "requirements-export.lock"


def export_interpreter(python: Path | None = None) -> Path:
    return Path(
        python
        or os.environ.get("FOCUSWITNESS_EXPORT_PYTHON")
        or _PACKAGE_ROOT / ".venv-export/bin/python"
    ).absolute()


def export_lock_bytes() -> bytes:
    return files("focuswitness").joinpath("resources", _DIGEST_LOCK).read_bytes()


class _Phase(CanonicalModel):
    node: str
    phase: Literal["setup", "call", "teardown"]
    outcome: Literal["passed", "failed", "skipped"]
    xfail: bool


class _Exception(CanonicalModel):
    phase: str
    type: str
    mismatch: bool
    guard: bool
    file: str
    line: PosInt
    site: str | None
    stage: TraceStage | None
    code: Slug | None
    expected: SemanticTarget | None
    actual: SemanticTarget | SentinelKind | None


class _Observation(CanonicalModel):
    stage: Literal["final"]
    expected: SemanticTarget
    actual: SemanticTarget | SentinelKind
    lifecycle: tuple[str, ...]
    trigger: SemanticTarget
    dialog: str
    subject_proof: str
    activate: str
    dismiss: str
    dismiss_target: SemanticTarget | None


class _HookReport(CanonicalModel):
    execution_id: Uuid4Str
    before: Sha256Hex
    after: Sha256Hex
    rc: int
    items: tuple[str, ...]
    collection_errors: NonNegInt
    reports: tuple[_Phase, ...]
    observations: tuple[_Observation, ...]
    exception: _Exception | None


class DetachedReceipt(CanonicalModel):
    """Durable process and hook facts, with paths reduced to the selected test name."""

    check: TestCheck
    process_rc: int | None = None
    collected: NonNegInt = 0
    phases: tuple[_Phase, ...] = ()
    exception_type: str | None = None
    exception_file: Literal["test_focus.py"] | None = None
    exception_line: PosInt | None = None
    exception_site: str | None = None
    lifecycle: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Certification:
    verification: VerificationResult | None
    receipts: tuple[DetachedReceipt, ...] = ()
    blocker: Slug | None = None
    lock_hash: Sha256Hex | None = None
    template_hash: Sha256Hex | None = None
    template_version: int | None = None
    assertion_site: str | None = None
    assertion_line: int | None = None


@dataclass(frozen=True, slots=True)
class _Artifact:
    source: bytes
    digest: Sha256Hex
    version: int
    site: str
    line: int


def _artifact(source: bytes) -> _Artifact:
    tree = ast.parse(source)
    assignments = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in ("TEMPLATE_VERSION", "ASSERTION_SITE")
    }
    (test,) = (
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "test_focus_return"
    )
    (assertion,) = (
        node
        for node in ast.walk(test)
        if isinstance(node, ast.Raise)
        and isinstance(node.exc, ast.Call)
        and isinstance(node.exc.func, ast.Name)
        and node.exc.func.id == "FocusReturnMismatch"
    )
    return _Artifact(
        source,
        sha256_bytes(source),
        assignments["TEMPLATE_VERSION"],
        assignments["ASSERTION_SITE"],
        assertion.lineno,
    )


def _read_private(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise IntegrityError("Expected a private regular file")
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise IntegrityError("Private file exceeds the receipt size limit")
    return data


def _environment(directory: Path, url: str | None = None) -> dict[str, str]:
    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright"))
    env = {
        "PATH": os.defpath,
        "HOME": str(directory),
        "TMPDIR": str(directory),
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PLAYWRIGHT_BROWSERS_PATH": "0" if browsers == "0" else str(Path(browsers).absolute()),
    }
    if url is not None:
        env["FOCUSWITNESS_BASE_URL"] = url
    return env


def _launch(
    args: list[str],
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    *,
    stdout=subprocess.DEVNULL,
    cancel_event: Event | None = None,
) -> int | None:
    _check_cancel(cancel_event)
    with subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=stdout,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as proc:
        try:
            if cancel_event is None:
                return proc.wait(timeout=timeout)
            deadline = time.monotonic() + timeout
            while (remaining := deadline - time.monotonic()) > 0:
                _check_cancel(cancel_event)
                try:
                    return proc.wait(timeout=min(0.1, remaining))
                except subprocess.TimeoutExpired:
                    continue
            raise subprocess.TimeoutExpired(args, timeout)
        except BaseException as exc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            if isinstance(exc, subprocess.TimeoutExpired):
                return None
            raise


def _check_cancel(cancel_event: Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise KeyboardInterrupt


_AUDIT = """
import importlib.metadata as metadata
import importlib.util
import json
import sys

def name(item):
    return item.metadata["Name"].lower().replace("_", "-")

assert sys.version_info[:2] == (3, 11) and sys.prefix != sys.base_prefix
assert importlib.util.find_spec("focuswitness") is None
assert importlib.util.find_spec("openminion") is None
print(json.dumps({name(item): item.version for item in metadata.distributions()}))
"""


def _audit_interpreter(
    python: Path, cwd: Path, lock: bytes, timeout: int, *, cancel_event: Event | None = None
) -> bool:
    expected = dict(
        line.split()[0].split("==")
        for line in lock.decode().splitlines()
        if line and not line.startswith("#")
    )
    destination = cwd / "interpreter.json"
    with destination.open("xb") as stream:
        rc = _launch(
            [str(python), "-I", "-c", _AUDIT],
            cwd,
            _environment(cwd),
            timeout,
            stdout=stream,
            **({"cancel_event": cancel_event} if cancel_event is not None else {}),
        )
    return rc == 0 and parse_strict_json(_read_private(destination)) == expected


def _matches_observation(observation: _Observation, validated: ValidatedReplay) -> bool:
    plan = validated.plan
    return (
        observation.lifecycle == _LIFECYCLE
        and observation.trigger == plan.trigger
        and observation.dialog == plan.dialog_name
        and observation.subject_proof == plan.subject_proof
        and observation.activate == plan.activate
        and observation.dismiss == plan.dismiss
        and observation.dismiss_target == plan.dismiss_target
    )


def _interpret(
    report: _HookReport,
    rc: int,
    execution_id: Uuid4Str,
    artifact: _Artifact,
    source_path: Path,
    validated: ValidatedReplay,
) -> tuple[
    Literal["pass", "focus-fail", "other-fail", "error"],
    Slug,
    TraceStage | None,
    SemanticTarget | None,
    SemanticTarget | SentinelKind | None,
]:
    if (
        report.execution_id != execution_id
        or report.before != artifact.digest
        or report.after != artifact.digest
        or report.rc != rc
    ):
        return "error", "invalid-receipt", None, None, None
    if report.collection_errors or report.items != (_NODE,):
        return "error", "collection-error", None, None, None
    reports = report.reports
    if any(item.xfail or item.outcome == "skipped" for item in reports):
        return "error", "skipped", None, None, None
    for item in reports:
        if item.phase != "call" and item.outcome == "failed":
            return "error", f"{item.phase}-error", None, None, None
    if tuple(item.phase for item in reports) != ("setup", "call", "teardown") or any(
        item.node != _NODE for item in reports
    ):
        return "error", "incomplete-test", None, None, None
    error = report.exception
    observation = report.observations[0] if len(report.observations) == 1 else None
    if observation is not None and _matches_observation(observation, validated):
        expected, actual = observation.expected, observation.actual
        if rc == 0 and reports[1].outcome == "passed" and error is None and actual == expected:
            return "pass", "ok", "final", expected, actual
        if (
            rc == 1
            and reports[1].outcome == "failed"
            and error is not None
            and error.mismatch
            and error.type == "FocusReturnMismatch"
            and error.phase == "call"
            and error.file == str(source_path)
            and error.line == artifact.line
            and error.site == artifact.site
            and error.stage == "final"
            and error.code == "wrong-focus"
            and actual != expected
            and error.actual == actual
            and error.expected == expected
        ):
            return "focus-fail", "wrong-focus", "final", expected, actual
    if rc == 1 and reports[1].outcome == "failed" and error is not None and error.guard:
        return "other-fail", error.code or "guard-failed", error.stage, None, None
    return "error", "unexpected-test-result", None, None, None


def _trial(
    artifact: _Artifact,
    validated: ValidatedReplay,
    pre: Preclassification,
    server: RegisteredServer,
    trial: int,
    python: Path,
    cwd: Path,
    timeout: int,
    *,
    cancel_event: Event | None = None,
) -> DetachedReceipt:
    source_path = cwd / "test_focus.py"
    source_path.write_bytes(artifact.source)
    source_path.chmod(0o400)
    bootstrap = cwd / "bootstrap.py"
    bootstrap.write_bytes(Path(__file__).with_name("_pytest_trial.py").read_bytes())
    (cwd / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    execution_id = str(uuid.uuid4())
    started = time.monotonic()
    rc = None
    report = None
    outcome, diagnostic, stage, expected, actual = "error", "startup-error", None, None, None
    try:
        if sha256_bytes(_read_private(source_path)) != artifact.digest:
            raise IntegrityError("Private test copy differs from the trusted rendering")
        rc = _launch(
            [str(python), "-I", str(bootstrap), str(source_path), execution_id],
            cwd,
            _environment(cwd, server.entry_url),
            timeout,
            **({"cancel_event": cancel_event} if cancel_event is not None else {}),
        )
        if rc is None:
            diagnostic = "timeout"
        else:
            diagnostic = "invalid-receipt"
            report = validate_model_json(_HookReport, _read_private(cwd / "result.json"))
            if sha256_bytes(_read_private(source_path)) != artifact.digest:
                diagnostic = "hash-drift"
            else:
                outcome, diagnostic, stage, expected, actual = _interpret(
                    report, rc, execution_id, artifact, source_path, validated
                )
    except (OSError, FocusWitnessError):
        pass
    if rc == 0 and outcome != "pass":
        # TestCheck reserves rc 0 for an accepted pass. Keep the raw process status separately.
        check_rc = None
    else:
        check_rc = rc
    exception = report.exception if report else None
    return DetachedReceipt(
        check=TestCheck(
            file_hash=artifact.digest,
            build_hash=server.tree_hash,
            binding=pre.binding,
            execution_id=execution_id,
            actual=actual,
            expected=expected,
            trial=trial,
            rc=check_rc,
            node_id=_NODE,
            outcome=outcome,
            stage=stage,
            duration_ms=int((time.monotonic() - started) * 1000),
            diagnostic=diagnostic,
        ),
        process_rc=rc,
        collected=len(report.items) if report else 0,
        phases=report.reports if report else (),
        exception_type=exception.type if exception else None,
        exception_file="test_focus.py"
        if exception and exception.file == str(source_path)
        else None,
        exception_line=exception.line if exception and exception.file == str(source_path) else None,
        exception_site=exception.site if exception else None,
        lifecycle=report.observations[0].lifecycle
        if report and len(report.observations) == 1
        else (),
    )


def _registered(
    registry: StaticServerRegistry,
    url: str | None,
    build: BuildRef,
    role: Literal["candidate", "reference"],
) -> RegisteredServer:
    if url is None:
        raise IntegrityError("Missing registered export build URL", stage="export")
    server = registry.resolve_origin(url, expected_tree_hash=build.tree_hash)
    if server.entry_url != url or server.role != role or server.snapshot.build_ref != build:
        raise IntegrityError("Export URL does not identify the authorized build", stage="export")
    return server


def check(
    pre: Preclassification,
    validated: ValidatedReplay,
    *,
    case: CaseSpec,
    registry: StaticServerRegistry,
    candidate_url: str,
    reference_url: str | None = None,
    python: Path | None = None,
    source: bytes | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
    cancel_event: Event | None = None,
    on_progress: Callable[[str, Any], None] | None = None,
) -> Certification:
    """Certify the trusted rendering against the independent replay evidence."""
    if pre.disposition not in ("eligible_pair", "eligible_single"):
        return Certification(finalize(pre, ()))

    paired = pre.disposition == "eligible_pair"
    if (
        pre.binding.intent_hash != validated.intent.intent_hash
        or pre.binding.plan_hash != sha256_canonical(validated.plan)
        or pre.expected != validated.intent.expected
        or validated.intent.case_id != case.case_id
        or pre.candidate is None
        or pre.candidate.binding != pre.binding
        or pre.candidate.build_hash != case.candidate.tree_hash
        or pre.reference_requested != paired
        or (case.reference is not None) != paired
        or (pre.reference is not None) != paired
        or (reference_url is not None) != paired
        or {build.id for build in (case.candidate, case.reference) if build is not None}
        != set(validated.intent.approved_build_ids)
    ):
        return Certification(finalize(pre, ()), blocker="replay-binding")

    try:
        trusted = render(validated.intent, validated)
    except (OSError, FocusWitnessError):
        return Certification(finalize(pre, ()), blocker="generation-failed")
    if source is not None and source != trusted:
        return Certification(finalize(pre, ()), blocker="untrusted-test")
    artifact = _artifact(trusted)
    template = files("focuswitness").joinpath("templates/test_focus.py.tmpl").read_bytes()
    receipts: list[DetachedReceipt] = []
    lock_hash = None

    def finish(blocker: Slug | None = None) -> Certification:
        return Certification(
            verification=finalize(pre, tuple(receipt.check for receipt in receipts)),
            receipts=tuple(receipts),
            blocker=blocker,
            lock_hash=lock_hash,
            template_hash=sha256_bytes(template),
            template_version=artifact.version,
            assertion_site=artifact.site,
            assertion_line=artifact.line,
        )

    builds: list[tuple[BuildRef, RegisteredServer, ReplayResult]] = []
    try:
        builds.append(
            (
                case.candidate,
                _registered(registry, candidate_url, case.candidate, "candidate"),
                pre.candidate,
            )
        )
        if case.reference is not None and pre.reference is not None:
            if (
                pre.reference.binding != pre.binding
                or pre.reference.build_hash != case.reference.tree_hash
            ):
                return finish("replay-binding")
            builds.append(
                (
                    case.reference,
                    _registered(registry, reference_url, case.reference, "reference"),
                    pre.reference,
                )
            )
    except FocusWitnessError:
        return finish("registered-build-mismatch")

    # Fewer than three trials cannot satisfy the certification contract.
    if caps.export_trials_per_build != 3:
        return finish("trial-limit")
    python = export_interpreter(python)
    try:
        lock = export_lock_bytes()
        lock_hash = sha256_bytes(lock)
        with tempfile.TemporaryDirectory(prefix="focuswitness-check-") as private:
            root = Path(private).resolve()
            cancellation = {"cancel_event": cancel_event} if cancel_event is not None else {}
            if not _audit_interpreter(
                python, root, lock, caps.offline_check_timeout_s, **cancellation
            ):
                return finish("export-environment-invalid")
            for build, server, replay in builds:
                for trial in range(1, 4):
                    if (
                        registry.resolve_origin(
                            server.entry_url, expected_tree_hash=build.tree_hash
                        )
                        != server
                    ):
                        return finish("registered-build-mismatch")
                    cwd = root / f"{server.role}-{trial}"
                    cwd.mkdir(mode=0o700)
                    receipt = _trial(
                        artifact,
                        validated,
                        pre,
                        server,
                        trial,
                        python,
                        cwd,
                        caps.offline_check_timeout_s,
                        **cancellation,
                    )
                    receipts.append(receipt)
                    if on_progress is not None:
                        on_progress("detached", (server.role, receipt.check))
                    expected_outcome = "focus-fail" if server.role == "candidate" else "pass"
                    if receipt.check.outcome != expected_outcome:
                        return finish(
                            receipt.check.diagnostic
                            if receipt.check.outcome in ("error", "other-fail")
                            else "test-disagreement"
                        )
                    if (
                        receipt.check.actual != replay.actual
                        or receipt.check.expected != replay.expected
                    ):
                        return finish("semantic-disagreement")
    except FocusWitnessError:
        return finish("export-integrity-error")
    except OSError:
        return finish("export-environment-unavailable" if not receipts else "export-io-error")
    return finish()


def verify_run(
    run: RunController,
    case: CaseSpec,
    validated: ValidatedReplay,
    candidate: BuildSnapshot | None,
    reference: BuildSnapshot | None = None,
    *,
    python: Path | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
    source: bytes | None = None,
    cancel_event: Event | None = None,
    on_progress: Callable[[str, Any], None] | None = None,
) -> Certification:
    """Advance a validated investigation through independent replay and certification."""
    state = run.state
    if state.investigation_state != "PLAN_VALIDATED":
        raise StateConflictError("Run must have a validated plan", stage="replay")
    if (
        state.plan_hash != sha256_canonical(validated.plan)
        or validated.intent != load_confirmed(case, run)
        or _read_private(run.run_dir / "plan.json") != canonical_json_bytes(validated.plan)
        or (not state.reference_requested and (case.reference is not None or reference is not None))
        or (candidate is not None and candidate.build_ref != case.candidate)
        or (reference is not None and reference.build_ref != case.reference)
    ):
        raise IntegrityError("Verification inputs do not match the recorded run", stage="replay")
    revision = run.apply_transition(state.revision, StartReplayEvent()).revision
    cancellation = {"cancel_event": cancel_event} if cancel_event is not None else {}
    _check_cancel(cancel_event)
    cand = run_build(
        validated,
        candidate,
        case=case,
        role="candidate",
        run_id=run.run_id,
        caps=caps,
        **cancellation,
    )
    if on_progress is not None:
        on_progress("replay", ("candidate", cand))
    _check_cancel(cancel_event)
    ref = (
        run_build(
            validated,
            reference,
            case=case,
            role="reference",
            run_id=run.run_id,
            caps=caps,
            **cancellation,
        )
        if case.reference is not None
        else None
    )
    if ref is not None and on_progress is not None:
        on_progress("replay", ("reference", ref))
    _check_cancel(cancel_event)
    pre = preclassify(
        validated.intent,
        cand,
        state.reference_requested,
        ref,
        run_id=run.run_id,
        plan=validated.plan,
        case=case,
    )
    traces = run.run_dir / "traces"
    traces.mkdir(mode=0o700)
    for role, replay in (("candidate", cand), ("reference", ref)):
        if replay is not None and replay.trace is not None:
            write_exclusive_artifact(traces / f"{role}.json", canonical_json_bytes(replay.trace))

    artifact_hash = None
    eligible = pre.disposition in ("eligible_pair", "eligible_single")
    result = Certification(finalize(pre, ()))
    if eligible:
        assert candidate is not None
        generated = run.run_dir / "generated"
        artifact_path = generated / "test_focus.py"
        try:
            trusted = render(validated.intent, validated)
            if source is not None and source != trusted:
                result = replace(result, blocker="untrusted-test")
            else:
                source = trusted if source is None else source
                generated.mkdir(mode=0o700)
                write_exclusive_artifact(artifact_path, source)
                artifact_hash = sha256_bytes(source)
        except (OSError, FocusWitnessError):
            result = replace(result, blocker="generation-failed")
    if artifact_hash is not None:
        revision = run.apply_transition(
            revision, StartCheckingTestEvent(artifact_hash=artifact_hash)
        ).revision
        registry = StaticServerRegistry()
        try:
            with ExitStack() as stack:
                candidate_server = stack.enter_context(
                    SnapshotHttpServer(candidate, registry=registry, role="candidate")
                )
                reference_url = None
                if reference is not None:
                    reference_url = stack.enter_context(
                        SnapshotHttpServer(reference, registry=registry, role="reference")
                    ).entry_url
                result = check(
                    pre,
                    validated,
                    case=case,
                    registry=registry,
                    candidate_url=candidate_server.entry_url,
                    reference_url=reference_url,
                    python=python,
                    source=_read_private(artifact_path),
                    caps=caps,
                    **cancellation,
                    **({"on_progress": on_progress} if on_progress is not None else {}),
                )
        except (OSError, FocusWitnessError):
            result = Certification(finalize(pre, ()), blocker="export-startup-error")
        try:
            unchanged = _read_private(artifact_path) == source
        except (OSError, FocusWitnessError):
            unchanged = False
        if not unchanged:
            # Preserve the trial receipts, but never certify a changed artifact.
            result = replace(result, verification=finalize(pre, ()), blocker="hash-drift")
    _check_cancel(cancel_event)
    verification = result.verification
    if verification is not None:
        write_exclusive_artifact(
            run.run_dir / "verification.json", canonical_json_bytes(verification)
        )
    if eligible:
        checks = run.run_dir / "checks"
        checks.mkdir(mode=0o700)
        write_exclusive_artifact(
            checks / "receipts.json",
            canonical_json_bytes(
                {
                    "schema_version": SCHEMA_VERSION,
                    "run_id": run.run_id,
                    "artifact_hash": artifact_hash,
                    "lock_hash": result.lock_hash,
                    "template_hash": result.template_hash,
                    "template_version": result.template_version,
                    "assertion_site": result.assertion_site,
                    "assertion_line": result.assertion_line,
                    "blocker": result.blocker,
                    "trials": [receipt.model_dump() for receipt in result.receipts],
                }
            ),
        )
    if verification is None:
        event = (
            CancelInvestigationEvent(reason=pre.reason)
            if pre.disposition == "CANCELLED"
            else FailInvestigationEvent(reason=pre.reason)
        )
    elif verification.verdict == "WITNESSED":
        assert artifact_hash is not None
        event = CompleteWitnessedEvent(artifact_hash=artifact_hash, verification=verification)
    elif verification.verdict == "OBSERVED_MISMATCH":
        assert artifact_hash is not None
        event = CompleteObservedMismatchEvent(
            artifact_hash=artifact_hash, verification=verification
        )
    elif verification.verdict == "NO_MISMATCH":
        event = CompleteNoMismatchEvent(
            reason="both-pass" if state.reference_requested else "candidate-pass"
        )
    elif verification.verdict == "NEEDS_CLARIFICATION":
        event = RequestClarificationEvent(reason=verification.reason)
    else:
        event = CompleteInconclusiveEvent(reason=verification.reason)
    run.apply_transition(revision, event)
    seal_run(
        run,
        case=case,
        candidate_manifest=candidate.manifest if candidate is not None else None,
        reference_manifest=reference.manifest if reference is not None else None,
    )
    return result
