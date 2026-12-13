# Phase 4 verification

**December 13, 2026 (IST) · VERIFIED · GO for Step 5.1.** The browser worker, observation, and keyboard checks satisfy the Phase 4 gate for reviewed local fixtures. Phase 5 implementation remains unstarted.

## Findings and corrections

- **4.1 · Isolation.** The worker previously trusted the response returned at any allowlisted path. It now checks the registered asset's MIME type, length and digest before rendering, and applies the host-approved CSP. The snapshot reader opens files without blocking on a FIFO and still checks that the opened file is regular. The worker reaps its process group when the leader crashes. The tests exercise a substituted response, malformed origin, worker cancellation, and listener and child cleanup. [Isolation tests](../tests/browser/test_isolation.py)
- **4.2 · Observation.** The accessible dialog name must match the actual modal node in Playwright and agree with the visible AX tree. The resolver also rejects background controls while a modal is open. The isolated worker now returns typed, bounded observations and maintains a cache scoped to the current context. Its tests cover hidden and disabled controls, duplicate labels, stale handles and cursors, ARIA names, and rejection of an unnamed modal beside a labelled dialog. [Observation tests](../tests/browser/test_observe.py)
- **4.3 · Keyboard.** A host-confirmed prefix runs through the typed worker pipe using the same physical interpreter as direct replay. It checks the persistent boundary faults before further actions and returns the partial trace on failure. The interpreter binds the actual opener and modal nodes, refuses a replacement modal, rejects ungrounded activation, and keeps accessible-tree reads outside the timed sample loop. The terminal snapshot must still be closed and agree with final focus. [Keyboard tests](../tests/browser/test_keyboard.py)

The end-to-end worker test resolves the held-out Spruce control, opens the dialog, presses Tab to reach Close, dismisses with Space and confirms return to the invoker. A separate fixture triggers a disallowed request on focus. Its guarded prefix stops before activation, and the harmless loopback recorder receives nothing. The browser boundary remains scoped to reviewed local static builds.

The [worker receipt](phase-4-worker.json) contains an actual baseline observation, terminal observation, physical-key trace and teardown checks. The worker reaped cleanly, its registry was empty, and the loopback listener refused a new connection.

## Verification procedure

The checks ran in a fresh environment installed with `uv sync --locked --offline`. Set `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` before invoking pytest. Chromium 160.0.8195.19 ran with sandboxing enabled.

An intermediate hardened run recorded 43 passes and four failures because accessible-tree reads inside the timed sampler could exceed 50 ms. After separating identity reads from sampling, the focused Phase 4 suite passed 48 tests in 116.29 s. The final offline run includes the last snapshot and worker guard changes.

| Command | Mode | Exit | Result |
|---|---|---:|---|
| `python -m pytest -q tests/unit` | Host unit tests | 0 | 168 passed in 3.97 s |
| `python -m pytest --tb=short -q -m 'not live_model'` | Full offline suite with sandboxed Chromium | 0 | 269 passed, 5 live deselected in 247.57 s |
| `uv lock --check --offline`, `ruff check .`, `ruff format --check .`, `git diff --check` | Lockfile and static checks | 0 | Passed |

The final run's per-file results include 28 isolation, 13 observation and eight keyboard tests. This is 49 Phase 4 checks and 92 browser tests in total. The focused effort was not timed separately from test execution.
