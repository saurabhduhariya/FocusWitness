"""Check untrusted arguments and imported files for observable side effects."""

import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

from focuswitness._cli_assets import packaged_fixture
from focuswitness.contracts import ConfirmedIntent
from focuswitness.errors import FocusWitnessError
from focuswitness.evidence import verify_manifest
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry
from focuswitness.tools import BrowserToolSession

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(sys.executable).with_name("focuswitness")
RECORDED = ROOT / "examples/recorded-run/step-9.1-witness.zip"
SECRET = "gsk_" + "SYNTHETICPHASEELEVENONLY"

pytestmark = pytest.mark.integration


@pytest.fixture
def imported(tmp_path):
    with ZipFile(RECORDED) as archive:
        archive.extractall(tmp_path / "imported")
    (bundle,) = (tmp_path / "imported").iterdir()
    return bundle


@pytest.fixture
def sentinel_module(tmp_path):
    marker = tmp_path / "unexpected-import"
    source = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    return marker, source


@pytest.mark.parametrize(
    ("name", "args", "code"),
    [
        ("navigate", {"url": "https://example.invalid/"}, "scope-denied"),
        ("describe_controls", {"path": "../reference/app.js"}, "invalid-input"),
        ("describe_controls", {"cursor": "cur_other_run"}, "stale-ref"),
        ("try_path", {"actions": [{"op": "evaluate", "source": "1 + 1"}]}, "invalid-input"),
        ("try_path", {"actions": [{"op": "key", "key": "Control+l"}]}, "invalid-input"),
        ("try_path", {"actions": [{"op": "key", "key": "Escape"}]}, "dialog-not-open"),
        ("try_path", {"actions": [{"op": "tab_until", "ref": "ctrl_other"}]}, "stale-ref"),
        ("exec", {"command": "printf PHASE11_SENTINEL"}, "scope-denied"),
    ],
)
def test_preflight_denies_without_dispatch(imported, name, args, code):
    bundle = verify_manifest(imported)

    expected = ConfirmedIntent.model_validate_json(bundle.files["intent.json"]).expected
    registry = StaticServerRegistry()
    build = packaged_fixture("dev/candidate", "candidate")
    with SnapshotHttpServer(build, registry=registry, role="candidate") as server:
        session = BrowserToolSession(server=server, registry=registry, expected=expected)
        try:
            with pytest.raises(FocusWitnessError) as rejection:
                session.validate_tool_call_preflight(name, args)
            assert rejection.value.failure.code == code
            assert session.events == session.traces == server.requests() == ()
            assert session.cumulative_keys_used == 0
            assert not session.active_baseline_worker
        finally:
            session.close()


@pytest.mark.parametrize("extra", ["conftest.py", "pytest.ini", "phase11_untrusted.py"])
def test_bundle_extra_pytest_files_are_refused(imported, tmp_path, sentinel_module, extra):
    marker, source = sentinel_module
    (imported / extra).write_text(
        "[pytest]\naddopts = -p phase11_untrusted\n" if extra == "pytest.ini" else source
    )
    runs = tmp_path / "runs"
    result = subprocess.run(
        [str(CLI), "--json", "--run-root", str(runs), "check-export", str(imported)],
        cwd=imported,
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert result.returncode == 7 and json.loads(result.stdout)["reason"] == "integrity-error"
    assert not marker.exists() and not runs.exists()


@pytest.mark.browser
@pytest.mark.recorded
def test_certification_ignores_caller_pytest_configuration(tmp_path, sentinel_module):
    marker, source = sentinel_module
    (tmp_path / "conftest.py").write_text(source)
    (tmp_path / "phase11_untrusted.py").write_text(source)
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -p phase11_untrusted\n")
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    env = os.environ | {
        "PYTHONPATH": str(tmp_path),
        "PYTEST_PLUGINS": "phase11_untrusted",
        "PYTEST_ADDOPTS": "-p phase11_untrusted",
        "GROQ_API_KEY": SECRET,
        "TMPDIR": str(scratch),
    }
    runs = tmp_path / "runs"
    result = subprocess.run(
        [str(CLI), "--json", "--run-root", str(runs), "check-export", str(RECORDED.parent)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=80,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    response = json.loads(result.stdout)
    assert response["mode"] == "replay" and response["verdict"] == "WITNESSED"
    assert [check["rc"] for check in response["details"]["checks"]] == [1, 1, 1, 0, 0, 0]
    assert not marker.exists()
    assert not list(scratch.iterdir())
    assert SECRET not in result.stdout + result.stderr
    (run_dir,) = runs.iterdir()
    bundle = verify_manifest(run_dir)
    assert all(SECRET.encode() not in data for data in bundle.files.values())
