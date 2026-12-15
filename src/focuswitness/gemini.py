"""Translate OpenMinion's completion boundary to Gemini's generateContent API."""

import json
from dataclasses import dataclass, field
from typing import Any, Generic, Literal, Self, TypeVar

from pydantic import Field, model_validator

from focuswitness.contracts import (
    CanonicalModel,
    ToolResponse,
    canonical_json_str,
    parse_strict_json,
    validate_model_json,
)
from focuswitness.errors import ContractValidationError, SdkBoundaryError

_Proposal = TypeVar("_Proposal")


class GeminiFinalizationStatus(CanonicalModel):
    status: Literal["final_answer"]
    reasoning: str = Field(max_length=160)
    remaining_work: Literal[""]
    blocking_reason: Literal[""]

    @model_validator(mode="after")
    def _bounded_trailer(self) -> Self:
        if len(canonical_json_str(self).encode("utf-8")) > 512:
            raise ValueError("Finalization status exceeds the trailer byte limit")
        return self


class GeminiTerminalReply(CanonicalModel, Generic[_Proposal]):
    proposal: _Proposal
    finalization_status: GeminiFinalizationStatus


def _protocol_error() -> SdkBoundaryError:
    return SdkBoundaryError(
        "Gemini reply or conversation violated the wire contract", code="invalid-output"
    )


def _terminal_browser_result(content: str) -> str | dict[str, Any]:
    """Expose the validated observation directly to the terminal model request."""
    try:
        wrapper = parse_strict_json(content, max_bytes=8192)
        result = validate_model_json(ToolResponse, wrapper["outputs"]["data"], max_bytes=8192)
    except (ContractValidationError, KeyError, TypeError):
        return content
    return result.model_dump(mode="json")


def _native_schema(schema: Any) -> Any:
    if isinstance(schema, list):
        return [_native_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result = {
        key: (
            {name: _native_schema(child) for name, child in value.items()}
            if key in ("properties", "$defs")
            else _native_schema(value)
        )
        for key, value in schema.items()
        if key not in ("default", "title", "discriminator")
    }
    if "const" in result:
        result["enum"] = [result.pop("const")]
    if "oneOf" in result and "discriminator" in schema:
        # The branches require distinct kind values, so their alternatives cannot overlap.
        result["anyOf"] = result.pop("oneOf")
    return result


def gemini_usage(reply: dict) -> dict:
    usage = reply.get("usageMetadata", {})
    if not isinstance(usage, dict):
        return {}
    completion = usage.get("candidatesTokenCount")
    thoughts = usage.get("thoughtsTokenCount", 0)
    return {
        "prompt_tokens": usage.get("promptTokenCount"),
        "thinking_tokens": thoughts if type(thoughts) is int and thoughts >= 0 else None,
        "completion_tokens": (
            completion + thoughts
            if type(completion) is int
            and type(thoughts) is int
            and completion >= 0
            and thoughts >= 0
            else None
        ),
        "total_tokens": usage.get("totalTokenCount"),
    }


@dataclass
class GeminiConversation:
    """Retain opaque provider parts in memory, keyed by the original function ID."""

    calls: dict[str, tuple[str, dict, list[dict]]] = field(default_factory=dict, repr=False)
    signed_text: dict[str, list[dict] | None] = field(default_factory=dict, repr=False)

    def request(self, payload: dict, max_tokens: int) -> dict:
        system, contents = [], []
        pending: dict[str, str] = {}
        seen: set[str] = set()
        response_format = payload.get("response_format")
        for message in payload["messages"]:
            role, content = message["role"], message.get("content") or ""
            if not isinstance(content, str):
                raise _protocol_error()
            if role in ("system", "developer"):
                system.append({"text": content})
                continue
            if pending and role != "tool":
                raise _protocol_error()
            if role == "assistant":
                calls = message.get("tool_calls") or []
                if calls:
                    # Serial tool execution is required by the browser contract.
                    if len(calls) != 1:
                        raise _protocol_error()
                    call = calls[0]
                    identifier = call.get("id")
                    saved = self.calls.get(identifier)
                    if not saved or identifier in seen:
                        raise _protocol_error()
                    name, args, parts = saved
                    function = call["function"]
                    if function["name"] != name or json.loads(function["arguments"]) != args:
                        raise _protocol_error()
                    pending[identifier] = name
                    seen.add(identifier)
                else:
                    parts = self.signed_text.get(content, [{"text": content}])
                    if parts is None:
                        raise _protocol_error()
                contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                identifier = message.get("tool_call_id")
                name = pending.pop(identifier, None)
                if name is None:
                    raise _protocol_error()
                result = (
                    _terminal_browser_result(content)
                    if response_format and name in ("describe_controls", "try_path")
                    else content
                )
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "id": identifier,
                                    "name": name,
                                    "response": {"result": result},
                                }
                            }
                        ],
                    }
                )
            elif role == "user":
                contents.append({"role": "user", "parts": [{"text": content}]})
            else:
                raise _protocol_error()
        if pending:
            raise _protocol_error()

        generation: dict[str, Any] = {
            "maxOutputTokens": max_tokens,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        }
        result: dict[str, Any] = {"contents": contents, "generationConfig": generation}
        if system:
            result["systemInstruction"] = {"parts": system}
        if response_format:
            generation["responseMimeType"] = "application/json"
            generation["responseJsonSchema"] = _native_schema(
                response_format["json_schema"]["schema"]
            )
        if tools := payload.get("tools"):
            declarations = []
            for item in tools:
                function = item["function"]
                name = function["name"]
                schema = function.get("parameters", {"type": "object", "properties": {}})
                if name == "try_path":
                    schema = {
                        "type": "object",
                        "properties": {
                            "target_ref": {
                                "type": "string",
                                "description": "Observed initial control ID",
                            },
                            "activation_key": {"type": "string", "enum": ["Enter", "Space"]},
                        },
                        "required": ["target_ref", "activation_key"],
                        "additionalProperties": False,
                    }
                declarations.append(
                    {
                        "name": name,
                        "description": function.get("description", ""),
                        "parametersJsonSchema": _native_schema(schema),
                    }
                )
            choice = payload.get("tool_choice")
            if isinstance(choice, dict):
                config = {"mode": "ANY", "allowedFunctionNames": [choice["function"]["name"]]}
            else:
                config = {"mode": {"required": "ANY", "none": "NONE"}.get(choice, "AUTO")}
            result["tools"] = [{"functionDeclarations": declarations}]
            result["toolConfig"] = {"functionCallingConfig": config}
        return result

    def response(self, reply: dict, model: str, exposed: set[str]) -> dict:
        try:
            (candidate,) = reply["candidates"]
            if candidate["finishReason"] != "STOP":
                raise _protocol_error()
            parts = candidate["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
            calls = [part for part in parts if "functionCall" in part]
            if not calls and not text.strip():
                raise _protocol_error()
            message: dict[str, Any] = {"role": "assistant", "content": text}
            if calls:
                (part,) = calls
                call = part["functionCall"]
                identifier, name, args = call["id"], call["name"], call.get("args", {})
                signature = part.get("thoughtSignature")
                if not isinstance(signature, str) or not signature:
                    raise _protocol_error()
                if (
                    not isinstance(identifier, str)
                    or not identifier
                    or identifier in self.calls
                    or name not in exposed
                    or not isinstance(args, dict)
                ):
                    raise _protocol_error()
                if name == "try_path":
                    if set(args) != {"target_ref", "activation_key"}:
                        raise _protocol_error()
                    args = {
                        "actions": [
                            {"op": "tab_until", "ref": args["target_ref"]},
                            {"op": "key", "key": args["activation_key"]},
                        ]
                    }
                self.calls[identifier] = (name, args, parts)
                message["tool_calls"] = [
                    {
                        "id": identifier,
                        "type": "function",
                        "function": {"name": name, "arguments": canonical_json_str(args)},
                    }
                ]
            elif any("thoughtSignature" in part for part in parts) and text:
                old = self.signed_text.setdefault(text, parts)
                if old != parts:
                    self.signed_text[text] = None
            return {
                "model": reply.get("modelVersion", model),
                "choices": [
                    {"finish_reason": "tool_calls" if calls else "stop", "message": message}
                ],
                "usage": gemini_usage(reply),
            }
        except (KeyError, TypeError, ValueError, AttributeError):
            raise _protocol_error() from None
