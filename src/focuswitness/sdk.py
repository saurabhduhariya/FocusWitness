"""Isolated OpenMinion 0.1.26 runtime factory, wire payload validator, and clean session runner."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass, field
from importlib.metadata import version as pkg_version
from pathlib import Path
from typing import Any, Literal
from unittest.mock import patch

from openminion import Agent, APIRuntime
from openminion.modules.llm.providers.openai import adapter as openai_adapter
from openminion.modules.tool.framework import derive_tool_specs

from focuswitness.config import (
    DEFAULT_CAPS,
    RuntimeCaps,
    SdkProfileSummary,
    assert_no_secrets,
    validate_sdk_profile_file,
)
from focuswitness.contracts import (
    CanonicalModel,
    IdentifierName,
    NonNegInt,
    PosInt,
    ProviderMeta,
    ShortText,
    ToolEvent,
    canonical_json_str,
)
from focuswitness.errors import (
    ContractValidationError,
    PolicyViolationError,
    SdkBoundaryError,
    sanitize_summary,
)
from focuswitness.tools import (
    DESCRIBE_CONTROLS_NAME,
    TRY_PATH_NAME,
    BrowserToolSession,
    build_agent_tools,
)

DEFAULT_CONTROL_SCHEMAS: frozenset[str] = frozenset({"respond", "clarify", "submit_output"})


class WireToolShape(CanonicalModel):
    """Canonical parameter shape captured from either local tool decl or provider payload."""

    name: IdentifierName
    properties: tuple[str, ...] = ()
    required: tuple[str, ...] = ()


class WireRequestCapture(CanonicalModel):
    """Redacted per-request wire payload telemetry emitted toward provider."""

    request_index: PosInt
    model: ShortText
    tool_names: tuple[str, ...] = ()
    declared_tools: tuple[WireToolShape, ...] = ()
    response_format_name: str | None = None
    has_legacy_functions: bool = False
    parallel_tool_calls: bool | None = None
    input_bytes: NonNegInt


@dataclass(slots=True)
class SdkTurnResult:
    """Clean bounded output from one isolated OpenMinion agent turn."""

    text: str
    clean_text: str
    run_state: str | None
    provider_meta: ProviderMeta
    wire_captures: tuple[WireRequestCapture, ...]
    tool_events: tuple[ToolEvent, ...]
    elapsed_ms: int
    raw_metadata: Mapping[str, Any] = field(default_factory=dict)
    timed_out: bool = False
    cancelled: bool = False


ProviderTransport = Callable[[int, dict[str, Any]], dict[str, Any]]


def _extract_declared_tool_shapes(tools: Sequence[Callable[..., Any]]) -> dict[str, WireToolShape]:
    """Derive exact expected OpenAI/Groq wire shapes from decorated @tool callables."""
    shapes: dict[str, WireToolShape] = {}
    for fn in tools:
        builder = getattr(fn, "tool_family_spec", None)
        if not callable(builder):
            raise ContractValidationError(
                "Exposed tool callable must be decorated with @openminion.tool",
                stage="explore",
                code="invalid-input",
            )
        family = builder()
        for spec in derive_tool_specs(family):
            args_model = getattr(spec, "args_model", None)
            if args_model is not None and hasattr(args_model, "model_json_schema"):
                schema = args_model.model_json_schema()
            else:
                schema = dict(getattr(spec, "parameters", {}) or {})
            props = tuple(sorted((schema.get("properties") or {}).keys()))
            reqs = tuple(sorted(schema.get("required") or ()))
            shapes[spec.name] = WireToolShape(name=spec.name, properties=props, required=reqs)
    return shapes


def _strip_optional_task_update(tool_item: Mapping[str, Any]) -> dict[str, Any]:
    fn = dict(tool_item.get("function") or {})
    params = dict(fn.get("parameters") or {})
    props = dict(params.get("properties") or {})
    required = list(params.get("required") or ())
    if "task_update" not in props or "task_update" in required:
        return dict(tool_item)
    props.pop("task_update", None)
    params["properties"] = props
    if "$defs" in params and isinstance(params["$defs"], dict):
        defs = dict(params["$defs"])
        defs.pop("TaskCondition", None)
        if defs:
            params["$defs"] = defs
        else:
            params.pop("$defs", None)
    fn["parameters"] = params
    return {**tool_item, "function": fn}


def _rewrite_standalone_control_schema(functions: Mapping[str, Any]) -> dict[str, Any] | None:
    """Convert OpenMinion internal submit_output judgments to Groq strict JSON schema."""
    if set(functions) != {"submit_output"}:
        return None
    schema = dict(functions["submit_output"].get("parameters") or {})
    props = dict(schema.get("properties") or {})
    if "answer_mode" in props:
        schema_name = "freshness_contract"
    elif "remaining_work" in props and "status" in props:
        schema_name = "finalization_status"
    elif {"final_answer", "satisfied", "next_action"} <= props.keys():
        schema_name = "closure_judgment"
        props = {
            k: v
            for k, v in props.items()
            if k not in {"memory_use_refs", "post_completion_critique"}
        }
        schema = {"type": "object"}
    else:
        return None

    clean_props = {
        k: {sub_k: sub_v for sub_k, sub_v in v.items() if sub_k != "default"}
        for k, v in props.items()
        if isinstance(v, Mapping)
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema_name,
            "strict": True,
            "schema": {
                **schema,
                "properties": clean_props,
                "required": list(clean_props),
                "additionalProperties": False,
            },
        },
    }


def validate_and_capture_wire_payload(
    payload: Mapping[str, Any],
    *,
    request_index: int,
    declared_shapes: Mapping[str, WireToolShape],
    expected_model: str,
    allowed_control_schemas: Collection[str] = DEFAULT_CONTROL_SCHEMAS,
    allow_optional_task_update: bool = False,
) -> WireRequestCapture:
    """Validate provider payload against declared tools & safety invariants, returning telemetry."""
    if payload.get("functions") is not None:
        raise PolicyViolationError(
            "Deprecated provider 'functions' parameter is forbidden",
            stage="explore",
            code="scope-denied",
        )
    parallel = payload.get("parallel_tool_calls")
    if parallel is True:
        raise PolicyViolationError(
            "parallel_tool_calls=True is forbidden; sequential calls only",
            stage="explore",
            code="scope-denied",
        )
    model_val = str(payload.get("model") or "")
    if model_val != expected_model:
        raise PolicyViolationError(
            f"Provider payload model '{model_val}' mismatches authorized '{expected_model}'",
            stage="explore",
            code="scope-denied",
        )

    wire_tools = list(payload.get("tools") or ())
    tool_names: list[str] = []
    captured_shapes: list[WireToolShape] = []
    allowed_all = set(declared_shapes) | set(allowed_control_schemas)

    for entry in wire_tools:
        fn = entry.get("function") or {}
        name = str(fn.get("name") or "").strip()
        if not name or name not in allowed_all:
            raise PolicyViolationError(
                f"Unapproved tool exposed in provider payload: {name or '<empty>'}",
                stage="explore",
                code="scope-denied",
            )
        tool_names.append(name)
        if name in declared_shapes:
            params = fn.get("parameters") or {}
            raw_props = dict(params.get("properties") or {})
            raw_req = tuple(sorted(params.get("required") or ()))
            if (
                allow_optional_task_update
                and "task_update" in raw_props
                and "task_update" not in raw_req
            ):
                raw_props.pop("task_update", None)
            actual_shape = WireToolShape(
                name=name,
                properties=tuple(sorted(raw_props.keys())),
                required=raw_req,
            )
            expected_shape = declared_shapes[name]
            if (
                actual_shape.properties != expected_shape.properties
                or actual_shape.required != expected_shape.required
            ):
                raise PolicyViolationError(
                    f"Wire tool schema drift for '{name}'",
                    stage="explore",
                    code="scope-denied",
                )
            captured_shapes.append(actual_shape)

    resp_fmt = payload.get("response_format")
    resp_fmt_type = resp_fmt.get("type") if isinstance(resp_fmt, Mapping) else None
    if wire_tools and resp_fmt_type == "json_schema":
        raise PolicyViolationError(
            "Provider request cannot combine function tools with json_schema response_format",
            stage="explore",
            code="scope-denied",
        )
    resp_fmt_name: str | None = None
    if isinstance(resp_fmt, Mapping) and isinstance(resp_fmt.get("json_schema"), Mapping):
        resp_fmt_name = str(resp_fmt["json_schema"].get("name") or "") or None

    raw_bytes = canonical_json_str(dict(payload)).encode("utf-8", errors="replace")
    return WireRequestCapture(
        request_index=request_index,
        model=model_val,
        tool_names=tuple(tool_names),
        declared_tools=tuple(captured_shapes),
        response_format_name=resp_fmt_name,
        has_legacy_functions=False,
        parallel_tool_calls=parallel if isinstance(parallel, bool) else None,
        input_bytes=len(raw_bytes),
    )


def _sanitized_temp_profile(profile_path: Path, summary: SdkProfileSummary) -> str:
    """Load, verify secret-free, and normalize the agent profile JSON for temp workspace."""
    raw = json.loads(profile_path.read_text(encoding="utf-8"))
    assert_no_secrets(raw, context="sdk_runtime_profile")
    # Ensure schema_exposure stays explicit & isolated config never carries inline credentials
    runtime_cfg = dict(raw.get("runtime") or {})
    runtime_cfg["daemon_auto_start"] = False
    runtime_cfg["debug_enabled"] = False
    runtime_cfg["memory_enabled"] = False
    tool_sel = dict(runtime_cfg.get("tool_selection") or {})
    tool_sel["allow_runtime_direct_fallback"] = False
    tool_sel.setdefault("schema_exposure", "full")
    runtime_cfg["tool_selection"] = tool_sel
    runtime_cfg.setdefault("complex_request_plan_policy", "off")
    raw["runtime"] = runtime_cfg
    raw["enabled_plugins"] = []
    if summary.default_agent in raw.get("agents", {}):
        raw["agents"][summary.default_agent].setdefault("default_channel", "console")
    return json.dumps(raw, separators=(",", ":"), sort_keys=True)


def run_sdk_turn(
    *,
    profile_path: Path,
    instructions: str,
    user_message: str,
    tool_session: BrowserToolSession | None = None,
    extra_tools: Sequence[Callable[..., Any]] = (),
    caps: RuntimeCaps = DEFAULT_CAPS,
    timeout_seconds: float | None = None,
    approval_callback: Callable[[str, dict[str, Any], str], bool] | None = None,
    cancel_event: threading.Event | None = None,
    live: bool = False,
    transport: ProviderTransport | None = None,
    strip_entry_task_update: bool = True,
    rewrite_control_schemas: bool = True,
    max_provider_requests: int = 16,
    max_completion_tokens: int = 512,
    reasoning_effort: str = "low",
    tool_exposure_allowed: Collection[str] | None = None,
) -> SdkTurnResult:
    """Create a fresh isolated APIRuntime + Agent, execute one bounded turn, and clean up."""
    if live and transport is not None:
        raise ContractValidationError(
            "Cannot combine live=True with offline mock transport",
            stage="explore",
            code="invalid-input",
        )
    if not live and transport is None:
        raise ContractValidationError(
            "Offline run_sdk_turn requires an explicit mock transport callback",
            stage="explore",
            code="invalid-input",
        )

    summary = validate_sdk_profile_file(profile_path)
    if live:
        if not summary.api_key_env or not os.environ.get(summary.api_key_env):
            raise SdkBoundaryError(
                "Required provider credential environment variable is missing",
                stage="explore",
                code="provider-unavailable",
            )

    eff_timeout = float(
        min(timeout_seconds, caps.total_investigation_timeout_s)
        if timeout_seconds is not None
        else caps.total_investigation_timeout_s
    )
    if eff_timeout <= 0:
        raise PolicyViolationError(
            "SDK turn timeout must be positive",
            stage="explore",
            code="timeout",
        )

    tools_list: list[Callable[..., Any]] = []
    if tool_session is not None:
        tools_list.extend(build_agent_tools(tool_session))
    if extra_tools:
        tools_list.extend(extra_tools)

    declared_shapes = _extract_declared_tool_shapes(tools_list)
    allowed_wire_tools = (
        frozenset(tool_exposure_allowed)
        if tool_exposure_allowed is not None
        else frozenset(declared_shapes)
    )
    expected_endpoint = (
        f"{summary.base_url.rstrip('/')}/chat/completions" if summary.base_url else ""
    )

    profile_json = _sanitized_temp_profile(profile_path, summary)
    wire_captures: list[WireRequestCapture] = []
    wire_requests = 0
    adapter_name = f"openminion_{summary.tool_call_strategy or 'native'}"
    server_ver = f"openminion-{pkg_version('openminion')}"

    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="focuswitness-sdk-") as tmp_dir:
        temp_root = Path(tmp_dir)
        temp_data = temp_root / ".openminion"
        temp_data.mkdir(mode=0o700)
        cfg_file = temp_data / "agents.json"
        cfg_file.write_text(profile_json, encoding="utf-8")
        os.chmod(cfg_file, 0o600)

        env_patch: dict[str, str] = {}
        if not live and summary.api_key_env and not os.environ.get(summary.api_key_env):
            env_patch[summary.api_key_env] = "offline-synthetic-sdk-key"

        real_http_post = openai_adapter._http_json_post

        def _deny_other_http(*_args: Any, **_kwargs: Any) -> Any:
            raise PolicyViolationError(
                "Only approved chat completion endpoint is permitted",
                stage="explore",
                code="scope-denied",
            )

        def _guarded_post(**kwargs: Any) -> dict[str, Any]:
            nonlocal wire_requests
            if cancel_event is not None and cancel_event.is_set():
                raise SdkBoundaryError(
                    "Cancelled before provider request", stage="explore", code="user-cancelled"
                )
            if (time.monotonic() - t0) >= eff_timeout:
                raise SdkBoundaryError(
                    "Investigation wall timeout reached", stage="explore", code="timeout"
                )
            if wire_requests >= max_provider_requests:
                raise PolicyViolationError(
                    f"Provider request count exceeded cap ({max_provider_requests})",
                    stage="explore",
                    code="budget-exhausted",
                )
            if kwargs.get("provider_name") != summary.provider_id:
                raise PolicyViolationError(
                    "Provider mismatch in wire call",
                    stage="explore",
                    code="scope-denied",
                )
            if expected_endpoint and kwargs.get("url") != expected_endpoint:
                raise PolicyViolationError(
                    "Unexpected endpoint URL in wire call",
                    stage="explore",
                    code="scope-denied",
                )

            payload = dict(kwargs["payload"])
            if payload.get("tools") and strip_entry_task_update:
                payload["tools"] = [_strip_optional_task_update(item) for item in payload["tools"]]

            if rewrite_control_schemas and payload.get("tools"):
                fn_map = {
                    str(it["function"]["name"]): it["function"]
                    for it in payload["tools"]
                    if isinstance(it, Mapping) and isinstance(it.get("function"), Mapping)
                }
                ctrl_fmt = _rewrite_standalone_control_schema(fn_map)
                if ctrl_fmt is not None:
                    payload.pop("tools", None)
                    payload.pop("tool_choice", None)
                    payload.pop("parallel_tool_calls", None)
                    payload["response_format"] = ctrl_fmt
                    payload["messages"] = [
                        *list(payload.get("messages") or ()),
                        {
                            "role": "system",
                            "content": "Return the requested judgment as a JSON object.",
                        },
                    ]

            wire_requests += 1
            subset_shapes = {k: v for k, v in declared_shapes.items() if k in allowed_wire_tools}
            cap = validate_and_capture_wire_payload(
                payload,
                request_index=wire_requests,
                declared_shapes=subset_shapes,
                expected_model=summary.model_id,
                allowed_control_schemas=DEFAULT_CONTROL_SCHEMAS,
                allow_optional_task_update=not strip_entry_task_update,
            )
            wire_captures.append(cap)

            if live:
                bounded = {
                    **payload,
                    "max_completion_tokens": max_completion_tokens,
                    "reasoning_effort": reasoning_effort,
                }
                if cap.declared_tools:
                    bounded["parallel_tool_calls"] = False
                bounded.pop("max_tokens", None)
                return real_http_post(
                    **{**kwargs, "payload": bounded, "allow_curl_fallback": False}
                )

            assert transport is not None
            return transport(wire_requests, payload)

        runtime: APIRuntime | None = None
        with (
            patch.dict(os.environ, env_patch) if env_patch else nullcontext(),
            ExitStack() as stack,
        ):
            stack.enter_context(patch.object(openai_adapter, "_http_json_post", _guarded_post))
            stack.enter_context(patch.object(openai_adapter, "_http_json_get", _deny_other_http))
            stack.enter_context(
                patch.object(openai_adapter, "iter_sse_post_lines", _deny_other_http)
            )
            try:
                runtime = APIRuntime.from_config_path(
                    str(cfg_file),
                    home_root=temp_root,
                    data_root=temp_data,
                )
                agent_tools: list[Any] = list(tools_list)
                with Agent(
                    runtime=runtime,
                    agent_id=summary.default_agent,
                    instructions=instructions,
                    tools=agent_tools,
                    forced_tools=None,
                ) as agent:
                    raw_res = agent.run(
                        user_message,
                        timeout_seconds=eff_timeout,
                        approval_callback=approval_callback,
                        cancel_event=cancel_event,
                    )
            except (PolicyViolationError, SdkBoundaryError, ContractValidationError):
                raise
            except Exception as exc:
                safe = sanitize_summary(str(exc), max_len=160)
                code: Literal["user-cancelled", "timeout", "provider-unavailable"] = (
                    "user-cancelled"
                    if cancel_event is not None and cancel_event.is_set()
                    else ("timeout" if "timeout" in safe.lower() else "provider-unavailable")
                )
                raise SdkBoundaryError(
                    f"SDK agent turn failed: {type(exc).__name__}: {safe}",
                    stage="explore",
                    code=code,
                ) from exc
            finally:
                if runtime is not None:
                    try:
                        runtime.close()
                    except Exception:
                        pass

    elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
    prefix = f"{summary.default_agent}: "
    raw_text = str(raw_res.text or "")
    clean_text = raw_text.removeprefix(prefix).strip()

    provider_meta = ProviderMeta(
        provider_id=summary.provider_id,
        model_id=summary.model_id,
        adapter=adapter_name,
        server_version=server_ver,
        profile_hash=summary.profile_hash,
        live=live,
        usage_source="provider" if live else "offline_mock",
    )
    events = tool_session.events if tool_session is not None else ()
    run_state = str(raw_res.run_state or "") or None
    return SdkTurnResult(
        text=raw_text,
        clean_text=clean_text,
        run_state=run_state,
        provider_meta=provider_meta,
        wire_captures=tuple(wire_captures),
        tool_events=events,
        elapsed_ms=elapsed_ms,
        raw_metadata=dict(raw_res.metadata or {}),
        timed_out=(run_state == "timeout"),
        cancelled=bool(
            run_state == "cancelled" or (cancel_event is not None and cancel_event.is_set())
        ),
    )


__all__ = [
    "DEFAULT_CONTROL_SCHEMAS",
    "DESCRIBE_CONTROLS_NAME",
    "TRY_PATH_NAME",
    "ProviderTransport",
    "SdkTurnResult",
    "WireRequestCapture",
    "WireToolShape",
    "run_sdk_turn",
    "validate_and_capture_wire_payload",
]
