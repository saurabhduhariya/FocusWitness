"""Independent CLI inspection, recorded replay, certification and publication."""

import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

from focuswitness.evidence import verify_manifest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(sys.executable).parent / "focuswitness"
EXAMPLE = ROOT / "examples/recorded-run"
pytestmark = pytest.mark.e2e


def cli(*args, env=None, stdin="", json_mode=True):
    flags = ["--json"] if json_mode else []
    result = subprocess.run(
        [str(CLI), *flags, *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        input=stdin,
        env=env,
        check=False,
        timeout=80,
    )
    return result, json.loads(result.stdout) if json_mode else None


@pytest.fixture
def no_provider(tmp_path):
    # Any attempt to import the installed SDK in the offline CLI fails the subprocess.
    sdk = tmp_path / "no-provider" / "openminion"
    sdk.mkdir(parents=True)
    (sdk / "__init__.py").write_text("raise RuntimeError('Unexpected provider import')\n")
    env = {key: value for key, value in os.environ.items() if key != "GROQ_API_KEY"}
    return env | {"PYTHONPATH": str(sdk.parent)}


@pytest.fixture
def unpacked(tmp_path):
    root = tmp_path / "imported"
    with ZipFile(EXAMPLE / "step-9.1-witness.zip") as archive:
        archive.extractall(root)
    (run,) = root.iterdir()
    return run


def test_inspect_checks_inventory_without_importing_provider(tmp_path, unpacked, no_provider):
    process, record = cli("inspect", EXAMPLE, env=no_provider)
    assert process.returncode == 0 and record["mode"] == "recorded"
    assert record["verdict"] == "WITNESSED" and process.stderr == ""
    assert len(process.stdout.splitlines()) == 1
    source = unpacked / "generated/test_focus.py"
    source.write_text("raise RuntimeError('must never execute')\n")
    runs = tmp_path / "runs"
    process, record = cli("--run-root", runs, "check-export", unpacked, env=no_provider)
    assert process.returncode == 7 and record["reason"] == "integrity-error"
    assert not runs.exists()


def test_local_export_approval_and_denial(unpacked, tmp_path, no_provider):
    destination = tmp_path / "test_focus.py"
    process, _ = cli(
        "export", unpacked, "--to", destination, stdin="no\n", json_mode=False, env=no_provider
    )
    assert process.returncode == 6 and not destination.exists()
    process, _ = cli(
        "export", unpacked, "--to", destination, stdin="yes\n", json_mode=False, env=no_provider
    )
    assert process.returncode == 0, process.stderr
    assert destination.read_bytes() == verify_manifest(unpacked).files["generated/test_focus.py"]


@pytest.mark.browser
@pytest.mark.parametrize(
    ("command", "flag"), [("verify", "--fresh-browser"), ("check-export", "--shuffle-rows")]
)
def test_real_recorded_commands_make_fresh_linked_provider_free_runs(
    tmp_path, command, flag, unpacked, no_provider
):
    process, record = cli("--run-root", tmp_path / "runs", command, EXAMPLE, flag, env=no_provider)
    assert process.returncode == 0, process.stdout + process.stderr
    assert record["mode"] == "replay" and record["verdict"] == "WITNESSED"
    assert record["details"]["parent_run"] == unpacked.name and record["run_id"] != unpacked.name
    assert record["details"]["metrics"]["provider_requests"] is None
    assert [check["rc"] for check in record["details"]["checks"]] == [1, 1, 1, 0, 0, 0]
    assert (
        Path(record["paths"]["test"]).read_bytes()
        == (unpacked / "generated/test_focus.py").read_bytes()
    )


@pytest.mark.browser
@pytest.mark.parametrize("swapped", [True, False])
def test_changed_comparisons_reject_swapped_builds_and_wrong_guard(tmp_path, swapped, no_provider):
    extra = (
        [
            "--candidate",
            ROOT / "fixtures/dev/reference",
            "--reference",
            ROOT / "fixtures/dev/candidate",
        ]
        if swapped
        else ["--reference", ROOT / "fixtures/controls/never-open"]
    )
    process, record = cli(
        "--run-root",
        tmp_path / "runs",
        "verify",
        EXAMPLE,
        "--fresh-browser",
        *extra,
        env=no_provider,
    )
    assert process.returncode == 4 and record["verdict"] == "INCONCLUSIVE"
    assert record["details"]["comparison"] == "changed"
    assert "test" not in record["paths"]
    assert record["reason"] == ("control-mismatch" if swapped else "reference-invalid")


def test_evaluate_freezes_the_requalified_inventory_without_execution(tmp_path, no_provider):
    output = tmp_path / "evaluation"
    process, envelope = cli(
        "evaluate",
        "--manifest",
        "cases/dev/manifest.json",
        "--out",
        output,
        "--arms",
        "A",
        "--plan-only",
        "--repetitions",
        1,
        env=no_provider,
    )
    assert process.returncode == 0 and envelope["reason"] == "benchmark-frozen"
    assert len(envelope["details"]["schedule"]) == 4
    assert envelope["details"]["request_ceiling"] == 0
    assert (output / "attempts.jsonl").read_bytes() == b""
    process, envelope = cli(
        "evaluate",
        "--manifest",
        "cases/dev/manifest.json",
        "--out",
        tmp_path / "unsupported",
        env=no_provider,
    )
    assert process.returncode == 7 and envelope["reason"] == "scope-denied"
    process, envelope = cli("verify", EXAMPLE, env=no_provider)
    assert process.returncode == 2 and envelope["reason"] == "invalid-input"
