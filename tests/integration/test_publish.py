"""Step 9.2 approval, no-clobber publication and crash recovery."""

from __future__ import annotations

import errno
import json
import os
import signal
import stat
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from focuswitness import publish
from focuswitness.config import DEFAULT_CAPS
from focuswitness.contracts import sha256_bytes
from focuswitness.errors import ContractValidationError, IntegrityError, PolicyViolationError
from focuswitness.evidence import verify_manifest

NAME = "test_focus.py"


@pytest.fixture
def destination(tmp_path):
    path = tmp_path / "project"
    path.mkdir()
    return path


def _yes(_):
    return "yes"


def _journal(run_dir, receipt):
    return run_dir.parent / "exports" / receipt.transaction


def _raise(error):
    raise error


@pytest.mark.parametrize("paired", [True, False])
def test_review_shows_hash_path_and_status_and_publishes_exact_bytes(
    sealed_fixture, destination, paired
):
    run_dir = sealed_fixture(paired=paired)
    bundle = verify_manifest(run_dir)
    source = bundle.files["generated/test_focus.py"]
    preview = []

    def approve(prompt):
        preview.append(prompt)
        assert list(destination.iterdir()) == []
        return "yes"

    receipt = publish.approve_and_write(run_dir, destination, NAME, confirm=approve)
    assert receipt.status == "written"
    assert receipt.artifact_hash == sha256_bytes(source)
    assert len(preview) == 1
    text = preview[0]
    assert ("Verified witness" if paired else "Provisional candidate-only mismatch") in text
    assert run_dir.name in text and receipt.artifact_hash in text
    assert str(destination / NAME) in text and "Focus expected" in text and "Focus observed" in text
    assert (destination / NAME).read_bytes() == source
    assert stat.S_IMODE((destination / NAME).stat().st_mode) == 0o600
    journal = _journal(run_dir, receipt)
    assert stat.S_IMODE(journal.stat().st_mode) == 0o700
    assert {item.name for item in journal.iterdir()} == {
        "request.json",
        "approval.json",
        "staged.json",
        "receipt.json",
    }
    assert all(stat.S_IMODE(file.stat().st_mode) == 0o600 for file in journal.iterdir())
    assert publish.recover(run_dir, receipt.transaction) == receipt
    assert verify_manifest(run_dir).manifest == bundle.manifest


@pytest.mark.parametrize(
    ("confirm", "decision"),
    [
        (lambda _: "no", "denied"),
        (lambda _: "y", "denied"),
        (lambda _: _raise(EOFError()), "cancelled"),
        (lambda _: _raise(KeyboardInterrupt()), "cancelled"),
    ],
)
def test_denial_eof_and_interrupt_create_no_destination_entry(
    sealed_fixture,
    destination,
    confirm,
    decision,
):
    run_dir = sealed_fixture()
    receipt = publish.approve_and_write(run_dir, destination, NAME, confirm=confirm)
    assert (receipt.status, receipt.decision) == ("skipped", decision)
    assert list(destination.iterdir()) == []
    journal = _journal(run_dir, receipt)
    assert not (journal / "staged.json").exists()
    assert publish.recover(run_dir, receipt.transaction) == receipt


@pytest.mark.parametrize(
    "basename", ["../escape.py", "/tmp/out.py", ".hidden.py", "a/b.py", "ok.py\n", "run.sh"]
)
def test_rejects_unsafe_basename_before_review(sealed_fixture, destination, basename):
    run_dir = sealed_fixture()
    with pytest.raises(ContractValidationError):
        publish.approve_and_write(
            run_dir, destination, basename, confirm=lambda _: pytest.fail("asked")
        )
    assert list(destination.iterdir()) == []


def test_rejects_nonexistent_directory_symlink_ancestors_and_evidence_directory(
    sealed_fixture,
    destination,
    tmp_path,
):
    run_dir = sealed_fixture()
    sub = destination / "tests"
    sub.mkdir()
    alias = tmp_path / "link"
    alias.symlink_to(destination, target_is_directory=True)
    for path in (alias / "tests", destination / "missing", sub / "..", run_dir / "generated"):
        with pytest.raises((ContractValidationError, IntegrityError, PolicyViolationError)):
            publish.approve_and_write(run_dir, path, NAME, confirm=lambda _: pytest.fail("asked"))
    assert list(sub.iterdir()) == []


def test_rejects_hash_consistent_unknown_code_before_review(sealed_fixture, destination):
    run_dir = sealed_fixture(source_override=b"print('unsafe fixture bytes')\n")
    assert verify_manifest(run_dir).result.state.eligible_artifact_hash is not None
    with pytest.raises(IntegrityError, match="trusted compiler"):
        publish.approve_and_write(
            run_dir, destination, NAME, confirm=lambda _: pytest.fail("asked")
        )
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize("change", ["expiry", "bundle", "parent", "staged-parent"])
def test_expired_or_changed_approval_never_writes(
    sealed_fixture, destination, tmp_path, monkeypatch, change
):
    run_dir = sealed_fixture()
    moved = tmp_path / "moved"
    clock = iter([10.0, 12.0])

    def swap():
        destination.rename(moved)
        destination.mkdir()

    def confirm(_):
        if change == "expiry":
            monkeypatch.setattr(publish, "time", SimpleNamespace(monotonic=lambda: next(clock)))
        if change == "bundle":
            (run_dir / "manifest.json").write_bytes(b"{}")
        if change == "parent":
            swap()
        return "yes"

    if change == "expiry":
        monkeypatch.setattr(publish, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    if change == "staged-parent":
        write = publish.write_private

        def write_then_swap(fd, name, data):
            write(fd, name, data)
            if name == "staged.json":
                swap()

        monkeypatch.setattr(publish, "write_private", write_then_swap)
    receipt = publish.approve_and_write(
        run_dir,
        destination,
        NAME,
        confirm=confirm,
        caps=DEFAULT_CAPS.tighten(approval_ttl_seconds=1),
    )
    assert receipt.status == "error"
    assert (
        receipt.reason
        == {
            "expiry": "expired-approval",
            "bundle": "integrity-error",
            "parent": "path-conflict",
            "staged-parent": "path-conflict",
        }[change]
    )
    assert list(destination.iterdir()) == []
    if moved.exists():
        assert list(moved.iterdir()) == []


@pytest.mark.parametrize("existing", ["identical", "different", "symlink", "fifo"])
def test_existing_entries_are_never_replaced(sealed_fixture, destination, tmp_path, existing):
    run_dir = sealed_fixture()
    source = verify_manifest(run_dir).files["generated/test_focus.py"]
    target = destination / NAME
    outside = tmp_path / "protected"
    if existing == "symlink":
        outside.write_bytes(source)
        target.symlink_to(outside)
    elif existing == "fifo":
        os.mkfifo(target)
    else:
        target.write_bytes(source if existing == "identical" else b"prior developer test")
    before = target.lstat()
    receipt = publish.approve_and_write(run_dir, destination, NAME, confirm=_yes)
    assert receipt.status == ("identical" if existing == "identical" else "error")
    assert target.lstat().st_ino == before.st_ino
    if existing == "different":
        assert target.read_bytes() == b"prior developer test"
    if existing == "symlink":
        assert outside.read_bytes() == source


@pytest.mark.parametrize("different", [True, False])
def test_two_approved_publishers_only_link_once(
    sealed_fixture, destination, different, monkeypatch
):
    run_a = sealed_fixture()
    run_b = sealed_fixture(extra_tab=different)
    source_a = verify_manifest(run_a).files["generated/test_focus.py"]
    source_b = verify_manifest(run_b).files["generated/test_focus.py"]
    assert (source_a != source_b) == different
    rendezvous = threading.Barrier(2)
    original = os.link

    def same_time(source, target, *args, **kwargs):
        if target == NAME:
            rendezvous.wait(timeout=10)
        return original(source, target, *args, **kwargs)

    monkeypatch.setattr(publish.os, "link", same_time)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(publish.approve_and_write, path, destination, NAME, confirm=_yes)
            for path in (run_a, run_b)
        ]
        receipts = [future.result(timeout=15) for future in futures]
    assert {receipt.status for receipt in receipts} == {
        "written",
        "error" if different else "identical",
    }
    winner = next(receipt for receipt in receipts if receipt.status == "written")
    assert sha256_bytes((destination / NAME).read_bytes()) == winner.artifact_hash
    assert sorted(item.name for item in destination.iterdir()) == [NAME]


def test_interrupt_after_link_reconciles_the_actual_destination(
    sealed_fixture, destination, monkeypatch
):
    run_dir = sealed_fixture()
    original = os.link

    def interrupted(source, target, *args, **kwargs):
        original(source, target, *args, **kwargs)
        if target == NAME:
            raise KeyboardInterrupt

    monkeypatch.setattr(publish.os, "link", interrupted)
    receipt = publish.approve_and_write(run_dir, destination, NAME, confirm=_yes)
    assert (receipt.status, receipt.reason) == ("written", "recovered-written")
    assert sha256_bytes((destination / NAME).read_bytes()) == receipt.artifact_hash


def test_symlink_inserted_at_link_time_is_preserved(
    sealed_fixture, destination, tmp_path, monkeypatch
):
    run_dir = sealed_fixture()
    target = destination / NAME
    outside = tmp_path / "protected"
    outside.write_bytes(b"developer bytes")
    original = os.link

    def swap(source, name, *args, **kwargs):
        if name == NAME:
            target.symlink_to(outside)
        original(source, name, *args, **kwargs)

    monkeypatch.setattr(publish.os, "link", swap)
    receipt = publish.approve_and_write(run_dir, destination, NAME, confirm=_yes)
    assert (receipt.status, receipt.reason) == ("error", "path-conflict")
    assert target.is_symlink() and outside.read_bytes() == b"developer bytes"


def test_unsupported_link_preserves_project_and_records_error(
    sealed_fixture, destination, monkeypatch
):
    run_dir = sealed_fixture()
    original = os.link

    def unsupported(source, target, *args, **kwargs):
        if target == NAME:
            raise OSError(errno.EOPNOTSUPP, "Injected no hard link support")
        return original(source, target, *args, **kwargs)

    monkeypatch.setattr(publish.os, "link", unsupported)
    result = publish.approve_and_write(run_dir, destination, NAME, confirm=_yes)
    assert (result.status, result.reason) == ("error", "publish-io-error")
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize("when", ["before", "after", "changed"])
def test_crash_recovery_never_replays_an_approval(sealed_fixture, destination, when):
    run_dir = sealed_fixture()
    script = """
import os, signal, sys
from pathlib import Path
from focuswitness import publish
original = os.link
def kill(source, target, *args, **kwargs):
    if target == 'test_focus.py' and sys.argv[3] == 'before':
        os.kill(os.getpid(), signal.SIGKILL)
    original(source, target, *args, **kwargs)
    if target == 'test_focus.py':
        os.kill(os.getpid(), signal.SIGKILL)
publish.os.link = kill
publish.approve_and_write(Path(sys.argv[1]), Path(sys.argv[2]), 'test_focus.py', confirm=lambda _: 'yes')
"""
    subprocess_result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(run_dir), str(destination), when],
        check=False,
        timeout=15,
    )
    assert subprocess_result.returncode == -signal.SIGKILL
    (journal,) = (run_dir.parent / "exports").iterdir()
    assert (journal / "approval.json").exists() and not (journal / "receipt.json").exists()
    target = destination / NAME
    if when == "changed":
        target.write_bytes(b"later developer bytes")
    recovered = publish.recover(run_dir, journal.name)
    assert publish.recover(run_dir, journal.name) == recovered
    assert (recovered.status, recovered.reason) == {
        "before": ("error", "output-missing"),
        "after": ("written", "recovered-written"),
        "changed": ("error", "path-conflict"),
    }[when]
    if when == "before":
        assert list(destination.iterdir()) == []
        renewed = publish.approve_and_write(run_dir, destination, NAME, confirm=_yes)
        assert renewed.status == "written" and renewed.transaction != recovered.transaction
    elif when == "after":
        assert list(destination.iterdir()) == [target]
        assert sha256_bytes(target.read_bytes()) == recovered.artifact_hash
    else:
        assert target.read_bytes() == b"later developer bytes"


def test_recovery_rejects_mismatched_destination_binding(sealed_fixture, destination):
    run_dir = sealed_fixture()
    receipt = publish.approve_and_write(run_dir, destination, NAME, confirm=lambda _: "no")
    approval = _journal(run_dir, receipt) / "approval.json"
    data = json.loads(approval.read_bytes())
    data["destination_id"] = "9" * 64
    from focuswitness.contracts import canonical_json_bytes

    approval.write_bytes(canonical_json_bytes(data))
    with pytest.raises(IntegrityError, match="journal"):
        publish.recover(run_dir, receipt.transaction)
    assert list(destination.iterdir()) == []
