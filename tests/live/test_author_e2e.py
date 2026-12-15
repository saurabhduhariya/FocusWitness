"""Opt-in, bounded Phase 10 authoring through the installed CLI and actual Groq."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from focuswitness.contracts import canonical_json_bytes
from focuswitness.evidence import verify_manifest
from scripts.check_groq_runtime import load_key

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.live_model
@pytest.mark.browser
@pytest.mark.e2e
@pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE10_LIVE") != "1", reason="explicit live opt-in"
)
def test_live_author_with_denied_publication(tmp_path):
    key = load_key(None) or (load_key(ROOT / ".env") if (ROOT / ".env").is_file() else "")
    if not key:
        pytest.fail("The authorized Groq credential is not configured")
    runs = tmp_path / "runs"
    destination = tmp_path / "test_booking.py"
    cmd = [
        str(Path(sys.executable).parent / "focuswitness"),
        "--run-root",
        str(runs),
        "author",
        "examples/booking.json",
        "--profile",
        "examples/groq.json",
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
        env=os.environ | {"GROQ_API_KEY": key},
    )
    (manifest,) = runs.glob("*/manifest.json")
    bundle = verify_manifest(manifest.parent)
    wire = [event.payload for event in bundle.events if event.event_type == "exploration.wire"]
    tool_names = [
        event.payload["name"] for event in bundle.events if event.event_type == "tool.entered"
    ]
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
                    "model",
                    "http_status",
                    "rate_limit",
                    "provider_error",
                    "prompt_tokens",
                    "completion_tokens",
                )
            }
            for item in wire
        ],
        "tool_entries": tool_names,
        "destination_exists": destination.exists(),
        "test_hash": bundle.result.state.eligible_artifact_hash,
        "detached_exit_codes": [item["process_rc"] for item in checks],
    }
    evidence = os.environ.get("FOCUSWITNESS_PHASE10_EVIDENCE_DIR")
    if evidence:
        Path(evidence, "step-10.1-live.json").write_bytes(canonical_json_bytes(data))
    assert bundle.manifest.mode == "live" and 1 <= len(wire) <= 8
    assert bundle.result.state.verdict == "WITNESSED", data
    assert any(item["http_status"] == 200 for item in wire)
    assert {"describe_controls", "try_path"} <= set(tool_names)
    assert data["detached_exit_codes"] == [1, 1, 1, 0, 0, 0]
    assert process.returncode == 6 and "SKIPPED (user-denied)" in process.stdout
    assert not destination.exists()
