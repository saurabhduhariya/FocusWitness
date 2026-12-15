# FocusWitness contributor instructions

FocusWitness is a Cortensor Hackathon #5 project that turns keyboard accessibility complaints into independently verified, reusable Playwright regression tests. OpenMinion explores the interaction, the human confirms the expectation, and a deterministic browser verifier evaluates it independently. The first contract covers keyboard dismissal and focus return for one same-document modal in explicitly authorized local static builds. Python 3.11, OpenMinion 0.1.26, Playwright Chromium, Pydantic 2, pytest, Ruff and stdlib argparse form the development baseline. Use Gemini 3.5 Flash-Lite via `examples/gemini.json` for separately authorized synthetic live runs on the free tier. Groq GPT-OSS 120B remains a manually selected backup. Run provider checks offline first and record a single fixed provider and model per CLI investigation.

The scope excludes arbitrary sites and app builds, logged-in sessions, general accessibility audits, source patches, shell and arbitrary JavaScript tools, self-managed hosted infrastructure, and model-generated Python execution.

## Before changing files

1. Inspect the worktree, branch, scoped instructions, existing code and tests. Preserve unrelated work.
2. Read the [planning index](docs/planning/README.md), the independent report and full implementation plan, including [architecture](docs/planning/planning/ARCHITECTURE.md), [contracts](docs/planning/planning/CONTRACTS.md) and the assigned work order. Read [PROGRESS.md](PROGRESS.md), [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md), [test matrix](docs/TEST_MATRIX.md) and the [setup report](docs/planning/SETUP_REPORT.md).
3. Confirm assigned scope and dependencies from the tracker. Follow the phase and step gates. Implement only the authorized slice. Stop at a failed critical criterion, record the cause and evidence, and address it within the assigned scope before advancing. Phase 1 must establish both feasibility experiments before Phase 2.

## Development rules

- Inspect the installed SDK signatures and tagged source, examples and tests for APIs in use. Verify actual provider and tool behavior separately. Justify dependencies and keep the lock reproducible.
- Keep the human-confirmed intent immutable. Validate model output and observed IDs in the host. The deterministic verifier owns all guards and verdicts. A witness requires a successful control and the required same-bytes standalone test outcomes.
- Use reviewed authorized static inputs and disposable browser contexts with Chromium sandboxing enabled. Prevent unapproved browser, filesystem and network actions. Use fresh SDK state and explicit tool exposure. Prove effective dispatch and require separate human approval for persistent output. Keep credentials and private runtime state out of Git and evidence.
- Write and execute the assigned checks. Preserve actual results, failures and unresolved criteria. Label mocks, deterministic replays, browser checks and real inference separately. Never fabricate executions or substitute scripted output for genuine model behavior.
- Update progress after each step and record decisions or deviations in [docs/DECISIONS.md](docs/DECISIONS.md). Keep durable records and commands reproducible. Leave unrelated files alone.

## Development commands

Run from the project root in Fish. Use the setup report and README for platform details.

```fish
set -lx UV_PYTHON_INSTALL_DIR "$PWD/.uv-python"
set -lx UV_CACHE_DIR "$PWD/.uv-cache"
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
uv sync --locked
source .venv/bin/activate.fish
python -m playwright install chromium
python -m pytest -q -m 'not live_model'
ruff check .
ruff format --check .
python scripts/check_environment.py
deactivate
```

Use `ruff format .` when applying formatting. Static type checking has no separate setup command. Package-manager commands in the preserved plan use pip-tools. This checkout uses the documented [uv workflow](README.md).

## Completion protocol

For every implemented step, record the step IDs and completed/incomplete work, files created or changed, actual commands and test modes, exit codes, counts and artifacts, acceptance criteria satisfied, safety and reproducibility evidence, blockers, actual effort, deviations, progress and commit if available. Give a GO/NO-GO decision for the specific next gate and identify the next permitted work. Keep credentials and raw private data out of reports.
