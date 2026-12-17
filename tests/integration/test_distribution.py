"""Check installed entry points and package data without building a wheel in pytest."""

import json
import os
import subprocess
import sys
import tomllib
from importlib import metadata, resources
from pathlib import Path
from zipfile import ZipFile

import pytest

from focuswitness import cli
from focuswitness._cli_assets import FIXTURE_HASHES, packaged_fixture
from focuswitness.tui.reports import benchmarks

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(sys.executable).with_name("focuswitness")
pytestmark = pytest.mark.integration


def test_installed_entry_point_from_an_unrelated_directory(tmp_path):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    dist = metadata.distribution("focuswitness")
    assert dist.version == project["version"]
    assert dist.metadata["License-Expression"] == "MIT"
    assert {entry.name: entry.value for entry in dist.entry_points} == project["scripts"]
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    version = subprocess.check_output([CLI, "--version"], cwd=tmp_path, text=True, env=env)
    assert version.strip() == f"focuswitness {dist.version}"
    inspection = subprocess.check_output(
        [CLI, "--json", "inspect", "recorded-run"], cwd=tmp_path, text=True, env=env, timeout=20
    )
    result = json.loads(inspection)
    assert (result["mode"], result["verdict"]) == ("recorded", "WITNESSED")


def test_installed_data_matches_reviewed_resources_and_lock():
    package = resources.files("focuswitness")
    assert package.joinpath("templates/test_focus.py.tmpl").is_file()
    assert (
        package.joinpath("resources/requirements-export.lock").read_bytes()
        == (ROOT / "requirements-export.lock").read_bytes()
    )
    assert len(benchmarks()) == 2
    with (
        package.joinpath("resources/cli-assets.zip").open("rb") as stream,
        ZipFile(stream) as archive,
    ):
        for path in archive.namelist():
            assert archive.read(path) == (ROOT / path).read_bytes()
    for name, digest in FIXTURE_HASHES.items():
        assert packaged_fixture(name, "candidate").build_ref.tree_hash == digest
    locked = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    versions = {item["name"]: item["version"] for item in locked}
    for name in ("focuswitness", "playwright", "pydantic", "openminion", "rich", "pytest"):
        assert metadata.version(name) == versions[name]


def test_doctor_reports_missing_data_browser_and_non_detached_interpreter(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "missing-browser"))
    monkeypatch.setenv("FOCUSWITNESS_EXPORT_PYTHON", sys.executable)
    monkeypatch.setattr(cli.resources, "files", lambda _name: tmp_path)
    assert cli.main(["--json", "doctor"]) == 7
    result = json.loads(capsys.readouterr().out)
    assert result["reason"] == "preflight-failed"
    components = result["details"]["components"]
    assert components["package_resources"]["missing"] == list(cli._PACKAGE_RESOURCES)
    for component in ("package_resources", "chromium", "export_python"):
        assert components[component]["ok"] is False
        assert components[component]["remedy"]
