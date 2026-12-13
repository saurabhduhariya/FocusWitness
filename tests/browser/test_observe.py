"""Step 4.2 Chromium AX enumeration, exact locator resolution, focus, and pagination tests."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from focuswitness.config import RuntimeCaps
from focuswitness.contracts import (
    Anchor,
    BrowserObservation,
    IntakeBuildInput,
    SemanticTarget,
    ToolSuccessEnvelope,
    canonical_json_str,
    serialize_tool_response,
)
from focuswitness.errors import (
    BrowserBoundaryError,
    ContractValidationError,
    PolicyViolationError,
)
from focuswitness.fixtures import snapshot as snapshot_build
from focuswitness.observe import (
    MAX_SHORT_TEXT_LEN,
    SnapshotCache,
    check_focus_identity,
    probe_focus,
    resolve,
    snapshot,
)
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry

pytestmark = pytest.mark.browser

REPO_ROOT = Path(__file__).resolve().parents[2]
OBSERVE_PATH = REPO_ROOT / "src" / "focuswitness" / "observe.py"


def _doc_html(body: str, *, style: str = "", title: str = "Observe Probe") -> str:
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        f"  <title>{title}</title>\n"
        f"  <style>{style}</style>\n"
        "</head>\n"
        f"<body>\n{body}\n</body>\n"
        "</html>\n"
    )


@pytest.fixture(scope="module")
def browser() -> Any:
    with sync_playwright() as pw:
        br: Browser = pw.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            yield br
        finally:
            br.close()


@pytest.fixture
def page(browser: Browser) -> Any:
    ctx: BrowserContext = browser.new_context(
        viewport={"width": 1280, "height": 800},
        locale="en-US",
        timezone_id="UTC",
        reduced_motion="reduce",
        service_workers="block",
        accept_downloads=False,
    )
    pg: Page = ctx.new_page()
    try:
        yield pg
    finally:
        ctx.close()


# ---------------------------------------------------------------------------
# 1. Import Isolation
# ---------------------------------------------------------------------------


def test_observe_has_no_sdk_or_top_level_playwright_imports() -> None:
    tree = ast.parse(OBSERVE_PATH.read_text(encoding="utf-8"), filename=str(OBSERVE_PATH))
    forbidden_top: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root in {"openminion", "playwright"}:
                    forbidden_top.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", 1)[0]
            if root in {"openminion", "playwright"}:
                forbidden_top.append(node.module)
    assert forbidden_top == []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(a.name.split(".", 1)[0] != "openminion" for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".", 1)[0] != "openminion"

    code = (
        "import json, sys; "
        "import focuswitness.observe; "
        "bad = sorted(m for m in sys.modules "
        "if m == 'openminion' or m.startswith('openminion.') "
        "or m == 'playwright' or m.startswith('playwright.')); "
        "print(json.dumps(bad))"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout) == []


# ---------------------------------------------------------------------------
# 2. Loopback Static Fixtures (Row, Group, Toolbar, Duplicate, Hidden Dialog)
# ---------------------------------------------------------------------------


def test_real_fixtures_served_over_loopback_ground_rows_groups_and_hidden_dialogs(
    page: Page,
) -> None:
    reg = StaticServerRegistry()

    # H3: unanchored toolbar + two role="group" sections
    snap_h3 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h3-candidate", entry="index.html"),
        build_id="h3-cand",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_h3, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        cap = snapshot(page, stage="initial")
        try:
            assert cap.stage == "initial"
            assert cap.observation.inside_dialog is False
            assert cap.observation.active == "body"
            targets = {c.target for c in cap.controls}
            assert SemanticTarget(role="button", name="Refresh list", anchor=None) in targets
            assert (
                SemanticTarget(
                    role="button",
                    name="Open settings",
                    anchor=Anchor(kind="group_name", name="Harbor"),
                )
                in targets
            )
            assert (
                SemanticTarget(
                    role="button",
                    name="Open settings",
                    anchor=Anchor(kind="group_name", name="Summit"),
                )
                in targets
            )
            assert all(c.matches == 1 for c in cap.controls)
        finally:
            cap.dispose()

        resolved = resolve(
            page,
            SemanticTarget(
                role="button",
                name="Open settings",
                anchor=Anchor(kind="group_name", name="Summit"),
            ),
        )
        try:
            assert resolved.visible is True
            assert resolved.enabled is True
            assert resolved.ax_matches == 1
            assert resolved.locator_matches == 1
        finally:
            resolved.dispose()

    # H5: duplicate Bramble rowheader emits ambiguity count and refuses resolve()
    snap_h5 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h5-candidate", entry="index.html"),
        build_id="h5-cand",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_h5, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        cap_h5 = snapshot(page, stage="initial")
        try:
            bramble_target = SemanticTarget(
                role="button",
                name="Inspect",
                anchor=Anchor(kind="row_header", name="Bramble"),
            )
            bramble_ctrls = [c for c in cap_h5.controls if c.target == bramble_target]
            assert len(bramble_ctrls) == 2
            assert bramble_ctrls[0].id != bramble_ctrls[1].id
            assert all(c.matches == 2 and c.anchor_matches == 2 for c in bramble_ctrls)
        finally:
            cap_h5.dispose()

        with pytest.raises(BrowserBoundaryError) as exc_dup:
            resolve(
                page,
                SemanticTarget(
                    role="button",
                    name="Inspect",
                    anchor=Anchor(kind="row_header", name="Bramble"),
                ),
            )
        assert exc_dup.value.failure.code == "ambiguous-subject"

        alder = resolve(
            page,
            SemanticTarget(
                role="button",
                name="Inspect",
                anchor=Anchor(kind="row_header", name="Alder"),
            ),
        )
        alder.dispose()

    # Hidden collapsed dialog control fixture: collapsed dialog must stay unopen after click
    snap_hid = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/hidden-dialog", entry="index.html"),
        build_id="hid-dlg",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_hid, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        edit_delta = resolve(
            page,
            SemanticTarget(
                role="button",
                name="Edit",
                anchor=Anchor(kind="row_header", name="Delta"),
            ),
        )
        try:
            page.locator("tr").filter(has_text="Delta").get_by_role("button", name="Edit").press(
                "Enter"
            )
            with pytest.raises(BrowserBoundaryError) as exc_open:
                snapshot(page, stage="open")
            assert exc_open.value.failure.code == "dialog-not-open"

            cap_hid = snapshot(page, stage="auto")
            try:
                assert cap_hid.stage == "initial"
                assert cap_hid.observation.dialog is None
                assert all(
                    c.target.anchor is None or c.target.anchor.kind != "dialog_name"
                    for c in cap_hid.controls
                )
            finally:
                cap_hid.dispose()
        finally:
            edit_delta.dispose()


# ---------------------------------------------------------------------------
# 3. ARIA Naming, Privacy Sanitization, Mixed Anchored/Unanchored Collisions
# ---------------------------------------------------------------------------


def test_aria_icon_button_labelledby_whitespace_and_no_private_leakage(page: Page) -> None:
    page.set_content(
        _doc_html(
            """
            <!-- PRIVATE_HTML_COMMENT_MUST_NOT_LEAK -->
            <span id="lbl-action" hidden>Delete   booking</span>
            <table aria-label="Items">
              <tbody>
                <tr data-fault="candidate-only-secret-flag">
                  <th scope="row">  Alpha   North  </th>
                  <td>
                    <button type="button" aria-label="  Edit  icon  ">
                      <span aria-hidden="true">IgnoredVisualText</span>
                      <span style="display:none">HIDDEN_SPAN_SECRET</span>
                    </button>
                  </td>
                </tr>
                <tr>
                  <th scope="row">Beta</th>
                  <td>
                    <button type="button" aria-labelledby="lbl-action">X</button>
                  </td>
                </tr>
              </tbody>
            </table>
            <script>window.__INTERNAL_SECRET = "SUPER_SECRET_SCRIPT_MARKER";</script>
            """
        )
    )
    cap = snapshot(page)
    try:
        serialized = canonical_json_str(cap.observation)
        assert "PRIVATE_HTML_COMMENT" not in serialized
        assert "candidate-only-secret-flag" not in serialized
        assert "HIDDEN_SPAN_SECRET" not in serialized
        assert "SUPER_SECRET_SCRIPT_MARKER" not in serialized
        assert "IgnoredVisualText" not in serialized

        t_icon = SemanticTarget(
            role="button",
            name="Edit icon",
            anchor=Anchor(kind="row_header", name="Alpha North"),
        )
        t_lbl = SemanticTarget(
            role="button",
            name="Delete booking",
            anchor=Anchor(kind="row_header", name="Beta"),
        )
        assert {c.target for c in cap.controls} == {t_icon, t_lbl}
    finally:
        cap.dispose()

    r_icon = resolve(
        page,
        SemanticTarget(
            role="button",
            name="Edit icon",
            anchor=Anchor(kind="row_header", name="Alpha North"),
        ),
    )
    r_icon.dispose()

    with pytest.raises(BrowserBoundaryError) as exc_wrong_visual:
        resolve(
            page,
            SemanticTarget(
                role="button",
                name="IgnoredVisualText",
                anchor=Anchor(kind="row_header", name="Alpha North"),
            ),
        )
    assert exc_wrong_visual.value.failure.code == "target-missing"


def test_mixed_anchored_unanchored_collisions_and_multi_rowheader_rejection(page: Page) -> None:
    page.set_content(
        _doc_html(
            """
            <button type="button" id="toolbar-edit">Edit</button>
            <table aria-label="Bookings">
              <tbody>
                <tr><th scope="row">Alpha</th><td><button type="button">Edit</button></td></tr>
                <tr><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>
                <tr><th scope="row">Bad1</th><th scope="row">Bad2</th><td><button type="button">Modify</button></td></tr>
              </tbody>
            </table>
            """
        )
    )
    cap = snapshot(page)
    try:
        unanchored = [
            c
            for c in cap.controls
            if c.target == SemanticTarget(role="button", name="Edit", anchor=None)
        ]
        alpha = [
            c
            for c in cap.controls
            if c.target
            == SemanticTarget(
                role="button", name="Edit", anchor=Anchor(kind="row_header", name="Alpha")
            )
        ]
        delta = [
            c
            for c in cap.controls
            if c.target
            == SemanticTarget(
                role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
            )
        ]
        assert len(unanchored) == 1
        assert unanchored[0].matches == 3
        assert len(alpha) == 1 and alpha[0].matches == 1
        assert len(delta) == 1 and delta[0].matches == 1
        assert any(u.reason == "multiple-rowheaders-in-row" for u in cap.unsupported_controls)
    finally:
        cap.dispose()

    with pytest.raises(BrowserBoundaryError) as exc_global:
        resolve(page, SemanticTarget(role="button", name="Edit", anchor=None))
    assert exc_global.value.failure.code == "ambiguous-subject"

    with pytest.raises(BrowserBoundaryError) as exc_multi_rh:
        resolve(
            page,
            SemanticTarget(
                role="button",
                name="Modify",
                anchor=Anchor(kind="row_header", name="Bad1"),
            ),
        )
    assert exc_multi_rh.value.failure.code == "ambiguous-subject"


# ---------------------------------------------------------------------------
# 4. Hidden Clones, Disabled Targets, Selected vs Focused, Shadow DOM
# ---------------------------------------------------------------------------


def test_hidden_clones_and_disabled_targets_filter_cleanly(page: Page) -> None:
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows">
              <tbody>
                <tr hidden><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>
                <tr style="display:none"><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>
                <tr style="visibility:hidden"><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>
                <tr aria-hidden="true"><th scope="row">Delta</th><td><button type="button">Edit</button></td></tr>
                <tr class="zero-box"><th scope="row">Delta</th><td><button type="button" class="zero-box">Edit</button></td></tr>
                <tr>
                  <th scope="row">Delta</th>
                  <td>
                    <button type="button">Edit</button>
                    <button type="button" disabled>Delete</button>
                    <button type="button" disabled style="display:none">HiddenDelete</button>
                  </td>
                </tr>
              </tbody>
            </table>
            """,
            style=".zero-box { width: 0; height: 0; overflow: hidden; padding: 0; border: 0; display: block; }",
        )
    )

    cap_default = snapshot(page, include_disabled=False)
    try:
        assert len(cap_default.controls) == 1
        ctrl = cap_default.controls[0]
        assert ctrl.target == SemanticTarget(
            role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
        )
        assert ctrl.matches == 1
        assert ctrl.enabled is True
        assert ctrl.visible is True
        assert len(cap_default.disabled_controls) == 1
        assert cap_default.disabled_controls[0].target.name == "Delete"
        assert cap_default.disabled_controls[0].enabled is False
        assert cap_default.disabled_controls[0].visible is True
    finally:
        cap_default.dispose()

    cap_inc = snapshot(page, include_disabled=True)
    try:
        names = {c.target.name: c for c in cap_inc.controls}
        assert set(names) == {"Edit", "Delete"}
        assert names["Edit"].enabled is True and names["Edit"].visible is True
        assert names["Delete"].enabled is False and names["Delete"].visible is True
    finally:
        cap_inc.dispose()

    del_target = SemanticTarget(
        role="button", name="Delete", anchor=Anchor(kind="row_header", name="Delta")
    )
    with pytest.raises(BrowserBoundaryError) as exc_dis:
        resolve(page, del_target, require_enabled=True)
    assert exc_dis.value.failure.code == "unsupported-target"

    res_dis = resolve(page, del_target, require_enabled=False)
    try:
        assert res_dis.visible is True
        assert res_dis.enabled is False
    finally:
        res_dis.dispose()


def test_disabled_twin_under_identical_locator_still_marks_ambiguity(page: Page) -> None:
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows">
              <tbody>
                <tr>
                  <th scope="row">Delta</th>
                  <td>
                    <button type="button">Edit</button>
                    <button type="button" disabled>Edit</button>
                  </td>
                </tr>
              </tbody>
            </table>
            """
        )
    )
    cap = snapshot(page, include_disabled=False)
    try:
        assert len(cap.controls) == 1
        assert cap.controls[0].matches == 2
    finally:
        cap.dispose()

    with pytest.raises(BrowserBoundaryError) as exc_amb:
        resolve(
            page,
            SemanticTarget(
                role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
            ),
        )
    assert exc_amb.value.failure.code == "ambiguous-subject"


def test_selected_unfocused_returns_focused_false_and_shadow_host_marked_unsupported(
    page: Page,
) -> None:
    page.set_content(
        _doc_html(
            """
            <style>.sel { outline: 2px solid blue; }</style>
            <table aria-label="Rows">
              <tbody>
                <tr aria-selected="true" class="sel">
                  <th scope="row">Delta</th>
                  <td><button type="button" id="delta-btn" aria-selected="true" class="sel">Edit</button></td>
                </tr>
              </tbody>
            </table>
            <a href="#help" id="help-link">Help</a>
            <div id="shadow-host"></div>
            <script>
              const host = document.getElementById('shadow-host');
              const sr = host.attachShadow({mode: 'open'});
              const sbtn = document.createElement('button');
              sbtn.id = 'sbtn';
              sbtn.textContent = 'ShadowBtn';
              sr.appendChild(sbtn);
            </script>
            """
        )
    )
    # 1. aria-selected + visual outline, focus still on body
    cap = snapshot(page)
    try:
        assert cap.focus_probe.active == "body"
        assert cap.controls[0].focused is False
        assert cap.controls[0].aria_selected is True
    finally:
        cap.dispose()

    # 2. Tab moves focus to non-button link -> active is "other", button still focused=False
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    cap_link = snapshot(page)
    try:
        assert cap_link.focus_probe.active == "other"
        assert cap_link.controls[0].focused is False
    finally:
        cap_link.dispose()

    # 3. Focus element inside open shadowRoot -> detected as shadow root & unsupported active
    page.evaluate(
        "document.getElementById('shadow-host').shadowRoot.getElementById('sbtn').focus()"
    )
    cap_shadow = snapshot(page)
    try:
        assert cap_shadow.focus_probe.in_shadow_root is True
        assert cap_shadow.focus_probe.unsupported_active is True
        assert cap_shadow.focus_probe.active == "other"
        assert cap_shadow.controls[0].focused is False
    finally:
        cap_shadow.dispose()

    # 4. Tab back onto real Delta Edit button -> focused=True
    page.locator("#delta-btn").focus()
    cap_foc = snapshot(page)
    try:
        assert cap_foc.controls[0].focused is True
        assert cap_foc.focus_probe.active == SemanticTarget(
            role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
        )
    finally:
        cap_foc.dispose()


# ---------------------------------------------------------------------------
# 5. Reordered Rows, No Ordinals, and DOM Remount Identity Separation
# ---------------------------------------------------------------------------


def test_reordered_rows_and_remount_handle_vs_semantic_identity(page: Page) -> None:
    page.set_content(
        _doc_html(
            """
            <table aria-label="Bookings">
              <tbody id="tb">
                <tr id="row-alpha"><th scope="row">Alpha</th><td><button type="button" id="a-btn">Edit</button></td></tr>
                <tr id="row-delta"><th scope="row">Delta</th><td><button type="button" id="d-btn">Edit</button></td></tr>
              </tbody>
            </table>
            """
        )
    )
    delta_target = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )

    cap_before = snapshot(page)
    try:
        json_text = canonical_json_str(cap_before.observation)
        assert "index" not in json_text
        assert "nth" not in json_text
    finally:
        cap_before.dispose()

    # Resolve handle before reorder, then move row-delta to top in-place and focus it
    resolved_before = resolve(page, delta_target)
    try:
        page.evaluate(
            """() => {
              const tb = document.getElementById('tb');
              const d = document.getElementById('row-delta');
              tb.prepend(d);
              document.getElementById('d-btn').focus();
            }"""
        )
        assert resolved_before.is_connected(page) is True
        assert resolved_before.is_same_element(page) is True

        same_check = check_focus_identity(page, resolved_before)
        assert same_check.handle_connected is True
        assert same_check.matches_handle is True
        assert same_check.matches_semantic is True
        assert same_check.active_semantic == delta_target

        # Now remount the Delta Edit button in DOM with identical accessible label & rowheader
        page.evaluate(
            """() => {
              const oldBtn = document.getElementById('d-btn');
              const freshBtn = document.createElement('button');
              freshBtn.type = 'button';
              freshBtn.id = 'd-btn-remounted';
              freshBtn.textContent = 'Edit';
              oldBtn.replaceWith(freshBtn);
              freshBtn.focus();
            }"""
        )
        assert resolved_before.is_connected(page) is False
        assert resolved_before.is_same_element(page) is False

        remount_check = check_focus_identity(page, resolved_before)
        assert remount_check.handle_connected is False
        assert remount_check.matches_handle is False
        assert remount_check.matches_semantic is True
        assert remount_check.active_semantic == delta_target

        resolved_after = resolve(page, delta_target)
        try:
            assert resolved_after.focused is True
            assert resolved_after.is_same_element(page) is True
        finally:
            resolved_after.dispose()
    finally:
        resolved_before.dispose()


# ---------------------------------------------------------------------------
# 6. Open Modal Containment, Multiple/Non-Modal Dialogs, SubjectBinding Guards
# ---------------------------------------------------------------------------


def test_open_modal_scoping_subject_binding_and_multiple_dialog_rejection(page: Page) -> None:
    # 1. ARIA modal overlay checks: background ignored in open controls, focus outside tracked
    page.set_content(
        _doc_html(
            """
            <button type="button" id="bg-btn">Background Action</button>
            <div role="dialog" aria-label="NonModal" id="non-modal"><button>IgnoreMe</button></div>
            <div role="dialog" aria-modal="true" aria-labelledby="dlg-title" id="modal">
              <h2 id="dlg-title">Edit booking</h2>
              <h3 id="dlg-subj">Delta</h3>
              <button type="button" id="dlg-close">Close</button>
            </div>
            """
        )
    )
    # Focus outside modal -> inside_dialog=False despite modal being open
    page.locator("#bg-btn").focus()
    cap_out = snapshot(page, stage="open", subject_hint="Delta", known_subjects=("Alpha", "Delta"))
    try:
        assert cap_out.stage == "open"
        assert cap_out.observation.dialog == "Edit booking"
        assert cap_out.observation.inside_dialog is False
        assert cap_out.observation.subject_binding is not None
        assert cap_out.observation.subject_binding.kind == "heading_exact_subject"
        assert cap_out.observation.subject_binding.subject == "Delta"
        assert [c.target for c in cap_out.controls] == [
            SemanticTarget(
                role="button",
                name="Close",
                anchor=Anchor(kind="dialog_name", name="Edit booking"),
            )
        ]
    finally:
        cap_out.dispose()

    # Focus inside modal -> inside_dialog=True and active=Close button
    page.locator("#dlg-close").focus()
    cap_in = snapshot(page, stage="open", subject_hint="Delta", known_subjects=("Alpha", "Delta"))
    try:
        assert cap_in.observation.inside_dialog is True
        assert cap_in.observation.active == SemanticTarget(
            role="button",
            name="Close",
            anchor=Anchor(kind="dialog_name", name="Edit booking"),
        )
    finally:
        cap_in.dispose()

    # 2. Title with delimited subject vs prefix trap + conflicting inner heading
    page.set_content(
        _doc_html(
            """
            <div role="dialog" aria-modal="true" aria-labelledby="t1">
              <h2 id="t1">Edit Alpha East</h2>
              <button type="button">Close</button>
            </div>
            """
        )
    )
    cap_prefix = snapshot(
        page, stage="open", subject_hint="Alpha", known_subjects=("Alpha", "Alpha East")
    )
    try:
        assert cap_prefix.observation.subject_binding is None
    finally:
        cap_prefix.dispose()

    # Conflicting inner heading overrides title claim ("Edit Delta" heading says "Alpha")
    page.set_content(
        _doc_html(
            """
            <div role="dialog" aria-modal="true" aria-labelledby="t1">
              <h2 id="t1">Edit Delta</h2>
              <h3>Alpha</h3>
              <button type="button">Close</button>
            </div>
            """
        )
    )
    cap_conflict = snapshot(
        page, stage="open", subject_hint="Delta", known_subjects=("Alpha", "Delta")
    )
    try:
        assert cap_conflict.observation.subject_binding is None
    finally:
        cap_conflict.dispose()

    # 3. Multiple visible open modals -> multiple-dialogs failure
    page.set_content(
        _doc_html(
            """
            <dialog open aria-label="First"><button>One</button></dialog>
            <dialog open aria-label="Second"><button>Two</button></dialog>
            """
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_multi:
        snapshot(page)
    assert exc_multi.value.failure.code == "multiple-dialogs"


# ---------------------------------------------------------------------------
# 7. Byte-Bounded Pagination, Early Spill, AX Cap (2000), Eligible Cap, Stale Tokens
# ---------------------------------------------------------------------------


def test_pagination_byte_budget_early_spill_oversize_and_ax_node_cap(page: Page) -> None:
    # 1. With active="body", 10 normal buttons -> 3 pages (4, 4, 2), each <= 960 UTF-8 bytes
    btns = "\n".join(
        f'<tr><th scope="row">Row{i:02d}</th><td><button type="button">Edit</button></td></tr>'
        for i in range(10)
    )
    page.set_content(_doc_html(f"<table><tbody>{btns}</tbody></table>"))

    cache_body = SnapshotCache(attempt_id="att_body")
    cap_body = snapshot(page, cache=cache_body)
    try:
        assert len(cap_body.controls) == 10
        assert len(cap_body.pages) == 3
        assert [len(pg.controls) for pg in cap_body.pages] == [4, 4, 2]
        for pg in cap_body.pages:
            encoded = serialize_tool_response(
                ToolSuccessEnvelope(ok=True, obs=pg, trace_id="tr_0123456789abcdef"),
                max_bytes=960,
            )
            assert len(encoded.encode("utf-8")) <= 960
    finally:
        cap_body.dispose()

    # 1b. Focusing Row09 (last row) populates active=SemanticTarget on page 1 and spills cleanly <= 960B
    page.locator("tr").filter(has_text="Row09").get_by_role("button", name="Edit").focus()

    cache = SnapshotCache(attempt_id="att_1")
    cap = snapshot(page, cache=cache)
    try:
        assert len(cap.controls) == 10
        assert len(cap.pages) >= 3
        expected_row09 = SemanticTarget(
            role="button", name="Edit", anchor=Anchor(kind="row_header", name="Row09")
        )
        assert cap.observation.active == expected_row09
        collected: list[SemanticTarget] = []
        cur_obs: BrowserObservation = cap.observation
        visited_pages = 0
        while True:
            visited_pages += 1
            encoded = serialize_tool_response(
                ToolSuccessEnvelope(ok=True, obs=cur_obs, trace_id="tr_0123456789abcdef"),
                max_bytes=960,
            )
            assert len(encoded.encode("utf-8")) <= 960
            collected.extend(c.target for c in cur_obs.controls)
            if cur_obs.complete:
                assert cur_obs.next_cursor is None
                break
            assert cur_obs.next_cursor is not None
            # Idempotent repeated read of same cursor yields identical immutable observation
            again = cache.page_by_cursor(
                cur_obs.next_cursor, attempt_id="att_1", expected_stage="initial"
            )
            again2 = cache.page_by_cursor(
                cur_obs.next_cursor, attempt_id="att_1", expected_stage="initial"
            )
            assert again == again2
            cur_obs = again

        assert visited_pages == len(cap.pages)
        assert len(collected) == 10
        assert any(c.target == expected_row09 and c.focused is True for c in cur_obs.controls)
        assert sum(1 for pg in cap.pages for c in pg.controls if c.focused) == 1

        # Stale/cross-attempt/wrong-stage/wrong-page-size cursor and control token checks
        first_cursor = cap.observation.next_cursor
        assert first_cursor is not None
        with pytest.raises(PolicyViolationError) as exc_bad_cur:
            cache.page_by_cursor("cur_nonexistent")
        assert exc_bad_cur.value.failure.code == "stale-ref"

        with pytest.raises(PolicyViolationError) as exc_att:
            cache.page_by_cursor(first_cursor, attempt_id="att_other")
        assert exc_att.value.failure.code == "stale-ref"

        with pytest.raises(PolicyViolationError) as exc_stg:
            cache.page_by_cursor(first_cursor, expected_stage="open")
        assert exc_stg.value.failure.code == "stale-ref"

        with pytest.raises(PolicyViolationError) as exc_psz:
            cache.page_by_cursor(first_cursor, page_size=2)
        assert exc_psz.value.failure.code == "stale-ref"

        ctrl_tok = cap.controls[0].id
        found = cache.lookup_control(
            ctrl_tok, snapshot_id=cap.snapshot_id, expected_stage="initial"
        )
        assert found.target == cap.controls[0].target
        with pytest.raises(PolicyViolationError) as exc_tok_stg:
            cache.lookup_control(ctrl_tok, expected_stage="open")
        assert exc_tok_stg.value.failure.code == "stale-ref"
        with pytest.raises(PolicyViolationError) as exc_tok_missing:
            cache.lookup_control("c_doesnotexist")
        assert exc_tok_missing.value.failure.code == "stale-ref"
    finally:
        cap.dispose()

    # 2. Long disambiguating labels force early pagination without truncation,
    #    and >96 char name is marked unsupported
    long_row_a = "RowAlpha_" + ("A" * 80)
    long_btn_a = "TriggerButton_" + ("B" * 75)
    long_row_b = "RowBeta__" + ("C" * 80)
    long_btn_b = "TriggerButton_" + ("D" * 75)
    long_row_c = "RowGamma_" + ("E" * 80)
    long_btn_c = "TriggerButton_" + ("F" * 75)
    too_long_btn = "TooLong_" + ("Z" * (MAX_SHORT_TEXT_LEN + 5))
    page.set_content(
        _doc_html(
            f"""
            <table><tbody>
              <tr><th scope="row">{long_row_a}</th><td><button>{long_btn_a}</button></td></tr>
              <tr><th scope="row">{long_row_b}</th><td><button>{long_btn_b}</button></td></tr>
              <tr><th scope="row">{long_row_c}</th><td><button>{long_btn_c}</button></td></tr>
              <tr><th scope="row">OverRow</th><td><button>{too_long_btn}</button></td></tr>
            </tbody></table>
            """
        )
    )
    cap_long = snapshot(page)
    try:
        assert len(cap_long.controls) == 3
        assert len(cap_long.pages) >= 2  # Forced earlier than 4 controls by 960-byte cap!
        assert any(u.reason == "oversize-name" for u in cap_long.unsupported_controls)
        for pg in cap_long.pages:
            raw_json = serialize_tool_response(ToolSuccessEnvelope(ok=True, obs=pg))
            assert len(raw_json.encode("utf-8")) <= 960
        emitted_names = {c.target.name for c in cap_long.controls}
        assert emitted_names == {long_btn_a, long_btn_b, long_btn_c}
    finally:
        cap_long.dispose()

    # 3. >32 eligible controls capped cleanly at caps.max_eligible_controls (32)
    many_btns = "\n".join(
        f'<tr><th scope="row">Item{i:02d}</th><td><button type="button">Act</button></td></tr>'
        for i in range(36)
    )
    page.set_content(_doc_html(f"<table><tbody>{many_btns}</tbody></table>"))
    cap_32 = snapshot(page)
    try:
        assert cap_32.truncated is True
        assert len(cap_32.controls) == 32
    finally:
        cap_32.dispose()

    # 3b. Tightened operator caps also bound eligible controls cleanly
    cap_tight = snapshot(page, caps=RuntimeCaps().tighten(max_eligible_controls=5))
    try:
        assert cap_tight.truncated is True
        assert len(cap_tight.controls) == 5
    finally:
        cap_tight.dispose()

    # 3c. Single control exceeding tightened max_tool_payload_bytes is excluded as unsupported
    page.set_content(
        _doc_html(
            '<table><tbody><tr><th scope="row">Normal</th><td>'
            f'<button type="button">{"LongSingle_" + ("M" * 60)}</button>'
            "</td></tr></tbody></table>"
        )
    )
    cap_single_over = snapshot(page, caps=RuntimeCaps().tighten(max_tool_payload_bytes=330))
    try:
        assert cap_single_over.controls == ()
        assert any(
            u.reason == "oversized-control-payload" for u in cap_single_over.unsupported_controls
        )
    finally:
        cap_single_over.dispose()

    # 4. >2000 AX nodes triggers hard scope-denied abort
    huge_divs = "".join(f"<span>n{i}</span>" for i in range(2100))
    page.set_content(_doc_html(f"<div>{huge_divs}</div>"))
    with pytest.raises(BrowserBoundaryError) as exc_ax:
        snapshot(page)
    assert exc_ax.value.failure.code == "scope-denied"


def test_resolve_rejects_unnormalized_or_absent_targets_and_focus_probe_reads_safely(
    page: Page,
) -> None:
    page.set_content(_doc_html('<button type="button" id="solo">Only Button</button>'))
    with pytest.raises(ContractValidationError):
        resolve(page, SemanticTarget(role="button", name="Only   Button"))

    with pytest.raises(BrowserBoundaryError) as exc_miss:
        resolve(
            page,
            SemanticTarget(
                role="button", name="Edit", anchor=Anchor(kind="row_header", name="MissingRow")
            ),
        )
    assert exc_miss.value.failure.code == "target-missing"

    p_initial = probe_focus(page)
    assert p_initial.active == "body"
    assert p_initial.doc_connected is True
    assert p_initial.frame_count == 1


def test_lifecycle_h2_groups_stage_guards_quoted_dialog_and_child_frame_refusal(
    page: Page,
) -> None:
    # 1. Collapsed zero-box group clone is filtered while duplicate visible groups raise ambiguity
    page.set_content(
        _doc_html(
            """
            <style>.zero { width: 0; height: 0; overflow: hidden; }</style>
            <section role="group" aria-labelledby="g-hid" class="zero">
              <h2 id="g-hid">Harbor</h2><button type="button">Open</button>
            </section>
            <section role="group" aria-labelledby="g-vis">
              <h2 id="g-vis">Harbor</h2><button type="button">Open</button>
            </section>
            """
        )
    )
    cap_grp = snapshot(page)
    try:
        assert [c.target for c in cap_grp.controls] == [
            SemanticTarget(
                role="button", name="Open", anchor=Anchor(kind="group_name", name="Harbor")
            )
        ]
        assert cap_grp.controls[0].matches == 1
    finally:
        cap_grp.dispose()

    # 2. Full 3-stage (initial -> open -> closed) loopback inspection on held-out h2-candidate
    reg = StaticServerRegistry()
    snap_h2 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h2-candidate", entry="index.html"),
        build_id="h2-cand",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_h2, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        cap_init = snapshot(page, stage="initial")
        cap_init.dispose()

        spruce = resolve(
            page,
            SemanticTarget(
                role="button", name="Configure", anchor=Anchor(kind="row_header", name="Spruce")
            ),
        )
        try:
            page.locator("tr").filter(has_text="Spruce").get_by_role(
                "button", name="Configure"
            ).press("Enter")
            # Initial/closed stage assertions fail cleanly while modal is open
            with pytest.raises(BrowserBoundaryError) as exc_pre:
                snapshot(page, stage="initial")
            assert exc_pre.value.failure.code == "preexisting-dialog"
            with pytest.raises(BrowserBoundaryError) as exc_noclose:
                snapshot(page, stage="closed")
            assert exc_noclose.value.failure.code == "dialog-not-closed"

            cap_open = snapshot(
                page, stage="open", subject_hint="Spruce", known_subjects=("Maple", "Spruce")
            )
            try:
                assert cap_open.observation.dialog == "Configure slot"
                assert cap_open.observation.inside_dialog is True
                assert cap_open.observation.subject_binding is not None
                assert cap_open.observation.subject_binding.kind == "heading_exact_subject"
                in_names = {c.target.name for c in cap_open.controls}
                assert in_names == {"Details", "Close"}
            finally:
                cap_open.dispose()

            page.get_by_role("dialog", name="Configure slot", exact=True).get_by_role(
                "button", name="Close", exact=True
            ).press("Space")
            cap_closed = snapshot(page, stage="closed")
            cap_closed.dispose()
        finally:
            spruce.dispose()

    # 3. Dialog name containing escaped quotes preserves full exact accessible name
    page.set_content(
        _doc_html(
            """
            <dialog open aria-label='Edit "Delta"'>
              <button type="button">Close</button>
            </dialog>
            """
        )
    )
    cap_quote = snapshot(
        page, stage="open", subject_hint="Delta", known_subjects=("Alpha", "Delta")
    )
    try:
        assert cap_quote.observation.dialog == 'Edit "Delta"'
        assert cap_quote.observation.subject_binding is not None
        assert cap_quote.observation.subject_binding.kind == "title_with_subject"
    finally:
        cap_quote.dispose()

    # 4. Nested iframe document fails closed immediately
    page.set_content(_doc_html('<iframe srcdoc="<p>Nested</p>" title="sub"></iframe>'))
    with pytest.raises(BrowserBoundaryError) as exc_frm:
        snapshot(page)
    assert exc_frm.value.failure.code == "blocked-request"


def test_dialog_name_and_resolution_are_bound_to_the_actual_modal(page: Page) -> None:
    page.set_content(
        '<button>Outside</button><div role="dialog" aria-label="Unrelated"><button>Other</button></div>'
        '<div role="dialog" aria-modal="true"><button>Cancel</button></div>'
    )
    with pytest.raises(BrowserBoundaryError) as unnamed:
        snapshot(page, stage="open")
    assert unnamed.value.failure.code == "unsupported-target"

    page.set_content(
        '<button>Outside</button><div role="dialog" aria-modal="true" aria-label="Exact">'
        "<button>Cancel</button></div>"
    )
    outside = SemanticTarget(role="button", name="Outside")
    for stage, code in (("initial", "preexisting-dialog"), ("closed", "dialog-not-closed")):
        with pytest.raises(BrowserBoundaryError) as blocked:
            resolve(page, outside, stage=stage)
        assert blocked.value.failure.code == code
