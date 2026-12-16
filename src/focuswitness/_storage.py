"""Pinned POSIX directory and bounded regular-file operations."""

from __future__ import annotations

import os
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_REGULAR = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


@contextmanager
def open_directory(path: Path, *, relative_to: int | None = None) -> Iterator[int]:
    """Open each existing component without following any symlink."""
    if ".." in path.parts:
        raise ValueError("Directory path contains traversal")
    if relative_to is None:
        path = path.absolute()
        fd = os.open("/", _DIRECTORY)
        components = path.parts[1:]
    else:
        if path.is_absolute():
            raise ValueError("Expected a relative directory path")
        fd = os.dup(relative_to)
        components = path.parts
    try:
        for component in components:
            child = os.open(component, _DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def list_directory(directory: int) -> list[str]:
    """Enumerate the pinned directory through a fresh open file description."""
    # A dup shares the directory stream. Btrfs can retain its old inventory.
    fresh = os.open(".", _DIRECTORY, dir_fd=directory)
    try:
        if identity(os.fstat(fresh)) != identity(os.fstat(directory)):
            raise ValueError("Directory identity changed during enumeration")
        return os.listdir(fresh)
    finally:
        os.close(fresh)


def read_regular(directory: int, name: str, limit: int, *, private: bool = False) -> bytes:
    """Read a regular file within one directory and check its identity and bounds."""
    entry = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if not stat.S_ISREG(entry.st_mode):
        raise ValueError("Expected a regular file")
    fd = os.open(name, _REGULAR, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        initial = os.fstat(fd)
        if (
            not stat.S_ISREG(initial.st_mode)
            or identity(initial) != identity(entry)
            or initial.st_size > limit
            or (private and stat.S_IMODE(initial.st_mode) != 0o600)
        ):
            raise ValueError("Expected a bounded regular file")
        content = stream.read(limit + 1)
        current = os.fstat(fd)
        entry = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            len(content) != initial.st_size
            or (current.st_size, current.st_mtime_ns, current.st_ctime_ns)
            != (initial.st_size, initial.st_mtime_ns, initial.st_ctime_ns)
            or identity(entry) != identity(initial)
        ):
            raise ValueError("File changed while being read")
    return content


def write_private(directory: int, name: str, content: bytes) -> None:
    """Commit complete bytes to a previously unused name and sync the directory."""
    temporary = f".focuswitness-{uuid.uuid4().hex}.tmp"
    fd = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(fd, 0o600)
            stream.write(content)
            stream.flush()
            os.fsync(fd)
        os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
    finally:
        os.unlink(temporary, dir_fd=directory)
    try:
        os.fsync(directory)
    except OSError:
        # Do not expose a completion marker after an observed directory sync failure.
        with suppress(OSError):
            os.unlink(name, dir_fd=directory)
            os.fsync(directory)
        raise
