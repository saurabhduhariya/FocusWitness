"""Frozen comparison scheduling, isolated authoring, and durable attempt evidence."""

from __future__ import annotations

import argparse
import fcntl
import os
import platform
import random
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from focuswitness import baselines
from focuswitness._storage import open_directory, read_regular, write_private
from focuswitness.benchmark_layout import reordered
from focuswitness.config import (
    DEFAULT_CAPS,
    GEMINI_MODEL,
    project_case_view,
    validate_sdk_profile_file,
)
from focuswitness.contracts import (
    BenchmarkArm,
    BenchmarkResult,
    BenchmarkSplit,
    BrowserObservation,
    CanonicalModel,
    CaseSpec,
    ConfirmedIntent,
    ExpectedBehavior,
    ProviderDisclosure,
    SemanticTarget,
    Sha256Hex,
    Slug,
    StrictBool,
    UtcTimestamp,
    Uuid4Str,
    VerificationResult,
    WireRequestCapture,
    canonical_json_bytes,
    parse_strict_json,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.corpus import _read_corpus_file, _safe_project_file, verify_corpus_freeze
from focuswitness.errors import (
    ContractValidationError,
    FocusWitnessError,
    IntegrityError,
    PolicyViolationError,
)
from focuswitness.evidence import (
    create_run,
    finalize,
    load_events,
    verify_manifest,
    write_exclusive_artifact,
)
from focuswitness.fixtures import snapshot
from focuswitness.investigate import InvestigationResult, investigate
from focuswitness.replay import ValidatedReplay, validate
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry
from focuswitness.state import (
    BeginIntentEvent,
    CancelInvestigationEvent,
    CompleteInconclusiveEvent,
    ConfirmIntentEvent,
    FailInvestigationEvent,
    RequestClarificationEvent,
    StartExploringEvent,
    ValidatePlanEvent,
)
from focuswitness.testcheck import export_interpreter, verify_run
from focuswitness.tools import BrowserToolSession

if TYPE_CHECKING:
    from focuswitness.sdk import ProviderTransport

FREEZE_HASH = "a1df3012cee1aca01af522e40bbf98940b6a7ccaac47b3af4e98a17de0e505d3"
REQUEST_CAPS = {"A": 0, "B": 1, "C": 8}
REQUEST_INTERVAL = 16
MAX_LEDGER_BYTES = 10 * 1024 * 1024


class Attempt(CanonicalModel):
    attempt: Uuid4Str
    case_id: Slug
    arm: BenchmarkArm
    rep: int
    reorder: StrictBool = False


class Protocol(CanonicalModel):
    schema_version: Literal[1] = 1
    mode: Literal["deterministic", "mock", "live"]
    split: BenchmarkSplit
    repetitions: int
    seed: int
    arms: tuple[BenchmarkArm, ...]
    schedule: tuple[Attempt, ...]
    freeze_hash: Sha256Hex
    manifest_hash: Sha256Hex
    code_hash: Sha256Hex
    commit: str
    profile_hash: Sha256Hex | None
    model: str | None
    request_caps: dict[str, int]
    request_ceiling: int
    request_interval_seconds: int
    output_token_cap: int
    controls: dict[str, int]
    environment: dict[str, str]


class Trial(CanonicalModel):
    result: BenchmarkResult
    evidence_hash: Sha256Hex | None = None
    initial_hash: Sha256Hex | None = None
    proof: VerificationResult | None = None
    artifact_hash: Sha256Hex | None = None
    reordered_run: Uuid4Str | None = None
    reordered_hash: Sha256Hex | None = None
    reordered_verdict: str | None = None
    opening_guard: Slug | None = None
    wires: tuple[WireRequestCapture, ...] = ()
    tool_completions: int = 0
    author_ms: int | None = None
    observation_ms: int | None = None
    sdk_startup_ms: int | None = None


class Entry(CanonicalModel):
    protocol_hash: Sha256Hex
    previous: Sha256Hex | None
    attempt: Uuid4Str
    at: UtcTimestamp
    state: Literal["started", "finished"]
    trial: Trial | None = None


def _error(message: str) -> IntegrityError:
    return IntegrityError(message, stage="benchmark")


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def schedule(
    case_ids: tuple[str, ...], arms: tuple[BenchmarkArm, ...], repetitions: int, seed: int
) -> tuple[Attempt, ...]:
    if (
        not case_ids
        or len(set(case_ids)) != len(case_ids)
        or not arms
        or len(arms) != len(set(arms))
        or not set(arms) <= set(REQUEST_CAPS)
        or repetitions not in (1, 2, 3)
        or not 0 <= seed <= 2**32 - 1
    ):
        raise ContractValidationError("Invalid benchmark schedule inputs", stage="intake")
    order = random.Random(seed)
    codes = random.Random(f"focuswitness-benchmark-v1:{seed}")
    groups = [(case, rep) for case in sorted(case_ids) for rep in range(1, repetitions + 1)]
    order.shuffle(groups)
    attempts = []
    for index, (case, rep) in enumerate(groups):

        def add(arm: BenchmarkArm, trial_rep: int, reverse: bool = False) -> None:
            attempts.append(
                Attempt(
                    attempt=str(UUID(int=codes.getrandbits(128), version=4)),
                    case_id=case,
                    arm=arm,
                    rep=trial_rep,
                    reorder=reverse,
                )
            )

        if rep == 1 and "A" in arms:
            add("A", 1)
        for arm in ("B", "C") if index % 2 == 0 else ("C", "B"):
            if arm in arms:
                add(arm, rep)
        if rep == 1 and "A" in arms:
            add("A", 2, True)
    return tuple(attempts)


def _git(project: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(project), *args], capture_output=True, text=True, check=False, timeout=5
    )
    if result.returncode != 0:
        raise _error("Benchmark source must be in a verified Git checkout")
    return result.stdout.strip()


def _source_hash(project: Path) -> str:
    source = Path(__file__).resolve().parent
    entries = [
        (path.relative_to(source).as_posix(), sha256_bytes(path.read_bytes()))
        for path in sorted(source.rglob("*"))
        if path.suffix in (".py", ".tmpl")
    ]
    for name in ("uv.lock", "pyproject.toml", "requirements-export.lock"):
        entries.append((name, sha256_bytes((project / name).read_bytes())))
    return sha256_canonical(entries)


def _environment() -> dict[str, str]:
    from playwright import __file__ as playwright_module

    browser_versions = (
        Path(playwright_module).parent / "driver" / "package" / "browsers.json"
    ).read_bytes()
    return {
        "machine": platform.machine(),
        "system": platform.platform(),
        "cpu_count": str(os.cpu_count()),
        "ram_bytes": str(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")),
        "python": platform.python_version(),
        "playwright": version("playwright"),
        "browser_inventory_sha256": sha256_bytes(browser_versions),
        "browser_directory_digest": sha256_bytes(
            os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").encode()
        ),
        "export_interpreter_digest": sha256_bytes(str(export_interpreter()).encode()),
        "openminion": version("openminion"),
    }


def _profile(profile: Path | None):
    if profile is None:
        return None
    value = validate_sdk_profile_file(profile)
    if value.provider_id != "gemini" or value.model_id != GEMINI_MODEL:
        raise PolicyViolationError(
            "Phase 12 requires the qualified Gemini profile", stage="benchmark"
        )
    return value


def prepare(
    project: Path,
    manifest_path: Path,
    profile: Path | None,
    out: Path,
    *,
    arms: tuple[BenchmarkArm, ...] = ("A", "B", "C"),
    repetitions: int = 3,
    seed: int = 17,
    mock: bool = False,
    dev_case: str | None = None,
) -> Protocol:
    verified = verify_corpus_freeze(
        project_root=project, expected_freeze_hash=FREEZE_HASH, load_oracles=False
    )
    freeze = verified["freeze"]
    requested = manifest_path.absolute()
    if requested not in (project / freeze.dev_manifest, project / freeze.heldout_manifest):
        raise PolicyViolationError("Select a pinned corpus v2 split manifest", stage="benchmark")
    split: BenchmarkSplit = "dev" if requested == project / freeze.dev_manifest else "heldout"
    if mock and split != "dev":
        raise PolicyViolationError(
            "Synthetic provider smoke uses the development split", stage="benchmark"
        )
    descriptor = verified[f"{split}_manifest"]
    case_ids = tuple(c.case_id for c in descriptor.cases)
    if dev_case is not None:
        if split != "dev" or dev_case not in case_ids:
            raise ContractValidationError(
                "Select a case in the frozen development split", stage="benchmark"
            )
        case_ids = (dev_case,)
    planned = schedule(case_ids, arms, repetitions, seed)
    model_arms = bool(set(arms) - {"A"})
    selected = _profile(profile)
    if model_arms and selected is None:
        raise ContractValidationError("Model arms require the qualified profile", stage="intake")
    mode = "mock" if mock else "live" if model_arms else "deterministic"
    if mode == "live" and _git(
        project,
        "status",
        "--porcelain",
        "--",
        "src",
        "uv.lock",
        "pyproject.toml",
        "requirements-export.lock",
        "examples/gemini.json",
    ):
        raise _error("Commit benchmark source and profile before preparing a live schedule")
    protocol = Protocol(
        mode=mode,
        split=split,
        repetitions=repetitions,
        seed=seed,
        arms=arms,
        schedule=planned,
        freeze_hash=freeze.freeze_hash,
        manifest_hash=descriptor.manifest_hash,
        code_hash=_source_hash(project),
        commit=_git(project, "rev-parse", "HEAD"),
        profile_hash=selected.profile_hash if selected else None,
        model=selected.model_id if selected else None,
        request_caps=REQUEST_CAPS,
        request_ceiling=sum(REQUEST_CAPS[item.arm] for item in planned),
        request_interval_seconds=REQUEST_INTERVAL,
        output_token_cap=baselines.COMPLETION_TOKENS,
        controls=DEFAULT_CAPS.model_dump(),
        environment=_environment(),
    )
    with open_directory(out.parent) as parent:
        os.mkdir(out.name, mode=0o700, dir_fd=parent)
        with open_directory(Path(out.name), relative_to=parent) as folder:
            write_private(folder, "protocol.json", canonical_json_bytes(protocol))
            write_private(folder, "attempts.jsonl", b"")
            os.mkdir("runs", mode=0o700, dir_fd=folder)
    return protocol


def protocol_at(out: Path) -> Protocol:
    with open_directory(out) as fd:
        raw = read_regular(fd, "protocol.json", 65_536)
    protocol = validate_model_json(Protocol, raw)
    expected = schedule(
        tuple(sorted({item.case_id for item in protocol.schedule})),
        protocol.arms,
        protocol.repetitions,
        protocol.seed,
    )
    if (
        raw != canonical_json_bytes(protocol)
        or protocol.schedule != expected
        or protocol.request_caps != REQUEST_CAPS
        or protocol.request_ceiling != sum(REQUEST_CAPS[item.arm] for item in expected)
        or protocol.controls != DEFAULT_CAPS.model_dump()
        or protocol.output_token_cap != baselines.COMPLETION_TOKENS
        or protocol.request_interval_seconds != REQUEST_INTERVAL
        or protocol.freeze_hash != FREEZE_HASH
        or (protocol.mode == "mock" and protocol.split != "dev")
        or (protocol.mode == "deterministic" and set(protocol.arms) != {"A"})
        or (set(protocol.arms) - {"A"} and protocol.model != GEMINI_MODEL)
    ):
        raise _error("Invalid or incompatible frozen benchmark protocol")
    return protocol


def _read_entries(fd: int, protocol: Protocol) -> tuple[list[Entry], dict[str, Entry]]:
    data = read_regular(fd, "attempts.jsonl", MAX_LEDGER_BYTES)
    if data and not data.endswith(b"\n"):
        raise _error("Incomplete benchmark ledger tail")
    entries = []
    latest = {}
    planned = {item.attempt: item for item in protocol.schedule}
    config_hash = sha256_canonical(protocol)
    for line in data.splitlines():
        entry = validate_model_json(Entry, line)
        old = latest.get(entry.attempt)
        if (
            line != canonical_json_bytes(entry)
            or entry.protocol_hash != config_hash
            or entry.previous != (sha256_canonical(entries[-1]) if entries else None)
            or entry.attempt not in planned
            or (entry.state == "started" and (old is not None or entry.trial is not None))
            or (
                entry.state == "finished"
                and (old is None or old.state != "started" or entry.trial is None)
            )
        ):
            raise _error("Ledger transition or hash disagrees with the frozen schedule")
        if entry.trial is not None:
            result = entry.trial.result
            item = planned[entry.attempt]
            if (
                (result.attempt, result.case_id, result.arm, result.rep, result.config_hash)
                != (item.attempt, item.case_id, item.arm, item.rep, config_hash)
                or len(entry.trial.wires) > REQUEST_CAPS[item.arm]
                or result.requests != len(entry.trial.wires)
            ):
                raise _error("Trial result is outside its planned identity or budget")
        entries.append(entry)
        latest[entry.attempt] = entry
    return entries, latest


def entries_at(out: Path, protocol: Protocol) -> dict[str, Entry]:
    with open_directory(out) as fd:
        return _read_entries(fd, protocol)[1]


@contextmanager
def _ledger(out: Path, protocol: Protocol) -> Iterator:
    with open_directory(out) as fd:
        lock = os.open(
            ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=fd
        )
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise _error("Benchmark already has an active writer") from None
            entries, latest = _read_entries(fd, protocol)
            stream = os.open(
                "attempts.jsonl",
                os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=fd,
            )
            with os.fdopen(stream, "ab") as journal:

                def record(attempt: Attempt, trial: Trial | None = None) -> None:
                    entry = Entry(
                        protocol_hash=sha256_canonical(protocol),
                        previous=sha256_canonical(entries[-1]) if entries else None,
                        attempt=attempt.attempt,
                        at=_now(),
                        state="finished" if trial is not None else "started",
                        trial=trial,
                    )
                    journal.write(canonical_json_bytes(entry) + b"\n")
                    journal.flush()
                    os.fsync(journal.fileno())
                    entries.append(entry)
                    latest[attempt.attempt] = entry

                yield latest, record
        finally:
            os.close(lock)


def _read_blind_expectations(
    project: Path, protocol: Protocol, cases: dict
) -> dict[str, ExpectedBehavior]:
    # The subprocess returns only human-confirmed intent, without judgment fields.
    refs = tuple(
        (case_id, info["case"].oracle_ref, info["digest"].oracle_sha256)
        for case_id, info in cases.items()
    )
    child = subprocess.run(
        [sys.executable, "-m", "focuswitness.benchmark", "--expectations", str(project)],
        input=canonical_json_bytes(refs),
        capture_output=True,
        check=False,
        timeout=20,
        env={
            key: value
            for key, value in os.environ.items()
            if key not in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY")
        },
    )
    if child.returncode != 0:
        raise _error("Unable to project the frozen confirmed intent")
    expected = parse_strict_json(child.stdout)
    keys = {item.case_id for item in protocol.schedule}
    if set(expected) != keys:
        raise _error("Confirmed intent inventory disagrees with schedule")
    return {
        case: validate_model_json(ExpectedBehavior, canonical_json_bytes(value))
        for case, value in expected.items()
    }


def _emit_expectations(project: Path) -> None:
    refs = parse_strict_json(sys.stdin.buffer.read(65_537))
    output = {}
    for case, relative, digest in refs:
        raw = _read_corpus_file(_safe_project_file(project, relative), DEFAULT_CAPS)
        if sha256_bytes(raw) != digest:
            raise _error("Oracle changed since the protocol froze")
        output[case] = validate_model_json(
            ExpectedBehavior, canonical_json_bytes(parse_strict_json(raw)["expected"])
        )
    sys.stdout.buffer.write(canonical_json_bytes(output))


def _transition(run, event) -> None:
    run.apply_transition(run.state.revision, event)


def _confirm(
    run,
    case: CaseSpec,
    expected: ExpectedBehavior,
    disclosure: bool,
    *,
    model: str | None,
) -> ConfirmedIntent:
    fields = ("report", "expected", "locale", "candidate observations")
    provider = ProviderDisclosure(
        provider_id="gemini" if model else "local",
        model_id=model or "deterministic",
        disclosed_fields=fields if disclosure else ("local benchmark scope",),
        consented=True,
    )
    intent = ConfirmedIntent.from_expected(
        case_id=case.case_id,
        expected=expected,
        actor="fixture",
        approved_build_ids=(case.candidate.id, *((case.reference.id,) if case.reference else ())),
        provider_disclosure=provider,
        issued_at=expected.confirmed_at,
    )
    _transition(run, BeginIntentEvent())
    if disclosure:
        run.append_event(
            event_type="intent.provider-consent",
            actor="host",
            payload={
                "provider": "gemini",
                "models": [model],
                "fields": fields,
                "case_hash": sha256_canonical(case),
            },
        )
    write_exclusive_artifact(run.run_dir / "intent.json", canonical_json_bytes(intent))
    _transition(
        run,
        ConfirmIntentEvent(
            intent_hash=intent.intent_hash,
            consent_digest=intent.consent_digest,
            confirmed_by="fixture",
        ),
    )
    return intent


def _record_plan(run, intent: ConfirmedIntent, result: InvestigationResult) -> None:
    if result.plan is not None:
        write_exclusive_artifact(run.run_dir / "plan.json", canonical_json_bytes(result.plan))
        _transition(
            run,
            ValidatePlanEvent(
                intent_hash=intent.intent_hash, plan_hash=sha256_canonical(result.plan)
            ),
        )
    elif result.question is not None:
        _transition(run, RequestClarificationEvent(reason=result.reason, question=result.question))
    elif result.reason == "user-cancelled":
        _transition(run, CancelInvestigationEvent())
    else:
        _transition(run, CompleteInconclusiveEvent(reason=result.reason or "invalid-output"))


def _fingerprint(observation: BrowserObservation) -> str:
    return sha256_canonical(
        {
            "snapshot": observation.model_dump(
                exclude={"obs_id", "snapshot_id", "next_cursor", "controls"}
            ),
            "controls": tuple(item.model_dump(exclude={"id"}) for item in observation.controls),
        }
    )


def _telemetry(run_dir: Path, result: InvestigationResult):
    events = load_events(run_dir)[0]
    wires = tuple(
        validate_model_json(WireRequestCapture, canonical_json_bytes(event.payload))
        for event in events
        if event.event_type == "exploration.wire"
    )
    tools = [event for event in events if event.event_type == "tool.returned"]
    successful = sum(not event.payload.get("code") for event in tools)
    described = next(
        (event for event in tools if event.payload["name"] == "describe_controls"), None
    )
    first = next(
        (
            event
            for event in events
            if event.event_type == "exploration.benchmark-observation"
            and event.payload["stage"] == "initial"
        ),
        None,
    )
    initial = (
        _fingerprint(validate_model_json(BrowserObservation, canonical_json_bytes(first.payload)))
        if first
        else None
    )
    selected_event = next(
        (
            event
            for event in reversed(events)
            if event.event_type == "exploration.benchmark-selection"
        ),
        None,
    )
    selected = (
        result.plan.trigger
        if result.plan
        else validate_model_json(
            SemanticTarget, canonical_json_bytes(selected_event.payload["target"])
        )
        if selected_event
        else None
    )
    guard = next(
        (
            event.payload["code"]
            for event in tools
            if selected_event is not None
            and event.payload["call_id"] == selected_event.payload["call_id"]
            and event.payload.get("code") == "dialog-not-open"
        ),
        None,
    )
    start = next((event for event in events if event.event_type == "exploration.sdk-start"), None)
    wire_first = next((event for event in events if event.event_type == "exploration.wire"), None)
    sdk_startup = (
        max(0, wire_first.monotonic_ms - start.monotonic_ms) if start and wire_first else None
    )
    return (
        wires,
        successful,
        described.payload["elapsed_ms"] if described else None,
        initial,
        selected,
        guard,
        sdk_startup,
    )


def _reordered_check(root: Path, run, case, intent, plan, candidate, reference, source):
    candidate2, reference2 = reordered(candidate), reordered(reference)
    comparison = case.model_copy(
        update={"candidate": candidate2.build_ref, "reference": reference2.build_ref}
    )
    check = create_run(
        root, case_id=case.case_id, mode="replay", parent_run=run.run_id, reference_requested=True
    )
    confirmed = _confirm(check, comparison, intent.expected, False, model=None)
    _transition(check, StartExploringEvent())
    _record_plan(check, confirmed, InvestigationResult(plan=plan))
    verify_run(
        check, comparison, ValidatedReplay(plan, confirmed), candidate2, reference2, source=source
    )
    return (
        check.run_id,
        sha256_canonical(verify_manifest(check.run_dir).manifest),
        check.state.last_reason
        if check.state.investigation_state == "CANCELLED"
        else check.state.verdict,
    )


def trial(
    root: Path,
    protocol: Protocol,
    item: Attempt,
    case: CaseSpec,
    expected: ExpectedBehavior,
    candidate,
    reference,
    profile: Path | None,
    transport: ProviderTransport | None,
) -> Trial:
    wall = time.monotonic()
    if item.reorder:
        candidate, reference = reordered(candidate), reordered(reference)
        case = case.model_copy(
            update={"candidate": candidate.build_ref, "reference": reference.build_ref}
        )
    run = create_run(
        root,
        case_id=case.case_id,
        mode="mock" if protocol.mode == "mock" else "benchmark",
        run_id=item.attempt,
        reference_requested=reference is not None,
    )
    hosted = item.arm != "A"
    intent = _confirm(run, case, expected, hosted, model=protocol.model if hosted else None)
    author_start = time.monotonic()
    deadline = author_start + DEFAULT_CAPS.total_investigation_timeout_s
    result = InvestigationResult()
    try:
        if hosted and item.arm == "C":
            assert profile is not None
            result = investigate(
                case,
                intent,
                deadline,
                run=run,
                candidate=candidate,
                profile=profile,
                transport=transport,
                max_provider_requests=REQUEST_CAPS["C"],
                request_interval_seconds=REQUEST_INTERVAL,
            )
        else:
            _transition(run, StartExploringEvent())
            registry = StaticServerRegistry()
            with SnapshotHttpServer(candidate, registry=registry, role="candidate") as server:
                with BrowserToolSession(
                    server,
                    registry,
                    expected,
                    run_id=run.run_id,
                    controller=run,
                    observation_sink=lambda obs: run.append_event(
                        event_type="exploration.benchmark-observation",
                        payload=obs.model_dump(mode="json"),
                    ),
                    selection_sink=lambda call_id, target: run.append_event(
                        event_type="exploration.benchmark-selection",
                        payload={"call_id": call_id, "target": target.model_dump(mode="json")},
                    ),
                ) as session:
                    if hosted:
                        run.append_event(event_type="exploration.sdk-start")
                    result = baselines.author(
                        item.arm,
                        project_case_view(case, expected),
                        intent,
                        session,
                        deadline=deadline,
                        profile=profile,
                        transport=transport,
                        wire=lambda wire: run.append_event(
                            event_type="exploration.wire", payload=wire.model_dump(mode="json")
                        ),
                        diagnostic=lambda detail: run.append_event(
                            event_type="exploration.sdk-diagnostic",
                            payload=detail.model_dump(mode="json"),
                        ),
                        sdk_receipt=lambda meta: run.append_event(
                            event_type="exploration.sdk",
                            payload={"provider_meta": meta.model_dump(mode="json")},
                        ),
                    )
                    for obs_id in result.evidence_ids:
                        run.append_event(
                            event_type="exploration.observation",
                            payload=session.observations[obs_id].model_dump(mode="json"),
                        )
            _record_plan(run, intent, result)
    except FocusWitnessError as exc:
        result = InvestigationResult(reason=exc.failure.code)
        if result.reason == "user-cancelled":
            _transition(run, CancelInvestigationEvent())
        else:
            _transition(run, FailInvestigationEvent(reason=exc.failure.code))
    except KeyboardInterrupt:
        result = InvestigationResult(reason="user-cancelled")
        _transition(run, CancelInvestigationEvent())
    author_ms = _ms(author_start)
    proof = None
    if result.plan is not None:
        observations = tuple(
            validate_model_json(BrowserObservation, canonical_json_bytes(event.payload))
            for event in load_events(run.run_dir)[0]
            if event.event_type == "exploration.observation"
        )
        proof = verify_run(
            run, case, validate(result.plan, observations, intent), candidate, reference
        ).verification
    else:
        finalize(
            run,
            case=case,
            candidate_manifest=candidate.manifest,
            reference_manifest=reference.manifest if reference else None,
        )
    wires, completions, initial_ms, initial, selected, guard, startup = _telemetry(
        run.run_dir, result
    )
    bundle = verify_manifest(run.run_dir)
    source = bundle.files.get("generated/test_focus.py")
    reorder_id = reorder_hash = reorder_verdict = None
    if run.state.verdict == "WITNESSED" and source is not None and not item.reorder:
        try:
            reorder_id, reorder_hash, reorder_verdict = _reordered_check(
                root,
                run,
                case,
                intent,
                result.plan,
                candidate,
                reference,
                source,
            )
        except FocusWitnessError as exc:
            reorder_verdict = exc.failure.code
    return Trial(
        result=BenchmarkResult(
            attempt=item.attempt,
            case_id=item.case_id,
            arm=item.arm,
            rep=item.rep,
            config_hash=sha256_canonical(protocol),
            run_id=run.run_id,
            terminal=run.state.verdict
            or ("cancelled" if run.state.investigation_state == "CANCELLED" else "error"),
            selected=selected,
            valid_export=run.state.verdict == "WITNESSED",
            elapsed_ms=_ms(wall),
            requests=len(wires),
            tokens_in=_total(wires, "prompt_tokens"),
            tokens_out=_total(wires, "completion_tokens"),
            bytes=sum(w.input_bytes for w in wires),
            failure=run.state.last_reason,
            evidence_ref=f"runs/{run.run_id}/manifest.json",
        ),
        evidence_hash=sha256_canonical(bundle.manifest),
        initial_hash=initial,
        proof=proof,
        artifact_hash=sha256_bytes(source) if source is not None else None,
        reordered_run=reorder_id,
        reordered_hash=reorder_hash,
        reordered_verdict=reorder_verdict,
        opening_guard=guard,
        wires=wires,
        tool_completions=completions,
        author_ms=author_ms,
        observation_ms=initial_ms,
        sdk_startup_ms=startup,
    )


def _total(wires, field: str) -> int | None:
    values = [getattr(wire, field) for wire in wires]
    return sum(values) if all(value is not None for value in values) else None


def _interrupted(out: Path, protocol: Protocol, item: Attempt, reason: str) -> Trial:
    path = out / "runs" / item.attempt
    has_log = (path / "events.jsonl").exists()
    events = load_events(path, allow_partial_tail=True)[0] if has_log else ()
    wires = tuple(
        validate_model_json(WireRequestCapture, canonical_json_bytes(event.payload))
        for event in events
        if event.event_type == "exploration.wire"
    )
    if any(
        (
            event.event_type == "state.transition"
            and event.payload.get("to_investigation_state") == "CANCELLED"
            and event.payload["event"].get("reason") == "user-cancelled"
        )
        or (
            event.event_type == "exploration.sdk-diagnostic"
            and event.payload.get("category") == "user-cancelled"
        )
        for event in events
    ):
        reason = "user-cancelled"
    return Trial(
        result=BenchmarkResult(
            attempt=item.attempt,
            case_id=item.case_id,
            arm=item.arm,
            rep=item.rep,
            config_hash=sha256_canonical(protocol),
            terminal="cancelled" if reason == "user-cancelled" else "error",
            valid_export=False,
            elapsed_ms=0,
            requests=len(wires),
            tokens_in=_total(wires, "prompt_tokens"),
            tokens_out=_total(wires, "completion_tokens"),
            bytes=sum(w.input_bytes for w in wires),
            failure=reason,
            evidence_ref=f"runs/{item.attempt}/events.jsonl" if has_log else "attempts.jsonl",
        ),
        wires=wires,
    )


@contextmanager
def _track_sigint() -> Iterator[threading.Event]:
    """Remember SIGINT even if SDK or cleanup code converts the exception."""
    interrupted = threading.Event()
    if (
        threading.current_thread() is not threading.main_thread()
        or signal.getsignal(signal.SIGINT) is not signal.default_int_handler
    ):
        yield interrupted
        return

    def interrupt(signum, frame):
        interrupted.set()
        signal.default_int_handler(signum, frame)

    signal.signal(signal.SIGINT, interrupt)
    try:
        yield interrupted
    finally:
        signal.signal(signal.SIGINT, signal.default_int_handler)


def _cooldown(entry: Entry, protocol: Protocol) -> float:
    wires = entry.trial.wires
    delay = protocol.request_interval_seconds
    if wires and (last := wires[-1]).http_status == 429:
        delay = max(delay, last.retry_after_seconds or 0)
        if last.rate_limit == "TPD" or last.retry_after_seconds is None:
            delay = max(delay, 86_400)
    return max(
        0.0,
        (
            datetime.fromisoformat(entry.at) + timedelta(seconds=delay) - datetime.now(UTC)
        ).total_seconds(),
    )


def _provider_activity(out: Path, entry: Entry) -> bool:
    if entry.trial.wires:
        return True
    if entry.trial.result.arm == "A":
        return False
    path = out / "runs" / entry.attempt
    return (path / "events.jsonl").exists() and any(
        event.event_type == "exploration.sdk-diagnostic"
        and event.payload.get("category") == "request-started"
        for event in load_events(path, allow_partial_tail=True)[0]
    )


def execute(
    project: Path,
    out: Path,
    profile: Path | None,
    *,
    allow_live: bool = False,
    transport: ProviderTransport | None = None,
) -> dict:
    protocol = protocol_at(out)
    selected = _profile(profile)
    if (selected.profile_hash if selected else None) != protocol.profile_hash:
        raise _error("Profile disagrees with the frozen protocol")
    if _source_hash(project) != protocol.code_hash or _environment() != protocol.environment:
        raise _error("Source or execution environment changed during the frozen evaluation")
    if protocol.mode == "live" and (not allow_live or transport is not None):
        raise PolicyViolationError(
            "Live schedules require explicit live authorization", stage="benchmark"
        )
    if protocol.mode == "live" and _git(project, "rev-parse", "HEAD") != protocol.commit:
        raise _error("Resume the live schedule from its frozen commit")
    if protocol.mode == "mock" and transport is None:
        from focuswitness.benchmark_mock import respond

        transport = respond
    if protocol.mode != "mock" and transport is not None:
        raise _error("Synthetic replies cannot enter a scored schedule")
    verified = verify_corpus_freeze(
        project_root=project, expected_freeze_hash=FREEZE_HASH, load_oracles=False
    )
    cases = verified[f"{protocol.split}_cases"]
    planned = {item.case_id for item in protocol.schedule}
    if (
        verified[f"{protocol.split}_manifest"].manifest_hash != protocol.manifest_hash
        or not planned <= cases.keys()
        or (protocol.split == "heldout" and planned != cases.keys())
    ):
        raise _error("Frozen split changed before execution")
    cases = {case_id: info for case_id, info in cases.items() if case_id in planned}
    expected = _read_blind_expectations(project, protocol, cases)
    pause = False
    with _ledger(out, protocol) as (latest, record):
        for item in protocol.schedule:
            previous = latest.get(item.attempt)
            if previous is not None and previous.state == "started":
                record(item, _interrupted(out, protocol, item, "interrupted"))
        for item in protocol.schedule:
            if item.attempt in latest:
                continue
            current_profile = _profile(profile)
            if (
                _source_hash(project) != protocol.code_hash
                or (current_profile.profile_hash if current_profile else None)
                != protocol.profile_hash
            ):
                raise _error("Benchmark source or profile changed between attempts")
            if protocol.mode == "live" and item.arm != "A":
                used = [
                    entry
                    for entry in latest.values()
                    if entry.trial and _provider_activity(out, entry)
                ]
                if used:
                    recent = max(used, key=lambda entry: entry.at)
                    delay = _cooldown(recent, protocol)
                    if delay > REQUEST_INTERVAL:
                        pause = True
                        break
                    if delay:
                        time.sleep(delay)
            info = cases[item.case_id]
            case = info["case_spec"]
            intake = info["intake"]
            candidate = snapshot(
                intake.candidate,
                build_id=case.candidate.id,
                project_root=project,
                expected_manifest=info["candidate_manifest"],
            )
            reference = snapshot(
                intake.reference,
                build_id=case.reference.id,
                project_root=project,
                expected_manifest=info["reference_manifest"],
            )
            record(item)
            evidence_failed = False
            with _track_sigint() as interrupted:
                try:
                    measured = trial(
                        out / "runs",
                        protocol,
                        item,
                        case,
                        expected[item.case_id],
                        candidate,
                        reference,
                        profile,
                        transport,
                    )
                except (FocusWitnessError, OSError, KeyboardInterrupt) as exc:
                    evidence_failed = isinstance(exc, FocusWitnessError) and (
                        exc.failure.stage == "evidence" or exc.failure.code == "integrity-error"
                    )
                    reason = (
                        exc.failure.code
                        if isinstance(exc, FocusWitnessError)
                        else "user-cancelled"
                        if isinstance(exc, KeyboardInterrupt)
                        else "application-error"
                    )
                    measured = _interrupted(out, protocol, item, reason)
            if interrupted.is_set() and measured.result.failure != "user-cancelled":
                measured = _interrupted(out, protocol, item, "user-cancelled")
            record(item, measured)
            missing_seal = protocol.mode == "live" and (
                measured.evidence_hash is None
                or (
                    measured.result.valid_export
                    and not item.reorder
                    and measured.reordered_hash is None
                )
            )
            if (
                evidence_failed
                or missing_seal
                or measured.result.failure in ("user-cancelled", "integrity-error")
                or measured.reordered_verdict in ("user-cancelled", "integrity-error")
                or any(w.http_status == 429 for w in measured.wires)
            ):
                pause = True
                break
        return {
            "mode": protocol.mode,
            "scheduled": len(protocol.schedule),
            "finished": len(latest),
            "unrun": len(protocol.schedule) - len(latest),
            "paused": pause,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--expectations", type=Path, required=True)
    _emit_expectations(parser.parse_args().expectations)
