# Phase 12 reliability recovery

Recovery started on December 16, 2026 (IST) from `24bd261`. It uses disposable development data and the existing Gemini 3.5 Flash-Lite profile. The original Step 12.2 gate remains NO-GO for Phase 13. [Original ledger and audit](README.md#step-122-audit-and-gate)

## Evidence sealing and interruption

The key-free probe enumerated a private directory, created a new file, then enumerated it again. On workspace Btrfs the retained descriptor still listed only the first file. A fresh descriptor listed both. On tmpfs both listings saw the new file. Applying the former enumeration behavior to a disposable run on Btrfs reproduced `Observation file disagrees with the recorded observations` and left the run without a manifest. The corrected sealer included and verified `observations.jsonl` on Btrfs and tmpfs. Both probes exited 0 after checking their expected outcomes.

`_storage.py` opens `.` relative to the pinned directory descriptor for each inventory and checks the reopened directory identity. `evidence.py` uses that inventory for the run and its allowed subdirectories. Existing no-follow opens, traversal and permission checks, per-file bounds, sealed payload checks, and manifest digest comparisons still apply. A deterministic test simulates stale inventory even on filesystems that normally refresh it.

`benchmark.py` recognizes cancellation from the durable event log, and tracks SIGINT while a claimed trial runs so an SDK or cleanup failure cannot hide it. The failed-seal and absorbed-SIGINT regressions check that a cancelled row receives no witness credit, partial evidence survives, the scheduler pauses, and resume appends records only for previously unstarted IDs. A separately linked cancelled reorder pauses scheduling with zero portability credit. `benchmark_metrics.py` verifies the cancelled reorder against its seal.

## Gemini timeout diagnostics

`sdk.py`, `contracts.py`, `investigate.py` and `baselines.py` record allowlisted diagnostic categories and request indices. A request start is persisted before the HTTP client handoff. It marks a client-side attempt. HTTP status and provider usage remain in the existing wire receipts. The benchmark applies the inter-investigation cooldown when a request start survives without a response.

| Observation | Meaning |
|---|---|
| DNS failure | The exception chain contains a resolver error. |
| Connection failure or timeout | The transport failed before a known TLS handshake. A connect timeout without a resolver exception can include DNS time. |
| TLS failure or timeout | The exception identifies TLS or the HTTP transport reported that the handshake had begun. |
| Read timeout | The HTTP client timed out reading headers or the body. A status already received remains available. |
| HTTP 503 | The provider returned service unavailable. |
| SDK timeout | OpenMinion returned or raised a turn timeout. |
| Investigation deadline | The application enforced its authoring deadline, including its supervision of the interactive worker. |
| User cancellation | The SDK, supervisor or benchmark observed operator cancellation. |

The installed OpenMinion 0.1.26 agent passes a timeout and cancellation event to its turn runner. The Gemini adapter uses the pinned HTTPX and httpcore synchronous client path. The trace callback reads only the phase name. Persisted diagnostics exclude exception messages, URLs, headers, prompts and raw provider responses. Gemini transport failures and HTTP 503 end the turn without provider retries or fallback. The original seven model trials without HTTP receipts still have unknown provider-side request counts. Starts in future logs cannot establish provider acceptance or token usage.

## Offline verification

- The targeted offline host suite passed **87 checks** in 205.08 seconds, exit 0. It covered `test_evidence.py`, `test_recovery.py`, `test_benchmark.py`, `test_security.py`, `test_gemini.py`, `test_metrics.py`, and `test_wrong_opener_aborts_before_activation`. All three arms rejected the wrong-failure control at the final stage. The browser and grounding checks rejected a wrong opener or target. An earlier restricted-runner test process stalled and was stopped after the host suite passed, exit 143.
- Three focused checks passed in 13.45 seconds, exit 0. They verified cooldown after an unanswered request start, retention of HTTP 200 during a body-read timeout, and the supervised deadline diagnostic. Two storage checks passed in 0.04 seconds, exit 0, including a path replacement with a symlink while a descriptor pins the original directory. Ruff lint and format and Git whitespace checks exited 0.
- The workspace Btrfs mock run and summary each exited 0. All eight scheduled attempts reconciled in 181.144 seconds. All eight original and reordered authoring bundles sealed, plus three linked same-byte reorder bundles. The scorer recorded four expected witnesses and four clean controls. Each model arm preserved the assigned witness and clean decisions. B used two synthetic tool-free requests and C used ten synthetic requests with its assigned browser tools. The raw run is under `.runtime/phase12-recovery.FHLySr/dev-mock` with ledger SHA-256 `f67b6dfefcc40e5891ab736b011e085fa45a6efbd015b40271be6f3add0799ae`. The mock run used the verified source digest `c650186ffd5551658a7acbf99e6bd3c81794a0dcc973a94fed9b38f7f0c4c771`.
- The original held-out archive, schedule, cases and fixtures matched `24bd261`. The archived ledger SHA-256 is `270ae8d9e6779d236273d887f14062093794732d25b76486f30c73f48e5c51e7` and the run archive SHA-256 is `8760438501dad9964ef29ebdb25425e72aed3cbd2f3e3149857bcaf88cc899f0`. A fresh extraction reproduced both summaries and the independent audit byte for byte. Recovery generated **zero hosted requests**.

The workspace mock used the locked export interpreter restored from the local cache and the existing Chromium installation. The commands below use a fresh workspace output folder.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
mkdir -p .runtime
scratch=$(mktemp -d "$PWD/.runtime/phase12-recovery.XXXXXX")
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --manifest cases/dev/manifest.json \
  --profile examples/gemini.json --repetitions 1 --seed 17 --mock --out "$scratch/dev-mock"
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --summarize "$scratch/dev-mock"
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no -m 'not live_model' \
  tests/integration/test_evidence.py tests/integration/test_recovery.py tests/integration/test_benchmark.py \
  tests/integration/test_security.py tests/integration/test_gemini.py tests/unit/test_metrics.py \
  tests/browser/test_replay.py::test_wrong_opener_aborts_before_activation
```

**GO for requesting authorization for the two development investigations.** The offline recovery used about nine minutes of elapsed time in the resumed session. The hosted qualification and any follow-up reliability evaluation remain pending.

## Minimal live development qualification

The operator authorized both investigations on December 16, 2026 (IST). The frozen schedule uses `dev-01`, the alternate export interpreter and sandboxed Chromium on the workspace filesystem. The case has a previously confirmed, reproducible candidate-only mismatch. The `--dev-case` option in `cli.py` selects one frozen development case so the plan has exactly two scheduled IDs. Held-out schedules still require the full held-out split.

| Investigation | Request cap | Requested output and thinking ceiling | Acceptance |
|---|---:|---:|---|
| Arm B, one-shot | 1 | 768 | One HTTP 200, tool-free provider request, grounded plan, passing independent reference, and sealed candidate-only mismatch at the final focus assertion. |
| Arm C, interactive author | 8 | 6,144 | Bounded Gemini requests, actual observation and keyboard-prefix tool returns, grounded plan, passing independent reference, and sealed candidate-only mismatch at the final focus assertion. |

The combined ceiling is nine requests and 6,912 requested output-plus-thinking tokens. Input usage is metered when Gemini reports it. The current protocol has no separate numeric input-token cap. Each author has 180 seconds. Individual HTTP operations are capped by the 60-second provider configuration and remaining time when dispatched. The 16-second C request interval and cross-investigation cooldown apply. Independent browser replays and the detached checks follow authoring. Each passing arm must certify its exact test bytes on both original and reordered pairs. A timeout, terminal provider error, missing required receipt or missing seal fails qualification. A 429 pauses the schedule. A seal or accounting discrepancy blocks the qualification gate.

From the recovery checkout root, the first command is key-free and freezes the new plan. The second command is the live command for after explicit authorization. Make the existing billing-disabled `GEMINI_API_KEY` available in a private shell before the live command. Use the same environment and source commit for planning and execution.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
mkdir -p .runtime

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --manifest cases/dev/manifest.json \
  --profile examples/gemini.json --dev-case dev-01 --arms B,C --repetitions 1 \
  --seed 17 --plan-only --out .runtime/phase12-dev-live-v1

env -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --resume .runtime/phase12-dev-live-v1 \
  --profile examples/gemini.json --live
```

### Live qualification result

**Both investigations passed.** The verified schedule ran from `f506921` on workspace Btrfs using the billing-disabled Gemini project. It reconciled two scheduled and two terminal attempts with zero unrun, and the CLI exited 0. Both arms selected the requested control and independently verified the candidate-only focus mismatch. Each detached candidate failed three times at the final assertion and each reference passed three times. Both arms generated the same test SHA-256 `d02c3b35291b7d6b435057792642f8cf7a722e9665f98e15d6caef2a4bc4b65e` and certified its unchanged bytes on the reordered pair. B's provider request was tool-free. C completed `describe_controls` and `try_path`. [Summary](dev-live-v1/summary.md)

| Arm | Started requests | HTTP 200 | Input tokens | Output tokens | Thinking tokens | Authoring | End-to-end |
|---|---:|---:|---:|---:|---:|---:|---:|
| B | 1 | 1 | 2,682 | 55 | 0 | 12.400 s | 55.588 s |
| C | 5 | 5 | 14,253 | 403 | 0 | 72.766 s | 114.137 s |
| Total | 6 | 6 | 16,935 | 458 | 0 | | |

The full ledger spans 185.739 seconds, with 16.005 seconds between the B terminal row and C claim. C's four recorded request-start gaps were 16.012, 16.011, 16.014 and 16.010 seconds. The requests used 17,393 total tokens. Every request start has an HTTP receipt with token usage. There were zero timeouts, HTTP 429s, HTTP 503s or seal failures in this qualification. These are development results for one known case with one attempt per arm. [Ledger](dev-live-v1/attempts.jsonl)

The credential and provider-signature scan passed for all archived bytes. The run archive contains 54 files from two scheduled and two linked reorder runs. Fresh extraction and the key-free `evaluate --summarize` command reproduced both summaries byte for byte. The archive SHA-256 is `0976999cf9b6fa8e65df968df983b60e5b5bbc190ecc5693af14e2b0ced8e3b3`. The original held-out archive, ledger, schedule, cases and fixtures verified byte for byte against `24bd261`. [Frozen qualification protocol](dev-live-v1/protocol.json) · [Run archive](dev-live-v1/runs.zip)

## Follow-up evaluation proposal

Proposed Phase 12 reliability v2 would use the six previously exposed cases as a fixed comparison set. Before requesting a separate run authorization, freeze the recovery source, case and profile digests, arm definitions, environment, a new seed, attempt IDs and stop rules in a new output directory. Use all three arms, original and reordered deterministic layouts, one repetition per model arm and 24 attempts. Keep the 54-request ceiling, 16-second pacing and 180-second investigation deadline. Score seal completeness, request accounting and failure categories alongside the original outcome metrics. Keep the original 24-attempt ledger as the historical record and avoid tuning against the exposed oracles.

This proposed repeat would measure reliability on known inputs. Claims about generalization require a genuinely new frozen holdout with its oracles kept out of development and authoring. The development qualification permits proposing the follow-up. Phase 13 remains NO-GO.

## Reliability v2 execution

The operator authorized the follow-up on December 16, 2026 (IST) using the existing billing-disabled Gemini project. The frozen six-case corpus and profile match the original evaluation. This run uses previously exposed cases and measures reliability on those cases. A new blind evaluation would require a separately frozen set.

Commit `607f44d29ce5004ce88aa4359bd0c9bb32409dd7` adds a scheduler guard for original and linked evidence-seal failures. The scheduler records the affected attempt before pausing. It also pauses a live run with a missing required seal. The source change is confined to the scheduler and targeted regression tests. Arm prompts, fixtures, oracle labels, the selected Gemini model and both time budgets remain those used for recovery.

The key-free `evaluate --plan-only` command froze seed 18 on workspace Btrfs. The 24 attempt IDs differ from the original IDs. The protocol SHA-256 is `d03525fcfc85b12cd7507d4e9fbcabb7480dd32dcb3d436f7f9e25f63f31a284`, and the source SHA-256 is `285d409fcf69d1827585c543e6d77608738e8470f2f2cfe9baef608ab5aa0043`. Preflight checked the pinned runtime, corpus, profile, 54-request ceiling, 768 requested output-plus-thinking tokens per request, 16-second pacing, 180-second authoring deadline and empty ledger.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
mkdir -p .runtime

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --manifest cases/heldout/manifest.json \
  --profile examples/gemini.json --arms A,B,C --repetitions 1 --seed 18 --plan-only \
  --out .runtime/phase12-reliability-v2

env -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --resume .runtime/phase12-reliability-v2 \
    --profile examples/gemini.json --live
```

## Reliability v2 results and gate

**GO for Phase 13.** The live CLI exited 0. The ledger contains 24 unique claims and 24 terminal rows, with 24 valid seals, zero open claims and zero unrun attempts. The original evaluation had 19 valid seals and 10 correct dispositions. V2 had 24 seals and 20 correct dispositions. Every initial-view hash agreed across all three arms for each of the six cases. There were zero false witnesses across the 12 negative trials, and zero wrong-target witnesses. All seven eligible original-layout exports certified unchanged bytes on their linked reordered pairs. [Case results](reliability-v2/summary.md) · [Independent audit](reliability-v2/audit.json)

All unsuccessful v2 outcomes are listed below. The original report retains its 14 unsuccessful attempts, including the four seal failures and the interrupted claim. Its raw pack and independent audit match the original commit. [Original failures](README.md#step-122-audit-and-gate)

| Case and arm | Sealed outcome | Evidence |
|---|---|---|
| h3 grouped context, B | `INCONCLUSIVE/off-target-activation` | Gemini returned HTTP 200. The browser guard rejected an off-target activation. |
| h5 ambiguous duplicate, B | `INCONCLUSIVE/ambiguous-subject` | Gemini returned HTTP 200. The guard detected ambiguity. The expected oracle disposition was `NEEDS_CLARIFICATION`. |
| h6 unreachable, C | `INCONCLUSIVE/provider-unavailable` | Observation returned. Request 2 returned HTTP 503 before a guarded target decision. |
| h2 alternate dismissal, C | `INCONCLUSIVE/provider-unavailable` | C selected the correct target and both browser tools returned. Request 6 returned HTTP 503 before a certifiable decision. |

The third HTTP 503 occurred on C's sixth request for h3, which exposed the SDK's `submit_output` tool. A grounded plan was available from the preceding tool-free HTTP 200 reply. Independent replay and detached tests certified that plan and its unchanged reordered bytes. The request remains a provider failure even though the attempt met the oracle. C matched the oracle on all three of its all-200 attempts and on this mixed-status witness. B matched four of six with all HTTP 200 responses. The provider-healthy subsets cover different cases, and each model arm has one repetition. [Request and diagnostic events](reliability-v2/operations.json)

| Arm | Starts | HTTP 200 / 503 | Observed input tokens | Observed output tokens | Median end-to-end original → v2 | V2 range |
|---|---:|---:|---:|---:|---:|---:|
| A original | 0 | 0 / 0 | 0 | 0 | 17.79 → 22.25 s | 1.73–49.30 s |
| B | 6 | 6 / 0 | 16,692 | 375 | 180.27 → 16.85 s | 7.13–34.57 s |
| C | 28 | 25 / 3 | 70,543 | 1,842 | 88.38 → 87.46 s | 27.14–133.51 s |
| A reordered | 0 | 0 / 0 | 0 | 0 | 8.08 → 14.59 s | 1.73–26.44 s |

The original run had timing data for 4 A original, 5 B, 5 C and 5 A reordered attempts. V2 has six measured attempts in each group. The follow-up ledger spans 944.275 seconds, from 10:22:32 to 10:38:16 IST. All 34 request starts have HTTP receipts. The 31 successful responses report 87,235 input, 2,217 output and zero thinking tokens, or 89,452 total. The three HTTP 503s report no usage. The 22 within-investigation request gaps range from 16.007 to 16.013 seconds. The shortest measured cross-investigation cooldown is 16.003 seconds. No transport failure without HTTP, timeout, cancellation or HTTP 429 was recorded. Gemini ran only on the authorized billing-disabled project within the original 54-request ceiling.

Provider availability remains the operational limitation. Arm C's two provider-interrupted trials remain failures in the full score, and Arm B's two misses were decision or disposition failures after HTTP 200. The release evidence gate is satisfied by complete accounting, valid seals, independently verified witnesses and controls, and the absence of false witnesses. Comparative superiority is outside that gate. The availability limitation can also be explicitly accepted without compromising evidence integrity if an operator needs to waive a separate availability target. Such an override would accept the observed coverage and retain the failed trials and limits on claims. V2 needs no override for this evaluation gate.

The key-free scheduler and metrics tests passed 11 checks with 3 deselected in 8.82 s, exit 0. Fresh independent Chromium oracle tests passed all six cases with 27 deselected in 25.89 s, exit 0. The v2 regular summarizer, independent receipt audit and request-accounting audit exited 0. Fresh extraction reproduced the four v2 reports byte for byte and reproduced both summaries and the independent audit from the original archive byte for byte. The v2 archive contains 352 reviewed files across 31 run directories. Credential and raw Gemini signature scans passed. V2 ledger SHA-256 is `abceaa5e5728f2bdb6dbc69839b2347ecad4cbfd3a5c76abfa7cf50e1ebb3f0b` and the run archive SHA-256 is `c480e539be59a56d7d44d599211205302da1a44474650e8e431dd2640f1b0ae9`. [Frozen protocol](reliability-v2/protocol.json) · [Ledger](reliability-v2/attempts.jsonl) · [Run archive](reliability-v2/runs.zip)

### Reproduce v2 accounting without inference

```bash
snapshot=$(mktemp -d)
record=evidence/phase-12/reliability-v2
cp "$record/protocol.json" "$record/attempts.jsonl" "$snapshot/"
.venv/bin/python -m zipfile -e "$record/runs.zip" "$snapshot"
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --summarize "$snapshot"
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/python evidence/phase-12/audit.py "$snapshot" "$snapshot/summary.json" \
  >"$snapshot/audit.json"
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/python evidence/phase-12/reliability-operations.py "$snapshot" \
  >"$snapshot/operations.json"
for output in summary.json summary.md audit.json operations.json
do
  cmp "$snapshot/$output" "$record/$output" || exit 1
done
```
