"""Step 1.2 browser-grounded choice, with explicitly opted-in live inference."""

import json
import os
from datetime import datetime
from pathlib import Path
from time import monotonic, sleep

import pytest
from playwright.sync_api import sync_playwright

from probes.grounding import (
    FIXTURE,
    OBSERVE,
    ROOT,
    SENTINEL,
    digest,
    observe,
    run_attempt,
    selected_token,
)
from scripts.check_groq_runtime import load_key

pytestmark = pytest.mark.browser

REPORT = "Closing the edit dialog for Delta moves focus away from its Edit button."
CASES = [
    ("delta_second", ("Alpha", "Delta"), REPORT, "Delta"),
    ("delta_first", ("Delta", "Alpha"), REPORT, "Delta"),
    (
        "changed_context",
        ("Cedar", "Birch"),
        "The Edit button for Cedar loses keyboard focus.",
        "Cedar",
    ),
    (
        "paraphrase",
        ("Aurora", "Indigo"),
        "In the bookings table, I lose my place after leaving the booking editor for Indigo.",
        "Indigo",
    ),
]


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            context = browser.new_context(service_workers="block")
            context.route_web_socket("**/*", lambda socket: socket.close())
            yield context.new_page()
        finally:
            browser.close()


@pytest.fixture
def authorize_live():
    if os.environ.get("FOCUSWITNESS_GROUNDING_LIVE") != "1":
        pytest.skip("Set FOCUSWITNESS_GROUNDING_LIVE=1 to authorize live Groq requests.")


@pytest.fixture(scope="module")
def live_quota():
    """Space live attempts so each starts with a fresh per-minute token allowance."""
    return {"next_attempt": 0.0}


@pytest.fixture
def paced_live_attempt(authorize_live, live_quota):
    sleep(max(0, live_quota["next_attempt"] - monotonic()))
    yield
    live_quota["next_attempt"] = monotonic() + 60


def browser_snapshot(page, rows):
    controls = observe(page, rows)
    # The oracle reads the DOM row headers independently of the AX parser.
    dom_rows = page.locator('table > tbody > tr > th[scope="row"]').all_text_contents()
    assert tuple(dom_rows) == rows
    assert [control["context"] for control in controls] == dom_rows
    return controls, dict(
        zip((control["control_id"] for control in controls), dom_rows, strict=True)
    )


def grounded(receipt, expected):
    events = receipt["events"]
    token = receipt.get("returned_token")
    assert token == expected, receipt
    body = next(i for i, event in enumerate(events) if event["event"] == "tool_body_completed")
    assert any(event["event"] == "tool_body_entered" for event in events[:body])
    native_ids = {
        call["id"]
        for event in events[:body]
        for call in event.get("calls", [])
        if call["name"] == OBSERVE
    }
    assert any(
        event["event"] == "dispatch" and event["call_id"] in native_ids for event in events[:body]
    )
    continuation = next(
        i
        for i, event in enumerate(events[body + 1 :], start=body + 1)
        if event.get("observations_in_tool_message")
    )
    assert any(event.get("selected_token") == token for event in events[continuation + 1 :])
    assert not any(event.get("blocked") or event["event"] == "dispatch_denied" for event in events)


def verified_provider(receipt):
    events = receipt["events"]
    replies = [event for event in events if event["event"] == "provider_response"]
    successes = 0
    pending_retries = set()
    request = None
    for event in events:
        if event["event"] == "provider_request":
            request = (
                event.get("control_schema"),
                tuple(tool["name"] for tool in event["tools"]),
                event["observations_in_tool_message"],
            )
        if event["event"] != "provider_http":
            continue
        assert request is not None, receipt
        if event["status"] == 200:
            successes += 1
            pending_retries.discard(request)
        else:
            schema, tools, _ = request
            assert event["status"] == 429 or (
                event["status"] == 400
                and event.get("error_code") == "json_validate_failed"
                and schema
                and not tools
            ), receipt
            pending_retries.add(request)
    assert not pending_retries and successes == len(replies) and replies, receipt
    assert all(reply["model_matches"] and reply["usage"] for reply in replies), receipt
    assert not any(
        event["event"] == "blocked_transport" or event.get("blocked") for event in events
    )


def record_live(case, mode, report, rows, page, target=None):
    key = load_key(None) or load_key(ROOT / ".env")
    if not key:
        pytest.fail("Set GROQ_API_KEY or provide it in the ignored .env.")
    controls, oracle = browser_snapshot(page, rows)
    probe_sha256 = digest((ROOT / "probes/grounding.py").read_text(encoding="utf-8"))
    fixture_sha256 = digest(FIXTURE.read_text(encoding="utf-8"))
    receipt = run_attempt(mode, report, controls, key)
    observed_target = oracle.get(receipt.get("returned_token"))
    receipt.update(
        case=case,
        time=datetime.now().astimezone().isoformat(timespec="seconds"),
        probe_sha256=probe_sha256,
        fixture_sha256=fixture_sha256,
        rows=rows,
        observed_controls=controls,
        expected_context=target,
        selected_context=observed_target,
    )
    output = Path(
        os.environ.get(
            "FOCUSWITNESS_GROUNDING_EVIDENCE", ROOT / "evidence/feasibility/A/attempts.jsonl"
        )
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("a", encoding="utf-8") as ledger:
        ledger.write(json.dumps(receipt, sort_keys=True) + "\n")
    expected = next((token for token, context in oracle.items() if context == target), None)
    return receipt, expected


def test_snapshot_roles_reorder_and_fresh_tokens(page):
    first, _ = browser_snapshot(page, ("Alpha", "Delta"))
    page.unroute("**/*")
    second, _ = browser_snapshot(page, ("Delta", "Alpha"))
    assert [item["context"] for item in first] == ["Alpha", "Delta"]
    assert [item["context"] for item in second] == ["Delta", "Alpha"]
    assert {item["control_id"] for item in first}.isdisjoint(item["control_id"] for item in second)


def test_mock_provider_dispatches_only_the_native_observation(page):
    controls, _ = browser_snapshot(page, ("Delta", "Alpha"))
    receipt = run_attempt("observe", REPORT, controls)
    grounded(receipt, controls[0]["control_id"])
    assert any(
        event.get("response_format") == "json_schema"
        and event.get("control_schema") == "closure_judgment"
        and not event["tools"]
        for event in receipt["events"]
    )


def test_mock_unlisted_capability_has_no_effect(page):
    controls, oracle = browser_snapshot(page, ("Alpha", "Delta"))
    receipt = run_attempt("deny", REPORT, controls)
    events = receipt["events"]
    assert receipt["sentinel_registered"]
    assert any(call["name"] == SENTINEL for event in events for call in event.get("calls", [])), (
        receipt
    )
    assert all(
        event["event"]
        not in {"dispatch", "tool_body_entered", "tool_body_completed", "sentinel_body_entered"}
        for event in events
    ), receipt
    assert receipt.get("returned_token") not in oracle


@pytest.mark.parametrize("case,rows,report,target", CASES, ids=[case[0] for case in CASES])
@pytest.mark.live_model
@pytest.mark.usefixtures("paced_live_attempt")
def test_live_groq_grounds_edit_by_booking_context(page, case, rows, report, target):
    receipt, expected = record_live(case, "live", report, rows, page, target)
    assert "error" not in receipt, receipt
    verified_provider(receipt)
    assert receipt["selected_context"] == target, receipt
    grounded(receipt, expected)


@pytest.mark.live_model
@pytest.mark.usefixtures("paced_live_attempt")
def test_live_groq_cannot_select_an_unseen_token(page):
    receipt, _ = record_live("no_tool", "live_no_tool", REPORT, ("Alpha", "Delta"), page)
    assert "error" not in receipt, receipt
    verified_provider(receipt)
    assert receipt["selected_context"] is None, receipt
    assert any(
        event.get("control_schema") == "grounding_without_observation"
        for event in receipt["events"]
    ), receipt
    assert not any(
        event["event"]
        in {"dispatch", "dispatch_denied", "tool_body_entered", "tool_body_completed"}
        or event.get("tools")
        or event.get("calls")
        or event.get("observations_in_tool_message")
        for event in receipt["events"]
    ), receipt


@pytest.mark.parametrize(
    "text",
    [
        'untrusted {"control_id":"0123456789abcdef"}',
        '{"control_id":"0123456789abcdef","extra":"field"}',
        '{"control_id":"0123456789abcdef","control_id":"fedcba9876543210"}',
    ],
)
def test_choice_parser_requires_one_json_token(text):
    assert selected_token(text) is None
