"""Step 1.3 black-box verification for the independent browser differential probe."""

import json
import re

import pytest
from playwright.sync_api import sync_playwright

from probes import focus_pair
from probes.focus_pair import (
    CANDIDATE_FIXTURE,
    DEFAULT_ROWS,
    PROBE_URL,
    REFERENCE_FIXTURE,
    SETTLE_STABLE_TAIL_MS,
    SETTLE_WINDOW_MS,
    compare_traces,
    render_fixture_html,
    run_probe,
)

pytestmark = pytest.mark.browser

FAULT_MARKERS = ("buggy", "candidate", "reference", "wrong", "fault", "broken", "data-test")
DELTA_EDIT = {"role": "button", "name": "Edit", "context": "Delta"}
ALPHA_EDIT = {"role": "button", "name": "Edit", "context": "Alpha"}
PRE_DISMISS_STAGES = ("initial", "navigate", "activate", "open", "dismiss")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        launched = playwright.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            yield launched
        finally:
            launched.close()


def _stages_by_name(trace: dict) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for entry in trace["stages"]:
        grouped.setdefault(entry["stage"], []).append(entry)
    return grouped


def _assert_no_fault_markers(text: str, *, context: str) -> None:
    lowered = text.lower()
    for marker in FAULT_MARKERS:
        assert marker not in lowered, f"Unexpected fault marker {marker!r} in {context}"


def _inspect_fixture_in_browser(browser, html: str) -> dict[str, object]:
    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        locale="en-US",
        timezone_id="UTC",
        reduced_motion="reduce",
        service_workers="block",
    )
    blocked: list[str] = []
    page_errors: list[str] = []
    try:
        context.route_web_socket("**/*", lambda ws: ws.close())

        def handle_route(route):
            req = route.request
            if req.url == PROBE_URL and req.method == "GET" and req.is_navigation_request():
                route.fulfill(body=html, content_type="text/html; charset=utf-8")
                return
            blocked.append(f"{req.method} {req.url}")
            route.abort()

        context.route("**/*", handle_route)
        page = context.new_page()
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.goto(PROBE_URL, timeout=5_000)

        assert page.title() == "Booking controls"
        assert page.get_by_role("heading", name="Bookings", exact=True).is_visible()
        assert page.locator("dialog").count() == 1
        assert page.locator("dialog[open]").count() == 0
        assert page.get_by_role("dialog").count() == 0

        initial_body_ax = page.locator("body").aria_snapshot()
        initial_table_ax = page.get_by_role("table", name="Bookings", exact=True).aria_snapshot()
        initial_text = page.locator("body").inner_text()
        attr_dump = page.evaluate(
            """() => Array.from(document.querySelectorAll('*'))
                .filter(el => el.tagName !== 'SCRIPT' && el.tagName !== 'STYLE')
                .flatMap(el => Array.from(el.attributes).map(a => `${a.name}=${a.value}`))
                .join(' ')"""
        )

        delta_edit = (
            page.get_by_role("table", name="Bookings", exact=True)
            .get_by_role("row")
            .filter(has=page.get_by_role("rowheader", name="Delta", exact=True))
            .get_by_role("button", name="Edit", exact=True)
        )
        for _ in range(12):
            page.keyboard.press("Tab")
            if delta_edit.evaluate("el => el === document.activeElement"):
                break
        assert delta_edit.evaluate("el => el === document.activeElement")

        page.keyboard.press("Enter")
        dialog = page.get_by_role("dialog", name="Edit booking", exact=True)
        dialog.wait_for(state="visible", timeout=2_000)

        open_body_ax = page.locator("body").aria_snapshot()
        open_dialog_ax = dialog.aria_snapshot()
        open_text = page.locator("body").inner_text()

        assert not page_errors
        assert not blocked
        return {
            "initial_body_ax": initial_body_ax,
            "initial_table_ax": initial_table_ax,
            "initial_text": initial_text,
            "attr_dump": attr_dump,
            "open_body_ax": open_body_ax,
            "open_dialog_ax": open_dialog_ax,
            "open_text": open_text,
        }
    finally:
        context.close()


def _assert_clean_lifecycle_trace(
    trace: dict,
    *,
    expected_rows: list[str],
    expected_status: str,
    expected_final: dict,
    expected_matches: bool,
) -> None:
    assert trace["schema_version"] == 1
    assert trace["block_open"] is False
    assert trace["rows"] == expected_rows
    assert trace["target_row"] == "Delta"
    assert trace["environment"]["chromium_sandbox"] is True
    assert trace["page_errors"] == []
    assert trace["blocked_requests"] == []
    assert trace["invoker_identity"] == DELTA_EDIT

    keys = trace["key_sequence"]
    assert len(keys) >= 3
    assert all(key == "Tab" for key in keys[:-2])
    assert keys[-2:] == ["Enter", "Escape"]

    stages = _stages_by_name(trace)
    for name in (*PRE_DISMISS_STAGES, "closed", "final"):
        assert name in stages

    open_stage = stages["open"][-1]
    assert open_stage["dialog_visible"] is True
    assert open_stage["dialog_name"] == "Edit booking"
    assert open_stage["dialog_subject"] == "Delta"
    assert open_stage["focus_inside_dialog"] is True

    dismiss_stage = stages["dismiss"][-1]
    assert dismiss_stage["dialog_visible"] is True
    assert dismiss_stage["focus_inside_dialog"] is True

    closed_stage = stages["closed"][-1]
    assert closed_stage["dialog_visible"] is False
    assert closed_stage["dialog_name"] is None
    assert closed_stage["dialog_subject"] is None
    assert closed_stage["focus_inside_dialog"] is False

    assert trace["status"] == expected_status
    assert trace["final_identity"] == expected_final
    assert trace["final_matches_invoker"] is expected_matches
    assert trace["assertion_site"] == "probes/focus_pair.py:final_focus_identity"

    samples = trace["settle_samples"]
    assert len(samples) >= 2
    assert samples[-1]["elapsed_ms"] - samples[0]["elapsed_ms"] >= SETTLE_WINDOW_MS
    for earlier, later in zip(samples, samples[1:]):
        delta_ms = later["elapsed_ms"] - earlier["elapsed_ms"]
        assert 0 <= delta_ms <= 50
    assert all(sample["dialog_visible"] is False for sample in samples)

    tail_cutoff = samples[-1]["elapsed_ms"] - SETTLE_STABLE_TAIL_MS
    tail_samples = [sample for sample in samples if sample["elapsed_ms"] >= tail_cutoff]
    assert len(tail_samples) >= 2
    assert all(sample["active_identity"] == expected_final for sample in tail_samples)


def test_fixtures_share_accessible_structure_without_fault_markers(browser):
    candidate_raw = CANDIDATE_FIXTURE.read_text(encoding="utf-8")
    reference_raw = REFERENCE_FIXTURE.read_text(encoding="utf-8")
    assert render_fixture_html("candidate") == candidate_raw
    assert render_fixture_html("reference") == reference_raw

    for role_name, raw_html in (("candidate", candidate_raw), ("reference", reference_raw)):
        non_script_html = re.sub(
            r"<script\b[^>]*>.*?</script>",
            "",
            raw_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        _assert_no_fault_markers(non_script_html, context=f"{role_name} static HTML")

    candidate_view = _inspect_fixture_in_browser(browser, candidate_raw)
    reference_view = _inspect_fixture_in_browser(browser, reference_raw)
    assert browser.contexts == []

    assert candidate_view["initial_table_ax"] == reference_view["initial_table_ax"]
    assert candidate_view["initial_body_ax"] == reference_view["initial_body_ax"]
    assert candidate_view["open_dialog_ax"] == reference_view["open_dialog_ax"]
    assert candidate_view["open_body_ax"] == reference_view["open_body_ax"]

    for role_name, view in (("candidate", candidate_view), ("reference", reference_view)):
        for field in ("initial_body_ax", "initial_text", "attr_dump", "open_body_ax", "open_text"):
            _assert_no_fault_markers(str(view[field]), context=f"{role_name} {field}")


def test_pair_differential_repeats_three_times(browser):
    for rep in range(1, 4):
        candidate_trace = run_probe(
            "candidate",
            rows=DEFAULT_ROWS,
            target_row="Delta",
            repetition=rep,
            browser=browser,
        )
        reference_trace = run_probe(
            "reference",
            rows=DEFAULT_ROWS,
            target_row="Delta",
            repetition=rep,
            browser=browser,
        )
        assert browser.contexts == []
        assert candidate_trace["build_sha256"] == candidate_trace["fixture_sha256"]
        assert reference_trace["build_sha256"] == reference_trace["fixture_sha256"]
        assert candidate_trace["build_sha256"] != reference_trace["build_sha256"]

        _assert_clean_lifecycle_trace(
            reference_trace,
            expected_rows=["Alpha", "Delta"],
            expected_status="PASS",
            expected_final=DELTA_EDIT,
            expected_matches=True,
        )
        assert reference_trace["failed_stage"] is None
        assert reference_trace["reason"] == "focus-restored"

        _assert_clean_lifecycle_trace(
            candidate_trace,
            expected_rows=["Alpha", "Delta"],
            expected_status="FOCUS_MISMATCH",
            expected_final=ALPHA_EDIT,
            expected_matches=False,
        )
        assert candidate_trace["failed_stage"] == "final"
        assert candidate_trace["reason"] == "wrong-focus"
        assert compare_traces(candidate_trace, reference_trace)["discriminates"]


def test_pair_differential_under_row_reordering(browser):
    baseline_reference = run_probe(
        "reference",
        rows=("Alpha", "Delta"),
        target_row="Delta",
        browser=browser,
    )
    baseline_tabs = sum(1 for key in baseline_reference["key_sequence"] if key == "Tab")

    reordered = ("Delta", "Alpha")
    for rep in range(1, 4):
        candidate_trace = run_probe(
            "candidate",
            rows=reordered,
            target_row="Delta",
            repetition=rep,
            browser=browser,
        )
        reference_trace = run_probe(
            "reference",
            rows=reordered,
            target_row="Delta",
            repetition=rep,
            browser=browser,
        )
        assert browser.contexts == []

        _assert_clean_lifecycle_trace(
            reference_trace,
            expected_rows=["Delta", "Alpha"],
            expected_status="PASS",
            expected_final=DELTA_EDIT,
            expected_matches=True,
        )
        _assert_clean_lifecycle_trace(
            candidate_trace,
            expected_rows=["Delta", "Alpha"],
            expected_status="FOCUS_MISMATCH",
            expected_final=ALPHA_EDIT,
            expected_matches=False,
        )

        cand_tabs = sum(1 for key in candidate_trace["key_sequence"] if key == "Tab")
        ref_tabs = sum(1 for key in reference_trace["key_sequence"] if key == "Tab")
        assert cand_tabs == ref_tabs
        assert cand_tabs < baseline_tabs
        assert compare_traces(candidate_trace, reference_trace)["discriminates"]


@pytest.mark.parametrize("failed_check", [None, "alpha_delta", "delta_alpha", "blocked_open"])
def test_evidence_command_exit_status(tmp_path, monkeypatch, failed_check):
    # Exercise the command's gate separately from browser trace generation.
    for order in ("alpha_delta", "delta_alpha"):
        comparison = {
            "discriminates": failed_check != order,
            "candidate_final": ALPHA_EDIT,
            "reference_final": DELTA_EDIT,
        }
        (tmp_path / f"comparison_{order}.json").write_text(json.dumps(comparison), encoding="utf-8")
    blocked = {
        "status": "ERROR" if failed_check == "blocked_open" else "UNREACHED",
        "failed_stage": "open",
        "reason": "dialog-not-open",
        "page_errors": [],
        "blocked_requests": [],
    }
    (tmp_path / "blocked_open.json").write_text(json.dumps(blocked), encoding="utf-8")
    monkeypatch.setattr(
        focus_pair, "write_evidence", lambda: {p.name: p for p in tmp_path.iterdir()}
    )
    assert focus_pair.main(["--write-evidence"]) == (0 if failed_check is None else 1)


@pytest.mark.parametrize("build_role", ["candidate", "reference"])
def test_blocked_open_negative_control_rejected_at_open(browser, build_role):
    reference_trace = run_probe("reference", browser=browser)
    blocked_trace = run_probe(build_role, block_open=True, browser=browser)
    assert browser.contexts == []

    assert blocked_trace["block_open"] is True
    assert blocked_trace["status"] == "UNREACHED"
    assert blocked_trace["failed_stage"] == "open"
    assert blocked_trace["reason"] == "dialog-not-open"
    assert blocked_trace["assertion_site"] == "probes/focus_pair.py:open_dialog_visible"
    assert blocked_trace["invoker_identity"] == DELTA_EDIT
    assert blocked_trace["final_identity"] is None
    assert blocked_trace["final_matches_invoker"] is None
    assert blocked_trace["settle_samples"] == []
    assert blocked_trace["page_errors"] == []
    assert blocked_trace["blocked_requests"] == []

    keys = blocked_trace["key_sequence"]
    assert len(keys) >= 2
    assert all(key == "Tab" for key in keys[:-1])
    assert keys[-1] == "Enter"
    assert "Escape" not in keys

    stages = _stages_by_name(blocked_trace)
    assert {"initial", "navigate", "activate", "open"} <= set(stages)
    assert "dismiss" not in stages
    assert "closed" not in stages
    assert "final" not in stages

    comparison = compare_traces(blocked_trace, reference_trace)
    assert comparison["discriminates"] is False
    assert comparison["stage_diffs"]


def test_trace_json_comparison_by_stage_and_identity(browser):
    candidate_trace = json.loads(json.dumps(run_probe("candidate", browser=browser)))
    reference_trace = json.loads(json.dumps(run_probe("reference", browser=browser)))
    assert browser.contexts == []

    assert candidate_trace["page_errors"] == []
    assert reference_trace["page_errors"] == []
    assert candidate_trace["blocked_requests"] == []
    assert reference_trace["blocked_requests"] == []

    comparison = json.loads(json.dumps(compare_traces(candidate_trace, reference_trace)))
    assert comparison["discriminates"] is True
    assert comparison["pre_final_stages_match"] is True
    assert comparison["candidate_build_sha256"] == candidate_trace["build_sha256"]
    assert comparison["reference_build_sha256"] == reference_trace["build_sha256"]
    assert comparison["candidate_final"] != comparison["reference_final"]

    cand_stages = _stages_by_name(candidate_trace)
    ref_stages = _stages_by_name(reference_trace)
    for stage_name in PRE_DISMISS_STAGES:
        assert len(cand_stages[stage_name]) == len(ref_stages[stage_name])
        for cand_entry, ref_entry in zip(cand_stages[stage_name], ref_stages[stage_name]):
            for field in (
                "dialog_visible",
                "dialog_name",
                "dialog_subject",
                "focus_inside_dialog",
                "active_identity",
            ):
                assert cand_entry[field] == ref_entry[field]

    for closed_entry in (cand_stages["closed"][-1], ref_stages["closed"][-1]):
        assert closed_entry["dialog_visible"] is False
        assert closed_entry["dialog_name"] is None
        assert closed_entry["dialog_subject"] is None
        assert closed_entry["focus_inside_dialog"] is False

    assert candidate_trace["final_identity"] == ALPHA_EDIT
    assert reference_trace["final_identity"] == DELTA_EDIT
