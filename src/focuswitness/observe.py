"""Chromium AX enumeration, exact scoped role resolution, focus probes, and snapshot cache."""

from __future__ import annotations

import json
import secrets
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

from pydantic import StrictBool

from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    Anchor,
    BrowserObservation,
    CanonicalModel,
    ControlObservation,
    NonNegInt,
    ObservationStage,
    PosInt,
    SemanticTarget,
    SentinelKind,
    ShortText,
    SubjectBinding,
    Token,
    ToolSuccessEnvelope,
    canonical_json_bytes,
    contains_delimited_subject,
    normalize_accessible_name,
)
from focuswitness.errors import (
    BrowserBoundaryError,
    ContractValidationError,
    FailureCode,
    PolicyViolationError,
    sanitize_summary,
)

MAX_SHORT_TEXT_LEN = 96

_TRACE_RESERVE_TOKEN = "tr_0000000000000000"

_DOM_VISIBLE_JS = """(el) => {
  if (!el || !el.isConnected) return false;
  const st = window.getComputedStyle(el);
  if (st.display === 'none' || st.visibility === 'hidden') return false;
  const rect = el.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return false;
  let cur = el.parentElement;
  while (cur) {
    const cst = window.getComputedStyle(cur);
    if (cst.display === 'none' || cst.visibility === 'hidden') return false;
    if (cur.tagName === 'DIALOG' && !cur.hasAttribute('open')) return false;
    const tag = cur.tagName;
    const role = cur.getAttribute('role');
    const clipped = (
      tag === 'DIALOG' ||
      role === 'dialog' ||
      cst.overflow === 'hidden' ||
      cst.overflow === 'clip' ||
      cst.overflowX === 'hidden' ||
      cst.overflowX === 'clip' ||
      cst.overflowY === 'hidden' ||
      cst.overflowY === 'clip'
    );
    if (clipped) {
      const crect = cur.getBoundingClientRect();
      if (crect.width <= 0 || crect.height <= 0) return false;
    }
    cur = cur.parentElement;
  }
  return true;
}"""

_ACTIVE_PROBE_JS = """(args) => {
  const [dlg, controls] = args;
  const active = document.activeElement;
  let matchedIndex = -1;
  if (active) {
    for (let i = 0; i < controls.length; i += 1) {
      if (active === controls[i]) {
        matchedIndex = i;
        break;
      }
    }
  }
  const activeTag = active ? String(active.tagName || 'UNKNOWN') : 'NONE';
  const activeAriaSelected = Boolean(
    active && active.getAttribute && active.getAttribute('aria-selected') === 'true'
  );
  const inShadowRoot = Boolean(active && active.shadowRoot);
  const insideDialog = Boolean(
    dlg &&
    (dlg.tagName !== 'DIALOG' || dlg.hasAttribute('open')) &&
    active &&
    active !== dlg &&
    dlg.contains(active)
  );
  return {
    ready_state: String(document.readyState || ''),
    doc_connected: Boolean(document.isConnected),
    active_is_null: active === null,
    active_is_body: active === document.body,
    active_connected: Boolean(active && active.isConnected),
    active_tag: activeTag,
    active_aria_selected: activeAriaSelected,
    in_shadow_root: inShadowRoot,
    matched_index: matchedIndex,
    inside_dialog: insideDialog,
  };
}"""

_VISIBLE_DIALOG_META_JS = """(el) => {
  const isNative = el.tagName === 'DIALOG';
  const hasOpen = isNative && el.hasAttribute('open');
  const isAriaModal = (
    el.getAttribute('role') === 'dialog' &&
    el.getAttribute('aria-modal') === 'true'
  );
  const st = window.getComputedStyle(el);
  const rect = el.getBoundingClientRect();
  const visible = (
    Boolean(el.isConnected) &&
    (!isNative || hasOpen) &&
    (isNative || isAriaModal) &&
    st.display !== 'none' &&
    st.visibility !== 'hidden' &&
    rect.width > 0 &&
    rect.height > 0
  );
  return {
    visible,
    modal_kind: isNative ? 'native_dialog' : (isAriaModal ? 'aria_modal' : 'non_modal'),
    is_native: isNative,
    is_aria_modal: isAriaModal,
  };
}"""


def _playwright_error_type() -> type[Exception]:
    from playwright.sync_api import Error as PlaywrightError

    return PlaywrightError


def _safe_dispose(handle: Any) -> None:
    if handle is None:
        return
    try:
        handle.dispose()
    except Exception:
        pass


def _dispose_many(handles: Sequence[Any]) -> None:
    for handle in handles:
        _safe_dispose(handle)


def _new_token(prefix: str, nbytes: int = 6) -> Token:
    return f"{prefix}_{secrets.token_hex(nbytes)}"


def _ax_str(prop: Any) -> str:
    if isinstance(prop, dict):
        val = prop.get("value")
        return str(val) if val is not None else ""
    return ""


def _ax_props(ax_node: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in ax_node.get("properties") or ():
        name = item.get("name")
        if isinstance(name, str):
            val_obj = item.get("value")
            out[name] = val_obj.get("value") if isinstance(val_obj, dict) else None
    return out


def _clean_short_name(raw: str) -> tuple[str | None, str | None]:
    """Normalize accessible name and validate ShortText constraints without truncation."""
    norm = normalize_accessible_name(raw)
    if not norm:
        return None, "unnamed-control"
    if len(norm) > MAX_SHORT_TEXT_LEN:
        return None, "oversize-name"
    try:
        validated = SemanticTarget(role="button", name=norm).name
    except Exception:
        return None, "invalid-name"
    return validated, None


# ---------------------------------------------------------------------------
# Public Typed Observation Records
# ---------------------------------------------------------------------------


class ObservedControlRecord(CanonicalModel):
    """Enriched control observation paired with separate visibility/enabled/anchor counts."""

    id: Token
    target: SemanticTarget
    visible: Literal[True] = True
    enabled: StrictBool
    focused: StrictBool
    matches: PosInt
    anchor_matches: PosInt
    aria_selected: StrictBool = False

    def to_contract(self) -> ControlObservation:
        return ControlObservation(
            id=self.id,
            target=self.target,
            visible=True,
            enabled=self.enabled,
            focused=self.focused,
            matches=self.matches,
        )


class UnsupportedTargetRecord(CanonicalModel):
    """Control or active element excluded safely as unsupported without guessing."""

    reason: str
    raw_role: str
    label_preview: str


class FocusProbeResult(CanonicalModel):
    """Fixed read-only focus and dialog containment summary."""

    active: SemanticTarget | SentinelKind
    unsupported_active: StrictBool = False
    in_shadow_root: StrictBool = False
    frame_count: PosInt = 1
    doc_connected: StrictBool
    ready_state: str
    active_connected: StrictBool
    active_tag: str
    active_aria_selected: StrictBool = False
    dialog: ShortText | None = None
    inside_dialog: StrictBool = False
    subject_binding: SubjectBinding | None = None
    visible_dialog_count: NonNegInt = 0


class FocusIdentityCheck(CanonicalModel):
    """Result comparing exact DOM handle identity independently of semantic descriptor."""

    handle_connected: StrictBool
    matches_handle: StrictBool
    active_semantic: SemanticTarget | SentinelKind
    matches_semantic: StrictBool
    unsupported_active: StrictBool = False


@dataclass(slots=True)
class DialogInspection:
    """Resolved live visible modal dialog details (internal handle kept separately from JSON)."""

    name: ShortText
    modal_kind: Literal["native_dialog", "aria_modal"]
    visible_count: int
    ax_dialog_count: int
    inside_dialog: bool
    subject_binding: SubjectBinding | None
    handle: Any

    def dispose(self) -> None:
        _safe_dispose(self.handle)


@dataclass(slots=True)
class ResolvedTarget:
    """Exact uniquely grounded control with live handle separated from semantic identity."""

    target: SemanticTarget
    handle: Any
    ax_matches: int
    locator_matches: int
    anchor_matches: int
    visible: bool
    enabled: bool
    focused: bool
    inside_dialog: bool

    def is_same_element(self, page: Any) -> bool:
        """Return True iff the exact original connected DOM element still holds document focus."""
        if self.handle is None:
            return False
        pw_err = _playwright_error_type()
        try:
            return bool(
                page.evaluate(
                    "(el) => Boolean(el && el.isConnected && document.activeElement === el)",
                    self.handle,
                )
            )
        except pw_err:
            return False

    def is_connected(self, page: Any) -> bool:
        """Return True iff the exact original DOM element handle remains connected."""
        if self.handle is None:
            return False
        pw_err = _playwright_error_type()
        try:
            return bool(
                page.evaluate("(el) => Boolean(el && el.isConnected)", self.handle),
            )
        except pw_err:
            return False

    def dispose(self) -> None:
        _safe_dispose(self.handle)


@dataclass(frozen=True, slots=True)
class _CursorEntry:
    snapshot_id: Token
    attempt_id: Token
    stage: ObservationStage
    page_index: int
    page_size: int


@dataclass(frozen=True, slots=True)
class _CachedSnapshot:
    snapshot_id: Token
    attempt_id: Token
    stage: ObservationStage
    page_size: int
    pages: tuple[BrowserObservation, ...]
    controls: tuple[ObservedControlRecord, ...]
    unsupported_controls: tuple[UnsupportedTargetRecord, ...]
    ax_node_count: int
    truncated: bool


class SnapshotCache:
    """Immutable run-scoped cache of paginated observations and opaque cursor/token mappings."""

    def __init__(self, *, attempt_id: Token | None = None) -> None:
        self.attempt_id: Token = attempt_id or _new_token("att")
        self._snapshots: dict[Token, _CachedSnapshot] = {}
        self._cursors: dict[Token, _CursorEntry] = {}
        self._control_records: dict[
            Token, tuple[Token, ObservationStage, ObservedControlRecord]
        ] = {}

    def register(
        self,
        *,
        snapshot_id: Token,
        stage: ObservationStage,
        page_size: int,
        pages: tuple[BrowserObservation, ...],
        cursor_bindings: Sequence[tuple[Token, int]],
        controls: tuple[ObservedControlRecord, ...],
        unsupported_controls: tuple[UnsupportedTargetRecord, ...],
        ax_node_count: int,
        truncated: bool,
    ) -> None:
        if snapshot_id in self._snapshots:
            raise PolicyViolationError(
                f"Duplicate snapshot_id in SnapshotCache: {snapshot_id}",
                stage="explore",
                code="stale-ref",
            )
        entry = _CachedSnapshot(
            snapshot_id=snapshot_id,
            attempt_id=self.attempt_id,
            stage=stage,
            page_size=page_size,
            pages=pages,
            controls=controls,
            unsupported_controls=unsupported_controls,
            ax_node_count=ax_node_count,
            truncated=truncated,
        )
        self._snapshots[snapshot_id] = entry
        for cursor_tok, page_idx in cursor_bindings:
            self._cursors[cursor_tok] = _CursorEntry(
                snapshot_id=snapshot_id,
                attempt_id=self.attempt_id,
                stage=stage,
                page_index=page_idx,
                page_size=page_size,
            )
        for ctrl in controls:
            self._control_records[ctrl.id] = (snapshot_id, stage, ctrl)

    def page_by_cursor(
        self,
        cursor: str,
        *,
        attempt_id: Token | None = None,
        expected_stage: ObservationStage | None = None,
        page_size: int | None = None,
    ) -> BrowserObservation:
        """Return immutable cached BrowserObservation page bound to attempt, stage, and size."""
        if not isinstance(cursor, str) or not cursor:
            raise PolicyViolationError(
                "Invalid or empty observation cursor",
                stage="explore",
                code="stale-ref",
            )
        if attempt_id is not None and attempt_id != self.attempt_id:
            raise PolicyViolationError(
                "Observation cursor belongs to a different attempt",
                stage="explore",
                code="stale-ref",
            )
        binding = self._cursors.get(cursor)
        if binding is None:
            raise PolicyViolationError(
                "Stale or unknown observation cursor",
                stage="explore",
                code="stale-ref",
            )
        if expected_stage is not None and binding.stage != expected_stage:
            raise PolicyViolationError(
                "Observation cursor does not match active stage",
                stage="explore",
                code="stale-ref",
            )
        if page_size is not None and binding.page_size != page_size:
            raise PolicyViolationError(
                "Observation cursor does not match requested page size",
                stage="explore",
                code="stale-ref",
            )
        snap = self._snapshots.get(binding.snapshot_id)
        if snap is None or binding.page_index >= len(snap.pages):
            raise PolicyViolationError(
                "Cached snapshot page no longer available",
                stage="explore",
                code="stale-ref",
            )
        return snap.pages[binding.page_index]

    def lookup_control(
        self,
        control_id: str,
        *,
        snapshot_id: Token | None = None,
        expected_stage: ObservationStage | None = None,
    ) -> ObservedControlRecord:
        """Look up an opaque control token issued within this cache."""
        if not isinstance(control_id, str) or not control_id:
            raise PolicyViolationError(
                "Invalid or empty control token",
                stage="explore",
                code="stale-ref",
            )
        found = self._control_records.get(control_id)
        if found is None:
            raise PolicyViolationError(
                "Stale or unknown control token",
                stage="explore",
                code="stale-ref",
            )
        rec_snap_id, rec_stage, record = found
        if snapshot_id is not None and rec_snap_id != snapshot_id:
            raise PolicyViolationError(
                "Control token belongs to a different snapshot",
                stage="explore",
                code="stale-ref",
            )
        if expected_stage is not None and rec_stage != expected_stage:
            raise PolicyViolationError(
                "Control token does not match current stage",
                stage="explore",
                code="stale-ref",
            )
        return record

    def has_snapshot(self, snapshot_id: str) -> bool:
        return snapshot_id in self._snapshots

    def snapshot_pages(self, snapshot_id: str) -> tuple[BrowserObservation, ...]:
        snap = self._snapshots.get(snapshot_id)
        if snap is None:
            raise PolicyViolationError(
                "Snapshot is no longer available", stage="explore", code="stale-ref"
            )
        if snap.truncated or any(
            item.reason in ("oversize-name", "oversized-control-payload")
            for item in snap.unsupported_controls
        ):
            raise BrowserBoundaryError(
                "Observation omitted controls at a size limit",
                stage=snap.stage,
                code="budget-exhausted",
            )
        return snap.pages


@dataclass(slots=True)
class SnapshotCapture:
    """Complete result from one observe.snapshot(page) invocation."""

    snapshot_id: Token
    obs_id: Token
    stage: ObservationStage
    observation: BrowserObservation
    pages: tuple[BrowserObservation, ...]
    controls: tuple[ObservedControlRecord, ...]
    disabled_controls: tuple[ObservedControlRecord, ...]
    unsupported_controls: tuple[UnsupportedTargetRecord, ...]
    ax_node_count: int
    truncated: bool
    focus_probe: FocusProbeResult
    cache: SnapshotCache
    handles_by_id: Mapping[str, Any]
    dialog_handle: Any | None = None

    def next_page(
        self,
        cursor: str,
        *,
        expected_stage: ObservationStage | None = None,
        page_size: int | None = None,
    ) -> BrowserObservation:
        return self.cache.page_by_cursor(
            cursor,
            attempt_id=self.cache.attempt_id,
            expected_stage=expected_stage,
            page_size=page_size,
        )

    def dispose(self) -> None:
        _dispose_many(list(self.handles_by_id.values()))
        _safe_dispose(self.dialog_handle)


# ---------------------------------------------------------------------------
# Internal Chromium AX & Playwright Helpers
# ---------------------------------------------------------------------------


def _assert_single_document(page: Any, *, stage: ObservationStage | Literal["initial"]) -> None:
    if len(page.frames) != 1:
        raise BrowserBoundaryError(
            f"Nested or unexpected frames detected ({len(page.frames)})",
            stage=stage,
            code="blocked-request",
        )


def _extract_ax_tree(
    page: Any,
    *,
    caps: RuntimeCaps,
    stage: ObservationStage | Literal["initial"],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, bool]]:
    """Read CDP AX tree with node cap enforcement and visible box status per node."""
    cdp = page.context.new_cdp_session(page)
    try:
        payload = cdp.send("Accessibility.getFullAXTree")
        raw_nodes = payload.get("nodes") or []
        if len(raw_nodes) > caps.max_ax_nodes:
            raise BrowserBoundaryError(
                f"AX node count {len(raw_nodes)} exceeds max_ax_nodes ({caps.max_ax_nodes})",
                stage=stage,
                code="scope-denied",
            )
        nodes_by_id: dict[str, dict[str, Any]] = {}
        for node in raw_nodes:
            nid = node.get("nodeId")
            if isinstance(nid, str):
                nodes_by_id[nid] = node

        pw_err = _playwright_error_type()
        box_visible_by_node: dict[str, bool] = {}
        for node in raw_nodes:
            nid = node.get("nodeId")
            if not isinstance(nid, str) or node.get("ignored"):
                continue
            role = _ax_str(node.get("role"))
            if role not in ("button", "row", "rowheader", "group", "dialog", "heading"):
                continue
            backend_id = node.get("backendDOMNodeId")
            if not isinstance(backend_id, int):
                box_visible_by_node[nid] = False
                continue
            try:
                model = (
                    cdp.send("DOM.getBoxModel", {"backendNodeId": backend_id}).get("model") or {}
                )
                w = int(model.get("width", 0))
                h = int(model.get("height", 0))
                box_visible_by_node[nid] = w > 0 and h > 0
            except pw_err:
                box_visible_by_node[nid] = False
            except Exception:
                box_visible_by_node[nid] = False
        return list(raw_nodes), nodes_by_id, box_visible_by_node
    finally:
        try:
            cdp.detach()
        except Exception:
            pass


def _is_dom_element_visible(page: Any, handle: Any) -> bool:
    pw_err = _playwright_error_type()
    try:
        return bool(page.evaluate(_DOM_VISIBLE_JS, handle))
    except pw_err:
        return False


def _filter_visible_locator_elements(
    page: Any,
    locator: Any,
) -> list[tuple[Any, Any, bool]]:
    """Return [(locator_item, element_handle, enabled)] for truly visible non-collapsed matches."""
    count = int(locator.count())
    visible_items: list[tuple[Any, Any, bool]] = []
    for idx in range(count):
        item = locator.nth(idx)
        if not item.is_visible():
            continue
        handle = item.element_handle()
        if handle is None:
            continue
        if not _is_dom_element_visible(page, handle):
            _safe_dispose(handle)
            continue
        enabled = bool(item.is_enabled())
        visible_items.append((item, handle, enabled))
    return visible_items


def _detect_subject_binding(
    page: Any,
    dialog_loc: Any,
    dialog_handle: Any,
    dialog_name: ShortText,
    *,
    subject_hint: str | None,
    known_subjects: Collection[str],
) -> SubjectBinding | None:
    if subject_hint is None:
        return None
    norm_subject = normalize_accessible_name(subject_hint)
    if not norm_subject or len(norm_subject) > MAX_SHORT_TEXT_LEN:
        return None

    other_known = [
        normalize_accessible_name(item)
        for item in known_subjects
        if normalize_accessible_name(item) and normalize_accessible_name(item) != norm_subject
    ]

    # Inspect visible headings inside the open visible modal
    heading_texts: list[str] = []
    headings_loc = dialog_loc.get_by_role("heading")
    for idx in range(int(headings_loc.count())):
        h_item = headings_loc.nth(idx)
        if not h_item.is_visible():
            continue
        h_handle = h_item.element_handle()
        if h_handle is None:
            continue
        try:
            if not _is_dom_element_visible(page, h_handle):
                continue
            txt = normalize_accessible_name(h_item.inner_text())
            if txt:
                heading_texts.append(txt)
        finally:
            _safe_dispose(h_handle)

    conflicting_headings = [
        txt for txt in heading_texts if txt in other_known and txt != norm_subject
    ]
    if conflicting_headings:
        return None

    exact_subject_headings = [txt for txt in heading_texts if txt == norm_subject]
    if len(exact_subject_headings) == 1:
        return SubjectBinding(
            kind="heading_exact_subject",
            observed_name=norm_subject,
            subject=norm_subject,
        )

    if contains_delimited_subject(dialog_name, norm_subject, known_subjects=known_subjects):
        return SubjectBinding(
            kind="title_with_subject",
            observed_name=dialog_name,
            subject=norm_subject,
        )
    return None


def _parse_aria_dialog_name(first_line: str) -> str:
    """Extract accessible dialog name from the first line of Playwright aria_snapshot output."""
    if not first_line.startswith("- dialog "):
        return ""
    rest = first_line[len("- dialog ") :].strip()
    if not rest.startswith('"'):
        return ""
    escaped = False
    for idx in range(1, len(rest)):
        ch = rest[idx]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            raw_literal = rest[: idx + 1]
            try:
                decoded = json.loads(raw_literal)
                return str(decoded) if isinstance(decoded, str) else rest[1:idx]
            except json.JSONDecodeError:
                return rest[1:idx]
    return ""


def _inspect_visible_dialogs(
    page: Any,
    *,
    raw_nodes: Sequence[dict[str, Any]],
    box_visible_by_node: Mapping[str, bool],
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
    stage: ObservationStage = "initial",
) -> tuple[DialogInspection | None, int, set[str]]:
    """Inspect active visible modal dialogs via AX and Playwright, excluding collapsed modals."""
    ax_visible_dialogs = [
        n for n in raw_nodes if not n.get("ignored") and _ax_str(n.get("role")) == "dialog"
    ]
    collapsed_dialog_ids: set[str] = set()
    active_ax_dialogs: list[dict[str, Any]] = []
    for n in ax_visible_dialogs:
        nid = str(n.get("nodeId", ""))
        if not box_visible_by_node.get(nid, False):
            collapsed_dialog_ids.add(nid)
        else:
            active_ax_dialogs.append(n)

    dlg_role_loc = page.get_by_role("dialog")
    visible_matches: list[tuple[Any, Any, ShortText, Literal["native_dialog", "aria_modal"]]] = []
    for idx in range(int(dlg_role_loc.count())):
        item = dlg_role_loc.nth(idx)
        handle = item.element_handle()
        if handle is None:
            continue
        meta = page.evaluate(_VISIBLE_DIALOG_META_JS, handle)
        if not meta.get("visible"):
            _safe_dispose(handle)
            continue
        modal_kind = meta.get("modal_kind")
        if modal_kind not in ("native_dialog", "aria_modal"):
            _safe_dispose(handle)
            continue
        snap_text = item.aria_snapshot().strip()
        first_line = snap_text.splitlines()[0] if snap_text else ""
        parsed_name = _parse_aria_dialog_name(first_line)
        clean_name, err_reason = _clean_short_name(parsed_name)
        if clean_name is None:
            _safe_dispose(handle)
            for _, h, _, _ in visible_matches:
                _safe_dispose(h)
            raise BrowserBoundaryError(
                f"Open modal dialog has invalid or missing accessible name ({err_reason})",
                stage=stage,
                code="unsupported-target",
            )
        visible_matches.append((item, handle, clean_name, modal_kind))  # type: ignore[arg-type]

    visible_count = len(visible_matches)
    if visible_count > 1:
        for _, h, _, _ in visible_matches:
            _safe_dispose(h)
        raise BrowserBoundaryError(
            f"Multiple visible modal dialogs detected ({visible_count})",
            stage=stage,
            code="multiple-dialogs",
        )

    if visible_count == 0:
        return None, 0, collapsed_dialog_ids

    item, handle, dlg_name, modal_kind = visible_matches[0]
    exact_dlg_loc = page.get_by_role("dialog", name=dlg_name, exact=True)
    exact_visible = _filter_visible_locator_elements(page, exact_dlg_loc)
    exact_count = len(exact_visible)
    try:
        matches_handle = exact_count == 1 and bool(
            page.evaluate(
                "([expected, found]) => expected === found", [handle, exact_visible[0][1]]
            )
        )
    finally:
        for _, h, _ in exact_visible:
            _safe_dispose(h)
    matching_ax_names = sum(
        normalize_accessible_name(_ax_str(node.get("name"))) == dlg_name
        for node in active_ax_dialogs
    )
    if not matches_handle or matching_ax_names != 1:
        _safe_dispose(handle)
        raise BrowserBoundaryError(
            f"Dialog exact locator disagreement (count={exact_count})",
            stage=stage,
            code="multiple-dialogs" if exact_count > 1 else "unsupported-target",
        )

    active_inside = bool(
        page.evaluate(
            "(dlg) => Boolean(dlg && document.activeElement && "
            "document.activeElement !== dlg && dlg.contains(document.activeElement))",
            handle,
        )
    )
    binding = _detect_subject_binding(
        page,
        item,
        handle,
        dlg_name,
        subject_hint=subject_hint,
        known_subjects=known_subjects,
    )
    inspection = DialogInspection(
        name=dlg_name,
        modal_kind=modal_kind,
        visible_count=1,
        ax_dialog_count=len(active_ax_dialogs),
        inside_dialog=active_inside,
        subject_binding=binding,
        handle=handle,
    )
    return inspection, 1, collapsed_dialog_ids


def _locate_by_target(page: Any, target: SemanticTarget) -> tuple[int, Any]:
    """Build exact scoped Playwright role locator per Contracts and return (visible_anchor_count, button_locator)."""
    anchor = target.anchor
    if anchor is None:
        return 1, page.get_by_role("button", name=target.name, exact=True)

    if anchor.kind == "group_name":
        anchor_loc = page.get_by_role("group", name=anchor.name, exact=True)
        visible_anchors = _filter_visible_locator_elements(page, anchor_loc)
        _dispose_many([h for _, h, _ in visible_anchors])
        return len(visible_anchors), anchor_loc.get_by_role("button", name=target.name, exact=True)

    if anchor.kind == "row_header":
        anchor_loc = page.get_by_role("row").filter(
            has=page.get_by_role("rowheader", name=anchor.name, exact=True)
        )
        visible_rows = _filter_visible_locator_elements(page, anchor_loc)
        valid_row_count = 0
        for row_item, row_handle, _ in visible_rows:
            _safe_dispose(row_handle)
            rowheaders = _filter_visible_locator_elements(page, row_item.get_by_role("rowheader"))
            _dispose_many([h for _, h, _ in rowheaders])
            if len(rowheaders) != 1:
                raise BrowserBoundaryError(
                    f"Row '{anchor.name}' does not contain a unique visible rowheader",
                    stage="explore",
                    code="ambiguous-subject" if len(rowheaders) > 1 else "unsupported-target",
                )
            valid_row_count += 1
        return valid_row_count, anchor_loc.get_by_role("button", name=target.name, exact=True)

    if anchor.kind == "dialog_name":
        anchor_loc = page.get_by_role("dialog", name=anchor.name, exact=True)
        visible_dlgs = _filter_visible_locator_elements(page, anchor_loc)
        _dispose_many([h for _, h, _ in visible_dlgs])
        return len(visible_dlgs), anchor_loc.get_by_role("button", name=target.name, exact=True)

    raise BrowserBoundaryError(
        f"Unsupported anchor kind: {anchor.kind}",
        stage="explore",
        code="unsupported-target",
    )


def _walk_row_headers(
    row_node: Mapping[str, Any],
    nodes_by_id: Mapping[str, dict[str, Any]],
    box_visible_by_node: Mapping[str, bool],
) -> list[str]:
    """Return normalized names of visible non-ignored rowheaders directly within row_node."""
    headers: list[str] = []
    stack = list(row_node.get("childIds") or ())
    while stack:
        cid = stack.pop(0)
        child = nodes_by_id.get(cid)
        if child is None or child.get("ignored"):
            continue
        role = _ax_str(child.get("role"))
        if role == "row":
            continue
        if role == "rowheader":
            if box_visible_by_node.get(str(cid), False):
                headers.append(normalize_accessible_name(_ax_str(child.get("name"))))
            continue
        stack = list(child.get("childIds") or ()) + stack
    return headers


def _extract_ax_anchor_for_node(
    ax_node: Mapping[str, Any],
    nodes_by_id: Mapping[str, dict[str, Any]],
    box_visible_by_node: Mapping[str, bool],
    collapsed_dialog_ids: set[str],
    *,
    active_dialog_name: str | None = None,
) -> tuple[Anchor | None, bool, str | None]:
    """Walk AX ancestors to find nearest active modal dialog/row/group anchor.

    Returns `(anchor, inside_visible_dialog, unsupported_reason)`.
    """
    cur_id = ax_node.get("parentId")
    visited: set[str] = set()
    first_row_or_group: Anchor | None = None
    first_structural_err: str | None = None
    enclosing_dialog: Anchor | None = None

    while isinstance(cur_id, str) and cur_id not in visited:
        visited.add(cur_id)
        if cur_id in collapsed_dialog_ids:
            return None, False, "inside-hidden-dialog"
        parent = nodes_by_id.get(cur_id)
        if parent is None:
            break
        role = _ax_str(parent.get("role"))
        if not parent.get("ignored"):
            if role == "dialog":
                if not box_visible_by_node.get(cur_id, False):
                    return None, False, "inside-hidden-dialog"
                clean_dlg, err = _clean_short_name(_ax_str(parent.get("name")))
                props = _ax_props(parent)
                is_modal_node = bool(props.get("modal")) or (
                    active_dialog_name is not None and clean_dlg == active_dialog_name
                )
                if is_modal_node:
                    if clean_dlg is None:
                        return None, True, f"dialog-{err}"
                    enclosing_dialog = Anchor(kind="dialog_name", name=clean_dlg)
                    break
            if first_row_or_group is None and first_structural_err is None:
                if role == "row" and box_visible_by_node.get(cur_id, False):
                    rowheaders = _walk_row_headers(parent, nodes_by_id, box_visible_by_node)
                    if len(rowheaders) > 1:
                        first_structural_err = "multiple-rowheaders-in-row"
                    elif len(rowheaders) == 1:
                        clean_rh, err = _clean_short_name(rowheaders[0])
                        if clean_rh is None:
                            first_structural_err = f"rowheader-{err}"
                        else:
                            first_row_or_group = Anchor(kind="row_header", name=clean_rh)
                elif role == "group" and box_visible_by_node.get(cur_id, False):
                    clean_grp, err = _clean_short_name(_ax_str(parent.get("name")))
                    if clean_grp is None:
                        first_structural_err = f"group-{err}"
                    else:
                        first_row_or_group = Anchor(kind="group_name", name=clean_grp)
        cur_id = parent.get("parentId")

    if enclosing_dialog is not None:
        return enclosing_dialog, True, None
    if first_structural_err is not None:
        return None, False, first_structural_err
    return first_row_or_group, False, None


def _build_focus_probe(
    page: Any,
    *,
    raw_probe: Mapping[str, Any],
    control_targets: Sequence[SemanticTarget],
    dialog: DialogInspection | None,
) -> FocusProbeResult:
    in_shadow = bool(raw_probe["in_shadow_root"])
    unsupported_active = False
    if in_shadow:
        active_val: SemanticTarget | SentinelKind = "other"
        unsupported_active = True
    elif raw_probe["active_is_null"]:
        active_val = "none"
    elif raw_probe["active_is_body"]:
        active_val = "body"
    elif 0 <= int(raw_probe["matched_index"]) < len(control_targets):
        active_val = control_targets[int(raw_probe["matched_index"])]
    else:
        active_val = "other"

    return FocusProbeResult(
        active=active_val,
        unsupported_active=unsupported_active,
        in_shadow_root=in_shadow,
        frame_count=len(page.frames),
        doc_connected=bool(raw_probe["doc_connected"]),
        ready_state=str(raw_probe["ready_state"]),
        active_connected=bool(raw_probe["active_connected"]),
        active_tag=str(raw_probe["active_tag"]),
        active_aria_selected=bool(raw_probe["active_aria_selected"]),
        dialog=dialog.name if dialog is not None else None,
        inside_dialog=bool(dialog is not None and raw_probe["inside_dialog"]),
        subject_binding=dialog.subject_binding if dialog is not None else None,
        visible_dialog_count=dialog.visible_count if dialog is not None else 0,
    )


def _compute_ax_matches_for_target(
    target: SemanticTarget,
    ax_buttons: Sequence[tuple[SemanticTarget, bool, bool]],
) -> int:
    if target.anchor is not None:
        return sum(1 for t, _, _ in ax_buttons if t == target)
    return sum(1 for t, _, _ in ax_buttons if t.name == target.name)


def _collect_live_controls(
    page: Any,
    *,
    raw_nodes: Sequence[dict[str, Any]],
    nodes_by_id: Mapping[str, dict[str, Any]],
    box_visible_by_node: Mapping[str, bool],
    collapsed_dialog_ids: set[str],
    dialog: DialogInspection | None,
    stage: ObservationStage,
) -> tuple[
    list[tuple[ObservedControlRecord, Any]],
    list[tuple[ObservedControlRecord, Any]],
    list[UnsupportedTargetRecord],
]:
    """Enumerate visible AX buttons, cross-check exact Playwright locators, and return live pairs."""
    ax_buttons: list[tuple[SemanticTarget, bool, bool]] = []
    unsupported: list[UnsupportedTargetRecord] = []

    for node in raw_nodes:
        if node.get("ignored"):
            continue
        role = _ax_str(node.get("role"))
        if role != "button":
            continue
        nid = str(node.get("nodeId", ""))
        if not box_visible_by_node.get(nid, False):
            continue

        raw_name = _ax_str(node.get("name"))
        clean_name, name_err = _clean_short_name(raw_name)
        if clean_name is None:
            preview = sanitize_summary(raw_name, max_len=32) or "<unnamed>"
            unsupported.append(
                UnsupportedTargetRecord(
                    reason=name_err or "invalid-name",
                    raw_role="button",
                    label_preview=preview,
                )
            )
            continue

        anchor, inside_dlg, anchor_err = _extract_ax_anchor_for_node(
            node,
            nodes_by_id,
            box_visible_by_node,
            collapsed_dialog_ids,
            active_dialog_name=dialog.name if dialog is not None else None,
        )
        if anchor_err == "inside-hidden-dialog":
            continue
        if stage == "open" and not inside_dlg:
            continue
        if anchor_err is not None:
            unsupported.append(
                UnsupportedTargetRecord(
                    reason=anchor_err,
                    raw_role="button",
                    label_preview=clean_name,
                )
            )
            continue

        props = _ax_props(node)
        ax_disabled = bool(props.get("disabled", False))
        ax_buttons.append(
            (SemanticTarget(role="button", name=clean_name, anchor=anchor), inside_dlg, ax_disabled)
        )

    unique_targets: list[SemanticTarget] = []
    seen_targets: set[SemanticTarget] = set()
    for target, _, _ in ax_buttons:
        if target not in seen_targets:
            seen_targets.add(target)
            unique_targets.append(target)

    # Resolve anchored targets first so unanchored targets share ambiguity count without duplicating handles
    ordered_targets = [t for t in unique_targets if t.anchor is not None] + [
        t for t in unique_targets if t.anchor is None
    ]

    raw_enabled_pairs: list[tuple[ObservedControlRecord, Any]] = []
    raw_disabled_pairs: list[tuple[ObservedControlRecord, Any]] = []
    claimed_handles: list[Any] = []

    for target in ordered_targets:
        ax_count = _compute_ax_matches_for_target(target, ax_buttons)
        try:
            anchor_count, btn_loc = _locate_by_target(page, target)
        except BrowserBoundaryError as exc:
            unsupported.append(
                UnsupportedTargetRecord(
                    reason=exc.failure.code,
                    raw_role="button",
                    label_preview=target.name,
                )
            )
            continue

        pw_matches = _filter_visible_locator_elements(page, btn_loc)
        pw_count = len(pw_matches)
        if pw_count == 0:
            _dispose_many([h for _, h, _ in pw_matches])
            continue
        if pw_count != ax_count:
            _dispose_many([h for _, h, _ in pw_matches])
            unsupported.append(
                UnsupportedTargetRecord(
                    reason="ax-locator-count-mismatch",
                    raw_role="button",
                    label_preview=target.name,
                )
            )
            continue

        for _, handle, enabled in pw_matches:
            if target.anchor is None and claimed_handles:
                is_already_claimed = bool(
                    page.evaluate(
                        "(args) => args[1].some((c) => c === args[0])",
                        [handle, claimed_handles],
                    )
                )
                if is_already_claimed:
                    _safe_dispose(handle)
                    continue
            claimed_handles.append(handle)
            rec = ObservedControlRecord(
                id=_new_token("c", 5),
                target=target,
                visible=True,
                enabled=enabled,
                focused=False,
                matches=pw_count,
                anchor_matches=max(1, anchor_count),
                aria_selected=False,
            )
            if enabled:
                raw_enabled_pairs.append((rec, handle))
            else:
                raw_disabled_pairs.append((rec, handle))

    # Ground activeElement and aria-selected via one fixed read-only DOM probe
    all_pairs = raw_enabled_pairs + raw_disabled_pairs
    all_handles = [handle for _, handle in all_pairs]
    raw_probe = page.evaluate(
        _ACTIVE_PROBE_JS,
        [dialog.handle if dialog is not None else None, all_handles],
    )
    matched_idx = int(raw_probe["matched_index"])

    aria_flags: list[bool] = (
        list(
            page.evaluate(
                "(els) => els.map((e) => Boolean(e && e.getAttribute && e.getAttribute('aria-selected') === 'true'))",
                all_handles,
            )
        )
        if all_handles
        else []
    )

    updated_enabled: list[tuple[ObservedControlRecord, Any]] = []
    updated_disabled: list[tuple[ObservedControlRecord, Any]] = []
    for idx, (rec, handle) in enumerate(all_pairs):
        is_focused = bool(idx == matched_idx and not raw_probe["in_shadow_root"])
        is_aria_sel = bool(aria_flags[idx]) if idx < len(aria_flags) else False
        updated = rec.model_copy(
            update={"focused": is_focused, "aria_selected": is_aria_sel},
        )
        if updated.enabled:
            updated_enabled.append((updated, handle))
        else:
            updated_disabled.append((updated, handle))

    return updated_enabled, updated_disabled, unsupported


def _paginate_controls(
    *,
    records: Sequence[ObservedControlRecord],
    snapshot_id: Token,
    stage: ObservationStage,
    focus_probe: FocusProbeResult,
    caps: RuntimeCaps,
    page_size: int,
    reserve_trace_id: bool,
) -> tuple[
    tuple[BrowserObservation, ...],
    tuple[tuple[Token, int], ...],
    tuple[ObservedControlRecord, ...],
    list[UnsupportedTargetRecord],
]:
    """Pack eligible ControlObservations into immutable pages strictly within 960-byte cap."""
    trace_stub = _TRACE_RESERVE_TOKEN if reserve_trace_id else None

    def _fits(obs: BrowserObservation) -> bool:
        env = ToolSuccessEnvelope(ok=True, obs=obs, trace_id=trace_stub)
        return len(canonical_json_bytes(env)) <= caps.max_tool_payload_bytes

    def _make_page(
        page_controls: Sequence[ControlObservation],
        *,
        obs_id: Token,
        next_cursor: Token | None,
    ) -> BrowserObservation:
        return BrowserObservation(
            obs_id=obs_id,
            snapshot_id=snapshot_id,
            stage=stage,
            controls=tuple(page_controls),
            active=focus_probe.active,
            dialog=focus_probe.dialog,
            subject_binding=focus_probe.subject_binding,
            inside_dialog=focus_probe.inside_dialog,
            next_cursor=next_cursor,
            complete=next_cursor is None,
        )

    # First filter out any individual control that alone exceeds the 960-byte envelope
    fit_records: list[ObservedControlRecord] = []
    oversized: list[UnsupportedTargetRecord] = []
    for rec in records:
        probe_obs = _make_page(
            (rec.to_contract(),),
            obs_id=_new_token("obs"),
            next_cursor=_new_token("cur"),
        )
        if not _fits(probe_obs):
            oversized.append(
                UnsupportedTargetRecord(
                    reason="oversized-control-payload",
                    raw_role=rec.target.role,
                    label_preview=rec.target.name,
                )
            )
            continue
        fit_records.append(rec)

    if not fit_records:
        single = _make_page((), obs_id=_new_token("obs"), next_cursor=None)
        if not _fits(single):
            raise BrowserBoundaryError(
                "Empty BrowserObservation exceeds max_tool_payload_bytes",
                stage=stage,
                code="scope-denied",
            )
        return (single,), (), (), oversized

    # Partition fit_records greedily into chunks honoring both page_size and byte ceiling
    chunks: list[list[ObservedControlRecord]] = []
    idx = 0
    while idx < len(fit_records):
        chunk: list[ObservedControlRecord] = []
        has_more_after = False
        while idx < len(fit_records) and len(chunk) < page_size:
            candidate_chunk = chunk + [fit_records[idx]]
            will_have_more = (idx + 1) < len(fit_records)
            probe = _make_page(
                [c.to_contract() for c in candidate_chunk],
                obs_id=_new_token("obs"),
                next_cursor=_new_token("cur") if will_have_more else None,
            )
            if _fits(probe):
                chunk = candidate_chunk
                idx += 1
                has_more_after = will_have_more
            else:
                if not chunk:
                    # Single item did not fit cleanly
                    idx += 1
                break
        if chunk:
            chunks.append(chunk)
        elif has_more_after:
            break

    pages: list[BrowserObservation] = []
    cursor_bindings: list[tuple[Token, int]] = []
    page_cursors: list[Token | None] = []
    for p_idx in range(len(chunks)):
        if p_idx + 1 < len(chunks):
            cur_tok = _new_token("cur")
            page_cursors.append(cur_tok)
            cursor_bindings.append((cur_tok, p_idx + 1))
        else:
            page_cursors.append(None)

    for p_idx, chunk in enumerate(chunks):
        obs = _make_page(
            [c.to_contract() for c in chunk],
            obs_id=_new_token("obs"),
            next_cursor=page_cursors[p_idx],
        )
        pages.append(obs)

    return tuple(pages), tuple(cursor_bindings), tuple(fit_records), oversized


# ---------------------------------------------------------------------------
# Public Entrypoints: resolve, snapshot, probe_focus, check_focus_identity
# ---------------------------------------------------------------------------


def probe_focus(
    page: Any,
    *,
    control_handles: Sequence[Any] = (),
    control_targets: Sequence[SemanticTarget] = (),
    dialog_handle: Any | None = None,
    dialog_name: ShortText | None = None,
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> FocusProbeResult:
    """Run read-only DOM focus & dialog containment probe grounded against supplied handles."""
    if len(control_handles) != len(control_targets):
        raise ValueError("control_handles and control_targets must have equal length")
    _assert_single_document(page, stage="initial")

    inspected_dialog: DialogInspection | None = None
    owns_dialog_handle = False
    if dialog_handle is None or dialog_name is None:
        raw_nodes, _, box_vis = _extract_ax_tree(page, caps=caps, stage="initial")
        inspected_dialog, _, _ = _inspect_visible_dialogs(
            page,
            raw_nodes=raw_nodes,
            box_visible_by_node=box_vis,
            subject_hint=subject_hint,
            known_subjects=known_subjects,
            stage="initial",
        )
        owns_dialog_handle = inspected_dialog is not None
        dlg_h = inspected_dialog.handle if inspected_dialog is not None else None
    else:
        dlg_h = dialog_handle

    try:
        raw_probe = page.evaluate(_ACTIVE_PROBE_JS, [dlg_h, list(control_handles)])
        if inspected_dialog is None and dialog_handle is not None and dialog_name is not None:
            inspected_dialog = DialogInspection(
                name=dialog_name,
                modal_kind="native_dialog",
                visible_count=1,
                ax_dialog_count=1,
                inside_dialog=bool(raw_probe["inside_dialog"]),
                subject_binding=None,
                handle=dialog_handle,
            )
        return _build_focus_probe(
            page,
            raw_probe=raw_probe,
            control_targets=control_targets,
            dialog=inspected_dialog,
        )
    finally:
        if owns_dialog_handle and inspected_dialog is not None:
            inspected_dialog.dispose()


def resolve(
    page: Any,
    target: SemanticTarget,
    *,
    stage: ObservationStage | Literal["auto"] = "auto",
    caps: RuntimeCaps = DEFAULT_CAPS,
    require_enabled: bool = True,
) -> ResolvedTarget:
    """Resolve one exact SemanticTarget uniquely using AX count parity and Playwright locators."""
    if not isinstance(target, SemanticTarget):
        raise ContractValidationError(
            "target must be a SemanticTarget",
            stage="validate",
            code="invalid-input",
        )
    if normalize_accessible_name(target.name) != target.name:
        raise ContractValidationError(
            "SemanticTarget name must be whitespace-normalized",
            stage="validate",
            code="unsupported-target",
        )
    if target.anchor is not None and (
        normalize_accessible_name(target.anchor.name) != target.anchor.name
    ):
        raise ContractValidationError(
            "SemanticTarget anchor name must be whitespace-normalized",
            stage="validate",
            code="unsupported-target",
        )

    eff_stage_err: ObservationStage = "open" if stage == "open" else "initial"
    _assert_single_document(page, stage=eff_stage_err)

    raw_nodes, nodes_by_id, box_vis = _extract_ax_tree(page, caps=caps, stage=eff_stage_err)
    dialog, visible_dlg_count, collapsed_ids = _inspect_visible_dialogs(
        page,
        raw_nodes=raw_nodes,
        box_visible_by_node=box_vis,
        stage=eff_stage_err,
    )
    try:
        resolved_stage: ObservationStage = (
            ("open" if visible_dlg_count == 1 else "initial") if stage == "auto" else stage
        )
        if resolved_stage != "open" and visible_dlg_count:
            raise BrowserBoundaryError(
                "Cannot resolve a background control while a modal is open",
                stage=resolved_stage,
                code="preexisting-dialog" if resolved_stage == "initial" else "dialog-not-closed",
            )
        if resolved_stage == "open" and visible_dlg_count == 0:
            raise BrowserBoundaryError(
                "No visible modal dialog is open",
                stage="open",
                code="dialog-not-open",
            )
        if target.anchor is not None and target.anchor.kind == "dialog_name":
            if dialog is None:
                raise BrowserBoundaryError(
                    f"Modal dialog '{target.anchor.name}' is not visibly open",
                    stage="open",
                    code="dialog-not-open",
                )
            if dialog.name != target.anchor.name:
                raise BrowserBoundaryError(
                    f"Target dialog '{target.anchor.name}' does not match open '{dialog.name}'",
                    stage=resolved_stage,
                    code="target-missing",
                )
        elif resolved_stage == "open" and dialog is not None:
            raise BrowserBoundaryError(
                "Target outside active modal cannot be resolved in open stage",
                stage="open",
                code="target-missing",
            )

        # Collect AX counts cleanly
        ax_buttons: list[tuple[SemanticTarget, bool, bool]] = []
        for node in raw_nodes:
            if node.get("ignored") or _ax_str(node.get("role")) != "button":
                continue
            nid = str(node.get("nodeId", ""))
            if not box_vis.get(nid, False):
                continue
            clean_name, _ = _clean_short_name(_ax_str(node.get("name")))
            if clean_name is None:
                continue
            anchor, inside_dlg, anchor_err = _extract_ax_anchor_for_node(
                node,
                nodes_by_id,
                box_vis,
                collapsed_ids,
                active_dialog_name=dialog.name if dialog is not None else None,
            )
            if anchor_err is not None:
                continue
            ax_buttons.append(
                (SemanticTarget(role="button", name=clean_name, anchor=anchor), inside_dlg, False)
            )

        ax_count = _compute_ax_matches_for_target(target, ax_buttons)
        anchor_count, btn_loc = _locate_by_target(page, target)
        if anchor_count == 0:
            raise BrowserBoundaryError(
                f"Target anchor not visible: {target.name}",
                stage=resolved_stage,
                code="target-missing",
            )
        if anchor_count > 1:
            raise BrowserBoundaryError(
                f"Target anchor matched multiple elements ({anchor_count})",
                stage=resolved_stage,
                code="ambiguous-subject",
            )

        pw_matches = _filter_visible_locator_elements(page, btn_loc)
        pw_count = len(pw_matches)
        if pw_count == 0:
            _dispose_many([h for _, h, _ in pw_matches])
            code: FailureCode = "target-missing" if ax_count == 0 else "unsupported-target"
            raise BrowserBoundaryError(
                f"Target control not visible or missing: {target.name}",
                stage=resolved_stage,
                code=code,
            )
        if pw_count > 1 or ax_count > 1:
            _dispose_many([h for _, h, _ in pw_matches])
            raise BrowserBoundaryError(
                f"Ambiguous target matched {max(pw_count, ax_count)} controls",
                stage=resolved_stage,
                code="ambiguous-subject",
            )
        if pw_count != ax_count:
            _dispose_many([h for _, h, _ in pw_matches])
            raise BrowserBoundaryError(
                f"AX count ({ax_count}) disagrees with Playwright locator ({pw_count})",
                stage=resolved_stage,
                code="unsupported-target",
            )

        _, handle, enabled = pw_matches[0]
        if require_enabled and not enabled:
            _safe_dispose(handle)
            raise BrowserBoundaryError(
                f"Target control '{target.name}' is visible but disabled",
                stage=resolved_stage,
                code="unsupported-target",
            )

        raw_probe = page.evaluate(
            _ACTIVE_PROBE_JS,
            [dialog.handle if dialog is not None else None, [handle]],
        )
        focused = bool(raw_probe["matched_index"] == 0 and not raw_probe["in_shadow_root"])
        inside_dlg = bool(
            dialog is not None and target.anchor and target.anchor.kind == "dialog_name"
        )

        return ResolvedTarget(
            target=target,
            handle=handle,
            ax_matches=ax_count,
            locator_matches=pw_count,
            anchor_matches=anchor_count,
            visible=True,
            enabled=enabled,
            focused=focused,
            inside_dialog=inside_dlg,
        )
    finally:
        if dialog is not None:
            dialog.dispose()


def check_focus_identity(
    page: Any,
    resolved: ResolvedTarget,
    *,
    stage: ObservationStage | Literal["auto"] = "auto",
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> FocusIdentityCheck:
    """Compare original DOM element handle identity independently of semantic descriptor."""
    connected = resolved.is_connected(page)
    same_handle = resolved.is_same_element(page)

    probe = probe_focus(
        page,
        control_handles=([resolved.handle] if connected else ()),
        control_targets=([resolved.target] if connected else ()),
        caps=caps,
    )
    active_semantic = probe.active
    matches_semantic = False
    if same_handle:
        active_semantic = resolved.target
        matches_semantic = True
    elif not probe.unsupported_active and not probe.in_shadow_root:
        # Check if a distinct newly mounted element with the same semantic target holds focus
        try:
            fresh = resolve(page, resolved.target, stage=stage, caps=caps, require_enabled=False)
            try:
                if fresh.focused:
                    active_semantic = fresh.target
                    matches_semantic = True
            finally:
                fresh.dispose()
        except BrowserBoundaryError:
            pass

    return FocusIdentityCheck(
        handle_connected=connected,
        matches_handle=same_handle,
        active_semantic=active_semantic,
        matches_semantic=matches_semantic,
        unsupported_active=probe.unsupported_active,
    )


def snapshot(
    page: Any,
    *,
    stage: ObservationStage | Literal["auto"] = "auto",
    cache: SnapshotCache | None = None,
    attempt_id: Token | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
    page_size: int | None = None,
    subject_hint: str | None = None,
    known_subjects: Collection[str] = (),
    include_disabled: bool = False,
    reserve_trace_id: bool = True,
) -> SnapshotCapture:
    """Inspect current page via Chromium AX + scoped Playwright locators into bounded pages."""
    active_cache = cache if cache is not None else SnapshotCache(attempt_id=attempt_id)
    if attempt_id is not None and attempt_id != active_cache.attempt_id:
        raise PolicyViolationError(
            "SnapshotCache attempt_id does not match requested attempt_id",
            stage="explore",
            code="stale-ref",
        )

    eff_stage_err: ObservationStage = "initial" if stage == "auto" else stage
    _assert_single_document(page, stage=eff_stage_err)

    raw_nodes, nodes_by_id, box_vis = _extract_ax_tree(page, caps=caps, stage=eff_stage_err)
    dialog, visible_dlg_count, collapsed_ids = _inspect_visible_dialogs(
        page,
        raw_nodes=raw_nodes,
        box_visible_by_node=box_vis,
        subject_hint=subject_hint,
        known_subjects=known_subjects,
        stage=eff_stage_err,
    )

    try:
        if stage == "auto":
            actual_stage: ObservationStage = "open" if visible_dlg_count == 1 else "initial"
        else:
            actual_stage = stage
            if actual_stage == "initial" and visible_dlg_count > 0:
                raise BrowserBoundaryError(
                    "Preexisting open modal dialog detected in initial stage",
                    stage="initial",
                    code="preexisting-dialog",
                )
            if actual_stage == "closed" and visible_dlg_count > 0:
                raise BrowserBoundaryError(
                    "Modal dialog failed to close",
                    stage="closed",
                    code="dialog-not-closed",
                )
            if actual_stage == "open" and visible_dlg_count == 0:
                raise BrowserBoundaryError(
                    "Expected visible modal dialog in open stage",
                    stage="open",
                    code="dialog-not-open",
                )

        enabled_pairs, disabled_pairs, unsupported = _collect_live_controls(
            page,
            raw_nodes=raw_nodes,
            nodes_by_id=nodes_by_id,
            box_visible_by_node=box_vis,
            collapsed_dialog_ids=collapsed_ids,
            dialog=dialog,
            stage=actual_stage,
        )

        # Select candidates according to include_disabled; enforce eligible cap & 64 KiB private cap
        candidate_pairs = (enabled_pairs + disabled_pairs) if include_disabled else enabled_pairs
        disabled_records = tuple(rec for rec, _ in disabled_pairs)
        kept_pairs: list[tuple[ObservedControlRecord, Any]] = []
        truncated = False
        cumulative_private_bytes = 0

        for idx, (rec, handle) in enumerate(candidate_pairs):
            if idx >= caps.max_eligible_controls:
                truncated = True
                _safe_dispose(handle)
                continue
            item_bytes = len(canonical_json_bytes(rec))
            if cumulative_private_bytes + item_bytes > caps.max_private_observation_bytes:
                truncated = True
                _safe_dispose(handle)
                continue
            cumulative_private_bytes += item_bytes
            kept_pairs.append((rec, handle))

        if not include_disabled:
            _dispose_many([h for _, h in disabled_pairs])

        all_probe_handles = [h for _, h in kept_pairs]
        all_probe_targets = [rec.target for rec, _ in kept_pairs]
        raw_probe = page.evaluate(
            _ACTIVE_PROBE_JS,
            [dialog.handle if dialog is not None else None, all_probe_handles],
        )
        focus_probe = _build_focus_probe(
            page,
            raw_probe=raw_probe,
            control_targets=all_probe_targets,
            dialog=dialog,
        )

        eff_page_size = caps.max_controls_per_page
        if page_size is not None:
            if page_size < 1 or page_size > caps.max_controls_per_page:
                raise PolicyViolationError(
                    f"Requested page_size {page_size} outside 1..{caps.max_controls_per_page}",
                    stage="explore",
                    code="scope-denied",
                )
            eff_page_size = page_size

        snapshot_id = _new_token("snap")
        pages, cursor_bindings, emitted_records, oversized = _paginate_controls(
            records=[rec for rec, _ in kept_pairs],
            snapshot_id=snapshot_id,
            stage=actual_stage,
            focus_probe=focus_probe,
            caps=caps,
            page_size=eff_page_size,
            reserve_trace_id=reserve_trace_id,
        )
        unsupported.extend(oversized)

        emitted_ids = {rec.id for rec in emitted_records}
        handles_by_id: dict[str, Any] = {}
        for rec, handle in kept_pairs:
            if rec.id in emitted_ids:
                handles_by_id[rec.id] = handle
            else:
                _safe_dispose(handle)

        active_cache.register(
            snapshot_id=snapshot_id,
            stage=actual_stage,
            page_size=eff_page_size,
            pages=pages,
            cursor_bindings=cursor_bindings,
            controls=emitted_records,
            unsupported_controls=tuple(unsupported),
            ax_node_count=len(raw_nodes),
            truncated=truncated,
        )

        dlg_handle = dialog.handle if dialog is not None else None
        dialog = None  # ownership moved to SnapshotCapture.dialog_handle

        return SnapshotCapture(
            snapshot_id=snapshot_id,
            obs_id=pages[0].obs_id,
            stage=actual_stage,
            observation=pages[0],
            pages=pages,
            controls=emitted_records,
            disabled_controls=disabled_records,
            unsupported_controls=tuple(unsupported),
            ax_node_count=len(raw_nodes),
            truncated=truncated,
            focus_probe=focus_probe,
            cache=active_cache,
            handles_by_id=MappingProxyType(handles_by_id),
            dialog_handle=dlg_handle,
        )
    except Exception:
        if dialog is not None:
            dialog.dispose()
        raise
