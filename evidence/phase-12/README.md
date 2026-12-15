# Phase 12 verification

Started from `1c27e41` on December 15, 2026 (IST). The operator explicitly authorized proceeding with the historical Step 5.2 Groq matrix and Step 6.2 hidden-Cancel live case incomplete. The benchmark uses the selected Gemini profile in place of Groq. [Historical gaps](../phase-11/gemini-recovery.md#earlier-live-gates) · [Evaluation protocol and budget](../../docs/EVALUATION.md)

The initial development smoke exposed a duplicate seal after the production verifier had already finalized a run. The eight attempt rows were retained in the private first-run ledger. The terminal projection reported `state-conflict` after certification. Browser and SDK receipts confirmed that Arm B used one tool-free request and Arm C used the signed two-tool path with synthetic provider replies. The corrected smoke uses a fresh ledger.

## Step 12.1 development results

Executed the documented `evaluate --manifest cases/dev/manifest.json --profile examples/gemini.json --repetitions 1 --seed 17 --mock` with the three provider credentials removed, the project Chromium and the separate export interpreter. Exit 0. The corrected schedule reconciled eight finished attempts, zero failed, and zero unrun in 223.02 seconds from first claim to last recorded result. Arm A used real browser observation and deterministic authoring. Arms B and C used synthetic provider responses with actual OpenMinion and Chromium. Each arm passed both original-layout dispositions, and each reproduced its original witness using the identical file on the reordered pair. Arm A also passed both separate reordered authoring trials. The observed initial view hashes agreed across arms for both reports. [Raw ledgers and sealed runs](dev-mock.zip) · [Per-case results](dev-mock-summary.md)

The synthetic transport recorded two B requests and ten C requests. Synthetic usage was 1,200 input and 300 output-plus-thinking tokens, including 36 synthetic thinking tokens. Genuine hosted usage and expenditure were zero. The current scorer recomputed the arm and case aggregates from the archived raw ledger and sealed runs. The development sensitivity projection found two name matches without row context and one with context on both cases. The first page and complete observed pages gave the same match count. Ignoring the reference would have raised no additional mismatch among these two cases. These are development controls and provide no model performance evidence.

The implementation adds `baselines.py`, the benchmark scheduler and ledger, the static layout control, the evidence auditor and scorer, and the synthetic development transport. It connects the evaluation CLI to those modules, extends existing SDK and browser receipts with bounded benchmark telemetry, and adds integration and metrics tests. Shared replay and certification remain responsible for verdicts. The checked corpus, fixture sources, provider profile, template and package locks retain their baseline bytes.

## Step 12.2 held-out status

The prospective protocol uses all six cases, all three arms, seed 17, both A layouts, and one fixed repetition for each model arm. The operator explicitly directed keeping Phase 12 offline. There were zero held-out attempts and zero Gemini requests, tokens, or API spend. No held-out labels were read for scoring and no comparative claim is available. [24 scheduled unrun attempts](heldout-schedule.json) · [Execution budget](../../docs/EVALUATION.md#prospectively-reduced-held-out-protocol)

## Offline checkpoint and gate

The affected regression checkpoint ran with hosted credentials removed, pytest plugin autoload disabled, project Chromium and the export-only interpreter. It passed 176 tests and found one stale CLI test assertion for a malformed stored protocol, with no skips or errors. Exit 1 in 429.69 seconds. The implementation correctly returned exit 7 with an invalid-input diagnostic for the damaged protocol. After correcting the expectation, that test and the adjacent planning CLI test passed, exit 0 in 2.93 seconds. This verifies all 177 distinct selected checks across the checkpoint and retest without repeating the previous full suite. The A/B/C wrong-focus controls each returned `INCONCLUSIVE/different-mismatch` at the final stage without generating a file. [Checkpoint JUnit](offline-junit.xml)

```bash
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" \
  FOCUSWITNESS_EXPORT_PYTHON=/tmp/focuswitness-step81-export/bin/python \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no -m 'not live_model' \
  tests/integration/test_benchmark.py tests/unit/test_metrics.py tests/unit/test_corpus.py \
  tests/unit/test_state.py tests/integration/test_gemini.py tests/integration/test_investigate.py \
  tests/integration/test_tools.py tests/integration/test_recovery.py tests/integration/test_exposure.py \
  tests/integration/test_security.py tests/export/test_detached.py tests/e2e/test_cli_offline.py

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no \
  tests/unit/test_state.py::test_cli_help_json_and_usage_errors \
  tests/e2e/test_cli_offline.py::test_evaluate_freezes_the_requalified_inventory_without_execution
```

Ruff lint, format, and Git whitespace checks exited 0. `uv lock --check --offline` and `uv pip check --python .venv/bin/python` checked the existing 50-package environment. The pinned corpus v2 verifier checked both development and six held-out manifests against `a1df3012cee1aca01af522e40bbf98940b6a7ccaac47b3af4e98a17de0e505d3`. The layout transform produced a distinct snapshot for each of the twelve held-out builds, changing only the entry document's layout. The checked-in corpus, fixtures, provider profile, package locks and templates have their baseline bytes. New lines and files were screened for credential patterns, and archived evidence also excluded signed model parts. The offline work took about 40 minutes elapsed.

**Step 12.1 verified offline. Step 12.2 incomplete. NO-GO for Phase 13.** The next permitted gate is a separately authorized free-tier execution of the frozen 24-attempt schedule, followed by audit and scoring. The historical live gaps remain open under their original overrides.
