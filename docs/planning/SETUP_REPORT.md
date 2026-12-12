# FocusWitness setup report

**December 12, 2026 (IST). Phase 1 is pending authorization for its synthetic request budget.** The locked Python environment and sandboxed Chromium passed local checks. Direct Groq project access to `openai/gpt-oss-120b` is verified. Initial setup stopped before the Phase 1 SDK request, grounded tool call, and paired-focus feasibility experiments.

## Active model configuration

Groq GPT-OSS 120B is the selected live model. The [secret-free profile](../../examples/groq.json) reuses OpenMinion 0.1.26's Groq adapter, `GROQ_API_KEY` and native function calling. The initial local model investigation below remains a historical setup record. Follow the [manual checklist](MANUAL_SETUP.md) for the remaining account steps.

## Environment and installed versions

| Component | Observed result |
|---|---|
| Host | Garuda Linux (Arch-based), x86-64, workspace at `/home/saurabh/Documents/FocusWitness`. Fish 4.9.3 is the account shell. The command runner used Bash. |
| Interpreter | CPython 3.14.10 system default, existing user-local 3.12.13, managed 3.11.18 installed under `.uv-python`. The project uses an editable install in `.venv`. |
| Package manager | Existing uv 0.13.14, PyPI, hash-based `uv.lock`, setuptools 80.9.0 and wheel 0.45.1 pinned for isolated builds. 50 distributions installed including FocusWitness. |
| Essential runtime | OpenMinion 0.1.26, Playwright 1.66.0, Pydantic 2.14.4. FocusWitness metadata version 0.0.0. |
| Essential development | pytest 9.2.0 and Ruff 0.17.7. |
| Transitive, not project features | Rich 15.0.0 and Typer 0.29.3 come from the SDK, as do SQLite-related dependencies and SophiaGraph/GraphFakos. No extra SDK provider, browser, blockchain or dev extras were requested. The full resolution is in [uv.lock](../../uv.lock). |
| Optional | Hosted provider account and GitHub CLI. No extra Python dependency is needed for the selected provider. |
| Deferred | Standalone export lock/environment, coverage, pytest plugins, type checker, pre-commit, application CLI entry point, release notes and final submission evidence. |
| Git and system tools | Git 2.56.1, existing Git identity, existing `main` tracking `origin/main` at inspection (base commit `4cbb27a`). GitHub CLI absent, so CLI authentication status was unavailable. Pacman, paru, Fish, Firefox 162.0, Node/npm and Docker were detected. |
| CPU and memory | AMD Ryzen 5 5600H, 6 cores/12 threads. 7.1 GiB RAM, 2.3 GiB available at capture, 8 GiB swap. |
| Graphics | AMD Cezanne integrated graphics and AMD Navi 24 discrete graphics, both using amdgpu. Radeon Vulkan userspace packages present. Ollama ROCm/Vulkan packages absent and GPU devices were unavailable in the command sandbox. Hosted inference runs on Groq. |
| Disk | 101 GiB filesystem, 23 GiB initially available and 22 GiB after installation. Browser store about 719 MiB extracted. |
| Browser | Playwright-managed Chrome for Testing and Headless Shell 160.0.8195.19, revision 1259, FFmpeg 1013. Existing revision 1248 did not match. Both installed browser executables had no missing linked libraries. |
| Initial Ollama investigation | Arch package 0.40.21-1. The system unit was `inactive`; the default loopback port refused connections. Isolated local-only service on port 11435 reported version 0.40.21 and `models: []`; it was stopped afterward. Existing user/system manifests were cloud references, so there was no suitable preinstalled local model. Ollama was evaluated during the initial setup before the provider switch. |
| Inference milestones | The Groq project key and model permission were verified with a direct completion. Live OpenMinion inference and native tool reliability are pending. Portal/Gemma4 access and credentials were neither added nor used. |

## Verification

| Setup component | Procedure | Result | Status |
|---|---|---|---|
| Repository and planning | Inspect worktree, requirements and policy docs. Compare hashes before and after moving all 11 supplied files. | Existing MIT license retained. All 11 planning inputs byte-identical. Research, phased plan, setup report and tracker discoverable. | PASS |
| Python and package lock | `uv sync`, `uv lock --check --offline`, `uv sync --locked --offline`, `uv pip check --python .venv/bin/python` | Editable install and checked lock. `Checked 50 packages` and `All installed packages are compatible`. Fresh temporary venv also synced offline from the package cache and passed its import check. | PASS |
| SDK version and imports | Compare PyPI metadata and wheel hash with the lock, inspect tag v0.1.26, import and run installed CLI. | OpenMinion 0.1.26 latest on PyPI at review. Wheel SHA-256 `5979610bb7039f402bfa4342901661c106db22bb54736da506723ff53e168d5d` matches locked artifact. SDK imports include `APIRuntime`, `Agent`, `tool`, `AgentOutputValidationError`, `ProviderError` and `TurnTimeoutError`. SDK path is `.venv/lib/python3.11/site-packages/openminion/`. | PASS |
| SDK config diagnostics | Isolated `setup --list-providers --json`, no-focus Ollama setup, `doctor` and `status readiness --json` on the sanitized template. | 20 presets. Setup reported no provider request. Doctor `OK (ok=20 warn=5 fail=0)`. Readiness was overall `degraded`, Ollama `unverified`. Built-in tool-family registration was visible at bootstrap. | PASS |
| Browser install | Playwright dry run, managed install, both browser `--version` and `ldd` checks. | Revision 1259 downloaded, Chrome 160.0.8195.19, no missing dynamic libraries. Garuda used Playwright's Ubuntu 24.04 fallback. | PASS |
| Restricted browser test | `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python scripts/check_environment.py` inside the command sandbox. | Chromium failed before navigation with `sandbox_host_linux.cc:41 ... shutdown: Operation not permitted (1)`. Pytest reported 1 failed, 1 passed. | FAIL |
| Host browser test | Rerun pytest on the host with `chromium_sandbox=True` and the project-local browser cache selected. | Chromium opened the in-memory page, created and closed its context and disconnected. Pytest reported 2 passed in 2.58 s. | PASS |
| Groq profile and model access | Parse the sanitized SDK profile, run offline diagnostics and send one authorized direct chat completion using the ignored `.env`. | Doctor with a non-secret placeholder reported 21 OK, 5 warnings and 0 failures. All 3 environment tests passed. The direct completion returned HTTP 200 from `openai/gpt-oss-120b` and answered `42` (85 input tokens, 16 completion tokens). | PASS profile and direct access / PENDING live SDK |
| Tools and CI configuration | Run Ruff lint/format, verify Fish activation, parse TOML and workflow YAML. | Local checks pass. The reported Ubuntu 24.04 run failed before navigation with `No usable sandbox!`. The revised workflow loads a runner-local AppArmor profile for the installed Chromium headless shell when user namespaces are restricted. A hosted run of this revision is pending. | PASS locally / PENDING CI |
| Private data | Inspect explicit commit file set, Git ignore rules and credential signatures. | Environment, databases, browser data, models and user-specific settings remain ignored. No personal browser context or provider credentials were used. | PASS |

The isolated SDK doctor warnings concerned absent identity, absent plugins, plugin trust posture, external content boundaries and the resulting security summary. No model requests were made. Stock registration does not establish effective exposure or policy. The first profile-copy diagnostic targeted the wrong default config location and reported a missing `agents.json`. Placing the template at `OPENMINION_DATA_ROOT/agents.json` corrected it. The installed CLI's workspace configuration is documented in [OpenMinion notes](OPENMINION.md).

The browser installer and package resolver encountered DNS restrictions under the command sandbox. Authorized retries completed both installs. Use an ordinary unprivileged Garuda terminal for the smoke test. Ubuntu 24.04 x86-64 is still the judge baseline and the workflow target. No system packages, shell configuration, GPU settings or sandbox policy were changed. The old command sandbox failure is distinct from the successful Chromium-sandboxed host run. [Playwright browsers](https://playwright.dev/python/docs/browsers) · [Supported host requirements](https://playwright.dev/python/docs/intro#system-requirements)

## Setup inventory

| Created or organized | Purpose |
|---|---|
| `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example` | Private/runtime exclusions, line endings, editing defaults and verified config variables |
| `.python-version`, `pyproject.toml`, `uv.lock`, `src/focuswitness/__init__.py` | Pinned interpreter, package/test/tool metadata, locked editable environment and importable namespace |
| `scripts/check_environment.py`, `tests/setup/test_environment.py` | Repeatable dependency, provider-inventory and in-memory browser setup checks |
| `examples/groq.json` | Secret-free profile selecting the Groq adapter and GPT-OSS 120B |
| `.github/workflows/setup.yml` | Credential-free setup smoke checks on Ubuntu 24.04 |
| `README.md`, `AGENTS.md`, `PROGRESS.md` | Operator commands, future Codex instructions and phase/step status |
| `docs/REQUIREMENTS.md`, `docs/DECISIONS.md`, `docs/ACCEPTANCE_CRITERIA.md`, `docs/TEST_MATRIX.md`, `docs/RISK_REGISTER.md` | Phase 0 working records |
| `docs/planning/README.md`, `SETUP_REPORT.md`, `OPENMINION.md`, `MANUAL_SETUP.md` | Planning index, diagnostics, source notes and human handoff |
| `docs/planning/` research and work orders | 11 original untracked inputs moved byte-for-byte into the indexed hierarchy. The nested folder restores the master/companion relative links. |

Initial setup preserved all previously tracked files. The Apache-2.0 OpenMinion wheel contains a LICENSE and NOTICE in its distribution metadata. Keep those and the applicable browser/fixture/dependency notices when redistributing third-party code or binaries. No weights or browsers are distributed by this repository. [SDK license metadata](https://pypi.org/project/openminion/0.1.26/) · [Community MIT convention](https://github.com/cortensor/community-projects)

## Commands and deviations

Important executed commands included `git status --short --branch`, `git remote -v`, `uv python install 3.11`, `uv sync`, `uv lock --check --offline`, `uv pip check`, `openminion --version`, SDK setup/help/doctor/readiness checks, `python -m playwright install --dry-run chromium`, `python -m playwright install chromium`, `ldd`, `systemctl is-active ollama.service`, loopback `/api/version` and `/api/tags` requests, Fish activation, `ruff check .`, `ruff format --check .` and `python -m pytest -q -s tests/setup`. The existing uv install replaces the plan's pip-tools workflow. The PyPI metadata check confirmed the SDK pin. Argparse remains the intended CLI parser. The minimal Ubuntu workflow supplements the plan's later release workflow. Ruff excludes the preserved plan and research Markdown so formatting cannot rewrite their source examples.

## Pending and next gate

- **Before Phase 1** authorize the synthetic test budget and record approved limits and available focused time. Direct Groq access, the offline browser and SDK setup are verified.
- **Before submission** verify the authenticated cutoff, eligibility, BUIDL fields and PR destination. The [organizer](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5) confirms the December 18 Pacific date. The provisional indexed cutoff is December 19 at 13:29 IST. Keep the December 17 at 23:30 IST internal target.
- Follow the [manual checklist](MANUAL_SETUP.md) for commands, expected results and account steps. The existing GitHub `origin` was preserved. Publication and actual GitHub CI are separate release work.

### Copy into the next Codex session

> Continue FocusWitness Phase 1 only after the setup blockers are cleared. Read AGENTS.md, docs/planning/README.md, the independent research and complete implementation plan, PROGRESS.md, and docs/planning/SETUP_REPORT.md. Review Phase 0 pending items, confirm Groq project access, the synthetic request budget and host authorization, and start at Step 1.1 using the locked environment. Run and record the genuine SDK request, then the grounded native tool and independent browser experiments in Steps 1.2 and 1.3. Keep the human contract independent of model output, use sandboxed Chromium, update PROGRESS.md with actual evidence, and stop at the Phase 1 GO/NO-GO gate.
