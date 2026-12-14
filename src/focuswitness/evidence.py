"""Append-only typed event log, exclusive run directory allocation, and serialized controller."""

from __future__ import annotations

import errno
import fcntl
import math
import os
import re
import threading
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from pydantic import TypeAdapter, ValidationError, field_validator

from focuswitness.config import assert_no_secrets
from focuswitness.contracts import (
    CanonicalModel,
    IdentifierName,
    NonNegInt,
    RunMode,
    UtcTimestamp,
    Uuid4Str,
    canonical_json_bytes,
    validate_model_json,
)
from focuswitness.errors import (
    SCHEMA_VERSION,
    ContractValidationError,
    Failure,
    FocusWitnessError,
    IntegrityError,
    PolicyViolationError,
    StateConflictError,
    StrictSchemaVersion,
    sanitize_summary,
)
from focuswitness.state import (
    TERMINAL_INVESTIGATION_STATES,
    ErrorDisposition,
    EventActor,
    RunState,
    StateEvent,
    disposition_to_event,
    map_error_to_disposition,
    resolve_event_actor,
    transition_state,
    utc_now_rfc3339,
)

MANIFEST_VERSION: Literal[1] = SCHEMA_VERSION
EVENT_LOG_VERSION: Literal[1] = SCHEMA_VERSION
SUPPORTED_MANIFEST_VERSIONS: frozenset[int] = frozenset({MANIFEST_VERSION})

RUN_DIR_MODE: int = 0o700
RUN_FILE_MODE: int = 0o600
EVENTS_FILENAME: str = "events.jsonl"
MAX_EVENT_PAYLOAD_BYTES: int = 16_384
MAX_EVENT_LINE_BYTES: int = 32_768
MAX_EVENTS_PER_RUN: int = 4_096

_UUID4_STR_ADAPTER = TypeAdapter(Uuid4Str)
_STATE_EVENT_ADAPTER = TypeAdapter(StateEvent)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def _sanitize_payload_value(value: Any, *, depth: int, max_depth: int = 8) -> Any:
    if depth > max_depth:
        raise ContractValidationError(
            f"Event payload exceeds max nesting depth {max_depth}",
            stage="evidence",
            code="invalid-input",
        )
    if value is None or isinstance(value, bool):
        return value
    if type(value) is int:
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractValidationError(
                "Event payload cannot contain non-finite floats",
                stage="evidence",
                code="invalid-input",
            )
        return value
    if isinstance(value, str):
        if "\x00" in value or _SURROGATE_RE.search(value) or _CTRL_RE.search(value):
            raise ContractValidationError(
                "Event payload string contains disallowed control characters or surrogates",
                stage="evidence",
                code="invalid-input",
            )
        return value
    if isinstance(value, (list, tuple)):
        return tuple(
            _sanitize_payload_value(item, depth=depth + 1, max_depth=max_depth) for item in value
        )
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str) or not k or len(k) > 96:
                raise ContractValidationError(
                    "Event payload keys must be non-empty strings <= 96 chars",
                    stage="evidence",
                    code="invalid-input",
                )
            if "\x00" in k or _SURROGATE_RE.search(k) or _CTRL_RE.search(k):
                raise ContractValidationError(
                    "Event payload key contains disallowed control characters or surrogates",
                    stage="evidence",
                    code="invalid-input",
                )
            out[k] = _sanitize_payload_value(v, depth=depth + 1, max_depth=max_depth)
        return out
    raise ContractValidationError(
        f"Unsupported event payload value type: {type(value).__name__}",
        stage="evidence",
        code="invalid-input",
    )


def make_safe_payload(data: Mapping[str, Any]) -> dict[str, Any]:
    """Sanitize untrusted strings in a mapping so they are safe for EvidenceEvent."""
    if not isinstance(data, Mapping):
        raise TypeError("data must be a mapping")

    def _clean(node: Any) -> Any:
        if node is None or isinstance(node, bool) or type(node) is int:
            return node
        if isinstance(node, float):
            return node if math.isfinite(node) else None
        if isinstance(node, str):
            return sanitize_summary(node, max_len=200)
        if isinstance(node, (list, tuple)):
            return tuple(_clean(item) for item in node)
        if isinstance(node, Mapping):
            return {sanitize_summary(str(k), max_len=96): _clean(v) for k, v in node.items()}
        return sanitize_summary(type(node).__name__, max_len=96)

    cleaned = _clean(data)
    assert isinstance(cleaned, dict)
    return cleaned


class EvidenceEvent(CanonicalModel):
    """Typed append-only event record stored as one JSONL line in events.jsonl."""

    schema_version: StrictSchemaVersion = EVENT_LOG_VERSION
    seq: NonNegInt
    run_id: Uuid4Str
    utc: UtcTimestamp
    monotonic_ms: NonNegInt
    actor: EventActor
    event_type: IdentifierName
    payload: dict[str, Any]

    @field_validator("payload")
    @classmethod
    def _validate_payload(cls, value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise ValueError("payload must be a JSON object mapping")
        normalized = _sanitize_payload_value(value, depth=1)
        assert_no_secrets(normalized, context="event_payload")
        if len(canonical_json_bytes(normalized)) > MAX_EVENT_PAYLOAD_BYTES:
            raise ValueError(f"payload exceeds {MAX_EVENT_PAYLOAD_BYTES} canonical bytes")
        return normalized


def _ensure_safe_run_root(run_root: Path) -> Path:
    if not isinstance(run_root, Path):
        raise TypeError("run_root must be a pathlib.Path")
    if run_root.is_symlink():
        raise PolicyViolationError(
            "run_root must not be a symlink",
            stage="evidence",
            code="scope-denied",
        )
    if run_root.exists():
        if not run_root.is_dir():
            raise IntegrityError(
                "run_root exists and is not a directory",
                stage="evidence",
                code="integrity-error",
            )
    else:
        try:
            run_root.mkdir(mode=RUN_DIR_MODE, parents=True, exist_ok=True)
            os.chmod(run_root, RUN_DIR_MODE)
        except OSError as exc:
            raise IntegrityError(
                "Unable to create run_root directory",
                stage="evidence",
                code="integrity-error",
            ) from exc
    return run_root


def allocate_run_dir(run_root: Path, *, run_id: str | None = None) -> tuple[str, Path]:
    """Exclusively allocate a private (0700) UUID4 run directory under run_root."""
    safe_root = _ensure_safe_run_root(run_root)

    if run_id is not None:
        try:
            validated_id = _UUID4_STR_ADAPTER.validate_python(run_id, strict=True)
        except ValidationError as exc:
            raise ContractValidationError(
                f"run_id must be canonical lowercase UUID4: {exc.errors()[0]['msg']}",
                stage="evidence",
                code="invalid-input",
            ) from exc
        run_dir = safe_root / validated_id
        try:
            run_dir.mkdir(mode=RUN_DIR_MODE, parents=False, exist_ok=False)
            os.chmod(run_dir, RUN_DIR_MODE)
        except FileExistsError as exc:
            raise StateConflictError(
                f"Run directory already exists for {validated_id}",
                stage="evidence",
                code="state-conflict",
            ) from exc
        except OSError as exc:
            raise IntegrityError(
                "Failed to allocate exclusive run directory",
                stage="evidence",
                code="integrity-error",
            ) from exc
        return validated_id, run_dir

    for _ in range(4):
        candidate_id = str(uuid.uuid4())
        run_dir = safe_root / candidate_id
        try:
            run_dir.mkdir(mode=RUN_DIR_MODE, parents=False, exist_ok=False)
            os.chmod(run_dir, RUN_DIR_MODE)
            return candidate_id, run_dir
        except FileExistsError:
            continue
        except OSError as exc:
            raise IntegrityError(
                "Failed to allocate exclusive run directory",
                stage="evidence",
                code="integrity-error",
            ) from exc

    raise IntegrityError(
        "Exhausted UUID4 allocation attempts without exclusive directory",
        stage="evidence",
        code="integrity-error",
    )


def _open_nofollow_rw(path: Path) -> int:
    flags = os.O_RDWR | os.O_NOFOLLOW
    try:
        return os.open(path, flags, RUN_FILE_MODE)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise PolicyViolationError(
                f"Refusing symlink target: {path.name}",
                stage="evidence",
                code="scope-denied",
            ) from exc
        raise IntegrityError(
            f"Unable to open {path.name}",
            stage="evidence",
            code="integrity-error",
        ) from exc


def _create_exclusive_events_file(events_path: Path) -> None:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    try:
        fd = os.open(events_path, flags, RUN_FILE_MODE)
    except FileExistsError as exc:
        raise StateConflictError(
            "Event log already exists in allocated run directory",
            stage="evidence",
            code="state-conflict",
        ) from exc
    except OSError as exc:
        raise IntegrityError(
            "Failed to create exclusive event log file",
            stage="evidence",
            code="integrity-error",
        ) from exc
    try:
        os.chmod(events_path, RUN_FILE_MODE)
        os.fsync(fd)
    finally:
        os.close(fd)


def write_exclusive_artifact(path: Path, data: bytes) -> None:
    """Publish complete private bytes in the run directory without replacing a file."""
    with NamedTemporaryFile(dir=path.parent) as temporary:
        temporary.write(data)
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


class RunController:
    """Single serialized host writer managing an exclusive run directory and RunState."""

    def __init__(
        self,
        *,
        run_dir: Path,
        state: RunState,
        next_seq: int,
        base_monotonic_ms: int = 0,
        expected_file_size: int = 0,
    ) -> None:
        self.run_dir = run_dir
        self.events_path = run_dir / EVENTS_FILENAME
        self._state = state
        self._next_seq = next_seq
        self._base_monotonic_ms = base_monotonic_ms
        self._start_ns = time.monotonic_ns()
        self._last_monotonic_ms = base_monotonic_ms
        self._expected_file_size = expected_file_size
        self._lock = threading.Lock()

    @property
    def state(self) -> RunState:
        return self._state

    @property
    def run_id(self) -> str:
        return self._state.run_id

    @property
    def next_seq(self) -> int:
        return self._next_seq

    def _compute_monotonic_ms(self) -> int:
        elapsed = (time.monotonic_ns() - self._start_ns) // 1_000_000
        candidate = self._base_monotonic_ms + max(0, elapsed)
        if candidate < self._last_monotonic_ms:
            candidate = self._last_monotonic_ms
        return candidate

    def _write_line_durable(self, line_bytes: bytes) -> None:
        if len(line_bytes) > MAX_EVENT_LINE_BYTES:
            raise PolicyViolationError(
                f"Serialized event exceeds {MAX_EVENT_LINE_BYTES} bytes",
                stage="evidence",
                code="scope-denied",
            )
        if self.run_dir.is_symlink() or self.events_path.is_symlink():
            raise PolicyViolationError(
                "Run directory or event log cannot be a symlink",
                stage="evidence",
                code="scope-denied",
            )

        fd = _open_nofollow_rw(self.events_path)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                end_pos = os.lseek(fd, 0, os.SEEK_END)
                if end_pos != self._expected_file_size:
                    raise IntegrityError(
                        "Event log size diverged from host writer expectation",
                        stage="evidence",
                        code="integrity-error",
                    )
                self._write_all_fd(fd, line_bytes, prev_size=end_pos)
                self._expected_file_size = end_pos + len(line_bytes)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    @staticmethod
    def _write_all_fd(fd: int, line_bytes: bytes, *, prev_size: int) -> None:
        try:
            view = memoryview(line_bytes)
            written = 0
            while written < len(line_bytes):
                chunk = os.write(fd, view[written:])
                if chunk <= 0:
                    raise OSError("Zero bytes written to event log")
                written += chunk
            os.fsync(fd)
        except OSError as exc:
            try:
                os.ftruncate(fd, prev_size)
                os.fsync(fd)
            except OSError:
                pass
            raise IntegrityError(
                "Failed to persist durable event to disk",
                stage="evidence",
                code="integrity-error",
            ) from exc

    def _append_event_locked(
        self,
        *,
        actor: EventActor,
        event_type: str,
        payload: dict[str, Any],
    ) -> EvidenceEvent:
        if self._next_seq >= MAX_EVENTS_PER_RUN:
            raise PolicyViolationError(
                f"Run event count exceeded cap of {MAX_EVENTS_PER_RUN}",
                stage="evidence",
                code="budget-exhausted",
            )
        mono_ms = self._compute_monotonic_ms()
        ev = EvidenceEvent(
            seq=self._next_seq,
            run_id=self._state.run_id,
            utc=utc_now_rfc3339(),
            monotonic_ms=mono_ms,
            actor=actor,
            event_type=event_type,
            payload=payload,
        )
        line_bytes = canonical_json_bytes(ev) + b"\n"
        self._write_line_durable(line_bytes)
        self._next_seq += 1
        self._last_monotonic_ms = mono_ms
        return ev

    def append_event(
        self,
        *,
        event_type: str,
        actor: EventActor = "host",
        payload: Mapping[str, Any] | None = None,
    ) -> EvidenceEvent:
        """Append a non-state typed event via the single serialized host writer."""
        if event_type in {"run.created", "state.transition"}:
            raise StateConflictError(
                "State events must go through the run controller",
                stage="evidence",
                code="state-conflict",
            )
        with self._lock:
            return self._append_event_locked(
                actor=actor,
                event_type=event_type,
                payload=dict(payload) if payload is not None else {},
            )

    def _apply_transition_locked(
        self,
        expected_revision: int,
        event: StateEvent,
        *,
        actor: EventActor | None = None,
    ) -> RunState:
        next_state = transition_state(self._state, expected_revision, event)
        payload = {
            "from_revision": self._state.revision,
            "to_revision": next_state.revision,
            "from_investigation_state": self._state.investigation_state,
            "to_investigation_state": next_state.investigation_state,
            "from_export_state": self._state.export_state,
            "to_export_state": next_state.export_state,
            "event": event.model_dump(mode="json", exclude_none=False),
        }
        self._append_event_locked(
            actor=resolve_event_actor(event) if actor is None else actor,
            event_type="state.transition",
            payload=payload,
        )
        self._state = next_state
        return next_state

    def apply_transition(self, expected_revision: int, event: StateEvent) -> RunState:
        """Validate transition, append typed event durably, and advance RunState atomically."""
        with self._lock:
            return self._apply_transition_locked(expected_revision, event)

    def record_error(
        self,
        error: FocusWitnessError | Failure | BaseException,
        *,
        actor: EventActor = "host",
    ) -> tuple[ErrorDisposition, RunState]:
        """Map an error to state disposition and durably record event or transition."""
        with self._lock:
            disposition = map_error_to_disposition(
                error,
                investigation_state=self._state.investigation_state,
                export_state=self._state.export_state,
            )
            event = disposition_to_event(
                disposition,
                active_transaction=self._state.active_export_transaction,
            )
            if event is not None:
                next_state = self._apply_transition_locked(
                    self._state.revision,
                    event,
                    actor=actor,
                )
                return disposition, next_state

            self._append_event_locked(
                actor=actor,
                event_type="error.observed",
                payload={
                    "axis": disposition.axis,
                    "cli_exit_code": disposition.cli_exit_code,
                    "failure": disposition.failure.model_dump(mode="json", exclude_none=False),
                },
            )
            return disposition, self._state


def create_run(
    run_root: Path,
    *,
    case_id: str,
    mode: RunMode = "live",
    parent_run: str | None = None,
    reference_requested: bool = False,
    run_id: str | None = None,
    actor: EventActor = "host",
) -> RunController:
    """Allocate a fresh exclusive UUID4 run directory and persist run.created (seq=0)."""
    actual_run_id, run_dir = allocate_run_dir(run_root, run_id=run_id)
    events_path = run_dir / EVENTS_FILENAME
    try:
        _create_exclusive_events_file(events_path)
        initial_state = RunState(
            run_id=actual_run_id,
            case_id=case_id,
            mode=mode,
            parent_run=parent_run,
            reference_requested=reference_requested,
            revision=0,
        )
        controller = RunController(
            run_dir=run_dir,
            state=initial_state,
            next_seq=0,
            base_monotonic_ms=0,
            expected_file_size=0,
        )
        controller._append_event_locked(
            event_type="run.created",
            actor=actor,
            payload={
                "case_id": initial_state.case_id,
                "mode": initial_state.mode,
                "parent_run": initial_state.parent_run,
                "reference_requested": initial_state.reference_requested,
                "investigation_state": initial_state.investigation_state,
                "export_state": initial_state.export_state,
                "revision": initial_state.revision,
            },
        )
        return controller
    except Exception:
        try:
            if (
                events_path.exists()
                and not events_path.is_symlink()
                and events_path.stat().st_size == 0
            ):
                events_path.unlink()
            if run_dir.exists() and not any(run_dir.iterdir()):
                run_dir.rmdir()
        except OSError:
            pass
        raise


def create_linked_retry(
    run_root: Path,
    previous_run: RunState | RunController,
    *,
    case_id: str | None = None,
    mode: RunMode | None = None,
    reference_requested: bool | None = None,
    actor: EventActor = "host",
) -> RunController:
    """Create a fresh linked UUID4 run directory after a terminal attempt."""
    prev_state = previous_run.state if isinstance(previous_run, RunController) else previous_run
    if prev_state.investigation_state not in TERMINAL_INVESTIGATION_STATES:
        raise StateConflictError(
            f"Cannot create linked retry while previous run is nonterminal ({prev_state.investigation_state})",
            stage="evidence",
            code="state-conflict",
        )
    return create_run(
        run_root,
        case_id=prev_state.case_id if case_id is None else case_id,
        mode=prev_state.mode if mode is None else mode,
        parent_run=prev_state.run_id,
        reference_requested=(
            prev_state.reference_requested if reference_requested is None else reference_requested
        ),
        actor=actor,
    )


def _read_events_bytes_nofollow(events_path: Path) -> bytes:
    if events_path.is_symlink():
        raise PolicyViolationError(
            "Event log must not be a symlink",
            stage="evidence",
            code="scope-denied",
        )
    if not events_path.exists() or not events_path.is_file():
        raise IntegrityError(
            "Event log file missing in run directory",
            stage="evidence",
            code="integrity-error",
        )
    fd = _open_nofollow_rw(events_path)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        return _read_events_fd(fd)
    except OSError as exc:
        raise IntegrityError(
            "Failed to read event log",
            stage="evidence",
            code="integrity-error",
        ) from exc
    finally:
        os.close(fd)


def _read_events_fd(fd: int) -> bytes:
    data = bytearray()
    while chunk := os.read(fd, 65_536):
        data.extend(chunk)
        if len(data) > MAX_EVENTS_PER_RUN * MAX_EVENT_LINE_BYTES:
            raise PolicyViolationError(
                "Event log exceeds maximum bounded size",
                stage="evidence",
                code="scope-denied",
            )
    return bytes(data)


def load_events(
    run_dir: Path,
    *,
    allow_partial_tail: bool = False,
) -> tuple[list[EvidenceEvent], bool, int]:
    """Read and strictly validate EvidenceEvents from run_dir/events.jsonl."""
    events, discarded_tail, valid_bytes_end, _ = _load_event_snapshot(
        run_dir, allow_partial_tail=allow_partial_tail
    )
    return events, discarded_tail, valid_bytes_end


def _load_event_snapshot(
    run_dir: Path,
    *,
    allow_partial_tail: bool,
) -> tuple[list[EvidenceEvent], bool, int, bytes]:
    if not isinstance(run_dir, Path):
        raise TypeError("run_dir must be a pathlib.Path")
    if run_dir.is_symlink():
        raise PolicyViolationError(
            "run_dir must not be a symlink",
            stage="evidence",
            code="scope-denied",
        )
    if not run_dir.is_dir():
        raise IntegrityError(
            "run_dir does not exist or is not a directory",
            stage="evidence",
            code="integrity-error",
        )
    try:
        expected_run_id = _UUID4_STR_ADAPTER.validate_python(run_dir.name, strict=True)
    except ValidationError as exc:
        raise IntegrityError(
            "Run directory name must be canonical lowercase UUID4",
            stage="evidence",
            code="integrity-error",
        ) from exc

    events_path = run_dir / EVENTS_FILENAME
    raw_bytes = _read_events_bytes_nofollow(events_path)
    if not raw_bytes:
        raise IntegrityError(
            "Event log is empty",
            stage="evidence",
            code="integrity-error",
        )

    ends_with_newline = raw_bytes.endswith(b"\n")
    raw_lines = raw_bytes.split(b"\n")
    if ends_with_newline:
        raw_lines.pop()

    events: list[EvidenceEvent] = []
    valid_bytes_end = 0
    discarded_partial_tail = False
    prev_monotonic = 0

    for idx, line in enumerate(raw_lines):
        is_last = idx == len(raw_lines) - 1
        if is_last and not ends_with_newline:
            if allow_partial_tail:
                discarded_partial_tail = True
                break
            raise IntegrityError(
                "Event log has an unterminated trailing line",
                stage="evidence",
                code="integrity-error",
            )
        if idx >= MAX_EVENTS_PER_RUN:
            raise IntegrityError(
                "Event log exceeds the run event count limit",
                stage="evidence",
                code="integrity-error",
            )
        if not line:
            raise IntegrityError(
                "Event log contains blank line",
                stage="evidence",
                code="integrity-error",
            )
        try:
            ev = validate_model_json(EvidenceEvent, line, max_bytes=MAX_EVENT_LINE_BYTES)
        except FocusWitnessError as exc:
            raise IntegrityError(
                f"Corrupt event line at index {idx}: {exc.failure.summary or exc.failure.code}",
                stage="evidence",
                code="integrity-error",
            ) from exc

        if ev.run_id != expected_run_id:
            raise IntegrityError(
                f"Event run_id {ev.run_id} does not match directory {expected_run_id}",
                stage="evidence",
                code="integrity-error",
            )
        if ev.seq != idx:
            raise IntegrityError(
                f"Event sequence gap or mismatch at index {idx}: got seq={ev.seq}",
                stage="evidence",
                code="integrity-error",
            )
        if ev.monotonic_ms < prev_monotonic:
            raise IntegrityError(
                f"Event monotonic_ms decreased at seq={ev.seq}",
                stage="evidence",
                code="integrity-error",
            )
        prev_monotonic = ev.monotonic_ms
        events.append(ev)
        valid_bytes_end += len(line) + 1

    if not events:
        raise IntegrityError(
            "No valid durable events present in event log",
            stage="evidence",
            code="integrity-error",
        )
    return events, discarded_partial_tail, valid_bytes_end, raw_bytes


def restore_run(run_dir: Path, *, recover_partial_tail: bool = True) -> RunController:
    """Restore RunController to the last durable event, validating all transitions."""
    events, discarded_tail, valid_bytes_end, snapshot = _load_event_snapshot(
        run_dir,
        allow_partial_tail=recover_partial_tail,
    )
    first = events[0]
    if first.event_type != "run.created":
        raise IntegrityError(
            "First durable event must be 'run.created'",
            stage="evidence",
            code="integrity-error",
        )
    p0 = first.payload
    if (
        p0.get("investigation_state") != "CREATED"
        or p0.get("export_state") != "UNAVAILABLE"
        or p0.get("revision") != 0
    ):
        raise IntegrityError(
            "run.created payload must initialize CREATED/UNAVAILABLE at revision 0",
            stage="evidence",
            code="integrity-error",
        )
    try:
        state = RunState(
            run_id=first.run_id,
            case_id=p0.get("case_id"),
            mode=p0.get("mode"),
            parent_run=p0.get("parent_run"),
            reference_requested=p0.get("reference_requested"),
            revision=0,
        )
    except ValidationError as exc:
        raise IntegrityError(
            f"Invalid run.created payload: {exc.errors()[0]['msg']}",
            stage="evidence",
            code="integrity-error",
        ) from exc

    for ev in events[1:]:
        if ev.event_type == "run.created":
            raise IntegrityError(
                "Event log contains a duplicate run.created event",
                stage="evidence",
                code="integrity-error",
            )
        if ev.event_type != "state.transition":
            continue
        p = ev.payload
        if p.get("from_revision") != state.revision:
            raise IntegrityError(
                f"Event seq={ev.seq} revision mismatch during replay",
                stage="evidence",
                code="integrity-error",
            )
        if (
            p.get("from_investigation_state") != state.investigation_state
            or p.get("from_export_state") != state.export_state
        ):
            raise IntegrityError(
                f"Recorded source state mismatches replayed state at seq={ev.seq}",
                stage="evidence",
                code="integrity-error",
            )
        raw_event = p.get("event")
        try:
            state_event = _STATE_EVENT_ADAPTER.validate_python(raw_event, strict=True)
            if state_event.kind in {
                "confirm_intent",
                "approve_export",
                "complete_witnessed",
                "complete_observed_mismatch",
            } and ev.actor != resolve_event_actor(state_event):
                raise StateConflictError(
                    "Recorded actor disagrees with the authorized transition actor",
                    stage="evidence",
                    code="state-conflict",
                )
            next_state = transition_state(state, state.revision, state_event)
        except (ValidationError, FocusWitnessError) as exc:
            raise IntegrityError(
                f"Invalid state transition in event log at seq={ev.seq}",
                stage="evidence",
                code="integrity-error",
            ) from exc

        if (
            p.get("to_revision") != next_state.revision
            or p.get("to_investigation_state") != next_state.investigation_state
            or p.get("to_export_state") != next_state.export_state
        ):
            raise IntegrityError(
                f"Recorded transition summary mismatches replayed state at seq={ev.seq}",
                stage="evidence",
                code="integrity-error",
            )
        state = next_state

    events_path = run_dir / EVENTS_FILENAME
    if discarded_tail:
        fd = _open_nofollow_rw(events_path)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                if _read_events_fd(fd) != snapshot:
                    raise IntegrityError(
                        "Event log changed during recovery",
                        stage="evidence",
                        code="integrity-error",
                    )
                os.ftruncate(fd, valid_bytes_end)
                os.fsync(fd)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError as exc:
            raise IntegrityError(
                "Failed to truncate incomplete trailing event",
                stage="evidence",
                code="integrity-error",
            ) from exc
        finally:
            os.close(fd)

    last_event = events[-1]
    return RunController(
        run_dir=run_dir,
        state=state,
        next_seq=len(events),
        base_monotonic_ms=last_event.monotonic_ms,
        expected_file_size=valid_bytes_end,
    )
