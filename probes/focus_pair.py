"""Step 1.3 independent browser differential probe for modal keyboard focus return."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Any, Literal

from playwright.sync_api import (
    Browser,
    ElementHandle,
    Error,
    JSHandle,
    Page,
    Route,
    sync_playwright,
)

ROOT: Path = Path(__file__).resolve().parents[1]
CANDIDATE_FIXTURE: Path = ROOT / "fixtures/dev/probe/focus_candidate.html"
REFERENCE_FIXTURE: Path = ROOT / "fixtures/dev/probe/focus_reference.html"
PROBE_URL: str = "http://focuswitness.test/bookings"
EVIDENCE_DIR: Path = ROOT / "evidence/feasibility/B"
DEFAULT_ROWS: tuple[str, str] = ("Alpha", "Delta")
MAX_TABS: int = 12
STAGE_WAIT_MS: int = 2000
SETTLE_WINDOW_MS: int = 200
SETTLE_SAMPLE_INTERVAL_MS: int = 25
SETTLE_STABLE_TAIL_MS: int = 100

_DEFAULT_TBODY_ROWS = (
    '      <tr><th scope="row">Alpha</th><td><button type="button">Edit</button></td></tr>\n'
    '      <tr><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>'
)
_SWAPPED_TBODY_ROWS = (
    '      <tr><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>\n'
    '      <tr><th scope="row">Alpha</th><td><button type="button">Edit</button></td></tr>'
)
_ROWHEADER_RE = re.compile(r'^-\s+rowheader\s+"([^"]+)"(?:\s+\[[^\]]+\])*$')
_BUTTON_RE = re.compile(r'^-\s+button\s+"([^"]+)"(?:\s+\[[^\]]+\])*$')
_DIALOG_RE = re.compile(r'^-\s+dialog\s+"([^"]+)"(?:\s+\[[^\]]+\])*')


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _utc_now_rfc3339() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _fixture_path(build_role: Literal["candidate", "reference"]) -> Path:
    if build_role == "candidate":
        return CANDIDATE_FIXTURE
    if build_role == "reference":
        return REFERENCE_FIXTURE
    raise ValueError(f"Unsupported build_role: {build_role!r}")


def render_fixture_html(
    build_role: Literal["candidate", "reference"],
    rows: tuple[str, str] = DEFAULT_ROWS,
    block_open: bool = False,
) -> str:
    """Render the candidate or reference fixture HTML with optional row swap or open block."""
    fixture_path = _fixture_path(build_role)
    if (
        not isinstance(rows, tuple)
        or len(rows) != 2
        or any(
            not isinstance(item, str) or not item.strip() or item != item.strip() for item in rows
        )
        or len(set(rows)) != 2
        or set(rows) != set(DEFAULT_ROWS)
    ):
        raise ValueError(f"Unsupported rows tuple: {rows!r}")

    html = fixture_path.read_text(encoding="utf-8")
    if rows == DEFAULT_ROWS and not block_open:
        return html

    if rows == ("Delta", "Alpha"):
        if html.count(_DEFAULT_TBODY_ROWS) != 1:
            raise ValueError("Fixture table rows block did not match expected markup.")
        html = html.replace(_DEFAULT_TBODY_ROWS, _SWAPPED_TBODY_ROWS, 1)

    if block_open:
        target_call = "dialog.showModal();"
        if html.count(target_call) != 1:
            raise ValueError("Fixture dialog.showModal() call did not match expected markup.")
        html = html.replace(target_call, "return;", 1)

    return html


def _resolve_table_controls(
    page: Page,
) -> tuple[list[str], list[tuple[ElementHandle, dict[str, Any]]], dict[str, ElementHandle]]:
    """Resolve booking row Edit buttons strictly via Playwright role/AX locators."""
    table = page.get_by_role("table", name="Bookings", exact=True)
    if table.count() != 1:
        raise ValueError(f"Expected exactly 1 Bookings table, found {table.count()}.")

    row_order: list[str] = []
    entries: list[tuple[ElementHandle, dict[str, Any]]] = []
    by_row: dict[str, ElementHandle] = {}

    for row_loc in table.get_by_role("row").all():
        header_loc = row_loc.get_by_role("rowheader")
        button_loc = row_loc.get_by_role("button", name="Edit", exact=True)
        if header_loc.count() != 1 or button_loc.count() != 1:
            raise ValueError("Unexpected row structure in Bookings table.")

        header_match = _ROWHEADER_RE.fullmatch(header_loc.aria_snapshot().strip())
        button_match = _BUTTON_RE.fullmatch(button_loc.aria_snapshot().strip())
        if header_match is None or button_match is None or button_match[1] != "Edit":
            raise ValueError("Unexpected accessible name or role in Bookings table.")

        row_name = header_match[1]
        if row_name in by_row:
            raise ValueError(f"Duplicate rowheader {row_name!r} in Bookings table.")

        scoped_button = (
            table.get_by_role("row")
            .filter(has=page.get_by_role("rowheader", name=row_name, exact=True))
            .get_by_role("button", name="Edit", exact=True)
        )
        if scoped_button.count() != 1:
            raise ValueError(f"Row {row_name!r} Edit button did not resolve uniquely.")
        if not scoped_button.is_visible() or not scoped_button.is_enabled():
            raise ValueError(f"Row {row_name!r} Edit button is not visible and enabled.")

        handle = scoped_button.element_handle()
        if handle is None:
            raise ValueError(f"Missing DOM handle for {row_name!r} Edit button.")

        row_order.append(row_name)
        by_row[row_name] = handle
        entries.append((handle, {"role": "button", "name": "Edit", "context": row_name}))

    return row_order, entries, by_row


def _count_visible_dialogs(page: Page) -> tuple[int, int]:
    """Return (ax_dialog_count, dom_visible_dialog_count)."""
    ax_count = page.get_by_role("dialog").count()
    dom_count = int(
        page.evaluate(
            """() => {
              const nodes = Array.from(document.querySelectorAll('dialog, [role="dialog"]'));
              return nodes.filter((el) => {
                if (el.tagName === 'DIALOG' && !el.hasAttribute('open')) return false;
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden') return false;
                const rect = el.getBoundingClientRect();
                return rect.width > 0 && rect.height > 0;
              }).length;
            }"""
        )
    )
    return ax_count, dom_count


def _resolve_open_dialog(
    page: Page,
    expected_subject: str,
) -> tuple[ElementHandle, str, str | None, bool, list[tuple[ElementHandle, dict[str, Any]]]]:
    """Inspect the single open modal via AX role locators and bind inner controls."""
    dialog_loc = page.get_by_role("dialog")
    if dialog_loc.count() != 1 or not dialog_loc.is_visible():
        raise ValueError("Expected exactly one visible dialog.")

    snap_lines = [line.strip() for line in dialog_loc.aria_snapshot().splitlines() if line.strip()]
    dialog_match = _DIALOG_RE.match(snap_lines[0]) if snap_lines else None
    if dialog_match is None:
        raise ValueError("Open dialog lacks an accessible name.")
    dialog_name = dialog_match[1]

    if page.get_by_role("dialog", name=dialog_name, exact=True).count() != 1:
        raise ValueError(f"Dialog name {dialog_name!r} did not resolve uniquely.")

    subject_loc = dialog_loc.get_by_role("heading", name=expected_subject, exact=True)
    dialog_subject: str | None = None
    if subject_loc.count() == 1 and subject_loc.is_visible():
        text = subject_loc.inner_text().strip()
        if text == expected_subject:
            dialog_subject = text

    dialog_handle = dialog_loc.element_handle()
    if dialog_handle is None:
        raise ValueError("Missing DOM handle for open dialog.")

    focus_inside = bool(
        page.evaluate(
            """(dlg) => {
              const active = document.activeElement;
              return Boolean(dlg && active && active !== dlg && dlg.contains(active));
            }""",
            dialog_handle,
        )
    )

    inner_controls: list[tuple[ElementHandle, dict[str, Any]]] = []
    for btn_loc in dialog_loc.get_by_role("button").all():
        btn_match = _BUTTON_RE.fullmatch(btn_loc.aria_snapshot().strip())
        if btn_match is None:
            continue
        btn_handle = btn_loc.element_handle()
        if btn_handle is not None:
            inner_controls.append(
                (btn_handle, {"role": "button", "name": btn_match[1], "context": dialog_name})
            )

    return dialog_handle, dialog_name, dialog_subject, focus_inside, inner_controls


def _observe_active_state(
    page: Page,
    control_entries: list[tuple[ElementHandle, dict[str, Any]]],
    *,
    invoker_handle: ElementHandle | JSHandle | None = None,
    dialog_handle: ElementHandle | None = None,
) -> dict[str, Any]:
    """Read document/focus/dialog state and ground activeElement against AX-verified handles."""
    handles: list[Any] = [invoker_handle, dialog_handle]
    handles.extend(handle for handle, _ in control_entries)
    raw = page.evaluate(
        """(args) => {
          const [invoker, dlg, ...controls] = args;
          const active = document.activeElement;
          const dialogs = Array.from(document.querySelectorAll('dialog, [role="dialog"]')).filter(
            (el) => {
              if (el.tagName === 'DIALOG' && !el.hasAttribute('open')) return false;
              const style = window.getComputedStyle(el);
              if (style.display === 'none' || style.visibility === 'hidden') return false;
              const rect = el.getBoundingClientRect();
              return rect.width > 0 && rect.height > 0;
            }
          );
          let matchedIndex = -1;
          for (let i = 0; i < controls.length; i += 1) {
            if (active && active === controls[i]) {
              matchedIndex = i;
              break;
            }
          }
          return {
            ready_state: document.readyState,
            doc_connected: document.isConnected,
            active_is_null: active === null,
            active_is_body: active === document.body,
            active_connected: Boolean(active && active.isConnected),
            invoker_connected: invoker ? Boolean(invoker.isConnected) : null,
            matches_invoker: invoker ? active === invoker : null,
            matched_index: matchedIndex,
            dialog_visible_count: dialogs.length,
            focus_inside_dialog: Boolean(
              dlg &&
              (dlg.tagName !== 'DIALOG' || dlg.hasAttribute('open')) &&
              active &&
              active !== dlg &&
              dlg.contains(active)
            ),
          };
        }""",
        handles,
    )

    if raw["active_is_null"]:
        active_identity = {"role": "none", "name": None, "context": None}
    elif raw["active_is_body"]:
        active_identity = {"role": "body", "name": None, "context": None}
    elif raw["matched_index"] >= 0:
        active_identity = dict(control_entries[raw["matched_index"]][1])
    else:
        active_identity = {"role": "other", "name": None, "context": None}

    return {
        "ready_state": raw["ready_state"],
        "doc_connected": raw["doc_connected"],
        "active_connected": raw["active_connected"],
        "invoker_connected": raw["invoker_connected"],
        "matches_invoker": raw["matches_invoker"],
        "dialog_visible": raw["dialog_visible_count"] > 0,
        "dialog_visible_count": raw["dialog_visible_count"],
        "focus_inside_dialog": raw["focus_inside_dialog"],
        "active_identity": active_identity,
    }


def _active_focus_visible(page: Page) -> bool:
    """Confirm the currently focused element renders a non-zero focus outline."""
    return bool(
        page.evaluate(
            """() => {
              const active = document.activeElement;
              if (!active || active === document.body) return false;
              const style = window.getComputedStyle(active);
              const width = parseFloat(style.outlineWidth || '0');
              return style.outlineStyle !== 'none' && Number.isFinite(width) && width > 0;
            }"""
        )
    )


def _safe_dispose(handle: ElementHandle | JSHandle | None) -> None:
    if handle is None:
        return
    try:
        handle.dispose()
    except Error:
        pass


def _make_stage_entry(
    *,
    stage: str,
    elapsed_ms: int,
    key: str | None,
    dialog_visible: bool,
    dialog_name: str | None,
    dialog_subject: str | None,
    focus_inside_dialog: bool,
    active_identity: dict[str, Any],
    matches_invoker: bool | None,
    code: str | None = None,
) -> dict[str, Any]:
    return {
        "stage": stage,
        "elapsed_ms": elapsed_ms,
        "key": key,
        "dialog_visible": dialog_visible,
        "dialog_name": dialog_name,
        "dialog_subject": dialog_subject,
        "focus_inside_dialog": focus_inside_dialog,
        "active_identity": active_identity,
        "matches_invoker": matches_invoker,
        "code": code,
    }


def _execute_probe(
    browser: Browser,
    *,
    build_role: Literal["candidate", "reference"],
    rows: tuple[str, str],
    target_row: str,
    block_open: bool,
    repetition: int,
) -> dict[str, Any]:
    if not isinstance(target_row, str) or not target_row.strip():
        raise ValueError(f"Invalid target_row: {target_row!r}")
    if not isinstance(repetition, int) or repetition < 1:
        raise ValueError(f"Invalid repetition: {repetition!r}")

    html = render_fixture_html(build_role, rows=rows, block_open=block_open)
    fixture_bytes = _fixture_path(build_role).read_bytes()
    probe_bytes = Path(__file__).resolve().read_bytes()

    trace: dict[str, Any] = {
        "schema_version": 1,
        "build_role": build_role,
        "block_open": block_open,
        "rows": list(rows),
        "target_row": target_row,
        "repetition": repetition,
        "status": "ERROR",
        "failed_stage": None,
        "reason": "uninitialized",
        "assertion_site": "probes/focus_pair.py:run_probe",
        "recorded_at": _utc_now_rfc3339(),
        "build_sha256": _sha256_text(html),
        "fixture_sha256": _sha256_bytes(fixture_bytes),
        "probe_sha256": _sha256_bytes(probe_bytes),
        "environment": {
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "playwright": version("playwright"),
            "browser_version": browser.version,
            "chromium_sandbox": True,
        },
        "key_sequence": [],
        "invoker_identity": None,
        "final_identity": None,
        "final_matches_invoker": None,
        "stages": [],
        "settle_samples": [],
        "page_errors": [],
        "blocked_requests": [],
    }

    page_errors: list[str] = trace["page_errors"]
    blocked_requests: list[dict[str, str]] = trace["blocked_requests"]
    crashed = False
    popups: list[str] = []
    downloads: list[str] = []

    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        locale="en-US",
        timezone_id="UTC",
        reduced_motion="reduce",
        service_workers="block",
    )

    handles_to_dispose: list[ElementHandle | JSHandle] = []

    def _finish(
        *,
        status: str,
        failed_stage: str | None,
        reason: str,
        assertion_site: str,
        final_identity: dict[str, Any] | None = None,
        final_matches_invoker: bool | None = None,
    ) -> dict[str, Any]:
        trace["status"] = status
        trace["failed_stage"] = failed_stage
        trace["reason"] = reason
        trace["assertion_site"] = assertion_site
        if status in {"PASS", "FOCUS_MISMATCH"}:
            trace["final_identity"] = final_identity
            trace["final_matches_invoker"] = final_matches_invoker
        else:
            trace["final_identity"] = None
            trace["final_matches_invoker"] = None
        return trace

    def _operational_fault() -> tuple[str, str] | None:
        if crashed:
            return "ERROR", "page-crash"
        if page_errors:
            return "INCONCLUSIVE", "page-error"
        if blocked_requests:
            return "INCONCLUSIVE", "blocked-request"
        if popups:
            return "INCONCLUSIVE", "unexpected-popup"
        if downloads:
            return "INCONCLUSIVE", "unexpected-download"
        return None

    try:
        context.route_web_socket(
            "**/*",
            lambda ws: (
                blocked_requests.append(
                    {"url": ws.url, "method": "WEBSOCKET", "resource_type": "websocket"}
                ),
                ws.close(),
            ),
        )

        def _handle_route(route: Route) -> None:
            request = route.request
            if (
                request.url == PROBE_URL
                and request.method == "GET"
                and request.is_navigation_request()
            ):
                route.fulfill(status=200, body=html, content_type="text/html; charset=utf-8")
                return
            blocked_requests.append(
                {
                    "url": request.url,
                    "method": request.method,
                    "resource_type": request.resource_type,
                }
            )
            route.abort()

        context.route("**/*", _handle_route)
        page = context.new_page()

        def _on_crash(*_: Any) -> None:
            nonlocal crashed
            crashed = True

        page.on("pageerror", lambda err: page_errors.append(f"{type(err).__name__}: {err}"))
        page.on("crash", _on_crash)
        page.on("popup", lambda popup: (popups.append(popup.url), popup.close()))
        page.on("download", lambda dl: (downloads.append(dl.suggested_filename), dl.cancel()))

        probe_start = time.monotonic()

        def _elapsed() -> int:
            return round((time.monotonic() - probe_start) * 1000)

        page.goto(PROBE_URL, wait_until="load", timeout=5000)

        fault = _operational_fault()
        if fault is not None:
            return _finish(
                status=fault[0],
                failed_stage="initial",
                reason=fault[1],
                assertion_site="probes/focus_pair.py:initial_fault_check",
            )

        ax_dialogs, dom_dialogs = _count_visible_dialogs(page)
        if ax_dialogs != 0 or dom_dialogs != 0:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="initial",
                reason="preexisting-dialog",
                assertion_site="probes/focus_pair.py:initial_no_dialog",
            )

        observed_rows, table_entries, rows_by_name = _resolve_table_controls(page)
        for handle, _ in table_entries:
            handles_to_dispose.append(handle)

        if tuple(observed_rows) != rows:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="initial",
                reason="unexpected-rows",
                assertion_site="probes/focus_pair.py:initial_rows",
            )

        initial_state = _observe_active_state(page, table_entries)
        if initial_state["ready_state"] != "complete" or not initial_state["doc_connected"]:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="initial",
                reason="document-not-ready",
                assertion_site="probes/focus_pair.py:initial_ready",
            )

        trace["stages"].append(
            _make_stage_entry(
                stage="initial",
                elapsed_ms=_elapsed(),
                key=None,
                dialog_visible=False,
                dialog_name=None,
                dialog_subject=None,
                focus_inside_dialog=False,
                active_identity=initial_state["active_identity"],
                matches_invoker=None,
            )
        )

        # Stage 2: navigate via real Tab presses to target_row's Edit button
        target_handle = rows_by_name.get(target_row)
        if target_handle is None:
            return _finish(
                status="UNREACHED",
                failed_stage="navigate",
                reason="target-missing",
                assertion_site="probes/focus_pair.py:navigate_target",
            )

        visited_handles: list[JSHandle] = []
        current_active = page.evaluate_handle("() => document.activeElement")
        handles_to_dispose.append(current_active)
        visited_handles.append(current_active)

        reached_target = bool(page.evaluate("([a, b]) => a === b", [current_active, target_handle]))
        tabs_used = 0

        while not reached_target:
            if tabs_used >= MAX_TABS:
                return _finish(
                    status="UNREACHED",
                    failed_stage="navigate",
                    reason="action-limit",
                    assertion_site="probes/focus_pair.py:navigate_action_limit",
                )

            page.keyboard.press("Tab")
            trace["key_sequence"].append("Tab")
            tabs_used += 1

            fault = _operational_fault()
            if fault is not None:
                return _finish(
                    status=fault[0],
                    failed_stage="navigate",
                    reason=fault[1],
                    assertion_site="probes/focus_pair.py:navigate_fault_check",
                )

            nav_state = _observe_active_state(page, table_entries)
            next_active = page.evaluate_handle("() => document.activeElement")
            handles_to_dispose.append(next_active)

            is_target = bool(page.evaluate("([a, b]) => a === b", [next_active, target_handle]))
            revisited = bool(
                page.evaluate(
                    "([cur, seen]) => seen.some(h => h === cur)",
                    [next_active, visited_handles],
                )
            )

            stage_code = "cycle" if (revisited and not is_target) else None
            trace["stages"].append(
                _make_stage_entry(
                    stage="navigate",
                    elapsed_ms=_elapsed(),
                    key="Tab",
                    dialog_visible=nav_state["dialog_visible"],
                    dialog_name=None,
                    dialog_subject=None,
                    focus_inside_dialog=False,
                    active_identity=nav_state["active_identity"],
                    matches_invoker=None,
                    code=stage_code,
                )
            )

            if stage_code == "cycle":
                return _finish(
                    status="UNREACHED",
                    failed_stage="navigate",
                    reason="cycle",
                    assertion_site="probes/focus_pair.py:navigate_cycle",
                )

            visited_handles.append(next_active)
            reached_target = is_target

        # Stage 3: activate target_row Edit button via Enter
        invoker_handle = page.evaluate_handle("() => document.activeElement")
        handles_to_dispose.append(invoker_handle)
        activate_state = _observe_active_state(page, table_entries, invoker_handle=invoker_handle)
        expected_invoker = {"role": "button", "name": "Edit", "context": target_row}
        if (
            not page.evaluate("([a, b]) => a === b", [invoker_handle, target_handle])
            or activate_state["active_identity"] != expected_invoker
        ):
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="activate",
                reason="off-target-activation",
                assertion_site="probes/focus_pair.py:activate_identity",
            )

        if not _active_focus_visible(page):
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="activate",
                reason="focus-indicator-missing",
                assertion_site="probes/focus_pair.py:activate_focus_visible",
            )

        trace["invoker_identity"] = dict(expected_invoker)
        trace["stages"].append(
            _make_stage_entry(
                stage="activate",
                elapsed_ms=_elapsed(),
                key="Enter",
                dialog_visible=False,
                dialog_name=None,
                dialog_subject=None,
                focus_inside_dialog=False,
                active_identity=activate_state["active_identity"],
                matches_invoker=True,
            )
        )
        page.keyboard.press("Enter")
        trace["key_sequence"].append("Enter")

        # Stage 4: open — wait up to STAGE_WAIT_MS for exactly 1 visible modal
        wait_deadline = time.monotonic() + (STAGE_WAIT_MS / 1000.0)
        ax_dialogs, dom_dialogs = _count_visible_dialogs(page)
        while ax_dialogs == 0 and dom_dialogs == 0 and time.monotonic() < wait_deadline:
            fault = _operational_fault()
            if fault is not None:
                return _finish(
                    status=fault[0],
                    failed_stage="open",
                    reason=fault[1],
                    assertion_site="probes/focus_pair.py:open_fault_check",
                )
            time.sleep(0.015)
            ax_dialogs, dom_dialogs = _count_visible_dialogs(page)

        fault = _operational_fault()
        if fault is not None:
            return _finish(
                status=fault[0],
                failed_stage="open",
                reason=fault[1],
                assertion_site="probes/focus_pair.py:open_fault_check",
            )

        if ax_dialogs == 0 or dom_dialogs == 0:
            after_failed_open = _observe_active_state(
                page, table_entries, invoker_handle=invoker_handle
            )
            trace["stages"].append(
                _make_stage_entry(
                    stage="open",
                    elapsed_ms=_elapsed(),
                    key=None,
                    dialog_visible=False,
                    dialog_name=None,
                    dialog_subject=None,
                    focus_inside_dialog=False,
                    active_identity=after_failed_open["active_identity"],
                    matches_invoker=after_failed_open["matches_invoker"],
                    code="dialog-not-open",
                )
            )
            return _finish(
                status="UNREACHED",
                failed_stage="open",
                reason="dialog-not-open",
                assertion_site="probes/focus_pair.py:open_dialog_visible",
            )

        if ax_dialogs > 1 or dom_dialogs > 1:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="open",
                reason="multiple-dialogs",
                assertion_site="probes/focus_pair.py:open_single_dialog",
            )

        dialog_handle, dialog_name, dialog_subject, focus_inside, dialog_controls = (
            _resolve_open_dialog(page, target_row)
        )
        handles_to_dispose.append(dialog_handle)
        for handle, _ in dialog_controls:
            handles_to_dispose.append(handle)

        all_controls = [*table_entries, *dialog_controls]
        open_state = _observe_active_state(
            page,
            all_controls,
            invoker_handle=invoker_handle,
            dialog_handle=dialog_handle,
        )

        if dialog_name != "Edit booking" or dialog_subject != target_row:
            trace["stages"].append(
                _make_stage_entry(
                    stage="open",
                    elapsed_ms=_elapsed(),
                    key=None,
                    dialog_visible=True,
                    dialog_name=dialog_name,
                    dialog_subject=dialog_subject,
                    focus_inside_dialog=focus_inside,
                    active_identity=open_state["active_identity"],
                    matches_invoker=open_state["matches_invoker"],
                    code="subject-unverified",
                )
            )
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="open",
                reason="subject-unverified",
                assertion_site="probes/focus_pair.py:open_subject_binding",
            )

        if not focus_inside:
            trace["stages"].append(
                _make_stage_entry(
                    stage="open",
                    elapsed_ms=_elapsed(),
                    key=None,
                    dialog_visible=True,
                    dialog_name=dialog_name,
                    dialog_subject=dialog_subject,
                    focus_inside_dialog=False,
                    active_identity=open_state["active_identity"],
                    matches_invoker=open_state["matches_invoker"],
                    code="focus-not-inside-dialog",
                )
            )
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="open",
                reason="focus-not-inside-dialog",
                assertion_site="probes/focus_pair.py:open_focus_inside",
            )

        trace["stages"].append(
            _make_stage_entry(
                stage="open",
                elapsed_ms=_elapsed(),
                key=None,
                dialog_visible=True,
                dialog_name=dialog_name,
                dialog_subject=dialog_subject,
                focus_inside_dialog=True,
                active_identity=open_state["active_identity"],
                matches_invoker=open_state["matches_invoker"],
            )
        )

        # Stage 5: dismiss via Escape
        dismiss_state = _observe_active_state(
            page,
            all_controls,
            invoker_handle=invoker_handle,
            dialog_handle=dialog_handle,
        )
        if not dismiss_state["dialog_visible"] or not dismiss_state["focus_inside_dialog"]:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="dismiss",
                reason="dialog-not-ready-for-dismiss",
                assertion_site="probes/focus_pair.py:dismiss_precondition",
            )

        trace["stages"].append(
            _make_stage_entry(
                stage="dismiss",
                elapsed_ms=_elapsed(),
                key="Escape",
                dialog_visible=True,
                dialog_name=dialog_name,
                dialog_subject=dialog_subject,
                focus_inside_dialog=True,
                active_identity=dismiss_state["active_identity"],
                matches_invoker=dismiss_state["matches_invoker"],
            )
        )
        page.keyboard.press("Escape")
        trace["key_sequence"].append("Escape")

        # Stage 6: closed — wait up to STAGE_WAIT_MS for zero visible dialogs
        close_deadline = time.monotonic() + (STAGE_WAIT_MS / 1000.0)
        ax_dialogs, dom_dialogs = _count_visible_dialogs(page)
        while (ax_dialogs > 0 or dom_dialogs > 0) and time.monotonic() < close_deadline:
            fault = _operational_fault()
            if fault is not None:
                return _finish(
                    status=fault[0],
                    failed_stage="closed",
                    reason=fault[1],
                    assertion_site="probes/focus_pair.py:closed_fault_check",
                )
            time.sleep(0.015)
            ax_dialogs, dom_dialogs = _count_visible_dialogs(page)

        fault = _operational_fault()
        if fault is not None:
            return _finish(
                status=fault[0],
                failed_stage="closed",
                reason=fault[1],
                assertion_site="probes/focus_pair.py:closed_fault_check",
            )

        if ax_dialogs > 0 or dom_dialogs > 0:
            still_open_state = _observe_active_state(
                page,
                all_controls,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            trace["stages"].append(
                _make_stage_entry(
                    stage="closed",
                    elapsed_ms=_elapsed(),
                    key=None,
                    dialog_visible=True,
                    dialog_name=dialog_name,
                    dialog_subject=dialog_subject,
                    focus_inside_dialog=still_open_state["focus_inside_dialog"],
                    active_identity=still_open_state["active_identity"],
                    matches_invoker=still_open_state["matches_invoker"],
                    code="dialog-not-closed",
                )
            )
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="closed",
                reason="dialog-not-closed",
                assertion_site="probes/focus_pair.py:closed_no_dialog",
            )

        closed_state = _observe_active_state(page, table_entries, invoker_handle=invoker_handle)
        trace["stages"].append(
            _make_stage_entry(
                stage="closed",
                elapsed_ms=_elapsed(),
                key=None,
                dialog_visible=False,
                dialog_name=None,
                dialog_subject=None,
                focus_inside_dialog=False,
                active_identity=closed_state["active_identity"],
                matches_invoker=closed_state["matches_invoker"],
            )
        )

        # Stage 7: final — sample activeElement handle & identity over SETTLE_WINDOW_MS (200 ms)
        settle_start = time.monotonic()
        sample_handles: list[JSHandle] = []
        sample_records: list[dict[str, Any]] = []
        interval_s = SETTLE_SAMPLE_INTERVAL_MS / 1000.0
        window_s = SETTLE_WINDOW_MS / 1000.0

        step = 0
        while True:
            sample_ts = time.monotonic()
            sample_elapsed_ms = round((sample_ts - settle_start) * 1000)
            active_handle = page.evaluate_handle("() => document.activeElement")
            handles_to_dispose.append(active_handle)
            sample_state = _observe_active_state(page, table_entries, invoker_handle=invoker_handle)

            sample_handles.append(active_handle)
            sample_records.append(
                {
                    "elapsed_ms": sample_elapsed_ms,
                    "dialog_visible": sample_state["dialog_visible"],
                    "active_identity": sample_state["active_identity"],
                    "matches_invoker": sample_state["matches_invoker"],
                    "_doc_connected": sample_state["doc_connected"],
                    "_active_connected": sample_state["active_connected"],
                    "_invoker_connected": sample_state["invoker_connected"],
                }
            )

            if (sample_ts - settle_start) >= window_s:
                break

            step += 1
            next_target = min(settle_start + step * interval_s, settle_start + window_s)
            remaining = next_target - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)

        trace["settle_samples"] = [
            {
                "elapsed_ms": item["elapsed_ms"],
                "dialog_visible": item["dialog_visible"],
                "active_identity": item["active_identity"],
                "matches_invoker": item["matches_invoker"],
            }
            for item in sample_records
        ]

        fault = _operational_fault()
        if fault is not None:
            return _finish(
                status=fault[0],
                failed_stage="final",
                reason=fault[1],
                assertion_site="probes/focus_pair.py:final_fault_check",
            )

        if any(item["dialog_visible"] for item in sample_records):
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="final",
                reason="dialog-reopened",
                assertion_site="probes/focus_pair.py:final_dialog_closed",
            )

        if any(
            not item["_doc_connected"]
            or not item["_active_connected"]
            or item["_invoker_connected"] is not True
            for item in sample_records
        ):
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="final",
                reason="identity-unstable",
                assertion_site="probes/focus_pair.py:final_connected",
            )

        # Re-verify AX tree at final so cached handles match live DOM/AX controls
        post_rows, post_entries, _ = _resolve_table_controls(page)
        for handle, _ in post_entries:
            handles_to_dispose.append(handle)
        if tuple(post_rows) != rows:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="final",
                reason="identity-unstable",
                assertion_site="probes/focus_pair.py:final_ax_recheck",
            )

        handle_matches_final: list[bool] = page.evaluate(
            "handles => handles.map(h => h === handles[handles.length - 1])",
            sample_handles,
        )
        final_sample = sample_records[-1]
        final_handle = sample_handles[-1]
        final_identity = final_sample["active_identity"]

        # Verify timing invariants and stability across the final >= 100 ms
        intervals = [
            sample_records[i + 1]["elapsed_ms"] - sample_records[i]["elapsed_ms"]
            for i in range(len(sample_records) - 1)
        ]
        total_span = final_sample["elapsed_ms"] - sample_records[0]["elapsed_ms"]
        if total_span < SETTLE_WINDOW_MS or any(gap > 50 for gap in intervals):
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="final",
                reason="timing-unstable",
                assertion_site="probes/focus_pair.py:final_settle_timing",
            )

        stable_start_idx = len(sample_records) - 1
        while stable_start_idx > 0:
            prev_idx = stable_start_idx - 1
            if (
                handle_matches_final[prev_idx]
                and sample_records[prev_idx]["active_identity"] == final_identity
            ):
                stable_start_idx = prev_idx
            else:
                break

        stable_tail_ms = final_sample["elapsed_ms"] - sample_records[stable_start_idx]["elapsed_ms"]
        if stable_tail_ms < SETTLE_STABLE_TAIL_MS:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="final",
                reason="identity-unstable",
                assertion_site="probes/focus_pair.py:final_stable_tail",
            )

        # Confirm final_handle still matches the freshly resolved AX handle if it's a row button
        post_state = _observe_active_state(page, post_entries, invoker_handle=invoker_handle)
        if post_state["active_identity"] != final_identity:
            return _finish(
                status="INCONCLUSIVE",
                failed_stage="final",
                reason="identity-unstable",
                assertion_site="probes/focus_pair.py:final_ax_identity",
            )

        matches_invoker_handle = bool(
            page.evaluate("([a, b]) => a === b", [final_handle, invoker_handle])
        )
        matches_invoker_identity = final_identity == expected_invoker

        trace["stages"].append(
            _make_stage_entry(
                stage="final",
                elapsed_ms=_elapsed(),
                key=None,
                dialog_visible=False,
                dialog_name=None,
                dialog_subject=None,
                focus_inside_dialog=False,
                active_identity=final_identity,
                matches_invoker=(matches_invoker_handle and matches_invoker_identity),
            )
        )

        if matches_invoker_handle and matches_invoker_identity:
            return _finish(
                status="PASS",
                failed_stage=None,
                reason="focus-restored",
                assertion_site="probes/focus_pair.py:final_focus_identity",
                final_identity=final_identity,
                final_matches_invoker=True,
            )

        return _finish(
            status="FOCUS_MISMATCH",
            failed_stage="final",
            reason="wrong-focus",
            assertion_site="probes/focus_pair.py:final_focus_identity",
            final_identity=final_identity,
            final_matches_invoker=False,
        )
    except Error as exc:
        return _finish(
            status="ERROR",
            failed_stage=trace["failed_stage"] or "runtime",
            reason=f"playwright-{type(exc).__name__.lower()}",
            assertion_site="probes/focus_pair.py:runtime_error",
        )
    finally:
        for handle in handles_to_dispose:
            _safe_dispose(handle)
        try:
            context.close()
        except Error:
            pass


def run_probe(
    build_role: Literal["candidate", "reference"],
    *,
    rows: tuple[str, str] = DEFAULT_ROWS,
    target_row: str = "Delta",
    block_open: bool = False,
    repetition: int = 1,
    browser: Browser | None = None,
) -> dict[str, Any]:
    """Run one isolated browser probe on the candidate or reference fixture."""
    if browser is not None:
        return _execute_probe(
            browser,
            build_role=build_role,
            rows=rows,
            target_row=target_row,
            block_open=block_open,
            repetition=repetition,
        )

    with sync_playwright() as playwright:
        launched = playwright.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            return _execute_probe(
                launched,
                build_role=build_role,
                rows=rows,
                target_row=target_row,
                block_open=block_open,
                repetition=repetition,
            )
        finally:
            launched.close()


def compare_traces(
    candidate_trace: dict[str, Any], reference_trace: dict[str, Any]
) -> dict[str, Any]:
    """Compare candidate and reference trace JSONs stage-by-stage and by accessible identity."""
    stage_diffs: list[dict[str, Any]] = []

    if not isinstance(candidate_trace, dict) or not isinstance(reference_trace, dict):
        return {
            "schema_version": 1,
            "discriminates": False,
            "pre_final_stages_match": False,
            "stage_diffs": [{"stage": "trace", "detail": "invalid-trace-type"}],
            "candidate_status": None,
            "reference_status": None,
            "candidate_final": None,
            "reference_final": None,
            "candidate_build_sha256": None,
            "reference_build_sha256": None,
        }

    for label, trace in (("candidate", candidate_trace), ("reference", reference_trace)):
        if trace.get("page_errors") != []:
            stage_diffs.append({"stage": "operational", "detail": f"{label}-has-page-errors"})
        if trace.get("blocked_requests") != []:
            stage_diffs.append({"stage": "operational", "detail": f"{label}-has-blocked-requests"})

    for field in ("rows", "target_row", "key_sequence", "invoker_identity"):
        if candidate_trace.get(field) != reference_trace.get(field):
            stage_diffs.append(
                {
                    "stage": "metadata",
                    "field": field,
                    "candidate": candidate_trace.get(field),
                    "reference": reference_trace.get(field),
                }
            )

    if (
        candidate_trace.get("invoker_identity") is None
        or reference_trace.get("invoker_identity") is None
    ):
        stage_diffs.append({"stage": "metadata", "field": "invoker_identity", "detail": "missing"})

    cand_stages_raw = candidate_trace.get("stages")
    ref_stages_raw = reference_trace.get("stages")
    cand_stages = cand_stages_raw if isinstance(cand_stages_raw, list) else []
    ref_stages = ref_stages_raw if isinstance(ref_stages_raw, list) else []

    cand_pre = [
        s for s in cand_stages if isinstance(s, dict) and s.get("stage") not in {"closed", "final"}
    ]
    ref_pre = [
        s for s in ref_stages if isinstance(s, dict) and s.get("stage") not in {"closed", "final"}
    ]

    pre_final_match = True
    required_pre_stages = {"initial", "navigate", "activate", "open", "dismiss"}
    if not required_pre_stages <= {s.get("stage") for s in cand_pre}:
        pre_final_match = False
        stage_diffs.append({"stage": "pre_final", "detail": "candidate-missing-required-stages"})
    if not required_pre_stages <= {s.get("stage") for s in ref_pre}:
        pre_final_match = False
        stage_diffs.append({"stage": "pre_final", "detail": "reference-missing-required-stages"})

    if len(cand_pre) != len(ref_pre):
        pre_final_match = False
        stage_diffs.append(
            {
                "stage": "pre_final",
                "detail": "stage-count-mismatch",
                "candidate_count": len(cand_pre),
                "reference_count": len(ref_pre),
            }
        )

    for idx in range(min(len(cand_pre), len(ref_pre))):
        c_stage = cand_pre[idx]
        r_stage = ref_pre[idx]
        if c_stage.get("stage") != r_stage.get("stage"):
            pre_final_match = False
            stage_diffs.append(
                {
                    "stage": f"index-{idx}",
                    "field": "stage",
                    "candidate": c_stage.get("stage"),
                    "reference": r_stage.get("stage"),
                }
            )
            continue

        stage_name = c_stage.get("stage")
        for key_name in (
            "key",
            "dialog_visible",
            "dialog_name",
            "dialog_subject",
            "focus_inside_dialog",
            "active_identity",
        ):
            if c_stage.get(key_name) != r_stage.get(key_name):
                pre_final_match = False
                stage_diffs.append(
                    {
                        "stage": stage_name,
                        "index": idx,
                        "field": key_name,
                        "candidate": c_stage.get(key_name),
                        "reference": r_stage.get(key_name),
                    }
                )

    # Compare closed stage lifecycle invariants only (allowing transient active_identity timing)
    cand_closed = [s for s in cand_stages if isinstance(s, dict) and s.get("stage") == "closed"]
    ref_closed = [s for s in ref_stages if isinstance(s, dict) and s.get("stage") == "closed"]
    if len(cand_closed) != 1 or len(ref_closed) != 1:
        pre_final_match = False
        stage_diffs.append(
            {
                "stage": "closed",
                "detail": "missing-or-duplicate-closed-stage",
                "candidate_count": len(cand_closed),
                "reference_count": len(ref_closed),
            }
        )
    else:
        for label, entry in (("candidate", cand_closed[0]), ("reference", ref_closed[0])):
            if (
                entry.get("dialog_visible") is not False
                or entry.get("dialog_name") is not None
                or entry.get("dialog_subject") is not None
                or entry.get("focus_inside_dialog") is not False
            ):
                pre_final_match = False
                stage_diffs.append(
                    {
                        "stage": "closed",
                        "detail": f"{label}-closed-lifecycle-invariant-failed",
                        "entry": entry,
                    }
                )

    # Compare final stage & terminal verdict
    cand_final_stages = [
        s for s in cand_stages if isinstance(s, dict) and s.get("stage") == "final"
    ]
    ref_final_stages = [s for s in ref_stages if isinstance(s, dict) and s.get("stage") == "final"]
    if len(cand_final_stages) != 1 or len(ref_final_stages) != 1:
        stage_diffs.append(
            {
                "stage": "final",
                "detail": "missing-or-duplicate-final-stage",
                "candidate_count": len(cand_final_stages),
                "reference_count": len(ref_final_stages),
            }
        )

    invoker = reference_trace.get("invoker_identity")
    ref_ok = (
        reference_trace.get("status") == "PASS"
        and reference_trace.get("final_matches_invoker") is True
        and invoker is not None
        and reference_trace.get("final_identity") == invoker
    )
    cand_mismatch = (
        candidate_trace.get("status") == "FOCUS_MISMATCH"
        and candidate_trace.get("final_matches_invoker") is False
        and candidate_trace.get("final_identity") not in (None, invoker)
    )

    if not ref_ok:
        stage_diffs.append(
            {
                "stage": "final",
                "detail": "reference-did-not-pass",
                "reference_status": reference_trace.get("status"),
                "reference_final": reference_trace.get("final_identity"),
            }
        )
    if not cand_mismatch:
        stage_diffs.append(
            {
                "stage": "final",
                "detail": "candidate-did-not-mismatch",
                "candidate_status": candidate_trace.get("status"),
                "candidate_final": candidate_trace.get("final_identity"),
            }
        )

    discriminates = (
        pre_final_match
        and len(cand_final_stages) == 1
        and len(ref_final_stages) == 1
        and ref_ok
        and cand_mismatch
        and candidate_trace.get("page_errors") == []
        and reference_trace.get("page_errors") == []
        and candidate_trace.get("blocked_requests") == []
        and reference_trace.get("blocked_requests") == []
        and candidate_trace.get("rows") == reference_trace.get("rows")
        and candidate_trace.get("target_row") == reference_trace.get("target_row")
        and candidate_trace.get("key_sequence") == reference_trace.get("key_sequence")
        and candidate_trace.get("invoker_identity") == reference_trace.get("invoker_identity")
    )

    return {
        "schema_version": 1,
        "discriminates": discriminates,
        "pre_final_stages_match": pre_final_match,
        "stage_diffs": stage_diffs,
        "candidate_status": candidate_trace.get("status"),
        "reference_status": reference_trace.get("status"),
        "candidate_final": candidate_trace.get("final_identity"),
        "reference_final": reference_trace.get("final_identity"),
        "candidate_build_sha256": candidate_trace.get("build_sha256"),
        "reference_build_sha256": reference_trace.get("build_sha256"),
    }


def write_evidence(output_dir: Path = EVIDENCE_DIR) -> dict[str, Path]:
    """Execute the Step 1.3 sandboxed Chromium probes and write evidence JSON artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            candidate_alpha_delta = run_probe(
                "candidate", rows=("Alpha", "Delta"), target_row="Delta", browser=browser
            )
            reference_alpha_delta = run_probe(
                "reference", rows=("Alpha", "Delta"), target_row="Delta", browser=browser
            )
            candidate_delta_alpha = run_probe(
                "candidate", rows=("Delta", "Alpha"), target_row="Delta", browser=browser
            )
            reference_delta_alpha = run_probe(
                "reference", rows=("Delta", "Alpha"), target_row="Delta", browser=browser
            )
            blocked_open = run_probe(
                "candidate",
                rows=("Alpha", "Delta"),
                target_row="Delta",
                block_open=True,
                browser=browser,
            )
        finally:
            browser.close()

    artifacts: dict[str, dict[str, Any]] = {
        "candidate_alpha_delta.json": candidate_alpha_delta,
        "reference_alpha_delta.json": reference_alpha_delta,
        "candidate_delta_alpha.json": candidate_delta_alpha,
        "reference_delta_alpha.json": reference_delta_alpha,
        "blocked_open.json": blocked_open,
        "comparison_alpha_delta.json": compare_traces(candidate_alpha_delta, reference_alpha_delta),
        "comparison_delta_alpha.json": compare_traces(candidate_delta_alpha, reference_delta_alpha),
    }
    written: dict[str, Path] = {}
    for filename, payload in artifacts.items():
        path = output_dir / filename
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        written[filename] = path
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Step 1.3 independent browser differential probe."
    )
    parser.add_argument(
        "--write-evidence",
        action="store_true",
        help="Run sandboxed Chromium probes and write traces to evidence/feasibility/B/.",
    )
    args = parser.parse_args(argv)
    if args.write_evidence:
        written = write_evidence()
        for name, path in written.items():
            print(f"WROTE {name}: {path}")
        for order in ("alpha_delta", "delta_alpha"):
            comparison = json.loads(written[f"comparison_{order}.json"].read_text(encoding="utf-8"))
            if (
                not comparison["discriminates"]
                or comparison["candidate_final"]
                != {"role": "button", "name": "Edit", "context": "Alpha"}
                or comparison["reference_final"]
                != {"role": "button", "name": "Edit", "context": "Delta"}
            ):
                print(f"Step 1.3 focus differential failed for {order}.", file=sys.stderr)
                return 1
        blocked = json.loads(written["blocked_open.json"].read_text(encoding="utf-8"))
        if (
            (blocked["status"], blocked["failed_stage"], blocked["reason"])
            != ("UNREACHED", "open", "dialog-not-open")
            or blocked["page_errors"]
            or blocked["blocked_requests"]
        ):
            print("Step 1.3 blocked-open control failed.", file=sys.stderr)
            return 1
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
