"""Gemini native wire fixtures exercised through the installed SDK and local Chromium."""

import json
import time
from pathlib import Path

import httpx
import pytest
from openminion.modules.llm.schemas import ToolCall

from focuswitness.config import GEMINI_BASE_URL, GEMINI_MODEL, validate_sdk_profile_file
from focuswitness.contracts import CaseSpec, IntentDraft
from focuswitness.errors import FocusWitnessError
from focuswitness.evidence import create_run, finalize, load_events
from focuswitness.fixtures import snapshot
from focuswitness.gemini import GeminiConversation
from focuswitness.intent import confirm
from focuswitness.investigate import investigate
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


def _fixture_provider(index, request):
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
    observed = _unwrap_tool_msg({"content": replies[0]["response"]["result"]})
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
        return _response(
            {
                "text": json.dumps(
                    {
                        "proposal": {"kind": "clarify", "question": "Which Delta control?"},
                        "finalization_status": {
                            "status": "final_answer",
                            "reasoning": "Ambiguous",
                            "remaining_work": "",
                            "blocking_reason": "",
                        },
                    }
                )
            }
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
    final_schema = request["generationConfig"]["responseJsonSchema"]["properties"]
    assert "before" not in final_schema["proposal"]["properties"]
    assert final_schema["finalization_status"]["properties"]["status"]["enum"] == ["final_answer"]
    observed = _unwrap_tool_msg({"content": replies[1]["response"]["result"]})
    assert observed["obs"]["stage"] == "open"
    return _response(
        {
            "text": json.dumps(
                {
                    "proposal": {
                        "kind": "plan",
                        "trigger_ref": target,
                        "dialog_obs": observed["obs"]["obs_id"],
                        "inside": [],
                        "dismiss": "Escape",
                    },
                    "finalization_status": {
                        "status": "final_answer",
                        "reasoning": "Done",
                        "remaining_work": "",
                        "blocking_reason": "",
                    },
                }
            )
        }
    )


@pytest.mark.browser
@pytest.mark.detached
@pytest.mark.parametrize("ambiguous", [False, True])
def test_openminion_preserves_signed_history_through_a_grounded_outcome(tmp_path, ambiguous):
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
        transport=_fixture_provider,
        max_provider_requests=8,
    )
    events = load_events(run.run_dir)[0]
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
            max_provider_requests=3,
        )
    assert len(requests) == 1 and len(captures) == 1
    assert captures[0].http_status == status
