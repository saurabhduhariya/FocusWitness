"""Supervisor-owned bootstrap copied into each isolated export test directory."""

import hashlib
import json
import sys
from pathlib import Path

import pytest


class Capture:
    def __init__(self):
        self.items = []
        self.collection_errors = 0
        self.reports = []
        self.exception = None

    def pytest_collection_finish(self, session):
        self.items = [item.nodeid for item in session.items]

    def pytest_collectreport(self, report):
        self.collection_errors += int(report.failed)

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        report = (yield).get_result()
        self.reports.append(
            {
                "node": report.nodeid,
                "phase": report.when,
                "outcome": report.outcome,
                "xfail": hasattr(report, "wasxfail"),
            }
        )
        if call.excinfo is not None and report.failed and self.exception is None:
            error = call.excinfo.value
            guard = type(error) is getattr(item.module, "ReplayGuard", None)
            location = call.excinfo.traceback[-1]
            if guard and location.name == "guard":
                location = call.excinfo.traceback[-2]
            self.exception = {
                "phase": report.when,
                "type": type(error).__name__,
                "mismatch": type(error) is getattr(item.module, "FocusReturnMismatch", None),
                "guard": guard,
                "file": str(Path(str(location.path)).resolve()),
                "line": location.lineno + 1,
                "site": getattr(error, "assertion_site", None),
                "stage": getattr(error, "stage", None),
                "code": getattr(error, "code", getattr(error, "diagnostic", None)),
                "expected": getattr(error, "expected", None),
                "actual": getattr(error, "actual", None),
            }
        if report.when == "call":
            self.observations = [
                value for key, value in report.user_properties if key == "focuswitness"
            ]


def main():
    file_path, nonce = sys.argv[1:]
    source = Path(file_path)
    capture = Capture()
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    rc = int(
        pytest.main(
            [
                "-c",
                "pytest.ini",
                "--rootdir",
                ".",
                "--noconftest",
                "-p",
                "no:cacheprovider",
                "--import-mode=importlib",
                "-q",
                f"{source}::test_focus_return",
            ],
            plugins=[capture],
        )
    )
    receipt = {
        "execution_id": nonce,
        "before": before,
        "after": hashlib.sha256(source.read_bytes()).hexdigest(),
        "rc": rc,
        "items": capture.items,
        "collection_errors": capture.collection_errors,
        "reports": capture.reports,
        "observations": getattr(capture, "observations", []),
        "exception": capture.exception,
    }
    with Path("result.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
