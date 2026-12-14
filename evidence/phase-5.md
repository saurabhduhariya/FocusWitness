# Phase 5 verification

Review date December 14, 2026 (IST). Phase 5 exposes two tools to OpenMinion 0.1.26 on reviewed synthetic candidate fixtures. The Phase 4 browser isolation rules and the human-confirmed expectation remain the authority for any physical keyboard action.

## Corrections

- Step 5.1 now validates worker page chains and binds prefix traces to the active run, build and disposable worker context. The host publishes control tokens and cursors after response serialization and receipt persistence. A mixed-snapshot reply, an unseen page token and a foreign run token are rejected before any key dispatch.
- Worker errors report the physical-key counter independently of the trace. This covers a key that triggers a page fault before its trace event can be written. If execution started and IPC returns no trustworthy counter, the host charges the available trial allowance. A startup failure reaps its worker immediately.
- Step 5.2 requires an exact preauthorization or an explicit transient operator decision. SDK environment and transport hooks are serialized. Live turns use only the isolated approved Groq endpoint and declared browser tools. The mock-provider tests cover omitted callbacks, denied registered and unknown tools, quoted command-shaped data, forged completion claims, and cleanup after denial or error.
- Phase 5 live tests require `FOCUSWITNESS_PHASE5_LIVE=1`. The H2 trial checks the canonical Spruce path and pairs approval, run-linked tool events and the open-dialog trace. The grounding repeat uses the four Step 1.2 reports and row orders, validates the returned token against the actual observation, and includes a separate observation-withheld control. Tests can write redacted receipts through `FOCUSWITNESS_PHASE5_EVIDENCE_DIR`.

## Recorded attempts

| Check | Mode | Result |
|---|---|---|
| Phase 5 suites before review changes | Mock provider and sandboxed Chromium | Exit 0. 13 passed in 66.96 s. |
| First focused run with the new regressions | Mock provider and sandboxed Chromium | Exit 1. 14 passed, one test expected the generic error instead of the observed `page-error`. Corrected the expectation. The isolated retest passed in 6.34 s and confirmed the key count advanced to one. |
| Final focused work-order suites | Mock provider and sandboxed Chromium | Exit 0. 15 passed in 43.36 s and 15 passed in 40.10 s after moving publication after receipt persistence. |
| Full locked offline regression | Unit, mock provider and sandboxed Chromium | Exit 0. 284 passed, 11 live cases deselected in 213.62 s. |
| Lock and source checks | Offline | `uv lock --check --offline`, `ruff check .`, `ruff format --check .` and `git diff --check` passed. |
| Live collection with opt-in unset | No provider requests | Exit 0. Six skipped in 2.63 s. |
| Key-free environment smoke | Installed project environment and sandboxed Chromium | Exit 0. Three passed in 2.80 s. The checker requires the project `.venv` and rejected the temporary verification environment before running browser checks. |
| First expanded live run | Groq GPT-OSS 120B and sandboxed Chromium | Exit 1 in 243.62 s. The Spruce observation and prefix passed with three physical keys and four persisted tool events. The first booking trial received HTTP 429. Pytest stopped at that trial. [Spruce receipt](phase-5-live/phase-5-live-browser-first-pass.json) |
| Booking retry before quota reset | Groq GPT-OSS 120B | Exit 1 in 4.69 s. Groq reported the 200,000 daily token limit and a reset in approximately eight minutes. |
| Two attempts after the initial retry window | Groq GPT-OSS 120B | Exit 1 in 12.62 s and 4.74 s. Both received HTTP 429 in the Spruce trial. The second attempt followed a separate, successful one-request diagnostic with a 64-token completion cap. That diagnostic established model access only. |
| Final live command | Groq GPT-OSS 120B | Exit 1 in 4.25 s. The first trial failed with HTTP 429 before the booking trials ran. The final transport diagnostics captured `TPD` and a 962-second provider retry estimate without including account or request IDs. |
| Earlier Phase 5 implementation before this review | Groq GPT-OSS 120B | The two original tests passed on earlier edits in `task-1098` and `task-1139`. The final run in `task-1185` received HTTP 429 at the daily limit. |

## Original review gate

**NO-GO for Step 6.1.** Step 5.1 passed. Step 5.2 has offline containment evidence and a successful live Spruce receipt from the review. The complete live suite remains blocked by Groq's daily quota. The retry estimate applies to the rejected request. The four booking cases and the withheld-observation control still need to pass alongside the candidate trial under the final configuration. Repeat the live command with sufficient Groq quota, then record the combined result before advancing.

The review took about 30 minutes of elapsed work and verification, including the provider retry window. The verified slice covers `browser.py`, `tools.py`, `sdk.py`, the three Phase 5 test files, the work order, the test matrix, and this evidence and progress record.

## Step 6.1 prerequisite recheck

December 14, 2026 (IST), on checkout `11cc1bc`. Step 6.1 requires verified Step 5.2. The recheck used the existing locked Python 3.11.18 environment, the approved Groq model and profile, synthetic fixtures, and Chromium with its sandbox enabled.

| Check | Mode | Result |
|---|---|---|
| First retry of the required six-case suite | Live Groq GPT-OSS 120B and sandboxed Chromium | Exit 1. One failed in 12.79 s. Groq returned HTTP 429 for the daily token limit (`TPD`) during the Spruce candidate trial, with a retry estimate of 441 s. Pytest stopped at the first failure and produced no new passing receipt. |
| `python -m pytest -q --tb=short -m 'not live_model'` | Unit, mock provider and sandboxed Chromium | Exit 0. 284 passed and 11 live cases deselected in 216.75 s. |
| `python scripts/check_environment.py` | Key-free locked environment and sandboxed Chromium | Exit 0. Three passed in 2.42 s. |
| `python -m pytest --collect-only -q -m live_model tests/live/test_browser_tools.py` | Collection without provider requests | Exit 0. Six cases collected in 2.10 s. |
| `uv sync --locked --offline`, `uv lock --check --offline`, `ruff check .`, `ruff format --check .`, `git diff --check` | Offline package and source checks | All exited 0. The sync checked 50 packages and Ruff found 52 formatted files. |

Groq reports its `retry-after` value in seconds for a rate-limited request. The successful historical Spruce trial consumed 22,684 combined prompt and completion tokens over eight provider requests, so a single request becoming eligible cannot establish capacity for the full suite. [Groq rate limits](https://console.groq.com/docs/rate-limits)

### Authorized Qwen fallback

The operator authorized Groq `qwen/qwen3.8-27b` as fallback for `openai/gpt-oss-120b`. The live gate can qualify either model directly. In automatic mode the SDK retries the rejected HTTP request with Qwen, keeps Qwen for the rest of the turn, and counts both requests against the original budget. Scoped browser dispatch and approval checks continue in the same turn. [Qwen capabilities](https://console.groq.com/docs/model/qwen/qwen3.8-27b)

| Check | Mode | Result |
|---|---|---|
| First two pinned Qwen candidate attempts | Live Groq Qwen and sandboxed Chromium | Both exited 1. One failed in 16.22 s and one in 64.30 s. Both completed the observation without a valid `try_path`. The second receipt recorded `denied_invalid_args`. |
| Automatic fallback candidate attempt with the shape diagnostic | Live Groq GPT-OSS, Qwen and sandboxed Chromium | Exit 1. One failed in 11.15 s. Groq returned `200, 200, 429 (TPD)` for GPT-OSS, then `200` for Qwen. The scoped gate denied the requested physical key action because it used `ref` instead of `key`. The observation was the only completed tool body. [Redacted receipt](phase-5-live/phase-5-live-model-fallback-attempt.json) |
| First disjoint action-schema attempt | Live Groq Qwen and sandboxed Chromium | Exit 1. One failed in 6.79 s with a `ProviderError` before an HTTP status was recorded. Deriving the variants from the canonical `KeyboardAction` type made the next run reach Groq. |
| Pinned Qwen with canonical action variants | Live Groq Qwen and sandboxed Chromium | Exit 1. One failed in 72.57 s. Six requests returned HTTP 200, both actual tool bodies completed, and the transient approval and open-dialog assertions passed. The global `/tmp` assertion saw other test processes' SDK directories. The live suite now checks each case's private temporary directory. [Redacted receipt](phase-5-live/phase-5-live-qwen-tools-completed.json) |
| Pinned Qwen with the scoped temporary directory | Live Groq Qwen and sandboxed Chromium | Exit 1. One failed in 5.31 s. Qwen attempted `try_path` before obtaining an observation and no tool body ran. The case now asks for the observation explicitly before the prefix, and the exact approval callback returns a denial if the target has not been observed. |
| Pinned Qwen with the observation-first instruction | Live Groq Qwen and sandboxed Chromium | Exit 1. One failed in 176.07 s. Two tool bodies completed after four initial HTTP 400 responses. The SDK's closure judgment received HTTP 429 and marked the turn unverified. The four booking trials and withheld-observation control remained unexecuted. [Redacted receipt](phase-5-live/phase-5-live-qwen-closure-rate-limit.json) |
| `python -m pytest -q --tb=short --show-capture=no tests/integration/test_exposure.py -k groq_fallback` | OpenMinion and mock HTTP transport | Exit 0. Six passed and seven deselected in 14.62 s. Covered primary success, an authorized switch, both models rate-limited, disabled fallback, exhausted request budget, and an authentication error. The first attempt inside the command sandbox was interrupted, exit 130. |
| Final `python -m pytest -q --tb=short -m 'not live_model'` and `python scripts/check_environment.py` | Unit, mock provider, sandboxed Chromium and key-free smoke | Both exited 0. The regression suite passed 290 tests with 11 live tests deselected in 229.83 s. The environment smoke passed three checks in 2.45 s. |

The automatic fallback receipt SHA-256 is `1dccdc06a3349a3240f509077d9f14f7df2d45aaef4d2deb084c5e73d61d7cd1`. The Qwen tool completion receipt SHA-256 is `f3f558239d4523ad96a597b66525c8b85f2bcc1c068f091ccf5996102a21f115`. The Qwen closure rate-limit receipt SHA-256 is `54098262553dc67b8dede7242a53a1f02e16e1ef161456e5699d3075977509a4`. The partial receipts omit raw model output, unhashed provider request IDs, credentials and private SDK state.

### Current gate

**NO-GO for Step 6.1.** The approved fallback works at the HTTP boundary and Qwen has completed both scoped tool bodies. The required live suite still needs a passing candidate trial, four booking trials and the observation-withheld control in the final configuration. The latest trial stopped at the rate-limited closure judgment. Repeat the six-case suite with sufficient authorized Groq quota and retain all passing receipts before starting Step 6.1. Full Phase 6 verification also requires Step 6.2.

The prerequisite recheck and fallback work took about 25 minutes elapsed, including test execution. The working tree contains the SDK fallback, Qwen profile, integration and live checks, progress and test records, and three redacted receipts. Dependency versions and the lock are unchanged. The recheck started from `11cc1bc` and has no new commit.

## Reproduction

From the project root with the locked environment active and the project-local Chromium installed. The live command reads the authorized credential from the environment or the ignored `.env` file. Run the browser and SDK cleanup checks serially.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -q --tb=short tests/integration/test_tools.py tests/integration/test_exposure.py
python -m pytest -q --tb=short -m 'not live_model'
FOCUSWITNESS_PHASE5_LIVE=1 FOCUSWITNESS_PHASE5_EVIDENCE_DIR=/tmp/focuswitness-phase5-live \
  python -m pytest -q -x --tb=short --show-capture=no -m live_model tests/live/test_browser_tools.py
ruff check .
ruff format --check .
uv lock --check --offline
git diff --check
python scripts/check_environment.py
```

Set `FOCUSWITNESS_PHASE5_MODEL=primary` to run only GPT-OSS 120B or `FOCUSWITNESS_PHASE5_MODEL=qwen` to run only Qwen 3.8 27B. The recheck used `fish --no-config`, activated `.venv`, and set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"` in each test shell. Use a separate evidence directory for each repeat.
