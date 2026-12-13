"""Step 3.1 independent hand-authored browser oracle tests for the fixture family."""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http import HTTPStatus
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Browser, ElementHandle, Page, Route, sync_playwright

from focuswitness.config import resolve_build_ref
from focuswitness.contracts import IntakeBuildInput
from focuswitness.corpus import project_blind_case, verify_corpus_freeze

pytestmark = pytest.mark.browser

REPO_ROOT = Path(__file__).resolve().parents[2]
ORACLE_MATRIX_PATH = REPO_ROOT / "cases/oracle/step31_matrix.json"
FAULT_MARKERS = (
    "buggy",
    "candidate",
    "reference",
    "wrong",
    "fault",
    "broken",
    "oracle",
    "data-test",
)
SETTLE_WINDOW_MS = 200
SETTLE_INTERVAL_MS = 25
SETTLE_TAIL_MS = 100
STAGE_WAIT_SECONDS = 2

_MIME_BY_SUFFIX = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
}


class _StaticManifestHandler(BaseHTTPRequestHandler):
    def __init__(
        self,
        *args: Any,
        asset_map: dict[str, tuple[bytes, str]],
        **kwargs: Any,
    ) -> None:
        self._asset_map = asset_map
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path.lstrip("/")
        if not path:
            path = "index.html"
        asset = self._asset_map.get(path)
        if asset is None:
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        body, content_type = asset
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        return


@contextmanager
def _serve_single_build(build_dir: Path) -> Iterator[str]:
    asset_map: dict[str, tuple[bytes, str]] = {}
    for rel in ("app.js", "index.html", "styles.css"):
        file_path = build_dir / rel
        assert not file_path.is_symlink() and file_path.is_file()
        mime = _MIME_BY_SUFFIX[file_path.suffix.lower()]
        asset_map[rel] = (file_path.read_bytes(), mime)

    handler = partial(_StaticManifestHandler, asset_map=asset_map)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def _load_oracle_matrix() -> list[dict[str, Any]]:
    data = json.loads(ORACLE_MATRIX_PATH.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["step"] == "3.1"
    return list(data["variants"])


VARIANTS: list[dict[str, Any]] = _load_oracle_matrix()
VARIANTS_BY_ID: dict[str, dict[str, Any]] = {v["variant_id"]: v for v in VARIANTS}


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        launched = playwright.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            yield launched
        finally:
            launched.close()


def _resolve_container_controls(
    page: Page,
    *,
    layout_kind: str,
    subject_name: str,
    trigger_name: str,
    table_name: str,
) -> tuple[str | None, list[tuple[ElementHandle, dict[str, Any]]], ElementHandle | None]:
    """Resolve all visible containers/triggers via Playwright role locators only."""
    all_entries: list[tuple[ElementHandle, dict[str, Any]]] = []

    if layout_kind == "table":
        table = page.get_by_role("table", name=table_name, exact=True)
        if table.count() != 1:
            return "target-missing", all_entries, None

        matching_containers = table.get_by_role("row").filter(
            has=page.get_by_role("rowheader", name=subject_name, exact=True)
        )
        for row_loc in table.get_by_role("row").all():
            hdr = row_loc.get_by_role("rowheader")
            btn = row_loc.get_by_role("button", name=trigger_name, exact=True)
            if hdr.count() == 1 and btn.count() == 1:
                row_label = hdr.inner_text().strip()
                btn_label = btn.inner_text().strip()
                h = btn.element_handle()
                if h is not None:
                    all_entries.append(
                        (h, {"role": "button", "name": btn_label, "context": row_label})
                    )
    elif layout_kind == "group":
        matching_containers = page.get_by_role("group", name=subject_name, exact=True)
        for grp_loc in page.get_by_role("group").all():
            heading = grp_loc.get_by_role("heading")
            btn = grp_loc.get_by_role("button", name=trigger_name, exact=True)
            if heading.count() == 1 and btn.count() == 1:
                grp_label = heading.inner_text().strip()
                btn_label = btn.inner_text().strip()
                h = btn.element_handle()
                if h is not None:
                    all_entries.append(
                        (h, {"role": "button", "name": btn_label, "context": grp_label})
                    )
    else:
        raise ValueError(f"Unsupported layout_kind: {layout_kind!r}")

    container_count = matching_containers.count()
    if container_count > 1:
        return "ambiguous-subject", all_entries, None
    if container_count == 0:
        return "target-missing", all_entries, None

    trigger_loc = matching_containers.get_by_role("button", name=trigger_name, exact=True)
    trigger_count = trigger_loc.count()
    if trigger_count > 1:
        return "ambiguous-subject", all_entries, None
    if trigger_count == 0 or not trigger_loc.is_visible() or not trigger_loc.is_enabled():
        return "target-missing", all_entries, None

    handle = trigger_loc.element_handle()
    if handle is None:
        return "target-missing", all_entries, None
    return None, all_entries, handle


def _sample_dom_state(
    page: Page,
    control_entries: list[tuple[ElementHandle, dict[str, Any]]],
    *,
    invoker_handle: ElementHandle | None,
    dialog_handle: ElementHandle | None,
) -> dict[str, Any]:
    handles: list[Any] = [invoker_handle, dialog_handle]
    handles.extend(h for h, _ in control_entries)
    raw = page.evaluate(
        """(args) => {
          const [invoker, dlg, ...controls] = args;
          const active = document.activeElement;
          const visibleDialogs = Array.from(document.querySelectorAll('dialog, [role="dialog"]')).filter(
            (el) => {
              if (el.tagName === 'DIALOG' && !el.hasAttribute('open')) return false;
              const style = window.getComputedStyle(el);
              if (style.display === 'none' || style.visibility === 'hidden') return false;
              const rect = el.getBoundingClientRect();
              return rect.width > 0 && rect.height > 0;
            }
          );
          let invokerVisible = null;
          if (invoker) {
            const style = window.getComputedStyle(invoker);
            const rect = invoker.getBoundingClientRect();
            invokerVisible = Boolean(
              invoker.isConnected &&
              !invoker.hidden &&
              style.display !== 'none' &&
              style.visibility !== 'hidden' &&
              rect.width > 0 &&
              rect.height > 0
            );
          }
          let matchedIndex = -1;
          for (let i = 0; i < controls.length; i += 1) {
            if (active && active === controls[i]) {
              matchedIndex = i;
              break;
            }
          }
          return {
            ready_state: document.readyState,
            active_is_body: active === document.body,
            active_is_null: active === null,
            active_is_invoker: invoker !== null && active === invoker,
            invoker_connected: invoker ? Boolean(invoker.isConnected) : null,
            invoker_visible: invokerVisible,
            matched_index: matchedIndex,
            visible_dialog_count: visibleDialogs.length,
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
        "invoker_connected": raw["invoker_connected"],
        "invoker_visible": raw["invoker_visible"],
        "dialog_visible": raw["visible_dialog_count"] > 0,
        "visible_dialog_count": raw["visible_dialog_count"],
        "focus_inside_dialog": raw["focus_inside_dialog"],
        "active_identity": active_identity,
        "active_is_invoker": raw["active_is_invoker"],
    }


def run_oracle_variant(
    browser: Browser,
    base_url: str,
    variant: dict[str, Any],
    *,
    activation_key: str = "Enter",
    dismiss_mode: str = "escape",
    dismiss_key: str = "Escape",
    return_rule_override: str | None = None,
    reorder: bool = False,
) -> dict[str, Any]:
    """Execute one hand-authored physical-key oracle walk in a fresh isolated context."""
    entry_url = f"{base_url}/{variant['entry']}"
    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        locale="en-US",
        timezone_id="UTC",
        reduced_motion="reduce",
        service_workers="block",
    )
    blocked_requests: list[str] = []
    page_errors: list[str] = []

    def _route_guard(route: Route) -> None:
        req = route.request
        parsed = urlsplit(req.url)
        req_origin = f"{parsed.scheme}://{parsed.netloc}"
        if req.method == "GET" and req_origin == base_url:
            route.continue_()
            return
        blocked_requests.append(f"{req.method} {req.url}")
        route.abort()

    try:
        context.route_web_socket("**/*", lambda ws: ws.close())
        context.route("**/*", _route_guard)
        page = context.new_page()
        page.on("pageerror", lambda exc: page_errors.append(f"{type(exc).__name__}: {exc}"))
        page.goto(entry_url, timeout=5_000, wait_until="load")

        assert page.evaluate("() => document.readyState") == "complete"
        assert page.evaluate("() => document.activeElement === document.body")
        assert page.get_by_role("dialog").count() == 0
        if reorder:
            # Move existing nodes in a fresh context. Their identities and handlers survive.
            page.evaluate(
                """selector => {
                    const nodes = [...document.querySelectorAll(selector)];
                    const parent = nodes[0].parentElement;
                    for (const node of nodes.reverse()) parent.appendChild(node);
                }""",
                "tbody > tr" if variant["layout_kind"] == "table" else "section[role=group]",
            )

        err_code, control_entries, invoker_handle = _resolve_container_controls(
            page,
            layout_kind=variant["layout_kind"],
            subject_name=variant["subject_name"],
            trigger_name=variant["trigger_name"],
            table_name=variant.get("table_name", "Bookings"),
        )

        # Register optional toolbar alternative button outside containers
        alt_name = variant.get("alternative_name")
        if alt_name:
            alt_loc = page.get_by_role("button", name=alt_name, exact=True)
            assert alt_loc.count() == 1
            alt_handle = alt_loc.element_handle()
            assert alt_handle is not None
            control_entries.append(
                (alt_handle, {"role": "button", "name": alt_name, "context": None})
            )

        if err_code is not None or invoker_handle is None:
            status = "AMBIGUOUS" if err_code == "ambiguous-subject" else "UNREACHED"
            return {
                "variant_id": variant["variant_id"],
                "outcome": status,
                "failed_stage": "initial",
                "reason": err_code,
                "final_identity": None,
                "invoker_connected": None,
                "invoker_visible": None,
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": 0,
            }

        # Physical Tab navigation to invoker_handle
        tabs_pressed = 0
        reached = False
        for _ in range(12):
            page.keyboard.press("Tab")
            tabs_pressed += 1
            if invoker_handle.evaluate("el => el === document.activeElement"):
                reached = True
                break
        assert reached, f"Failed to Tab to {variant['subject_name']}/{variant['trigger_name']}"

        # Verify visible focus outline indicator
        outline_info = invoker_handle.evaluate(
            """(el) => {
              const style = window.getComputedStyle(el);
              return {
                outlineStyle: style.outlineStyle,
                outlineWidth: parseFloat(style.outlineWidth || '0'),
              };
            }"""
        )
        assert outline_info["outlineStyle"] != "none"
        assert outline_info["outlineWidth"] > 0

        # Activate opener
        page.keyboard.press(activation_key)

        # Wait briefly for visible modal
        dialog_loc = page.get_by_role("dialog")
        opened_visible = False
        deadline = time.monotonic() + STAGE_WAIT_SECONDS
        while time.monotonic() < deadline:
            if dialog_loc.count() == 1 and dialog_loc.is_visible():
                opened_visible = True
                break
            page.wait_for_timeout(20)

        if not opened_visible:
            snap = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=None,
            )
            return {
                "variant_id": variant["variant_id"],
                "outcome": "UNREACHED",
                "failed_stage": "open",
                "reason": "dialog-not-open",
                "final_identity": None,
                "invoker_connected": snap["invoker_connected"],
                "invoker_visible": snap["invoker_visible"],
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": tabs_pressed,
            }

        # Verify exact dialog name and exact subject heading inside dialog
        named_dialog = page.get_by_role("dialog", name=variant["dialog_name"], exact=True)
        assert named_dialog.count() == 1 and named_dialog.is_visible()
        dialog_handle = named_dialog.element_handle()
        assert dialog_handle is not None

        heading_loc = named_dialog.get_by_role("heading", name=variant["subject_name"], exact=True)
        if heading_loc.count() != 1 or not heading_loc.is_visible():
            snap = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            return {
                "variant_id": variant["variant_id"],
                "outcome": "UNREACHED",
                "failed_stage": "open",
                "reason": "subject-unverified",
                "final_identity": None,
                "invoker_connected": snap["invoker_connected"],
                "invoker_visible": snap["invoker_visible"],
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": tabs_pressed,
            }

        # Verify focus moved inside onto the prescribed initial button.
        dismiss_btn = named_dialog.get_by_role("button", name=variant["dismiss_name"], exact=True)
        assert dismiss_btn.count() == 1 and dismiss_btn.is_visible()
        first_button = named_dialog.get_by_role(
            "button", name=variant.get("initial_focus_name", variant["dismiss_name"]), exact=True
        )
        assert first_button.evaluate("el => el === document.activeElement")
        assert dialog_handle.evaluate(
            "(dlg) => dlg.contains(document.activeElement) && document.activeElement !== dlg"
        )

        if page_errors:
            snap_open_err = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            return {
                "variant_id": variant["variant_id"],
                "outcome": "ERROR",
                "failed_stage": "open",
                "reason": "page-error",
                "final_identity": None,
                "invoker_connected": snap_open_err["invoker_connected"],
                "invoker_visible": snap_open_err["invoker_visible"],
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": tabs_pressed,
            }

        # Dismiss modal
        if dismiss_mode == "escape":
            page.keyboard.press("Escape")
        elif dismiss_mode == "button":
            for _ in range(variant.get("dismiss_tabs", 0)):
                page.keyboard.press("Tab")
            assert dismiss_btn.evaluate("el => el === document.activeElement")
            page.keyboard.press(dismiss_key)
        else:
            raise ValueError(f"Unsupported dismiss_mode: {dismiss_mode!r}")

        # Poll for closed modal
        closed_ok = False
        close_deadline = time.monotonic() + STAGE_WAIT_SECONDS
        while time.monotonic() < close_deadline:
            snap_close = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            if not snap_close["dialog_visible"] and page.get_by_role("dialog").count() == 0:
                closed_ok = True
                break
            page.wait_for_timeout(20)

        if not closed_ok:
            snap_stuck = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            return {
                "variant_id": variant["variant_id"],
                "outcome": "UNREACHED",
                "failed_stage": "closed",
                "reason": "dialog-not-closed",
                "final_identity": None,
                "invoker_connected": snap_stuck["invoker_connected"],
                "invoker_visible": snap_stuck["invoker_visible"],
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": tabs_pressed,
            }

        # Allow queued dialog close event macrotask to run before fault check
        page.wait_for_timeout(20)
        if page_errors:
            snap_err = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            return {
                "variant_id": variant["variant_id"],
                "outcome": "ERROR",
                "failed_stage": "closed",
                "reason": "page-error",
                "final_identity": None,
                "invoker_connected": snap_err["invoker_connected"],
                "invoker_visible": snap_err["invoker_visible"],
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": tabs_pressed,
            }

        # Settle window sampling (200 ms, <= 25 ms intervals, >= 100 ms stable tail)
        samples: list[dict[str, Any]] = []
        t0 = time.monotonic()
        while True:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            snap = _sample_dom_state(
                page,
                control_entries,
                invoker_handle=invoker_handle,
                dialog_handle=dialog_handle,
            )
            snap["elapsed_ms"] = elapsed_ms
            samples.append(snap)
            if elapsed_ms >= SETTLE_WINDOW_MS:
                break
            page.wait_for_timeout(SETTLE_INTERVAL_MS)

        final_snap = samples[-1]
        stable_since = final_snap["elapsed_ms"]
        for sample in reversed(samples[:-1]):
            if (
                sample["active_identity"] != final_snap["active_identity"]
                or sample["active_is_invoker"] != final_snap["active_is_invoker"]
            ):
                break
            stable_since = sample["elapsed_ms"]
        assert final_snap["elapsed_ms"] - stable_since >= SETTLE_TAIL_MS
        assert all(not s["dialog_visible"] for s in samples)

        if page_errors:
            return {
                "variant_id": variant["variant_id"],
                "outcome": "ERROR",
                "failed_stage": "final",
                "reason": "page-error",
                "final_identity": None,
                "invoker_connected": final_snap["invoker_connected"],
                "invoker_visible": final_snap["invoker_visible"],
                "page_errors": page_errors,
                "blocked_requests": blocked_requests,
                "tabs_pressed": tabs_pressed,
                "settle_sample_count": len(samples),
            }

        inv_connected = final_snap["invoker_connected"]
        inv_visible = final_snap["invoker_visible"]
        final_identity = final_snap["active_identity"]
        return_rule = return_rule_override or variant["return_rule"]
        expected_invoker_identity = {
            "role": "button",
            "name": variant["trigger_name"],
            "context": variant["subject_name"],
        }

        if inv_connected is False:
            if (
                return_rule == "invoker_or_alternative"
                and alt_name is not None
                and final_identity == {"role": "button", "name": alt_name, "context": None}
            ):
                outcome, failed_stage, reason = "PASS", None, "alternative-restored"
            else:
                outcome, failed_stage, reason = "REMOVED", "final", "opener-removed"
        elif inv_visible is False:
            outcome, failed_stage, reason = "ERROR", "final", "unsupported-target"
        elif final_snap["active_is_invoker"] and final_identity == expected_invoker_identity:
            outcome, failed_stage, reason = "PASS", None, "focus-restored"
        else:
            outcome, failed_stage, reason = "FOCUS_MISMATCH", "final", "wrong-focus"

        return {
            "variant_id": variant["variant_id"],
            "outcome": outcome,
            "failed_stage": failed_stage,
            "reason": reason,
            "final_identity": final_identity,
            "invoker_connected": inv_connected,
            "invoker_visible": inv_visible,
            "page_errors": page_errors,
            "blocked_requests": blocked_requests,
            "tabs_pressed": tabs_pressed,
            "settle_sample_count": len(samples),
        }
    finally:
        context.close()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_fixture_builds_separated_from_oracle_valid_manifests_and_clean_sources() -> None:
    assert len(VARIANTS) == 19
    for variant in VARIANTS:
        build_dir = REPO_ROOT / variant["build_root"]
        assert build_dir.is_dir()

        # Compiled root must contain only static assets (no oracle/config/hidden files)
        rel_files = sorted(p.relative_to(build_dir).as_posix() for p in build_dir.rglob("*"))
        assert rel_files == ["app.js", "index.html", "styles.css"]

        # Step 2.1 manifest intake validator accepts every build and matches oracle tree_hash
        build_ref, manifest, _ = resolve_build_ref(
            variant["variant_id"],
            IntakeBuildInput(root=variant["build_root"], entry=variant["entry"]),
            project_root=REPO_ROOT,
        )
        assert build_ref.tree_hash == variant["tree_hash"]
        assert manifest.tree_hash == variant["tree_hash"]
        assert build_ref.asset_count == variant["asset_count"] == 3

        # Zero fault markers across HTML/CSS/JS sources
        for fname in rel_files:
            raw = (build_dir / fname).read_text(encoding="utf-8")
            # Strip harmless standard DOM identifier `preventDefault` before substring scan
            scrubbed = re.sub(r"preventDefault", "", raw, flags=re.IGNORECASE)
            lowered = scrubbed.lower()
            for marker in FAULT_MARKERS:
                assert marker not in lowered, (
                    f"Fault marker {marker!r} found in {variant['build_root']}/{fname}"
                )


def test_paired_builds_share_identical_html_css_and_accessible_structure(browser: Browser) -> None:
    pairs = [
        ("fixtures/dev/candidate", "fixtures/dev/reference"),
        ("fixtures/dev/group-candidate", "fixtures/dev/group-reference"),
        (
            "fixtures/controls/reordered-rows-candidate",
            "fixtures/controls/reordered-rows-reference",
        ),
        ("fixtures/controls/changed-names-candidate", "fixtures/controls/changed-names-reference"),
        ("fixtures/dev/candidate", "fixtures/controls/clean-control"),
    ]
    for cand_rel, ref_rel in pairs:
        cand_dir = REPO_ROOT / cand_rel
        ref_dir = REPO_ROOT / ref_rel
        assert (cand_dir / "index.html").read_bytes() == (ref_dir / "index.html").read_bytes()
        assert (cand_dir / "styles.css").read_bytes() == (ref_dir / "styles.css").read_bytes()
        assert (cand_dir / "app.js").read_bytes() != (ref_dir / "app.js").read_bytes()

    # Verify AX snapshots of dev table and dev group pairs match identically through open stage
    for cand_id, ref_id in (
        ("dev-candidate", "dev-reference"),
        ("dev-group-candidate", "dev-group-reference"),
    ):
        snaps: list[tuple[str, str]] = []
        for vid in (cand_id, ref_id):
            v = VARIANTS_BY_ID[vid]
            with _serve_single_build(REPO_ROOT / v["build_root"]) as url:
                ctx = browser.new_context(service_workers="block")
                try:
                    page = ctx.new_page()
                    page.goto(f"{url}/index.html", timeout=5_000)
                    initial_ax = page.locator("body").aria_snapshot()
                    if v["layout_kind"] == "table":
                        btn = (
                            page.get_by_role("table", name="Bookings", exact=True)
                            .get_by_role("row")
                            .filter(has=page.get_by_role("rowheader", name="Delta", exact=True))
                            .get_by_role("button", name="Edit", exact=True)
                        )
                    else:
                        btn = page.get_by_role("group", name="Delta", exact=True).get_by_role(
                            "button", name="Edit", exact=True
                        )
                    btn.focus()
                    page.keyboard.press("Enter")
                    page.get_by_role("dialog", name="Edit booking", exact=True).wait_for(
                        state="visible", timeout=2_000
                    )
                    open_ax = page.locator("body").aria_snapshot()
                    snaps.append((initial_ax, open_ax))
                finally:
                    ctx.close()
        assert snaps[0] == snaps[1]


@pytest.mark.parametrize("variant", VARIANTS, ids=[v["variant_id"] for v in VARIANTS])
def test_oracle_outcome_stable_across_three_resets(
    browser: Browser,
    variant: dict[str, Any],
) -> None:
    build_dir = REPO_ROOT / variant["build_root"]
    with _serve_single_build(build_dir) as base_url:
        results = [run_oracle_variant(browser, base_url, variant) for _ in range(3)]
    assert browser.contexts == []

    for res in results:
        assert res["blocked_requests"] == []
        assert res["outcome"] == variant["expected_outcome"]
        assert res["failed_stage"] == variant["expected_failed_stage"]
        assert res["reason"] == variant["expected_reason"]
        assert res["final_identity"] == variant["expected_final_identity"]
        assert res["invoker_connected"] == variant["expected_invoker_connected"]
        assert res["invoker_visible"] == variant["expected_invoker_visible"]
        assert len(res["page_errors"]) == variant["expected_page_errors"]

    # All 3 clean resets agree byte-for-byte on non-timing fields
    normalized = [
        {
            "outcome": r["outcome"],
            "failed_stage": r["failed_stage"],
            "reason": r["reason"],
            "final_identity": r["final_identity"],
            "invoker_connected": r["invoker_connected"],
            "invoker_visible": r["invoker_visible"],
            "tabs_pressed": r["tabs_pressed"],
        }
        for r in results
    ]
    assert normalized[0] == normalized[1] == normalized[2]


def test_reordered_rows_reduce_tab_count_preserving_semantic_outcome(browser: Browser) -> None:
    with _serve_single_build(REPO_ROOT / "fixtures/dev/reference") as base_url:
        base_res = run_oracle_variant(browser, base_url, VARIANTS_BY_ID["dev-reference"])
    with _serve_single_build(REPO_ROOT / "fixtures/controls/reordered-rows-reference") as reord_url:
        reord_res = run_oracle_variant(
            browser, reord_url, VARIANTS_BY_ID["reordered-rows-reference"]
        )
    assert reord_res["tabs_pressed"] == 1
    assert base_res["tabs_pressed"] == 2
    assert base_res["outcome"] == reord_res["outcome"] == "PASS"


def test_space_activation_and_button_dismissal_and_distinctions(browser: Browser) -> None:
    # Space activation + button Space/Enter dismissal across table, group, and changed-names
    for vid in (
        "dev-candidate",
        "dev-reference",
        "dev-group-candidate",
        "dev-group-reference",
        "changed-names-candidate",
        "changed-names-reference",
    ):
        variant = VARIANTS_BY_ID[vid]
        with _serve_single_build(REPO_ROOT / variant["build_root"]) as url:
            res = run_oracle_variant(
                browser,
                url,
                variant,
                activation_key="Space",
                dismiss_mode="button",
                dismiss_key="Space",
            )
            assert res["outcome"] == variant["expected_outcome"]
            assert res["reason"] == variant["expected_reason"]
            assert res["final_identity"] == variant["expected_final_identity"]

    # Hidden dialog has open attribute in DOM yet fails visibility check at open
    hidden_dlg = VARIANTS_BY_ID["hidden-dialog"]
    with _serve_single_build(REPO_ROOT / hidden_dlg["build_root"]) as url:
        ctx = browser.new_context(service_workers="block")
        try:
            page = ctx.new_page()
            page.goto(f"{url}/index.html", timeout=5_000)
            page.keyboard.press("Tab")
            page.keyboard.press("Tab")
            page.keyboard.press("Enter")
            assert page.locator("dialog[open]").count() == 1
            assert page.get_by_role("dialog").count() == 0
        finally:
            ctx.close()
        res = run_oracle_variant(browser, url, hidden_dlg)
        assert res["outcome"] == "UNREACHED"
        assert res["failed_stage"] == "open"
        assert res["reason"] == "dialog-not-open"

    # Unremoved hidden opener (connected=True, visible=False) vs disconnected opener (connected=False)
    with _serve_single_build(REPO_ROOT / "fixtures/controls/removed-trigger") as rem_url:
        rem_res = run_oracle_variant(browser, rem_url, VARIANTS_BY_ID["removed-trigger"])
    with _serve_single_build(REPO_ROOT / "fixtures/controls/hidden-opener") as hid_url:
        hid_res = run_oracle_variant(browser, hid_url, VARIANTS_BY_ID["hidden-opener"])

    assert rem_res["invoker_connected"] is False
    assert rem_res["outcome"] == "REMOVED"
    assert rem_res["reason"] == "opener-removed"

    assert hid_res["invoker_connected"] is True
    assert hid_res["invoker_visible"] is False
    assert hid_res["outcome"] == "ERROR"
    assert hid_res["reason"] == "unsupported-target"

    # Confirmed-alternative fails as REMOVED when return_rule is invoker, passes under invoker_or_alternative
    alt_variant = VARIANTS_BY_ID["confirmed-alternative"]
    with _serve_single_build(REPO_ROOT / alt_variant["build_root"]) as alt_url:
        as_invoker = run_oracle_variant(
            browser,
            alt_url,
            alt_variant,
            return_rule_override="invoker",
        )
        as_alt = run_oracle_variant(
            browser,
            alt_url,
            alt_variant,
            return_rule_override="invoker_or_alternative",
        )
    assert as_invoker["outcome"] == "REMOVED"
    assert as_alt["outcome"] == "PASS"
    assert as_alt["reason"] == "alternative-restored"


def test_step31_trace_receipt_matches_oracle_matrix() -> None:
    receipt_path = REPO_ROOT / "evidence/fixtures/step-3.1-traces.json"
    assert receipt_path.is_file()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["schema_version"] == 1
    assert receipt["step"] == "3.1"
    assert receipt["variant_count"] == len(VARIANTS)
    by_id = {row["variant_id"]: row for row in receipt["traces"]}
    assert set(by_id) == set(VARIANTS_BY_ID)
    for vid, expected in VARIANTS_BY_ID.items():
        got = by_id[vid]
        assert got["build_root"] == expected["build_root"]
        assert got["tree_hash"] == expected["tree_hash"]
        assert got["resets_verified"] == 3
        assert got["outcome"] == expected["expected_outcome"]
        assert got["failed_stage"] == expected["expected_failed_stage"]
        assert got["reason"] == expected["expected_reason"]
        assert got["final_identity"] == expected["expected_final_identity"]
        assert got["invoker_connected"] == expected["expected_invoker_connected"]
        assert got["invoker_visible"] == expected["expected_invoker_visible"]
        assert got["page_error_count"] == expected["expected_page_errors"]
        assert got["blocked_request_count"] == 0


@pytest.fixture(scope="module")
def sealed_truth_inputs():
    verified = verify_corpus_freeze(project_root=REPO_ROOT)
    receipt = json.loads(
        (REPO_ROOT / "evidence/fixtures/step-3.2-corpus-truth.json").read_text(encoding="utf-8")
    )
    return verified["dev_cases"] | verified["heldout_cases"], {
        row["case_id"]: row for row in receipt["cases"]
    }


def test_selected_fixture_server_exposes_only_its_assets(sealed_truth_inputs):
    cases, _ = sealed_truth_inputs
    case = cases["h1-wrong-row"]["case"]
    _, _, _, build_root = project_blind_case(case, project_root=REPO_ROOT)
    with _serve_single_build(build_root) as url:
        connection = HTTPConnection(urlsplit(url).netloc, timeout=3)
        try:
            connection.request("GET", "/index.html")
            response = connection.getresponse()
            assert response.status == HTTPStatus.OK
            assert response.read() == (build_root / "index.html").read_bytes()
            for path in (
                case.oracle_ref,
                case.input_ref,
                "fixtures/heldout/h1-reference/index.html",
            ):
                connection.request("GET", f"/{path}")
                response = connection.getresponse()
                assert response.status == HTTPStatus.NOT_FOUND
                response.read()
        finally:
            connection.close()


@pytest.mark.parametrize(
    "case_id",
    [
        "dev-01",
        "dev-02",
        "h1-wrong-row",
        "h2-alt-dismiss",
        "h3-group-context",
        "h4-clean-crowded",
        "h5-ambiguous-dup",
        "h6-unreachable",
    ],
)
def test_sealed_corpus_truth_in_fresh_browser_contexts(browser, sealed_truth_inputs, case_id):
    cases, receipts = sealed_truth_inputs
    info = cases[case_id]
    oracle = info["oracle"]
    expected = oracle.expected
    button_dismissal = case_id == "h2-alt-dismiss"
    variant = {
        "variant_id": case_id,
        "entry": "index.html",
        "layout_kind": "group" if expected.subject.kind == "group_name" else "table",
        "table_name": "Bookings" if oracle.split == "dev" else "Entries",
        "subject_name": expected.subject.name,
        "trigger_name": expected.trigger_name,
        "dialog_name": expected.dialog_name,
        "dismiss_name": "Close" if button_dismissal else "Cancel",
        "initial_focus_name": "Details" if button_dismissal else "Cancel",
        "dismiss_tabs": 1 if button_dismissal else 0,
        "return_rule": expected.return_rule,
    }
    build_roots = {
        role: project_blind_case(info["case"], project_root=REPO_ROOT, role=role)[-1]
        for role in ("candidate", "reference")
    }
    for relative in ("index.html", "styles.css"):
        assert (build_roots["candidate"] / relative).read_bytes() == (
            build_roots["reference"] / relative
        ).read_bytes()

    for role, build_root in build_roots.items():
        recorded = receipts[case_id][role]
        with _serve_single_build(build_root) as url:
            for run in range(3 + int(oracle.supports_reorder)):
                reordered = run == 3
                actual = run_oracle_variant(
                    browser,
                    url,
                    variant,
                    activation_key="Space"
                    if case_id == "h3-group-context" and run == 1
                    else "Enter",
                    dismiss_mode="button" if button_dismissal else "escape",
                    dismiss_key="Space" if button_dismissal else "Escape",
                    reorder=reordered,
                )
                assert not (actual["page_errors"] or actual["blocked_requests"])
                assert actual["outcome"] == getattr(oracle, f"expected_{role}_status")
                assert actual["outcome"] == recorded["status"]
                assert (actual["failed_stage"] or "final") == recorded["stage"]
                assert actual["reason"] == recorded["reason"]
                assert actual["final_identity"] == recorded.get("active")
                if role == "candidate":
                    assert actual["failed_stage"] == oracle.expected_failed_stage
                if not reordered:
                    assert actual["tabs_pressed"] == recorded.get("tabs", 0)
                elif case_id == "h1-wrong-row":
                    assert actual["tabs_pressed"] != recorded["tabs"]
        assert not browser.contexts
