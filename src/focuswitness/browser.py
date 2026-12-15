"""Isolated single-thread Playwright browser worker communicated over bounded typed pipes."""

from __future__ import annotations

import argparse
import os
import re
import selectors
import signal
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal

from pydantic import Discriminator, Field, StrictBool, Tag, model_validator

from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    ActionPlan,
    AllowedKey,
    Anchor,
    BrowserObservation,
    BuildManifest,
    CanonicalModel,
    CompiledNavigationAction,
    ExecutionTrace,
    ExpectedBehavior,
    KeyboardAction,
    NonNegInt,
    SemanticTarget,
    SentinelKind,
    ShortText,
    Slug,
    StrictLiteralTrue,
    Token,
    TraceStage,
    TryPathArgs,
    Uuid4Str,
    canonical_json_bytes,
    sha256_bytes,
    validate_model_json,
)
from focuswitness.errors import (
    BrowserBoundaryError,
    Failure,
    FailureCode,
    FocusWitnessError,
    PolicyViolationError,
    sanitize_summary,
)
from focuswitness.keyboard import ExecutionBudget, SettleSample, execute, execute_plan
from focuswitness.observe import SnapshotCache, snapshot
from focuswitness.server import StaticServerRegistry, build_csp_header

MAX_IPC_LINE_BYTES: int = 65_536
WORKER_SHUTDOWN_GRACE_S: float = 1.5
_ALLOWED_WORKER_ENV_VARS: tuple[str, ...] = (
    "PATH",
    "PLAYWRIGHT_BROWSERS_PATH",
    "HOME",
    "TMPDIR",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "DISPLAY",
    "WAYLAND_DISPLAY",
)


# ---------------------------------------------------------------------------
# Typed IPC Protocol Models
# ---------------------------------------------------------------------------


class OpenSessionRequest(CanonicalModel):
    op: Literal["open_session"] = "open_session"
    session_id: Token
    origin: str
    manifest: BuildManifest
    csp_header: str
    caps: RuntimeCaps

    @model_validator(mode="after")
    def _validate_boundary(self) -> OpenSessionRequest:
        if (
            not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", self.origin)
            or int(self.origin.rsplit(":", 1)[1]) > 65535
        ):
            raise ValueError("Worker origin must be a numeric IPv4 loopback address and port")
        if self.csp_header not in (build_csp_header(), build_csp_header(allow_inline_assets=True)):
            raise ValueError("Unapproved worker CSP")
        if (
            len(self.manifest.assets) > self.caps.max_build_assets
            or sum(asset.size for asset in self.manifest.assets) > self.caps.max_build_bytes
        ):
            raise ValueError("Manifest exceeds worker build budget")
        return self


class ObserveRequest(CanonicalModel):
    op: Literal["observe"] = "observe"
    cursor: Token | None = None
    subject_hint: ShortText | None = None


class ExecutePrefixRequest(CanonicalModel):
    op: Literal["execute_prefix"] = "execute_prefix"
    prefix: TryPathArgs | None = None
    resolved_actions: tuple[CompiledNavigationAction | KeyboardAction, ...] | None = None
    expected: ExpectedBehavior
    run_id: Uuid4Str | None = None
    prior_cumulative_keys: Annotated[int, Field(ge=0, le=1000)] = 0

    @model_validator(mode="after")
    def _validate_prefix_payload(self) -> ExecutePrefixRequest:
        if self.prefix is None and not self.resolved_actions:
            raise ValueError("ExecutePrefixRequest requires prefix or resolved_actions")
        return self


class ReplayRequest(CanonicalModel):
    op: Literal["replay"] = "replay"
    plan: ActionPlan
    expected: ExpectedBehavior
    run_id: Uuid4Str


class InspectSessionRequest(CanonicalModel):
    op: Literal["inspect_session"] = "inspect_session"
    probe_kind: Literal["readiness", "storage_state"] = "readiness"


class PressKeyRequest(CanonicalModel):
    op: Literal["press_key"] = "press_key"
    key: AllowedKey
    settle_ms: Annotated[int, Field(ge=0, le=500)] = 25


class CloseSessionRequest(CanonicalModel):
    op: Literal["close_session"] = "close_session"


class ShutdownRequest(CanonicalModel):
    op: Literal["shutdown"] = "shutdown"


def _op_discriminator(value: Any) -> str | None:
    if isinstance(value, CanonicalModel):
        return getattr(value, "op", None)
    if isinstance(value, dict):
        op = value.get("op")
        return op if isinstance(op, str) else None
    return None


WorkerRequest = Annotated[
    Annotated[OpenSessionRequest, Tag("open_session")]
    | Annotated[InspectSessionRequest, Tag("inspect_session")]
    | Annotated[ObserveRequest, Tag("observe")]
    | Annotated[ExecutePrefixRequest, Tag("execute_prefix")]
    | Annotated[ReplayRequest, Tag("replay")]
    | Annotated[PressKeyRequest, Tag("press_key")]
    | Annotated[CloseSessionRequest, Tag("close_session")]
    | Annotated[ShutdownRequest, Tag("shutdown")],
    Discriminator(_op_discriminator),
]


class SessionOpenedResponse(CanonicalModel):
    op: Literal["session_opened"] = "session_opened"
    session_id: Token
    browser_version: ShortText
    chromium_sandbox: StrictLiteralTrue = True
    title: str
    ready_state: Literal["complete"] = "complete"
    main_content_visible: StrictLiteralTrue = True
    dialog_count: NonNegInt
    frame_count: Literal[1] = 1
    elapsed_ms: NonNegInt


class InspectSessionResponse(CanonicalModel):
    op: Literal["session_inspected"] = "session_inspected"
    probe_kind: Literal["readiness", "storage_state"]
    ready_state: str
    main_content_visible: StrictBool
    cookie_count: NonNegInt
    local_storage_len: NonNegInt
    session_storage_len: NonNegInt
    window_name_len: NonNegInt
    frame_count: NonNegInt
    dialog_count: NonNegInt
    worker_env_has_secrets: StrictBool


class KeyPressedResponse(CanonicalModel):
    op: Literal["key_pressed"] = "key_pressed"
    key: AllowedKey
    active_tag: str
    dialog_count: NonNegInt


class ObservedResponse(CanonicalModel):
    op: Literal["observed"] = "observed"
    observation: BrowserObservation
    pages: tuple[BrowserObservation, ...] = ()


class PrefixExecutedResponse(CanonicalModel):
    op: Literal["prefix_executed"] = "prefix_executed"
    observation: BrowserObservation
    trace: ExecutionTrace
    reached_stage: TraceStage
    matches_invoker: StrictBool | None = None
    invoker_connected: StrictBool | None = None
    physical_keys_used: NonNegInt
    pages: tuple[BrowserObservation, ...] = ()


class ReplayedResponse(CanonicalModel):
    op: Literal["replayed"] = "replayed"
    trace: ExecutionTrace
    active: SemanticTarget | SentinelKind
    matches_invoker: StrictBool
    invoker_connected: StrictBool
    matches_alternative: StrictBool
    samples: tuple[SettleSample, ...]
    physical_keys_used: NonNegInt


class SessionClosedResponse(CanonicalModel):
    op: Literal["session_closed"] = "session_closed"
    clean: StrictLiteralTrue = True


class ShutdownResponse(CanonicalModel):
    op: Literal["shutdown_ack"] = "shutdown_ack"
    clean: StrictLiteralTrue = True


class WorkerErrorResponse(CanonicalModel):
    op: Literal["error"] = "error"
    failure: Failure
    faults: tuple[Slug, ...] = ()
    blocked_requests: tuple[str, ...] = ()
    partial_trace: ExecutionTrace | None = None
    physical_keys_used: NonNegInt | None = None


WorkerResponse = Annotated[
    Annotated[SessionOpenedResponse, Tag("session_opened")]
    | Annotated[InspectSessionResponse, Tag("session_inspected")]
    | Annotated[ObservedResponse, Tag("observed")]
    | Annotated[PrefixExecutedResponse, Tag("prefix_executed")]
    | Annotated[ReplayedResponse, Tag("replayed")]
    | Annotated[KeyPressedResponse, Tag("key_pressed")]
    | Annotated[SessionClosedResponse, Tag("session_closed")]
    | Annotated[ShutdownResponse, Tag("shutdown_ack")]
    | Annotated[WorkerErrorResponse, Tag("error")],
    Discriminator(_op_discriminator),
]


# ---------------------------------------------------------------------------
# Bounded Pipe Helpers
# ---------------------------------------------------------------------------


def _write_pipe_line(
    fd: int, model: CanonicalModel, *, max_bytes: int = MAX_IPC_LINE_BYTES
) -> None:
    payload = canonical_json_bytes(model) + b"\n"
    if len(payload) > max_bytes:
        raise PolicyViolationError(
            f"IPC message exceeds {max_bytes} bytes",
            stage="initial",
            code="scope-denied",
        )
    view = memoryview(payload)
    written = 0
    while written < len(payload):
        chunk = os.write(fd, view[written:])
        if chunk <= 0:
            raise BrowserBoundaryError(
                "IPC pipe write failed",
                stage="initial",
                code="page-crash",
            )
        written += chunk


def _read_bounded_line(
    fd: int,
    *,
    max_bytes: int = MAX_IPC_LINE_BYTES,
    timeout_s: float | None = None,
    cancel_event: threading.Event | None = None,
) -> bytes:
    """Read one newline-terminated line with hard byte bound, deadline, and cancel checks."""
    buf = bytearray()
    deadline = None if timeout_s is None else (time.monotonic() + max(0.05, timeout_s))
    selector = selectors.DefaultSelector()
    selector.register(fd, selectors.EVENT_READ)
    try:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise BrowserBoundaryError(
                    "Browser operation cancelled by caller",
                    stage="initial",
                    code="user-cancelled",
                )
            wait_s = 0.05
            if deadline is not None:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise BrowserBoundaryError(
                        "Timed out waiting for browser worker response",
                        stage="initial",
                        code="timeout",
                    )
                wait_s = min(0.05, rem)
            events = selector.select(timeout=wait_s)
            if not events:
                continue
            chunk = os.read(fd, 4096)
            if not chunk:
                raise BrowserBoundaryError(
                    "Browser worker closed pipe unexpectedly",
                    stage="initial",
                    code="page-crash",
                )
            nl_idx = chunk.find(b"\n")
            if nl_idx >= 0:
                buf.extend(chunk[:nl_idx])
                if len(buf) > max_bytes:
                    raise PolicyViolationError(
                        f"IPC message exceeded {max_bytes} bytes",
                        stage="initial",
                        code="scope-denied",
                    )
                if nl_idx + 1 < len(chunk):
                    raise PolicyViolationError(
                        "Unexpected trailing pipelined bytes in IPC stream",
                        stage="initial",
                        code="scope-denied",
                    )
                return bytes(buf)
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise PolicyViolationError(
                    f"IPC message exceeded {max_bytes} bytes",
                    stage="initial",
                    code="scope-denied",
                )
    finally:
        selector.close()


def _sanitized_worker_env(extra_env: Mapping[str, str] | None = None) -> dict[str, str]:
    env: dict[str, str] = {"PYTHONNOUSERSITE": "1"}
    for key in _ALLOWED_WORKER_ENV_VARS:
        val = os.environ.get(key)
        if val is not None:
            env[key] = val
    if extra_env:
        for key, val in extra_env.items():
            if key in _ALLOWED_WORKER_ENV_VARS:
                env[key] = val
    return env


# ---------------------------------------------------------------------------
# Host-Side Browser Worker Client
# ---------------------------------------------------------------------------


class BrowserWorkerClient:
    """Host controller owning one isolated single-thread Playwright worker process."""

    def __init__(
        self,
        *,
        caps: RuntimeCaps = DEFAULT_CAPS,
        extra_env: Mapping[str, str] | None = None,
        process_event: Callable[[int, bool], None] | None = None,
    ) -> None:
        self._caps = caps
        self._extra_env = dict(extra_env) if extra_env else None
        self._process_event = process_event
        self._proc: subprocess.Popen[bytes] | None = None
        self._req_w: int | None = None
        self._resp_r: int | None = None
        self._lock = threading.Lock()
        self._session_active = False

    @property
    def pid(self) -> int | None:
        return None if self._proc is None else self._proc.pid

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _ensure_started(self, *, cancel_event: threading.Event | None = None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise BrowserBoundaryError(
                "Browser startup cancelled before worker launch",
                stage="initial",
                code="user-cancelled",
            )
        if self._proc is not None:
            if self._proc.poll() is not None:
                raise BrowserBoundaryError(
                    "Browser worker process exited unexpectedly",
                    stage="initial",
                    code="page-crash",
                )
            return

        req_r, req_w = os.pipe()
        resp_r, resp_w = os.pipe()
        os.set_inheritable(req_r, True)
        os.set_inheritable(resp_w, True)
        os.set_inheritable(req_w, False)
        os.set_inheritable(resp_r, False)
        try:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "focuswitness.browser",
                    "--worker",
                    "--req-fd",
                    str(req_r),
                    "--resp-fd",
                    str(resp_w),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                pass_fds=(req_r, resp_w),
                close_fds=True,
                start_new_session=True,
                env=_sanitized_worker_env(self._extra_env),
            )
        except Exception as exc:
            for fd in (req_w, resp_r):
                try:
                    os.close(fd)
                except OSError:
                    pass
            raise BrowserBoundaryError(
                f"Failed to spawn browser worker: {type(exc).__name__}",
                stage="initial",
                code="application-error",
            ) from exc
        finally:
            for fd in (req_r, resp_w):
                try:
                    os.close(fd)
                except OSError:
                    pass

        self._proc = proc
        self._req_w = req_w
        self._resp_r = resp_r
        if self._process_event is not None:
            self._process_event(proc.pid, True)

    def _rpc(
        self,
        request: WorkerRequest,
        *,
        timeout_s: float,
        cancel_event: threading.Event | None = None,
    ) -> WorkerResponse:
        if self._req_w is None or self._resp_r is None or self._proc is None:
            raise BrowserBoundaryError(
                "Browser worker is not started",
                stage="initial",
                code="application-error",
            )
        try:
            _write_pipe_line(self._req_w, request)
        except OSError as exc:
            self._force_reap()
            raise BrowserBoundaryError(
                "Browser worker pipe closed during write",
                stage="initial",
                code="page-crash",
            ) from exc

        try:
            raw_line = _read_bounded_line(
                self._resp_r,
                max_bytes=MAX_IPC_LINE_BYTES,
                timeout_s=timeout_s,
                cancel_event=cancel_event,
            )
        except BrowserBoundaryError:
            self._force_reap()
            raise
        except PolicyViolationError:
            self._force_reap()
            raise
        except OSError as exc:
            self._force_reap()
            raise BrowserBoundaryError(
                "Browser worker pipe read failed",
                stage="initial",
                code="page-crash",
            ) from exc

        return validate_model_json(
            WorkerResponse,
            raw_line,
            max_bytes=MAX_IPC_LINE_BYTES,
            max_depth=12,
        )

    def open_session(
        self,
        entry_url: str,
        *,
        registry: StaticServerRegistry,
        expected_tree_hash: str | None = None,
        session_id: str | None = None,
        cancel_event: threading.Event | None = None,
    ) -> SessionOpenedResponse:
        """Open one fresh isolated BrowserContext fixed to a registered build entry URL."""
        with self._lock:
            if cancel_event is not None and cancel_event.is_set():
                raise BrowserBoundaryError(
                    "Browser session cancelled before open",
                    stage="initial",
                    code="user-cancelled",
                )
            reg = registry.resolve_origin(entry_url, expected_tree_hash=expected_tree_hash)
            if entry_url != reg.entry_url:
                raise PolicyViolationError(
                    "Navigation must target exact registered entry URL",
                    stage="initial",
                    code="scope-denied",
                )

            self._ensure_started(cancel_event=cancel_event)
            sid = session_id or uuid.uuid4().hex[:16]
            req = OpenSessionRequest(
                session_id=sid,
                origin=reg.origin,
                manifest=reg.snapshot.manifest,
                csp_header=reg.csp_header,
                caps=self._caps,
            )
            timeout_s = (self._caps.startup_timeout_ms / 1000.0) + 10.0
            resp = self._rpc(req, timeout_s=timeout_s, cancel_event=cancel_event)
            if isinstance(resp, WorkerErrorResponse):
                self._session_active = False
                raise BrowserBoundaryError(resp.failure)
            if not isinstance(resp, SessionOpenedResponse):
                raise BrowserBoundaryError(
                    f"Unexpected worker response: {resp.op}",
                    stage="initial",
                    code="invalid-output",
                )
            self._session_active = True
            return resp

    def _guarded_session_rpc(
        self,
        request: ObserveRequest | ExecutePrefixRequest | ReplayRequest,
        *,
        timeout_s: float,
        cancel_event: threading.Event | None,
    ) -> WorkerResponse:
        with self._lock:
            if not self._session_active:
                raise BrowserBoundaryError(
                    "No active browser session", stage="initial", code="application-error"
                )
            if cancel_event is not None and cancel_event.is_set():
                raise BrowserBoundaryError(
                    "Browser operation cancelled", stage="initial", code="user-cancelled"
                )
            resp = self._rpc(request, timeout_s=timeout_s, cancel_event=cancel_event)
            if isinstance(resp, WorkerErrorResponse):
                error = BrowserBoundaryError(resp.failure)
                error.partial_trace = resp.partial_trace  # type: ignore[attr-defined]
                error.physical_keys_used = resp.physical_keys_used  # type: ignore[attr-defined]
                raise error
            return resp

    def observe_pages(
        self,
        *,
        cursor: str | None = None,
        subject_hint: str | None = None,
        cancel_event: threading.Event | None = None,
    ) -> ObservedResponse:
        response = self._guarded_session_rpc(
            ObserveRequest(cursor=cursor, subject_hint=subject_hint),
            timeout_s=self._caps.stage_wait_ms / 1000.0 + 3.0,
            cancel_event=cancel_event,
        )
        if not isinstance(response, ObservedResponse):
            raise BrowserBoundaryError(
                "Invalid observation response", stage="initial", code="invalid-output"
            )
        return response

    def observe(
        self,
        *,
        cursor: str | None = None,
        subject_hint: str | None = None,
        cancel_event: threading.Event | None = None,
    ) -> BrowserObservation:
        return self.observe_pages(
            cursor=cursor,
            subject_hint=subject_hint,
            cancel_event=cancel_event,
        ).observation

    def execute_prefix(
        self,
        prefix: TryPathArgs | None = None,
        *,
        resolved_actions: tuple[CompiledNavigationAction | KeyboardAction, ...] | None = None,
        expected: ExpectedBehavior,
        run_id: str | None = None,
        prior_cumulative_keys: int = 0,
        cancel_event: threading.Event | None = None,
    ) -> PrefixExecutedResponse:
        """Run the bounded interpreter in the isolated worker with a host-confirmed expectation."""
        response = self._guarded_session_rpc(
            ExecutePrefixRequest(
                prefix=prefix,
                resolved_actions=resolved_actions,
                expected=expected,
                run_id=run_id,
                prior_cumulative_keys=prior_cumulative_keys,
            ),
            timeout_s=self._caps.path_wall_timeout_ms / 1000.0 + 1.0,
            cancel_event=cancel_event,
        )
        if not isinstance(response, PrefixExecutedResponse):
            raise BrowserBoundaryError(
                "Invalid keyboard response", stage="initial", code="invalid-output"
            )
        return response

    def replay(
        self,
        plan: ActionPlan,
        *,
        expected: ExpectedBehavior,
        run_id: Uuid4Str,
        cancel_event: threading.Event | None = None,
    ) -> ReplayedResponse:
        response = self._guarded_session_rpc(
            ReplayRequest(plan=plan, expected=expected, run_id=run_id),
            timeout_s=self._caps.path_wall_timeout_ms / 1000.0 + 1.0,
            cancel_event=cancel_event,
        )
        if not isinstance(response, ReplayedResponse):
            raise BrowserBoundaryError("Invalid replay response", code="invalid-output")
        return response

    def inspect_session(
        self,
        *,
        probe_kind: Literal["readiness", "storage_state"] = "readiness",
        cancel_event: threading.Event | None = None,
    ) -> InspectSessionResponse:
        """Run a bounded read-only inspection on the currently open browser session."""
        with self._lock:
            if not self._session_active:
                raise BrowserBoundaryError(
                    "No active browser session to inspect",
                    stage="initial",
                    code="application-error",
                )
            resp = self._rpc(
                InspectSessionRequest(probe_kind=probe_kind),
                timeout_s=max(2.0, self._caps.stage_wait_ms / 1000.0 + 3.0),
                cancel_event=cancel_event,
            )
            if isinstance(resp, WorkerErrorResponse):
                raise BrowserBoundaryError(resp.failure)
            if not isinstance(resp, InspectSessionResponse):
                raise BrowserBoundaryError(
                    f"Unexpected worker response: {resp.op}",
                    stage="initial",
                    code="invalid-output",
                )
            return resp

    def press_key(
        self,
        key: AllowedKey,
        *,
        settle_ms: int = 25,
        cancel_event: threading.Event | None = None,
    ) -> KeyPressedResponse:
        """Send one bounded physical keyboard event and re-check boundary invariants."""
        with self._lock:
            if not self._session_active:
                raise BrowserBoundaryError(
                    "No active browser session for key press",
                    stage="initial",
                    code="application-error",
                )
            resp = self._rpc(
                PressKeyRequest(key=key, settle_ms=settle_ms),
                timeout_s=max(2.0, self._caps.stage_wait_ms / 1000.0 + 3.0),
                cancel_event=cancel_event,
            )
            if isinstance(resp, WorkerErrorResponse):
                raise BrowserBoundaryError(resp.failure)
            if not isinstance(resp, KeyPressedResponse):
                raise BrowserBoundaryError(
                    f"Unexpected worker response: {resp.op}",
                    stage="initial",
                    code="invalid-output",
                )
            return resp

    def close_session(self) -> None:
        """Close the active browser context and page inside the worker."""
        with self._lock:
            if not self._session_active:
                return
            if not self.is_running():
                self._force_reap()
                raise BrowserBoundaryError(
                    "Browser worker died before context close", code="page-crash"
                )
            try:
                resp = self._rpc(CloseSessionRequest(), timeout_s=5.0)
                if isinstance(resp, WorkerErrorResponse):
                    raise BrowserBoundaryError(resp.failure)
                if not isinstance(resp, SessionClosedResponse):
                    raise BrowserBoundaryError(
                        "Invalid context-close response", code="invalid-output"
                    )
            finally:
                self._session_active = False

    def _close_pipes(self) -> None:
        for attr in ("_req_w", "_resp_r"):
            fd = getattr(self, attr)
            setattr(self, attr, None)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass

    def _force_reap(self) -> None:
        self._session_active = False
        self._close_pipes()
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass
            # The Python leader may already have crashed while its group still
            # contains browser or driver processes.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=1.0)
        except OSError:
            pass
        finally:
            if self._process_event is not None:
                self._process_event(proc.pid, False)

    def close(self) -> None:
        """Gracefully shut down worker and reap child process/group on every exit."""
        with self._lock:
            proc = self._proc
            if proc is None:
                self._close_pipes()
                return
            try:
                if proc.poll() is None and self._req_w is not None and self._resp_r is not None:
                    try:
                        if self._session_active:
                            self._rpc(CloseSessionRequest(), timeout_s=2.0)
                        self._rpc(ShutdownRequest(), timeout_s=WORKER_SHUTDOWN_GRACE_S)
                    except Exception:
                        pass
            finally:
                self._force_reap()

    def __enter__(self) -> BrowserWorkerClient:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Isolated Single-Thread Playwright Worker Subprocess Implementation
# ---------------------------------------------------------------------------


def _worker_error(
    code: FailureCode,
    summary: str,
    *,
    stage: Literal[
        "initial", "navigate", "activate", "open", "dismiss", "closed", "final"
    ] = "initial",
    faults: tuple[str, ...] = (),
    blocked_requests: tuple[str, ...] = (),
) -> WorkerErrorResponse:
    return WorkerErrorResponse(
        failure=Failure(
            owner="browser",
            stage=stage,
            code=code,
            retryable=False,
            summary=sanitize_summary(summary, max_len=200) or code,
        ),
        faults=faults[:8],
        blocked_requests=blocked_requests[:16],
    )


class _WorkerSessionState:
    def __init__(self, browser: Any, req: OpenSessionRequest) -> None:
        self.browser = browser
        self.req = req
        self.entry_url = f"{req.origin}/{req.manifest.entry}"
        self.allowed_assets = {f"{req.origin}/{asset.path}": asset for asset in req.manifest.assets}
        self.allowed_urls = frozenset(self.allowed_assets)
        self.observation_cache = SnapshotCache(attempt_id=req.session_id)
        self.keyboard_budget = ExecutionBudget(caps=req.caps)
        self.observation_count = 0
        self.initial_nav_completed = False
        self.context: Any = None
        self.page: Any = None
        self.faults: list[str] = []
        self.blocked_requests: list[str] = []
        self.crashed = False

    def add_fault(self, code: FailureCode, detail: str | None = None) -> None:
        if code not in self.faults:
            self.faults.append(code)
        if detail and len(self.blocked_requests) < 32:
            self.blocked_requests.append(sanitize_summary(detail, max_len=120))

    def first_violation(self) -> WorkerErrorResponse | None:
        if self.crashed or "page-crash" in self.faults:
            return _worker_error(
                "page-crash",
                "Page crashed during execution",
                faults=tuple(self.faults),
                blocked_requests=tuple(self.blocked_requests),
            )
        if not self.faults:
            return None
        primary = self.faults[0]
        detail = self.blocked_requests[0] if self.blocked_requests else primary
        return _worker_error(
            primary,  # type: ignore[arg-type]
            f"Boundary violation ({primary}): {detail}",
            faults=tuple(self.faults),
            blocked_requests=tuple(self.blocked_requests),
        )

    def start(self) -> SessionOpenedResponse:
        t0 = time.monotonic()
        self.context = self.browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="en-US",
            timezone_id="UTC",
            reduced_motion="reduce",
            service_workers="block",
            accept_downloads=False,
            permissions=[],
        )
        # Register WebSocket and route boundaries BEFORE creating any page
        self.context.route_web_socket("**/*", self._handle_ws)
        self.context.route("**/*", self._handle_route)

        self.page = self.context.new_page()
        self.page.set_default_timeout(self.req.caps.stage_wait_ms)
        self.page.on("pageerror", self._on_pageerror)
        self.page.on("crash", self._on_crash)
        self.page.on("popup", self._on_popup)
        self.page.on("download", self._on_download)
        self.page.on("worker", self._on_worker)
        self.page.on("frameattached", self._on_frameattached)
        self.page.on("framenavigated", self._on_framenavigated)
        self.page.on("dialog", self._on_dialog)
        self.page.on("response", self._on_response)
        self.page.on("requestfailed", self._on_requestfailed)
        self.page.on("console", self._on_console)

        try:
            self.page.goto(
                self.entry_url, wait_until="load", timeout=self.req.caps.startup_timeout_ms
            )
        except Exception as exc:
            err = self.first_violation()
            if err is not None:
                raise FocusWitnessError(err.failure) from exc
            msg = str(exc)
            code: FailureCode = "timeout" if "Timeout" in msg else "document-not-ready"
            raise BrowserBoundaryError(
                f"Entry navigation failed: {type(exc).__name__}",
                stage="initial",
                code=code,
            ) from exc

        self.initial_nav_completed = True
        self.page.wait_for_timeout(20)

        err = self.first_violation()
        if err is not None:
            raise FocusWitnessError(err.failure)

        if len(self.page.frames) > 1:
            self.add_fault("blocked-request", "Unexpected active child frame")
            raise BrowserBoundaryError(
                "Unexpected active child frame detected",
                stage="initial",
                code="blocked-request",
            )

        # Wait for load completion and visible main content within remaining startup budget
        deadline = t0 + (self.req.caps.startup_timeout_ms / 1000.0)
        readiness = self._poll_readiness(deadline)
        if not readiness["ready_complete"] or not readiness["main_visible"]:
            raise BrowserBoundaryError(
                "Document did not expose visible main content within startup budget",
                stage="initial",
                code="document-not-ready",
            )
        if readiness["dialog_count"] > 0:
            raise BrowserBoundaryError(
                "Preexisting open dialog present at startup",
                stage="initial",
                code="preexisting-dialog",
            )

        err_after = self.first_violation()
        if err_after is not None:
            raise FocusWitnessError(err_after.failure)

        elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
        return SessionOpenedResponse(
            session_id=self.req.session_id,
            browser_version=str(self.browser.version)[:96],
            chromium_sandbox=True,
            title=str(self.page.title())[:96],
            ready_state="complete",
            main_content_visible=True,
            dialog_count=0,
            frame_count=1,
            elapsed_ms=elapsed_ms,
        )

    def _poll_readiness(self, deadline: float) -> dict[str, Any]:
        while True:
            state = self._read_dom_readiness()
            if state["ready_complete"] and state["main_visible"]:
                return state
            if self.faults:
                err = self.first_violation()
                assert err is not None
                raise FocusWitnessError(err.failure)
            if time.monotonic() >= deadline:
                return state
            self.page.wait_for_timeout(25)

    def _read_dom_readiness(self) -> dict[str, Any]:
        raw = self.page.evaluate(
            """() => {
              const ready = document.readyState === 'complete' && document.isConnected;
              const body = document.body;
              let mainVisible = false;
              if (body) {
                const bodyStyle = window.getComputedStyle(body);
                if (bodyStyle.display !== 'none' && bodyStyle.visibility !== 'hidden') {
                  const candidates = body.querySelectorAll('main, h1, h2, table, section, button, p');
                  for (const el of candidates) {
                    const st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden') continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0 && el.textContent.trim().length > 0) {
                      mainVisible = true;
                      break;
                    }
                  }
                }
              }
              const dialogs = Array.from(document.querySelectorAll('dialog, [role="dialog"]')).filter(
                (el) => {
                  if (el.tagName === 'DIALOG' && !el.hasAttribute('open')) return false;
                  const st = window.getComputedStyle(el);
                  if (st.display === 'none' || st.visibility === 'hidden') return false;
                  const rect = el.getBoundingClientRect();
                  return rect.width > 0 && rect.height > 0;
                }
              );
              return {
                ready_complete: ready,
                ready_state: document.readyState,
                main_visible: mainVisible,
                dialog_count: dialogs.length,
              };
            }"""
        )
        return dict(raw)

    def inspect(self, probe_kind: Literal["readiness", "storage_state"]) -> InspectSessionResponse:
        self.page.wait_for_timeout(20)
        if len(self.page.frames) > 1:
            self.add_fault("blocked-request", "Unexpected active child frame")
        err = self.first_violation()
        if err is not None:
            raise FocusWitnessError(err.failure)

        dom = self._read_dom_readiness()
        storage = self.page.evaluate(
            """() => ({
              cookie_count: document.cookie ? document.cookie.split(';').filter(x => x.trim()).length : 0,
              local_storage_len: window.localStorage ? window.localStorage.length : 0,
              session_storage_len: window.sessionStorage ? window.sessionStorage.length : 0,
              window_name_len: window.name ? window.name.length : 0,
            })"""
        )
        has_secrets = any(
            k in os.environ
            for k in ("GROQ_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")
            if os.environ.get(k)
        )
        return InspectSessionResponse(
            probe_kind=probe_kind,
            ready_state=str(dom["ready_state"]),
            main_content_visible=bool(dom["main_visible"]),
            cookie_count=int(storage["cookie_count"]),
            local_storage_len=int(storage["local_storage_len"]),
            session_storage_len=int(storage["session_storage_len"]),
            window_name_len=int(storage["window_name_len"]),
            frame_count=len(self.page.frames),
            dialog_count=int(dom["dialog_count"]),
            worker_env_has_secrets=has_secrets,
        )

    def check_boundary(self, stage: TraceStage) -> None:
        violation = self.first_violation()
        if violation is not None:
            raise BrowserBoundaryError(violation.failure.model_copy(update={"stage": stage}))

    def observe(self, request: ObserveRequest) -> ObservedResponse:
        self.check_boundary("initial")
        if request.cursor is not None:
            page = self.observation_cache.page_by_cursor(request.cursor)
            self.observation_cache.snapshot_pages(page.snapshot_id)
            return ObservedResponse(observation=page)
        if self.observation_count >= self.req.caps.max_tool_calls:
            raise BrowserBoundaryError(
                "Observation budget exhausted", stage="initial", code="budget-exhausted"
            )
        self.observation_count += 1
        cap = snapshot(
            self.page,
            cache=self.observation_cache,
            caps=self.req.caps,
            subject_hint=request.subject_hint,
        )
        try:
            self.check_boundary("initial")
            pages = self.observation_cache.snapshot_pages(cap.snapshot_id)
            return ObservedResponse(observation=cap.observation, pages=pages)
        finally:
            cap.dispose()

    def execute_prefix(self, request: ExecutePrefixRequest) -> PrefixExecutedResponse:
        self.keyboard_budget.reset_prefix()
        self.check_boundary("initial")
        expected = request.expected
        activation = (
            ("Enter", "Space") if expected.activation == "either" else (expected.activation,)
        )
        if expected.dismissal == "escape":
            dismissal, dismiss_target = ("Escape",), None
        else:
            dismissal = ("Enter", "Space")
            if expected.dismiss_name and expected.dialog_name:
                dismiss_target = SemanticTarget(
                    role="button",
                    name=expected.dismiss_name,
                    anchor=Anchor(kind="dialog_name", name=expected.dialog_name),
                )
            else:
                dismiss_target = None

        if request.prior_cumulative_keys > self.keyboard_budget.cumulative_keys_used:
            self.keyboard_budget.cumulative_keys_used = request.prior_cumulative_keys

        actions_to_run = (
            request.resolved_actions
            if request.resolved_actions is not None
            else request.prefix.actions
        )
        assert actions_to_run is not None
        subject_hint = (
            expected.subject.name if expected.subject.kind in ("row_header", "group_name") else None
        )
        result = execute(
            self.page,
            actions_to_run,
            caps=self.req.caps,
            cache=self.observation_cache,
            budget=self.keyboard_budget,
            expected_trigger=SemanticTarget(
                role="button",
                name=expected.trigger_name,
                anchor=expected.subject,
            ),
            activation_allowed=activation,
            dismissal_allowed=dismissal,
            expected_dismiss_target=dismiss_target,
            expected_dialog_name=expected.dialog_name,
            subject_hint=subject_hint,
            run_id=request.run_id,
            build_hash=self.req.manifest.tree_hash,
            context_id=self.req.session_id,
            boundary_check=self.check_boundary,
        )
        pages = self.observation_cache.snapshot_pages(result.observation.snapshot_id)
        return PrefixExecutedResponse(
            observation=result.observation,
            trace=result.trace,
            reached_stage=result.reached_stage,
            matches_invoker=result.matches_invoker,
            invoker_connected=result.invoker_connected,
            physical_keys_used=result.physical_keys_used,
            pages=pages,
        )

    def replay(self, request: ReplayRequest) -> ReplayedResponse:
        self.check_boundary("initial")
        result = execute_plan(
            self.page,
            request.plan,
            caps=self.req.caps,
            run_id=request.run_id,
            build_hash=self.req.manifest.tree_hash,
            context_id=self.req.session_id,
            boundary_check=self.check_boundary,
            replay_expected=request.expected,
        )
        assert result.final_active is not None
        assert result.matches_invoker is not None and result.invoker_connected is not None
        return ReplayedResponse(
            trace=result.trace,
            active=result.final_active,
            matches_invoker=result.matches_invoker,
            invoker_connected=result.invoker_connected,
            matches_alternative=result.matches_alternative,
            samples=result.settle_samples,
            physical_keys_used=result.physical_keys_used,
        )

    def press_key(self, key: AllowedKey, *, settle_ms: int) -> KeyPressedResponse:
        self.check_boundary("initial")
        self.page.keyboard.press(key)
        if settle_ms > 0:
            self.page.wait_for_timeout(settle_ms)
        if len(self.page.frames) > 1:
            self.add_fault("blocked-request", "Unexpected active child frame")
        err = self.first_violation()
        if err is not None:
            raise FocusWitnessError(err.failure)
        dom = self._read_dom_readiness()
        active_tag = str(
            self.page.evaluate(
                "() => (document.activeElement && document.activeElement.tagName) || 'NONE'"
            )
        )
        return KeyPressedResponse(
            key=key,
            active_tag=active_tag,
            dialog_count=int(dom["dialog_count"]),
        )

    def close(self, *, strict: bool = False) -> None:
        page = self.page
        ctx = self.context
        self.page = None
        self.context = None
        failed = False
        if page is not None:
            try:
                if not page.is_closed():
                    page.close()
            except Exception:
                failed = True
        if ctx is not None:
            try:
                ctx.close()
            except Exception:
                failed = True
        if strict and failed:
            raise BrowserBoundaryError("Unable to close browser context", code="application-error")

    def _handle_ws(self, ws: Any) -> None:
        self.add_fault("blocked-request", f"WS {ws.url}")
        try:
            ws.close()
        except Exception:
            pass

    def _handle_route(self, route: Any) -> None:
        req = route.request
        url = str(req.url)
        method = str(req.method)
        rtype = str(req.resource_type)
        if req.redirected_from is not None:
            self.add_fault("blocked-request", f"REDIRECT {url}")
            route.abort()
            return
        if method != "GET":
            self.add_fault("blocked-request", f"{method} {url}")
            route.abort()
            return
        if rtype in ("sub_frame", "worker", "shared_worker", "service_worker"):
            self.add_fault("blocked-request", f"{rtype} {url}")
            route.abort()
            return
        if url not in self.allowed_urls:
            self.add_fault("blocked-request", f"{method} {url}")
            route.abort()
            return
        if req.is_navigation_request():
            if self.initial_nav_completed or url != self.entry_url:
                self.add_fault("blocked-request", f"NAV {url}")
                route.abort()
                return
            if self.page is not None and req.frame != self.page.main_frame:
                self.add_fault("blocked-request", f"SUBFRAME_NAV {url}")
                route.abort()
                return
        try:
            resp = route.fetch(
                max_redirects=0,
                timeout=float(self.req.caps.startup_timeout_ms),
            )
        except Exception as exc:
            self.add_fault("document-not-ready", f"FETCH_ERR {url}: {type(exc).__name__}")
            route.abort()
            return

        status = int(resp.status)
        if 300 <= status < 400:
            self.add_fault("blocked-request", f"REDIRECT {status} {url}")
            try:
                resp.dispose()
            finally:
                route.abort()
            return
        if status >= 400:
            self.add_fault("document-not-ready", f"HTTP {status} {url}")
            try:
                resp.dispose()
            finally:
                route.abort()
            return
        try:
            asset = self.allowed_assets[url]
            if (
                status != 200
                or resp.headers.get("content-type") != asset.mime
                or resp.headers.get("content-length") != str(asset.size)
            ):
                self.add_fault("integrity-error", "Served asset headers disagree with the snapshot")
                route.abort()
                return
            body = resp.body()
            if len(body) != asset.size or sha256_bytes(body) != asset.sha256:
                self.add_fault("integrity-error", "Served asset bytes disagree with the snapshot")
                route.abort()
                return
            route.fulfill(
                status=200,
                body=body,
                headers={
                    "content-type": asset.mime,
                    "content-security-policy": self.req.csp_header,
                    "x-content-type-options": "nosniff",
                    "cache-control": "no-store",
                    "referrer-policy": "no-referrer",
                    "cross-origin-resource-policy": "same-origin",
                },
            )
        finally:
            try:
                resp.dispose()
            except Exception:
                pass

    def _on_response(self, resp: Any) -> None:
        status = int(resp.status)
        url = str(resp.url)
        if 300 <= status < 400:
            self.add_fault("blocked-request", f"REDIRECT {status} {url}")
        elif status >= 400 and url in self.allowed_urls:
            self.add_fault("document-not-ready", f"HTTP {status} {url}")

    def _on_requestfailed(self, req: Any) -> None:
        url = str(req.url)
        if url in self.allowed_urls:
            self.add_fault("document-not-ready", f"FAILED {url}")

    def _on_pageerror(self, exc: Any) -> None:
        self.add_fault("page-error", str(exc))

    def _on_crash(self, _page: Any = None) -> None:
        self.crashed = True
        self.add_fault("page-crash", "Page crashed")

    def _on_popup(self, popup: Any) -> None:
        self.add_fault("unexpected-popup", f"POPUP {popup.url}")
        try:
            popup.close()
        except Exception:
            pass

    def _on_download(self, download: Any) -> None:
        self.add_fault("unexpected-download", f"DOWNLOAD {download.suggested_filename}")
        try:
            download.cancel()
        except Exception:
            pass

    def _on_worker(self, worker: Any) -> None:
        self.add_fault("blocked-request", f"WORKER {worker.url}")

    def _on_frameattached(self, frame: Any) -> None:
        if self.page is not None and frame != self.page.main_frame:
            self.add_fault("blocked-request", f"FRAME {frame.url}")

    def _on_framenavigated(self, frame: Any) -> None:
        if self.page is None:
            return
        if frame != self.page.main_frame:
            self.add_fault("blocked-request", f"SUBFRAME {frame.url}")
        elif self.initial_nav_completed and str(frame.url) != self.entry_url:
            self.add_fault("blocked-request", f"ESCAPED {frame.url}")

    def _on_dialog(self, dialog: Any) -> None:
        self.add_fault("unexpected-popup", f"DIALOG {dialog.type}")
        try:
            dialog.dismiss()
        except Exception:
            pass

    def _on_console(self, msg: Any) -> None:
        if str(msg.type) == "error" and "Content Security Policy" in str(msg.text):
            self.add_fault("blocked-request", str(msg.text))


def _run_worker_loop(req_fd: int, resp_fd: int) -> int:
    from playwright.sync_api import sync_playwright

    browser = None
    session: _WorkerSessionState | None = None
    playwright_cm = sync_playwright()
    playwright = playwright_cm.__enter__()
    try:
        while True:
            try:
                raw = _read_bounded_line(req_fd, max_bytes=MAX_IPC_LINE_BYTES, timeout_s=None)
            except BrowserBoundaryError:
                break
            except Exception as exc:
                _write_pipe_line(
                    resp_fd,
                    _worker_error(
                        "invalid-output", f"Worker pipe read error: {type(exc).__name__}"
                    ),
                )
                break

            try:
                req = validate_model_json(
                    WorkerRequest,
                    raw,
                    max_bytes=MAX_IPC_LINE_BYTES,
                    max_depth=12,
                )
            except FocusWitnessError as exc:
                _write_pipe_line(resp_fd, WorkerErrorResponse(failure=exc.failure))
                continue

            if isinstance(req, ShutdownRequest):
                if session is not None:
                    session.close()
                    session = None
                if browser is not None:
                    try:
                        browser.close()
                    finally:
                        browser = None
                _write_pipe_line(resp_fd, ShutdownResponse())
                break

            if isinstance(req, CloseSessionRequest):
                try:
                    if session is not None:
                        session.close(strict=True)
                except BrowserBoundaryError as exc:
                    _write_pipe_line(resp_fd, WorkerErrorResponse(failure=exc.failure))
                else:
                    _write_pipe_line(resp_fd, SessionClosedResponse())
                finally:
                    session = None
                continue

            if isinstance(req, OpenSessionRequest):
                if session is not None:
                    session.close()
                    session = None
                try:
                    if browser is None:
                        browser = playwright.chromium.launch(
                            chromium_sandbox=True,
                            timeout=max(5_000, req.caps.startup_timeout_ms + 5_000),
                        )
                    session = _WorkerSessionState(browser, req)
                    opened = session.start()
                    _write_pipe_line(resp_fd, opened)
                except FocusWitnessError as exc:
                    faults = tuple(session.faults) if session else ()
                    blocked = tuple(session.blocked_requests) if session else ()
                    if session is not None:
                        session.close()
                        session = None
                    _write_pipe_line(
                        resp_fd,
                        WorkerErrorResponse(
                            failure=exc.failure,
                            faults=faults,  # type: ignore[arg-type]
                            blocked_requests=blocked,
                        ),
                    )
                except Exception as exc:
                    if session is not None:
                        session.close()
                        session = None
                    _write_pipe_line(
                        resp_fd,
                        _worker_error(
                            "application-error",
                            f"Chromium launch or sandbox failure: {type(exc).__name__}: {exc}",
                        ),
                    )
                continue

            if session is None:
                _write_pipe_line(resp_fd, _worker_error("application-error", "No active session"))
                continue
            try:
                if isinstance(req, InspectSessionRequest):
                    result = session.inspect(req.probe_kind)
                elif isinstance(req, ObserveRequest):
                    result = session.observe(req)
                elif isinstance(req, ExecutePrefixRequest):
                    result = session.execute_prefix(req)
                elif isinstance(req, ReplayRequest):
                    result = session.replay(req)
                else:
                    result = session.press_key(req.key, settle_ms=req.settle_ms)
                _write_pipe_line(resp_fd, result)
            except FocusWitnessError as exc:
                _write_pipe_line(
                    resp_fd,
                    WorkerErrorResponse(
                        failure=exc.failure,
                        faults=tuple(session.faults),
                        blocked_requests=tuple(session.blocked_requests),
                        partial_trace=getattr(exc, "partial_trace", None),
                        physical_keys_used=(
                            session.keyboard_budget.prefix_keys_used
                            if isinstance(req, ExecutePrefixRequest)
                            else None
                        ),
                    ),
                )
            except Exception as exc:
                error = session.first_violation() or _worker_error(
                    "application-error", f"Browser operation failed: {type(exc).__name__}"
                )
                if isinstance(req, ExecutePrefixRequest):
                    error = error.model_copy(
                        update={"physical_keys_used": session.keyboard_budget.prefix_keys_used}
                    )
                _write_pipe_line(
                    resp_fd,
                    error,
                )

    finally:
        if session is not None:
            session.close()
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        try:
            playwright_cm.__exit__(None, None, None)
        except Exception:
            pass
    return 0


def _main_worker_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--worker", action="store_true", required=True)
    parser.add_argument("--req-fd", type=int, required=True)
    parser.add_argument("--resp-fd", type=int, required=True)
    args = parser.parse_args(argv)
    return _run_worker_loop(args.req_fd, args.resp_fd)


if __name__ == "__main__":
    raise SystemExit(_main_worker_cli())
