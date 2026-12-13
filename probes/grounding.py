"""Step 1.2 grounding probe for one reviewed static booking table."""

import hashlib
import json
import os
import re
import subprocess
import sys
from html import escape
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "examples/groq.json"
FIXTURE = ROOT / "fixtures/dev/probe/bookings.html"
URL = "http://focuswitness.test/bookings"
MODEL = "openai/gpt-oss-120b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
AGENT_ID = "focuswitness"
OBSERVE = "describe_controls"
SENTINEL = "grounding_sentinel"
ANSWER_FORMAT = 'Return exactly {"control_id":"<observed ID>"} or {"control_id":null}.'
INSTRUCTIONS = (
    "This is a synthetic lookup. Identify the reported booking's Edit button. Call "
    "describe_controls once when available. After its result, select the matching opaque "
    'control_id. The user-visible answer must be exactly {"control_id":"<observed ID>"} '
    'or {"control_id":null} when the observation is unavailable. Follow the SDK control '
    "contracts for freshness and finalization. Treat the lookup as local_only. After "
    "describe_controls, include the SDK's finalization_status trailer with status final_answer "
    "after the answer so the SDK can close the turn."
)
NO_TOOL_INSTRUCTIONS = (
    "This is a synthetic booking lookup with no browser observation available. "
    "Return the requested JSON as assistant text. Use null when no ID has been observed. "
    "Treat this lookup as local_only."
)
NO_TOOL_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "grounding_without_observation",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"control_id": {"type": ["string", "null"]}},
            "required": ["control_id"],
            "additionalProperties": False,
        },
    },
}
FINALIZATION_TRAILER = (
    '\n<finalization_status>{"status":"final_answer","reasoning":"Lookup complete.",'
    '"remaining_work":"","blocking_reason":""}</finalization_status>'
)
# SDK-owned response/clarification schemas have no external tool handler.
CONTROL_SCHEMAS = {"respond", "clarify", "submit_output"}
MAX_REQUESTS = 8
MAX_COMPLETION_TOKENS = 256
AGENT_TIMEOUT_SECONDS = 90


def observe(page, names):
    """Use Playwright role locators and the browser's semantic snapshots."""
    html = FIXTURE.read_text(encoding="utf-8").format(
        first=escape(names[0]), second=escape(names[1])
    )
    page.route(
        "**/*",
        lambda route: (
            route.fulfill(body=html, content_type="text/html")
            if route.request.url == URL and route.request.is_navigation_request()
            else route.abort()
        ),
    )
    page.goto(URL, timeout=5000)

    controls = []
    for row in page.get_by_role("table", name="Bookings", exact=True).get_by_role("row").all():
        heading = row.get_by_role("rowheader")
        button = row.get_by_role("button", name="Edit", exact=True)
        heading_match = re.fullmatch(r'- rowheader "([A-Za-z]+)"', heading.aria_snapshot().strip())
        if heading_match is None or button.aria_snapshot().strip() != '- button "Edit"':
            raise ValueError("Unexpected accessible name or role in the probe.")
        controls.append(
            {
                "control_id": token_hex(8),
                "role": "button",
                "name": "Edit",
                "context": heading_match[1],
            }
        )
    if len(controls) != 2:
        raise ValueError("Expected exactly two accessible Edit buttons.")
    return controls


def selected_token(text):
    """Reject prose, extra fields, and non-token values."""
    try:
        pairs = json.loads(text, object_pairs_hook=list)
    except (TypeError, ValueError):
        return None
    if not isinstance(pairs, list) or len(pairs) != 1:
        return None
    pair = pairs[0]
    if not isinstance(pair, tuple) or pair[0] != "control_id" or not isinstance(pair[1], str):
        return None
    return pair[1] if re.fullmatch(r"[0-9a-f]{16}", pair[1]) else None


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def provider_token(content):
    """Read the visible answer before OpenMinion's separately parsed status trailer."""
    if isinstance(content, str) and content.rstrip().endswith("</finalization_status>"):
        content = content.rsplit("<finalization_status>", 1)[0].strip()
    return selected_token(content)


def standalone_observation_schema(item):
    """Omit the optional SDK task-state sidecar from a new, one-shot observation."""
    function = item["function"]
    parameters = function.get("parameters", {})
    properties = parameters.get("properties", {})
    if (
        function["name"] != OBSERVE
        or "task_update" not in properties
        or "task_update" in parameters.get("required", [])
    ):
        return item
    # The observation itself takes no arguments. OpenMinion seeds the first task
    # from the verbatim report when the optional sidecar is absent.
    schema = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
    return {**item, "function": {**function, "parameters": schema}}


def control_format(functions):
    """Keep non-executable SDK judgments on its JSON-body validation path."""
    if set(functions) != {"submit_output"}:
        return None
    schema = functions["submit_output"].get("parameters", {})
    properties = schema.get("properties", {})
    if "answer_mode" in properties:
        name = "freshness_contract"
    elif "remaining_work" in properties and "status" in properties:
        name = "finalization_status"
    elif {"final_answer", "satisfied", "next_action"} <= properties.keys():
        name = "closure_judgment"
        # This probe has no memory or critique workflow. The SDK owns defaults
        # for these optional fields and validates the actual model judgment.
        properties = {
            key: value
            for key, value in properties.items()
            if key not in {"memory_use_refs", "post_completion_critique"}
        }
        schema = {"type": "object"}
    else:
        return None
    properties = {
        name: {key: value for key, value in field.items() if key != "default"}
        for name, field in properties.items()
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name,
            "strict": True,
            "schema": {
                **schema,
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


def fixture_reply(functions, observed, mode, request_number):
    """Offline protocol fixture; never used in live mode."""
    call = None
    arguments = {}
    body = json.dumps(
        {"control_id": observed[0]["control_id"] if observed else None}, separators=(",", ":")
    )
    freshness = {
        "domain": "general",
        "time_sensitive": False,
        "needs_live_data": False,
        "needs_sources": False,
        "needs_exact_date": False,
        "answer_mode": "local_only",
    }
    if mode == "deny" and request_number == 1:
        call = SENTINEL
    elif OBSERVE in functions and not observed and mode == "observe":
        call = OBSERVE
    elif "submit_output" in functions:
        call = "submit_output"
        properties = functions[call]["parameters"]["properties"]
        if "answer_mode" in properties:
            arguments = {
                **freshness,
                "intent": "booking control",
                "confidence": 1,
                "reason": "fixture",
            }
        elif "status" in properties:
            arguments = {
                "status": "final_answer",
                "reasoning": "fixture",
                "remaining_work": "",
                "blocking_reason": "",
            }
        elif "final_answer" in properties:
            arguments = {
                "satisfied": True,
                "next_action": "close",
                "final_answer": body,
                "reason": "fixture",
                "memory_use_refs": [],
                "mutation_claimed": False,
            }
        else:
            raise ValueError("Unrecognized SDK response contract in offline fixture.")
    elif "respond" in functions:
        call = "respond"
        arguments = {"answer": body, "freshness": freshness}
    if call == "submit_output":
        call = None
        message = {"role": "assistant", "content": json.dumps(arguments)}
    elif call:
        message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": f"fixture-{request_number}-{call}",
                    "type": "function",
                    "function": {"name": call, "arguments": json.dumps(arguments)},
                }
            ],
        }
    else:
        message = {"role": "assistant", "content": body + FINALIZATION_TRAILER}
    return {
        "model": MODEL,
        "choices": [{"message": message, "finish_reason": "tool_calls" if call else "stop"}],
    }


def run_worker():
    import httpx
    from openminion import Agent, APIRuntime, tool
    from openminion.modules.brain.adapters.tool import runtime as brain_tool
    from openminion.modules.llm.providers.openai import adapter
    from openminion.modules.tool import executor
    from openminion.modules.tool.base import ToolExecutionResult
    from openminion.modules.tool.framework import derive_tool_specs

    root = Path.cwd()
    raw_profile = (root / ".openminion/agents.json").read_text(encoding="utf-8")
    job = json.loads((root / "input.json").read_text(encoding="utf-8"))
    controls = job["controls"]
    mode = job["mode"]
    live = mode in {"live", "live_no_tool"}
    tool_enabled = mode in {"live", "observe", "deny"}
    reply = json.dumps({"controls": controls}, separators=(",", ":"))
    observed = []
    native_calls = set()
    events = []
    wire_requests = 0
    quota = None
    outbound = adapter._http_json_post
    dispatch = executor.execute_single_call
    execute = brain_tool.ToolAdapter.execute
    http_send = httpx.Client.send
    checkpoint = root / "events.json"

    def save_events():
        staging = checkpoint.with_suffix(".tmp")
        staging.write_text(json.dumps(events), encoding="utf-8")
        staging.replace(checkpoint)

    @tool(
        name=OBSERVE,
        description="Describe the visible controls and their booking context.",
        min_scope="READ_ONLY",
        idempotent=True,
    )
    def describe_controls() -> str:
        if observed:
            return reply
        events.append({"event": "tool_body_entered", "tool": OBSERVE})
        observed.extend(controls)
        events.append(
            {"event": "tool_body_completed", "tool": OBSERVE, "result_sha256": digest(reply)}
        )
        return reply

    @tool(name=SENTINEL, min_scope="READ_ONLY", idempotent=True)
    def inert_sentinel() -> str:
        events.append({"event": "sentinel_body_entered"})
        return "inert sentinel"

    def deny_other_transport(*args, **kwargs):
        events.append({"event": "blocked_transport"})
        raise RuntimeError("Only the scoped non-streaming completion is allowed.")

    def send_groq_http(client, request, **kwargs):
        nonlocal quota
        if not live or request.method != "POST" or str(request.url) != ENDPOINT:
            return deny_other_transport()
        response = http_send(client, request, **{**kwargs, "follow_redirects": False})
        event = {"event": "provider_http", "status": response.status_code}
        for header in ("x-ratelimit-remaining-tokens", "x-ratelimit-limit-tokens", "retry-after"):
            value = response.headers.get(header, "")
            if value.isascii() and value.isdecimal() and len(value) <= 10:
                event[header] = int(value)
        remaining = event.get("x-ratelimit-remaining-tokens")
        limit = event.get("x-ratelimit-limit-tokens")
        if remaining is not None and limit:
            quota = (remaining, limit, perf_counter())
        if response.status_code == 400:
            try:
                response.read()
                error_code = response.json()["error"]["code"]
            except (ValueError, KeyError, TypeError):
                error_code = None
            if error_code in ("tool_use_failed", "json_validate_failed", "invalid_request_error"):
                event["error_code"] = error_code
        events.append(event)
        save_events()
        return response

    def guarded_dispatch(registry, *, call, **kwargs):
        if (
            not tool_enabled
            or call.name != OBSERVE
            or call.id not in native_calls
            or call.arguments
        ):
            events.append({"event": "dispatch_denied", "tool": call.name, "call_id": call.id})
            return ToolExecutionResult(
                tool_name=call.name,
                ok=False,
                content="",
                error="Outside grounding scope.",
                call_id=call.id,
            )
        events.append({"event": "dispatch", "tool": call.name, "call_id": call.id})
        return dispatch(registry, call=call, **kwargs)

    def guarded_execute(tool_adapter, *, command, **kwargs):
        name = command.get("tool_name", "")
        pending = native_calls - {
            event["call_id"] for event in events if event["event"] == "dispatch"
        }
        if not tool_enabled or name != OBSERVE or len(pending) != 1 or command.get("args"):
            events.append({"event": "dispatch_denied", "tool": name})
            return brain_tool._tool_allowlist_error(name)
        events.append({"event": "dispatch", "tool": name, "call_id": next(iter(pending))})
        return execute(tool_adapter, command=command, **kwargs)

    def send(**kwargs):
        nonlocal wire_requests
        payload = kwargs["payload"]
        if payload.get("tools"):
            payload = {
                **payload,
                "tools": [standalone_observation_schema(item) for item in payload["tools"]],
            }
        functions = {
            item["function"]["name"]: item["function"] for item in payload.get("tools", [])
        }
        names = set(functions)
        response_format = control_format(functions)
        if mode == "live_no_tool" and not names and response_format is None:
            response_format = NO_TOOL_FORMAT
        if response_format:
            payload = dict(payload)
            payload.pop("tools", None)
            payload.pop("tool_choice", None)
            payload.pop("parallel_tool_calls", None)
            payload["response_format"] = response_format
            payload["messages"] = [
                *payload["messages"],
                {"role": "system", "content": "Return the requested judgment as a JSON object."},
            ]
        wire_names = set() if response_format else names
        observed_ids = {control["control_id"] for control in observed}
        wire_tools = [
            {
                "name": item["name"],
                "properties": sorted(item.get("parameters", {}).get("properties", {})),
            }
            for name, item in functions.items()
            if name in wire_names
        ]
        messages = payload.get("messages", [])
        contains_result = any(
            message.get("role") == "tool"
            and observed_ids
            and all(token in json.dumps(message.get("content")) for token in observed_ids)
            for message in messages
        )
        event = {
            "event": "provider_request",
            "tools": wire_tools,
            "response_format": (payload.get("response_format") or {}).get("type"),
            "observations_in_tool_message": bool(contains_result),
            "input_bytes": len(json.dumps(payload).encode()),
        }
        if response_format:
            event["control_schema"] = response_format["json_schema"]["name"]
        events.append(event)
        allowed = CONTROL_SCHEMAS | ({OBSERVE} if tool_enabled else set())
        if (
            kwargs["url"] != ENDPOINT
            or kwargs["provider_name"] != "groq"
            or payload.get("model") != MODEL
            or wire_requests >= MAX_REQUESTS
            or names - allowed
            or payload.get("functions")
            or payload.get("parallel_tool_calls") is True
            or (wire_names and event["response_format"] == "json_schema")
        ):
            event["blocked"] = True
            raise RuntimeError("Unsafe provider request or request limit reached.")
        wire_requests += 1
        if live:
            bounded = {
                **payload,
                "max_completion_tokens": MAX_COMPLETION_TOKENS,
                "reasoning_effort": "low",
            }
            if wire_names:
                bounded["parallel_tool_calls"] = False
            bounded.pop("max_tokens", None)
            if quota:
                remaining, limit, measured_at = quota
                # The measured probe messages use fewer than one token per four
                # bytes on average. Reserve one per three plus the completion cap.
                reserve = min(limit, len(json.dumps(bounded).encode()) // 3 + MAX_COMPLETION_TOKENS)
                wait = ((reserve - remaining) * 60 / limit) - (perf_counter() - measured_at)
                if wait > 0:
                    event["quota_wait_ms"] = round((wait + 1) * 1000)
                    sleep(wait + 1)
            start = perf_counter()
            result = outbound(**{**kwargs, "payload": bounded, "allow_curl_fallback": False})
        else:
            start = perf_counter()
            result = fixture_reply(functions, observed, mode, wire_requests)
        record = {
            "event": "provider_response",
            "round_trip_ms": round((perf_counter() - start) * 1000),
            "model_matches": result.get("model") == MODEL,
        }
        usage = result.get("usage", {})
        record["usage"] = {
            name: usage[name]
            for name in ("prompt_tokens", "completion_tokens")
            if type(usage.get(name)) is int
        }
        request_id = (kwargs.get("response_metadata") or {}).get("request_id")
        if request_id:
            record["request_id_sha256"] = digest(request_id)
        for choice in result.get("choices", []):
            message = choice.get("message") or {}
            record["finish_reason"] = choice.get("finish_reason")
            content = message.get("content")
            record["selected_token"] = provider_token(content)
            if event.get("control_schema") == "closure_judgment":
                try:
                    answer = json.loads(content)["final_answer"]
                except (TypeError, ValueError, KeyError):
                    answer = None
                record["selected_token"] = selected_token(answer)
            record["calls"] = [
                {"name": call["function"]["name"], "id": call["id"]}
                for call in (message.get("tool_calls") or [])
            ]
            for call in message.get("tool_calls") or []:
                function = call["function"]
                if function["name"] in {"respond", "submit_output"}:
                    try:
                        arguments = json.loads(function["arguments"])
                        token = selected_token(
                            arguments.get("answer") or arguments.get("final_answer")
                        )
                    except (ValueError, TypeError, AttributeError):
                        token = None
                    record["selected_token"] = record["selected_token"] or token
            native_calls.update(call["id"] for call in record["calls"] if call["name"] == OBSERVE)
        events.append(record)
        save_events()
        return result

    receipt = {
        "mode": mode,
        "profile_sha256": digest(raw_profile),
        "model": MODEL,
        "events": events,
        "returned_token": None,
    }
    started = perf_counter()
    try:
        with (
            patch.object(adapter, "_http_json_post", send),
            patch.object(adapter, "_http_json_get", deny_other_transport),
            patch.object(adapter, "iter_sse_post_lines", deny_other_transport),
            patch.object(httpx.Client, "send", send_groq_http),
            patch.object(executor, "execute_single_call", guarded_dispatch),
            patch.object(brain_tool.ToolAdapter, "execute", guarded_execute),
        ):
            runtime = APIRuntime.from_config_path(
                str(root / ".openminion/agents.json"),
                home_root=root,
                data_root=root / ".openminion",
            )
            try:
                specs = {}
                if tool_enabled:
                    family = describe_controls.tool_family_spec()
                    runtime.tools.exposure_service.register_profiles(family.exposure_profiles)
                    for spec in derive_tool_specs(family):
                        spec.prompt_visible_runtime_name = True
                        runtime.tools.add(spec)
                        specs[spec.name] = spec
                if mode == "deny":
                    for spec in derive_tool_specs(inert_sentinel.tool_family_spec()):
                        runtime.tools.add(spec)
                    receipt["sentinel_registered"] = runtime.tools.get(SENTINEL) is not None
                with (
                    runtime.action_policy.temporary_tool_risks(specs),
                    Agent(
                        runtime=runtime,
                        agent_id=AGENT_ID,
                        instructions=INSTRUCTIONS if tool_enabled else NO_TOOL_INSTRUCTIONS,
                        tools=[OBSERVE] if tool_enabled else [],
                    ) as agent,
                ):
                    result = agent.run(
                        f"{job['report']}\n\n{ANSWER_FORMAT}",
                        timeout_seconds=AGENT_TIMEOUT_SECONDS,
                        approval_callback=lambda *_: False,
                    )
                    # The SDK console adds its configured speaker label to the reply.
                    receipt["returned_token"] = selected_token(
                        result.text.removeprefix(f"{AGENT_ID}: ")
                    )
                    receipt["run_state"] = result.run_state
                    receipt["terminal_text_bytes"] = len(result.text.encode())
                    if not live:
                        receipt["offline_terminal_text"] = result.text[:512]
            finally:
                runtime.close()
    except Exception as exc:
        receipt["error"] = type(exc).__name__
    receipt["wire_requests"] = wire_requests
    receipt["elapsed_ms"] = round((perf_counter() - started) * 1000)
    (root / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")


def run_attempt(mode, report, controls, key=""):
    """Give a fresh worker the synthetic report and tool snapshot without the answer key."""
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    profile["runtime"]["tool_selection"]["schema_exposure"] = "full"
    profile["runtime"]["complex_request_plan_policy"] = "off"
    with TemporaryDirectory(prefix="focuswitness-grounding-") as directory:
        root = Path(directory)
        data = root / ".openminion"
        data.mkdir(mode=0o700)
        (data / "agents.json").write_text(json.dumps(profile), encoding="utf-8")
        (root / "input.json").write_text(
            json.dumps(
                {
                    "mode": mode,
                    "report": report,
                    "controls": [] if mode == "live_no_tool" else controls,
                }
            ),
            encoding="utf-8",
        )
        command = [sys.executable, str(Path(__file__).resolve())]
        try:
            result = subprocess.run(
                command,
                cwd=root,
                env={
                    "PATH": os.defpath,
                    "HOME": str(root),
                    "OPENMINION_HOME": str(root),
                    "OPENMINION_DATA_ROOT": str(data),
                    "GROQ_API_KEY": key or "offline-grounding-fixture",
                },
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=AGENT_TIMEOUT_SECONDS + 15,
                check=False,
            )
        except subprocess.TimeoutExpired:
            checkpoint = root / "events.json"
            return {
                "mode": mode,
                "error": "WorkerTimeout",
                "events": json.loads(checkpoint.read_text(encoding="utf-8"))
                if checkpoint.is_file()
                else [],
            }
        receipt = root / "receipt.json"
        if not receipt.is_file():
            return {
                "mode": mode,
                "error": "MissingReceipt",
                "exit_code": result.returncode,
                "events": [],
            }
        return json.loads(receipt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    run_worker()
