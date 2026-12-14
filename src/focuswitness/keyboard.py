"""Bounded physical keyboard path interpreter, cycle detector, and lifecycle verifier."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import StrictBool

from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    ActionPlan,
    ActivationKey,
    AllowedKey,
    BrowserObservation,
    CanonicalModel,
    CompiledNavigationAction,
    DismissKey,
    ExecutionTrace,
    ExpectedBehavior,
    KeyboardAction,
    NonNegInt,
    ObservationStage,
    SemanticTarget,
    SentinelKind,
    Sha256Hex,
    ShortText,
    Slug,
    SubjectBinding,
    SubjectProofKind,
    Token,
    TraceEvent,
    TraceStage,
    Uuid4Str,
)
from focuswitness.errors import (
    BrowserBoundaryError,
    ContractValidationError,
    Failure,
    FailureCode,
    FocusWitnessError,
    PolicyViolationError,
    sanitize_summary,
)
from focuswitness.observe import (
    ResolvedTarget,
    SnapshotCache,
    _inspect_visible_dialogs,
    resolve,
    snapshot,
)

# ---------------------------------------------------------------------------
# Shared Playwright JS Probes (Mirrored by Phase 8 Standalone Export)
# ---------------------------------------------------------------------------

FOCUS_INDICATOR_JS = """() => {
  const active = document.activeElement;
  if (!active || active === document.body || active === document.documentElement) {
    return false;
  }
  const style = window.getComputedStyle(active);
  const width = parseFloat(style.outlineWidth || '0');
  const hasOutline = style.outlineStyle !== 'none' && Number.isFinite(width) && width > 0;
  const hasShadow = Boolean(style.boxShadow && style.boxShadow !== 'none');
  return hasOutline || hasShadow;
}"""

SETTLE_ELEMENT_JS = """(invoker) => {
  const active = document.activeElement;
  const visibleDialogs = Array.from(document.querySelectorAll('dialog, [role="dialog"]')).filter((el) => {
    const isNative = el.tagName === 'DIALOG';
    const hasOpen = isNative && el.hasAttribute('open');
    const isAriaModal = el.getAttribute('role') === 'dialog' && el.getAttribute('aria-modal') === 'true';
    if ((!isNative && !isAriaModal) || (isNative && !hasOpen)) return false;
    const st = window.getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden') return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }).length;
  return {
    doc_connected: Boolean(document.isConnected),
    active_connected: Boolean(active && active.isConnected),
    active_is_null: active === null,
    active_is_body: active === document.body,
    in_shadow_root: Boolean(active && active.shadowRoot),
    invoker_connected: invoker ? Boolean(invoker.isConnected) : null,
    matches_invoker: invoker ? Boolean(active && invoker.isConnected && active === invoker) : null,
    visible_dialogs: visibleDialogs,
  };
}"""

_NAVIGATION_KEYS: frozenset[str] = frozenset({"Tab", "Shift+Tab"})
_ACTIVATION_KEYS: frozenset[str] = frozenset({"Enter", "Space"})
_DISMISS_KEYS: frozenset[str] = frozenset({"Escape", "Enter", "Space"})


# ---------------------------------------------------------------------------
# Public Records, Budgets, and Page Fault Recorder
# ---------------------------------------------------------------------------


class SettleSample(CanonicalModel):
    """Single monotonic focus sample recorded across the post-close settle window."""

    elapsed_ms: NonNegInt
    dialog_visible: StrictBool
    active: SemanticTarget | SentinelKind
    matches_invoker: StrictBool | None = None
    invoker_connected: StrictBool | None = None
    doc_connected: StrictBool = True
    active_connected: StrictBool = True
    in_shadow_root: StrictBool = False


@dataclass(slots=True)
class ExecutionBudget:
    """Hard runtime bounds across physical keys, macros, cumulative budget, and wall time."""

    caps: RuntimeCaps = DEFAULT_CAPS
    cumulative_keys_used: int = 0
    prefix_keys_used: int = 0
    start_monotonic: float = field(default_factory=time.monotonic)
    deadline_monotonic: float = field(init=False)
    cancel_event: threading.Event | None = None

    def __post_init__(self) -> None:
        self.deadline_monotonic = self.start_monotonic + (self.caps.path_wall_timeout_ms / 1000.0)

    def reset_prefix(self) -> None:
        self.prefix_keys_used = 0
        self.start_monotonic = time.monotonic()
        self.deadline_monotonic = self.start_monotonic + (self.caps.path_wall_timeout_ms / 1000.0)

    def elapsed_ms(self) -> int:
        return max(0, int((time.monotonic() - self.start_monotonic) * 1000))

    def check_time(self, *, stage: TraceStage) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise BrowserBoundaryError(
                "Execution cancelled by user",
                stage=stage,
                code="user-cancelled",
            )
        if time.monotonic() >= self.deadline_monotonic:
            raise BrowserBoundaryError(
                f"Path wall timeout ({self.caps.path_wall_timeout_ms} ms) exceeded",
                stage=stage,
                code="timeout",
            )

    def check_pre_key(self, *, stage: TraceStage) -> None:
        self.check_time(stage=stage)
        if self.cumulative_keys_used >= self.caps.max_cumulative_physical_keys:
            raise BrowserBoundaryError(
                f"Cumulative physical key budget ({self.caps.max_cumulative_physical_keys}) exhausted",
                stage=stage,
                code="budget-exhausted",
            )
        if self.prefix_keys_used >= self.caps.max_physical_keys_per_prefix:
            raise BrowserBoundaryError(
                f"Prefix physical key cap ({self.caps.max_physical_keys_per_prefix}) exceeded",
                stage=stage,
                code="action-limit",
            )

    def record_key(self) -> None:
        self.prefix_keys_used += 1
        self.cumulative_keys_used += 1


@dataclass(slots=True)
class KeyboardExecutionResult:
    """Verified trace, final focus identity measurements, and updated snapshot cache."""

    trace: ExecutionTrace
    reached_stage: TraceStage
    observation: BrowserObservation
    cache: SnapshotCache
    invoker: SemanticTarget | None = None
    invoker_connected: bool | None = None
    final_active: SemanticTarget | SentinelKind | None = None
    matches_invoker: bool | None = None
    final_matches_semantic_invoker: bool | None = None
    final_stable: bool | None = None
    matches_alternative: bool = False
    settle_samples: tuple[SettleSample, ...] = ()
    physical_keys_used: int = 0
    cumulative_keys_used: int = 0
    prefix_trace_id: Token = field(default_factory=lambda: f"tr_{secrets.token_hex(6)}")


class PageFaultRecorder:
    """Attached listener tracking operational page faults and document identity stability."""

    def __init__(
        self, page: Any, boundary_check: Callable[[TraceStage], None] | None = None
    ) -> None:
        self.page = page
        self.expected_url = str(page.url)
        self.doc_handle = page.evaluate_handle("() => document.documentElement")
        self.faults: list[tuple[FailureCode, str]] = []
        self.crashed = False
        self._attached = False
        self._handlers: dict[str, Any] = {}
        self.boundary_check = boundary_check

    def attach(self) -> PageFaultRecorder:
        if self._attached:
            return self
        self._handlers = {
            "pageerror": self._on_pageerror,
            "crash": self._on_crash,
            "popup": self._on_popup,
            "download": self._on_download,
            "dialog": self._on_js_dialog,
            "worker": self._on_worker,
            "frameattached": self._on_frameattached,
            "framenavigated": self._on_framenavigated,
            "console": self._on_console,
        }
        for event_name, fn in self._handlers.items():
            self.page.on(event_name, fn)
        self._attached = True
        return self

    def detach(self) -> None:
        if self._attached:
            for event_name, fn in self._handlers.items():
                try:
                    self.page.remove_listener(event_name, fn)
                except Exception:
                    pass
            self._handlers.clear()
            self._attached = False
        if self.doc_handle is not None:
            try:
                self.doc_handle.dispose()
            except Exception:
                pass
            self.doc_handle = None

    def _add(self, code: FailureCode, detail: str) -> None:
        self.faults.append((code, sanitize_summary(detail, max_len=160)))

    def _on_pageerror(self, exc: Any) -> None:
        self._add("page-error", f"Uncaught pageerror: {exc}")

    def _on_crash(self, _page: Any = None) -> None:
        self.crashed = True
        self._add("page-crash", "Page crashed")

    def _on_popup(self, popup: Any) -> None:
        self._add("unexpected-popup", f"Unexpected popup: {popup.url}")
        try:
            popup.close()
        except Exception:
            pass

    def _on_download(self, download: Any) -> None:
        self._add("unexpected-download", f"Unexpected download: {download.suggested_filename}")
        try:
            download.cancel()
        except Exception:
            pass

    def _on_js_dialog(self, dialog: Any) -> None:
        self._add("unexpected-popup", f"Unexpected JS dialog: {dialog.type}")
        try:
            dialog.dismiss()
        except Exception:
            pass

    def _on_worker(self, worker: Any) -> None:
        self._add("blocked-request", f"Unexpected worker: {worker.url}")

    def _on_frameattached(self, frame: Any) -> None:
        if frame != self.page.main_frame:
            self._add("blocked-request", f"Unexpected child frame: {frame.url}")

    def _on_framenavigated(self, frame: Any) -> None:
        if frame != self.page.main_frame:
            self._add("blocked-request", f"Child frame navigated: {frame.url}")
        elif str(frame.url) != self.expected_url:
            self._add("blocked-request", f"Document navigated away to {frame.url}")

    def _on_console(self, msg: Any) -> None:
        if str(msg.type) == "error" and "Content Security Policy" in str(msg.text):
            self._add("blocked-request", str(msg.text))

    def check(self, *, stage: TraceStage) -> None:
        """Raise BrowserBoundaryError immediately in strict stage-fault precedence order."""
        if self.crashed or any(c == "page-crash" for c, _ in self.faults):
            raise BrowserBoundaryError(
                "Page crashed during execution", stage=stage, code="page-crash"
            )
        if self.boundary_check is not None:
            self.boundary_check(stage)
        if self.faults:
            code, detail = self.faults[0]
            raise BrowserBoundaryError(detail or code, stage=stage, code=code)
        if len(self.page.frames) != 1:
            raise BrowserBoundaryError(
                f"Unexpected child frame count ({len(self.page.frames)})",
                stage=stage,
                code="blocked-request",
            )
        if str(self.page.url) != self.expected_url:
            raise BrowserBoundaryError(
                f"Document URL changed from {self.expected_url}",
                stage=stage,
                code="blocked-request",
            )
        if self.doc_handle is not None:
            try:
                same_doc = bool(
                    self.page.evaluate(
                        "(el) => Boolean(el && document.isConnected && el === document.documentElement)",
                        self.doc_handle,
                    )
                )
            except Exception as exc:
                raise BrowserBoundaryError(
                    f"Lost document during execution: {type(exc).__name__}",
                    stage=stage,
                    code="document-not-ready",
                ) from exc
            if not same_doc:
                raise BrowserBoundaryError(
                    "Document reloaded or replaced during execution",
                    stage=stage,
                    code="document-not-ready",
                )


# ---------------------------------------------------------------------------
# Pure Playwright Helper Primitives
# ---------------------------------------------------------------------------


def press_physical_key(page: Any, key: AllowedKey) -> None:
    """Send exactly one physical keyboard key press via Playwright (no focus/click/JS injection)."""
    page.keyboard.press(key)


def check_focus_indicator_visible(page: Any) -> bool:
    """Confirm the focused element exposes a visible outline or box-shadow indicator."""
    return bool(page.evaluate(FOCUS_INDICATOR_JS))


def _active_handle(page: Any, pool: list[Any]) -> Any:
    handle = page.evaluate_handle("() => document.activeElement")
    pool.append(handle)
    return handle


def _handle_in_list(page: Any, needle: Any, haystack: Sequence[Any]) -> bool:
    if not haystack:
        return False
    return bool(
        page.evaluate("([cur, seen]) => seen.some((h) => h === cur)", [needle, list(haystack)])
    )


def _handles_equal(page: Any, a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    return bool(page.evaluate("([a, b]) => Boolean(a && b && a === b)", [a, b]))


def _make_trace_event(
    *,
    seq: int,
    elapsed_ms: int,
    stage: TraceStage,
    key: AllowedKey | None,
    active: SemanticTarget | SentinelKind,
    visible_dialog: ShortText | None,
    subject_binding: SubjectBinding | None,
    inside: bool,
    invoker_connected: bool | None,
    code: Slug | None = None,
) -> TraceEvent:
    return TraceEvent(
        seq=seq,
        elapsed_ms=elapsed_ms,
        stage=stage,
        key=key,
        active=active,
        visible_dialog=visible_dialog,
        subject_binding=subject_binding,
        inside=inside,
        invoker_connected=invoker_connected,
        code=code,
    )


def _derive_error(
    exc: BaseException,
    *,
    stage: TraceStage,
    partial_trace: ExecutionTrace | None,
) -> BrowserBoundaryError:
    if isinstance(exc, BrowserBoundaryError):
        err = exc
    elif isinstance(exc, FocusWitnessError):
        err = BrowserBoundaryError(
            Failure(
                owner="browser",
                stage=stage,
                code=exc.failure.code,
                retryable=False,
                summary=exc.failure.summary,
            )
        )
    else:
        err = BrowserBoundaryError(
            f"Keyboard execution failure at {stage}: {type(exc).__name__}",
            stage=stage,
            code="application-error",
        )
    err.partial_trace = partial_trace  # type: ignore[attr-defined]
    return err


def _probe_stage_state(
    page: Any,
    *,
    stage: ObservationStage | Literal["auto"],
    invoker_handle: Any | None,
    caps: RuntimeCaps,
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
    bound_dialog_handle: Any | None = None,
) -> tuple[BrowserObservation, Any | None]:
    """Capture current BrowserObservation + optional invoker_connected via observe.snapshot."""
    cap = snapshot(
        page,
        stage=stage,
        caps=caps,
        subject_hint=subject_hint,
        known_subjects=known_subjects,
    )
    try:
        if bound_dialog_handle is not None and (
            cap.dialog_handle is None
            or not _handles_equal(page, bound_dialog_handle, cap.dialog_handle)
        ):
            raise BrowserBoundaryError(
                "The opened modal was replaced", stage=stage, code="identity-unstable"
            )
        inv_conn: bool | None = None
        if invoker_handle is not None:
            inv_conn = bool(
                page.evaluate("(el) => Boolean(el && el.isConnected)", invoker_handle),
            )
        return cap.observation, inv_conn
    finally:
        cap.dispose()


def _safe_snapshot_for_event(
    page: Any,
    *,
    invoker_handle: Any | None,
    caps: RuntimeCaps,
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
) -> tuple[
    SemanticTarget | SentinelKind, ShortText | None, SubjectBinding | None, bool, bool | None
]:
    """Read current active/dialog/inside state cleanly even if stage has transitional anomalies."""
    try:
        cap = snapshot(
            page,
            stage="auto",
            caps=caps,
            subject_hint=subject_hint,
            known_subjects=known_subjects,
        )
        try:
            obs = cap.observation
            inv_conn = (
                bool(page.evaluate("(el) => Boolean(el && el.isConnected)", invoker_handle))
                if invoker_handle is not None
                else None
            )
            return obs.active, obs.dialog, obs.subject_binding, obs.inside_dialog, inv_conn
        finally:
            cap.dispose()
    except Exception:
        raw = page.evaluate(SETTLE_ELEMENT_JS, invoker_handle)
        active: SemanticTarget | SentinelKind = (
            "none" if raw["active_is_null"] else ("body" if raw["active_is_body"] else "other")
        )
        return active, None, None, False, raw["invoker_connected"]


# ---------------------------------------------------------------------------
# Prefix Grammar Validation & Normalization
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _CompiledStep:
    op: Literal["key", "tab_until"]
    key: AllowedKey | None
    target: SemanticTarget | None
    phase: Literal["before", "activate", "inside", "dismiss"]


def _coerce_action(
    raw_action: KeyboardAction | CompiledNavigationAction | Mapping[str, Any],
) -> KeyboardAction | CompiledNavigationAction:
    if isinstance(raw_action, (KeyboardAction, CompiledNavigationAction)):
        return raw_action
    if isinstance(raw_action, Mapping):
        if "target" in raw_action and "ref" not in raw_action:
            return CompiledNavigationAction.model_validate(dict(raw_action))
        return KeyboardAction.model_validate(dict(raw_action))
    raise ContractValidationError(
        "Unsupported action item type",
        stage="validate",
        code="invalid-input",
    )


def validate_prefix_actions(
    actions: Sequence[KeyboardAction | CompiledNavigationAction | Mapping[str, Any]],
    *,
    caps: RuntimeCaps = DEFAULT_CAPS,
    cache: SnapshotCache | None = None,
    activation_allowed: Collection[ActivationKey] = ("Enter", "Space"),
    dismissal_allowed: Collection[DismissKey] = ("Escape", "Enter", "Space"),
) -> tuple[_CompiledStep, ...]:
    """Validate prefix syntax, bounds, ref grounding, and lifecycle transitions before any key."""
    if not actions:
        raise ContractValidationError(
            "Action sequence cannot be empty",
            stage="validate",
            code="invalid-input",
        )
    if len(actions) > caps.max_logical_ops:
        raise BrowserBoundaryError(
            f"Logical operation count ({len(actions)}) exceeds cap ({caps.max_logical_ops})",
            stage="initial",
            code="action-limit",
        )

    compiled: list[_CompiledStep] = []
    sim_open = False
    sim_closed = False

    for raw in actions:
        try:
            act = _coerce_action(raw)
        except BrowserBoundaryError:
            raise
        except Exception as exc:
            raise ContractValidationError(
                f"Invalid keyboard action: {exc}",
                stage="validate",
                code="invalid-input",
            ) from exc

        if act.op == "tab_until":
            expected_stage: ObservationStage = "open" if sim_open else "initial"
            if isinstance(act, CompiledNavigationAction):
                target = act.target
            else:
                if cache is None:
                    raise PolicyViolationError(
                        "SnapshotCache is required to resolve opaque control ref in tab_until",
                        stage="explore",
                        code="stale-ref",
                    )
                assert act.ref is not None
                rec = cache.lookup_control(act.ref, expected_stage=expected_stage)
                target = rec.target

            assert target is not None
            if sim_closed:
                raise PolicyViolationError(
                    "Navigation not permitted after dialog closed",
                    stage="explore",
                    code="scope-denied",
                )
            if not sim_open and target.anchor is not None and target.anchor.kind == "dialog_name":
                raise BrowserBoundaryError(
                    "Cannot target dialog_name control before modal is open",
                    stage="navigate",
                    code="dialog-not-open",
                )
            if sim_open and (target.anchor is None or target.anchor.kind != "dialog_name"):
                raise BrowserBoundaryError(
                    "Inside open modal, tab_until must target a dialog_name control",
                    stage="dismiss",
                    code="scope-denied",
                )
            compiled.append(
                _CompiledStep(
                    op="tab_until",
                    key=None,
                    target=target,
                    phase=("inside" if sim_open else "before"),
                )
            )
            continue

        # act.op == "key"
        key = act.key
        assert key is not None
        if sim_closed:
            raise PolicyViolationError(
                "No keyboard actions permitted after dialog has closed",
                stage="closed",
                code="scope-denied",
            )
        if key in _NAVIGATION_KEYS:
            compiled.append(
                _CompiledStep(
                    op="key",
                    key=key,
                    target=None,
                    phase=("inside" if sim_open else "before"),
                )
            )
        elif key == "Escape":
            if not sim_open:
                raise BrowserBoundaryError(
                    "Cannot press Escape before modal dialog is open",
                    stage="navigate",
                    code="dialog-not-open",
                )
            if "Escape" not in dismissal_allowed:
                raise PolicyViolationError(
                    "Escape dismissal is not permitted by expectation contract",
                    stage="dismiss",
                    code="scope-denied",
                )
            compiled.append(_CompiledStep(op="key", key="Escape", target=None, phase="dismiss"))
            sim_open = False
            sim_closed = True
        elif key in _ACTIVATION_KEYS:
            if not sim_open:
                if key not in activation_allowed:
                    raise PolicyViolationError(
                        f"Activation key '{key}' is not permitted by expectation contract",
                        stage="activate",
                        code="scope-denied",
                    )
                compiled.append(_CompiledStep(op="key", key=key, target=None, phase="activate"))
                sim_open = True
            else:
                if key not in dismissal_allowed:
                    raise PolicyViolationError(
                        f"Dismissal key '{key}' is not permitted by expectation contract",
                        stage="dismiss",
                        code="scope-denied",
                    )
                compiled.append(_CompiledStep(op="key", key=key, target=None, phase="dismiss"))
                sim_open = False
                sim_closed = True
        else:
            raise ContractValidationError(
                f"Disallowed key: {key}",
                stage="validate",
                code="invalid-input",
            )

    return tuple(compiled)


# ---------------------------------------------------------------------------
# Public tab_until Helper (Physical Tab Navigation with Node+Stage Cycle Guard)
# ---------------------------------------------------------------------------


def tab_until(
    page: Any,
    target: SemanticTarget,
    *,
    stage: TraceStage = "navigate",
    caps: RuntimeCaps = DEFAULT_CAPS,
    recorder: PageFaultRecorder | None = None,
    budget: ExecutionBudget | None = None,
    visited_stage_handles: list[Any] | None = None,
    handle_pool: list[Any] | None = None,
    events: list[TraceEvent] | None = None,
    seq_counter: list[int] | None = None,
    invoker_handle: Any | None = None,
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
    settle_after_key_ms: int = 15,
    bound_dialog_handle: Any | None = None,
) -> ResolvedTarget:
    """Advance focus with real Tab presses until target is focused, checking cycles & bounds."""
    owns_recorder = recorder is None
    active_recorder = recorder if recorder is not None else PageFaultRecorder(page).attach()
    active_budget = budget if budget is not None else ExecutionBudget(caps=caps)
    pool = handle_pool if handle_pool is not None else []
    visited = visited_stage_handles if visited_stage_handles is not None else []
    seq_ref = seq_counter if seq_counter is not None else [0]

    resolve_stage: ObservationStage = (
        "open"
        if (stage == "dismiss" or (target.anchor and target.anchor.kind == "dialog_name"))
        else "initial"
    )

    resolved: ResolvedTarget | None = None
    try:
        active_recorder.check(stage=stage)
        active_budget.check_pre_key(stage=stage)

        resolved = resolve(page, target, stage=resolve_stage, caps=caps, require_enabled=True)
        pool.append(resolved.handle)

        # Check current active element before sending any Tab
        cur_active = _active_handle(page, pool)
        if not visited:
            visited.append(cur_active)

        if _handles_equal(page, cur_active, resolved.handle):
            return resolved

        tabs_used = 0
        while True:
            if tabs_used >= caps.max_tab_presses_per_macro:
                raise BrowserBoundaryError(
                    f"tab_until exceeded max_tab_presses_per_macro ({caps.max_tab_presses_per_macro})",
                    stage=stage,
                    code="action-limit",
                )
            active_recorder.check(stage=stage)
            if bound_dialog_handle is not None:
                _probe_stage_state(
                    page,
                    stage="open",
                    invoker_handle=None,
                    caps=caps,
                    bound_dialog_handle=bound_dialog_handle,
                )
            active_budget.check_pre_key(stage=stage)

            active_budget.record_key()
            tabs_used += 1
            press_physical_key(page, "Tab")
            if settle_after_key_ms > 0:
                page.wait_for_timeout(settle_after_key_ms)

            active_recorder.check(stage=stage)
            active_budget.check_time(stage=stage)
            if not resolved.is_connected(page):
                raise BrowserBoundaryError(
                    f"Target '{target.name}' disconnected during navigation",
                    stage=stage,
                    code="target-missing",
                )

            new_active = _active_handle(page, pool)
            reached = _handles_equal(page, new_active, resolved.handle)
            revisited = _handle_in_list(page, new_active, visited)

            active_desc, vis_dlg, subj_b, inside_dlg, inv_conn = _safe_snapshot_for_event(
                page,
                invoker_handle=invoker_handle,
                caps=caps,
                subject_hint=subject_hint,
                known_subjects=known_subjects,
            )
            if resolve_stage == "initial" and vis_dlg is not None:
                raise BrowserBoundaryError(
                    "Tab navigation unexpectedly opened a modal",
                    stage=stage,
                    code="preexisting-dialog",
                )
            if resolve_stage == "open" and vis_dlg is None:
                raise BrowserBoundaryError(
                    "Modal disappeared during tab navigation", stage=stage, code="dialog-not-open"
                )

            evt_code: Slug | None = "cycle" if (revisited and not reached) else None
            if events is not None:
                events.append(
                    _make_trace_event(
                        seq=seq_ref[0],
                        elapsed_ms=active_budget.elapsed_ms(),
                        stage=stage,
                        key="Tab",
                        active=(target if reached else active_desc),
                        visible_dialog=vis_dlg,
                        subject_binding=subj_b,
                        inside=inside_dlg,
                        invoker_connected=inv_conn,
                        code=evt_code,
                    )
                )
                seq_ref[0] += 1

            if evt_code == "cycle":
                raise BrowserBoundaryError(
                    f"Keyboard cycle detected in stage '{stage}' while reaching '{target.name}'",
                    stage=stage,
                    code="cycle",
                )

            if reached:
                return resolved
            visited.append(new_active)
    finally:
        if owns_recorder:
            active_recorder.detach()
        if handle_pool is None:
            for h in pool:
                if h is not (resolved.handle if resolved is not None else None):
                    try:
                        h.dispose()
                    except Exception:
                        pass


# ---------------------------------------------------------------------------
# Modal Wait & Post-Close 200 ms Settle Verification
# ---------------------------------------------------------------------------


def _poll_for_modal_open(
    page: Any,
    *,
    caps: RuntimeCaps,
    budget: ExecutionBudget,
    recorder: PageFaultRecorder,
    subject_hint: str | None,
    known_subjects: Collection[str],
) -> tuple[BrowserObservation, Any | None]:
    deadline = min(
        budget.deadline_monotonic,
        time.monotonic() + (caps.stage_wait_ms / 1000.0),
    )
    while True:
        recorder.check(stage="open")
        budget.check_time(stage="open")

        raw_nodes, _, box_vis = _extract_ax_tree_fast(page, caps=caps, stage="open")
        dialog, vis_count, _ = _inspect_visible_dialogs(
            page,
            raw_nodes=raw_nodes,
            box_visible_by_node=box_vis,
            subject_hint=subject_hint,
            known_subjects=known_subjects,
            stage="open",
        )
        if dialog is not None:
            dialog.dispose()
            cap = snapshot(
                page,
                stage="open",
                caps=caps,
                subject_hint=subject_hint,
                known_subjects=known_subjects,
            )
            try:
                handle = cap.dialog_handle
                cap.dialog_handle = None
                return cap.observation, handle
            finally:
                cap.dispose()
        if time.monotonic() >= deadline:
            raise BrowserBoundaryError(
                f"No visible modal dialog opened within {caps.stage_wait_ms} ms",
                stage="open",
                code="dialog-not-open",
            )
        page.wait_for_timeout(20)


def _poll_for_modal_closed(
    page: Any,
    *,
    caps: RuntimeCaps,
    budget: ExecutionBudget,
    recorder: PageFaultRecorder,
) -> None:
    deadline = min(
        budget.deadline_monotonic,
        time.monotonic() + (caps.stage_wait_ms / 1000.0),
    )
    while True:
        recorder.check(stage="closed")
        budget.check_time(stage="closed")
        raw_nodes, _, box_vis = _extract_ax_tree_fast(page, caps=caps, stage="closed")
        dialog, vis_count, _ = _inspect_visible_dialogs(
            page,
            raw_nodes=raw_nodes,
            box_visible_by_node=box_vis,
            stage="closed",
        )
        if dialog is not None:
            dialog.dispose()
        if vis_count == 0:
            break
        if time.monotonic() >= deadline:
            raise BrowserBoundaryError(
                f"Modal dialog failed to close within {caps.stage_wait_ms} ms",
                stage="closed",
                code="dialog-not-closed",
            )
        page.wait_for_timeout(20)

    # Drain brief post-close macrotasks so close listeners with pageerror trigger reliably
    page.wait_for_timeout(25)
    recorder.check(stage="closed")
    budget.check_time(stage="closed")


def _extract_ax_tree_fast(
    page: Any,
    *,
    caps: RuntimeCaps,
    stage: TraceStage,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, bool]]:
    from focuswitness.observe import _extract_ax_tree

    obs_stage: ObservationStage = "open" if stage in ("open", "dismiss") else "initial"
    return _extract_ax_tree(page, caps=caps, stage=obs_stage)


def run_settle_window(
    page: Any,
    *,
    invoker_handle: Any | None,
    caps: RuntimeCaps,
    budget: ExecutionBudget,
    recorder: PageFaultRecorder,
    handle_pool: list[Any],
) -> tuple[tuple[SettleSample, ...], bool, SemanticTarget | SentinelKind, bool | None, bool | None]:
    """Sample document.activeElement over 200 ms, requiring 100 ms stable tail identity."""
    window_s = caps.settle_window_ms / 1000.0
    interval_s = min(caps.settle_sample_interval_ms, 25) / 1000.0
    settle_t0 = time.monotonic()

    samples: list[SettleSample] = []
    sample_handles: list[Any] = []
    step = 0

    while True:
        recorder.check(stage="final")
        budget.check_time(stage="final")

        now = time.monotonic()
        elapsed = max(0, int((now - settle_t0) * 1000))
        raw = page.evaluate(SETTLE_ELEMENT_JS, invoker_handle)
        active_h = _active_handle(page, handle_pool)
        sample_handles.append(active_h)

        if int(raw["visible_dialogs"]) > 0:
            raise BrowserBoundaryError(
                "Modal dialog reopened during post-close settle window",
                stage="final",
                code="dialog-not-closed",
            )

        samples.append(
            SettleSample(
                elapsed_ms=elapsed,
                dialog_visible=False,
                active="body" if raw["active_is_body"] else "other",
                matches_invoker=raw["matches_invoker"],
                invoker_connected=raw["invoker_connected"],
                doc_connected=raw["doc_connected"],
                active_connected=raw["active_connected"],
                in_shadow_root=raw["in_shadow_root"],
            )
        )

        if (now - settle_t0) >= window_s:
            break

        step += 1
        next_target = min(settle_t0 + step * interval_s, settle_t0 + window_s)
        sleep_s = next_target - time.monotonic()
        if sleep_s > 0:
            page.wait_for_timeout(max(1, int(sleep_s * 1000)))

    recorder.check(stage="final")
    budget.check_time(stage="final")

    if any(not s.doc_connected or not s.active_connected for s in samples):
        raise BrowserBoundaryError(
            "Document or active element disconnected during settle window",
            stage="final",
            code="identity-unstable",
        )
    if any(s.in_shadow_root for s in samples):
        raise BrowserBoundaryError(
            "Focus settled inside unsupported shadow root",
            stage="final",
            code="unsupported-target",
        )

    final_elapsed = samples[-1].elapsed_ms
    same_node = page.evaluate("els => els.map(el => el === els[els.length - 1])", sample_handles)
    stable_since = final_elapsed
    for index in range(len(samples) - 2, -1, -1):
        if not same_node[index]:
            break
        stable_since = samples[index].elapsed_ms
    if any(b.elapsed_ms - a.elapsed_ms > 50 for a, b in zip(samples, samples[1:])):
        raise BrowserBoundaryError(
            "Focus sampling exceeded the 50 ms interval",
            stage="final",
            code="identity-unstable",
        )
    if final_elapsed - stable_since < caps.settle_stable_tail_ms:
        raise BrowserBoundaryError(
            f"Final focus oscillated during last {caps.settle_stable_tail_ms} ms settle tail",
            stage="final",
            code="identity-unstable",
        )

    # AX collection can take longer than a sample interval. Label the final node
    # after the timed window and require that the live node still matches it.
    cap = snapshot(page, stage="closed", caps=caps)
    try:
        active = cap.observation.active
        recorder.check(stage="final")
        budget.check_time(stage="final")
        if not _handles_equal(page, sample_handles[-1], _active_handle(page, handle_pool)):
            raise BrowserBoundaryError(
                "Focus changed during final accessible identity check",
                stage="final",
                code="identity-unstable",
            )
        if active == "other":
            raise BrowserBoundaryError(
                "Final focus has no supported semantic identity",
                stage="final",
                code="unsupported-target",
            )
    finally:
        cap.dispose()
    result_samples = tuple(
        sample.model_copy(update={"active": active}) if matched else sample
        for sample, matched in zip(samples, same_node, strict=True)
    )
    last = result_samples[-1]
    return result_samples, True, active, last.matches_invoker, last.invoker_connected


def _check_replay_return(
    page: Any,
    invoker: Any,
    trigger: SemanticTarget,
    alternative: SemanticTarget | None,
    active: SemanticTarget | SentinelKind,
    *,
    caps: RuntimeCaps,
) -> bool:
    if page.evaluate("(el) => el.isConnected", invoker):
        if invoker.is_visible():
            resolved = resolve(page, trigger, stage="closed", caps=caps, require_enabled=False)
            try:
                if not _handles_equal(page, invoker, resolved.handle):
                    raise BrowserBoundaryError(
                        "Original opener no longer owns its semantic identity",
                        stage="final",
                        code="identity-unstable",
                    )
            finally:
                resolved.dispose()
            if active == trigger:
                return False
        elif alternative is None or active != alternative:
            raise BrowserBoundaryError(
                "Original opener is hidden", stage="final", code="unsupported-target"
            )
    else:
        try:
            replacement = resolve(page, trigger, stage="closed", caps=caps, require_enabled=False)
        except BrowserBoundaryError as exc:
            if exc.failure.code != "target-missing":
                raise
        else:
            replacement.dispose()
            raise BrowserBoundaryError(
                "Original opener was replaced by a semantically identical control",
                stage="final",
                code="identity-unstable",
            )

    if alternative is None:
        return False
    resolved = resolve(page, alternative, stage="closed", caps=caps)
    try:
        return active == alternative and resolved.is_same_element(page)
    finally:
        resolved.dispose()


# ---------------------------------------------------------------------------
# Core Prefix & Plan Execution Engine
# ---------------------------------------------------------------------------


def execute(
    page: Any,
    actions: Sequence[KeyboardAction | CompiledNavigationAction | Mapping[str, Any]],
    *,
    caps: RuntimeCaps = DEFAULT_CAPS,
    cache: SnapshotCache | None = None,
    budget: ExecutionBudget | None = None,
    cancel_event: threading.Event | None = None,
    expected_trigger: SemanticTarget | None = None,
    activation_allowed: Collection[ActivationKey] = ("Enter", "Space"),
    dismissal_allowed: Collection[DismissKey] = ("Escape", "Enter", "Space"),
    expected_dismiss_target: SemanticTarget | None = None,
    expected_dialog_name: ShortText | None = None,
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
    expected_subject_proof: SubjectProofKind | None = None,
    run_id: Uuid4Str | None = None,
    build_hash: Sha256Hex | None = None,
    context_id: Token | None = None,
    require_focus_indicator: bool = False,
    require_subject_binding: bool | None = None,
    settle_after_close: bool = True,
    trace_sink: list[ExecutionTrace] | None = None,
    boundary_check: Callable[[TraceStage], None] | None = None,
    replay_expected: ExpectedBehavior | None = None,
) -> KeyboardExecutionResult:
    """Execute a validated bounded physical-key prefix with stage and fault guards."""
    active_cache = cache if cache is not None else SnapshotCache()
    steps = validate_prefix_actions(
        actions,
        caps=caps,
        cache=cache,
        activation_allowed=activation_allowed,
        dismissal_allowed=dismissal_allowed,
    )

    if budget is None:
        active_budget = ExecutionBudget(caps=caps, cancel_event=cancel_event)
    else:
        active_budget = budget
        active_budget.reset_prefix()
        if cancel_event is not None:
            active_budget.cancel_event = cancel_event

    eff_run_id = run_id or str(uuid.uuid4())
    eff_build_hash = build_hash or ("0" * 64)
    eff_context_id = context_id or f"ctx_{secrets.token_hex(6)}"

    # Derive effective subject_hint if unambiguous anchor exists on expected trigger or first tab_until
    eff_subject_hint = subject_hint
    if (
        eff_subject_hint is None
        and expected_trigger is not None
        and expected_trigger.anchor is not None
    ):
        if expected_trigger.anchor.kind in ("row_header", "group_name"):
            eff_subject_hint = expected_trigger.anchor.name
    if eff_subject_hint is None:
        for st in steps:
            if st.phase == "before" and st.op == "tab_until" and st.target is not None:
                if st.target.anchor is not None and st.target.anchor.kind in (
                    "row_header",
                    "group_name",
                ):
                    eff_subject_hint = st.target.anchor.name
                    break

    must_verify_subject = (
        require_subject_binding
        if require_subject_binding is not None
        else (eff_subject_hint is not None or expected_subject_proof is not None)
    )

    recorder = PageFaultRecorder(page, boundary_check).attach()
    pool: list[Any] = []
    events: list[TraceEvent] = []
    seq_ref: list[int] = [0]

    current_stage: TraceStage = "initial"
    invoker_handle: Any | None = None
    invoker_target: SemanticTarget | None = expected_trigger
    last_before_target: SemanticTarget | None = None
    last_inside_target: SemanticTarget | None = None
    nav_visited: list[Any] = []
    dismiss_visited: list[Any] = []
    open_dialog_name: ShortText | None = None
    bound_dialog_handle: Any | None = None
    open_subject_binding: SubjectBinding | None = None
    reached_stage: TraceStage = "initial"
    final_active: SemanticTarget | SentinelKind | None = None
    final_matches_invoker: bool | None = None
    final_invoker_connected: bool | None = None
    final_matches_semantic: bool | None = None
    final_stable: bool | None = None
    settle_samples: tuple[SettleSample, ...] = ()
    matches_alternative = False
    settled_handle = None

    def _build_trace(*, complete: bool) -> ExecutionTrace | None:
        if not events:
            return None
        fault_slugs = tuple(dict.fromkeys(code for code, _ in recorder.faults))[:8]
        return ExecutionTrace(
            run_id=eff_run_id,
            build_hash=eff_build_hash,
            context_id=eff_context_id,
            events=tuple(events),
            faults=fault_slugs,
            complete=complete,
        )

    try:
        recorder.check(stage="initial")
        active_budget.check_pre_key(stage="initial")

        if replay_expected is None:
            init_obs, _ = _probe_stage_state(page, stage="initial", invoker_handle=None, caps=caps)
        else:
            baseline = snapshot(page, stage="initial", caps=caps)
            try:
                init_obs = baseline.observation
                known_subjects = {
                    item.target.anchor.name
                    for observation in baseline.pages
                    for item in observation.controls
                    if item.target.anchor is not None
                    and item.target.anchor.kind in ("row_header", "group_name")
                }
            finally:
                baseline.dispose()
        events.append(
            _make_trace_event(
                seq=seq_ref[0],
                elapsed_ms=active_budget.elapsed_ms(),
                stage="initial",
                key=None,
                active=init_obs.active,
                visible_dialog=None,
                subject_binding=None,
                inside=False,
                invoker_connected=None,
                code=None,
            )
        )
        seq_ref[0] += 1
        if replay_expected is not None:
            assert expected_trigger is not None
            resolve(page, expected_trigger, stage="initial", caps=caps).dispose()
            recorder.check(stage="initial")
        nav_visited.append(_active_handle(page, pool))

        for step in steps:
            recorder.check(stage=current_stage)
            active_budget.check_pre_key(stage=current_stage)

            if step.phase == "before":
                current_stage = "navigate"
                if step.op == "tab_until":
                    assert step.target is not None
                    res = tab_until(
                        page,
                        step.target,
                        stage="navigate",
                        caps=caps,
                        recorder=recorder,
                        budget=active_budget,
                        visited_stage_handles=nav_visited,
                        handle_pool=pool,
                        events=events,
                        seq_counter=seq_ref,
                        subject_hint=eff_subject_hint,
                        known_subjects=known_subjects,
                    )
                    last_before_target = res.target
                    reached_stage = "navigate"
                else:
                    assert step.key is not None
                    active_budget.record_key()
                    press_physical_key(page, step.key)
                    page.wait_for_timeout(15)
                    recorder.check(stage="navigate")

                    new_active = _active_handle(page, pool)
                    revisited = _handle_in_list(page, new_active, nav_visited)
                    active_desc, vis_dlg, subj_b, inside_dlg, inv_conn = _safe_snapshot_for_event(
                        page,
                        invoker_handle=invoker_handle,
                        caps=caps,
                        subject_hint=eff_subject_hint,
                        known_subjects=known_subjects,
                    )
                    if vis_dlg is not None:
                        raise BrowserBoundaryError(
                            f"Navigation unexpectedly opened modal '{vis_dlg}'",
                            stage="navigate",
                            code="preexisting-dialog",
                        )
                    evt_code: Slug | None = "cycle" if revisited else None
                    events.append(
                        _make_trace_event(
                            seq=seq_ref[0],
                            elapsed_ms=active_budget.elapsed_ms(),
                            stage="navigate",
                            key=step.key,
                            active=active_desc,
                            visible_dialog=None,
                            subject_binding=None,
                            inside=False,
                            invoker_connected=inv_conn,
                            code=evt_code,
                        )
                    )
                    seq_ref[0] += 1
                    if evt_code == "cycle":
                        raise BrowserBoundaryError(
                            "Keyboard focus cycle detected during navigation",
                            stage="navigate",
                            code="cycle",
                        )
                    nav_visited.append(new_active)
                    reached_stage = "navigate"
                continue

            if step.phase == "activate":
                current_stage = "activate"
                assert step.key is not None
                recorder.check(stage="activate")

                target_to_activate = expected_trigger or last_before_target
                if target_to_activate is None:
                    raise BrowserBoundaryError(
                        "Activation requires a confirmed or explicitly grounded target",
                        stage="activate",
                        code="off-target-activation",
                    )

                res_trigger = resolve(
                    page, target_to_activate, stage="initial", caps=caps, require_enabled=True
                )
                pool.append(res_trigger.handle)
                if not res_trigger.is_same_element(page):
                    raise BrowserBoundaryError(
                        f"Active focus does not match trigger '{target_to_activate.name}' before '{step.key}'",
                        stage="activate",
                        code="off-target-activation",
                    )
                if require_focus_indicator and not check_focus_indicator_visible(page):
                    raise BrowserBoundaryError(
                        "Focused trigger lacks visible focus indicator",
                        stage="activate",
                        code="focus-indicator-missing",
                    )

                invoker_handle = res_trigger.handle
                invoker_target = target_to_activate

                active_budget.check_pre_key(stage="activate")
                active_budget.record_key()
                events.append(
                    _make_trace_event(
                        seq=seq_ref[0],
                        elapsed_ms=active_budget.elapsed_ms(),
                        stage="activate",
                        key=step.key,
                        active=target_to_activate,
                        visible_dialog=None,
                        subject_binding=None,
                        inside=False,
                        invoker_connected=True,
                        code=None,
                    )
                )
                seq_ref[0] += 1
                press_physical_key(page, step.key)

                # Wait up to stage_wait_ms for exactly one visible modal dialog
                current_stage = "open"
                open_obs, bound_dialog_handle = _poll_for_modal_open(
                    page,
                    caps=caps,
                    budget=active_budget,
                    recorder=recorder,
                    subject_hint=eff_subject_hint,
                    known_subjects=known_subjects,
                )
                pool.append(bound_dialog_handle)
                open_dialog_name = open_obs.dialog
                open_subject_binding = open_obs.subject_binding
                inv_conn_open = bool(
                    page.evaluate("(el) => Boolean(el && el.isConnected)", invoker_handle)
                )

                if expected_dialog_name is not None and open_dialog_name != expected_dialog_name:
                    events.append(
                        _make_trace_event(
                            seq=seq_ref[0],
                            elapsed_ms=active_budget.elapsed_ms(),
                            stage="open",
                            key=None,
                            active=open_obs.active,
                            visible_dialog=open_dialog_name,
                            subject_binding=open_subject_binding,
                            inside=open_obs.inside_dialog,
                            invoker_connected=inv_conn_open,
                            code="subject-unverified",
                        )
                    )
                    seq_ref[0] += 1
                    raise BrowserBoundaryError(
                        f"Opened dialog '{open_dialog_name}' != expected '{expected_dialog_name}'",
                        stage="open",
                        code="subject-unverified",
                    )

                if not open_obs.inside_dialog:
                    events.append(
                        _make_trace_event(
                            seq=seq_ref[0],
                            elapsed_ms=active_budget.elapsed_ms(),
                            stage="open",
                            key=None,
                            active=open_obs.active,
                            visible_dialog=open_dialog_name,
                            subject_binding=open_subject_binding,
                            inside=False,
                            invoker_connected=inv_conn_open,
                            code="focus-not-inside-dialog",
                        )
                    )
                    seq_ref[0] += 1
                    raise BrowserBoundaryError(
                        "Focus did not move inside opened modal dialog",
                        stage="open",
                        code="focus-not-inside-dialog",
                    )

                subject_mismatch = (must_verify_subject and open_subject_binding is None) or (
                    expected_subject_proof is not None
                    and (
                        open_subject_binding is None
                        or open_subject_binding.kind != expected_subject_proof
                    )
                )
                if subject_mismatch:
                    events.append(
                        _make_trace_event(
                            seq=seq_ref[0],
                            elapsed_ms=active_budget.elapsed_ms(),
                            stage="open",
                            key=None,
                            active=open_obs.active,
                            visible_dialog=open_dialog_name,
                            subject_binding=open_subject_binding,
                            inside=True,
                            invoker_connected=inv_conn_open,
                            code="subject-unverified",
                        )
                    )
                    seq_ref[0] += 1
                    raise BrowserBoundaryError(
                        f"Modal dialog '{open_dialog_name}' failed subject proof verification",
                        stage="open",
                        code="subject-unverified",
                    )

                open_evt_code: Slug | None = (
                    None if open_subject_binding is not None else "subject-unverified"
                )
                events.append(
                    _make_trace_event(
                        seq=seq_ref[0],
                        elapsed_ms=active_budget.elapsed_ms(),
                        stage="open",
                        key=None,
                        active=open_obs.active,
                        visible_dialog=open_dialog_name,
                        subject_binding=open_subject_binding,
                        inside=True,
                        invoker_connected=inv_conn_open,
                        code=open_evt_code,
                    )
                )
                seq_ref[0] += 1
                dismiss_visited = [_active_handle(page, pool)]
                reached_stage = "open"
                continue

            if step.phase == "inside":
                current_stage = "dismiss"
                _probe_stage_state(
                    page,
                    stage="open",
                    invoker_handle=None,
                    caps=caps,
                    bound_dialog_handle=bound_dialog_handle,
                )
                if step.op == "tab_until":
                    assert step.target is not None
                    res_in = tab_until(
                        page,
                        step.target,
                        stage="dismiss",
                        caps=caps,
                        recorder=recorder,
                        budget=active_budget,
                        visited_stage_handles=dismiss_visited,
                        handle_pool=pool,
                        events=events,
                        seq_counter=seq_ref,
                        invoker_handle=invoker_handle,
                        subject_hint=eff_subject_hint,
                        known_subjects=known_subjects,
                        bound_dialog_handle=bound_dialog_handle,
                    )
                    last_inside_target = res_in.target
                    reached_stage = "open"
                else:
                    assert step.key is not None
                    active_budget.record_key()
                    press_physical_key(page, step.key)
                    page.wait_for_timeout(15)
                    recorder.check(stage="dismiss")

                    new_active = _active_handle(page, pool)
                    revisited = _handle_in_list(page, new_active, dismiss_visited)
                    active_desc, vis_dlg, subj_b, inside_dlg, inv_conn = _safe_snapshot_for_event(
                        page,
                        invoker_handle=invoker_handle,
                        caps=caps,
                        subject_hint=eff_subject_hint,
                        known_subjects=known_subjects,
                    )
                    if vis_dlg is None:
                        raise BrowserBoundaryError(
                            "Dialog closed unexpectedly during inside navigation",
                            stage="dismiss",
                            code="dialog-not-open",
                        )
                    evt_code = "cycle" if revisited else None
                    events.append(
                        _make_trace_event(
                            seq=seq_ref[0],
                            elapsed_ms=active_budget.elapsed_ms(),
                            stage="dismiss",
                            key=step.key,
                            active=active_desc,
                            visible_dialog=vis_dlg,
                            subject_binding=subj_b,
                            inside=inside_dlg,
                            invoker_connected=inv_conn,
                            code=evt_code,
                        )
                    )
                    seq_ref[0] += 1
                    if evt_code == "cycle":
                        raise BrowserBoundaryError(
                            "Keyboard focus cycle detected inside modal dialog",
                            stage="dismiss",
                            code="cycle",
                        )
                    dismiss_visited.append(new_active)
                    reached_stage = "open"
                continue

            if step.phase == "dismiss":
                current_stage = "dismiss"
                assert step.key is not None
                recorder.check(stage="dismiss")

                # Re-check modal open and focus inside modal immediately before dismissal key
                dismiss_obs, inv_conn_dis = _probe_stage_state(
                    page,
                    stage="open",
                    invoker_handle=invoker_handle,
                    caps=caps,
                    subject_hint=eff_subject_hint,
                    known_subjects=known_subjects,
                    bound_dialog_handle=bound_dialog_handle,
                )
                if not dismiss_obs.inside_dialog:
                    raise BrowserBoundaryError(
                        "Cannot dismiss when focus has left open modal",
                        stage="dismiss",
                        code="focus-not-inside-dialog",
                    )
                if (
                    dismiss_obs.dialog != open_dialog_name
                    or dismiss_obs.subject_binding != open_subject_binding
                ):
                    raise BrowserBoundaryError(
                        "Opened modal semantics changed before dismissal",
                        stage="dismiss",
                        code="identity-unstable",
                    )

                if step.key in _ACTIVATION_KEYS:
                    target_dismiss = expected_dismiss_target or last_inside_target
                    if target_dismiss is None:
                        raise BrowserBoundaryError(
                            "Dismissal requires a confirmed or explicitly grounded target",
                            stage="dismiss",
                            code="off-target-activation",
                        )
                    if (
                        target_dismiss.anchor is None
                        or target_dismiss.anchor.kind != "dialog_name"
                        or target_dismiss.anchor.name != dismiss_obs.dialog
                    ):
                        raise BrowserBoundaryError(
                            "Dismiss activation target is not scoped to the open modal dialog",
                            stage="dismiss",
                            code="off-target-activation",
                        )
                    res_dis = resolve(
                        page, target_dismiss, stage="open", caps=caps, require_enabled=True
                    )
                    pool.append(res_dis.handle)
                    if not res_dis.is_same_element(page):
                        raise BrowserBoundaryError(
                            f"Focus does not match dismiss target '{target_dismiss.name}' before '{step.key}'",
                            stage="dismiss",
                            code="off-target-activation",
                        )
                    if require_focus_indicator and not check_focus_indicator_visible(page):
                        raise BrowserBoundaryError(
                            "Focused dismiss button lacks visible focus indicator",
                            stage="dismiss",
                            code="focus-indicator-missing",
                        )

                active_budget.check_pre_key(stage="dismiss")
                active_budget.record_key()
                events.append(
                    _make_trace_event(
                        seq=seq_ref[0],
                        elapsed_ms=active_budget.elapsed_ms(),
                        stage="dismiss",
                        key=step.key,
                        active=dismiss_obs.active,
                        visible_dialog=dismiss_obs.dialog,
                        subject_binding=dismiss_obs.subject_binding,
                        inside=True,
                        invoker_connected=inv_conn_dis,
                        code=None,
                    )
                )
                seq_ref[0] += 1
                press_physical_key(page, step.key)

                current_stage = "closed"
                _poll_for_modal_closed(page, caps=caps, budget=active_budget, recorder=recorder)

                closed_obs, inv_conn_closed = _probe_stage_state(
                    page, stage="closed", invoker_handle=invoker_handle, caps=caps
                )
                events.append(
                    _make_trace_event(
                        seq=seq_ref[0],
                        elapsed_ms=active_budget.elapsed_ms(),
                        stage="closed",
                        key=None,
                        active=closed_obs.active,
                        visible_dialog=None,
                        subject_binding=None,
                        inside=False,
                        invoker_connected=inv_conn_closed,
                        code=None,
                    )
                )
                seq_ref[0] += 1
                reached_stage = "closed"

                if settle_after_close:
                    current_stage = "final"
                    (
                        settle_samples,
                        final_stable,
                        final_active,
                        final_matches_invoker,
                        final_invoker_connected,
                    ) = run_settle_window(
                        page,
                        invoker_handle=invoker_handle,
                        caps=caps,
                        budget=active_budget,
                        recorder=recorder,
                        handle_pool=pool,
                    )
                    if final_matches_invoker:
                        final_matches_semantic = True
                    elif invoker_target is not None:
                        final_matches_semantic = bool(final_active == invoker_target)

                    events.append(
                        _make_trace_event(
                            seq=seq_ref[0],
                            elapsed_ms=active_budget.elapsed_ms(),
                            stage="final",
                            key=None,
                            active=final_active,
                            visible_dialog=None,
                            subject_binding=None,
                            inside=False,
                            invoker_connected=final_invoker_connected,
                            code=None,
                        )
                    )
                    seq_ref[0] += 1
                    if replay_expected is not None:
                        assert invoker_handle is not None and invoker_target is not None
                        settled_handle = _active_handle(page, pool)
                        connections = tuple(sample.invoker_connected for sample in settle_samples)
                        if any(
                            a is False and b is True for a, b in zip(connections, connections[1:])
                        ):
                            raise BrowserBoundaryError(
                                "The original opener reconnected while focus settled",
                                stage="final",
                                code="identity-unstable",
                            )
                        try:
                            matches_alternative = _check_replay_return(
                                page,
                                invoker_handle,
                                invoker_target,
                                replay_expected.alternative,
                                final_active,
                                caps=caps,
                            )
                        except BrowserBoundaryError as exc:
                            raise BrowserBoundaryError(
                                exc.failure.model_copy(update={"stage": "final"})
                            ) from exc
                        finally:
                            recorder.check(stage="final")
                            active_budget.check_time(stage="final")
                    reached_stage = "final"

        # Produce fresh bounded observation at reached stage cleanly
        end_stage = {
            "open": "open",
            "closed": "closed",
            "final": "closed",
        }.get(reached_stage, "initial")
        cap_end = snapshot(
            page,
            stage=end_stage,
            cache=active_cache,
            caps=caps,
            subject_hint=eff_subject_hint,
            known_subjects=known_subjects,
        )
        try:
            recorder.check(stage=reached_stage)
            active_budget.check_time(stage=reached_stage)
            if reached_stage == "open" and (
                cap_end.dialog_handle is None
                or not _handles_equal(page, bound_dialog_handle, cap_end.dialog_handle)
            ):
                raise BrowserBoundaryError(
                    "The opened modal was replaced", stage="open", code="identity-unstable"
                )
            if reached_stage == "final" and (
                cap_end.observation.active != final_active
                or (
                    settled_handle is not None
                    and (
                        not _handles_equal(page, settled_handle, _active_handle(page, pool))
                        or page.evaluate("(el) => el.isConnected", invoker_handle)
                        != final_invoker_connected
                    )
                )
            ):
                raise BrowserBoundaryError(
                    "Focus changed before the terminal observation",
                    stage="final",
                    code="identity-unstable",
                )
            end_obs = cap_end.observation
        finally:
            cap_end.dispose()

        is_complete = reached_stage == "final"
        trace = _build_trace(complete=is_complete)
        assert trace is not None
        if trace_sink is not None:
            trace_sink.append(trace)

        return KeyboardExecutionResult(
            trace=trace,
            reached_stage=reached_stage,
            observation=end_obs,
            cache=active_cache,
            invoker=invoker_target,
            invoker_connected=final_invoker_connected,
            final_active=final_active if final_active is not None else end_obs.active,
            matches_invoker=final_matches_invoker,
            final_matches_semantic_invoker=final_matches_semantic,
            final_stable=final_stable,
            matches_alternative=matches_alternative,
            settle_samples=settle_samples,
            physical_keys_used=active_budget.prefix_keys_used,
            cumulative_keys_used=active_budget.cumulative_keys_used,
        )
    except BaseException as exc:
        partial = _build_trace(complete=False)
        if partial is not None and trace_sink is not None:
            trace_sink.append(partial)
        raise _derive_error(exc, stage=current_stage, partial_trace=partial) from exc
    finally:
        recorder.detach()
        for h in pool:
            try:
                h.dispose()
            except Exception:
                pass


def execute_plan(
    page: Any,
    plan: ActionPlan,
    *,
    caps: RuntimeCaps = DEFAULT_CAPS,
    cache: SnapshotCache | None = None,
    budget: ExecutionBudget | None = None,
    cancel_event: threading.Event | None = None,
    known_subjects: Collection[str] = (),
    run_id: Uuid4Str | None = None,
    build_hash: Sha256Hex | None = None,
    context_id: Token | None = None,
    require_focus_indicator: bool = True,
    trace_sink: list[ExecutionTrace] | None = None,
    boundary_check: Callable[[TraceStage], None] | None = None,
    replay_expected: ExpectedBehavior | None = None,
) -> KeyboardExecutionResult:
    """Compile and execute an immutable host ActionPlan with complete lifecycle enforcement."""
    if not isinstance(plan, ActionPlan):
        raise ContractValidationError(
            "plan must be an ActionPlan", stage="validate", code="invalid-input"
        )

    actions: list[CompiledNavigationAction | KeyboardAction] = []
    actions.extend(plan.before)
    actions.append(KeyboardAction(op="key", key=plan.activate))
    actions.extend(plan.inside)
    actions.append(KeyboardAction(op="key", key=plan.dismiss))

    subject_hint = (
        plan.trigger.anchor.name
        if plan.trigger.anchor is not None
        and plan.trigger.anchor.kind in ("row_header", "group_name")
        else None
    )

    result = execute(
        page,
        actions,
        caps=caps,
        cache=cache,
        budget=budget,
        cancel_event=cancel_event,
        expected_trigger=plan.trigger,
        activation_allowed=(plan.activate,),
        dismissal_allowed=(plan.dismiss,),
        expected_dismiss_target=plan.dismiss_target,
        expected_dialog_name=plan.dialog_name,
        subject_hint=subject_hint,
        known_subjects=known_subjects,
        expected_subject_proof=plan.subject_proof,
        run_id=run_id,
        build_hash=build_hash,
        context_id=context_id,
        require_focus_indicator=require_focus_indicator,
        require_subject_binding=True,
        settle_after_close=True,
        trace_sink=trace_sink,
        boundary_check=boundary_check,
        replay_expected=replay_expected,
    )
    if not result.trace.complete or result.reached_stage != "final":
        raise BrowserBoundaryError(
            "ActionPlan failed to complete full lifecycle",
            stage="final",
            code="application-error",
        )
    return result
