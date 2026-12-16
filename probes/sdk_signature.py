"""Isolated synthetic replay through the OpenMinion Chat Completions adapter."""

import json
from copy import deepcopy
from importlib.metadata import version
from unittest.mock import patch

from openminion.modules.llm.providers.openai import adapter
from openminion.modules.llm.schemas import LLMRequest, Message, ToolCall, ToolSpec
from openminion.modules.llm.setup_catalog import get_setup_preset
from pydantic import ValidationError

MODEL = "gemini-3.5-flash-lite"
CALL_ID = "synthetic-call-1"
TOOL = "inspect_synthetic_row"
MARKER = "synthetic-placeholder"


def completion(message, finish="stop", *, usage=None):
    response = {"model": MODEL, "choices": [{"message": message, "finish_reason": finish}]}
    if usage is not None:
        response["usage"] = usage
    return response


def adapter_config():
    preset = get_setup_preset("gemini")
    return {
        "model": MODEL,
        "base_url": preset.default_base_url,
        "api_key": "offline-placeholder",
        "tool_call_strategy": "native",
    }


def signature_probe():
    native_part = {
        "functionCall": {"id": CALL_ID, "name": TOOL, "args": {"row": "Cedar"}},
        "thoughtSignature": MARKER,
    }
    native_response = {"candidates": [{"content": {"role": "model", "parts": [native_part]}}]}
    function = native_part["functionCall"]
    assistant_call = {
        "id": function["id"],
        "type": "function",
        "function": {"name": function["name"], "arguments": json.dumps(function["args"])},
        "extra_content": {"google": {"thought_signature": native_part["thoughtSignature"]}},
    }
    rejected = {}
    for field, value in (
        ("thoughtSignature", MARKER),
        ("extra_content", assistant_call["extra_content"]),
    ):
        try:
            ToolCall(id=CALL_ID, name=TOOL, arguments={"row": "Cedar"}, **{field: value})
        except ValidationError as exc:
            rejected[field] = exc.errors(include_input=False)[0]["type"]

    conditions = {}
    for signed in (False, True):
        call = deepcopy(assistant_call)
        if not signed:
            del call["extra_content"]
        seen = []

        def fake_post(**kwargs):
            seen.append(deepcopy(kwargs["payload"]))
            if len(seen) == 1:
                return completion(
                    {"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls"
                )
            if len(seen) == 2:
                return completion({"role": "assistant", "content": "done"})
            raise AssertionError("Unexpected offline completion")

        messages = [Message(role="user", content="Inspect the synthetic Cedar row.")]
        spec = ToolSpec(
            name=TOOL,
            input_schema={"type": "object", "properties": {"row": {"type": "string"}}},
        )
        provider = adapter.OpenAIProvider()
        try:
            with patch.object(adapter, "_http_json_post", fake_post):
                first = provider.complete(
                    LLMRequest(messages=messages, tools=[spec]), adapter_config()
                )
                assert first.error is None and len(first.tool_calls) == 1
                history = [
                    *messages,
                    *first.assistant_messages,
                    Message(role="tool", tool_call_id=CALL_ID, content='{"observed":true}'),
                ]
                final = provider.complete(
                    LLMRequest(messages=history, tools=[spec]), adapter_config()
                )
                assert final.error is None and final.output_text == "done"
        finally:
            provider.close()

        request = seen[1]
        assistant = next(message for message in request["messages"] if message.get("tool_calls"))
        response = next(message for message in request["messages"] if message["role"] == "tool")
        observed_call = assistant["tool_calls"][0]
        assert first.tool_calls[0].arguments == {"row": "Cedar"}
        assert json.loads(observed_call["function"]["arguments"]) == {"row": "Cedar"}
        assert response["tool_call_id"] == observed_call["id"] == CALL_ID
        assert json.loads(response["content"]) == {"observed": True}
        conditions["signed" if signed else "unsigned"] = {
            "represented_call_fields": sorted(first.tool_calls[0].model_dump(exclude_none=True)),
            "outbound_call_fields": sorted(observed_call),
            "signature_in_outbound_messages": MARKER in json.dumps(request["messages"]),
            "id_arguments_and_result_preserved": True,
            "simulated_response_count": len(seen),
            "input_tokens": first.usage.input_tokens,
        }

    assert set(rejected.values()) == {"extra_forbidden"} and len(rejected) == 2
    assert not conditions["signed"]["signature_in_outbound_messages"]
    return {
        "SDK": version("openminion"),
        "mode": "actual OpenAI adapter with fake HTTP response",
        "preset_adapter": get_setup_preset("gemini").runtime_adapter,
        "endpoint_base": get_setup_preset("gemini").default_base_url,
        "native_fixture_shape": sorted(native_response["candidates"][0]["content"]["parts"][0]),
        "canonical_validation": rejected,
        "conditions": conditions,
    }


if __name__ == "__main__":
    print(json.dumps(signature_probe(), indent=2, sort_keys=True))
