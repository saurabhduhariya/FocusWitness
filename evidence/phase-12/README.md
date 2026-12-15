# Phase 12 verification

Started from `1c27e41` on December 15, 2026 (IST). The operator explicitly authorized proceeding with the historical Step 5.2 Groq matrix and Step 6.2 hidden-Cancel live case incomplete. The benchmark uses the selected Gemini profile in place of Groq. [Historical gaps](../phase-11/gemini-recovery.md#earlier-live-gates) · [Evaluation protocol and budget](../../docs/EVALUATION.md)

The initial development smoke exposed a duplicate seal after the production verifier had already finalized a run. The eight attempt rows were retained in the private first-run ledger. The terminal projection reported `state-conflict` after certification. Browser and SDK receipts confirmed that Arm B used one tool-free request and Arm C used the signed two-tool path with synthetic provider replies. The corrected smoke uses a fresh ledger.

## Step 12.1 development results

Executed the documented `evaluate --manifest cases/dev/manifest.json --profile examples/gemini.json --repetitions 1 --seed 17 --mock` with the three provider credentials removed, the project Chromium and the separate export interpreter. Exit 0. The corrected schedule reconciled eight finished attempts, zero failed, and zero unrun in 223.02 seconds from first claim to last recorded result. Arm A used real browser observation and deterministic authoring. Arms B and C used synthetic provider responses with actual OpenMinion and Chromium. Each arm passed both original-layout dispositions, and each reproduced its original witness using the identical file on the reordered pair. Arm A also passed both separate reordered authoring trials. The observed initial view hashes agreed across arms for both reports. [Raw ledgers and sealed runs](dev-mock.zip) · [Per-case results](dev-mock-summary.md)

The synthetic transport recorded two B requests and ten C requests. Synthetic usage was 1,200 input and 300 output-plus-thinking tokens, including 36 synthetic thinking tokens. Genuine hosted usage and expenditure were zero. The current scorer recomputed the arm and case aggregates from the archived raw ledger and sealed runs. The development sensitivity projection found two name matches without row context and one with context on both cases. The first page and complete observed pages gave the same match count. Ignoring the reference would have raised no additional mismatch among these two cases. These are development controls and provide no model performance evidence.

The implementation adds `baselines.py`, the benchmark scheduler and ledger, the static layout control, the evidence auditor and scorer, and the synthetic development transport. It connects the evaluation CLI to those modules, extends existing SDK and browser receipts with bounded benchmark telemetry, and adds integration and metrics tests. Shared replay and certification remain responsible for verdicts. The checked corpus, fixture sources, provider profile, template and package locks retain their baseline bytes.

## Step 12.2 prospective checkpoint

The prospective protocol uses all six cases, all three arms, seed 17, both A layouts, and one fixed repetition for each model arm. The operator initially directed keeping Phase 12 offline. That checkpoint contained zero held-out attempts and zero Gemini requests or tokens. The committed file preserves the prospective ledger. [24 scheduled attempt IDs](heldout-schedule.json) · [Execution budget](../../docs/EVALUATION.md#prospectively-reduced-held-out-protocol)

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

**Offline checkpoint decision.** Step 12.1 was verified offline. Step 12.2 required separate authorization to run the frozen 24-attempt schedule on the free tier. The historical live gaps remain open under their original overrides.

## Step 12.2 live preflight and recovery

The operator authorized the prospective schedule on December 15, 2026 (IST) using the existing billing-disabled Gemini project. The pristine executable schedule was preserved under the Step 12.1 temporary directory, while the documented checkout path was absent. The original protocol and empty ledger were copied to the documented path before execution. No schedule was generated. The protocol SHA-256 is `9d5e3956b8cf1200f87510e4ea549f44d617469ebfafce31baa63215b26bd436`. Every ID and ordered arm/layout assignment matched the committed prospective ledger. The frozen commit `1c51f2a600a5130cabd80cd1a6e1084053fcf6c9`, source digest, Gemini profile digest, corpus v2 freeze and split digests, all six input and pair digests, and host fingerprint passed the key-free preflight. [Executable protocol](heldout-r1/protocol.json)

The frozen host used Linux x86-64, an AMD Ryzen 5 5600H with 12 logical CPUs, 7,608,307,712 bytes RAM, CPython 3.11.18, OpenMinion 0.1.26, Playwright 1.66.0 and sandbox-enabled Chromium 160.0.8195.19. The key-free launch inside the command sandbox failed with `shutdown: Operation not permitted` (exit 1). A host launch kept the Chromium sandbox enabled and started a fresh context in 0.903 s (exit 0). The SDK spaces request starts by 16 s. Seven gaps consume 112 s at the eight-request cap, leaving 68 s within the 180 s authoring deadline for startup and provider/browser work that extends beyond those gaps. The guarded browser paths have a 10 s cap, and shared verification runs after the authoring deadline. The budget can accommodate the scheduled pacing and browser work under ordinary latencies. A slow or unreachable provider can still exhaust it. Cross-investigation cooldown runs outside the authoring deadline. The frozen timing, request caps and parallelism were kept.

The first launch used the documented checkout resume path. The first Arm A trial produced a candidate final-focus failure and a passing reference but returned `integrity-error` while sealing. In a disposable copy, sealing on the workspace filesystem reproduced `Observation file disagrees with the recorded observations`. The same copied payload sealed on the temporary filesystem without browser or inference work. The two orderly interrupts cancelled the in-flight turns. The seal path converted their terminal states to integrity errors and the runner advanced, so the writer was stopped with SIGTERM (exit 143). The durable ledger contained four terminal errors and one open claim. A byte-identical copy of its protocol, ledger and run files was verified on the temporary filesystem. The same resume command used that directory, recorded the open claim as interrupted, and skipped all five claimed IDs. The remaining 19 IDs had a maximum of 45 provider requests. The two model IDs in the initial workspace segment reserved at most nine, keeping the combined bound at 54 even where the receipts were unavailable.

A key-free filesystem probe opened a disposable directory and listed it through the open descriptor, created a new file, then listed it again through the same descriptor. The workspace Btrfs descriptor omitted the new name while a fresh open saw it. The same descriptor on tmpfs saw the new name. This reproduced the stale directory inventory that caused the sealer to miss `observations.jsonl` after its first capture.

## Step 12.2 audit and gate

From 19:03:06 to 19:29:42 IST, the writer recorded 24 unique claims and 24 terminal rows in frozen order. Zero IDs were unrun. The resumed CLI reported `OK (benchmark-accounted)` with `Paused false` and exited 0. Nineteen scheduled attempts have valid seals and three additional linked bundles contain the unchanged tests evaluated on reordered build pairs. The other five scheduled attempts have original partial evidence. The ledger SHA-256 is `270ae8d9e6779d236273d887f14062093794732d25b76486f30c73f48e5c51e7`. The reviewed run archive contains 255 files across 27 run directories and has SHA-256 `8760438501dad9964ef29ebdb25425e72aed3cbd2f3e3149857bcaf88cc899f0`. The archive includes run evidence for cancelled, timed-out and incomplete attempts. It excludes private SDK logs and transient runtime state. The archive passed a byte-for-byte round trip, a credential-pattern and literal-key scan, and a scan for raw Gemini signature fields. [Ledger](heldout-r1/attempts.jsonl) · [Run archive](heldout-r1/runs.zip)

| Case | Independent audit of failures and controls |
|---|---|
| h1 wrong row | Both Arm A layouts reproduced the intended focus mismatch and obtained detached exit codes `[1, 1, 1, 0, 0, 0]`. Both failed the evidence seal and receive no credit. The B and C logs ended in cancellation with no wire receipt. Their ledger rows preserve the ensuing seal errors. |
| h6 unreachable | The original Arm A claim was interrupted. Its reorder selected the intended control and recorded `dialog-not-open` at the opening guard. B and C timed out without wire receipts. C's inconclusive timeout does not satisfy the expected guard. |
| h2 alternative dismissal | A and B independently reached the same mismatch and passing reference. Each certified one byte-identical file across both layouts. A's separate reordered authoring also witnessed. C selected the correct target and returned from both browser tools. Its fourth call returned HTTP 503, leaving no certified result. |
| h3 grouped context | A witnessed in both layouts and the original file passed unchanged on the reordered pair. B and C timed out with no wire receipts. |
| h4 clean crowded | Both A layouts recorded passing candidate and reference replays and generated no regression test. B received HTTP 503 on its single request. C selected the correct control and both browser tools returned. Its sixth call returned HTTP 503 before a certifiable decision. |
| h5 ambiguous duplicate | Both A layouts recorded `NEEDS_CLARIFICATION/ambiguous-subject` with no generated test. C completed observation before its second call returned HTTP 503. B timed out with no wire receipt. |

The 10 correct dispositions comprise five witnesses, two clean controls, two ambiguity controls and one unreachable control. The 14 unsuccessful rows comprise four seal failures, one interrupted claim, five timeouts and four provider-unavailable outcomes. All 12 attempted negative controls across the four arm/layout groups stayed free of false witnesses. No witness selected the wrong target. Original-view comparison found no hash mismatch among observable views. The matching views cover all three arms on h2, h4 and h5, two arms on h3, one arm on h6 and no sealed view on h1. [Recomputed metrics](heldout-r1/summary.json) · [Per-attempt audit](heldout-r1/audit.json)

The 14 observed requests returned ten HTTP 200s and four HTTP 503s. B recorded 2 requests and C recorded 12. B reported 2,703 input and 67 output tokens. C reported 23,588 input and 652 output tokens. The 10 metered responses reported zero thinking tokens. The known total is 27,010 tokens. The HTTP 503 responses did not report token usage. Two cancelled and five timed-out model trials produced no receipts. One passive observation of a stalled turn showed a pending TCP handshake on port 443. The evidence cannot determine the provider-side request or usage totals for every attempt. There was no observed HTTP 429 or retry metadata. The use of one model, the billing-disabled project, the frozen request caps, the 16-second pacing and sequential cooldown were preserved.

The key-free `tests/unit/test_metrics.py` check passed 2 tests in 0.52 s (exit 0). The independent key-free Chromium case truth check passed all 6 held-out tests, with 27 deselected, in 26.06 s (exit 0). It checks the frozen candidate and reference against the independently recorded outcome and focus identity across fresh browser contexts, including applicable reorder controls. The frozen summarizer exited 0. The independent audit first rejected the representation of wire receipts as Python tuples versus JSON arrays (exit 1). After comparing canonical JSON values, the audit exited 0 and verified every sealed run, all three linked reorder runs, every unsuccessful attempt, the archived partial receipts, and the published ratios. Fresh extraction reproduced `summary.json`, `summary.md` and `audit.json` byte for byte. Ruff lint, Ruff format checks on 110 files and Git whitespace checks exited 0. The frozen source, cases, fixtures, Gemini profile and locks matched `1c51f2a` byte for byte. [Audit program](audit.py)

**NO-GO for Phase 13.** The full schedule reconciles and all ratios are reproducible. The seal failures and interrupted claim leave required observations missing. Provider failures further limit the comparison. Arm A has the strongest observed results and neither model arm supports a superiority claim for the interactive workflow. The next permitted work is a separately scoped, key-free storage-seal investigation on development evidence. Any new held-out trial requires a separately authorized protocol and retention of this ledger.

### Reproduce the checks without inference

From the checkout root, use the installed locked runtime. Extract to a new temporary directory so recomputation uses the archived raw receipts.

```bash
snapshot=$(mktemp -d)
record=evidence/phase-12/heldout-r1
cp "$record/protocol.json" "$record/attempts.jsonl" "$snapshot/"
.venv/bin/python -m zipfile -e "$record/runs.zip" "$snapshot"

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --summarize "$snapshot"
cmp "$snapshot/summary.json" "$record/summary.json"
cmp "$snapshot/summary.md" "$record/summary.md"
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/python evidence/phase-12/audit.py "$snapshot" "$snapshot/summary.json" \
  > "$snapshot/audit.json"
cmp "$snapshot/audit.json" "$record/audit.json"

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -q tests/unit/test_metrics.py
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no \
  tests/browser/test_fixture_truth.py -k 'sealed_corpus_truth_in_fresh_browser_contexts and not dev'
```
