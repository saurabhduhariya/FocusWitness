# Phase 14 · Judge-ready terminal workspace

The work started December 16, 2026 IST from `3db3ee1` on a clean `main`. Phase 13 had exited GO. The operator authorized bringing the Step 14.2 terminal work ahead of Phase 15. The original plan scheduled optional enhancements after the required release gates, including packaging and submission. Phase 15 clean installs, CI and release-candidate approval remain separate pending gates.

## Scope and deliverables

- **14.1 · DEFERRED.** The original plan's Radix #2270 option is feasible as a separate, original MIT fixture. It would require provenance review, two new reviewed builds, targeted browser coverage and same-byte detached certification. The booking witness already demonstrates the focus-return contract and survived an independent fresh replay. Phase 14 time went to the terminal, accessibility of the interface and regression checks. [Assigned option](../../docs/planning/planning/PHASES_12_17.md#step-141--document-a-real-world-analogue-or-ecosystem-control)
- **14.2 · Terminal presentation.** Added Rich rendering and a standard-library keyboard driver in `src/focuswitness/tui/`, package metadata for Rich and the evaluation projection, interface hooks in `cli.py`, `intent.py`, `investigate.py` and `testcheck.py`, and a single bundled recording path in `_cli_assets.py`. The UI reads the existing sealed events, browser traces, and detached test receipts. The authoring, replay, seal, and publication commands use their original trusted workflows. [Walkthrough](../../docs/TUI.md) · [Focused tests](../../tests/tui/test_workspace.py)
- **Deferred enhancements.** Portal, additional models, external ecosystem integration, a web UI, upstream contributions and broader accessibility contracts. Step 13.2 remains deferred.

Rich 15.0.0 was already in the dependency graph and is now directly declared. The resolution still has 50 packages. The separate pytest environment uses the existing export lock. The packaged benchmark projection carries SHA-256 hashes for the existing Phase 12 reports. Tests check the projection against their published counts. The UI displays the original 10/24 and v2 20/24 dispositions and identifies the reused cases and the stronger deterministic baseline.

## Verified workflows and screen inspection

The installed `.venv/bin/focuswitness tui --run-root /tmp/<temporary>/runs` ran in a real pseudo-terminal at 80×24, 120×36 and 54×22. The driver sent actual key input. libvterm decoded screen cells from the running process and Pillow encoded the captured cells in PNG. Screen content came from the application. The compact pass found that background startup diagnostics could block opening the recording and could push the hosted disclosure below the visible review area. Independent diagnostics and reordered review text resolved both issues. The final capture pass exited 0.

The inspected screens included dashboard and local readiness, investigation setup, consent, cancellation, recorded playback and activity, verdict, side-by-side and stacked comparisons, test preview, evaluation, SDK findings, and invalid-evidence error. The fresh offline replay showed the active replay stage and ended with three candidate focus failures and three reference passes in its new linked run. Key-free tests also exercised evidence inventory, trace and control pages, missing observation data, stable JSON compatibility, and approval and denial.

- 120×36 local diagnostics and dashboard. [Dashboard](screens/dashboard-120.png)
- 80×24 live setup stopped at the real consent prompt. [Hosted disclosure](screens/consent-80.png)
- 80×24 playback of the existing verified recording. [Recorded timeline](screens/timeline-80.png) · [Candidate and reference](screens/comparison-80.png)
- 80×24 new independent replay in sandboxed Chromium. [Fresh offline progress](screens/fresh-replay-progress-80.png)
- 120×36 read-only published metrics. [Evaluation](screens/evaluation-120.png)

The live flow was exercised through the hosted-disclosure prompt and cancellation. The progress screen was exercised during real offline browser work. Provider-event mapping was checked with stored events and unit receipt shapes. Phase 14 sent **zero hosted requests**. The two final fresh replay bundles each passed manifest validation and certified SHA-256 `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce` on their respective build pairs. The archived witness has no SDK observation pages, request starts or token measurements. Its browser traces still show the controls reached by keyboard. Where the adapter lacks request-start or token telemetry, the display marks it unavailable.

## Offline checkpoint

Commands below used Python 3.11.18, the locked local environment, and sandboxed Playwright Chromium. The normal workspace sandbox blocked nested Chromium at first. The approved targeted and release test commands ran outside the workspace sandbox with Chromium's own sandbox enabled and all three provider credential variables removed. The operator's provider approval workflow was never accepted during Phase 14.

```bash
export UV_CACHE_DIR="$PWD/.uv-cache"
export UV_PYTHON_INSTALL_DIR="$PWD/.uv-python"
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY

uv lock --check --offline
uv sync --check --locked --offline
uv pip check --python .venv/bin/python
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check

.venv/bin/python -m pytest -q --tb=short --show-capture=no tests/tui tests/e2e/test_cli_offline.py tests/e2e/test_cli_author.py tests/integration/test_recovery.py tests/integration/test_investigate.py tests/integration/test_evidence.py tests/integration/test_security.py tests/integration/test_publish.py tests/unit/test_intent.py
.venv/bin/python -m pytest -q tests/tui --tb=short --show-capture=no
.venv/bin/python -m pytest -q -m 'not live_model' --tb=short --show-capture=no --junitxml /tmp/focuswitness-phase14-offline.xml
```

| Check | Actual result |
| --- | --- |
| Affected P0 and first TUI pass | 135 passed in 98.59 s, exit 0 |
| Final TUI tests | 22 passed in 27.96 s, exit 0. Includes two genuine offline Chromium runs on the bundled and reordered fixtures. |
| Required offline release checkpoint | 712 passed, 16 live-model checks deselected in 641.62 s, exit 0. JUnit report generated at `/tmp/focuswitness-phase14-offline.xml`. |
| Ruff lint, format and Git whitespace | Exit 0 |
| Offline lock, installed environment and package compatibility | Exit 0, 50 packages |
| Phase 12 and 13 archive comparison | Exit 0, byte-identical tracked artifacts |

The archive comparison was `git diff --exit-code 3db3ee1 -- evidence/phase-12 evidence/phase-13 examples/recorded-run src/focuswitness/resources/cli-assets.zip`. The original and v2 ledger SHA-256 values remain `270ae8d9e6779d236273d887f14062093794732d25b76486f30c73f48e5c51e7` and `abceaa5e5728f2bdb6dbc69839b2347ecad4cbfd3a5c76abfa7cf50e1ebb3f0b`. Both Phase 13 live schema receipts match their published digests. The archived witness was read through the packaged example and remained unmodified.

A focused intermediate check initially reported two test assertion failures because a long temporary export destination wrapped across two terminal lines. The check now reconstructs the displayed path across line breaks, and both approval paths passed in the final focused run. The affected P0 checkpoint preceded the final layout and display-redaction adjustments. The focused run covers those adjustments.

## Phase 14 exit

**14.2 VERIFIED. GO for Phase 15 entry.** The full offline checkpoint ran to completion once. The final focused pass also covered final terminal rendering and credential redaction, the wrapped publication approval, and the additional reordered-pair replay assertion. The Phase 14 work occupied approximately half an hour of the operator session, including the 10-minute, 42-second release checkpoint. Phase 15 clean installation in the project and detached environments, CI, and release-candidate approval remain pending.

## Pre-packaging dashboard refinement

Step 14.2 follow-up on December 16, 2026 IST from `e04e9bc` (about six minutes including focused checks and terminal capture). The Rich dashboard now groups daily actions under **Workspace** and supporting screens under **Resources**. **Quick-start demonstration** opens the verified recording with its recorded-evidence banner. **Project insights** opens the existing evaluation and SDK findings. The verdict screen shows the result and test status. The source path, hashes, and observed controls are available through **Evidence details**, and the standalone comparison and focus trace remain directly accessible.

The existing installed CLI ran in a real pseudo-terminal with the three provider credential variables removed. Local readiness passed. The capture driver used actual arrow, Enter, Escape and number-key input to verify selection, direct quick start, evidence detail navigation, both insights reports and exit. The first narrow-layout check found the Quick start panel below the viewport and the initial focused run had 1 failure. The compact summary brought readiness and quick-start information into view with the entire menu. The final capture pass exited 0. [54×22 dashboard](screens/dashboard-refined-54.png) · [80×24 dashboard](screens/dashboard-refined-80.png) · [120×36 dashboard](screens/dashboard-refined-120.png)

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY
.venv/bin/python -m pytest -q tests/tui -m 'not browser' --tb=short --show-capture=no
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The final focused run passed 22 tests in 3.60 s, with the two existing fresh-browser regression tests deselected. Lint, format and Git whitespace checks exited 0. The captured readiness check launched local Chromium. The walkthrough of the witness used the sealed archive. Zero hosted requests and zero benchmark runs occurred. The scope covered the three TUI presentation modules, focused navigation tests, operator docs and three dashboard captures. The archive, report projections, dependencies and CLI code matched `e04e9bc`. The original 712-check checkpoint above records the previous Phase 14 implementation.

**Step 14.2 remains verified. GO for Phase 15 entry.** Packaging is pending.

## Final presentation pass

This follow-up started from `bd8e5ce`. The Rich/curses workspace now has action descriptions, a bounded saved-run browser, completed recorded summaries, side-by-side comparisons, aligned focus traces, an offline verification pipeline, and a compact verified evidence inventory. Detailed per-build timestamps, observed controls, paths and hashes are available as secondary actions. The browser validates up to six UUID-named runs from the first 256 entries. It skips symlinks and checks each selected run again through the trusted validator before opening it. Missing manifests and failed seal validation have distinct labels.

At 80×24 I exercised the saved-run list with a verified bundle, an incomplete directory, and a deliberately invalid manifest. I inspected the completed summary, stepped and restarted playback, checked the aligned trace and full timestamps, and opened the inventory and hash screens. At 120×36 I inspected the candidate/reference verdict and ran an actual offline Chromium verification through the certified result. The archived witness recorded `Space` on the Cancel button. Its first focus divergence appears at the closed-dialog stage, before the final assertion. The recording has unavailable SDK observations and provider data.

- [Recorded summary at 80×24](screens/recorded-summary-80.png)
- [Aligned focus trace at 80×24](screens/aligned-trace-80.png)
- [Build comparison at 120×36](screens/comparison-120.png)
- [Fresh offline progress at 120×36](screens/offline-progress-120.png)

The capture pass exited 0. The separate focused runs used the existing environment, with provider credentials removed. Test selections and counts follow.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY
.venv/bin/python -m pytest -q tests/tui tests/integration/test_evidence.py tests/e2e/test_cli_offline.py -k 'not evaluate' -m 'not browser' --tb=short --show-capture=no
.venv/bin/python -m pytest -q tests/tui tests/e2e/test_cli_offline.py -m browser --tb=short --show-capture=no
.venv/bin/python -m pytest -q tests/tui -m 'not browser' --tb=short --show-capture=no
```

The first focused pass identified wrapped trace rows and display assertions that still expected the older dialog and timestamp labels. The trace columns were tightened and the assertions were corrected. The combined key-free TUI, evidence and CLI run passed 48 checks with seven deselected in 4.84 s. The sandboxed Chromium TUI and CLI selection passed six checks with 28 deselected in 54.13 s. A final pass over the adjusted terminal labels and telemetry summary passed 25 TUI checks with two browser tests deselected in 3.92 s. All three commands exited 0, as did Ruff lint, formatting and Git whitespace checks. The original full Phase 14 suite remains recorded above. The updated presentation used the existing Rich dependency and sent zero hosted requests. Phase 15 packaging and the next comprehensive checkpoint are pending.

**Step 14.2 remains verified. GO for Phase 15 entry.** The operator authorized a presentation-only follow-up. The Phase 15 release checkpoint and packaging remain pending. The saved-run limits and trace-matching rules are presentation choices. Unmatched trace events stay visible, and the timestamp view preserves each original event sequence.

## New investigation wizard

This follow-up started from `8214fe2`. Rich and curses render descriptive sources, wrapped input next to its question, a hosted-disclosure decision, and a human-readable intent table. The existing CLI intent loop receives the same affirmative, negative, and JSON correction inputs through presentation callbacks. Its validation, consent persistence, and exploration gate still govern the workflow. Guided fields cover the canonical subject contexts, dismissals and focus destinations. Advanced edits submit changed fields only. Back navigation retains entered inputs and closes a pending run using the existing cancellation workflow.

### Actual terminal inspection

I drove the installed TUI in a real pseudo-terminal at 80×24 and 120×36. The recorded checks covered the source menu, wrapped complaint, F2 booking shortcut, optional reference prompt, backward input navigation, valid and invalid case paths, hosted disclosure, structured intent, individual field editing, and advanced JSON. Both inspected review flows used supplied drafts. I authorized the disclosure to open those review screens and cancelled before exploration. Zero hosted inference requests occurred.

- [Source selection at 80×24](screens/setup-source-80.png) · [Wrapped complaint at 80×24](screens/setup-complaint-80.png)
- [Hosted disclosure at 80×24](screens/setup-disclosure-80.png) · [Expected behavior at 80×24](screens/setup-intent-80.png)
- [Invalid case path at 120×36](screens/setup-case-error-120.png) · [Advanced JSON at 120×36](screens/setup-advanced-120.png)

### Focused regression checks

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY
.venv/bin/python -m pytest -q tests/tui tests/e2e/test_cli_author.py tests/integration/test_security.py tests/unit/test_intent.py -m 'not browser and not live_model' --tb=short --show-capture=no
```

The first combined run passed 52 checks and hit eight loopback socket permission failures in the workspace sandbox. The approved key-free retry passed **60 checks**, with four deselected, in 10.59 s. The standalone final-layout run passed **28 TUI checks**, with two browser tests deselected, in 4.11 s. The pseudo-terminal driver exited 0. Tests covered default denial, explicit consent, a simulated drafting failure, invalid corrections, advanced edits, and the immutable confirmation record. The comprehensive checkpoint and packaging remain pending for Phase 15.

After the help-navigation adjustment, the four focused wizard checks passed in 0.74 s. Step 14.2 remains verified. Phase 15 is ready to start when authorized.

## Live terminal corruption repair

**Step 14.2 follow-up, December 16, 2026 IST.** The operator reported a corrupted live terminal on clean base `5034230`. A synthetic background investigation through the same curses driver reproduced the defect offline. The baseline PTY received five injected messages from OpenMinion logging and direct Python stdout/stderr. A terminal emulator showed log text in the live view and overwriting the footer and navigation in the result view even after the worker finished. The same reproduction after the repair emitted zero injected messages and exited 0.

The CLI worker's `StringIO` only receives output written through the parser and CLI session. OpenMinion's `APIRuntime.from_config_path` calls `api/core/infrastructure.py:build_runtime_infrastructure`, which invokes `base/logging.py:configure_logging` in default mode. With an empty root logger, the SDK uses `basicConfig` to install a stderr handler at its configured level. With handlers present, it changes their levels, formatters and filters. Existing handlers can retain references to the original terminal streams. This accounts for the gateway, storage, SQLite and runtime messages. Separate direct-output paths include the SDK audit-sink failure fallback to `sys.stderr` and the Playwright driver's subprocess stderr, which uses the current Python stderr's file descriptor. The injected direct writes and driver-style stderr output model those paths. Fixture server processes, detached pytest and the readiness probe already use explicit output destinations.

The physical display was changed behind ncurses' back. Unchanged signatures skipped refresh. On a changed signature, `erase` reset the window buffer, while ncurses' differential refresh still trusted its stale physical-screen model. The inspected layouts showed the overlap came from external output persisting in those cells. The repair leaves the layout intact. The interactive command suppresses raw logs and discards Python console output without replacing file descriptors 1 and 2. A temporary null root handler protects existing handler configuration. Streams, handler identity and logger levels are restored after cancellation and worker joins. Structured progress, failure reasons and evidence remain available. `clearok` forces a physical repaint at view, stage and size changes. Same-view updates retain differential refresh.

Visual inspection used real PTY output decoded with the existing libvterm capture tool. At 120×36 exploration displayed its structured provider-request event. At 80×24 the resized verification view kept metrics, activity and keys in their own rows. The final verdict removed the earlier activity panel and kept navigation intact. At 54×22 the verdict wrapped inside its panel and the compact navigation stayed visible. The test used synthetic provider activity and stored verification data. [Verification capture](screens/terminal-isolation-verification-80.png) · [Verdict capture](screens/terminal-isolation-result-80.png)

### Operator's manual live witness

`focuswitness inspect --json "$MANUAL_RUN"` exited 0 through the existing manifest verifier. It reported recorded mode `live`, Gemini `gemini-3.5-flash-lite`, verdict `WITNESSED`, and test status `verified`. The candidate failed the designated final focus check three times and the reference passed three times. The original manifest SHA-256 was stable across inspection and the verifier accepted all listed file digests, including the standalone test and detached receipts. The manual run was read in place. Private bundle files and receipts remain local.

### Verification and gate

The changed implementation is in `src/focuswitness/tui/app.py` and `src/focuswitness/tui/terminal.py`. The PTY regression cases exercise consent, intent review, live activity, independent verification, results, cancellation, worker error and terminal mode restoration. They use the real CLI-to-worker path, installed SDK logging setup, retained stderr/stdout handlers, a child process writing to driver-style stderr, structured diagnostic and evidence events, and terminal resize signals. The harness checks the cursor/screen reset, physical clears, absence of old activity in the result repaint, and plain and JSON output after interactive exit. A separate exception check covers logging restoration. [PTY regression tests](../../tests/tui/test_terminal.py)

Targeted commands used the existing local environments, with provider credentials removed. The browser checks used the existing sandboxed Chromium installation.

```bash
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
.venv/bin/python -m pytest -q --tb=short --show-capture=no tests/tui/test_terminal.py
.venv/bin/python -m pytest -q tests/tui --tb=short --show-capture=no
.venv/bin/python -m pytest -q --tb=short --show-capture=no tests/e2e/test_cli_offline.py tests/integration/test_gemini.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The final PTY and logging regression pass returned 4 passed in 3.52 s, exit 0. The full TUI directory returned 34 passed in 51.11 s, exit 0, including the PTY cases and independent Chromium replay. The CLI and synthetic Gemini checks returned 41 passed in 176.19 s, exit 0, from the approved host run with Chromium sandboxing enabled. Two restricted attempts reported failures in browser cases and were interrupted with exit 130 after the successful host run. The full repository suite was left to the release gate.

Ruff lint, Ruff format and Git whitespace checks exited 0. The archived Phase 12 and 13 evidence and bundled recording showed zero Git differences. The repair also updated `docs/TUI.md`, `docs/DECISIONS.md` and `PROGRESS.md`, and added the two synthetic screen captures above. Elapsed effort was approximately 12 minutes.

The output boundary covers the supported interactive runtime and its configured subprocesses. A process writing directly to the controlling terminal or to inherited descriptors outside those launch paths could still disturb the terminal. The corrected code was verified offline. No hosted requests or benchmark trials were run for this repair. **GO for Step 15.1 entry.** Phase 15 remains unstarted.

## Descriptor-level terminal isolation

**Step 14.2 follow-up, December 16, 2026 IST.** The Team Access Management run exposed the gap in `12a5e6d`. That commit replaced Python stream objects while leaving the terminal's file descriptors attached. Injecting a native stderr write and a subprocess write on inherited stdout reproduced the leak in the real PTY. The original incident has no raw terminal transcript for attributing individual writes.

Interactive CLI jobs now start in separate sessions with stdin, stdout and stderr on the null device. The terminal process keeps its streams and logging configuration. A private socket carries trusted application progress, responses, cancellation and the final result. It is closed to inheritance by downstream browser and SDK processes. The CLI workflow still owns evidence, provider scope, cancellation and verification. The TUI's drafting review shows the sanitizer's diagnostic category and the receipt's HTTP status when available. The provider-unavailable verdict explicitly leaves the complaint unresolved.

The original Team Access Management bundle passed read-only manifest verification before and after the work. It contains one HTTP 503 receipt for drafting, a human-confirmed intent, and one HTTP 503 receipt for exploration. It records `INCONCLUSIVE/provider-unavailable`. The manifest digest stayed stable, and verification accepted the six recorded payloads. No original bundle files or receipts were rewritten.

An early test harness intercepted HTTP in the drafting interpreter alone. The existing multiprocessing spawn path for exploration escaped that intercept three times and received HTTP 400 from the Gemini endpoint using a dummy credential and the synthetic booking fixture. Those checks were stopped. The corrected harness installs the synthetic transport and a loopback-only DNS and socket guard in both interpreters before the SDK runs. The custom investigation and its credentials were excluded from all tests.

### Verification

The PTY has a real controlling terminal. The fixture checks the detached worker cannot open it and injects SDK logs, Python writes, native descriptor writes and inherited child output. It also checks worker error, cancellation, resize, restoration, and subsequent plain and JSON CLI output. The HTTP cases use actual OpenMinion, sandboxed Chromium and a synthetic HTTP transport. The HTTP 200 case sealed WITNESSED after seven HTTP 200 receipts, three candidate focus failures, and three reference passes. The HTTP 503 case showed `http-503 · HTTP 503`, accepted manual intent correction, and sealed `INCONCLUSIVE/provider-unavailable` after exactly one drafting and one exploration request. Both bundles passed manifest verification.

```bash
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
.venv/bin/python -m pytest -q --tb=short --show-capture=no tests/tui/test_terminal.py
.venv/bin/python -m pytest -q --tb=short --show-capture=no -m 'not browser' tests/unit/test_intent.py tests/e2e/test_cli_author.py tests/tui/test_workspace.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The final guarded PTY pass returned 5 passed in 60.54 s, exit 0. The affected offline CLI, intent and workspace pass returned 49 passed and 3 deselected in 9.37 s, exit 0. Lint, format and whitespace checks exited 0. Benchmark archives, the bundled recording and dependency files showed zero Git differences. The corrected runs made no hosted requests. The change adds `src/focuswitness/tui/worker.py`, updates interactive orchestration and status presentation, and extends intent and PTY tests. Elapsed effort was approximately 13 minutes. **GO for Step 15.1.** Phase 15 remains unstarted.
