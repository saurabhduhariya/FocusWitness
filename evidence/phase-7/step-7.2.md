# Step 7.2 deterministic verdict classification

December 14, 2026 (IST). Step 7.1 supplied independent replay traces under the operator's recorded Step 6.2 assumption. This step runs offline and made zero Groq requests. The historical Groq quota blocker remains in the [Step 6.2 record](../phase-6/step-6.2.md#gate-decision).

`preclassify` verifies the authorized case, run, frozen intent and plan binding, build tree hashes, independent contexts and reached browser trace. It applies the ordered decision table and preserves both available focus observations. An eligible discrepancy becomes a public witness or provisional mismatch only after `finalize` validates the exact detached trial set. The classifier requires three separately identified executions per relevant build, the same file SHA-256 and test node, final-stage results, the designated diagnostic and exact expected and actual focus identities. Contract construction revalidates nested receipts.

[Machine-readable decision matrix](step-7.2-matrix.json) records 98 candidate/reference and request-flag combinations. One combination can yield `WITNESSED` with qualifying receipts. With an empty receipt set it yields an inconclusive result. The detached receipts used to exercise certification are synthetic unit inputs. No generated test was executed in this step.

The [report-to-replay receipt](step-7.2-report-to-replay.json) records the report, confirmed intent, plan and actual traces from separately sandboxed browsers. The candidate returned focus to Alpha and the reference returned it to Delta. The replay is internally eligible for a paired check. Finalization with empty detached receipts is `INCONCLUSIVE / export-disagreement`.

## Reproduction

```fish
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
set -lx FOCUSWITNESS_VERDICT_MATRIX "$PWD/evidence/phase-7/step-7.2-matrix.json"
set -lx FOCUSWITNESS_PHASE72_TRACE "$PWD/evidence/phase-7/step-7.2-report-to-replay.json"
.venv/bin/python -m pytest -q --tb=short tests/unit/test_verdict.py tests/unit/test_contracts.py tests/unit/test_state.py tests/browser/test_replay.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

## Results and gate

- The full assigned browser replay suite passed all 34 browser cases. The combined first run exited 1 in 100.25 s, with 335 passed and one unit assertion failure. The test expected a candidate alternative deferral before checking an unavailable requested reference. The contract places the invalid-reference row first. The corrected test checks both outcomes using unavailable and passing references.
- The final check exited 0 with **304 passed in 6.12 s**. It ran the verdict, contract and state unit suites plus `tests/browser/test_replay.py::test_pair_uses_fresh_contexts_and_named_wrong_destination`, with the same Fish environment and evidence settings shown above. The matrix and the real report-to-replay receipt were inspected.
- Ruff, the format check and `git diff --check` exited 0. Dependencies, fixture sources, oracle labels and the lockfile were unchanged.

**GO for Step 8.1** under the documented Step 6.2 assumption. The next permitted work is rendering the standalone test. Phase 7 exposes internal replay eligibility. A witness still requires successfully executed detached checks from Phase 8.

Changes include `verdict.py`, `contracts.py`, `replay.py`, the verdict, contract, state and replay tests, the decision matrix, the report-to-replay receipt and the progress, test matrix and decision records. Work took about 12 minutes elapsed from baseline `ccf4144`, including the focused tests.
