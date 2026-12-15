"""Host-owned OpenMinion tool adapters, bidirectional validation, budgets, and receipts."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from focuswitness.browser import BrowserWorkerClient
from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    BrowserObservation,
    CompiledNavigationAction,
    DescribeControlsArgs,
    ExecutionTrace,
    ExpectedBehavior,
    IdentifierName,
    KeyboardAction,
    NonNegInt,
    ObservationStage,
    SemanticTarget,
    Slug,
    Token,
    ToolErrorEnvelope,
    ToolEvent,
    ToolPhase,
    ToolResponse,
    ToolSuccessEnvelope,
    TryPathArgs,
    serialize_tool_response,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.errors import (
    ContractValidationError,
    FocusWitnessError,
    PolicyViolationError,
)
from focuswitness.keyboard import validate_prefix_actions
from focuswitness.observe import SnapshotCache
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry

if TYPE_CHECKING:
    from focuswitness.evidence import RunController

DESCRIBE_CONTROLS_NAME: IdentifierName = "describe_controls"
TRY_PATH_NAME: IdentifierName = "try_path"


def _parse_try_path_args(actions: Sequence[KeyboardAction | Mapping[str, Any]]) -> TryPathArgs:
    """Strictly parse a try_path actions sequence into validated TryPathArgs."""
    if not isinstance(actions, Sequence) or isinstance(actions, (str, bytes)):
        raise ContractValidationError(
            "actions must be a sequence",
            stage="explore",
            code="invalid-input",
        )
    coerced = tuple(
        act
        if isinstance(act, KeyboardAction)
        else KeyboardAction.model_validate(dict(act), strict=True)
        for act in actions
    )
    return TryPathArgs(actions=coerced)


DESCRIBE_CONTROLS_DESCRIPTION = (
    "List visible controls and their enclosing labels. Use the returned cursor for the next page."
)
TRY_PATH_DESCRIPTION = (
    "Try a keyboard prefix in a new candidate context and report what opened and where focus is."
)


@dataclass(slots=True)
class RecordedTryTrace:
    """Host-retained record of one completed or failed try_path execution."""

    trace_id: Token
    call_id: Token
    trace: ExecutionTrace
    observation: BrowserObservation
    reached_stage: str
    physical_keys_used: int


@dataclass(slots=True)
class BrowserToolSession:
    """Per-agent closure capability binding one authorized candidate build and budgets."""

    server: SnapshotHttpServer
    registry: StaticServerRegistry
    expected: ExpectedBehavior
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    session_id: Token = field(default_factory=lambda: f"sess_{secrets.token_hex(6)}")
    caps: RuntimeCaps = DEFAULT_CAPS
    known_subjects: tuple[str, ...] = ()
    controller: RunController | None = None
    cancel_event: threading.Event | None = None
    event_sink: Callable[[ToolEvent], None] | None = None
    process_event: Callable[[int, bool], None] | None = None
    observation_sink: Callable[[BrowserObservation], None] | None = None
    selection_sink: Callable[[str, SemanticTarget], None] | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _started_monotonic: float = field(default_factory=time.monotonic, init=False, repr=False)
    _deadline_monotonic: float = field(init=False, repr=False)
    _baseline_worker: BrowserWorkerClient | None = field(default=None, init=False, repr=False)
    _closed: bool = field(default=False, init=False, repr=False)

    # Budgets and host-issued authorities
    tool_calls_used: int = field(default=0, init=False)
    try_path_calls_used: int = field(default=0, init=False)
    cumulative_keys_used: int = field(default=0, init=False)
    _call_counter: int = field(default=0, init=False, repr=False)
    _event_seq: int = field(default=0, init=False, repr=False)
    _issued_observations: dict[Token, BrowserObservation] = field(
        default_factory=dict, init=False, repr=False
    )
    _issued_controls: dict[Token, tuple[ObservationStage, SemanticTarget]] = field(
        default_factory=dict, init=False, repr=False
    )
    _cursor_pages: dict[Token, BrowserObservation] = field(
        default_factory=dict, init=False, repr=False
    )
    _issued_pages_by_snapshot: dict[Token, tuple[BrowserObservation, ...]] = field(
        default_factory=dict, init=False, repr=False
    )
    _events: list[ToolEvent] = field(default_factory=list, init=False, repr=False)
    _traces: list[RecordedTryTrace] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self._deadline_monotonic = self._started_monotonic + self.caps.total_investigation_timeout_s
        # Validate candidate-only server authorization immediately
        self.registry.resolve_origin(
            self.server.entry_url,
            expected_tree_hash=self.server.snapshot.manifest.tree_hash,
        )
        if self.server.role == "reference":
            raise PolicyViolationError(
                "Reference build cannot be attached to exploration tool session",
                stage="explore",
                code="scope-denied",
            )

    @property
    def subject_hint(self) -> str | None:
        if self.expected.subject.kind in ("row_header", "group_name"):
            return self.expected.subject.name
        return None

    @property
    def events(self) -> tuple[ToolEvent, ...]:
        with self._lock:
            return tuple(self._events)

    @property
    def observations(self) -> dict[Token, BrowserObservation]:
        with self._lock:
            return dict(self._issued_observations)

    @property
    def traces(self) -> tuple[RecordedTryTrace, ...]:
        with self._lock:
            return tuple(self._traces)

    @property
    def active_baseline_worker(self) -> bool:
        with self._lock:
            return bool(self._baseline_worker is not None and self._baseline_worker.is_running())

    @property
    def issued_control_targets(self) -> dict[Token, SemanticTarget]:
        with self._lock:
            return {cid: target for cid, (_, target) in self._issued_controls.items()}

    def _next_call_id(self) -> Token:
        self._call_counter += 1
        return f"tc_{self._call_counter:04d}_{secrets.token_hex(4)}"

    def _emit_event(
        self,
        *,
        call_id: Token,
        phase: ToolPhase,
        name: IdentifierName,
        validated_args_hash: str | None = None,
        obs_id: Token | None = None,
        result_hash: str | None = None,
        nbytes: NonNegInt | None = None,
        elapsed_ms: NonNegInt | None = None,
        code: Slug | None = None,
    ) -> ToolEvent:
        seq = self._event_seq
        self._event_seq += 1
        event = ToolEvent(
            seq=seq,
            run_id=self.run_id,
            session_id=self.session_id,
            call_id=call_id,
            source="host",
            phase=phase,
            name=name,
            validated_args_hash=validated_args_hash,
            obs_id=obs_id,
            result_hash=result_hash,
            bytes=nbytes,
            elapsed_ms=elapsed_ms,
            code=code,
        )
        if self.controller is not None:
            self.controller.append_event(
                event_type=f"tool.{phase}",
                actor="host",
                payload=event.model_dump(mode="json", exclude_none=False),
            )
        if self.event_sink is not None:
            self.event_sink(event)
        self._events.append(event)
        return event

    def record_denied_call(
        self,
        name: IdentifierName,
        args: Mapping[str, Any] | None = None,
        *,
        code: Slug = "scope-denied",
        call_id: Token | None = None,
    ) -> ToolEvent:
        """Record an explicit policy denial before dispatching any tool body."""
        with self._lock:
            cid = call_id or self._next_call_id()
            try:
                args_hash = sha256_canonical(dict(args) if args is not None else {})
            except Exception:
                args_hash = None
            return self._emit_event(
                call_id=cid,
                phase="denied",
                name=name,
                validated_args_hash=args_hash,
                code=code,
            )

    def _register_observation_pages(
        self,
        primary: BrowserObservation,
        pages: Sequence[BrowserObservation],
    ) -> None:
        all_pages = tuple(pages) if pages else (primary,)
        snapshot = primary.model_dump(exclude={"obs_id", "controls", "next_cursor", "complete"})
        previous = self._issued_pages_by_snapshot.get(primary.snapshot_id)
        control_ids = [ctrl.id for page in all_pages for ctrl in page.controls]
        obs_ids = {page.obs_id for page in all_pages}
        cursors = [page.next_cursor for page in all_pages[:-1]]
        if (
            primary != all_pages[0]
            or previous is not None
            or len(control_ids) > self.caps.max_eligible_controls
            or len(set(control_ids)) != len(control_ids)
            or bool(self._issued_controls.keys() & set(control_ids))
            or len(obs_ids) != len(all_pages)
            or bool(self._issued_observations.keys() & obs_ids)
            or len(set(cursors)) != len(cursors)
            or bool(self._cursor_pages.keys() & set(cursors))
            or any(
                page.model_dump(exclude={"obs_id", "controls", "next_cursor", "complete"})
                != snapshot
                or page.complete != (idx == len(all_pages) - 1)
                or len(page.controls) > self.caps.max_controls_per_page
                for idx, page in enumerate(all_pages)
            )
        ):
            raise ContractValidationError(
                "Inconsistent observation pages from browser worker",
                stage="explore",
                code="scope-denied",
            )
        self._issued_pages_by_snapshot[primary.snapshot_id] = all_pages

    def _ensure_baseline_worker(self) -> BrowserWorkerClient:
        if self._baseline_worker is None:
            worker = BrowserWorkerClient(caps=self.caps, process_event=self.process_event)
            try:
                worker.open_session(
                    self.server.entry_url,
                    registry=self.registry,
                    expected_tree_hash=self.server.snapshot.manifest.tree_hash,
                    session_id=self.session_id,
                    cancel_event=self.cancel_event,
                )
            except BaseException:
                worker.close()
                raise
            self._baseline_worker = worker
        return self._baseline_worker

    def _finalize_envelope(
        self,
        *,
        call_id: Token,
        name: IdentifierName,
        args_hash: str | None,
        t0_monotonic: float,
        envelope: ToolSuccessEnvelope | ToolErrorEnvelope,
        err_code: Slug | None = None,
    ) -> str:
        """Validate outbound envelope shape/UTF-8 bytes <= cap, emit returned receipt, return JSON."""
        try:
            encoded = serialize_tool_response(envelope, max_bytes=self.caps.max_tool_payload_bytes)
            validate_model_json(
                ToolResponse,
                encoded,
                max_bytes=self.caps.max_tool_payload_bytes,
                max_depth=12,
            )
        except FocusWitnessError:
            fallback_code: Slug = "scope-denied"
            envelope = ToolErrorEnvelope(ok=False, code=fallback_code, retryable=False, obs=None)
            encoded = serialize_tool_response(envelope, max_bytes=self.caps.max_tool_payload_bytes)
            err_code = fallback_code

        raw_bytes = encoded.encode("utf-8")
        digest = sha256_bytes(raw_bytes)
        obs_id = envelope.obs.obs_id if envelope.obs is not None else None
        elapsed = max(0, int((time.monotonic() - t0_monotonic) * 1000))
        self._emit_event(
            call_id=call_id,
            phase="returned",
            name=name,
            validated_args_hash=args_hash,
            obs_id=obs_id,
            result_hash=digest,
            nbytes=len(raw_bytes),
            elapsed_ms=elapsed,
            code=err_code,
        )
        if isinstance(envelope, ToolSuccessEnvelope):
            obs = envelope.obs
            self._issued_observations[obs.obs_id] = obs
            for ctrl in obs.controls:
                self._issued_controls[ctrl.id] = (obs.stage, ctrl.target)
            if obs.next_cursor is not None:
                pages = self._issued_pages_by_snapshot[obs.snapshot_id]
                self._cursor_pages[obs.next_cursor] = pages[pages.index(obs) + 1]
            if self.observation_sink is not None:
                self.observation_sink(obs)
        return encoded

    def _error_reply(
        self,
        *,
        call_id: Token,
        name: IdentifierName,
        args_hash: str | None,
        t0_monotonic: float,
        code: Slug,
        retryable: bool,
    ) -> str:
        env = ToolErrorEnvelope(ok=False, code=code, retryable=retryable, obs=None)
        return self._finalize_envelope(
            call_id=call_id,
            name=name,
            args_hash=args_hash,
            t0_monotonic=t0_monotonic,
            envelope=env,
            err_code=code,
        )

    def _check_session_active_and_budget(
        self,
        *,
        is_try_path: bool,
    ) -> tuple[Slug, bool] | None:
        if self._closed:
            return "scope-denied", False
        if self.cancel_event is not None and self.cancel_event.is_set():
            return "user-cancelled", False
        if time.monotonic() >= self._deadline_monotonic:
            return "timeout", False
        if self.tool_calls_used >= self.caps.max_tool_calls:
            return "budget-exhausted", False
        if is_try_path and self.try_path_calls_used >= self.caps.max_try_path_calls:
            return "budget-exhausted", False
        if is_try_path and self.cumulative_keys_used >= self.caps.max_cumulative_physical_keys:
            return "budget-exhausted", False
        return None

    def invoke_describe_controls(self, cursor: str | None = None) -> str:
        """Execute validated describe_controls attempt under host caps and receipts."""
        with self._lock:
            t0 = time.monotonic()
            call_id = self._next_call_id()
            raw_args = {"cursor": cursor}
            try:
                args_obj = DescribeControlsArgs.model_validate(raw_args, strict=True)
                args_hash = sha256_canonical(args_obj)
                args_valid = True
            except Exception:
                args_obj = None
                args_hash = None
                args_valid = False

            # Reserve attempt and bind entry receipt BEFORE dispatch (failures count as attempts!)
            budget_err = self._check_session_active_and_budget(is_try_path=False)
            self.tool_calls_used += 1
            self._emit_event(
                call_id=call_id,
                phase="entered",
                name=DESCRIBE_CONTROLS_NAME,
                validated_args_hash=args_hash,
            )

            if budget_err is not None:
                code, retryable = budget_err
                return self._error_reply(
                    call_id=call_id,
                    name=DESCRIBE_CONTROLS_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code=code,
                    retryable=retryable,
                )

            if not args_valid or args_obj is None:
                return self._error_reply(
                    call_id=call_id,
                    name=DESCRIBE_CONTROLS_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code="invalid-input",
                    retryable=True,
                )

            # Cursor path: serve exclusively from THIS session's immutable host cache
            if args_obj.cursor is not None:
                cached = self._cursor_pages.get(args_obj.cursor)
                if cached is None:
                    return self._error_reply(
                        call_id=call_id,
                        name=DESCRIBE_CONTROLS_NAME,
                        args_hash=args_hash,
                        t0_monotonic=t0,
                        code="stale-ref",
                        retryable=True,
                    )
                return self._finalize_envelope(
                    call_id=call_id,
                    name=DESCRIBE_CONTROLS_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    envelope=ToolSuccessEnvelope(ok=True, obs=cached),
                )

            # Baseline observation against read-only candidate worker
            try:
                worker = self._ensure_baseline_worker()
                resp = worker.observe_pages(
                    cursor=None,
                    subject_hint=self.subject_hint,
                    cancel_event=self.cancel_event,
                )
                self._register_observation_pages(resp.observation, resp.pages)
            except FocusWitnessError as exc:
                retryable = exc.failure.retryable or exc.failure.code in ("stale-ref",)
                return self._error_reply(
                    call_id=call_id,
                    name=DESCRIBE_CONTROLS_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code=exc.failure.code,
                    retryable=retryable,
                )
            except Exception:
                return self._error_reply(
                    call_id=call_id,
                    name=DESCRIBE_CONTROLS_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code="application-error",
                    retryable=False,
                )

            return self._finalize_envelope(
                call_id=call_id,
                name=DESCRIBE_CONTROLS_NAME,
                args_hash=args_hash,
                t0_monotonic=t0,
                envelope=ToolSuccessEnvelope(ok=True, obs=resp.observation),
            )

    def _resolve_prefix_in_host(
        self,
        prefix_args: TryPathArgs,
    ) -> tuple[CompiledNavigationAction | KeyboardAction, ...]:
        """Resolve opaque control IDs against this session only and pre-validate grammar."""
        cache = SnapshotCache(attempt_id=self.session_id)
        resolved_list: list[CompiledNavigationAction | KeyboardAction] = []
        sim_open = False
        for action in prefix_args.actions:
            if action.op == "tab_until":
                assert action.ref is not None
                issued = self._issued_controls.get(action.ref)
                if issued is None:
                    raise PolicyViolationError(
                        "Control ref not issued in this session",
                        stage="explore",
                        code="stale-ref",
                    )
                issued_stage, target = issued
                expected_stage: ObservationStage = "open" if sim_open else "initial"
                if issued_stage != expected_stage:
                    raise PolicyViolationError(
                        "Control ref stage mismatches current prefix stage",
                        stage="explore",
                        code="stale-ref",
                    )
                resolved_list.append(CompiledNavigationAction(op="tab_until", target=target))
            else:
                assert action.key is not None
                if action.key in ("Enter", "Space"):
                    sim_open = not sim_open
                elif action.key == "Escape":
                    sim_open = False
                resolved_list.append(action)

        activation_allowed = (
            ("Enter", "Space")
            if self.expected.activation == "either"
            else (self.expected.activation,)
        )
        dismissal_allowed = (
            ("Escape",) if self.expected.dismissal == "escape" else ("Enter", "Space")
        )
        validate_prefix_actions(
            resolved_list,
            caps=self.caps,
            cache=cache,
            activation_allowed=activation_allowed,
            dismissal_allowed=dismissal_allowed,
        )
        return tuple(resolved_list)

    def validate_tool_call_preflight(
        self,
        tool_name: str,
        raw_args: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Validate canonical tool args, remaining budgets, and session refs without side effects."""
        with self._lock:
            if tool_name not in (DESCRIBE_CONTROLS_NAME, TRY_PATH_NAME):
                raise PolicyViolationError(
                    f"Unknown or disallowed tool '{tool_name}'",
                    stage="explore",
                    code="scope-denied",
                )
            is_try = tool_name == TRY_PATH_NAME
            budget_err = self._check_session_active_and_budget(is_try_path=is_try)
            if budget_err is not None:
                code, _ = budget_err
                raise PolicyViolationError(
                    f"Tool session cannot run '{tool_name}': {code}",
                    stage="explore",
                    code=code,
                )

            if not isinstance(raw_args, Mapping):
                raise ContractValidationError(
                    "Tool arguments must be a mapping",
                    stage="explore",
                    code="invalid-input",
                )

            if tool_name == DESCRIBE_CONTROLS_NAME:
                try:
                    args_obj = DescribeControlsArgs.model_validate(dict(raw_args), strict=True)
                except Exception as exc:
                    raise ContractValidationError(
                        "Invalid describe_controls arguments",
                        stage="explore",
                        code="invalid-input",
                    ) from exc
                if args_obj.cursor is not None and args_obj.cursor not in self._cursor_pages:
                    raise PolicyViolationError(
                        "Cursor not issued in this session",
                        stage="explore",
                        code="stale-ref",
                    )
                return args_obj.model_dump(mode="json", exclude_none=False)

            extra_keys = set(raw_args) - {"actions"}
            if extra_keys or "actions" not in raw_args:
                raise ContractValidationError(
                    "try_path expects exactly 'actions'",
                    stage="explore",
                    code="invalid-input",
                )
            try:
                prefix_args = _parse_try_path_args(raw_args["actions"])
            except Exception as exc:
                raw_actions = raw_args.get("actions")
                code: Slug = (
                    "action-limit"
                    if isinstance(raw_actions, Sequence)
                    and not isinstance(raw_actions, (str, bytes))
                    and len(raw_actions) > self.caps.max_logical_ops
                    else "invalid-input"
                )
                raise ContractValidationError(
                    "Invalid try_path actions",
                    stage="explore",
                    code=code,
                ) from exc
            self._resolve_prefix_in_host(prefix_args)
            return prefix_args.model_dump(mode="json", exclude_none=True)

    def invoke_try_path(self, actions: Sequence[KeyboardAction | Mapping[str, Any]]) -> str:
        """Execute validated keyboard prefix inside a fresh isolated candidate worker."""
        with self._lock:
            t0 = time.monotonic()
            call_id = self._next_call_id()
            try:
                prefix_args = _parse_try_path_args(actions)
                args_hash = sha256_canonical(prefix_args)
                args_valid = True
            except Exception:
                prefix_args = None
                args_hash = None
                args_valid = False

            # Reserve attempt and emit entered receipt BEFORE dispatching worker
            budget_err = self._check_session_active_and_budget(is_try_path=True)
            self.tool_calls_used += 1
            self.try_path_calls_used += 1
            self._emit_event(
                call_id=call_id,
                phase="entered",
                name=TRY_PATH_NAME,
                validated_args_hash=args_hash,
            )

            if budget_err is not None:
                code, retryable = budget_err
                return self._error_reply(
                    call_id=call_id,
                    name=TRY_PATH_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code=code,
                    retryable=retryable,
                )

            if not args_valid or prefix_args is None:
                err_code: Slug = (
                    "action-limit"
                    if isinstance(actions, Sequence)
                    and not isinstance(actions, (str, bytes))
                    and len(actions) > self.caps.max_logical_ops
                    else "invalid-input"
                )
                return self._error_reply(
                    call_id=call_id,
                    name=TRY_PATH_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code=err_code,
                    retryable=True,
                )

            try:
                resolved_actions = self._resolve_prefix_in_host(prefix_args)
            except FocusWitnessError as exc:
                retryable = exc.failure.code in (
                    "stale-ref",
                    "invalid-input",
                    "dialog-not-open",
                    "action-limit",
                    "scope-denied",
                )
                return self._error_reply(
                    call_id=call_id,
                    name=TRY_PATH_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code=exc.failure.code,
                    retryable=retryable,
                )

            if self.selection_sink is not None:
                for action in resolved_actions:
                    if isinstance(action, CompiledNavigationAction) and action.target is not None:
                        self.selection_sink(call_id, action.target)
                        break

            # Execute inside a brand-new candidate-only worker context and tear down on exit
            trial_worker = BrowserWorkerClient(caps=self.caps, process_event=self.process_event)
            trial_id = f"tr_{secrets.token_hex(6)}"
            key_allowance = min(
                self.caps.max_physical_keys_per_prefix,
                self.caps.max_cumulative_physical_keys - self.cumulative_keys_used,
            )
            execution_started = False
            try:
                trial_worker.open_session(
                    self.server.entry_url,
                    registry=self.registry,
                    expected_tree_hash=self.server.snapshot.manifest.tree_hash,
                    session_id=trial_id,
                    cancel_event=self.cancel_event,
                )
                execution_started = True
                exec_resp = trial_worker.execute_prefix(
                    resolved_actions=resolved_actions,
                    expected=self.expected,
                    run_id=self.run_id,
                    prior_cumulative_keys=self.cumulative_keys_used,
                    cancel_event=self.cancel_event,
                )
                if (
                    exec_resp.trace.context_id != trial_id
                    or exec_resp.trace.build_hash != self.server.snapshot.manifest.tree_hash
                    or exec_resp.trace.run_id != self.run_id
                    or exec_resp.physical_keys_used > key_allowance
                ):
                    raise ContractValidationError(
                        "Prefix result is outside the current browser capability",
                        stage="explore",
                        code="scope-denied",
                    )
                self._register_observation_pages(exec_resp.observation, exec_resp.pages)
            except FocusWitnessError as exc:
                if execution_started:
                    used = getattr(exc, "physical_keys_used", None)
                    self.cumulative_keys_used += (
                        used if type(used) is int and 0 <= used <= key_allowance else key_allowance
                    )
                retryable = exc.failure.code in (
                    "stale-ref",
                    "action-limit",
                    "cycle",
                    "dialog-not-open",
                    "dialog-not-closed",
                    "focus-not-inside-dialog",
                    "off-target-activation",
                    "target-missing",
                    "ambiguous-subject",
                    "subject-unverified",
                )
                return self._error_reply(
                    call_id=call_id,
                    name=TRY_PATH_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code=exc.failure.code,
                    retryable=retryable,
                )
            except Exception:
                if execution_started:
                    self.cumulative_keys_used += key_allowance
                return self._error_reply(
                    call_id=call_id,
                    name=TRY_PATH_NAME,
                    args_hash=args_hash,
                    t0_monotonic=t0,
                    code="application-error",
                    retryable=False,
                )
            finally:
                trial_worker.close()

            self.cumulative_keys_used += exec_resp.physical_keys_used
            trace_id: Token = f"tr_{secrets.token_hex(6)}"
            self._traces.append(
                RecordedTryTrace(
                    trace_id=trace_id,
                    call_id=call_id,
                    trace=exec_resp.trace,
                    observation=exec_resp.observation,
                    reached_stage=exec_resp.reached_stage,
                    physical_keys_used=exec_resp.physical_keys_used,
                )
            )
            return self._finalize_envelope(
                call_id=call_id,
                name=TRY_PATH_NAME,
                args_hash=args_hash,
                t0_monotonic=t0,
                envelope=ToolSuccessEnvelope(ok=True, obs=exec_resp.observation, trace_id=trace_id),
            )

    def close(self) -> None:
        with self._lock:
            self._closed = True
            worker = self._baseline_worker
            self._baseline_worker = None
        if worker is not None:
            worker.close()

    def __enter__(self) -> BrowserToolSession:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


def build_agent_tools(
    session: BrowserToolSession,
) -> tuple[Callable[..., str], Callable[..., str]]:
    """Build per-agent closure tools exposing only describe_controls and try_path."""
    from openminion import tool

    if not isinstance(session, BrowserToolSession):
        raise ContractValidationError(
            "session must be a BrowserToolSession",
            stage="explore",
            code="invalid-input",
        )

    @tool(
        name=DESCRIBE_CONTROLS_NAME,
        description=DESCRIBE_CONTROLS_DESCRIPTION,
        min_scope="READ_ONLY",
        idempotent=True,
    )
    def describe_controls(cursor: str | None = None) -> str:
        return session.invoke_describe_controls(cursor=cursor)

    @tool(
        name=TRY_PATH_NAME,
        description=TRY_PATH_DESCRIPTION,
        min_scope="WRITE_SAFE",
        idempotent=False,
    )
    def try_path(actions: list[KeyboardAction]) -> str:
        return session.invoke_try_path(actions)

    return describe_controls, try_path


__all__ = [
    "BrowserToolSession",
    "DESCRIBE_CONTROLS_DESCRIPTION",
    "DESCRIBE_CONTROLS_NAME",
    "RecordedTryTrace",
    "TRY_PATH_DESCRIPTION",
    "TRY_PATH_NAME",
    "build_agent_tools",
]
