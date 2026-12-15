"""Human-approved, no-replace publication of a sealed run's exact test bytes."""

from __future__ import annotations

import errno
import fcntl
import json
import os
import stat
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from focuswitness._storage import identity, open_directory, read_regular, write_private
from focuswitness.config import DEFAULT_CAPS, RuntimeCaps
from focuswitness.contracts import (
    ActionPlan,
    Approval,
    CanonicalModel,
    ConfirmedIntent,
    ExportResult,
    ExportStatus,
    NonNegInt,
    SafePyBasename,
    Sha256Hex,
    Slug,
    UtcTimestamp,
    Uuid4Str,
    VerificationResult,
    canonical_json_bytes,
    parse_utc_timestamp,
    sha256_bytes,
    sha256_canonical,
    validate_approval_binding,
    validate_model_json,
)
from focuswitness.errors import (
    SCHEMA_VERSION,
    ContractValidationError,
    FocusWitnessError,
    IntegrityError,
    PolicyViolationError,
    StateConflictError,
    StrictSchemaVersion,
)
from focuswitness.evidence import MAX_BUNDLE_BYTES, VerifiedBundle, verify_manifest
from focuswitness.export import render
from focuswitness.replay import ValidatedReplay
from focuswitness.state import EXPORT_ELIGIBLE_VERDICTS, utc_now_rfc3339

_SOURCE = "generated/test_focus.py"
_TRANSACTIONS = "exports"
_BASENAME = TypeAdapter(SafePyBasename)
_TRANSACTION = TypeAdapter(Uuid4Str)


class _Request(CanonicalModel):
    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    transaction: Uuid4Str
    run_id: Uuid4Str
    manifest_hash: Sha256Hex
    artifact_hash: Sha256Hex
    directory: str
    device: NonNegInt
    inode: NonNegInt
    basename: SafePyBasename

    @property
    def destination_id(self) -> Sha256Hex:
        return sha256_canonical([self.directory, self.device, self.inode])


class _StagedFile(CanonicalModel):
    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    device: NonNegInt
    inode: NonNegInt
    checked_at: UtcTimestamp


def _load_record(directory: int, name: str, model):
    try:
        raw = read_regular(directory, name, 65_536, private=True)
    except FileNotFoundError:
        return None
    checked = validate_model_json(model, raw)
    if canonical_json_bytes(checked) != raw:
        raise IntegrityError("Invalid publication journal record", stage="publish")
    return checked


@contextmanager
def _transaction(run_dir: Path, number: Uuid4Str, *, create: bool) -> Iterator[int]:
    with open_directory(run_dir.parent) as parent:
        if create:
            try:
                os.mkdir(_TRANSACTIONS, mode=0o700, dir_fd=parent)
                os.fsync(parent)
            except FileExistsError:
                pass
        with open_directory(Path(_TRANSACTIONS), relative_to=parent) as root:
            if stat.S_IMODE(os.fstat(root).st_mode) != 0o700:
                raise IntegrityError("Export journal directory must be private", stage="publish")
            if create:
                os.mkdir(number, mode=0o700, dir_fd=root)
                os.fsync(root)
            with open_directory(Path(number), relative_to=root) as transaction:
                if stat.S_IMODE(os.fstat(transaction).st_mode) != 0o700:
                    raise IntegrityError("Export transaction must be private", stage="publish")
                try:
                    fcntl.flock(transaction, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise StateConflictError(
                        "Export transaction is active", stage="publish"
                    ) from exc
                yield transaction


def _trusted_bytes(bundle: VerifiedBundle) -> bytes:
    state = bundle.result.state
    if state.verdict not in EXPORT_ELIGIBLE_VERDICTS:
        raise PolicyViolationError("Run has no eligible test to publish", stage="publish")
    intent = validate_model_json(ConfirmedIntent, bundle.files["intent.json"])
    plan = validate_model_json(ActionPlan, bundle.files["plan.json"])
    source = bundle.files[_SOURCE]
    if sha256_bytes(source) != state.eligible_artifact_hash or source != render(
        intent, ValidatedReplay(plan, intent)
    ):
        raise IntegrityError("Test differs from the trusted compiler output", stage="publish")
    return source


def _canonical_directory(destination: Path) -> Path:
    if ".." in destination.parts or not str(destination).isprintable():
        raise ContractValidationError("Invalid destination directory", stage="publish")
    absolute = destination.absolute()
    return Path("/", *absolute.parts[1:])


def _preview(bundle: VerifiedBundle, request: _Request) -> str:
    result = validate_model_json(VerificationResult, bundle.files["verification.json"])
    status = (
        "Verified witness"
        if result.verdict == "WITNESSED"
        else "Provisional candidate-only mismatch"
    )
    candidate = result.candidate
    assert candidate is not None
    expected = canonical_json_bytes(candidate.expected).decode("ascii", errors="backslashreplace")
    actual = canonical_json_bytes(candidate.actual).decode("ascii", errors="backslashreplace")
    target = json.dumps(str(Path(request.directory) / request.basename), ensure_ascii=True)
    return (
        f"{status}\nRun {request.run_id}\nFocus expected {expected}\nFocus observed {actual}\n"
        f"Test SHA-256 {request.artifact_hash}\nDestination {target}\n"
        "Type yes to approve this file and destination: "
    )


def _same_directory(request: _Request, directory: int) -> None:
    try:
        with open_directory(Path(request.directory)) as live:
            if (
                identity(os.fstat(live))
                == identity(os.fstat(directory))
                == (request.device, request.inode)
            ):
                return
    except (OSError, ValueError):
        pass
    raise PolicyViolationError(
        "Destination directory changed", stage="publish", code="path-conflict"
    )


def _require_approval(request: _Request, approval: Approval, when: UtcTimestamp) -> None:
    if request.transaction != approval.transaction:
        raise IntegrityError("Approval belongs to a different transaction", stage="publish")
    validate_approval_binding(
        approval,
        run_id=request.run_id,
        artifact_hash=request.artifact_hash,
        basename=request.basename,
        destination_id=request.destination_id,
        now=parse_utc_timestamp(when),
    )


def _existing(request: _Request, directory: int) -> tuple[Sha256Hex, tuple[int, int]] | None:
    try:
        before = os.stat(request.basename, dir_fd=directory, follow_symlinks=False)
        data = read_regular(directory, request.basename, MAX_BUNDLE_BYTES)
        after = os.stat(request.basename, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except ValueError as exc:
        raise PolicyViolationError(
            "Unsafe or changed destination entry", stage="publish", code="path-conflict"
        ) from exc
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise PolicyViolationError(
                "Destination entry is a symlink", stage="publish", code="path-conflict"
            ) from exc
        raise
    if identity(before) != identity(after):
        raise PolicyViolationError(
            "Destination entry changed while checking it", stage="publish", code="path-conflict"
        )
    return sha256_bytes(data), identity(after)


def _attempt(
    request: _Request,
    approval: Approval,
    source: bytes,
    directory: int,
    journal: int,
    deadline: float,
) -> tuple[ExportStatus, Slug]:
    def check_approval() -> UtcTimestamp:
        now = utc_now_rfc3339()
        _require_approval(request, approval, now)
        if time.monotonic() >= deadline:
            raise PolicyViolationError(
                "Export approval expired", stage="publish", code="expired-approval"
            )
        _same_directory(request, directory)
        return now

    check_approval()
    existing = _existing(request, directory)
    if existing:
        check_approval()
        if existing[0] == request.artifact_hash:
            return "identical", "already-identical"
        return "error", "path-conflict"

    # An unnamed Linux inode has no pathname to swap or to leave behind on interruption.
    fd = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        os.fchmod(fd, 0o600)
        stream.write(source)
        stream.flush()
        os.fsync(fd)
        file_device, file_inode = identity(os.fstat(fd))
        staged = _StagedFile(device=file_device, inode=file_inode, checked_at=check_approval())
        write_private(journal, "staged.json", canonical_json_bytes(staged))
        check_approval()
        try:
            os.link(
                f"/proc/self/fd/{fd}",
                request.basename,
                dst_dir_fd=directory,
                follow_symlinks=True,
            )
        except FileExistsError:
            _same_directory(request, directory)
            existing = _existing(request, directory)
            if existing and existing[0] == request.artifact_hash:
                return "identical", "already-identical"
            return "error", "path-conflict"
        os.fsync(directory)
        _same_directory(request, directory)
        if _existing(request, directory) != (request.artifact_hash, (file_device, file_inode)):
            return "error", "path-conflict"
    return "written", "published"


def _inspect_attempt(
    request: _Request,
    approval: Approval,
    directory: int,
    journal: int,
) -> tuple[ExportStatus, Slug]:
    _same_directory(request, directory)
    staged = _load_record(journal, "staged.json", _StagedFile)
    _require_approval(request, approval, staged.checked_at if staged else approval.issued_at)
    observed = _existing(request, directory)
    if observed is None:
        return "error", "output-missing"
    digest, inode = observed
    if digest != request.artifact_hash:
        return "error", "path-conflict"
    os.fsync(directory)
    if staged is not None and inode == (staged.device, staged.inode):
        return "written", "recovered-written"
    return "identical", "recovered-identical"


def _record(
    journal: int,
    request: _Request,
    decision,
    outcome: tuple[ExportStatus, Slug],
) -> ExportResult:
    status, reason = outcome
    receipt = ExportResult(
        transaction=request.transaction,
        run_id=request.run_id,
        artifact_hash=request.artifact_hash,
        basename=request.basename,
        destination_id=request.destination_id,
        decision=decision,
        status=status,
        reason=reason,
        at=utc_now_rfc3339(),
    )
    write_private(journal, "receipt.json", canonical_json_bytes(receipt))
    return receipt


def approve_and_write(
    run_dir: Path,
    destination: Path,
    basename: str,
    *,
    confirm: Callable[[str], str] = input,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> ExportResult:
    """Ask once for exact run, bytes and destination. Write only on a fresh yes."""
    bundle = verify_manifest(run_dir)
    source = _trusted_bytes(bundle)
    try:
        basename = _BASENAME.validate_python(basename, strict=True)
    except ValidationError as exc:
        raise ContractValidationError(
            "Expected a safe single .py filename", stage="publish"
        ) from exc
    destination = _canonical_directory(destination)
    absolute_run = _canonical_directory(run_dir)
    if destination.is_relative_to(absolute_run) or destination.is_relative_to(
        absolute_run.parent / _TRANSACTIONS
    ):
        raise PolicyViolationError(
            "Cannot publish inside sealed evidence or its journal", stage="publish"
        )

    try:
        number = str(uuid.uuid4())
        with (
            open_directory(destination) as directory,
            _transaction(absolute_run, number, create=True) as journal,
        ):
            device, inode = identity(os.fstat(directory))
            request = _Request(
                transaction=number,
                run_id=bundle.manifest.run_id,
                manifest_hash=sha256_canonical(bundle.manifest),
                artifact_hash=sha256_bytes(source),
                directory=str(destination),
                device=device,
                inode=inode,
                basename=basename,
            )
            write_private(journal, "request.json", canonical_json_bytes(request))
            issued_at = utc_now_rfc3339()
            deadline = time.monotonic() + caps.approval_ttl_seconds
            expires_at = parse_utc_timestamp(issued_at) + timedelta(
                seconds=caps.approval_ttl_seconds
            )
            decision = "denied"
            reason = "user-denied"
            try:
                reply = confirm(_preview(bundle, request))
                if isinstance(reply, str) and reply.strip().lower() == "yes":
                    decision, reason = "approved", "approved"
            except (EOFError, KeyboardInterrupt):
                decision, reason = "cancelled", "user-cancelled"
            approval = Approval(
                transaction=request.transaction,
                run_id=request.run_id,
                artifact_hash=request.artifact_hash,
                basename=request.basename,
                destination_id=request.destination_id,
                decision=decision,
                issued_at=issued_at,
                expires_at=expires_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            )
            write_private(journal, "approval.json", canonical_json_bytes(approval))
            if decision != "approved":
                return _record(journal, request, decision, ("skipped", reason))
            try:
                current = verify_manifest(absolute_run)
                if sha256_canonical(current.manifest) != request.manifest_hash:
                    raise IntegrityError("Run evidence changed after review", stage="publish")
                outcome = _attempt(request, approval, source, directory, journal, deadline)
            except KeyboardInterrupt:
                # A signal can arrive after link succeeded but before the receipt was written.
                try:
                    outcome = _inspect_attempt(request, approval, directory, journal)
                except FocusWitnessError as exc:
                    outcome = "error", exc.failure.code
                if outcome == ("error", "output-missing"):
                    return _record(journal, request, "cancelled", ("skipped", "user-cancelled"))
            except FocusWitnessError as exc:
                outcome = "error", exc.failure.code
            except OSError:
                # Preserve the journal when a link exists but its parent could not be synced.
                staged = _load_record(journal, "staged.json", _StagedFile)
                if staged is not None and _existing(request, directory) == (
                    request.artifact_hash,
                    (staged.device, staged.inode),
                ):
                    raise
                outcome = "error", "publish-io-error"
            return _record(journal, request, decision, outcome)
    except (OSError, ValueError) as exc:
        raise IntegrityError("Unable to complete publication transaction", stage="publish") from exc


def recover(run_dir: Path, transaction: Uuid4Str) -> ExportResult:
    """Reconcile a journal after interruption. Never issue a new destination write."""
    try:
        number = _TRANSACTION.validate_python(transaction, strict=True)
        bundle = verify_manifest(run_dir)
        with _transaction(run_dir, number, create=False) as journal:
            request = _load_record(journal, "request.json", _Request)
            if (
                request is None
                or request.transaction != number
                or request.run_id != bundle.manifest.run_id
                or request.manifest_hash != sha256_canonical(bundle.manifest)
                or request.artifact_hash != bundle.result.state.eligible_artifact_hash
            ):
                raise IntegrityError("Journal does not belong to this sealed run", stage="publish")
            approval = _load_record(journal, "approval.json", Approval)
            receipt = _load_record(journal, "receipt.json", ExportResult)
            if approval is not None and (
                approval.transaction != number
                or approval.run_id != request.run_id
                or approval.artifact_hash != request.artifact_hash
                or approval.basename != request.basename
                or approval.destination_id != request.destination_id
            ):
                raise IntegrityError("Approval does not match its journal", stage="publish")
            if receipt is not None:
                if (
                    receipt.transaction != number
                    or receipt.run_id != request.run_id
                    or receipt.artifact_hash != request.artifact_hash
                    or receipt.destination_id != request.destination_id
                    or receipt.basename != request.basename
                    or (
                        receipt.status in ("written", "identical")
                        and (approval is None or approval.decision != "approved")
                    )
                ):
                    raise IntegrityError("Receipt does not match its journal", stage="publish")
                return receipt
            if approval is None or approval.decision != "approved":
                decision = approval.decision if approval is not None else "cancelled"
                return _record(journal, request, decision, ("skipped", "approval-incomplete"))
            try:
                with open_directory(Path(request.directory)) as directory:
                    outcome = _inspect_attempt(request, approval, directory, journal)
            except FocusWitnessError as exc:
                outcome = "error", exc.failure.code
            except (FileNotFoundError, NotADirectoryError):
                outcome = "error", "path-conflict"
            return _record(journal, request, "approved", outcome)
    except (OSError, ValueError) as exc:
        raise IntegrityError("Unable to recover publication journal", stage="publish") from exc
