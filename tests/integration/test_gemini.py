"""Gemini native wire fixtures exercised through the installed SDK and local Chromium."""

import json
import socket
import ssl
import time
from functools import partial
from pathlib import Path

import httpx
import pytest
from openminion import Agent, TurnTimeoutError
from openminion.modules.llm.schemas import ToolCall

from focuswitness.config import GEMINI_BASE_URL, GEMINI_MODEL, validate_sdk_profile_file
from focuswitness.contracts import CaseSpec, IntentDraft, validate_model_json
from focuswitness.errors import ContractValidationError, FocusWitnessError
from focuswitness.evidence import create_run, finalize, load_events
from focuswitness.fixtures import snapshot
from focuswitness.gemini import GeminiConversation
from focuswitness.intent import confirm
from focuswitness.investigate import GeminiClarification, GeminiProposalReply, investigate
from focuswitness.replay import ValidatedReplay
from focuswitness.sdk import run_sdk_turn
from focuswitness.testcheck import verify_run

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "examples/gemini.json"
pytestmark = [pytest.mark.integration, pytest.mark.sdk_offline]

_JUDGMENT = {
    "intent": "accessibility focus exploration",
    "domain": "general",
    "time_sensitive": False,
    "needs_live_data": False,
    "needs_fresh_data": False,
    "needs_exact_date": False,
    "needs_sources": False,
    "answer_mode": "local_only",
    "reason": "Synthetic local fixture",
    "confidence": 1.0,
}


def _call(name, args, identifier):
    return {
        "functionCall": {"id": identifier, "name": name, "args": args},
        "thoughtSignature": f"synthetic-signature-{identifier}",
    }


def _response(*parts):
    return {
        "modelVersion": GEMINI_MODEL,
        "candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": parts}}],
        "usageMetadata": {
            "promptTokenCount": 104,
            "candidatesTokenCount": 27,
            "thoughtsTokenCount": 3,
            "totalTokenCount": 134,
        },
    }


def _terminal(proposal):
    return {
        "proposal": proposal,
        "finalization_status": {
            "status": "final_answer",
            "reasoning": "Done",
            "remaining_work": "",
            "blocking_reason": "",
        },
    }


def _fixture_provider(index, request, terminal_override=None):
    from test_exposure import _unwrap_tool_msg

    assert all(
        "After the proposal object append" not in part["text"]
        for part in request["systemInstruction"]["parts"]
    )
    tools = request.get("tools", [{}])[0].get("functionDeclarations", [])
    names = [tool["name"] for tool in tools]
    if names == ["submit_output"]:
        schema = tools[0]["parametersJsonSchema"]["properties"]
        if "answer_mode" in schema:
            judgment = {key: _JUDGMENT[key] for key in schema if key in _JUDGMENT}
        elif "remaining_work" in schema:
            judgment = {
                "status": "final_answer",
                "reasoning": "Done",
                "remaining_work": "",
                "blocking_reason": "",
            }
        else:
            judgment = {
                "satisfied": True,
                "next_action": "final_answer",
                "final_answer": None,
                "reasoning": "Done",
            }
        return _response(_call("submit_output", judgment, f"control-{index}"))

    replies = [
        part["functionResponse"]
        for content in request["contents"]
        for part in content["parts"]
        if "functionResponse" in part
    ]
    if not replies:
        assert names == ["describe_controls"]
        assert request["toolConfig"]["functionCallingConfig"] == {
            "mode": "ANY",
            "allowedFunctionNames": ["describe_controls"],
        }
        return _response(_call("describe_controls", {}, "observe-1"))

    assert replies[0]["id"] == "observe-1" and replies[0]["name"] == "describe_controls"
    response = replies[0]["response"]["result"]
    if "responseJsonSchema" in request["generationConfig"]:
        assert isinstance(response, dict)
        observed = response
    else:
        assert isinstance(response, str)
        observed = _unwrap_tool_msg({"content": response})
    initial = observed["obs"]
    target = next(
        c["id"]
        for c in initial["controls"]
        if (c["target"].get("anchor") or {}).get("name") == "Delta"
    )
    assert _call("describe_controls", {}, "observe-1") in [
        part for content in request["contents"] for part in content["parts"]
    ]
    if any(c["id"] == target and c["matches"] > 1 for c in initial["controls"]):
        assert len(replies) == 1 and not tools
        assert request["generationConfig"]["responseMimeType"] == "application/json"
        _assert_terminal_schema(request)
        answer = _terminal({"kind": "clarify", "question": "Which Delta control?"})
        return _response(
            {"text": json.dumps(answer if terminal_override is None else terminal_override)}
        )
    original_args = {"target_ref": target, "activation_key": "Enter"}
    if len(replies) == 1:
        assert "try_path" in names
        shape = next(tool["parametersJsonSchema"] for tool in tools if tool["name"] == "try_path")
        assert set(shape["required"]) == set(original_args)
        return _response(_call("try_path", original_args, "open-2"))
    assert replies[1]["id"] == "open-2" and replies[1]["name"] == "try_path"
    assert _call("try_path", original_args, "open-2") in [
        part for content in request["contents"] for part in content["parts"]
    ]
    assert not tools and request["generationConfig"]["responseMimeType"] == "application/json"
    _assert_terminal_schema(request)
    observed = replies[1]["response"]["result"]
    assert observed["obs"]["stage"] == "open"
    answer = _terminal(
        {
            "kind": "plan",
            "trigger_ref": target,
            "dialog_obs": observed["obs"]["obs_id"],
            "inside": [],
            "dismiss": "Escape",
        },
    )
    return _response(
        {"text": json.dumps(answer if terminal_override is None else terminal_override)}
    )


def _assert_terminal_schema(request):
    assert any(
        "The matches field counts distinct browser controls" in part["text"]
        and "Choose plan only if try_path actually returned an open observation" in part["text"]
        for part in request["systemInstruction"]["parts"]
    )
    schema = request["generationConfig"]["responseJsonSchema"]
    assert set(schema["required"]) == {"proposal", "finalization_status"}
    final_schema = schema["properties"]
    branches = {
        branch["properties"]["kind"]["enum"][0]: branch
        for branch in final_schema["proposal"]["anyOf"]
    }
    plan, clarification = branches["plan"], branches["clarify"]
    assert (
        set(plan["properties"])
        == set(plan["required"])
        == {"kind", "trigger_ref", "dialog_obs", "inside", "dismiss"}
    )
    assert set(clarification["properties"]) == {"kind", "question", "candidates"}
    assert set(clarification["required"]) == {"kind", "question"}
    assert plan["additionalProperties"] is clarification["additionalProperties"] is False
    assert {"type": "null"} in clarification["properties"]["candidates"]["anyOf"]
    assert final_schema["finalization_status"]["properties"]["status"]["enum"] == ["final_answer"]


@pytest.mark.parametrize("fields", [{}, {"candidates": None}, {"candidates": ["c1", "c2"]}])
def test_clarification_accepts_only_its_own_fields_with_optional_references(fields):
    question = "Which matching control?"
    reply = validate_model_json(
        GeminiProposalReply,
        json.dumps(_terminal({"kind": "clarify", "question": question} | fields)),
    )
    refs = tuple(fields["candidates"]) if fields.get("candidates") is not None else None
    assert reply.proposal.root == GeminiClarification(
        kind="clarify", question=question, candidates=refs
    )


@pytest.mark.parametrize(
    "proposal",
    [
        {"kind": "clarify"},
        {"kind": "clarify", "question": None},
        {"kind": "clarify", "question": "x" * 97},
        {"kind": "clarify", "question": "  Which control?"},
        {"kind": "clarify", "question": "Which control?", "candidates": ["c1"]},
        {"kind": "clarify", "question": "Which control?", "candidates": ["c1", "c1"]},
        {"kind": "clarify", "question": "Which control?", "trigger_ref": None},
        {"kind": "plan", "trigger_ref": "c1", "dialog_obs": "o1", "dismiss": "Escape"},
    ],
)
def test_malformed_terminal_proposals_are_rejected(proposal):
    with pytest.raises(ContractValidationError):
        validate_model_json(GeminiProposalReply, json.dumps(_terminal(proposal)))


def _investigate_fixture(tmp_path, ambiguous, terminal_override=None):
    candidate_path = "controls/duplicate-row" if ambiguous else "dev/candidate"
    build = snapshot(ROOT / "fixtures" / candidate_path, build_id="candidate", project_root=ROOT)
    reference = snapshot(ROOT / "fixtures/dev/reference", build_id="reference", project_root=ROOT)
    case = CaseSpec(
        case_id="gemini-mock",
        report="Closing Delta's editor loses focus.",
        candidate=build.build_ref,
        reference=reference.build_ref,
    )
    draft = IntentDraft.model_validate(
        json.loads((ROOT / "examples/booking.json").read_bytes())["draft"]
    )
    run = create_run(tmp_path, case_id=case.case_id, mode="mock", reference_requested=True)
    intent = confirm(
        case, PROFILE, run, supplied_draft=draft, ask=lambda _: "yes", show=lambda _: None
    )
    assert intent is not None
    result = investigate(
        case,
        intent,
        time.monotonic() + 35,
        run=run,
        candidate=build,
        profile=PROFILE,
        transport=partial(_fixture_provider, terminal_override=terminal_override),
        max_provider_requests=8,
    )
    events = load_events(run.run_dir)[0]
    return result, events, run, case, build, reference, intent


@pytest.mark.browser
@pytest.mark.detached
@pytest.mark.parametrize("ambiguous", [False, True])
def test_openminion_preserves_signed_history_through_a_grounded_outcome(tmp_path, ambiguous):
    result, events, run, case, build, reference, intent = _investigate_fixture(tmp_path, ambiguous)
    if ambiguous:
        assert result.plan is None and result.reason == "ambiguous-subject"
        assert run.state.verdict == "NEEDS_CLARIFICATION"
        assert [
            event.payload["name"] for event in events if event.event_type == "tool.returned"
        ] == ["describe_controls"]
        finalize(
            run, case=case, candidate_manifest=build.manifest, reference_manifest=reference.manifest
        )
        return
    assert result.plan is not None, (
        result,
        [(event.event_type, event.payload) for event in events],
    )
    assert result.plan.trigger.anchor.name == "Delta"
    shapes = [
        shape
        for event in events
        if event.event_type == "exploration.wire"
        for shape in event.payload["declared_tools"]
        if shape["name"] == "try_path"
    ]
    assert shapes and shapes[0]["properties"] == ("activation_key", "target_ref")
    verification = verify_run(run, case, ValidatedReplay(result.plan, intent), build, reference)
    assert run.state.verdict == "WITNESSED"
    assert [trial.process_rc for trial in verification.receipts] == [1, 1, 1, 0, 0, 0]
    assert b"synthetic-signature-" not in (run.run_dir / "events.jsonl").read_bytes()

    assert [event.payload["name"] for event in events if event.event_type == "tool.returned"] == [
        "describe_controls",
        "try_path",
    ]
    assert 1 <= sum(event.event_type == "exploration.wire" for event in events) <= 8
    assert (
        next(event for event in events if event.event_type == "exploration.wire").payload[
            "completion_tokens"
        ]
        == 30
    )


@pytest.mark.browser
@pytest.mark.parametrize("ambiguous", [False, True])
def test_clarification_requires_actual_ambiguity_and_matching_references(tmp_path, ambiguous):
    proposal = {"kind": "clarify", "question": "Which matching control?"}
    if ambiguous:
        proposal["candidates"] = ["c_unknown_one", "c_unknown_two"]
    result, events, run, *_ = _investigate_fixture(tmp_path, ambiguous, _terminal(proposal))
    assert result.plan is None and result.reason == "subject-unverified"
    assert run.state.verdict == "INCONCLUSIVE"
    assert all(
        event.payload["stage"] == "grounding" and event.payload["envelope"] == "interpreted"
        for event in events
        if event.event_type == "exploration.proposal-check"
    )
    assert [event.payload["name"] for event in events if event.event_type == "tool.returned"] == (
        ["describe_controls"] if ambiguous else ["describe_controls", "try_path"]
    )


@pytest.mark.browser
@pytest.mark.parametrize("valid_envelope", [True, False])
def test_terminal_rejection_reports_bounded_field_diagnostics(tmp_path, valid_envelope):
    proposal = {
        "kind": "clarify",
        "candidates": "private-candidate-value",
        "trigger_ref": None,
        **{f"private-field-{i}": "private-question-value" for i in range(20)},
    }
    answer = (
        _terminal(proposal)
        if valid_envelope
        else {"proposal": {"kind": "clarify", "question": "Which control?"}}
    )
    result, events, run, *_ = _investigate_fixture(tmp_path, True, answer)
    assert result.plan is None and result.reason == "invalid-input"
    assert run.state.verdict == "INCONCLUSIVE"
    checks = [event.payload for event in events if event.event_type == "exploration.proposal-check"]
    assert len(checks) == 2
    for check in checks:
        assert check["proposal_kind"] == "clarify"
        if valid_envelope:
            assert check["stage"] == "proposal-schema" and check["envelope"] == "interpreted"
            assert check["truncated"] and len(check["errors"]) == 8
            assert {
                "location": ("proposal", "clarify", "question"),
                "type": "missing",
                "input_type": None,
            } in check["errors"]
            assert {
                "location": ("proposal", "clarify", "candidates"),
                "type": "tuple_type",
                "input_type": "str",
            } in check["errors"]
            assert {
                "location": ("proposal", "clarify", "trigger_ref"),
                "type": "extra_forbidden",
                "input_type": "NoneType",
            } in check["errors"]
            assert any(error["location"][-1] == "<unknown>" for error in check["errors"])
        else:
            assert check["stage"] == "terminal-envelope" and check["envelope"] == "invalid-envelope"
            assert check["errors"] == (
                {"location": ("finalization_status",), "type": "missing", "input_type": None},
            )
    recorded = (run.run_dir / "events.jsonl").read_bytes()
    assert b"private-" not in recorded and b"synthetic-signature-" not in recorded
    assert [event.payload["name"] for event in events if event.event_type == "tool.returned"] == [
        "describe_controls"
    ]


def test_pinned_sdk_call_shape_cannot_retain_signature_and_codec_rejects_wrong_id():
    # The SDK's canonical tool model accepts name, arguments and ID. Opaque metadata
    # cannot survive in it, so the transport must retain the original native parts.
    assert "thoughtSignature" not in ToolCall.model_fields
    conversation = GeminiConversation()
    reply = conversation.response(
        _response(_call("describe_controls", {}, "call-id")), GEMINI_MODEL, {"describe_controls"}
    )
    assistant = reply["choices"][0]["message"]
    tool = {"role": "tool", "tool_call_id": "wrong", "content": "{}"}
    with pytest.raises(FocusWitnessError, match="wire contract"):
        conversation.request({"messages": [assistant, tool]}, 256)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("model", "gemini-3.8-flash"),
        ("api_key_env", "OTHER_API_KEY"),
        ("base_url", "https://example.invalid"),
    ],
)
def test_profile_denies_out_of_scope_gemini(tmp_path, field, value):
    data = json.loads(PROFILE.read_bytes())
    data["providers"]["gemini"][field] = value
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))
    with pytest.raises(FocusWitnessError, match="approved scope"):
        validate_sdk_profile_file(path)


@pytest.mark.parametrize("status", [400, 401, 403, 429, 503])
def test_gemini_error_stops_without_retry_or_fallback(monkeypatch, status):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini-local-test-key")
    requests = []
    captures = []
    diagnostics = []

    def send(_self, request, **kwargs):
        assert request.headers["x-goog-api-key"] == "synthetic-gemini-local-test-key"
        assert "authorization" not in request.headers and kwargs["follow_redirects"] is False
        assert str(request.url) == f"{GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent"
        requests.append(request)
        return httpx.Response(
            status,
            json={"error": {"message": "synthetic"}},
            headers={"Retry-After": "20"},
            request=request,
        )

    monkeypatch.setattr(httpx.Client, "send", send)
    with pytest.raises(FocusWitnessError):
        run_sdk_turn(
            profile_path=PROFILE,
            instructions="Reply with local_only.",
            user_message="Test.",
            live=True,
            wire_observer=captures.append,
            diagnostic_observer=diagnostics.append,
            max_provider_requests=3,
        )
    assert len(requests) == 1 and len(captures) == 1
    assert captures[0].http_status == status
    assert [event.category for event in diagnostics] == [
        "request-started",
        *(["http-503"] if status == 503 else []),
    ]


@pytest.mark.parametrize(
    ("error", "cause", "tls_started", "expected"),
    [
        (httpx.ConnectError, socket.gaierror, False, "dns-failure"),
        (httpx.ConnectError, ConnectionRefusedError, False, "connection-failure"),
        (httpx.ConnectError, ssl.SSLError, True, "tls-failure"),
        (httpx.ConnectTimeout, None, False, "connection-timeout"),
        (httpx.ConnectTimeout, None, True, "tls-timeout"),
        (httpx.ReadTimeout, None, True, "read-timeout"),
    ],
)
def test_gemini_transport_diagnostics_are_bounded_without_retry(
    monkeypatch, error, cause, tls_started, expected
):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini-local-test-key")
    diagnostics, wires = [], []

    def send(_self, request, **_kwargs):
        assert [(item.category, item.request_index) for item in diagnostics] == [
            ("request-started", 1)
        ]
        if tls_started:
            request.extensions["trace"]("connection.start_tls.started", {"private": "discard"})
        exc = error("private diagnostic", request=request)
        if cause is not None:
            raise exc from cause("private diagnostic")
        raise exc

    monkeypatch.setattr(httpx.Client, "send", send)
    with pytest.raises(FocusWitnessError) as failure:
        run_sdk_turn(
            profile_path=PROFILE,
            instructions="Return text.",
            user_message="Local test.",
            live=True,
            max_provider_requests=3,
            wire_observer=wires.append,
            diagnostic_observer=diagnostics.append,
        )
    assert [(item.category, item.request_index) for item in diagnostics] == [
        ("request-started", 1),
        (expected, 1),
    ]
    assert len(wires) == 1 and wires[0].http_status is None
    assert "private diagnostic" not in str(failure.value)


def test_sdk_timeout_is_distinct_from_transport_timeout(monkeypatch):
    def expire(*_args, **_kwargs):
        raise TurnTimeoutError("private diagnostic")

    monkeypatch.setattr(Agent, "run", expire)
    diagnostics = []
    with pytest.raises(FocusWitnessError, match="OpenMinion turn timed out"):
        run_sdk_turn(
            profile_path=PROFILE,
            instructions="Return text.",
            user_message="Local test.",
            transport=lambda *_: pytest.fail("No mock request is expected."),
            diagnostic_observer=diagnostics.append,
        )
    assert [(item.category, item.request_index) for item in diagnostics] == [("sdk-timeout", None)]


def test_gemini_body_timeout_preserves_available_http_status(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini-local-test-key")
    diagnostics, wires = [], []

    class UnreadableBody(httpx.SyncByteStream):
        def __iter__(self):
            raise httpx.ReadTimeout("private diagnostic")

    def send(_self, request, **kwargs):
        assert kwargs["stream"]
        return httpx.Response(200, request=request, stream=UnreadableBody())

    monkeypatch.setattr(httpx.Client, "send", send)
    with pytest.raises(FocusWitnessError):
        run_sdk_turn(
            profile_path=PROFILE,
            instructions="Return text.",
            user_message="Local test.",
            live=True,
            diagnostic_observer=diagnostics.append,
            wire_observer=wires.append,
        )
    assert [event.category for event in diagnostics] == ["request-started", "read-timeout"]
    assert len(wires) == 1 and wires[0].http_status == 200
    assert wires[0].prompt_tokens is None
