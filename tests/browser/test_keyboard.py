"""Step 4.3 bounded physical keyboard interpreter, cycle, guard, and cap tests."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from focuswitness.browser import BrowserWorkerClient
from focuswitness.config import RuntimeCaps
from focuswitness.contracts import (
    ActionPlan,
    Anchor,
    CompiledNavigationAction,
    ExecutionTrace,
    ExpectedBehavior,
    IntakeBuildInput,
    KeyboardAction,
    SemanticTarget,
    TryPathArgs,
    validate_model_json,
)
from focuswitness.errors import (
    BrowserBoundaryError,
    ContractValidationError,
    PolicyViolationError,
)
from focuswitness.fixtures import snapshot as snapshot_build
from focuswitness.keyboard import (
    ExecutionBudget,
    execute,
    execute_plan,
    tab_until,
)
from focuswitness.observe import SnapshotCache, snapshot
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry

pytestmark = pytest.mark.browser

REPO_ROOT = Path(__file__).resolve().parents[2]
KEYBOARD_PATH = REPO_ROOT / "src" / "focuswitness" / "keyboard.py"


def _doc_html(
    body: str, *, style: str = "", script: str = "", title: str = "Keyboard Probe"
) -> str:
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        f"  <title>{title}</title>\n"
        f"  <style>button:focus {{ outline: 2px solid #0b57d0; }}\n{style}</style>\n"
        "</head>\n"
        f"<body>\n{body}\n"
        f"<script>{script}</script>\n"
        "</body>\n"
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
# 1. Purity, Zero Top-Level Playwright/SDK Imports, No Mouse or Locator Focus
# ---------------------------------------------------------------------------


def test_keyboard_purity_and_no_forbidden_mouse_or_focus_apis() -> None:
    source = KEYBOARD_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(KEYBOARD_PATH))

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".", 1)[0] not in {"openminion", "playwright"}
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".", 1)[0] not in {"openminion", "playwright"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(a.name.split(".", 1)[0] != "openminion" for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".", 1)[0] != "openminion"
        if isinstance(node, ast.Attribute):
            assert node.attr not in {"mouse", "click", "focus", "dblclick", "dispatch_event"}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "press":
                # Only page.keyboard.press(...) is allowed, never locator.press(...)
                assert (
                    isinstance(node.func.value, ast.Attribute)
                    and node.func.value.attr == "keyboard"
                )

    assert "KeyboardEvent" not in source

    code = (
        "import json, sys; "
        "import focuswitness.keyboard; "
        "bad = sorted(m for m in sys.modules "
        "if m == 'openminion' or m.startswith('openminion.') "
        "or m == 'playwright' or m.startswith('playwright.')); "
        "print(json.dumps(bad))"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout) == []


# ---------------------------------------------------------------------------
# 2. All Allowed Keys, Partial Prefixes, Real Loopback Fixtures & Reorder
# ---------------------------------------------------------------------------


def test_partial_prefixes_every_key_and_loopback_pair_and_heldout_execution(page: Page) -> None:
    reg = StaticServerRegistry()
    delta_target = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )

    # 1. Partial prefixes & Space / Escape / Shift+Tab on dev/reference via loopback server
    snap_ref = snapshot_build(
        IntakeBuildInput(root="fixtures/dev/reference", entry="index.html"),
        build_id="kb-ref",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_ref, registry=reg, role="reference") as srv:
        # 1a. Navigation-only partial prefix with Tab + Shift+Tab
        page.goto(srv.entry_url, wait_until="load")
        nav_only = execute(
            page,
            [KeyboardAction(op="key", key="Tab"), KeyboardAction(op="key", key="Tab")],
        )
        assert nav_only.reached_stage == "navigate"
        assert nav_only.trace.complete is False
        assert nav_only.physical_keys_used == 2
        assert [e.stage for e in nav_only.trace.events] == ["initial", "navigate", "navigate"]

        # Start focused on Delta (2nd button) and Shift+Tab cleanly back to Alpha
        page.goto(srv.entry_url, wait_until="load")
        page.locator("tr").filter(has_text="Delta").get_by_role("button", name="Edit").focus()
        rev = execute(page, [{"op": "key", "key": "Shift+Tab"}])
        assert rev.reached_stage == "navigate"
        assert rev.observation.active == SemanticTarget(
            role="button", name="Edit", anchor=Anchor(kind="row_header", name="Alpha")
        )

        # 1b. Open-stage partial prefix using opaque cache token + Space activation
        page.goto(srv.entry_url, wait_until="load")
        cache = SnapshotCache(attempt_id="att_partial")
        cap = snapshot(page, cache=cache)
        try:
            delta_ctrl = next(c for c in cap.controls if c.target == delta_target)
        finally:
            cap.dispose()

        open_prefix = execute(
            page,
            [
                KeyboardAction(op="tab_until", ref=delta_ctrl.id),
                KeyboardAction(op="key", key="Space"),
            ],
            cache=cache,
        )
        assert open_prefix.reached_stage == "open"
        assert open_prefix.trace.complete is False
        assert open_prefix.observation.stage == "open"
        assert open_prefix.observation.dialog == "Edit booking"
        assert open_prefix.observation.inside_dialog is True
        assert open_prefix.observation.subject_binding is not None
        assert open_prefix.observation.subject_binding.subject == "Delta"

        # 1c. Complete ActionPlan on dev/reference (PASS final focus) vs dev/candidate (FOCUS_MISMATCH)
        plan_escape = ActionPlan(
            intent_hash="a" * 64,
            trigger=delta_target,
            dialog_name="Edit booking",
            subject_proof="heading_exact_subject",
            before=(CompiledNavigationAction(op="tab_until", target=delta_target),),
            activate="Enter",
            inside=(),
            dismiss="Escape",
            dismiss_target=None,
            evidence_ids=("obs_1", "obs_2"),
        )
        page.goto(srv.entry_url, wait_until="load")
        res_ref = execute_plan(page, plan_escape, known_subjects=("Alpha", "Delta"))
        assert res_ref.reached_stage == "final"
        assert res_ref.trace.complete is True
        assert res_ref.final_stable is True
        assert res_ref.matches_invoker is True
        assert res_ref.final_active == delta_target
        assert res_ref.invoker_connected is True
        assert res_ref.physical_keys_used == 4  # 2 Tabs (Alpha->Delta), Enter, Escape
        assert len(res_ref.settle_samples) >= 3
        # Verify strict JSON serialization round-trip of ExecutionTrace
        roundtrip = validate_model_json(ExecutionTrace, res_ref.trace.model_dump_json())
        assert roundtrip == res_ref.trace

        # Row reorder changes Tab count from 4 total keys down to 3 without changing target
        page.goto(srv.entry_url, wait_until="load")
        page.evaluate(
            """() => {
              const tbody = document.querySelector('tbody');
              const rows = Array.from(tbody.querySelectorAll('tr'));
              tbody.prepend(rows[1]);
            }"""
        )
        res_reordered = execute_plan(page, plan_escape, known_subjects=("Alpha", "Delta"))
        assert res_reordered.matches_invoker is True
        assert res_reordered.final_active == delta_target
        assert res_reordered.physical_keys_used == 3  # Only 1 Tab needed now!

    snap_cand = snapshot_build(
        IntakeBuildInput(root="fixtures/dev/candidate", entry="index.html"),
        build_id="kb-cand",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_cand, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        res_cand = execute_plan(page, plan_escape, known_subjects=("Alpha", "Delta"))
        assert res_cand.trace.complete is True
        assert res_cand.final_stable is True
        assert res_cand.matches_invoker is False
        assert res_cand.final_active == SemanticTarget(
            role="button", name="Edit", anchor=Anchor(kind="row_header", name="Alpha")
        )

    # 2. H2 alternate button dismissal with Space inside Configure slot dialog
    snap_h2 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h2-candidate", entry="index.html"),
        build_id="kb-h2",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_h2, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        spruce_trig = SemanticTarget(
            role="button", name="Configure", anchor=Anchor(kind="row_header", name="Spruce")
        )
        close_btn = SemanticTarget(
            role="button", name="Close", anchor=Anchor(kind="dialog_name", name="Configure slot")
        )
        plan_h2 = ActionPlan(
            intent_hash="b" * 64,
            trigger=spruce_trig,
            dialog_name="Configure slot",
            subject_proof="heading_exact_subject",
            before=(CompiledNavigationAction(op="tab_until", target=spruce_trig),),
            activate="Enter",
            inside=(CompiledNavigationAction(op="tab_until", target=close_btn),),
            dismiss="Space",
            dismiss_target=close_btn,
            evidence_ids=("obs_a", "obs_b"),
        )
        res_h2 = execute_plan(page, plan_h2, known_subjects=("Maple", "Spruce"))
        assert res_h2.trace.complete is True
        assert res_h2.final_stable is True
        assert res_h2.matches_invoker is False
        assert res_h2.final_active == SemanticTarget(
            role="button", name="Configure", anchor=Anchor(kind="row_header", name="Maple")
        )


# ---------------------------------------------------------------------------
# 3. Grammar, Off-Target Activation Points, Indicator, Duplicates, Premature Escape
# ---------------------------------------------------------------------------


def test_guards_reject_escape_before_open_off_target_both_stages_and_duplicates(
    page: Page,
) -> None:
    page.set_content(
        _doc_html(
            """
            <a href="#top" id="top-link">Skip</a>
            <table aria-label="Rows">
              <tbody>
                <tr><th scope="row">Alpha</th><td><button type="button" id="a">Edit</button></td></tr>
                <tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>
              </tbody>
            </table>
            <dialog id="dlg" aria-labelledby="dt">
              <h2 id="dt">Edit booking</h2>
              <h3 id="ds">Delta</h3>
              <button type="button" id="details">Details</button>
              <button type="button" id="close">Close</button>
            </dialog>
            """,
            script="""
              window.__clicks = 0;
              document.getElementById('a').addEventListener('click', () => { window.__clicks += 1; });
              document.getElementById('d').addEventListener('click', () => {
                window.__clicks += 1;
                document.getElementById('dlg').showModal();
                document.getElementById('details').focus();
              });
              document.getElementById('details').addEventListener('click', () => {
                window.__clicks += 100;
              });
              document.getElementById('close').addEventListener('click', () => {
                window.__clicks += 10;
                document.getElementById('dlg').close();
                document.getElementById('d').focus();
              });
            """,
        )
    )

    delta_t = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )
    close_t = SemanticTarget(
        role="button", name="Close", anchor=Anchor(kind="dialog_name", name="Edit booking")
    )

    # 1. Invalid key / selector / empty prefix rejected BEFORE sending keys
    for bad in (
        [],
        [{"op": "key", "key": "Control+L"}],
        [{"op": "tab_until", "selector": "button:nth-child(2)"}],
    ):
        with pytest.raises(ContractValidationError):
            execute(page, bad)

    # Stale ref rejected with zero physical keys
    with pytest.raises(PolicyViolationError) as exc_stale:
        execute(page, [KeyboardAction(op="tab_until", ref="c_forged")], cache=SnapshotCache())
    assert exc_stale.value.failure.code == "stale-ref"

    # Escape before dialog is open rejected immediately with zero clicks/keys
    with pytest.raises(BrowserBoundaryError) as exc_esc:
        execute(page, [KeyboardAction(op="key", key="Escape")])
    assert exc_esc.value.failure.code == "dialog-not-open"

    # Action disallowed by contract (Enter disallowed when activation_allowed=("Space",))
    with pytest.raises(PolicyViolationError):
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
            ],
            activation_allowed=("Space",),
        )

    # 2. Off-target Activation Point 1: body / link / wrong button (Alpha vs expected Delta)
    with pytest.raises(BrowserBoundaryError) as exc_body:
        execute(page, [KeyboardAction(op="key", key="Enter")])
    assert exc_body.value.failure.code == "off-target-activation"

    page.locator("#top-link").focus()
    with pytest.raises(BrowserBoundaryError) as exc_link:
        execute(page, [KeyboardAction(op="key", key="Enter")])
    assert exc_link.value.failure.code == "off-target-activation"

    alpha_t = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Alpha")
    )
    with pytest.raises(BrowserBoundaryError) as exc_wrong_btn:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=alpha_t),
                KeyboardAction(op="key", key="Enter"),
            ],
            expected_trigger=delta_t,
        )
    assert exc_wrong_btn.value.failure.code == "off-target-activation"
    assert page.evaluate("window.__clicks") == 0  # Enter was NEVER pressed!

    # 3. Off-target Activation Point 2 (inside dialog: focused on Details while Close required)
    with pytest.raises(BrowserBoundaryError) as exc_dismiss_off:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
                # Focus lands on Details; pressing Enter without navigating to Close fails!
                KeyboardAction(op="key", key="Enter"),
            ],
            expected_dismiss_target=close_t,
        )
    assert exc_dismiss_off.value.failure.code == "off-target-activation"
    assert exc_dismiss_off.value.failure.stage == "dismiss"
    assert page.evaluate("window.__clicks") == 1  # Only opener clicked; Details was NEVER clicked!

    # 4. Missing focus indicator caught under require_focus_indicator=True
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>
            </tbody></table>
            """,
            style="button:focus, button:focus-visible { outline: none !important; box-shadow: none !important; }",
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_ind:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
            ],
            require_focus_indicator=True,
        )
    assert exc_ind.value.failure.code == "focus-indicator-missing"

    # 5. Duplicate labels refuse tab_until resolution cleanly
    page.set_content(
        _doc_html(
            """
            <table aria-label="Entries"><tbody>
              <tr><th scope="row">Bramble</th><td><button>Inspect</button></td></tr>
              <tr><th scope="row">Bramble</th><td><button>Inspect</button></td></tr>
            </tbody></table>
            """
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_dup:
        tab_until(
            page,
            SemanticTarget(
                role="button", name="Inspect", anchor=Anchor(kind="row_header", name="Bramble")
            ),
        )
    assert exc_dup.value.failure.code == "ambiguous-subject"


# ---------------------------------------------------------------------------
# 4. Cycle Detection on Node Identity + Stage & Every Hard Runtime Cap
# ---------------------------------------------------------------------------


def test_cycle_detection_and_all_caps_enforced(page: Page) -> None:
    # 1a. Zero focusable elements -> pressing Tab lands back on body -> immediate cycle
    page.set_content(_doc_html("<h1>Empty Page</h1>"))
    with pytest.raises(BrowserBoundaryError) as exc_empty_cycle:
        execute(page, [KeyboardAction(op="key", key="Tab")])
    assert exc_empty_cycle.value.failure.code == "cycle"
    assert exc_empty_cycle.value.failure.stage == "navigate"

    # 1b. Focus trap in JS: tabbing to B2 immediately bounces focus back to B1 -> cycle
    page.set_content(
        _doc_html(
            """
            <button id="b1">First</button>
            <button id="b2">Second</button>
            <button id="b3">Target</button>
            """,
            script="document.getElementById('b2').addEventListener('focus', () => { document.getElementById('b1').focus(); });",
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_trap:
        tab_until(page, SemanticTarget(role="button", name="Target"))
    assert exc_trap.value.failure.code == "cycle"
    assert exc_trap.value.failure.stage == "navigate"

    # 1c. Inside-dialog focus cycle (wrapping back around modal buttons in dismiss stage)
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Delta</th><td><button id="d">Edit</button></td></tr>
            </tbody></table>
            <dialog id="dlg" aria-labelledby="dt">
              <h2 id="dt">Edit booking</h2>
              <h3 id="ds">Delta</h3>
              <button id="b_in1">Stay</button>
              <button id="b_in2">Close</button>
            </dialog>
            """,
            script="""
              document.getElementById('d').addEventListener('click', () => {
                document.getElementById('dlg').showModal();
                document.getElementById('b_in1').focus();
              });
            """,
        )
    )
    delta_t = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )
    # Tabbing forward then wrapping Shift+Tab or cycling inside modal triggers cycle at dismiss stage
    with pytest.raises(BrowserBoundaryError) as exc_in_cycle:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Tab"),
                KeyboardAction(op="key", key="Shift+Tab"),
            ],
        )
    assert exc_in_cycle.value.failure.code == "cycle"
    assert exc_in_cycle.value.failure.stage == "dismiss"

    # 2. Hard caps: max_logical_ops (12 and tightened), max_tab_presses_per_macro (12),
    #    max_physical_keys_per_prefix, max_cumulative_physical_keys, wall timeout, cancel_event
    many_buttons = "\n".join(f"<button id='btn_{i}'>Btn{i}</button>" for i in range(16))
    page.set_content(_doc_html(many_buttons))

    # 2a. Logical operation cap (> 12)
    with pytest.raises(BrowserBoundaryError) as exc_log_cap:
        execute(page, [KeyboardAction(op="key", key="Tab")] * 13)
    assert exc_log_cap.value.failure.code == "action-limit"

    # 2b. Macro tab_until cap (12 Tabs cannot reach 15th button)
    with pytest.raises(BrowserBoundaryError) as exc_macro_cap:
        tab_until(page, SemanticTarget(role="button", name="Btn14"))
    assert exc_macro_cap.value.failure.code == "action-limit"

    # 2c. Tightened max_physical_keys_per_prefix cap (4)
    page.evaluate("document.body.focus()")
    with pytest.raises(BrowserBoundaryError) as exc_prefix_cap:
        execute(
            page,
            [
                CompiledNavigationAction(
                    op="tab_until", target=SemanticTarget(role="button", name="Btn8")
                )
            ],
            caps=RuntimeCaps().tighten(max_logical_ops=4, max_physical_keys_per_prefix=4),
        )
    assert exc_prefix_cap.value.failure.code == "action-limit"

    # 2d. Shared cumulative key budget across consecutive execute calls (cap=5)
    page.set_content(_doc_html(many_buttons))
    shared_budget = ExecutionBudget(
        caps=RuntimeCaps().tighten(
            max_logical_ops=5,
            max_physical_keys_per_prefix=5,
            max_cumulative_physical_keys=5,
        ),
    )
    res1 = execute(
        page,
        [
            KeyboardAction(op="key", key="Tab"),
            KeyboardAction(op="key", key="Tab"),
            KeyboardAction(op="key", key="Tab"),
        ],
        budget=shared_budget,
    )
    assert res1.cumulative_keys_used == 3
    page.set_content(_doc_html(many_buttons))
    with pytest.raises(BrowserBoundaryError) as exc_cum_cap:
        execute(
            page,
            [
                KeyboardAction(op="key", key="Tab"),
                KeyboardAction(op="key", key="Tab"),
                KeyboardAction(op="key", key="Tab"),
            ],
            budget=shared_budget,
        )
    assert exc_cum_cap.value.failure.code == "budget-exhausted"

    # 2e. Wall timeout cap
    page.set_content(_doc_html(many_buttons))
    with pytest.raises(BrowserBoundaryError) as exc_wall:
        execute(
            page,
            [KeyboardAction(op="key", key="Tab")] * 8,
            caps=RuntimeCaps().tighten(path_wall_timeout_ms=10),
        )
    assert exc_wall.value.failure.code == "timeout"

    # 2f. User cancellation event
    ev = threading.Event()
    ev.set()
    with pytest.raises(BrowserBoundaryError) as exc_cancel:
        execute(page, [KeyboardAction(op="key", key="Tab")], cancel_event=ev)
    assert exc_cancel.value.failure.code == "user-cancelled"


# ---------------------------------------------------------------------------
# 5. Fault Precedence, Page Reload/Change, Wrong Subject, Unstable Settle & Removed Trigger
# ---------------------------------------------------------------------------


def test_fault_precedence_document_change_subject_guard_and_settle_oscillation(
    page: Page,
) -> None:
    reg = StaticServerRegistry()
    delta_t = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )

    # 1. Post-close pageerror fault beats focus checks (fixtures/controls/pageerror)
    snap_err = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/pageerror", entry="index.html"),
        build_id="kb-pageerror",
        project_root=REPO_ROOT,
    )
    trace_sink: list[ExecutionTrace] = []
    with SnapshotHttpServer(snap_err, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        with pytest.raises(BrowserBoundaryError) as exc_pe:
            execute(
                page,
                [
                    CompiledNavigationAction(op="tab_until", target=delta_t),
                    KeyboardAction(op="key", key="Enter"),
                    KeyboardAction(op="key", key="Escape"),
                ],
                expected_trigger=delta_t,
                trace_sink=trace_sink,
            )
        assert exc_pe.value.failure.code == "page-error"
        assert len(trace_sink) == 1
        assert trace_sink[0].complete is False
        assert "page-error" in trace_sink[0].faults

    # 2. never-open & never-close fail at open / closed within tightened stage_wait_ms
    snap_no = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/never-open", entry="index.html"),
        build_id="kb-never-open",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_no, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        with pytest.raises(BrowserBoundaryError) as exc_no:
            execute(
                page,
                [
                    CompiledNavigationAction(op="tab_until", target=delta_t),
                    KeyboardAction(op="key", key="Enter"),
                ],
                expected_trigger=delta_t,
                caps=RuntimeCaps().tighten(stage_wait_ms=250),
            )
        assert exc_no.value.failure.code == "dialog-not-open"
        assert exc_no.value.failure.stage == "open"

    snap_nc = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/never-close", entry="index.html"),
        build_id="kb-never-close",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_nc, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        with pytest.raises(BrowserBoundaryError) as exc_nc:
            execute(
                page,
                [
                    CompiledNavigationAction(op="tab_until", target=delta_t),
                    KeyboardAction(op="key", key="Enter"),
                    KeyboardAction(op="key", key="Escape"),
                ],
                expected_trigger=delta_t,
                caps=RuntimeCaps().tighten(stage_wait_ms=250),
            )
        assert exc_nc.value.failure.code == "dialog-not-closed"
        assert exc_nc.value.failure.stage == "closed"

    # 3. wrong-subject control rejects mismatched open dialog before dismissal
    snap_ws = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/wrong-subject", entry="index.html"),
        build_id="kb-wrong-subj",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_ws, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        with pytest.raises(BrowserBoundaryError) as exc_ws:
            execute(
                page,
                [
                    CompiledNavigationAction(op="tab_until", target=delta_t),
                    KeyboardAction(op="key", key="Enter"),
                    KeyboardAction(op="key", key="Escape"),
                ],
                expected_trigger=delta_t,
                known_subjects=("Alpha", "Delta"),
            )
        assert exc_ws.value.failure.code == "subject-unverified"
        assert exc_ws.value.failure.stage == "open"

    # 4. Removed trigger preserves clean trace with invoker_connected=False
    snap_rem = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/removed-trigger", entry="index.html"),
        build_id="kb-removed",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_rem, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        res_rem = execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Escape"),
            ],
            expected_trigger=delta_t,
            known_subjects=("Alpha", "Delta"),
        )
        assert res_rem.trace.complete is True
        assert res_rem.invoker_connected is False
        assert res_rem.matches_invoker is False

    # 5. Focus oscillation during final 100 ms settle tail yields identity-unstable
    # Clear HTTP origin CSP from prior SnapshotHttpServer before inline <script> synthetic test
    page.goto("about:blank")
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Alpha</th><td><button id="a">Edit</button></td></tr>
              <tr><th scope="row">Delta</th><td><button id="d">Edit</button></td></tr>
            </tbody></table>
            <dialog id="dlg" aria-labelledby="dt">
              <h2 id="dt">Edit booking</h2><h3 id="ds">Delta</h3><button id="c">Close</button>
            </dialog>
            """,
            script="""
              const dlg = document.getElementById('dlg');
              document.getElementById('d').addEventListener('click', () => {
                dlg.showModal();
                document.getElementById('c').focus();
              });
              dlg.addEventListener('cancel', (e) => { e.preventDefault(); dlg.close(); });
              dlg.addEventListener('close', () => {
                let n = 0;
                const iv = setInterval(() => {
                  n += 1;
                  document.getElementById(n % 2 === 0 ? 'd' : 'a').focus();
                  if (n >= 10) clearInterval(iv);
                }, 40);
              });
            """,
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_osc:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Escape"),
            ],
            expected_trigger=delta_t,
            run_id=str(uuid.uuid4()),
        )
    assert exc_osc.value.failure.code == "identity-unstable"
    assert exc_osc.value.failure.stage == "final"

    # 6. Same-origin document replacement / reload during execution detected by PageFaultRecorder
    page.goto("about:blank")
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Delta</th><td><button id="d">Edit</button></td></tr>
            </tbody></table>
            """,
            script=(
                "document.getElementById('d').addEventListener('click', () => {"
                "  const freshHtml = document.createElement('html');"
                "  freshHtml.innerHTML = '<body><h1>Replaced</h1></body>';"
                "  document.documentElement.replaceWith(freshHtml);"
                "});"
            ),
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_doc:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
            ],
            expected_trigger=delta_t,
            caps=RuntimeCaps().tighten(stage_wait_ms=250),
        )
    assert exc_doc.value.failure.code == "document-not-ready"


def test_modal_focus_miss_reopen_settle_js_alert_group_plan_and_midflight_cancel(
    page: Page,
) -> None:
    delta_t = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )

    # 1. focus-not-inside-dialog: modal opens visibly without moving focus inside
    page.goto("about:blank")
    page.set_content(
        _doc_html(
            """
            <button type="button" id="outside">Outside</button>
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>
            </tbody></table>
            <div role="dialog" aria-modal="true" aria-labelledby="dt" id="dlg" hidden>
              <h2 id="dt">Edit booking</h2><h3 id="ds">Delta</h3><button type="button" id="c">Close</button>
            </div>
            """,
            script="""
              document.getElementById('d').addEventListener('click', () => {
                document.getElementById('dlg').removeAttribute('hidden');
                document.getElementById('outside').focus();
              });
            """,
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_focus_out:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Escape"),
            ],
            expected_trigger=delta_t,
        )
    assert exc_focus_out.value.failure.code == "focus-not-inside-dialog"
    assert exc_focus_out.value.failure.stage == "open"

    # 2. Dialog closes then reopens mid-settle window -> dialog-not-closed at final stage
    page.goto("about:blank")
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>
            </tbody></table>
            <dialog id="dlg" aria-labelledby="dt">
              <h2 id="dt">Edit booking</h2><h3 id="ds">Delta</h3><button type="button" id="c">Close</button>
            </dialog>
            """,
            script="""
              const dlg = document.getElementById('dlg');
              document.getElementById('d').addEventListener('click', () => {
                dlg.showModal();
                document.getElementById('c').focus();
              });
              dlg.addEventListener('cancel', (e) => { e.preventDefault(); dlg.close(); });
              dlg.addEventListener('close', () => {
                document.getElementById('d').focus();
                setTimeout(() => { if (!dlg.hasAttribute('open')) dlg.showModal(); }, 95);
              });
            """,
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_reopen:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Escape"),
            ],
            expected_trigger=delta_t,
        )
    assert exc_reopen.value.failure.code == "dialog-not-closed"
    assert exc_reopen.value.failure.stage == "final"

    # 3. Unexpected JS alert() during interaction beats dialog checks (fault precedence)
    page.goto("about:blank")
    page.set_content(
        _doc_html(
            """
            <table aria-label="Rows"><tbody>
              <tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>
            </tbody></table>
            """,
            script="""
              document.getElementById('d').addEventListener('click', () => {
                window.alert('Trapped JS dialog');
              });
            """,
        )
    )
    with pytest.raises(BrowserBoundaryError) as exc_alert:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=delta_t),
                KeyboardAction(op="key", key="Enter"),
            ],
            expected_trigger=delta_t,
            caps=RuntimeCaps().tighten(stage_wait_ms=250),
        )
    assert exc_alert.value.failure.code == "unexpected-popup"

    # 4. Group-anchored held-out h3-candidate loopback execution via Space + Escape
    reg = StaticServerRegistry()
    snap_h3 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h3-candidate", entry="index.html"),
        build_id="kb-h3",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_h3, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        summit_t = SemanticTarget(
            role="button",
            name="Open settings",
            anchor=Anchor(kind="group_name", name="Summit"),
        )
        harbor_t = SemanticTarget(
            role="button",
            name="Open settings",
            anchor=Anchor(kind="group_name", name="Harbor"),
        )
        plan_h3 = ActionPlan(
            intent_hash="c" * 64,
            trigger=summit_t,
            dialog_name="Settings",
            subject_proof="heading_exact_subject",
            before=(CompiledNavigationAction(op="tab_until", target=summit_t),),
            activate="Space",
            inside=(),
            dismiss="Escape",
            dismiss_target=None,
            evidence_ids=("obs_1", "obs_2"),
        )
        res_h3 = execute_plan(page, plan_h3, known_subjects=("Harbor", "Summit"))
        assert res_h3.trace.complete is True
        assert res_h3.final_stable is True
        assert res_h3.matches_invoker is False
        assert res_h3.final_active == harbor_t

    # 5. Mid-flight async cancel_event interrupts never-open poll before full stage_wait_ms
    snap_no = snapshot_build(
        IntakeBuildInput(root="fixtures/controls/never-open", entry="index.html"),
        build_id="kb-midcancel",
        project_root=REPO_ROOT,
    )
    with SnapshotHttpServer(snap_no, registry=reg, role="candidate") as srv:
        page.goto(srv.entry_url, wait_until="load")
        mid_ev = threading.Event()
        timer = threading.Timer(0.15, mid_ev.set)
        timer.start()
        try:
            with pytest.raises(BrowserBoundaryError) as exc_mid:
                execute(
                    page,
                    [
                        CompiledNavigationAction(op="tab_until", target=delta_t),
                        KeyboardAction(op="key", key="Enter"),
                    ],
                    expected_trigger=delta_t,
                    cancel_event=mid_ev,
                )
            assert exc_mid.value.failure.code == "user-cancelled"
        finally:
            timer.cancel()


def test_replacement_modal_with_identical_semantics_blocks_dismissal(page: Page) -> None:
    page.set_content(
        _doc_html(
            '<table aria-label="Bookings"><tbody>'
            '<tr><th scope="row">Delta</th><td><button id="edit">Edit</button></td></tr>'
            '</tbody></table><dialog aria-label="Edit booking"><h2>Delta</h2>'
            "<button>Details</button><button>Cancel</button></dialog>",
            script="""
              const original = document.querySelector('dialog');
              document.getElementById('edit').addEventListener('click', () => original.showModal());
              original.addEventListener('keydown', (event) => {
                if (event.key !== 'Tab') return;
                event.preventDefault();
                const replacement = original.cloneNode(true);
                replacement.removeAttribute('open');
                original.replaceWith(replacement);
                replacement.showModal();
                replacement.querySelector('button:last-child').focus();
              });
            """,
        )
    )
    opener = SemanticTarget(
        role="button", name="Edit", anchor=Anchor(kind="row_header", name="Delta")
    )
    with pytest.raises(BrowserBoundaryError) as exc:
        execute(
            page,
            [
                CompiledNavigationAction(op="tab_until", target=opener),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Tab"),
                KeyboardAction(op="key", key="Escape"),
            ],
            expected_trigger=opener,
            expected_dialog_name="Edit booking",
        )
    assert exc.value.failure.code == "identity-unstable"
    assert page.get_by_role("dialog", name="Edit booking").is_visible()
    assert "Escape" not in [event.key for event in exc.value.partial_trace.events]


def test_isolated_worker_uses_grounded_observation_and_bounded_keyboard() -> None:
    registry = StaticServerRegistry()
    build = snapshot_build("fixtures/heldout/h2-reference", project_root=REPO_ROOT)
    expected = ExpectedBehavior(
        subject=Anchor(kind="row_header", name="Spruce"),
        trigger_name="Configure",
        activation="Enter",
        dialog_name="Configure slot",
        dismissal="button",
        dismiss_name="Close",
        return_rule="invoker",
        confirmed_at="2026-12-13T10:00:00Z",
    )
    with SnapshotHttpServer(build, registry=registry), BrowserWorkerClient() as worker:
        (origin,) = registry.active_origins()
        entry_url = f"{origin}/{build.manifest.entry}"
        worker.open_session(entry_url, registry=registry)
        obs = worker.observe()
        ref = next(c.id for c in obs.controls if c.target.anchor == expected.subject)
        prefix = TryPathArgs(
            actions=(
                KeyboardAction(op="tab_until", ref=ref),
                KeyboardAction(op="key", key="Enter"),
                KeyboardAction(op="key", key="Tab"),
                KeyboardAction(op="key", key="Space"),
            )
        )
        result = worker.execute_prefix(prefix, expected=expected)
        assert result.trace.build_hash == build.manifest.tree_hash
        assert result.trace.complete and result.reached_stage == "final"
        assert result.observation.stage == "closed"
        assert result.matches_invoker
        assert [event.key for event in result.trace.events if event.key] == [
            "Tab",
            "Tab",
            "Enter",
            "Tab",
            "Space",
        ]
        worker.open_session(entry_url, registry=registry)
        with pytest.raises(BrowserBoundaryError) as stale:
            worker.execute_prefix(prefix, expected=expected)
        assert stale.value.failure.code == "stale-ref"
