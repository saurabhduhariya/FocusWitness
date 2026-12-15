# Phase 11 · Adverse cases, containment and reliability

December 15, 2026 (IST). The approved [Phase 11 work order](../../docs/planning/planning/PHASES_06_11.md#phase-11--adverse-cases-containment-and-reliability) requires both an offline gate and genuine provider/body evidence of a full witness and an abstention.

## Prerequisite recheck

Phase 10 Step 10.2 had verified offline replay and publication. Step 10.1 remained blocked after two live attempts. The operator authorized one new synthetic booking author attempt, then explicitly authorized an execution-order override after reviewing its inconclusive result. Step 10.1 retains its measured status.

The one attempt used the existing author command, example case and Groq profile, with an eight-request cap. To honor the stop-on-first-429 instruction, a one-off Python entry point wrapped `intent.confirm` with `allow_fallback=False` before calling `cli.main()`. Interactive input confirmed hosted scope and intent, followed by denial of any publication. The credential was loaded from the existing local secret file. The CLI sealed `INCONCLUSIVE/invalid-input` and exited 4. All five requests used GPT-OSS 120B and returned HTTP 200. The model returned no host-validated opening prefix. The run entered and returned from `describe_controls` and issued no publication or verified file. Reported usage was 10,700 prompt and 709 completion tokens. [Redacted receipt](step-10.1-prerequisite-live.json)

The following targeted preflight ran with provider variables removed and plugin autoload disabled:

- `pytest -q -m 'not live_model and not browser' tests/e2e/test_cli_offline.py tests/e2e/test_cli_author.py tests/integration/test_investigate.py tests/unit/test_verdict.py --tb=short` passed 170 tests with 7 deselected, exit 0.
- The restricted browser preflight failed to create a loopback socket, exit 1. In a normal host process with Chromium sandboxing retained, `pytest -q -m 'browser and not live_model' tests/e2e/test_cli_offline.py tests/integration/test_investigate.py --tb=short` passed 6 browser-marked cases with 13 deselected, exit 0.
- Phase 10's historical grammar mismatch was already documented. The archived corpus and strict current-grammar guard are outside the Phase 11 changes.

## Step 11.1 · Containment

The initial focused check returned 11 passes, one failure, and one deselection, exit 1. Chromium successfully supplied a truncated snapshot under a tightened control cap, and the worker exposed it as an ordinary completed inventory. The worker now rejects snapshots with cap truncation or oversize exclusions before initial, cursor, or prefix pages cross the observation boundary. This uses the existing `budget-exhausted` reason and retains the browser worker's key accounting.

| Boundary | Evidence |
|---|---|
| Exact URL, unapproved origin/port, source resource, path, query and fragment | `tests/browser/test_boundary_pages.py` checks no worker and empty loopback recorders before a benign entry succeeds. Existing isolation tests cover redirects and popups. |
| Unknown tool, JS/OS-shaped arguments, foreign IDs, invalid keyboard ops and closed modal | `tests/integration/test_security.py` checks typed rejection, zero dispatch traces, zero physical keys and an empty HTTP recorder. Existing SDK exposure checks exercise direct dispatch denials and model-visible prompt-like labels. |
| Recorded evidence, untrusted pytest and credential boundaries | `tests/integration/test_security.py` rejects unexpected bundle files before creating run storage. A detached control verifies exact mismatch/pass outcomes with caller config, plugin and secret sentinels present, then checks no import, no sentinel in sealed files and no scratch leftovers. Existing render, evidence and publication suites verify literal handling, manifest integrity, redaction and separate approval. |

The first combined containment run had 119 passes and two failures, exit 1. Both failures came from assertions against all SDK temp directories under `/tmp`. The same pre-existing directory was present before the phase. The touched tests now scope cleanup to directories they own.

Re-running only the two changed SDK tests passed both in 7.78 seconds, exit 0. The two new suites and the unchanged containment controls passed in the combined check. **GO for Step 11.2** under the Phase 10 execution-order override.

The combined command was `pytest -q tests/integration/test_security.py tests/browser/test_boundary_pages.py tests/integration/test_exposure.py tests/browser/test_isolation.py tests/unit/test_render.py tests/integration/test_evidence.py tests/integration/test_publish.py --tb=short`. The final suite below rechecks the combined changes.

## Step 11.2 · Recovery and repeated outcomes

The focused command `pytest -q tests/integration/test_recovery.py tests/e2e/test_outcomes.py --tb=short --show-capture=no` passed 21 in 94.50 seconds, exit 0. The tests used OpenMinion with synthetic provider responses, actual sandboxed Chromium for browser outcomes, and the export-only interpreter for exact-byte certification. They repeated each control twice in fresh runs. The paired witness produced six correctly located detached outcomes per attempt. The candidate-only case produced three per attempt and stayed provisional. Existing publication tests retain the real process-crash-after-link and same-byte recovery checks. The new publication faults verify that cancellation and disk-full staging create no destination entry.

The first recovery run reproduced an offline CLI cancellation with no sealed result. The CLI now records and seals the cancellation after the detached scratch directory closes. The browser replay now explicitly checks context closure and fails on an invalid reply, a dead worker or a context-close error. The final outcome still requires the independent detached assertion. The initial recovery run also found strict JSON fixture loading and fault-injection setup mistakes. The test now parses original JSON through the typed JSON API and holds the mock provider past the real investigation deadline for the timeout case. The malformed response uses the existing host `invalid-input` reason.

The opt-in live file now names both witness and ambiguous-opener abstention checks. Collection found both test cases, exit 0. Neither Phase 11 live test was executed. Historical Step 6.2 genuine clarification establishes earlier SDK behavior on its own configuration. The historical Phase 10 author attempts and the new recheck show a current-model limitation and supply no fresh witness. Their details remain available in their separate receipts.

[Repeated replay receipts](step-11.2-repeated-replay.json) list 22 verified run IDs and 18 detached trials from the focused offline check. The original private run directories remain in pytest's temporary tree. The JSON projection keeps fixture identifiers, typed verdicts, hashes, browser context IDs and detached outcomes.

A future approved run can select each live scenario individually with `FOCUSWITNESS_PHASE11_LIVE=1`, an existing private `FOCUSWITNESS_PHASE11_EVIDENCE_DIR`, and `python -m pytest -q -m live_model tests/live/test_author_e2e.py::<test-name>`. The targets are `test_live_author_with_denied_publication` and `test_live_author_abstains_on_ambiguous_opener`. Each has an eight-request ceiling. The witness requires both real tool returns, the exact six differential detached outcomes and zero destination writes after denial. The abstention requires an actual observation, grounded ambiguity and no prefix execution or artifact.

The full-suite snapshot also caught an overly strict new request-count assertion on successful mock turns. Successful turns can continue on the selected model after a response. The updated assertion keeps exact counts for failed and quota-exhausted paths and checks that successful continuations stay on the selected model within the request cap. The directly affected command `pytest -q tests/integration/test_exposure.py::test_groq_fallback_retries_only_a_consented_rate_limited_request --tb=short --show-capture=no` passed 10 in 22.75 seconds, exit 0. These checks mocked HTTP 401, 429, and 400; no network request was sent.

The environment diagnostic passed all three checks in 2.48 seconds, exit 0, and opened and closed sandboxed Chromium 160.0.8195.19. `uv lock --check --offline`, `uv pip check --python .venv/bin/python`, `ruff check .` and `ruff format --check .` passed. The dependency check covered 50 packages and Ruff checked formatting for 95 files. The checkout has no separate static type-check command.

## Final offline checkpoint and exit decision

From a clean pytest run directory with provider credentials removed, the host ran `python -m pytest -q -m 'not live_model' --tb=short --show-capture=no --junitxml <private-dir>/offline.xml`. Environment variables selected the project-managed Chromium and the existing Phase 8 export-only interpreter at `/tmp/focuswitness-step81-export/bin/python`. The restricted runner was used for pure checks and the host for loopback and sandboxed Chromium. Total elapsed test time was 475.92 seconds, exit 1. [Offline JUnit projection](offline-junit.xml)

| Scope | Actual checkpoint result |
|---|---|
| All offline cases selected | 608 passed, 12 failed, 9 setup errors, 0 skipped, 16 live cases deselected |
| Browser marker | 173 passed, 9 setup errors |
| Integration marker | 45 passed, 3 failed on the superseded success-count assertion. All 10 changed budget cases passed on the subsequent targeted run. |
| Recorded and offline SDK markers | 12 recorded and 21 SDK-offline cases passed. Categories can overlap. |
| New Phase 11 security and recovery cases | All 14 containment cases and all 21 recovery/outcome cases passed. |

The remaining nine failures and nine setup errors all arise from the strict corpus freeze comparison. The historic manifest pins `7d71ef5fe16d43ed660982af1c2a77ae5e0be5e39f90077a8d33c0f39421ca00`, while the installed contract schemas compute `8f5c118072a679f95ef8c8a1bb921a8b67309b494b5c39b1fcabedb372fe37e4`. A zero diff against the starting commit confirmed the freeze, corpus verifier, contracts and affected tests were unchanged. The browser setup errors occurred before Chromium could test those nine cases. The [Phase 10 report](../phase-10/step-10.2.md) assigned scoring-input requalification to Phase 12. The earlier integrity guard remains in force and this phase made no scoring changes.

The local checks observed no false witnesses or prohibited effects in the Phase 11 tests. The final process check showed zero live FocusWitness browser worker leaders. Cleanup suites also verify owned process groups, listeners and temporary files. Security evidence applies to the reviewed static inputs and controlled local environments used by the tests. The OS-level isolation limits in the architecture remain applicable.

**NO-GO for the Phase 11 exit and Phase 12 entry.** Step 11.1 passed its offline gate. Step 11.2 is implemented and its focused offline tests passed. The mandatory clean full-suite result and the fresh live witness and abstention receipts remain unresolved. The checkpoint above was followed by the targeted budget retest. The full suite was not repeated for that test-only correction. No dependencies were added. The phase took roughly 25 minutes of wall time, including the single prerequisite experiment and offline browser run.
