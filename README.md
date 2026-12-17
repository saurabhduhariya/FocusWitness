# FocusWitness

Don't just report accessibility bugs. Prove them.

FocusWitness turns keyboard accessibility complaints into independently checked Playwright regression tests. The OpenMinion agent proposes a keyboard path. Deterministic browser automation evaluates the user-confirmed expectation in a fresh browser.

This checkout includes live authoring, offline replay and approved local publication for reviewed static builds. See the [progress tracker](PROGRESS.md) for the live and release gates.

For a fresh Ubuntu 24.04 x86-64 installation, follow the [judge command card](docs/JUDGE_SETUP.md) for the checksum-verified Python bootstrap, wheel, browser and detached offline tests.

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

The setup tests and CI workflow use a disposable Chromium context and an in-memory page. They require no API key or model. Gemini 3.5 Flash-Lite is the primary hosted profile. Use a Gemini Developer API project without billing for free-tier inference. Select Groq GPT-OSS 120B explicitly as a backup. Each CLI run uses one provider and model. [Gemini profile](examples/gemini.json) · [Groq profile](examples/groq.json) · [Provider details](docs/planning/OPENMINION.md#phase-11-gemini-integration)

The historical Phase 5 and Phase 6 Groq probes support automatic selection. Set `FOCUSWITNESS_PHASE5_MODEL` or `FOCUSWITNESS_PHASE6_MODEL` to `primary`, `qwen`, or `20b` to qualify one model. Enable only the suite you are running with `FOCUSWITNESS_PHASE5_LIVE=1` or `FOCUSWITNESS_PHASE6_LIVE=1` and select `-m live_model`.

## Terminal workspace

```fish
uv run --no-sync focuswitness tui
```

Choose **Quick-start demonstration** for the key-free judge walkthrough. Step through the sealed booking witness, compare the two focus outcomes, inspect the generated test, or request a new offline browser replay. The dashboard checks the local environment without sending provider requests. Live investigations and local publication use the existing consent and approval prompts.

The TUI uses Rich 15.0.0 from the existing dependency graph and the standard Linux terminal driver. `focuswitness tui --plain` prints the dashboard for redirected or noninteractive use. [Setup, keyboard controls, and judge walkthrough](docs/TUI.md)

## Offline CLI

Create a separate venv for generated tests and select its Python. The project venv runs the host CLI.

```fish
uv venv --python .venv/bin/python .venv-export
uv pip sync --python .venv-export/bin/python --require-hashes --only-binary :all: requirements-export.lock
set -lx FOCUSWITNESS_EXPORT_PYTHON "$PWD/.venv-export/bin/python"

uv run --no-sync focuswitness doctor
uv run --no-sync focuswitness --json inspect examples/recorded-run
uv run --no-sync focuswitness verify examples/recorded-run --fresh-browser
uv run --no-sync focuswitness check-export examples/recorded-run --shuffle-rows
```

`verify` creates a linked run in `runs/`. For a different local comparison, pass `--candidate` or `--reference` with an authorized static directory under the project root. Use `--provisional` to check an eligible candidate-only result. The recorded example is also available as `recorded-run` from another working directory. The `evaluate` command freezes a comparison, runs the selected arms, and audits the resulting ledger. [Evaluation protocol](docs/EVALUATION.md)

## Live authoring and export

Load `GEMINI_API_KEY` from your terminal or secret manager. The explicitly opted-in qualification test can read the key from the ignored root `.env` file. The booking example uses the reviewed bundled fixtures and supplies intent fields for you to confirm. The model still has to discover and propose the keyboard path.

```fish
uv run --no-sync focuswitness author examples/booking.json --provider gemini --max-provider-requests 8
uv run --no-sync focuswitness export examples/recorded-run --to ./tests/test_booking_focus.py
```

The author command asks for hosted data consent and intent confirmation. Publication asks separately for approval of the exact file and destination. `investigate` accepts an inline report and local candidate/reference roots. Use `fixtures --set dev --port 8765` to serve the reviewed pair for manual testing. Interactive commands in JSON mode require a separate terminal for approvals. Run `focuswitness COMMAND --help` for arguments and options.

## Planning and status

- [Planning index](docs/planning/README.md)
- [Progress and phase gates](PROGRESS.md)
- [Step 1.1 runtime and browser verification](evidence/feasibility/step-1.1.md)
- [Step 1.2 live browser grounding](evidence/feasibility/A/README.md)
- [Verified setup report](docs/planning/SETUP_REPORT.md)
- [Repository instructions](AGENTS.md)
