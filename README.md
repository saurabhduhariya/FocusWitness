# FocusWitness

Don't just report accessibility bugs. Prove them.

FocusWitness is planned as a Python tool that turns keyboard accessibility complaints into independently verified Playwright regression tests. The OpenMinion agent discovers a keyboard path. Deterministic browser automation evaluates the user-confirmed expectation in a fresh browser.

This checkout contains the development foundation and verified Phase 1 feasibility experiments for Cortensor Hackathon #5. Application implementation is pending.

## Development setup

Use Linux x86-64, Git and uv. The judge baseline is Ubuntu 24.04. Garuda uses Playwright's Ubuntu fallback browser build. The exact Python version is in [.python-version](.python-version) and dependencies are in [uv.lock](uv.lock).

From the project root in Fish, run the following on a fresh checkout. The first run downloads Python, packages and Chromium if they are missing.

```fish
set -lx UV_PYTHON_INSTALL_DIR "$PWD/.uv-python"
set -lx UV_CACHE_DIR "$PWD/.uv-cache"
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
uv python install
uv sync --locked
uv run --no-sync playwright install chromium
uv pip check --python .venv/bin/python
uv run --no-sync python scripts/check_environment.py
```

On Ubuntu 24.04, use `uv run --no-sync playwright install --with-deps chromium` if the regular installation reports missing system libraries and you have permission to install them. On Garuda use the Arch guidance in the [manual checklist](docs/planning/MANUAL_SETUP.md). Tests explicitly enable Chromium's sandbox. Run the smoke test in a normal non-root host terminal if a restricted execution environment prevents Chromium from launching.

```fish
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q tests/integration/test_preflight.py
```

Optional Fish activation uses `source .venv/bin/activate.fish`. Run `deactivate` to leave the environment. Keep `PLAYWRIGHT_BROWSERS_PATH` set in any terminal running browser checks against the project-local browser installation.

The setup tests and CI workflow use a disposable Chromium context and an in-memory page. They require no API key or model. Live SDK checks default to Groq GPT-OSS 120B. With explicit consent, each HTTP 429 can move the turn to the next model in order, Qwen 3.8 27B and then GPT-OSS 20B. The retry keeps the original request and time limits. [GPT-OSS 120B profile](examples/groq.json) · [Qwen profile](examples/groq-qwen.json) · [GPT-OSS 20B profile](examples/groq-gpt-oss-20b.json) · [Credential setup](docs/planning/MANUAL_SETUP.md)

The Phase 5 and Phase 6 live suites default to automatic selection. Set `FOCUSWITNESS_PHASE5_MODEL` or `FOCUSWITNESS_PHASE6_MODEL` to `primary`, `qwen`, or `20b` to qualify one model. Enable only the suite you are running with `FOCUSWITNESS_PHASE5_LIVE=1` or `FOCUSWITNESS_PHASE6_LIVE=1` and select `-m live_model`.

## Planning and status

- [Planning index](docs/planning/README.md)
- [Progress and Phase 1 gate](PROGRESS.md)
- [Step 1.1 runtime and browser verification](evidence/feasibility/step-1.1.md)
- [Step 1.2 live browser grounding](evidence/feasibility/A/README.md)
- [Verified setup report](docs/planning/SETUP_REPORT.md)
- [Repository instructions](AGENTS.md)
