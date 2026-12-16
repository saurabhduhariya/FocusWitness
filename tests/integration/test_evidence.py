"""Step 9.1 sealing, bounded inspection, and recovery checks."""

from __future__ import annotations

import errno
import json
import os
import signal
import stat
import subprocess
import sys

import pytest

from focuswitness import evidence
from focuswitness._storage import list_directory, open_directory
from focuswitness.contracts import (
    BrowserObservation,
    BuildRef,
    CaseSpec,
    ProviderMeta,
    canonical_json_bytes,
    sha256_bytes,
)
from focuswitness.errors import IntegrityError, SecretDetectedError, StateConflictError
from focuswitness.state import CancelInvestigationEvent


def _cancelled(root, **kwargs):
    run = evidence.create_run(root, case_id="synthetic", mode="mock", **kwargs)
    run.apply_transition(0, CancelInvestigationEvent())
    return run


def test_seal_refreshes_a_stale_directory_inventory(tmp_path, monkeypatch):
    run = _cancelled(tmp_path)
    observation = BrowserObservation(
        obs_id="obs_1",
        snapshot_id="snapshot_1",
        stage="initial",
        controls=(),
        active="body",
        inside_dialog=False,
        complete=True,
    )
    run.append_event(
        event_type="exploration.observation", payload=observation.model_dump(mode="json")
    )
    initial = os.listdir(run.run_dir)
    assert "observations.jsonl" not in initial
    real_open, real_listdir = os.open, os.listdir
    inventories = {}
    run_inode = run.run_dir.stat().st_ino

    def open_file(path, flags, mode=0o777, *, dir_fd=None):
        fd = real_open(path, flags, mode, dir_fd=dir_fd)
        inventories.pop(fd, None)
        return fd

    def list_snapshot(fd):
        if isinstance(fd, int) and os.fstat(fd).st_ino == run_inode:
            if fd not in inventories:
                inventories[fd] = real_listdir(fd)
            return inventories[fd]
        return real_listdir(fd)

    with monkeypatch.context() as injected:
        injected.setattr(os, "open", open_file)
        injected.setattr(os, "listdir", list_snapshot)
        evidence.finalize(run)
    bundle = evidence.verify_manifest(run.run_dir)
    assert bundle.files["observations.jsonl"] == canonical_json_bytes(observation) + b"\n"
    assert bundle.result.state.investigation_state == "CANCELLED"


def test_fresh_inventory_stays_bound_to_directory_after_path_replacement(tmp_path):
    original = tmp_path / "original"
    original.mkdir(mode=0o700)
    replacement = tmp_path / "replacement"
    replacement.mkdir(mode=0o700)
    (replacement / "replacement.json").touch(mode=0o600)
    with open_directory(original) as fd:
        assert list_directory(fd) == []
        moved = original.rename(tmp_path / "moved")
        original.symlink_to(replacement, target_is_directory=True)
        (moved / "pinned.json").touch(mode=0o600)
        assert list_directory(fd) == ["pinned.json"]
        with pytest.raises(OSError):
            with open_directory(original):
                pytest.fail("The replacement symlink must be rejected")


def test_sealed_witness_validates_all_bytes_and_freezes_the_writer(sealed_fixture):
    path = sealed_fixture()
    bundle = evidence.verify_manifest(path)
    assert bundle.result.state.verdict == "WITNESSED"
    assert len(bundle.manifest.files) == 12
    assert bundle.result.metrics.provider_requests is None
    assert bundle.result.metrics.prompt_tokens is None
    assert bundle.result.metrics.completion_tokens is None
    assert bundle.result.metrics.candidate_context is not None
    assert bundle.result.absent["observations.jsonl"] == "candidate-only-failure"
    assert {item.path: (item.sha256, item.size) for item in bundle.manifest.files} == {
        name: (sha256_bytes(data), len(data)) for name, data in bundle.files.items()
    }
    assert stat.S_IMODE(path.stat().st_mode) == 0o700
    for entry in path.rglob("*"):
        assert stat.S_IMODE(entry.stat().st_mode) == (0o700 if entry.is_dir() else 0o600)
    with pytest.raises(StateConflictError):
        evidence.restore_run(path).append_event(event_type="after.seal")
    with pytest.raises(TypeError):
        bundle.files["result.json"] = b""


def test_failure_and_missing_metrics_are_explicit_and_summary_is_allowlisted(tmp_path):
    run = _cancelled(tmp_path)
    marker = "PRIVATE_PERSONAL_REPORT"
    path_marker = "/home/person/private-dir"
    url_marker = "https://internal.invalid/booking"
    token_marker = "gsk_" + "SYNTHETIC0123456789"
    run.append_event(
        event_type="diagnostic.fixture",
        payload=evidence.make_safe_payload(
            {
                "report": marker,
                "path": path_marker,
                "url": url_marker,
                "token": token_marker,
            }
        ),
    )
    evidence.finalize(run)
    bundle = evidence.verify_manifest(run.run_dir)
    assert bundle.result.state.investigation_state == "CANCELLED"
    assert bundle.result.absent["generated/test_focus.py"] == "user-cancelled"
    shared = canonical_json_bytes(evidence.public_summary(bundle))
    for forbidden in (marker, path_marker, url_marker, token_marker):
        assert forbidden.encode() not in shared
    assert token_marker.encode() not in b"".join(bundle.files.values())
    assert json.loads(shared)["provider_requests"] is None
    with pytest.raises(StateConflictError):
        _cancelled(tmp_path, run_id=run.run_id)


def test_observed_telemetry_and_unreported_usage_are_distinct(tmp_path):
    run = _cancelled(tmp_path)
    provider = ProviderMeta(
        provider_id="groq",
        model_id="openai/gpt-oss-20b",
        profile_hash="2" * 64,
        live=False,
        usage_source="offline_mock",
    )
    run.append_event(
        event_type="exploration.sdk",
        payload={
            "session_id": "ctx_opaque",
            "requests": 2,
            "provider_meta": provider.model_dump(),
        },
    )
    run.append_event(
        event_type="exploration.wire", payload={"prompt_tokens": 17, "completion_tokens": 0}
    )
    run.append_event(event_type="exploration.wire", payload={"prompt_tokens": 19})
    evidence.finalize(run)
    bundle = evidence.verify_manifest(run.run_dir)
    assert bundle.manifest.provider == provider
    stats = bundle.result.metrics
    assert stats.session_id == "ctx_opaque"
    assert (stats.provider_requests, stats.prompt_tokens, stats.completion_tokens) == (2, 36, None)
    assert stats.model_hash and stats.tool_entries == 0


def test_credential_shaped_case_is_rejected_before_persistence(tmp_path):
    run = _cancelled(tmp_path)
    case = CaseSpec(
        case_id="synthetic",
        report="gsk_" + "SYNTHETIC0123456789",
        candidate=BuildRef(id="synthetic", tree_hash="2" * 64, entry="index.html", asset_count=1),
    )
    with pytest.raises(SecretDetectedError):
        evidence.finalize(run, case=case)
    assert not (run.run_dir / "case.json").exists()
    assert not (run.run_dir / "manifest.json").exists()


def test_restore_does_not_repair_a_sealed_log(tmp_path):
    run = _cancelled(tmp_path)
    evidence.finalize(run)
    with run.events_path.open("ab") as file:
        file.write(b'{"partial":')
    before = run.events_path.read_bytes()
    with pytest.raises(IntegrityError, match="unterminated"):
        evidence.restore_run(run.run_dir)
    assert run.events_path.read_bytes() == before


@pytest.mark.parametrize(
    "fault",
    [
        "bytes",
        "extra",
        "duplicate-path",
        "duplicate-key",
        "path",
        "format",
        "truncated",
        "symlink",
        "symlink-ancestor",
        "fifo",
        "partial-log",
        "size",
    ],
)
def test_rejects_corrupt_bundle(tmp_path, fault):
    run = _cancelled(tmp_path / "runs")
    evidence.finalize(run)
    path = run.run_dir
    manifest = path / "manifest.json"
    result = path / "result.json"
    if fault == "bytes":
        result.write_bytes(result.read_bytes().replace(b"CANCELLED", b"CORRUPTED", 1))
    elif fault == "extra":
        (path / "sdk.db").write_bytes(b"private")
    elif fault == "truncated":
        manifest.write_bytes(manifest.read_bytes()[:100])
    elif fault == "symlink":
        other = tmp_path / "same-bytes"
        other.write_bytes(result.read_bytes())
        result.unlink()
        result.symlink_to(other)
    elif fault == "symlink-ancestor":
        alias = tmp_path / "alias"
        alias.symlink_to(path.parent, target_is_directory=True)
        path = alias / path.name
    elif fault == "fifo":
        result.unlink()
        os.mkfifo(result)
    elif fault == "partial-log":
        with (path / "events.jsonl").open("ab") as stream:
            stream.write(b'{"seq":')
    elif fault == "size":
        with result.open("ab") as stream:
            stream.truncate(evidence.MAX_BUNDLE_BYTES + 1)
    elif fault == "duplicate-key":
        manifest.write_bytes(b'{"schema_version":1,' + manifest.read_bytes()[1:])
    else:
        content = json.loads(manifest.read_bytes())
        if fault == "duplicate-path":
            content["files"].append(content["files"][0])
        elif fault == "path":
            content["files"][0]["path"] = "../outside"
        else:
            content["schema_version"] = 99
        manifest.write_bytes(canonical_json_bytes(content))
    with pytest.raises(IntegrityError, match="corrupt or incomplete|is incomplete"):
        evidence.verify_manifest(path)


def test_enospc_preserves_partial_and_supports_new_linked_run(tmp_path, monkeypatch):
    run = _cancelled(tmp_path)
    original = evidence.write_private

    def full(fd, name, data):
        if name == "manifest.json":
            raise OSError(errno.ENOSPC, "Injected write failure")
        original(fd, name, data)

    monkeypatch.setattr(evidence, "write_private", full)
    with pytest.raises(IntegrityError, match="seal"):
        evidence.finalize(run)
    assert (run.run_dir / "result.json").exists()
    with pytest.raises(IntegrityError, match="incomplete"):
        evidence.verify_manifest(run.run_dir)
    with pytest.raises(IntegrityError, match="seal"):
        evidence.finalize(run)
    monkeypatch.setattr(evidence, "write_private", original)
    retry = _cancelled(tmp_path, parent_run=run.run_id)
    assert evidence.finalize(retry).parent == run.run_id


def test_sigkill_after_result_keeps_manifest_unpublished(tmp_path):
    run = _cancelled(tmp_path)
    script = """
import os, signal, sys
from pathlib import Path
from focuswitness import evidence
real = evidence.write_private
def interrupted(fd, name, data):
    real(fd, name, data)
    if name == 'result.json':
        os.kill(os.getpid(), signal.SIGKILL)
evidence.write_private = interrupted
evidence.finalize(evidence.restore_run(Path(sys.argv[1])))
"""
    child = subprocess.run(
        [sys.executable, "-I", "-c", script, str(run.run_dir)],
        check=False,
        timeout=15,
    )
    assert child.returncode == -signal.SIGKILL
    assert (run.run_dir / "result.json").exists()
    assert not (run.run_dir / "manifest.json").exists()
    with pytest.raises(IntegrityError, match="incomplete"):
        evidence.verify_manifest(run.run_dir)
