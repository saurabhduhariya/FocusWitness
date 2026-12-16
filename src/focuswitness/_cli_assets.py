"""Reviewed fixture resources and short-lived local CLI registrations."""

from __future__ import annotations

import io
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from focuswitness._storage import open_directory, read_regular, write_private
from focuswitness.contracts import IntakeBuildInput, canonical_json_bytes, parse_strict_json
from focuswitness.errors import ContractValidationError, IntegrityError, PolicyViolationError
from focuswitness.evidence import MAX_BUNDLE_BYTES
from focuswitness.fixtures import BuildSnapshot, snapshot

DEV = ("dev/candidate", "dev/reference")
SHUFFLED = ("controls/reordered-rows-candidate", "controls/reordered-rows-reference")
FIXTURE_SETS = {"dev": DEV, "controls": (DEV[0], "controls/never-open")}
FIXTURE_HASHES = {
    DEV[0]: "65a21a060d04b73694ced3fa3d5bc592c1596a1aca49e47238cce4611354c5f0",
    DEV[1]: "6fdc2ff8bea7dbf507f1c413054a64c59e237d5a434c275684cdab6b8029eb0e",
    "controls/never-open": "49c39c051d51eebd38378067c6031851508200f77297f1c536b1009b71a48654",
    SHUFFLED[0]: "d00c2ef44bbf4f6c2b1789fed7e78a50bdb2302987349d2b7060de72532296b8",
    SHUFFLED[1]: "b882df6532e05cfcd594ff8c624914232c192625492574739ee1f0632c6b223d",
}
_REGISTRY = "fixture-servers"
_EXAMPLE = "examples/recorded-run"
_CHECKOUT = Path(__file__).resolve().parents[2]
PACKAGED_RECORDING = _CHECKOUT / _EXAMPLE


def _archive() -> ZipFile:
    return ZipFile(
        io.BytesIO(files("focuswitness").joinpath("resources/cli-assets.zip").read_bytes())
    )


def packaged_profile(provider: str) -> bytes:
    if provider not in ("gemini", "groq"):
        raise ContractValidationError("Unknown bundled provider", stage="intake")
    with _archive() as assets:
        return assets.read(f"examples/{provider}.json")


def packaged_fixture(name: str, build_id: str) -> BuildSnapshot:
    if name not in FIXTURE_HASHES:
        raise ContractValidationError("Unknown bundled fixture", stage="intake")
    with TemporaryDirectory(prefix="focuswitness-fixture-") as temporary, _archive() as archive:
        root = Path(temporary)
        prefix = f"fixtures/{name}/"
        members = [info for info in archive.infolist() if info.filename.startswith(prefix)]
        if not members or sum(info.file_size for info in members) > MAX_BUNDLE_BYTES:
            raise IntegrityError("Bundled fixture is missing or too large", stage="intake")
        build = root / "static"
        build.mkdir(mode=0o700)
        for info in members:
            basename = info.filename.removeprefix(prefix)
            if not basename or "/" in basename or basename.startswith("."):
                raise IntegrityError("Invalid bundled fixture member", stage="intake")
            (build / basename).write_bytes(archive.read(info))
        return snapshot(
            build,
            build_id=build_id,
            project_root=root,
            expected_tree_hash=FIXTURE_HASHES[name],
        )


def fixture_name(tree_hash: str) -> str | None:
    return next((name for name, digest in FIXTURE_HASHES.items() if digest == tree_hash), None)


def _process_start(pid: int) -> str:
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return fields[19]


@contextmanager
def fixture_registration(run_root: Path, entries: dict[str, str]) -> Iterator[None]:
    run_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open_directory(run_root) as root:
        try:
            os.mkdir(_REGISTRY, mode=0o700, dir_fd=root)
        except FileExistsError:
            pass
        with open_directory(Path(_REGISTRY), relative_to=root) as registry:
            pid = os.getpid()
            name = f"{pid}.json"
            write_private(
                registry,
                name,
                canonical_json_bytes(
                    {
                        "schema_version": 1,
                        "pid": pid,
                        "start": _process_start(pid),
                        "entries": entries,
                    }
                ),
            )
            try:
                yield
            finally:
                os.unlink(name, dir_fd=registry)


def _resolve_fixture_url(url: str, run_root: Path) -> str:
    with_path = run_root / _REGISTRY
    try:
        with open_directory(with_path) as directory:
            names = os.listdir(directory)
            if len(names) > 128:
                raise PolicyViolationError("Fixture registry exceeds its limit", stage="intake")
            for name in names:
                try:
                    record = parse_strict_json(read_regular(directory, name, 8192, private=True))
                    pid = record["pid"]
                    entry = record["entries"].get(url)
                    if (
                        type(pid) is int
                        and pid > 0
                        and name == f"{pid}.json"
                        and record["schema_version"] == 1
                        and entry in FIXTURE_HASHES
                        and Path(f"/proc/{pid}").stat().st_uid == os.getuid()
                        and record["start"] == _process_start(pid)
                    ):
                        return entry
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    AttributeError,
                    KeyError,
                    ContractValidationError,
                ):
                    continue
    except FileNotFoundError:
        pass
    raise PolicyViolationError(
        "Use a registered fixture URL or authorize a local static directory",
        stage="intake",
    )


def intake_snapshot(
    spec: IntakeBuildInput, build_id: str, *, project_root: Path, run_root: Path
) -> BuildSnapshot:
    if spec.url is not None:
        name = _resolve_fixture_url(spec.url, run_root)
    elif spec.root is not None and spec.root.startswith("fixture:"):
        name = spec.root.removeprefix("fixture:")
    else:
        return snapshot(spec, build_id=build_id, project_root=project_root)
    result = packaged_fixture(name, build_id)
    if result.build_ref.entry != spec.entry:
        raise ContractValidationError("Bundled fixture entry does not match", stage="intake")
    return result


@contextmanager
def recorded_path(path: Path, *, persist_at: Path | None = None) -> Iterator[Path]:
    """Materialize only the shipped example archive. Normal paths remain plain directories."""
    if path.absolute() != PACKAGED_RECORDING and not (
        path.name == "recorded-run" and not path.exists()
    ):
        yield path
        return
    with _archive() as assets:
        data = assets.read(f"{_EXAMPLE}/step-9.1-witness.zip")
    with (
        TemporaryDirectory(prefix="focuswitness-recorded-") as temporary,
        ZipFile(io.BytesIO(data)) as example,
    ):
        root = Path(temporary)
        names = set()
        bundle_ids = set()
        size = 0
        for item in example.infolist():
            components = item.filename.split("/")
            size += item.file_size
            if (
                size > MAX_BUNDLE_BYTES
                or len(names) >= 129
                or item.filename in names
                or not 2 <= len(components) <= 3
                or any(
                    not component or component.startswith(".") or "\\" in component
                    for component in components
                )
            ):
                raise IntegrityError("Invalid packaged run archive", stage="evidence")
            target = root.joinpath(*components)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            target.write_bytes(example.read(item))
            target.chmod(0o600)
            names.add(item.filename)
            bundle_ids.add(components[0])
        if len(bundle_ids) != 1:
            raise IntegrityError("Expected one packaged recorded run", stage="evidence")
        extracted = root / bundle_ids.pop()
        if persist_at is None:
            yield extracted
            return
        from focuswitness.evidence import verify_manifest

        original = verify_manifest(extracted)
        persist_at.mkdir(mode=0o700, parents=True, exist_ok=True)
        saved = persist_at / original.manifest.run_id
        try:
            shutil.copytree(extracted, saved)
        except FileExistsError:
            pass
        if verify_manifest(saved).manifest != original.manifest:
            raise IntegrityError(
                "Existing recorded example differs from the package", stage="evidence"
            )
        yield saved
