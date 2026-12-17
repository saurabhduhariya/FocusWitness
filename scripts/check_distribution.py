"""Qualify an installed CLI from an empty directory with a detached pytest interpreter."""

import argparse
import hashlib
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from email import message_from_string
from pathlib import Path
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
RECORDING = ROOT / "examples/recorded-run/step-9.1-witness.zip"


def inspect_wheel(wheel):
    with ZipFile(wheel) as archive:
        assert archive.testzip() is None
        info = f"focuswitness-{PROJECT['version']}.dist-info/"
        package = ROOT / "src/focuswitness"
        sources = {
            path.relative_to(package.parent).as_posix()
            for path in package.rglob("*")
            if path.suffix in {".py", ".tmpl", ".lock", ".zip", ".json"} and path.is_file()
        }
        metadata_files = {
            info + name
            for name in (
                "METADATA",
                "WHEEL",
                "RECORD",
                "entry_points.txt",
                "top_level.txt",
                "licenses/LICENSE",
            )
        }
        assert set(archive.namelist()) == sources | metadata_files
        for name in sources:
            assert archive.read(name) == (ROOT / "src" / name).read_bytes(), name
        assert archive.read(info + "licenses/LICENSE") == (ROOT / "LICENSE").read_bytes()
        assert b"focuswitness = focuswitness.cli:main" in archive.read(info + "entry_points.txt")
        metadata = message_from_string(archive.read(info + "METADATA").decode("utf-8"))
        assert metadata["Version"] == PROJECT["version"]
        assert metadata["Summary"] == PROJECT["description"]
        assert SpecifierSet(metadata["Requires-Python"]) == SpecifierSet(PROJECT["requires-python"])
        assert metadata["License-Expression"] == PROJECT["license"]
        assert metadata["Description-Content-Type"] == "text/markdown"
        assert metadata.get_payload().strip() == (ROOT / PROJECT["readme"]).read_text().strip()
        assert set(map(Requirement, metadata.get_all("Requires-Dist"))) == set(
            map(Requirement, PROJECT["dependencies"])
        )
    print(
        f"Wheel {wheel.name} | {len(sources)} package files | {hashlib.sha256(wheel.read_bytes()).hexdigest()}"
    )


def run(args, cwd, env, *, expected=0, answer=None):
    result = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        input=answer,
        capture_output=True,
        text=True,
        timeout=150,
        check=False,
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"{Path(args[0]).name} exited {result.returncode}; expected {expected}\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return result.stdout


def detached_trials(cli, python, cwd, env, test, source):
    (failure_line,) = (
        number
        for number, line in enumerate(source.splitlines(), 1)
        if line.strip().startswith(b"raise FocusReturnMismatch(")
    )
    with subprocess.Popen(
        [cli, "--json", "fixtures", "--set", "dev"],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as server:
        try:
            assert select.select([server.stdout], [], [], 30)[0], (
                "Fixture server did not become ready"
            )
            ready = json.loads(server.stdout.readline())
            assert ready["status"] == "READY", ready
            for role, code in (("candidate", 1), ("reference", 0)):
                report = cwd / f"{role}.xml"
                output = run(
                    [
                        python,
                        "-I",
                        "-m",
                        "pytest",
                        "-q",
                        "--noconftest",
                        "--tb=short",
                        "-c",
                        cwd / "pytest.ini",
                        "--junitxml",
                        report,
                        test,
                    ],
                    cwd,
                    env | {"FOCUSWITNESS_BASE_URL": ready["paths"][role]},
                    expected=code,
                )
                suite = ET.parse(report).getroot().find("testsuite")
                assert {
                    key: suite.get(key) for key in ("tests", "failures", "errors", "skipped")
                } == {
                    "tests": "1",
                    "failures": str(code),
                    "errors": "0",
                    "skipped": "0",
                }
                assert suite.find("testcase").get("name") == "test_focus_return"
                if code:
                    assert f"test_focus.py:{failure_line}: in test_focus_return" in output, output
                    assert "FocusReturnMismatch: After dismissal" in output, output
                assert test.read_bytes() == source
                summary = f"FocusReturnMismatch at line {failure_line}" if code else "1 passed"
                print(f"Detached {role} | exit {code} | {summary}")
        finally:
            if server.poll() is None:
                server.send_signal(signal.SIGINT)
            server.wait(timeout=15)


def smoke(cli, detached, cwd, wheel):
    env = {
        "PATH": os.defpath,
        "HOME": str(cwd),
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "FOCUSWITNESS_EXPORT_PYTHON": str(detached),
        "PLAYWRIGHT_BROWSERS_PATH": str(Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]).absolute()),
    }
    origin = Path(
        run(
            [sys.executable, "-I", "-c", "import focuswitness; print(focuswitness.__file__)"],
            cwd,
            env,
        ).strip()
    )
    expected = Path(sys.prefix) if wheel else ROOT / "src"
    assert origin.resolve().is_relative_to(expected), origin
    if wheel:
        assert not origin.resolve().is_relative_to(ROOT), origin
    assert run([cli, "--version"], cwd, env).strip() == f"focuswitness {PROJECT['version']}"

    doctor = json.loads(run([cli, "--json", "doctor"], cwd, env))
    components = doctor["details"]["components"]
    assert doctor["status"] == "OK" and all(item["ok"] for item in components.values())
    versions = ", ".join(
        f"{name} {item['version']}" for name, item in components.items() if "version" in item
    )
    print(f"Doctor | exit 0 | {versions} | sandboxed launch and detached inventory pass")

    with ZipFile(RECORDING) as archive:
        (member,) = (
            name for name in archive.namelist() if name.endswith("/generated/test_focus.py")
        )
        source = archive.read(member)
    parent = member.split("/")[0]
    for command, flags, mode in (
        ("inspect", [], "recorded"),
        ("verify", ["--fresh-browser"], "replay"),
        ("check-export", ["--shuffle-rows"], "replay"),
    ):
        result = json.loads(run([cli, "--json", command, "recorded-run", *flags], cwd, env))
        assert (result["mode"], result["verdict"]) == (mode, "WITNESSED"), result
        checks = result["details"]["checks"]
        assert [item["rc"] for item in checks] == [1, 1, 1, 0, 0, 0]
        if mode == "replay":
            assert result["details"]["parent_run"] == parent != result["run_id"]
            assert result["details"]["metrics"]["provider_requests"] is None
            assert Path(result["paths"]["test"]).read_bytes() == source
        if flags == ["--shuffle-rows"]:
            assert result["details"]["comparison"] == "shuffled"
        print(f"{command} | exit 0 | {mode} WITNESSED | candidate 1,1,1 | reference 0,0,0")

    dashboard = run([cli, "tui", "--plain"], cwd, env)
    assert "FocusWitness" in dashboard and "Environment diagnostics" in dashboard
    print("tui --plain | exit 0 | dashboard and diagnostics rendered")

    with tempfile.TemporaryDirectory(prefix="focuswitness-standalone-") as isolated:
        outside = Path(isolated).resolve()
        test = outside / "test_focus.py"
        run(
            [cli, "export", "recorded-run", "--to", test, "--run-root", cwd / "runs"],
            cwd,
            env,
            answer="yes\n",
        )
        assert test.read_bytes() == source
        print(f"Standalone test SHA-256 {hashlib.sha256(source).hexdigest()}")
        (outside / "pytest.ini").write_text("[pytest]\n")
        detached_trials(cli, detached, outside, env, test, source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-python", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, help="Inspect a wheel and require a wheel import")
    args = parser.parse_args()
    if args.wheel:
        inspect_wheel(args.wheel)
    with tempfile.TemporaryDirectory(prefix="focuswitness-distribution-") as temporary:
        smoke(
            Path(sys.executable).with_name("focuswitness"),
            args.export_python.absolute(),
            Path(temporary).resolve(),
            args.wheel,
        )
