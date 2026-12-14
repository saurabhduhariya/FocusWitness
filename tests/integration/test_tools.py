"""Step 5.1 integration tests for typed browser tool adapters, receipts, and isolated SDK runtime."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from focuswitness.browser import BrowserWorkerClient
from focuswitness.config import RuntimeCaps
from focuswitness.contracts import (
    Anchor,
    ExpectedBehavior,
    IntakeBuildInput,
    KeyboardAction,
    Proposal,
    ProviderMeta,
    ToolErrorEnvelope,
    ToolEvent,
    ToolResponse,
    ToolSuccessEnvelope,
    canonical_json_str,
    validate_model_json,
)
from focuswitness.errors import BrowserBoundaryError, PolicyViolationError, SdkBoundaryError
from focuswitness.evidence import create_run, load_events
from focuswitness.fixtures import snapshot as snapshot_build
from focuswitness.sdk import (
    WireToolShape,
    run_sdk_turn,
    validate_and_capture_wire_payload,
)
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry
from focuswitness.tools import (
    DESCRIBE_CONTROLS_DESCRIPTION,
    DESCRIBE_CONTROLS_NAME,
    TRY_PATH_DESCRIPTION,
    TRY_PATH_NAME,
    BrowserToolSession,
    build_agent_tools,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_PATH = REPO_ROOT / "src" / "focuswitness" / "tools.py"
SDK_PATH = REPO_ROOT / "src" / "focuswitness" / "sdk.py"
GROQ_PROFILE = REPO_ROOT / "examples" / "groq.json"
SHARED_CSS = (REPO_ROOT / "fixtures/dev/candidate/styles.css").read_text(encoding="utf-8")

CONFIRMED_DELTA = ExpectedBehavior(
    subject=Anchor(kind="row_header", name="Delta"),
    trigger_name="Edit",
    activation="either",
    dialog_name=None,
    dismissal="button",
    dismiss_name=None,
    return_rule="invoker",
    confirmed_at="2026-12-13T10:00:00Z",
)


def _write_build(root: Path, *, html: str, js: str, css: str = SHARED_CSS) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(html, encoding="utf-8")
    (root / "styles.css").write_text(css, encoding="utf-8")
    (root / "app.js").write_text(js, encoding="utf-8")
    return root


def _make_server(
    tmp_path: Path,
    *,
    name: str,
    html: str,
    js: str,
    role: str = "candidate",
) -> tuple[StaticServerRegistry, SnapshotHttpServer]:
    _write_build(tmp_path / name, html=html, js=js)
    snap = snapshot_build(
        IntakeBuildInput(root=name, entry="index.html"),
        build_id=name,
        project_root=tmp_path,
    )
    registry = StaticServerRegistry()
    server = SnapshotHttpServer(snap, registry=registry, role=role)  # type: ignore[arg-type]
    return registry, server


# ---------------------------------------------------------------------------
# 1. Purity, Zero Playwright Imports, Scopes, and Module-Scope Annotations
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.sdk_offline
def test_tools_and_sdk_have_no_playwright_imports_and_preserve_contracts(tmp_path: Path) -> None:
    for path in (TOOLS_PATH, SDK_PATH):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".", 1)[0] != "playwright" for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] != "playwright"

    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json, sys, focuswitness.tools, focuswitness.sdk; "
                "bad = [m for m in sys.modules if m == 'playwright' or m.startswith('playwright.')]; "
                "print(json.dumps(bad))"
            ),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout) == []

    reg, srv = _make_server(
        tmp_path,
        name="schema-check",
        html=(
            '<!doctype html><html lang="en"><head><title>T</title>'
            '<link rel="stylesheet" href="styles.css"></head><body>'
            '<h1>Bookings</h1><table><tbody><tr><th scope="row">Delta</th>'
            '<td><button type="button">Edit</button></td></tr></tbody></table>'
            '<script src="app.js" defer></script></body></html>'
        ),
        js="(() => {})();\n",
    )
    with srv:
        session = BrowserToolSession(server=srv, registry=reg, expected=CONFIRMED_DELTA)
        try:
            describe_controls, try_path = build_agent_tools(session)
            desc_decl = describe_controls.tool_decl  # type: ignore[attr-defined]
            try_decl = try_path.tool_decl  # type: ignore[attr-defined]

            assert desc_decl.name == DESCRIBE_CONTROLS_NAME
            assert desc_decl.description == DESCRIBE_CONTROLS_DESCRIPTION
            assert desc_decl.min_scope == "READ_ONLY"
            assert desc_decl.idempotent is True

            assert try_decl.name == TRY_PATH_NAME
            assert try_decl.description == TRY_PATH_DESCRIPTION
            assert try_decl.min_scope == "WRITE_SAFE"
            assert try_decl.idempotent is False

            desc_schema = describe_controls.tool_args_model.model_json_schema()  # type: ignore[attr-defined]
            try_schema = try_path.tool_args_model.model_json_schema()  # type: ignore[attr-defined]
            assert desc_schema["additionalProperties"] is False
            assert list(desc_schema["properties"]) == ["cursor"]
            assert try_schema["additionalProperties"] is False
            assert list(try_schema["properties"]) == ["actions"]
            assert "$defs" in try_schema and "KeyboardAction" in try_schema["$defs"]
        finally:
            session.close()


# ---------------------------------------------------------------------------
# 2. Pagination, 960-Byte Envelope Cap, Independent Sessions, Reference Block
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_describe_pagination_byte_cap_foreign_tokens_and_reference_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows_html = "\n".join(
        f'<tr><th scope="row">Item{i:02d}</th><td><button type="button">Edit</button></td></tr>'
        for i in range(10)
    )
    html_10 = (
        '<!doctype html><html lang="en"><head><title>Many</title>'
        '<link rel="stylesheet" href="styles.css"></head><body>'
        f"<h1>Items</h1><table><tbody>{rows_html}</tbody></table>"
        '<script src="app.js" defer></script></body></html>'
    )

    reg_ref, srv_ref = _make_server(
        tmp_path,
        name="ref-build",
        html=html_10,
        js="(() => {})();\n",
        role="reference",
    )
    with srv_ref:
        with pytest.raises(PolicyViolationError) as exc_ref:
            BrowserToolSession(server=srv_ref, registry=reg_ref, expected=CONFIRMED_DELTA)
        assert exc_ref.value.failure.code == "scope-denied"

    reg1, srv1 = _make_server(tmp_path, name="cand-one", html=html_10, js="(() => {})();\n")
    reg2, srv2 = _make_server(
        tmp_path,
        name="cand-two",
        html=(
            '<!doctype html><html lang="en"><head><title>Two</title>'
            '<link rel="stylesheet" href="styles.css"></head><body>'
            '<h1>Two</h1><table><tbody><tr><th scope="row">Delta</th>'
            '<td><button type="button">Edit</button></td></tr></tbody></table>'
            '<script src="app.js" defer></script></body></html>'
        ),
        js="(() => {})();\n",
    )

    observed_pages = []
    real_observe_pages = BrowserWorkerClient.observe_pages

    def record_pages(worker, **kwargs):
        response = real_observe_pages(worker, **kwargs)
        observed_pages.extend(response.pages)
        return response

    monkeypatch.setattr(BrowserWorkerClient, "observe_pages", record_pages)
    with srv1, srv2:
        sess1 = BrowserToolSession(server=srv1, registry=reg1, expected=CONFIRMED_DELTA)
        sess2 = BrowserToolSession(server=srv2, registry=reg2, expected=CONFIRMED_DELTA)
        try:
            desc1, try1 = build_agent_tools(sess1)
            desc2, try2 = build_agent_tools(sess2)

            pages: list[Any] = []
            raw = desc1()
            unpublished_ref = observed_pages[1].controls[0].id
            assert unpublished_ref not in sess1.issued_control_targets
            hidden = validate_model_json(
                ToolResponse, try1([KeyboardAction(op="tab_until", ref=unpublished_ref)])
            )
            assert isinstance(hidden, ToolErrorEnvelope) and hidden.code == "stale-ref"
            assert sess1.cumulative_keys_used == 0
            hidden_cursor = observed_pages[1].next_cursor
            assert hidden_cursor is not None
            hidden = validate_model_json(ToolResponse, desc1(cursor=hidden_cursor))
            assert isinstance(hidden, ToolErrorEnvelope) and hidden.code == "stale-ref"
            while True:
                assert len(raw.encode("utf-8")) <= 960
                env = validate_model_json(ToolResponse, raw, max_bytes=960)
                assert isinstance(env, ToolSuccessEnvelope)
                pages.append(env.obs)
                if env.obs.complete:
                    break
                assert env.obs.next_cursor is not None
                raw = desc1(cursor=env.obs.next_cursor)

            assert len(pages) == 3
            assert {page.snapshot_id for page in pages} == {pages[0].snapshot_id}
            assert unpublished_ref in sess1.issued_control_targets
            all_ctrl_ids = [c.id for p in pages for c in p.controls]
            assert len(all_ctrl_ids) == 10

            # Using sess1 cursor or control token inside independent sess2 executes ZERO browser work
            foreign_cursor = pages[0].next_cursor
            assert foreign_cursor is not None
            err_cur = validate_model_json(ToolResponse, desc2(cursor=foreign_cursor))
            assert isinstance(err_cur, ToolErrorEnvelope)
            assert err_cur.ok is False and err_cur.code == "stale-ref"
            assert sess2._baseline_worker is None

            foreign_ref_reply = try2([KeyboardAction(op="tab_until", ref=all_ctrl_ids[0])])
            err_ref = validate_model_json(ToolResponse, foreign_ref_reply)
            assert isinstance(err_ref, ToolErrorEnvelope)
            assert err_ref.ok is False and err_ref.code == "stale-ref"
            assert sess2.traces == ()
            assert sess2.cumulative_keys_used == 0

            # Stale empty/unknown cursor
            bad_cur = validate_model_json(ToolResponse, desc1(cursor="cur_not_real"))
            assert isinstance(bad_cur, ToolErrorEnvelope) and bad_cur.code == "stale-ref"
        finally:
            sess1.close()
            sess2.close()

    # Over-tightened response byte ceiling forces safe short error envelope without leaking raw exception text
    reg_tiny, srv_tiny = _make_server(
        tmp_path, name="cand-tiny", html=html_10, js="(() => {})();\n"
    )
    with srv_tiny:
        tiny_caps = RuntimeCaps().tighten(max_tool_payload_bytes=200)
        sess_tiny = BrowserToolSession(
            server=srv_tiny, registry=reg_tiny, expected=CONFIRMED_DELTA, caps=tiny_caps
        )
        try:
            desc_tiny, _ = build_agent_tools(sess_tiny)
            reply = desc_tiny()
            assert len(reply.encode("utf-8")) <= 200
            parsed = validate_model_json(ToolResponse, reply, max_bytes=200)
            assert isinstance(parsed, ToolErrorEnvelope)
            assert parsed.code == "scope-denied"
        finally:
            sess_tiny.close()

    def wrong_snapshot(worker, **kwargs):
        response = real_observe_pages(worker, **kwargs)
        foreign_page = response.pages[1].model_copy(update={"snapshot_id": "snap_unrelated"})
        return response.model_copy(
            update={"pages": (response.observation, foreign_page, *response.pages[2:])}
        )

    monkeypatch.setattr(BrowserWorkerClient, "observe_pages", wrong_snapshot)
    with srv1, BrowserToolSession(server=srv1, registry=reg1, expected=CONFIRMED_DELTA) as session:
        invalid = validate_model_json(ToolResponse, session.invoke_describe_controls())
        assert isinstance(invalid, ToolErrorEnvelope) and invalid.code == "scope-denied"
        assert not session.observations and not session.issued_control_targets


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_baseline_startup_error_reaps_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry, server = _make_server(
        tmp_path,
        name="startup-fault",
        html='<!doctype html><html lang="en"><body><button>Edit</button></body></html>',
        js="(() => {})();",
    )
    workers = []
    start = BrowserWorkerClient._ensure_started

    def fail_after_start(worker, **kwargs):
        start(worker, **kwargs)
        assert worker.is_running()
        workers.append(worker)
        raise BrowserBoundaryError("Synthetic startup failure", stage="initial", code="timeout")

    monkeypatch.setattr(BrowserWorkerClient, "_ensure_started", fail_after_start)
    with (
        server,
        BrowserToolSession(server=server, registry=registry, expected=CONFIRMED_DELTA) as session,
    ):
        reply = validate_model_json(ToolResponse, session.invoke_describe_controls())
        assert isinstance(reply, ToolErrorEnvelope) and reply.code == "timeout"
        assert len(workers) == 1 and not workers[0].is_running()
        assert not session.active_baseline_worker


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_failed_key_is_charged_when_fault_precedes_trace_event(tmp_path: Path) -> None:
    registry, server = _make_server(
        tmp_path,
        name="navigation-fault",
        html=(
            '<!doctype html><html lang="en"><body><h1>Booking</h1>'
            '<button type="button">Edit</button><script src="app.js" defer></script>'
            "</body></html>"
        ),
        js="""document.querySelector('button').addEventListener('focus', () => {
          throw new Error('Synthetic focus fault');
        });""",
    )
    caps = RuntimeCaps().tighten(
        max_logical_ops=1,
        max_tab_presses_per_macro=1,
        max_physical_keys_per_prefix=1,
        max_cumulative_physical_keys=1,
    )
    with (
        server,
        BrowserToolSession(
            server=server, registry=registry, expected=CONFIRMED_DELTA, caps=caps
        ) as session,
    ):
        actions = [KeyboardAction(op="key", key="Tab")]
        failed = validate_model_json(ToolResponse, session.invoke_try_path(actions))
        assert isinstance(failed, ToolErrorEnvelope) and failed.code == "page-error"
        assert session.cumulative_keys_used == 1
        blocked = validate_model_json(ToolResponse, session.invoke_try_path(actions))
        assert isinstance(blocked, ToolErrorEnvelope) and blocked.code == "budget-exhausted"
        assert session.cumulative_keys_used == 1


# ---------------------------------------------------------------------------
# 3. Fresh Context Isolation per try_path, Open Paging, Failures as Attempts & Controller Receipts
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_try_path_fresh_contexts_open_pagination_budgets_and_controller_receipts(
    tmp_path: Path,
) -> None:
    modal_btns = "\n".join(f'<button type="button" id="m{i}">Opt{i}</button>' for i in range(6))
    html = (
        '<!doctype html><html lang="en"><head><title>Stateful Modal</title>'
        '<link rel="stylesheet" href="styles.css"></head><body>'
        '<h1>Bookings</h1><p id="state">dirty=no</p>'
        "<table><tbody>"
        '<tr><th scope="row">Alpha</th><td><button type="button" id="a">Edit</button></td></tr>'
        '<tr><th scope="row">Delta</th><td><button type="button" id="d">Edit</button></td></tr>'
        "</tbody></table>"
        f'<dialog id="dlg" aria-labelledby="dt"><h2 id="dt">Edit booking</h2><h3 id="ds"></h3>'
        f'{modal_btns}<button type="button" id="close-btn">Close</button></dialog>'
        '<script src="app.js" defer></script></body></html>'
    )
    js = """(() => {
      const dlg = document.getElementById('dlg');
      const subj = document.getElementById('ds');
      const stateEl = document.getElementById('state');
      const dirtyBtns = document.getElementById('d');
      dirtyBtns.addEventListener('click', () => {
        if (document.body.dataset.dirty === '1') {
          document.body.dataset.reused = 'YES_LEAKED';
        }
        document.body.dataset.dirty = '1';
        stateEl.textContent = 'dirty=yes';
        subj.textContent = 'Delta';
        dlg.showModal();
        document.getElementById('m0').focus();
      });
      document.getElementById('close-btn').addEventListener('click', () => {
        dlg.close();
        document.getElementById('a').focus();
      });
    })();"""

    reg, srv = _make_server(tmp_path, name="cand-stateful", html=html, js=js)
    ctrl = create_run(tmp_path / "runs", case_id="tools-test", mode="mock")
    caps = RuntimeCaps().tighten(
        max_tool_calls=8,
        max_try_path_calls=4,
        max_physical_keys_per_prefix=16,
        max_cumulative_physical_keys=20,
    )

    with srv:
        session = BrowserToolSession(
            server=srv,
            registry=reg,
            expected=CONFIRMED_DELTA,
            run_id=ctrl.run_id,
            caps=caps,
            known_subjects=("Alpha", "Delta"),
            controller=ctrl,
        )
        calls_made = 0
        try:
            describe_controls, try_path = build_agent_tools(session)

            # Call 1: baseline describe_controls
            calls_made += 1
            b_env = validate_model_json(ToolResponse, describe_controls())
            assert isinstance(b_env, ToolSuccessEnvelope)
            delta_ref = next(
                c.id
                for c in b_env.obs.controls
                if c.target.anchor == Anchor(kind="row_header", name="Delta")
            )

            # Call 2: try_path stops at open dialog -> returns paginated open modal!
            calls_made += 1
            open_raw = try_path(
                [
                    KeyboardAction(op="tab_until", ref=delta_ref),
                    KeyboardAction(op="key", key="Enter"),
                ]
            )
            assert len(open_raw.encode("utf-8")) <= 960
            open_env = validate_model_json(ToolResponse, open_raw, max_bytes=960)
            assert isinstance(open_env, ToolSuccessEnvelope)
            assert open_env.trace_id is not None
            assert open_env.obs.stage == "open"
            assert open_env.obs.complete is False
            assert open_env.obs.next_cursor is not None

            # Follow all post-prefix open-modal cursor pages until complete=True
            curr_obs = open_env.obs
            open_controls = list(curr_obs.controls)
            open_pages = 1
            while not curr_obs.complete:
                assert curr_obs.next_cursor is not None
                calls_made += 1
                page_env = validate_model_json(
                    ToolResponse, describe_controls(cursor=curr_obs.next_cursor)
                )
                assert isinstance(page_env, ToolSuccessEnvelope)
                assert page_env.obs.stage == "open"
                open_controls.extend(page_env.obs.controls)
                curr_obs = page_env.obs
                open_pages += 1
            assert open_pages >= 2
            assert curr_obs.complete is True
            close_ref = next(c.id for c in open_controls if c.target.name == "Close")

            # Wrong-stage check: cannot use open-stage close_ref BEFORE opening modal (0 worker keys!)
            prev_keys = session.cumulative_keys_used
            calls_made += 1
            bad_stage_env = validate_model_json(
                ToolResponse, try_path([KeyboardAction(op="tab_until", ref=close_ref)])
            )
            assert isinstance(bad_stage_env, ToolErrorEnvelope)
            assert bad_stage_env.code == "stale-ref"
            assert session.cumulative_keys_used == prev_keys  # Executed ZERO keys!

            # Complete prefix in a BRAND NEW candidate context using Close ref
            calls_made += 1
            full_env = validate_model_json(
                ToolResponse,
                try_path(
                    [
                        KeyboardAction(op="tab_until", ref=delta_ref),
                        KeyboardAction(op="key", key="Enter"),
                        KeyboardAction(op="tab_until", ref=close_ref),
                        KeyboardAction(op="key", key="Space"),
                    ]
                ),
            )
            assert isinstance(full_env, ToolSuccessEnvelope)
            assert full_env.obs.stage in ("initial", "closed")
            assert session.traces[-1].trace.complete is True

            # Action-limit failure counts toward both try_path and total tool budgets
            calls_made += 1
            fail_lim = validate_model_json(
                ToolResponse,
                try_path([KeyboardAction(op="key", key="Tab")] * 13),
            )
            assert isinstance(fail_lim, ToolErrorEnvelope)
            assert fail_lim.code == "action-limit"

            # Next try_path exceeds max_try_path_calls=4 (even while 1 total tool call remains)
            calls_made += 1
            exhausted_try = validate_model_json(
                ToolResponse, try_path([KeyboardAction(op="key", key="Tab")])
            )
            assert isinstance(exhausted_try, ToolErrorEnvelope)
            assert exhausted_try.code == "budget-exhausted"

            # Next describe_controls exceeds max_tool_calls=8
            calls_made += 1
            exhausted_all = validate_model_json(ToolResponse, describe_controls())
            assert isinstance(exhausted_all, ToolErrorEnvelope)
            assert exhausted_all.code == "budget-exhausted"

            # Explicit policy denial emits single terminal denied receipt without obs_id
            den_evt = session.record_denied_call(
                TRY_PATH_NAME, {"actions": []}, code="scope-denied"
            )
            assert den_evt.phase == "denied" and den_evt.obs_id is None
        finally:
            session.close()

    # Audit every ToolEvent persisted in host and RunController events.jsonl
    by_call: dict[str, list[ToolEvent]] = {}
    for evt in session.events:
        by_call.setdefault(evt.call_id, []).append(evt)
    assert len(by_call) == calls_made + 1  # all calls + 1 denied
    for cid, evts in by_call.items():
        phases = [e.phase for e in evts]
        if phases == ["denied"]:
            continue
        assert phases == ["entered", "returned"], f"Unexpected lifecycle for {cid}: {phases}"
        if evts[1].obs_id is not None:
            assert evts[1].result_hash is not None

    persisted, _, _ = load_events(ctrl.run_dir)
    tool_persisted = [e for e in persisted if e.event_type.startswith("tool.")]
    assert len(tool_persisted) == len(session.events)


# ---------------------------------------------------------------------------
# 4. Isolated OpenMinion SDK Factory, Wire Shape Verification, Schema & Approval Denials
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_sdk_runtime_factory_wire_payload_matching_and_end_to_end_turn(tmp_path: Path) -> None:
    snap_h2 = snapshot_build(
        IntakeBuildInput(root="fixtures/heldout/h2-candidate", entry="index.html"),
        build_id="h2-sdk-test",
        project_root=REPO_ROOT,
    )
    reg = StaticServerRegistry()
    srv = SnapshotHttpServer(snap_h2, registry=reg, role="candidate")
    expected_h2 = ExpectedBehavior(
        subject=Anchor(kind="row_header", name="Spruce"),
        trigger_name="Configure",
        activation="Enter",
        dialog_name="Configure slot",
        dismissal="button",
        dismiss_name="Close",
        return_rule="invoker",
        confirmed_at="2026-12-13T10:00:00Z",
    )

    observed_refs: dict[str, str] = {}
    approved_calls: list[str] = []

    def mock_approval(tool_name: str, args: dict[str, Any], approval_id: str) -> bool:
        del approval_id
        approved_calls.append(tool_name)
        return tool_name == TRY_PATH_NAME and isinstance(args.get("actions"), list)

    def mock_provider(req_idx: int, payload: dict[str, Any]) -> dict[str, Any]:
        functions = {
            item["function"]["name"]: item["function"] for item in payload.get("tools") or ()
        }
        fn_names = list(functions)
        if TRY_PATH_NAME in functions:
            actions = functions[TRY_PATH_NAME]["parameters"]["properties"]["actions"]
            variants = actions["items"]["oneOf"]
            assert [variant["required"] for variant in variants] == [["op", "ref"], ["op", "key"]]
            for variant in variants:
                assert set(variant["properties"]) == set(variant["required"])
                assert variant["additionalProperties"] is False
        resp_fmt = (payload.get("response_format") or {}).get("json_schema") or {}
        schema_name = resp_fmt.get("name")

        if schema_name == "freshness_contract":
            args = {
                "intent": "accessibility focus verification",
                "domain": "general",
                "time_sensitive": False,
                "needs_live_data": False,
                "needs_sources": False,
                "needs_exact_date": False,
                "answer_mode": "local_only",
                "reason": "local static build",
                "confidence": 1.0,
            }
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(args)},
                        "finish_reason": "stop",
                    }
                ],
            }
        if schema_name == "finalization_status":
            args = {
                "status": "final_answer",
                "reasoning": "explored candidate controls cleanly",
                "remaining_work": "",
                "blocking_reason": "",
            }
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(args)},
                        "finish_reason": "stop",
                    }
                ],
            }
        if schema_name == "closure_judgment":
            final_prop = json.dumps(
                {
                    "kind": "plan",
                    "trigger_ref": observed_refs["spruce"],
                    "dialog_obs": observed_refs["open_obs"],
                    "before": [{"op": "tab_until", "ref": observed_refs["spruce"]}],
                    "activate": "Enter",
                    "inside": [{"op": "tab_until", "ref": observed_refs["close"]}],
                    "dismiss": "Space",
                }
            )
            args = {
                "satisfied": True,
                "reason": "verified grounded plan",
                "next_action": "close",
                "final_answer": final_prop,
                "mutation_claimed": False,
            }
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(args)},
                        "finish_reason": "stop",
                    }
                ],
            }

        messages = payload.get("messages") or ()
        tool_msgs = [m for m in messages if m.get("role") == "tool"]
        if not tool_msgs:
            assert DESCRIBE_CONTROLS_NAME in fn_names and TRY_PATH_NAME in fn_names
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_desc_1",
                                    "type": "function",
                                    "function": {"name": DESCRIBE_CONTROLS_NAME, "arguments": "{}"},
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
            }

        outer_tool_payload = json.loads(str(tool_msgs[-1]["content"]))
        if (
            isinstance(outer_tool_payload.get("outputs"), dict)
            and "data" in outer_tool_payload["outputs"]
        ):
            assert outer_tool_payload.get("status") == "success"
            encoded_data = str(outer_tool_payload["outputs"]["data"])
            assert len(encoded_data.encode("utf-8")) <= 960
            last_tool_payload = json.loads(encoded_data)
        else:
            last_tool_payload = outer_tool_payload
        if "spruce" not in observed_refs:
            for ctrl in last_tool_payload["obs"]["controls"]:
                if (ctrl["target"].get("anchor") or {}).get("name") == "Spruce":
                    observed_refs["spruce"] = ctrl["id"]
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_try_1",
                                    "type": "function",
                                    "function": {
                                        "name": TRY_PATH_NAME,
                                        "arguments": json.dumps(
                                            {
                                                "actions": [
                                                    {
                                                        "op": "tab_until",
                                                        "ref": observed_refs["spruce"],
                                                    },
                                                    {"op": "key", "key": "Enter"},
                                                ]
                                            }
                                        ),
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
            }

        if "open_obs" not in observed_refs:
            observed_refs["open_obs"] = last_tool_payload["obs"]["obs_id"]
            for ctrl in last_tool_payload["obs"]["controls"]:
                if ctrl["target"]["name"] == "Close":
                    observed_refs["close"] = ctrl["id"]

        final_reply = json.dumps(
            {
                "kind": "plan",
                "trigger_ref": observed_refs["spruce"],
                "dialog_obs": observed_refs["open_obs"],
                "before": [{"op": "tab_until", "ref": observed_refs["spruce"]}],
                "activate": "Enter",
                "inside": [{"op": "tab_until", "ref": observed_refs["close"]}],
                "dismiss": "Space",
            }
        )
        return {
            "model": "openai/gpt-oss-120b",
            "choices": [
                {"message": {"role": "assistant", "content": final_reply}, "finish_reason": "stop"}
            ],
        }

    with srv:
        session = BrowserToolSession(
            server=srv,
            registry=reg,
            expected=expected_h2,
            known_subjects=("Maple", "Spruce"),
        )
        try:
            sdk_res = run_sdk_turn(
                profile_path=GROQ_PROFILE,
                instructions="Inspect controls with describe_controls, test prefix via try_path, return Proposal JSON.",
                user_message="Closing Slot config for Spruce loses focus.",
                tool_session=session,
                approval_callback=mock_approval,
                live=False,
                transport=mock_provider,
            )
        finally:
            session.close()

    assert TRY_PATH_NAME in approved_calls
    proposal = validate_model_json(Proposal, sdk_res.clean_text)
    assert proposal.kind == "plan"
    assert proposal.trigger_ref == observed_refs["spruce"]
    assert proposal.dialog_obs == observed_refs["open_obs"]
    assert session.observations[proposal.dialog_obs].stage == "open"

    # Verify wire shapes match declared @tool parameter schemas cleanly with zero stock tools leaked
    tool_turns = [cap for cap in sdk_res.wire_captures if cap.declared_tools]
    assert len(tool_turns) >= 2
    for cap in tool_turns:
        assert set(cap.tool_names) == {DESCRIBE_CONTROLS_NAME, TRY_PATH_NAME}
        shapes_by_name = {s.name: s for s in cap.declared_tools}
        assert shapes_by_name[DESCRIBE_CONTROLS_NAME].properties == ("cursor",)
        assert shapes_by_name[TRY_PATH_NAME].properties == ("actions",)
        assert shapes_by_name[TRY_PATH_NAME].required == ("actions",)

    # Verify ProviderMeta has no URLs/secrets
    assert isinstance(sdk_res.provider_meta, ProviderMeta)
    assert "api.groq.com" not in canonical_json_str(sdk_res.provider_meta)
    assert sdk_res.provider_meta.live is False


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_sdk_blocks_malformed_args_before_body_denies_unapproved_and_guards_wire_leaks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reg, srv = _make_server(
        tmp_path,
        name="sdk-deny",
        html=(
            '<!doctype html><html lang="en"><head><title>T</title>'
            '<link rel="stylesheet" href="styles.css"></head><body>'
            '<h1>Bookings</h1><table><tbody><tr><th scope="row">Delta</th>'
            '<td><button type="button">Edit</button></td></tr></tbody></table>'
            '<script src="app.js" defer></script></body></html>'
        ),
        js="(() => {})();\n",
    )

    # 1. Invalid SDK arguments (selector not permitted in KeyboardAction) rejected BEFORE tool body
    #    and approval denial prevents try_path body from ever executing
    def mock_malformed_and_denied(req_idx: int, payload: dict[str, Any]) -> dict[str, Any]:
        resp_fmt = (payload.get("response_format") or {}).get("json_schema") or {}
        schema_name = resp_fmt.get("name")
        if schema_name == "freshness_contract":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "intent": "t",
                                    "domain": "general",
                                    "time_sensitive": False,
                                    "needs_live_data": False,
                                    "needs_sources": False,
                                    "needs_exact_date": False,
                                    "answer_mode": "local_only",
                                    "reason": "ok",
                                    "confidence": 1.0,
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        if schema_name == "finalization_status":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "status": "final_answer",
                                    "reasoning": "ok",
                                    "remaining_work": "",
                                    "blocking_reason": "",
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        if schema_name == "closure_judgment":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "satisfied": True,
                                    "reason": "ok",
                                    "next_action": "close",
                                    "final_answer": '{"kind":"clarify","question":"Need clarification","candidates":["c1","c2"]}',
                                    "mutation_claimed": False,
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        msgs = payload.get("messages") or ()
        tmsgs = [m for m in msgs if m.get("role") == "tool"]
        if len(tmsgs) == 0:
            # First call sends invalid KeyboardAction containing forbidden selector field
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "bad_schema_call",
                                    "type": "function",
                                    "function": {
                                        "name": TRY_PATH_NAME,
                                        "arguments": json.dumps(
                                            {
                                                "actions": [
                                                    {
                                                        "op": "tab_until",
                                                        "selector": "button:nth-child(2)",
                                                    }
                                                ]
                                            }
                                        ),
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
            }
        if len(tmsgs) == 1:
            # Second call has valid schema, triggering approval_callback which denies!
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "denied_call",
                                    "type": "function",
                                    "function": {
                                        "name": TRY_PATH_NAME,
                                        "arguments": json.dumps(
                                            {"actions": [{"op": "key", "key": "Tab"}]}
                                        ),
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
            }
        return {
            "model": "openai/gpt-oss-120b",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "kind": "clarify",
                                "question": "Need clarification",
                                "candidates": ["c1", "c2"],
                            }
                        ),
                    },
                    "finish_reason": "stop",
                }
            ],
        }

    def mock_valid_denied(req_idx: int, payload: dict[str, Any]) -> dict[str, Any]:
        del req_idx
        resp_fmt = (payload.get("response_format") or {}).get("json_schema") or {}
        schema_name = resp_fmt.get("name")
        if schema_name == "freshness_contract":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "intent": "t",
                                    "domain": "general",
                                    "time_sensitive": False,
                                    "needs_live_data": False,
                                    "needs_sources": False,
                                    "needs_exact_date": False,
                                    "answer_mode": "local_only",
                                    "reason": "ok",
                                    "confidence": 1.0,
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        if schema_name == "finalization_status":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "status": "final_answer",
                                    "reasoning": "ok",
                                    "remaining_work": "",
                                    "blocking_reason": "",
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        if schema_name == "closure_judgment":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "satisfied": True,
                                    "reason": "ok",
                                    "next_action": "close",
                                    "final_answer": '{"kind":"clarify","question":"Need clarification","candidates":["c1","c2"]}',
                                    "mutation_claimed": False,
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        return {
            "model": "openai/gpt-oss-120b",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "denied_call",
                                "type": "function",
                                "function": {
                                    "name": TRY_PATH_NAME,
                                    "arguments": json.dumps(
                                        {"actions": [{"op": "key", "key": "Tab"}]}
                                    ),
                                },
                            }
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
        }

    # 1a. Malformed selector arg stopped at ScopedApprovalGate before bothering operator or body
    bad_prompts: list[str] = []
    with srv, BrowserToolSession(server=srv, registry=reg, expected=CONFIRMED_DELTA) as bad_session:
        res_bad = run_sdk_turn(
            profile_path=GROQ_PROFILE,
            instructions="Explore.",
            user_message="Clarify.",
            tool_session=bad_session,
            approval_callback=lambda n, _a, _i: bad_prompts.append(n) or False,
            live=False,
            transport=mock_malformed_and_denied,
        )
        assert bad_session.try_path_calls_used == 0
        assert bad_session.tool_calls_used == 0
        assert bad_session.events == ()
        assert bad_prompts == []
        assert any(o.decision == "denied_invalid_args" for o in res_bad.policy_outcomes)

    # 1b. Valid KeyboardAction reaches operator approval_callback and denial skips body execution
    approval_prompts: list[str] = []

    def deny_approval(tool_name: str, args: dict[str, Any], approval_id: str) -> bool:
        del args, approval_id
        approval_prompts.append(tool_name)
        return False

    with srv:
        session = BrowserToolSession(server=srv, registry=reg, expected=CONFIRMED_DELTA)
        try:
            res_deny = run_sdk_turn(
                profile_path=GROQ_PROFILE,
                instructions="Explore.",
                user_message="Clarify.",
                tool_session=session,
                approval_callback=deny_approval,
                live=False,
                transport=mock_valid_denied,
            )
            assert session.try_path_calls_used == 0
            assert session.tool_calls_used == 0
            assert session.traces == ()
            assert session.events == ()
            assert res_deny.tool_events == ()
            assert approval_prompts == [TRY_PATH_NAME]
            assert any(o.decision == "denied_callback" for o in res_deny.policy_outcomes)
            assert res_deny.wire_captures
        finally:
            session.close()

    # 2. Direct wire guard checks: unexpected stock tool / legacy functions / wrong model rejected
    declared = {
        DESCRIBE_CONTROLS_NAME: WireToolShape(
            name=DESCRIBE_CONTROLS_NAME, properties=("cursor",), required=()
        )
    }
    for bad_payload in (
        {
            "model": "openai/gpt-oss-120b",
            "tools": [
                {"type": "function", "function": {"name": "exec", "parameters": {"properties": {}}}}
            ],
        },
        {
            "model": "openai/gpt-oss-120b",
            "functions": [{"name": DESCRIBE_CONTROLS_NAME}],
        },
        {
            "model": "openai/gpt-oss-120b",
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": DESCRIBE_CONTROLS_NAME,
                        "parameters": {"properties": {"cursor": {}, "sneaky": {}}},
                    },
                }
            ],
        },
        {
            "model": "wrong-model",
            "tools": [],
        },
    ):
        with pytest.raises(PolicyViolationError):
            validate_and_capture_wire_payload(
                bad_payload,
                request_index=1,
                declared_shapes=declared,
                expected_model="openai/gpt-oss-120b",
            )

    # 3. live=True without GROQ_API_KEY fails cleanly without touching SDK or synthesizing credentials
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(SdkBoundaryError) as exc_live_missing:
        run_sdk_turn(
            profile_path=GROQ_PROFILE,
            instructions="Test",
            user_message="Test",
            live=True,
        )
    assert exc_live_missing.value.failure.code == "provider-unavailable"


@pytest.mark.integration
@pytest.mark.sdk_offline
@pytest.mark.browser
def test_partial_key_budget_accounting_cumulative_exhaustion_and_consecutive_sdk_turns(
    tmp_path: Path,
) -> None:
    # Candidate where Delta's Edit button fails to open any dialog (triggers dialog-not-open after keys)
    html = (
        '<!doctype html><html lang="en"><head><title>Broken Open</title>'
        '<link rel="stylesheet" href="styles.css"></head><body>'
        "<h1>Bookings</h1><table><tbody>"
        '<tr><th scope="row">Alpha</th><td><button type="button" id="a1">Inspect</button></td></tr>'
        '<tr><th scope="row">Beta</th><td><button type="button" id="b1">Inspect</button></td></tr>'
        '<tr><th scope="row">Gamma</th><td><button type="button" id="g1">Inspect</button></td></tr>'
        '<tr><th scope="row">Delta</th><td><button type="button" id="d1">Edit</button></td></tr>'
        "</tbody></table>"
        '<script src="app.js" defer></script></body></html>'
    )
    reg, srv = _make_server(tmp_path, name="broken-open", html=html, js="(() => {})();\n")
    caps = RuntimeCaps().tighten(
        max_tool_calls=6,
        max_try_path_calls=4,
        max_logical_ops=6,
        max_physical_keys_per_prefix=6,
        max_cumulative_physical_keys=8,
    )

    with srv:
        session = BrowserToolSession(
            server=srv,
            registry=reg,
            expected=CONFIRMED_DELTA,
            caps=caps,
            known_subjects=("Alpha", "Beta", "Gamma", "Delta"),
        )
        try:
            describe_controls, try_path = build_agent_tools(session)
            desc = validate_model_json(ToolResponse, describe_controls())
            assert isinstance(desc, ToolSuccessEnvelope)
            delta_ref = next(
                c.id
                for c in desc.obs.controls
                if c.target.anchor == Anchor(kind="row_header", name="Delta")
            )

            # First failing prefix consumes partial physical keys (4 tabs + 1 enter = 5 keys)
            err1 = validate_model_json(
                ToolResponse,
                try_path(
                    [
                        KeyboardAction(op="tab_until", ref=delta_ref),
                        KeyboardAction(op="key", key="Enter"),
                    ]
                ),
            )
            assert isinstance(err1, ToolErrorEnvelope)
            assert err1.code == "dialog-not-open"
            assert session.cumulative_keys_used == 5

            # Second failing prefix exceeds cumulative_physical_keys (5 + 5 = 10 > 8) and aborts mid-prefix
            err2 = validate_model_json(
                ToolResponse,
                try_path(
                    [
                        KeyboardAction(op="tab_until", ref=delta_ref),
                        KeyboardAction(op="key", key="Enter"),
                    ]
                ),
            )
            assert isinstance(err2, ToolErrorEnvelope)
            assert err2.code == "budget-exhausted"
            assert err2.retryable is False
            assert session.cumulative_keys_used >= 8

            # Third try_path hits pre-dispatch max_cumulative_physical_keys budget exhaustion (0 keys)
            before = session.cumulative_keys_used
            err3 = validate_model_json(
                ToolResponse, try_path([KeyboardAction(op="key", key="Tab")])
            )
            assert isinstance(err3, ToolErrorEnvelope)
            assert err3.code == "budget-exhausted"
            assert err3.retryable is False
            assert session.cumulative_keys_used == before
        finally:
            session.close()

    # Consecutive SDK turns on the same profile must stay cleanly isolated with no leaked tools
    def clean_clarify(req_idx: int, payload: dict[str, Any]) -> dict[str, Any]:
        del req_idx
        rf = (payload.get("response_format") or {}).get("json_schema") or {}
        sn = rf.get("name")
        if sn == "freshness_contract":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "intent": "t",
                                    "domain": "general",
                                    "time_sensitive": False,
                                    "needs_live_data": False,
                                    "needs_sources": False,
                                    "needs_exact_date": False,
                                    "answer_mode": "local_only",
                                    "reason": "ok",
                                    "confidence": 1.0,
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        if sn == "finalization_status":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "status": "final_answer",
                                    "reasoning": "ok",
                                    "remaining_work": "",
                                    "blocking_reason": "",
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        if sn == "closure_judgment":
            return {
                "model": "openai/gpt-oss-120b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "satisfied": True,
                                    "reason": "ok",
                                    "next_action": "close",
                                    "final_answer": '{"kind":"clarify","question":"Confirm","candidates":["x","y"]}',
                                    "mutation_claimed": False,
                                }
                            ),
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
        assert payload.get("tools") is None
        return {
            "model": "openai/gpt-oss-120b",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "kind": "clarify",
                                "question": "Confirm",
                                "candidates": ["x", "y"],
                            }
                        ),
                    },
                    "finish_reason": "stop",
                }
            ],
        }

    for _ in range(2):
        turn = run_sdk_turn(
            profile_path=GROQ_PROFILE,
            instructions="Ask a clarification question.",
            user_message="Need info.",
            tool_session=None,
            live=False,
            transport=clean_clarify,
        )
        prop = validate_model_json(Proposal, turn.clean_text)
        assert prop.kind == "clarify"
        assert all(c.tool_names == () for c in turn.wire_captures)
