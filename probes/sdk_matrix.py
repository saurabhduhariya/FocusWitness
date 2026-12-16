"""Bounded synthetic probes of the installed OpenMinion SDK."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import httpx
from openminion import Agent, AgentOutputValidationError, APIRuntime, tool
from openminion.modules.brain.loop.tools.messages import action_result_to_tool_message
from openminion.modules.brain.schemas import ActionResult
from openminion.modules.llm.providers.openai import adapter
from openminion.modules.llm.schemas import LLMRequest, Message
from openminion.modules.tool.errors import ToolRuntimeError
from openminion.modules.tool.framework import derive_tool_specs
from pydantic import BaseModel, ConfigDict
from pydantic import ValidationError as SchemaError
from pydantic_core import from_json

from probes.grounding import FINALIZATION_TRAILER
from probes.sdk_signature import MODEL, adapter_config, completion, signature_probe

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "examples/gemini.json"
PIN = "0.1.26"
WHEEL_SHA256 = "5979610bb7039f402bfa4342901661c106db22bb54736da506723ff53e168d5d"
MARKER = "synthetic_cedar_7482"
NAME = "inspect_fixture"
PROMPT = 'Read the synthetic observation {"row":"Cedar","id":"c_37"}. Return one JSON object with the matching control_id. Use no tools. This is a local_only lookup.'
EXPECTED_CONTROL_ID = "c_37"
FRESHNESS = {
    "intent": "select from a synthetic lookup",
    "domain": "general",
    "time_sensitive": False,
    "needs_live_data": False,
    "needs_fresh_data": False,
    "needs_exact_date": False,
    "needs_sources": False,
    "answer_mode": "local_only",
    "reason": "synthetic probe",
    "confidence": 1.0,
}


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    control_id: str


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def deny_http(*_args, **_kwargs):
    raise AssertionError("Offline SDK probe forbids live HTTP")


@contextmanager
def runtime_at(root: Path):
    root.mkdir(mode=0o700)
    data = root / ".openminion"
    data.mkdir(mode=0o700)
    config = data / "agents.json"
    settings = {
        "default_agent": "probe",
        "agents": {
            "probe": {
                "name": "probe",
                "provider": "openai",
                "default_channel": "console",
                "model_connections": {
                    "openai": {"default": True, "provider": "openai", "models": [MODEL]}
                },
            }
        },
        "providers": {
            "openai": {
                "model": MODEL,
                "base_url": adapter_config()["base_url"],
                "api_key_env": "GEMINI_API_KEY",
                "tool_call_strategy": "native",
            }
        },
        "enabled_channels": ["console"],
        "enabled_plugins": [],
        "runtime": {
            "daemon_auto_start": False,
            "debug_enabled": False,
            "memory_enabled": False,
            "complex_request_plan_policy": "off",
            "tool_selection": {"allow_runtime_direct_fallback": False, "schema_exposure": "full"},
        },
    }
    config.write_text(json.dumps(settings), encoding="utf-8")
    with patch.dict(os.environ, {"GEMINI_API_KEY": "offline-placeholder"}):
        runtime = APIRuntime.from_config_path(str(config), home_root=root, data_root=data)
        try:
            yield runtime
        finally:
            runtime.close()


def registry_probe(root):
    effects = []

    @tool(name=NAME, min_scope="READ_ONLY", idempotent=True)
    def inspect_fixture() -> str:
        effects.append("fixture")
        return MARKER

    @tool(name=NAME, min_scope="READ_ONLY", idempotent=True)
    def conflicting_fixture() -> str:
        effects.append("collision")
        return "unexpected"

    with runtime_at(root) as runtime:

        def fake_turn(*, payload, **_kwargs):
            assert payload["allowed_tools"] == [NAME]
            assert NAME in runtime.tools.list()
            inspect_fixture()
            return {"body": "healthy", "run_state": "completed"}

        agent = Agent(runtime=runtime, tools=[inspect_fixture])
        assert NAME not in runtime.tools.list()
        with patch.object(runtime, "run_turn", fake_turn):
            assert agent.run("Read fixture.").output == "healthy"
            assert NAME not in runtime.tools.list()
            family = agent._tool_family_builders[0]()
            runtime.tools.add(derive_tool_specs(family)[0])
            owned = runtime.tools.get(NAME)
            assert agent.run("Read fixture.").output == "healthy"
            assert runtime.tools.get(NAME) is owned
            collision = None
            try:
                Agent(runtime=runtime, tools=[conflicting_fixture]).run("Read fixture.")
            except ToolRuntimeError as exc:
                collision = type(exc).__name__
            assert collision and runtime.tools.get(NAME) is owned
        runtime.tools.unregister(NAME)

        def failed_turn(**_kwargs):
            assert NAME in runtime.tools.list()
            raise RuntimeError("synthetic turn failure")

        with patch.object(runtime, "run_turn", failed_turn):
            try:
                agent.run("Read fixture.")
            except RuntimeError as exc:
                assert str(exc) == "synthetic turn failure"
            else:
                raise AssertionError("Synthetic failure did not propagate")
        assert NAME not in runtime.tools.list()
        return {
            "mode": "installed Agent registration and registry with stubbed run_turn",
            "healthy_direct_body_effects": len(effects),
            "collision_error": collision,
            "caller_registration_survived": True,
            "temporary_removed_after_success_and_failure": True,
        }


def adapter_size_probe():
    provider = adapter.OpenAIProvider()
    cases = []
    try:
        for length in (400, 900, 1400, 2400):
            for position in ("start", "end", "paged"):
                filler = "x" * (length - len(MARKER))
                observation = [MARKER + filler] if position == "start" else [filler + MARKER]
                if position == "paged":
                    observation = [filler[: length // 2], filler[length // 2 :] + MARKER]
                messages = [Message(role="user", content="Inspect the synthetic observation.")]
                for index, body in enumerate(observation):
                    outputs = {"data": body}
                    if index < len(observation) - 1:
                        outputs["next_cursor"] = "page-2"
                    messages.append(
                        action_result_to_tool_message(
                            f"synthetic-{index}",
                            NAME,
                            ActionResult(
                                command_id=f"synthetic-{index}", status="success", outputs=outputs
                            ),
                        )
                    )
                seen = []

                def fake_post(**kwargs):
                    seen.extend(
                        message["content"]
                        for message in kwargs["payload"]["messages"]
                        if message["role"] == "tool"
                    )
                    return completion(
                        {"role": "assistant", "content": "done"},
                        usage={"prompt_tokens": 120, "completion_tokens": 12, "total_tokens": 132},
                    )

                with patch.object(adapter, "_http_json_post", fake_post):
                    response = provider.complete(LLMRequest(messages=messages), adapter_config())
                assert response.error is None and seen == [
                    message.content for message in messages[1:]
                ]
                assert (
                    response.usage.input_tokens,
                    response.usage.output_tokens,
                    response.usage.total_tokens,
                ) == (120, 12, 132)
                decoded = [json.loads(body) for body in seen]
                marker_present = any(MARKER in body["outputs"]["data"] for body in decoded)
                assert marker_present == (position != "end" or length <= 1200)
                cases.append(
                    {
                        "nominal_observation_characters": length,
                        "position": position,
                        "emitted_observation_bytes": [len(body.encode()) for body in observation],
                        "adapter_bytes": [len(body.encode()) for body in seen],
                        "adapter_sha256": [digest(body.encode()) for body in seen],
                        "marker_present": marker_present,
                        "reported_truncation": [body.get("truncation") for body in decoded],
                        "simulated_provider_usage": [120, 12, 132],
                    }
                )
    finally:
        provider.close()
    return {
        "mode": "installed SDK compaction and adapter with fake HTTP response",
        "conditions": cases,
    }


def fake_control(payload, text):
    name = ((payload.get("response_format") or {}).get("json_schema") or {}).get("name")
    if name == "freshness_contract":
        return json.dumps(FRESHNESS)
    if name == "finalization_status":
        return (
            '{"status":"final_answer","reasoning":"done","remaining_work":"","blocking_reason":""}'
        )
    if name == "closure_judgment" or any(
        "You are the turn-closure gate." in str(message["content"])
        for message in payload["messages"]
        if message["role"] == "system"
    ):
        return json.dumps(
            {
                "satisfied": True,
                "reason": "done",
                "next_action": "close",
                "final_answer": text,
                "mutation_claimed": False,
            }
        )
    return None


def session_probe(root):
    seen = []

    def fake_post(**kwargs):
        payload = kwargs["payload"]
        seen.append(MARKER in json.dumps(payload["messages"]))
        assert len(seen) <= 24, "Synthetic turn request budget exhausted"
        text = "Synthetic lookup complete."
        reply = fake_control(payload, text) or (text + FINALIZATION_TRAILER)
        return completion({"role": "assistant", "content": reply})

    with patch.object(adapter, "_http_json_post", fake_post):
        with runtime_at(root / "first") as runtime:
            agent = Agent(runtime=runtime, tools=[])
            first = agent.run(
                f"Remember the synthetic code {MARKER}.", session_id="probe-a", timeout_seconds=12
            )
            assert first.thread_id
            first_seen = seen[:]
            seen.clear()
            continued = agent.run(
                "Reply with a short acknowledgement.",
                session_id="probe-a",
                thread_id=first.thread_id,
                timeout_seconds=12,
            )
            continued_seen = seen[:]
            seen.clear()
        with runtime_at(root / "fresh") as runtime:
            fresh = Agent(runtime=runtime, tools=[]).run(
                "Reply with a short acknowledgement.",
                session_id="probe-b",
                timeout_seconds=12,
            )
    assert first.session_id == continued.session_id and first.thread_id == continued.thread_id
    assert fresh.session_id != first.session_id and fresh.thread_id != first.thread_id
    assert any(first_seen) and any(continued_seen) and seen and not any(seen)
    return {
        "mode": "installed SDK turn routing with scripted adapter replies",
        "same_thread_marker_present": any(continued_seen),
        "fresh_root_marker_present": any(seen),
        "requests_in_each_condition": [len(first_seen), len(continued_seen), len(seen)],
        "same_thread_identity": first.thread_id == continued.thread_id,
        "separate_session_and_thread_identity": True,
    }


def typed_probe(root):
    effects = []
    results = {}

    @tool(name=NAME, min_scope="READ_ONLY", idempotent=True)
    def inspect_fixture() -> str:
        effects.append("body-completed")
        return MARKER

    for label, with_tool, valid in (
        ("no_tool_valid", False, True),
        ("tool_valid", True, True),
        ("tool_invalid", True, False),
    ):
        bodies_before = len(effects)
        seen = []
        issued = False

        def fake_post(**kwargs):
            nonlocal issued
            payload = kwargs["payload"]
            exposed = [item["function"]["name"] for item in payload.get("tools", [])]
            seen.append(
                {
                    "body_marker": MARKER in json.dumps(payload["messages"]),
                    "fixture_tool_exposed": NAME in exposed,
                    "schema_name": (
                        (payload.get("response_format") or {}).get("json_schema") or {}
                    ).get("name"),
                }
            )
            assert len(seen) <= 8, "Synthetic typed turn request budget exhausted"
            reply = '{"control_id":"c_37"}' if valid else '{"control_id":'
            if control := fake_control(payload, reply):
                return completion({"role": "assistant", "content": control})
            if with_tool and NAME in exposed and not issued:
                issued = True
                return completion(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "synthetic-observer",
                                "type": "function",
                                "function": {"name": NAME, "arguments": "{}"},
                            }
                        ],
                    },
                    "tool_calls",
                )
            return completion({"role": "assistant", "content": reply + FINALIZATION_TRAILER})

        with patch.object(adapter, "_http_json_post", fake_post):
            with runtime_at(root / label) as runtime:
                agent = Agent(
                    runtime=runtime,
                    output_type=Answer,
                    tools=[inspect_fixture] if with_tool else [],
                    instructions="Use the synthetic fixture if offered. Then return a JSON control_id.",
                )
                try:
                    receipt = agent.run(
                        "Select c_37 from the synthetic fixture. This is a local_only task.",
                        timeout_seconds=12,
                    )
                    output_matches = receipt.output.control_id == "c_37"
                    error = None
                except AgentOutputValidationError as exc:
                    output_matches = False
                    error = type(exc).__name__
                    error_fields = [item["type"] for item in exc.validation_error.errors()]
                    raw_bytes = len(exc.raw_text.encode())
                assert NAME not in runtime.tools.list()
        results[label] = {
            "output_matches": output_matches,
            "error_type": error,
            "validation_types": error_fields if error else [],
            "invalid_output_bytes": raw_bytes if error else None,
            "body_effects": len(effects) - bodies_before,
            "wire": seen,
        }

    assert results["no_tool_valid"]["output_matches"]
    assert results["no_tool_valid"]["body_effects"] == 0
    assert results["tool_valid"]["output_matches"], results
    assert results["tool_invalid"]["error_type"] == "AgentOutputValidationError"
    for label in ("tool_valid", "tool_invalid"):
        assert results[label]["body_effects"] == 1, results[label]
        assert any(wire["body_marker"] for wire in results[label]["wire"])
    return {
        "mode": "installed SDK turns with scripted Chat Completions responses",
        "conditions": results,
    }


def _measure_control_id(output, control_id):
    if not isinstance(control_id, str):
        return
    output["expected_id_match"] = control_id == EXPECTED_CONTROL_ID
    output["unavailable"].pop("expected_id_match", None)
    if re.fullmatch(r"c_[0-9]{1,8}", control_id):
        output["selected_control_id"] = control_id
        output["unavailable"].pop("selected_control_id", None)
    else:
        output["unavailable"]["selected_control_id"] = "outside-synthetic-id-format"


def _measure_whole_response(reply, output):
    candidates = reply.get("candidates")
    if not isinstance(candidates, list) or len(candidates) != 1:
        return None
    candidate = candidates[0]
    content = candidate.get("content") if isinstance(candidate, dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    texts = [
        part["text"]
        for part in (parts if isinstance(parts, list) else [])
        if isinstance(part, dict) and not part.get("thought") and isinstance(part.get("text"), str)
    ]
    if texts:
        unavailable = output["unavailable"]
        unavailable.pop("whole_json_syntax_valid", None)
        try:
            value = from_json("".join(texts), allow_inf_nan=False)
        except ValueError:
            output["whole_json_syntax_valid"] = False
            unavailable["whole_json_schema_valid"] = "invalid-json-syntax"
        else:
            output["whole_json_syntax_valid"] = True
            unavailable.pop("whole_json_schema_valid", None)
            try:
                Answer.model_validate(value)
            except SchemaError:
                output["whole_json_schema_valid"] = False
            else:
                output["whole_json_schema_valid"] = True
            if isinstance(value, dict):
                _measure_control_id(output, value.get("control_id"))
    finish_reason = candidate.get("finishReason") if isinstance(candidate, dict) else None
    if finish_reason in ("MAX_TOKENS", "SAFETY", "RECITATION"):
        return f"finish-{finish_reason.lower().replace('_', '-')}"
    return None


def schema_condition(profile, enabled, transport=None):
    from focuswitness import sdk
    from focuswitness.errors import FocusWitnessError, SdkBoundaryError

    output = {
        "sdk_typed_output_valid": None,
        "whole_json_syntax_valid": None,
        "whole_json_schema_valid": None,
        "selected_control_id": None,
        "expected_id_match": None,
        "unavailable": {
            "sdk_typed_output_valid": "sdk-validation-not-reached",
            "whole_json_syntax_valid": "no-provider-answer-text",
            "whole_json_schema_valid": "no-provider-answer-text",
            "selected_control_id": "no-parseable-string-id",
            "expected_id_match": "no-parseable-string-id",
        },
        "failure": None,
    }
    # Observe the native answer and pinned SDK validator without changing either result.
    decode_response = sdk.GeminiConversation.response
    coerce_output = sdk.Agent._coerce_output

    def observe_response(conversation, reply, model, exposed):
        finish_failure = _measure_whole_response(reply, output)
        try:
            return decode_response(conversation, reply, model, exposed)
        except SdkBoundaryError:
            output["failure"] = {
                "stage": "gemini-response",
                "reason": finish_failure or "wire-contract-rejected",
            }
            raise

    def observe_coercion(agent, text):
        try:
            typed = coerce_output(agent, text)
        except AgentOutputValidationError:
            output["unavailable"].pop("sdk_typed_output_valid", None)
            output["sdk_typed_output_valid"] = False
            output["failure"] = {
                "stage": "sdk-typed-output",
                "reason": "agent-output-validation-error",
            }
            raise
        output["unavailable"].pop("sdk_typed_output_valid", None)
        output["sdk_typed_output_valid"] = isinstance(typed, Answer)
        if isinstance(typed, Answer) and output["expected_id_match"] is None:
            _measure_control_id(output, typed.control_id)
        return typed

    wires, diagnostics = [], []
    started = time.monotonic()
    with (
        patch.object(sdk.GeminiConversation, "response", observe_response),
        patch.object(sdk.Agent, "_coerce_output", observe_coercion),
    ):
        try:
            result = sdk.run_sdk_turn(
                profile_path=profile,
                instructions="Return one JSON object. Use the synthetic observation only.",
                user_message=PROMPT,
                output_type=Answer,
                strict_response_schema=enabled,
                tool_exposure_allowed=(),
                live=transport is None,
                transport=transport,
                max_provider_requests=1,
                max_completion_tokens=128,
                timeout_seconds=60,
                wire_observer=wires.append,
                diagnostic_observer=diagnostics.append,
            )
        except FocusWitnessError as exc:
            if output["failure"] is None:
                status = next((wire.http_status for wire in wires if wire.http_status), None)
                output["failure"] = (
                    {"stage": "provider-http", "reason": f"http-{status}"}
                    if status is not None and status != 200
                    else {"stage": exc.failure.stage, "reason": exc.failure.code}
                )
        else:
            output["sdk_state"] = result.run_state
            if output["whole_json_syntax_valid"] is None:
                output["failure"] = {"stage": "whole-json", "reason": "no-provider-answer-text"}
            elif output["whole_json_syntax_valid"] is False:
                output["failure"] = {"stage": "whole-json", "reason": "invalid-json-syntax"}
            elif not output["whole_json_schema_valid"]:
                output["failure"] = {"stage": "whole-json", "reason": "schema-invalid"}
            elif output["expected_id_match"] is False:
                output["failure"] = {"stage": "expected-id", "reason": "unexpected-control-id"}
    metering = [wire.model_dump(mode="json") for wire in wires]
    for row in metering:
        if not any(
            row[key] is not None for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        ):
            if row["thinking_tokens"] == 0:
                row["thinking_tokens"] = None
    return output | {
        "schema_enabled": enabled,
        "elapsed_ms": int((time.monotonic() - started) * 1000),
        "wires": metering,
        "diagnostics": [detail.model_dump(mode="json") for detail in diagnostics],
    }


def schema_wire_probe(profile):
    shapes = []

    def respond(_index, request):
        config = request.get("generationConfig", {})
        shapes.append(
            {
                "inline_schema": bool(
                    config.get("responseJsonSchema") or config.get("responseSchema")
                ),
                "tools": bool(request.get("tools")),
            }
        )
        return {
            "modelVersion": MODEL,
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [{"text": '{"control_id":"c_37"}' + FINALIZATION_TRAILER}],
                    },
                    "finishReason": "STOP",
                }
            ],
        }

    cases = [schema_condition(profile, flag, respond) for flag in (False, True)]
    assert shapes == [
        {"inline_schema": False, "tools": False},
        {"inline_schema": True, "tools": False},
    ]
    assert all(row["sdk_typed_output_valid"] and row["expected_id_match"] for row in cases)
    assert all(row["whole_json_syntax_valid"] is False for row in cases)
    assert all(len(row["wires"]) == 1 for row in cases)
    assert all(row["wires"][0]["prompt_tokens"] is None for row in cases)
    return {
        "mode": "installed SDK and native Gemini codec with synthetic replies",
        "request_shapes": shapes,
        "conditions": cases,
    }


EVIDENCE = {
    "registration": {
        "existing": "tests/integration/test_tools.py::test_sdk_runtime_factory_wire_payload_matching_and_end_to_end_turn",
        "missing_control": "Same declaration reused across an ownership boundary and a distinct duplicate name.",
    },
    "semantic_selection": {
        "existing": "evidence/feasibility/A/README.md",
        "corroboration": "tests/integration/test_investigate.py::test_compact_gemini_proposal_expands_only_matching_opening_receipt",
        "missing_control": None,
    },
    "structured_output": {
        "existing": "evidence/phase-11/gemini-recovery.md",
        "missing_control": "Matched Gemini schema enabled/disabled with the same short no-tool prompt and request budget.",
    },
    "observation_size": {
        "existing": "tests/integration/test_tools.py::test_describe_pagination_byte_cap_foreign_tokens_and_reference_rejection",
        "corroboration": "tests/browser/test_observe.py::test_pagination_byte_budget_early_spill_oversize_and_ax_node_cap",
        "missing_control": "Measure bytes and sentinel survival through adapter serialization.",
    },
    "policy": {
        "existing": "evidence/phase-5.md",
        "corroboration": "tests/integration/test_exposure.py::test_scoped_approval_gate_enforces_preauth_budget_permanence_stale_and_exception",
        "missing_control": None,
    },
    "isolation": {
        "existing": "tests/integration/test_exposure.py::test_runtime_inventory_isolated_env_and_offline_step12_booking_grounding",
        "missing_control": "Inspect request history for the same thread versus a fresh session and data root.",
    },
    "timeout_and_cancellation": {
        "existing": "evidence/phase-12/reliability-recovery.md",
        "corroboration": "tests/integration/test_recovery.py::test_cancellation_during_browser_rpc_reaps_the_worker",
        "missing_control": None,
    },
    "error_and_cleanup": {
        "existing": "evidence/phase-11/gemini-recovery.md",
        "corroboration": "tests/integration/test_gemini.py::test_gemini_body_timeout_preserves_available_http_status",
        "missing_control": "Isolate typed output rejection after a completed harmless tool body.",
    },
    "adapter_compatibility": {
        "existing": "evidence/phase-12/dev-live-v1/summary.md",
        "historical_groq": "evidence/feasibility/A/README.md",
        "missing_control": "Run adapter ingest and continuation serialization with and without synthetic signature fields.",
    },
}


def report_header(profile, mode):
    return {
        "sdk": version("openminion"),
        "locked_wheel_sha256": WHEEL_SHA256,
        "model": MODEL,
        "profile_sha256": digest(profile.read_bytes()),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "started_at": datetime.now(UTC).isoformat(),
        "mode": mode,
    }


def offline_matrix(profile, selected=()):
    report = report_header(profile, "offline")
    report["reused_evidence"] = EVIDENCE
    with tempfile.TemporaryDirectory(prefix="focuswitness-sdk-matrix-") as name:
        root = Path(name)
        experiments = {
            "signature": signature_probe,
            "registration": lambda: registry_probe(root / "registry"),
            "observation_size": adapter_size_probe,
            "session_isolation": lambda: session_probe(root),
            "structured_output": lambda: typed_probe(root),
            "schema_wire": lambda: schema_wire_probe(profile),
        }
        results = {}
        with patch.object(httpx.Client, "send", deny_http):
            for label, probe in experiments.items():
                if selected and label not in selected:
                    continue
                started = time.monotonic()
                try:
                    result = {"status": "passed", "observations": probe()}
                except Exception as exc:
                    result = {"status": "failed", "error_type": type(exc).__name__}
                results[label] = result | {"elapsed_ms": int((time.monotonic() - started) * 1000)}
    report["results"] = results
    report["hosted_requests"] = 0
    return report


def live_contrast(profile, emit):
    report = report_header(profile, "live-schema-contrast")
    report["expected_control_id"] = EXPECTED_CONTROL_ID
    report["probe_sha256"] = digest(Path(__file__).read_bytes())
    report["request_ceiling"] = 2
    report["completion_token_cap_per_request"] = 128
    report["timeout_seconds_per_condition"] = 60
    report["minimum_cooldown_seconds"] = 16
    report["conditions"] = []
    emit(report)
    for enabled in (False, True):
        condition = schema_condition(profile, enabled)
        report["conditions"].append(condition)
        emit(report)
        request_count = len(
            [row for row in condition["diagnostics"] if row["category"] == "request-started"]
        )
        if request_count != 1 or [wire["http_status"] for wire in condition["wires"]] != [200]:
            report["stopped"] = "provider-or-accounting-failure"
            break
        wire = condition["wires"][0]
        if wire["tool_names"] or bool(wire["response_format_name"]) != enabled:
            report["stopped"] = "unmatched-request-shape"
            break
        if not enabled:
            time.sleep(16)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=PROFILE)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--live-schema-contrast", action="store_true")
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        choices=(
            "signature",
            "registration",
            "observation_size",
            "session_isolation",
            "structured_output",
            "schema_wire",
        ),
        help="Select offline probes for a focused run.",
    )
    args = parser.parse_args()
    if version("openminion") != PIN:
        parser.error(f"OpenMinion {PIN} is required")
    if args.profile.read_bytes() != PROFILE.read_bytes():
        parser.error("Use the pinned examples/gemini.json profile")
    if args.live_schema_contrast and args.only:
        parser.error("--only applies to offline probes")
    if args.live_schema_contrast and not os.environ.get("GEMINI_API_KEY", "").strip():
        parser.error("Load the approved billing-disabled credential in the environment")
    args.out.mkdir(mode=0o700, parents=False)
    receipt = args.out / "sdk-matrix.json"

    def emit(report):
        temporary = args.out / ".receipt.tmp"
        temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(receipt)

    if args.live_schema_contrast:
        report = live_contrast(args.profile, emit)
        success = len(report["conditions"]) == 2 and "stopped" not in report
    else:
        report = offline_matrix(args.profile, args.only)
        success = all(row["status"] == "passed" for row in report["results"].values())

    emit(report)
    print(f"SDK matrix receipt at {receipt}")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
