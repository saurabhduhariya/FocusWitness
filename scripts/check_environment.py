"""Check the project environment without contacting the model provider."""

import json
import os
import shutil
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "examples/gemini.json"


def check_provider() -> None:
    profile = json.loads((ROOT / PROFILE).read_text(encoding="utf-8"))
    gemini = profile["providers"]["gemini"]
    credential = gemini["api_key_env"]
    print(f"INFO Gemini model: {gemini['model']}")
    if os.environ.get(credential, "").strip():
        print(f"INFO {credential} is set; credential and live inference unverified")
    else:
        print(f"WARN {credential} is missing; required for live Gemini inference")


def main() -> int:
    print(f"Python {sys.version.split()[0]} ({sys.executable})")
    checks = {
        "Python 3.11": sys.version_info[:2] == (3, 11),
        "project .venv": Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
        "Git CLI": shutil.which("git") is not None,
    }
    required_files = ("pyproject.toml", "uv.lock", PROFILE, ".env.example")
    checks.update({name: (ROOT / name).is_file() for name in required_files})
    for name in ("focuswitness", "openminion", "playwright", "pydantic", "pytest", "ruff"):
        try:
            print(f"PASS {name} {version(name)}")
        except PackageNotFoundError:
            checks[name] = False

    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} {name}")

    if checks[PROFILE]:
        check_provider()
    if not all(checks.values()):
        return 1

    sys.stdout.flush()
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-s", "tests/integration/test_preflight.py"],
        cwd=ROOT,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
