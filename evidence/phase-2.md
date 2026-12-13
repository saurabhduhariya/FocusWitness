# Phase 2 verification

**December 13, 2026 (IST) · VERIFIED · GO for Step 3.1.** The Phase 2 entry point installs correctly, the typed contracts reject invalid input and evidence, and the run controller enforces revision and export boundaries. Phase 3 implementation remains unstarted.

## Review findings and corrections

- **2.1 · Contracts.** Reject numeric overflow and parser-limit errors through the structured validation boundary. Paired replays must agree on the expected focus. Detached checks must name the same test node and use distinct trial numbers per build. See [contracts](../src/focuswitness/contracts.py) and [contract tests](../tests/unit/test_contracts.py).
- **2.2 · Controller and evidence.** A witness or provisional mismatch requires a verifier-attributed result bound to the same run, intent, plan and artifact. Intent and export approval records enforce their authorizing actors. An export denial after approval cancels export without changing the investigation verdict. Diagnostic writes cannot create reserved state events. Recovery rejects inconsistent source state and checks the file snapshot under lock before trimming a partial line. See [controller](../src/focuswitness/state.py), [event log](../src/focuswitness/evidence.py) and [state tests](../tests/unit/test_state.py).
- Recovery can still read existing valid logs. It rejects legacy finalization records that lack required verifier evidence. A partially written tail can be discarded only when the file is unchanged since it was read. Verified terminal attempts remain readable and can be linked to a fresh retry through the existing controller API.

## Verification

Used CPython 3.11.18 and the existing `uv.lock`. The clean install set `UV_PROJECT_ENVIRONMENT` to a temporary path and used the project-local uv cache and Python installation. Browser tests used `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"` with Chromium sandboxing enabled. Pytest plugin autoload was disabled.

| Command | Mode | Exit | Result |
|---|---|---:|---|
| `uv lock --check --offline` and `uv sync --locked --offline` | Cached locked installation | 0 | Lock resolved and editable package installed in a fresh environment |
| `focuswitness --help` | Installed CLI | 0 | Argparse help displayed |
| `python -m pytest -q tests/unit` | Host-only contracts and state | 0 | 153 passed in 2.36 s, including 106 contract tests and 47 state tests |
| `python -m pytest -q -m 'not live_model'` | Fresh environment and sandboxed Chromium | 0 | 172 passed, 5 live cases deselected in 31.27 s |
| `ruff check .`, `ruff format --check .`, `git diff --check` | Static | 0 | Passed |

The concurrency check also restored the persisted result and confirmed one verified `WITNESSED` state after competing finalizations. The suite verifies SDK and Playwright import independence, run isolation, transactional export state, and disk-write failure recovery. Live provider verification remains recorded in the [Phase 1 gate](feasibility/GO.md).
