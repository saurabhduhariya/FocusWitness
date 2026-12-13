# Phase 3 verification

**December 13, 2026 (IST) · GO for Step 4.1.** The fixture family passed its independent Chromium oracle and the sealed corpus verified as two development cases and six held-out cases. The [fixture provenance and case inventory](../docs/FIXTURES.md) describe the solo-author exposure and test assets.

## Review findings

- **3.1 · Browser truth.** The existing tests walked the physical keys for 19 fixture variants across three resets, including hidden and removed openers, invalid dialog lifecycle, page errors and a confirmed alternate return target. The review aligned the oracle's open and close budget with the two-second work order, required an observed 100 ms stable focus tail, and compared return to the actual opener node. See the [oracle tests](../tests/browser/test_fixture_truth.py) and [original trace receipt](fixtures/step-3.1-traces.json).
- **3.2 · Sealed corpus.** The previous tests checked the saved receipt without replaying the sealed fixtures. The expanded browser suite checks both builds of all eight cases across three resets plus one reorder for each build whose case supports reordering. H2 uses a real Tab to reach Close and presses Space. H3 exercises Enter and Space. The guard cases remain ambiguous at intake to the browser walk or unreachable at dialog open. The loopback server exposes only the selected build's allowlisted assets. See the [original corpus receipt](fixtures/step-3.2-corpus-truth.json).
- **3.2 · Freeze and projection.** Projection revalidates the corpus and the selected tree before returning the agent view. The neutral handle carries no filenames or fingerprints. The host retains the root and manifest. Tests exercise asset, label, input and descriptor drift, contradictory labels, grammar drift, a pinned freeze, and resealed examples that reach the root-overlap and build-reversal guards. See the [corpus code](../src/focuswitness/corpus.py) and [unit tests](../tests/unit/test_corpus.py).

The fixture sources, labels and sealed manifest bytes were preserved. The freeze digest is `e2b137ea152f246160905f4935771b513311f539e3fd80a9152cba3488ebe29e`. The local tag is `corpus-v1`. Phase 4 remains unstarted.

## Verification

The review used CPython 3.11.18, Playwright 1.66.0 and sandboxed Chromium 160.0.8195.19 in a fresh `uv sync --locked --offline` environment. Browser commands used `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.

| Command | Mode | Exit | Result |
|---|---|---:|---|
| `python -m pytest -q tests/browser/test_fixture_truth.py tests/unit/test_corpus.py` | Final Phase 3 checks, sandboxed Chromium and host unit tests | 0 | 48 passed in 83.68 s |
| `python -m pytest -q -m 'not live_model'` | Offline and real Chromium | 0 | 220 passed, 5 deselected in 82.40 s |
| `python scripts/check_environment.py` | Key-free preflight with sandboxed Chromium | 0 | 3 passed in 2.80 s |
| `uv lock --check --offline`, `ruff check .`, `ruff format --check .`, `git diff --check` | Static | 0 | Passed |

The full offline run preceded the final timing assertions in the oracle test. The targeted run verifies those stricter assertions on the committed code. A separate host invocation verified the pinned freeze digest and the 2/6 split. Focused time was not tracked separately from test execution.
