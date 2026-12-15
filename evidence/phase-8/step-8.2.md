# Step 8.2 detached certification

December 15, 2026 (IST). Verified the full Step 8.2 gate from the recorded Step 7.2 plan and the approved static snapshots. The run used independent sandboxed Chromium replay, fresh browser processes for the standalone test and zero Groq requests. The existing Step 6.2 live quota record still applies.

The host regenerates the version 2 test, compares it with the private artifact and runs its read-only bytes in a fresh temp directory per trial. The supervisor audits the CPython 3.11 export environment against the seven-package lock, rejects the developer environment, validates the registered URL and build role, and controls the child's environment and pytest configuration. The hook records the selected node, setup/call/teardown, exception type and source location, process exit and semantic focus observations. The host checks the receipt nonce and file hashes before applying the independent replay decision. Detached execution ignores console output for certification.

## Results

| Check | Observed outcome |
| --- | --- |
| Paired candidate | Three exit-1 calls at the final `FocusReturnMismatch` assertion. Focus reached the reported wrong destination after the complete modal lifecycle. |
| Paired reference | Three exit-0 calls on the identical file hash. Focus returned to the intended opener. |
| Plain pytest in a temporary directory | Candidate exited 1 at `FocusReturnMismatch`. Reference and reordered reference each exited 0 with one pass. |
| Swapped registered URLs | `INCONCLUSIVE` with `registered-build-mismatch` before launching pytest. |
| Unreachable modal | Exit 1 with `ReplayGuard` at `open` and `dialog-not-open`. The supervisor classified it as `other-fail`. |
| Candidate only | Three matching exit-1 trials yielded `OBSERVED_MISMATCH` with `reference-absent`. |
| Invalid receipts or source | Rejected altered nonce, hash and source line, collection/setup/teardown failures, skipped and xfailed tests, timeout and success text without a receipt. |

Run `422dd495-b8de-4b29-a2b3-99a23e642eca` reached `WITNESSED`. The candidate landed on Alpha’s Edit button and the reference returned to Delta’s Edit button. The [paired witness and subprocess receipts](step-8.2-first-witness.json) record all six trial identities, timings, phase reports and focus results. The [verified standalone source](step-8.2-test_focus.py.txt) has SHA-256 `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce`. The worktree runner writes the raw traces, generated file, receipts and verification into a private run directory before writing the terminal transition. Phase 9.1 covers the complete shareable bundle and inspection contract.

## Reproduction

```fish
set -lx UV_CACHE_DIR "$PWD/.uv-cache"
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
uv venv --offline --python .venv/bin/python /tmp/focuswitness-step81-export
uv pip sync --offline --default-index https://pypi.org/simple --python /tmp/focuswitness-step81-export/bin/python --require-hashes --only-binary :all: requirements-export.lock
uv pip check --offline --python /tmp/focuswitness-step81-export/bin/python
set -lx FOCUSWITNESS_EXPORT_PYTHON /tmp/focuswitness-step81-export/bin/python
set -lx FOCUSWITNESS_PHASE82_EVIDENCE "$PWD/evidence/phase-8/step-8.2-first-witness.json"
.venv/bin/python -m pytest -q tests/export/test_detached.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The paired check starts the approved fixture servers and invokes export Python with `-I -m pytest -q --noconftest /absolute/path/to/test_focus.py` for each of the three registered fixture URLs. The explicit evidence environment variable writes a fresh receipt with a new run ID and trial durations. The normal test invocation leaves that variable unset.

The initial focused regression run passed 173 tests in 69.11 s, exit 0. Three subsequent host-only fault tests passed in 0.49 s, exit 0. The next detached suite returned exit 1 after 41.29 s with 12 passes and two `identity-unstable` failures at the final stage on the plain reference and candidate-only runs. The standalone sampler had added a full sleep after the browser calls. It now schedules the next probe from the start of the current sample and enforces the same 50 ms maximum gap, 200 ms window and 100 ms stable tail. The export environment compatibility check passed with seven installed packages, exit 0.

The final command `.venv/bin/python -m pytest -q tests/export/test_detached.py tests/unit/test_render.py tests/unit/test_verdict.py` passed **176 tests in 69.60 s**, exit 0. That run included all 14 assigned detached checks. Ruff lint, Ruff format and `git diff --check` also exited 0. A separate SHA-256 check matched the reviewed source to the recorded certified bytes.

Step 8.2 took approximately 15 minutes elapsed. Files changed include `src/focuswitness/testcheck.py`, `src/focuswitness/_pytest_trial.py`, the packaged test template, `tests/export/test_detached.py`, the renderer fixture expectation, the Phase 8 source and witness evidence, and the progress, decisions, acceptance and test matrix documents. The work reused the hash-locked Step 8.1 export venv. The Step 8.1 test bytes remain available for comparison. The phase commit includes both verified slices because the Step 8.1 changes were pending at the start of this step.

**GO for Step 9.1.** The tested paired file qualifies as `WITNESSED` and the candidate-only file qualifies as provisional. Step 9.1 is the next authorized implementation gate after this step.
