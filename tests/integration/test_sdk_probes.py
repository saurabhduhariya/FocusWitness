"""Bounded, provider-free verification of the Phase 13 probe runner."""

import json
from pathlib import Path

import httpx
import pytest

from probes import sdk_matrix

pytestmark = [pytest.mark.integration, pytest.mark.sdk_offline]


def test_sdk_matrix_controls_and_data_minimization():
    report = sdk_matrix.offline_matrix(sdk_matrix.PROFILE)
    assert report["sdk"] == "0.1.26"
    assert report["hosted_requests"] == 0 and len(report["reused_evidence"]) == 9
    assert {label: result["status"] for label, result in report["results"].items()} == {
        "signature": "passed",
        "registration": "passed",
        "observation_size": "passed",
        "session_isolation": "passed",
        "structured_output": "passed",
        "schema_wire": "passed",
    }, report["results"]
    signature = report["results"]["signature"]["observations"]
    assert signature["conditions"]["signed"]["signature_in_outbound_messages"] is False
    assert signature["conditions"]["unsigned"]["id_arguments_and_result_preserved"]
    typed = report["results"]["structured_output"]["observations"]["conditions"]
    assert typed["tool_valid"]["output_matches"]
    assert typed["tool_invalid"]["body_effects"] == 1
    assert typed["tool_invalid"]["error_type"] == "AgentOutputValidationError"
    sizes = report["results"]["observation_size"]["observations"]["conditions"]
    assert [c["nominal_observation_characters"] for c in sizes if not c["marker_present"]] == [
        1400,
        2400,
    ]
    assert all(c["simulated_provider_usage"] == [120, 12, 132] for c in sizes)
    schema = report["results"]["schema_wire"]["observations"]["conditions"]
    assert all(c["wires"][0]["prompt_tokens"] is None for c in schema)
    assert all(c["wires"][0]["thinking_tokens"] is None for c in schema)
    for private_value in (sdk_matrix.MARKER, "offline-placeholder", "x" * 60):
        assert private_value not in json.dumps(report)


@pytest.mark.parametrize(
    ("text", "finish", "typed", "syntax", "schema", "control_id", "matches", "failure"),
    [
        ('{"control_id":"c_37"}', "STOP", True, True, True, "c_37", True, None),
        (
            '{"control_id":"c_62"}',
            "STOP",
            True,
            True,
            True,
            "c_62",
            False,
            ("expected-id", "unexpected-control-id"),
        ),
        (
            '{"control_id":',
            "STOP",
            False,
            False,
            None,
            None,
            None,
            ("sdk-typed-output", "agent-output-validation-error"),
        ),
        (
            '{"control_id":37}',
            "STOP",
            False,
            True,
            False,
            None,
            None,
            ("sdk-typed-output", "agent-output-validation-error"),
        ),
        (
            '{"control_id":"c_37"}',
            "MAX_TOKENS",
            None,
            True,
            True,
            "c_37",
            True,
            ("gemini-response", "finish-max-tokens"),
        ),
    ],
    ids=[
        "correct-id",
        "incorrect-id",
        "malformed-json",
        "schema-invalid",
        "pre-validation-rejection",
    ],
)
def test_schema_condition_measurements(
    monkeypatch, text, finish, typed, syntax, schema, control_id, matches, failure
):
    monkeypatch.setattr(httpx.Client, "send", sdk_matrix.deny_http)
    requests = []

    def respond(_index, request):
        requests.append(request)
        return {
            "modelVersion": sdk_matrix.MODEL,
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [
                            {"text": "private-thought", "thought": True},
                            {"text": text, "thoughtSignature": "private-signature"},
                        ],
                    },
                    "finishReason": finish,
                }
            ],
        }

    row = sdk_matrix.schema_condition(sdk_matrix.PROFILE, True, respond)
    expected = {
        "sdk_typed_output_valid": typed,
        "whole_json_syntax_valid": syntax,
        "whole_json_schema_valid": schema,
        "selected_control_id": control_id,
        "expected_id_match": matches,
    }
    assert {key: row[key] for key in expected} == expected, row
    assert row["failure"] == (dict(zip(("stage", "reason"), failure)) if failure else None)
    assert set(row["unavailable"]) == {key for key, value in expected.items() if value is None}
    assert all(row["unavailable"].values())
    (wire,) = row["wires"]
    assert wire["response_format_name"] == "Answer"
    assert wire["tool_names"] == []
    (request,) = requests
    assert request["generationConfig"]["maxOutputTokens"] == 128
    serialized = json.dumps(row)
    assert "private-thought" not in serialized
    assert "private-signature" not in serialized
    assert text not in serialized


def test_schema_wire_keeps_sdk_validity_separate_from_trailing_text():
    report = sdk_matrix.offline_matrix(sdk_matrix.PROFILE, ("schema_wire",))
    result = report["results"]["schema_wire"]
    assert result["status"] == "passed", result
    for row in result["observations"]["conditions"]:
        assert row["sdk_typed_output_valid"] is True
        assert row["whole_json_syntax_valid"] is False
        assert row["whole_json_schema_valid"] is None
        assert row["unavailable"]["whole_json_schema_valid"] == "invalid-json-syntax"
        assert row["selected_control_id"] == "c_37"
        assert row["expected_id_match"] is True
        assert row["wires"][0]["prompt_tokens"] is None


def test_failed_control_is_accounted_for_without_exception_detail(monkeypatch):
    def fail():
        raise ValueError("injected private value")

    monkeypatch.setattr(sdk_matrix, "signature_probe", fail)
    report = sdk_matrix.offline_matrix(sdk_matrix.PROFILE, ("signature",))
    assert report["results"]["signature"]["status"] == "failed"
    assert report["results"]["signature"]["error_type"] == "ValueError"
    assert "injected private value" not in json.dumps(report)


@pytest.mark.parametrize("first_status", [200, 429])
def test_live_probe_budget_pacing_and_pause_without_any_http(monkeypatch, first_status):
    flags, pauses, saved = [], [], []

    def simulated(_profile: Path, enabled: bool):
        flags.append(enabled)
        return {
            "diagnostics": [{"category": "request-started", "request_index": 1}],
            "wires": [
                {
                    "http_status": first_status,
                    "tool_names": [],
                    "response_format_name": "Answer" if enabled else None,
                }
            ],
        }

    monkeypatch.setattr(sdk_matrix, "schema_condition", simulated)
    monkeypatch.setattr(sdk_matrix.time, "sleep", pauses.append)
    report = sdk_matrix.live_contrast(
        sdk_matrix.PROFILE, lambda row: saved.append(len(row["conditions"]))
    )
    assert report["request_ceiling"] == 2
    if first_status == 429:
        assert flags == [False] and pauses == [] and saved == [0, 1]
        assert report["stopped"] == "provider-or-accounting-failure"
    else:
        assert flags == [False, True] and pauses == [16] and saved == [0, 1, 2]
