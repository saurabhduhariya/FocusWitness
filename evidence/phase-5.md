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

## Exit gate

**NO-GO for Step 6.1.** Step 5.1 passed. Step 5.2 has offline containment evidence and a successful live Spruce receipt from the review. The complete live suite remains blocked by Groq's daily quota. The retry estimate applies to the rejected request. The four booking cases and the withheld-observation control still need to pass alongside the candidate trial under the final configuration. Repeat the live command with sufficient Groq quota, then record the combined result before advancing.

The review took about 30 minutes of elapsed work and verification, including the provider retry window. The verified slice covers `browser.py`, `tools.py`, `sdk.py`, the three Phase 5 test files, the work order, the test matrix, and this evidence and progress record.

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
