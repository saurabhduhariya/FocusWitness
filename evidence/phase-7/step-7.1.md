# Step 7.1 guarded replay

December 14, 2026 (IST). The operator authorized treating Step 6.2 as verified for this step. Its recorded live hidden-Cancel gate remains quota-blocked. Step 7.1 used replay and issued zero Groq requests. [Step 6.2 record](../phase-6/step-6.2.md#gate-decision)

The host resolves the plan's evidence IDs to the original typed observations, checks unique enabled controls by stage, and validates the frozen intent and keyboard grammar. Each replay authorizes one build against its case and opens a separate local server and sandboxed Chromium worker. The worker resolves locators inside the new context and verifies the original opener, exact visible modal and subject, dismissal, close and stable final focus. It distinguishes an exact alternative, a removed or replaced opener, and an unrelated final identity. A requested unavailable reference retains its build hash and specific failure. Pair verdicts are assigned in Step 7.2.

The paired receipt contains the exact in-dialog Space dismissal, trace and settle samples for the candidate and reference. The candidate focused Alpha's Edit button after dismissing Delta's editor. The reference returned to the original Delta opener. The traces share a run and intent while binding distinct build hashes and context IDs. [Paired browser receipt](step-7.1-pair.json)

## Reproduction

```fish
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
set -lx FOCUSWITNESS_PHASE7_EVIDENCE "$PWD/evidence/phase-7/step-7.1-pair.json"
.venv/bin/python -m pytest -q --tb=short tests/browser/test_replay.py tests/browser/test_keyboard.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The replay suite uses hand-authored observation ledgers with real Chromium replay. An injected worker crash tests error propagation. The lifecycle, focus and fixture oracle checks use the actual browser.

## Results and gate

- The first focused command exited 1 in 122.95 s with 32 passed and one failed. The failure was a test expectation. Cross-stage evidence correctly failed with a contract error before browser execution. The assertion was corrected.
- The final focused command exited 0 with **42 passed in 184.28 s**. It covers all 19 Step 3.1 variants, eight sealed case pairs, named wrong focus, legal alternative focus, missing and ambiguous controls, off-target activation, a retained closed dialog, remounted opener, focus oscillation, wrong modal subject, wait expiration, page error, injected crash and unavailable reference.
- Inspected the paired trace for independent context IDs, complete fault-free lifecycle, at least 200 ms of settle samples and the expected semantic focus destinations. The replay import loaded neither OpenMinion nor Playwright in the host.
- Ruff, the format check and `git diff --check` exited 0. No dependencies, fixture sources, oracle files or lock entries changed.

**GO for Step 7.2 under the operator-authorized Step 6.2 assumption.** The next permitted work is the pure paired verdict classifier. This verification records per-build focus outcomes and does not certify a witness.

Files include `replay.py`, `browser.py`, `keyboard.py`, `tests/browser/test_replay.py`, the paired receipt and the progress, test matrix and decision records. This slice took about 16 minutes elapsed, including tests, from baseline `5948ea5`. No commit was made.
