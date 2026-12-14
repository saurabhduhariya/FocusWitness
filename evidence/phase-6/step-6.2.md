# Phase 6 investigation and model fallback

December 14, 2026 (IST). The starting commit was `d566479`. Step 6.1 and its confirmation evidence were committed. The worktree already held the Step 6.2 worker, SDK integration and tests, although the tracker marked the step `NOT_STARTED`. The initial focused test run confirmed that the existing implementation could compile a plan from a real sandboxed open-dialog prefix, bound a revision, time out an uncooperative worker and reject changed intake.

## Implemented work

- Step 6.1 binds hosted consent to the exact case, including its report, locale and approved build identity, discloses the ordered models and freezes the operator-approved expectation before investigation. The pinned GPT-OSS 20B extraction returned the expected Delta opener, Escape dismissal, invoker return and Alpha wrong destination through OpenMinion. [Live receipt](live-20b/intent.json)
- Step 6.2 starts a fresh candidate-only worker, correlates entered and returned tool events, verifies the successful prefix against the trace and same-run observation IDs, and compiles a semantic action plan against the frozen intent. The host validates the entire response object, bounds correction to one revision in the same SDK session, and cancels and reaps workers at the original deadline. Approval is transient and scoped to keyboard opening prefixes.
- The Groq sequence is GPT-OSS 120B, Qwen 3.8 27B, then GPT-OSS 20B. Each transition requires HTTP 429 and consent for the next model. Tests cover both fallback transitions, failure on all three models, legacy two-model consent, single-model consent, shared budget exhaustion and authentication errors at either of the first two models. The transport changes only the model for the retried request.
- Phase 6 direct model qualification accepts `primary`, `qwen` and `20b` pins. Live test packaging allows all suites to be collected together. No dependencies or lock entries changed.

## Reproduction

Run from the project root with the locked environment and its Chromium installed. Use a separate evidence directory for each live attempt. The live test reads the authorized Groq credential from the environment or the ignored `.env` file.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
.venv/bin/python -m pytest -q tests/unit/test_intent.py tests/integration/test_investigate.py
.venv/bin/python -m pytest -q tests/integration/test_exposure.py -k groq_fallback
.venv/bin/python -m pytest -q -m 'not live_model'
FOCUSWITNESS_PHASE6_LIVE=1 FOCUSWITNESS_PHASE6_MODEL=20b FOCUSWITNESS_PHASE6_EVIDENCE_DIR=/tmp/fw-6-intent \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no -m live_model tests/live/test_intent.py
FOCUSWITNESS_PHASE6_LIVE=1 FOCUSWITNESS_PHASE6_EVIDENCE_DIR=/tmp/fw-6-investigation \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no -m live_model tests/live/test_investigate.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python scripts/check_environment.py
git diff --check
```

## Verification record

| Check | Mode | Result |
|---|---|---|
| Initial focused Phase 6 suites | Unit, typed double, process supervision and Chromium | Command sandbox rejected the loopback socket, exit 1 with 21 passed and one infrastructure failure. With loopback enabled, all 22 passed in 8.14 s, exit 0. Chromium sandboxing remained enabled. |
| First full offline collection | Offline | Exit 2. Pytest found two duplicate live module basenames. Packaging the live suite fixed collection. |
| First full offline execution | Unit, mock provider and Chromium | Exit 1. 314 passed, 14 deselected. The remaining test still expected a two-model disclosure. Its assertion now requires the full ordered consent. |
| Initial automatic live Phase 6 suite | Groq and sandboxed Chromium | Exit 1. Three failed in 311.48 s. Extraction missed an expected assertion. The two exploration receipts show real tool dispatch and a three-model switch, but finalization did not yield usable outcomes. [Hidden Cancel attempt](live/new-cancel.json) · [Ambiguity attempt](live/ambiguous.json) |
| First pinned GPT-OSS 20B Phase 6 suite | Groq and sandboxed Chromium | Exit 1 overall, one passed and two failed in 180.15 s. The extraction passed. The browser runs encountered rate limits and HTTP 400 responses. [Extraction](live-20b/intent.json) · [Hidden Cancel attempt](live-20b/new-cancel.json) · [Ambiguity attempt](live-20b/ambiguous.json) |
| Locked sync and environment smoke | Offline dependencies and Chromium | `uv sync --locked --offline` exited 0 and checked 50 packages. `python scripts/check_environment.py` exited 0 with three smoke tests and Chromium 160.0.8195.19. |

The shared receipts retain model IDs, request status, hashed request IDs and scoped synthetic observations. The worker excludes reference builds from its serving registry. The saved evidence omits the credential, raw provider response, reasoning, and temporary SDK state.

| Follow-up check | Mode | Result |
|---|---|---|
| Offline rerun with updated consent assertion | Unit, mock provider and Chromium | Exit 0. 315 passed, 14 deselected in 327.64 s. |
| Automatic browser rerun without forcing a provider proposal schema | Groq and sandboxed Chromium | Exit 1. Two failed in 235.20 s. Live receipts show first- and second-model 429s followed by successful GPT-OSS 20B HTTP responses within the original turn. Neither outcome reached host validation. [Hidden Cancel](live-final/new-cancel.json) · [Ambiguity](live-final/ambiguous.json) |
| Pinned Qwen browser rerun | Groq and sandboxed Chromium | Exit 1. Two failed in 13.61 s. Both received a first-request HTTP 429 tagged TPD. [Hidden Cancel](live-qwen/new-cancel.json) · [Ambiguity](live-qwen/ambiguous.json) |
| Pinned GPT-OSS 20B browser rerun | Groq and sandboxed Chromium | Exit 1. Two failed in 279.96 s. Groq returned `tool_use_failed` during browser-tool requests. The first attempt finished without a grounded proposal and the second hit the wall deadline. [Hidden Cancel](live-20b-final/new-cancel.json) · [Ambiguity](live-20b-final/ambiguous.json) |
| Focused Fish-based check on the first-observation constraint, consent binding and fallback | Host, mock provider, OpenMinion and sandboxed Chromium | Exit 0. 34 passed, seven deselected in 42.55 s. The supervised mock-provider test obtained actual before/after observations and wrote a validated plan. The browser stage used Chromium. The model replies in this test came from a deterministic transport double. |

Groq's native function choice now requires the initial observation before model-selected exploration can continue. The request still reaches the real model on live runs. The host retains sole authority over which observed ID can open the requested dialog and which controls qualify for dismissal. [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling)

| Follow-up check | Mode | Result |
|---|---|---|
| Automatic native observation trial | Groq and sandboxed Chromium | Exit 1. Two failed in 221.49 s. The first case exposed an invalid initial cursor supplied by the model. The cursor-free request in the duplicate case yielded a completed Groq-directed browser observation. Finalization returned HTTP 400. [Hidden Cancel](live-native-observe/new-cancel.json) · [Ambiguity](live-native-observe/ambiguous.json) |
| Automatic cursor-free observation and text-only finalization | Groq and sandboxed Chromium | Exit 1. Two failed in 220.58 s. Hidden Cancel returned real observations from both tools. Groq then returned HTTP 400 `tool_use_failed` during finalization. [Hidden Cancel](live-scoped/new-cancel.json) · [Ambiguity](live-scoped/ambiguous.json) |
| Full offline rerun overlapping a live browser session | Offline unit, mock provider and Chromium | Exit 1. 314 passed, 14 deselected and four pre-existing cleanup assertions failed because they inspected all project browser worker PIDs while the live session was active. These assertions must be checked serially. |
| Scoped Phase 6 and fallback reruns | Unit, mock provider, OpenMinion and sandboxed Chromium | Exit 0. 34 passed, seven deselected in 38.70 s with the cursor-free schema and exclusive plan publication. The first structured proposal plus genuine model-status envelope revision passed the same 34 cases in 42.78 s. |

The terminal schema carries the actual model's proposal and finalization fields. The adapter renders those fields in the syntax understood by OpenMinion. Quoting prior tool data keeps native tool history out of the structured request while preserving its input evidence. A provider-returned tool call during finalization is rejected. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

The final scoped offline run passed 34 tests with seven deselected in 40.31 s after the terminal message change. In the live structured suite, exit 1 with one pass and one failure in 227.81 s. The hidden-Cancel attempt used native tool history and stopped after a real opening prefix when Groq rejected terminal schema requests. The fresh ambiguity worker used quoted tool data and passed. GPT-OSS 120B and Qwen each returned HTTP 429 on the same opening request. GPT-OSS 20B then returned five HTTP 200 responses, selected clarification from an actual initial observation containing duplicate matches, and produced a host-validated `NEEDS_CLARIFICATION` result without running a keyboard prefix or writing a plan. [Hidden Cancel attempt](live-structured/new-cancel.json) · [Grounded live clarification](live-structured/ambiguous.json)

After the live browser sessions closed, the final serial check ran `python -m pytest -q --tb=short --show-capture=no tests/unit/test_intent.py tests/integration/test_investigate.py tests/integration/test_exposure.py` in Fish with the project browser path. Exit 0. All 41 tests passed in 62.80 s, including the cleanup assertions that conflicted with the earlier concurrent run.

The isolated hidden-Cancel retry with quoted tool data exited 1 in 19.84 s with one failure and one deselected. All three models reported daily token limits. GPT-OSS 20B made two successful requests and executed the initial observation, then received HTTP 429 before the opening prefix. Groq's approximate retry estimates were 361 seconds for GPT-OSS 120B, 1,125 seconds for Qwen, and 750 seconds for GPT-OSS 20B. [Quota-blocked candidate receipt](live-final-candidate/new-cancel.json)

The remaining offline check, `python -m pytest -q --tb=short --show-capture=no -m 'not live_model' --ignore=tests/unit/test_intent.py --ignore=tests/integration/test_investigate.py --ignore=tests/integration/test_exposure.py`, exited 0 with 277 passed and 14 live cases deselected in 292.22 s. Together with the 41 serial checks, this covers all 318 offline tests on the final code. Ruff, formatting, the offline lock check and `git diff --check` all passed.

## Gate decision

**NO-GO for Phase 7.** Step 6.1 is verified and Step 6.2 is implemented. All 318 offline tests passed, and live ambiguity passed after both earlier models returned HTTP 429. The hidden-Cancel case still needs a host-validated live plan. The last completed live attempt reached daily token limits on all three models. The operator directed testing to stop at the rate limit, so the planned primary-only retry was interrupted without a verification result. Step 5.2 retains its earlier blocked status. A live hidden-Cancel run with available Groq quota is the next verification gate.

The work took about 40 minutes elapsed, including tests and provider waits. Changes cover the Phase 6 worker and evidence handling, the three-model Groq configuration and SDK transport, scoped browser receipts, the Phase 5 and 6 test harnesses, and the progress and verification records. The slice remains uncommitted.

The operator subsequently authorized treating Step 6.2 as verified for Step 7.1. This assumption allowed independent replay work to proceed. The historical live hidden-Cancel result above remains quota-blocked. [Progress tracker](../../PROGRESS.md)
