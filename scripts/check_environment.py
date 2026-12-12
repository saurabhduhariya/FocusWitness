"""Check the project environment and optionally detect a locally installed model."""

import json
import shutil
import subprocess
import sys
from http.client import HTTPConnection, HTTPException
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_ollama() -> None:
    """Check the default loopback server without inference or remote discovery."""
    if not shutil.which("ollama"):
        print("WARN Ollama CLI is absent from PATH")
    profile = json.loads((ROOT / "examples/ollama.json").read_text(encoding="utf-8"))
    expected_model = profile["providers"]["ollama"]["model"]

    connection = HTTPConnection("127.0.0.1", 11434, timeout=2)
    try:
        connection.request("GET", "/api/tags")
        response = connection.getresponse()
        if response.status != 200:
            print(f"WARN Ollama /api/tags returned HTTP {response.status}")
            return
        models = json.load(response)["models"]
    except (OSError, HTTPException, ValueError, KeyError):
        print("WARN Ollama model inventory unavailable at http://127.0.0.1:11434")
        return
    finally:
        connection.close()

    if any(
        model.get("name") == expected_model and not model.get("remote_model") for model in models
    ):
        print(f"PASS Ollama endpoint reachable; local trial tag {expected_model} listed")
    else:
        print(f"WARN Ollama endpoint reachable; local trial tag {expected_model} absent")


def main() -> int:
    print(f"Python {sys.version.split()[0]} ({sys.executable})")
    checks = {
        "Python 3.11": sys.version_info[:2] == (3, 11),
        "project .venv": Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
        "Git CLI": shutil.which("git") is not None,
    }
    required_files = ("pyproject.toml", "uv.lock", "examples/ollama.json", ".env.example")
    checks.update({name: (ROOT / name).is_file() for name in required_files})
    for name in ("focuswitness", "openminion", "playwright", "pydantic", "pytest", "ruff"):
        try:
            print(f"PASS {name} {version(name)}")
        except PackageNotFoundError:
            checks[name] = False

    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} {name}")

    if checks["examples/ollama.json"]:
        check_ollama()
    if not all(checks.values()):
        return 1

    sys.stdout.flush()
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-s", "tests/setup"],
        cwd=ROOT,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
