"""Bounded inventory of saved runs for the terminal evidence browser."""

from __future__ import annotations

import os
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from threading import Event
from uuid import UUID

from focuswitness._storage import open_directory
from focuswitness.errors import FocusWitnessError
from focuswitness.evidence import verify_manifest
from focuswitness.tui.views import RunView

SCAN_LIMIT = 256
DISPLAY_LIMIT = 6


@dataclass(frozen=True)
class SavedRun:
    path: Path
    integrity: str
    report: str = ""
    mode: str = ""
    verdict: str = ""
    timestamp: str = ""


def discover(root: Path, cancelled: Event) -> tuple[list[SavedRun], str]:
    """Inspect immediate UUID run directories only. Verify again when opening."""
    entries = []
    try:
        with open_directory(root) as directory, os.scandir(directory) as children:
            for child in islice(children, SCAN_LIMIT):
                if cancelled.is_set():
                    return [], ""
                try:
                    ident = UUID(child.name, version=4)
                    if str(ident) == child.name and child.is_dir(follow_symlinks=False):
                        entries.append((child.stat(follow_symlinks=False).st_mtime_ns, child.name))
                except (OSError, ValueError):
                    continue
    except FileNotFoundError:
        return [], "No saved investigations yet."
    except (OSError, ValueError):
        return [], "The configured run root could not be read."

    runs = []
    for _, name in sorted(entries, reverse=True)[:DISPLAY_LIMIT]:
        if cancelled.is_set():
            return [], ""
        path = root / name
        try:
            with open_directory(path) as directory:
                os.stat("manifest.json", dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            runs.append(SavedRun(path, "Incomplete · seal missing"))
            continue
        except (OSError, ValueError):
            runs.append(SavedRun(path, "Invalid · cannot read seal"))
            continue
        try:
            view = RunView.read(path, verify_manifest(path))
            case = view.case()
            manifest = view.bundle.manifest
            report = " ".join(case.report.split()) if case else ""
            if len(report) > 110:
                report = report[:109] + "…"
            runs.append(
                SavedRun(path, "Verified", report, manifest.mode, view.status, manifest.finished)
            )
        except FocusWitnessError:
            runs.append(SavedRun(path, "Invalid · seal check failed"))
    return (
        runs,
        f"Showing up to {DISPLAY_LIMIT} recent runs from the first {SCAN_LIMIT} entries. Open a path to inspect another run.",
    )
