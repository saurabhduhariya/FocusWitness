"""Immutable static build snapshot inventory and byte capture."""

from __future__ import annotations

import errno
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from focuswitness.config import (
    DEFAULT_CAPS,
    RuntimeCaps,
    _resolve_local_build_dir,
    _resolve_url_build_dir,
    resolve_build_ref,
)
from focuswitness.contracts import (
    BuildManifest,
    BuildRef,
    IntakeBuildInput,
    sha256_bytes,
)
from focuswitness.errors import (
    IntegrityError,
    PolicyViolationError,
)

_CHECKOUT_SENTINEL_FILES = frozenset({"pyproject.toml", "uv.lock", ".git", "setup.cfg", "setup.py"})


@dataclass(frozen=True, slots=True)
class SnapshotAsset:
    """Immutable prevalidated static asset byte payload."""

    path: str
    mime: str
    size: int
    sha256: str
    data: bytes


@dataclass(frozen=True, slots=True)
class BuildSnapshot:
    """Immutable in-memory snapshot of a prevalidated static build."""

    build_ref: BuildRef
    manifest: BuildManifest
    assets: Mapping[str, SnapshotAsset]
    total_bytes: int
    source_root: Path | None = None

    def get_asset(self, rel_path: str) -> SnapshotAsset | None:
        """Return prevalidated SnapshotAsset for an exact relative path, or None."""
        return self.assets.get(rel_path)

    def verify_integrity(self) -> None:
        """Verify stored asset bytes still match manifest sizes and SHA-256 digests."""
        if (
            len(self.assets) != len(self.manifest.assets)
            or self.build_ref.asset_count != len(self.manifest.assets)
            or self.build_ref.entry != self.manifest.entry
            or self.build_ref.tree_hash != self.manifest.tree_hash
            or self.total_bytes != sum(entry.size for entry in self.manifest.assets)
        ):
            raise IntegrityError(
                "Snapshot metadata disagrees with its manifest",
                stage="intake",
                code="integrity-error",
            )
        for entry in self.manifest.assets:
            asset = self.assets.get(entry.path)
            if asset is None:
                raise IntegrityError(
                    f"Snapshot missing manifest asset: {entry.path}",
                    stage="intake",
                    code="integrity-error",
                )
            if (
                asset.path != entry.path
                or asset.mime != entry.mime
                or type(asset.data) is not bytes
                or asset.size != len(asset.data)
                or asset.size != entry.size
            ):
                raise IntegrityError(
                    f"Snapshot asset metadata or byte length mismatch for {entry.path}",
                    stage="intake",
                    code="integrity-error",
                )
            if sha256_bytes(asset.data) != entry.sha256 or asset.sha256 != entry.sha256:
                raise IntegrityError(
                    f"Snapshot SHA-256 mismatch for {entry.path}",
                    stage="intake",
                    code="integrity-error",
                )


def _assert_not_checkout_root(build_dir: Path, project_root: Path) -> None:
    if build_dir.resolve(strict=True) == project_root.resolve(strict=True):
        raise PolicyViolationError(
            "Refusing to snapshot or serve entire project_root checkout",
            stage="intake",
            code="scope-denied",
        )
    for sentinel in _CHECKOUT_SENTINEL_FILES:
        if (build_dir / sentinel).exists():
            raise PolicyViolationError(
                f"Refusing directory containing repository sentinel '{sentinel}'",
                stage="intake",
                code="scope-denied",
            )


def _read_asset_nofollow(build_dir: Path, rel_path: str, *, max_bytes: int) -> bytes:
    """Open and read a relative regular file inside build_dir without following symlinks."""
    parts = rel_path.split("/")
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    # An asset can be replaced between inventory and open. A FIFO must fail the
    # regular-file check rather than blocking the snapshot reader at open().
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

    try:
        cur_fd = os.open(build_dir, dir_flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise PolicyViolationError(
                "Build root cannot be a symlink",
                stage="intake",
                code="scope-denied",
            ) from exc
        raise IntegrityError("Unable to open build directory", stage="intake") from exc

    try:
        for segment in parts[:-1]:
            if segment in ("", ".", "..") or segment.startswith("."):
                raise PolicyViolationError(
                    f"Disallowed segment in asset path: {rel_path}",
                    stage="intake",
                    code="scope-denied",
                )
            try:
                next_fd = os.open(segment, dir_flags, dir_fd=cur_fd)
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise PolicyViolationError(
                        f"Symlink encountered in asset path: {rel_path}",
                        stage="intake",
                        code="scope-denied",
                    ) from exc
                raise IntegrityError(
                    f"Unable to open asset parent directory: {rel_path}",
                    stage="intake",
                ) from exc
            finally:
                os.close(cur_fd)
            cur_fd = next_fd

        leaf = parts[-1]
        if leaf in ("", ".", "..") or leaf.startswith("."):
            raise PolicyViolationError(
                f"Disallowed asset filename: {rel_path}",
                stage="intake",
                code="scope-denied",
            )
        try:
            file_fd = os.open(leaf, file_flags, dir_fd=cur_fd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise PolicyViolationError(
                    f"Symlink asset not permitted: {rel_path}",
                    stage="intake",
                    code="scope-denied",
                ) from exc
            raise IntegrityError(
                f"Asset disappeared during snapshot: {rel_path}", stage="intake"
            ) from exc
        finally:
            os.close(cur_fd)
            cur_fd = -1

        try:
            st = os.fstat(file_fd)
            if not stat.S_ISREG(st.st_mode):
                raise PolicyViolationError(
                    f"Non-regular file not permitted: {rel_path}",
                    stage="intake",
                    code="scope-denied",
                )
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = os.read(file_fd, 65_536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise PolicyViolationError(
                        f"Asset size exceeded {max_bytes} bytes during snapshot",
                        stage="intake",
                        code="scope-denied",
                    )
                chunks.append(chunk)
            return b"".join(chunks)
        finally:
            os.close(file_fd)
    except Exception:
        if cur_fd >= 0:
            try:
                os.close(cur_fd)
            except OSError:
                pass
        raise


def _check_source_maps_absent(build_dir: Path) -> None:
    for path in build_dir.rglob("*.map"):
        raise PolicyViolationError(
            f"Source maps (.map) are not permitted: {path.name}",
            stage="intake",
            code="scope-denied",
        )


def snapshot(
    build_input: IntakeBuildInput | Path | str,
    *,
    build_id: str = "build-snapshot",
    project_root: Path,
    registered_urls: Mapping[str, Path] | None = None,
    expected_manifest: BuildManifest | None = None,
    expected_tree_hash: str | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> BuildSnapshot:
    """Inventory, hash-verify, and capture immutable bytes of an authorized static build."""
    if isinstance(build_input, Path):
        intake_build = IntakeBuildInput(root=build_input.as_posix(), entry="index.html")
    elif isinstance(build_input, str):
        intake_build = IntakeBuildInput(root=build_input, entry="index.html")
    elif isinstance(build_input, IntakeBuildInput):
        intake_build = build_input
    else:
        raise TypeError("build_input must be IntakeBuildInput, Path, or str")

    if intake_build.root is not None:
        resolved_dir = _resolve_local_build_dir(intake_build.root, project_root)
    else:
        assert intake_build.url is not None
        resolved_dir = _resolve_url_build_dir(intake_build.url, registered_urls)

    _assert_not_checkout_root(resolved_dir, project_root)
    _check_source_maps_absent(resolved_dir)

    build_ref, manifest, build_dir = resolve_build_ref(
        build_id,
        intake_build,
        project_root=project_root,
        registered_urls=registered_urls,
        caps=caps,
    )

    if expected_tree_hash is not None and manifest.tree_hash != expected_tree_hash:
        raise IntegrityError(
            "Build tree_hash does not match expected frozen hash",
            stage="intake",
            code="integrity-error",
        )
    if expected_manifest is not None:
        if (
            expected_manifest.tree_hash != manifest.tree_hash
            or expected_manifest.entry != manifest.entry
            or expected_manifest.assets != manifest.assets
        ):
            raise IntegrityError(
                "Build contents changed relative to expected BuildManifest",
                stage="intake",
                code="integrity-error",
            )

    assets: dict[str, SnapshotAsset] = {}
    total_bytes = 0
    for entry in manifest.assets:
        data = _read_asset_nofollow(build_dir, entry.path, max_bytes=caps.max_build_bytes)
        actual_sha = sha256_bytes(data)
        if len(data) != entry.size or actual_sha != entry.sha256:
            raise IntegrityError(
                f"Build asset changed during snapshot capture: {entry.path}",
                stage="intake",
                code="integrity-error",
            )
        total_bytes += len(data)
        if total_bytes > caps.max_build_bytes:
            raise PolicyViolationError(
                f"Total build size exceeds maximum of {caps.max_build_bytes} bytes",
                stage="intake",
                code="scope-denied",
            )
        assets[entry.path] = SnapshotAsset(
            path=entry.path,
            mime=entry.mime,
            size=len(data),
            sha256=actual_sha,
            data=data,
        )

    snap = BuildSnapshot(
        build_ref=build_ref,
        manifest=manifest,
        assets=MappingProxyType(assets),
        total_bytes=total_bytes,
        source_root=build_dir,
    )
    snap.verify_integrity()
    return snap


snapshot_build = snapshot
