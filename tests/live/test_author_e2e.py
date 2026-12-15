"""Opt-in, bounded author outcomes through the installed CLI and selected provider."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from focuswitness.config import validate_sdk_profile_file
from focuswitness.contracts import canonical_json_bytes
from focuswitness.evidence import verify_manifest
from scripts.check_groq_runtime import load_key

ROOT = Path(__file__).resolve().parents[2]
pytestmark = [pytest.mark.live_model, pytest.mark.browser, pytest.mark.e2e]


def _author(tmp_path, case):
    default = "gemini" if os.environ.get("FOCUSWITNESS_PHASE11_LIVE") == "1" else "groq"
    profile = Path(
        os.environ.get("FOCUSWITNESS_LIVE_PROFILE", ROOT / f"examples/{default}.json")
    ).resolve()
    summary = validate_sdk_profile_file(profile)
    assert summary.api_key_env is not None
    key = load_key(None, credential_env=summary.api_key_env) or (
        load_key(ROOT / ".env", credential_env=summary.api_key_env)
        if (ROOT / ".env").is_file()
        else ""
    )
    if not key:
        pytest.fail("The selected provider credential is not configured")
    runs = tmp_path / "runs"
    destination = tmp_path / "test_booking.py"
    cmd = [
        str(Path(sys.executable).parent / "focuswitness"),
        "--run-root",
        str(runs),
        "author",
        str(case),
        "--profile",
        str(profile),
        "--max-provider-requests",
        "8",
        "--export-to",
        str(destination),
    ]
    process = subprocess.run(
        cmd,
        cwd=ROOT,
        input="yes\nyes\nno\n",
        capture_output=True,
        text=True,
        check=False,
        timeout=220,
        env=os.environ | {summary.api_key_env: key},
    )
    (manifest,) = runs.glob("*/manifest.json")
    bundle = verify_manifest(manifest.parent)
    wire = [event.payload for event in bundle.events if event.event_type == "exploration.wire"]
    checks = json.loads(bundle.files.get("checks/receipts.json", b'{"trials":[]}'))["trials"]
    data = {
        "schema_version": 1,
        "mode": bundle.manifest.mode,
        "run_id": bundle.manifest.run_id,
        "verdict": bundle.result.state.verdict,
        "reason": bundle.result.state.last_reason,
        "exit_code": process.returncode,
        "provider": bundle.manifest.provider.model_dump(mode="json")
        if bundle.manifest.provider
        else None,
        "wire": [
            {
                name: item.get(name)
                for name in (
                    "request_index",
                    "model",
                    "tool_names",
                    "response_format_name",
                    "http_status",
                    "rate_limit",
                    "retry_after_seconds",
                    "provider_error",
                    "prompt_tokens",
                    "completion_tokens",
                    "total_tokens",
                )
            }
            for item in wire
        ],
        "tool_entries": [
            event.payload["name"] for event in bundle.events if event.event_type == "tool.entered"
        ],
        "tool_returns": [
            event.payload["name"] for event in bundle.events if event.event_type == "tool.returned"
        ],
        "proposal_checks": [
            event.payload
            for event in bundle.events
            if event.event_type == "exploration.proposal-check"
        ],
        "generated_test_exists": "generated/test_focus.py" in bundle.files,
        "destination_exists": destination.exists(),
        "test_hash": bundle.result.state.eligible_artifact_hash,
        "detached_exit_codes": [item["process_rc"] for item in checks],
    }
    assert all(item["model"] == summary.model_id for item in data["wire"])
    return process, data


@pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE10_LIVE") != "1"
    and os.environ.get("FOCUSWITNESS_PHASE11_LIVE") != "1",
    reason="explicit live witness opt-in",
)
def test_live_author_with_denied_publication(tmp_path):
    process, data = _author(tmp_path, ROOT / "examples/booking.json")
    phase11 = os.environ.get("FOCUSWITNESS_PHASE11_EVIDENCE_DIR")
    phase10 = os.environ.get("FOCUSWITNESS_PHASE10_EVIDENCE_DIR")
    if phase11:
        Path(phase11, "step-11.2-live-witness.json").write_bytes(canonical_json_bytes(data))
    elif phase10:
        Path(phase10, "step-10.1-live.json").write_bytes(canonical_json_bytes(data))
    assert data["mode"] == "live" and 1 <= len(data["wire"]) <= 8
    assert data["verdict"] == "WITNESSED", data
    assert any(item["http_status"] == 200 for item in data["wire"])
    assert {"describe_controls", "try_path"} <= set(data["tool_returns"])
    assert data["detached_exit_codes"] == [1, 1, 1, 0, 0, 0]
    assert process.returncode == 6 and "SKIPPED (user-denied)" in process.stdout
    assert not data["destination_exists"]


@pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE11_LIVE") != "1", reason="explicit live abstention opt-in"
)
def test_live_author_abstains_on_ambiguous_opener(tmp_path):
    case = json.loads((ROOT / "examples/booking.json").read_bytes())
    case.pop("reference")
    case["case_id"] = "phase11-ambiguous"
    case["candidate"]["root"] = "fixtures/controls/duplicate-row"
    path = tmp_path / "case.json"
    path.write_bytes(canonical_json_bytes(case))
    process, data = _author(tmp_path, path)
    evidence = os.environ.get("FOCUSWITNESS_PHASE11_EVIDENCE_DIR")
    if evidence:
        Path(evidence, "step-11.2-live-abstention.json").write_bytes(canonical_json_bytes(data))
    assert data["mode"] == "live" and 1 <= len(data["wire"]) <= 8
    assert any(item["http_status"] == 200 for item in data["wire"])
    assert process.returncode == 3 and data["verdict"] == "NEEDS_CLARIFICATION", data
    assert data["reason"] == "ambiguous-subject"
    assert "describe_controls" in data["tool_returns"] and "try_path" not in data["tool_entries"]
    assert data["test_hash"] is None and data["detached_exit_codes"] == []
    assert not data["generated_test_exists"] and not data["destination_exists"]
