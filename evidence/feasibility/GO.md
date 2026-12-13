# Phase 1 feasibility and exit gate

Updated December 13, 2026 (IST).

## Gate decisions

- **Step 1.3 (Experiment B — independently witness the focus change): GO / VERIFIED.** All Step 1.3 success criteria passed on real sandboxed Chromium using physical keyboard events (`Tab`, `Enter`, `Escape`), Playwright role/AX grounding, DOM handle identity comparison, 200 ms post-close settle sampling, 3x repetition across both row orders, and the `blocked_open` negative control.
- **Step 1.2 (Experiment A) · VERIFIED.** OpenMinion 0.1.26 drove the read-only browser observation through live GPT-OSS 120B on all four cases. The provider call ID, executed tool body, and browser-grounded ID matched in each case. The live no-tool and offline unlisted-tool controls passed. [Experiment A evidence](A/README.md)
- **Phase 1 exit · GO for Step 2.1.** The pinned runtime and both experiments have evidence. Failed exchanges are retained in the Experiment A ledger. Step 1.3 had already been verified when final Step 1.2 validation began. The next permitted implementation is the typed boundary in Step 2.1 when assigned. [Runtime preflight](step-1.1.md) · [Work order](../../docs/planning/planning/PHASES_00_05.md)

## Measured environment & artifact digests

| Item | Observed value |
|---|---|
| OS / Kernel | `Linux 7.3.8-zen1-1-zen` (Garuda Linux x86-64) |
| Python / Playwright | Python `3.11.18`, Playwright `1.66.0` |
| Browser | Chromium Headless Shell `160.0.8195.19`, `chromium_sandbox=True` |
| Browser isolation | Fresh disposable `BrowserContext` per `run_probe` (`1280x800`, `en-US`, `UTC`, `reduced_motion="reduce"`, `service_workers="block"`, WebSockets closed, only `GET http://focuswitness.test/bookings` fulfilled) |
| Assertion site (focus) | `probes/focus_pair.py:final_focus_identity` |
| Assertion site (blocked open) | `probes/focus_pair.py:open_dialog_visible` |
| `probes/focus_pair.py` SHA-256 | `01d8245bdac79dc8c6522df761ab90b26fc22537f88ac2a5b2d66c4940e62d6f` |
| `fixtures/dev/probe/focus_candidate.html` SHA-256 | `64fc44b2ad0fbbb8a7088f968b81d943e7b0baf8781d260bfbd8ab4a92ff157e` |
| `fixtures/dev/probe/focus_reference.html` SHA-256 | `3084e88b664427ab5d0719d12cf8d6d747b1d62610e02d50c2ebe7ce18b387a9` |
| Candidate `("Delta", "Alpha")` build SHA-256 | `9aa394d3bc702308d491ce6a1883a4924ec2b02f4b07209d9b5ca5a7342ee83e` |
| Reference `("Delta", "Alpha")` build SHA-256 | `9b7bfe74e078180ed7dd1ef40aba0570201f5c0546f69c5962ec1a9ed951605b` |
| Candidate `block_open=True` build SHA-256 | `a80e1b7e99572f97cfb3f4100729e4c7a6eee989648d7b2f004424cc6d915592` |

## Trace artifacts (`evidence/feasibility/B/`)

Generated directly by running:

```bash
PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" .venv/bin/python -m probes.focus_pair --write-evidence
```

| Artifact | Build / Scenario | Rows | Key sequence | Status / Failed stage / Reason | Invoker -> Final identity |
|---|---|---|---|---|---|
| `candidate_alpha_delta.json` | Candidate (`focus_candidate.html`) | `["Alpha", "Delta"]` | `["Tab", "Tab", "Enter", "Escape"]` | `FOCUS_MISMATCH` / `final` / `wrong-focus` | `Delta/Edit` -> `Alpha/Edit` (`final_matches_invoker: false`) |
| `reference_alpha_delta.json` | Reference (`focus_reference.html`) | `["Alpha", "Delta"]` | `["Tab", "Tab", "Enter", "Escape"]` | `PASS` / `null` / `focus-restored` | `Delta/Edit` -> `Delta/Edit` (`final_matches_invoker: true`) |
| `candidate_delta_alpha.json` | Candidate (reordered) | `["Delta", "Alpha"]` | `["Tab", "Enter", "Escape"]` | `FOCUS_MISMATCH` / `final` / `wrong-focus` | `Delta/Edit` -> `Alpha/Edit` (`final_matches_invoker: false`) |
| `reference_delta_alpha.json` | Reference (reordered) | `["Delta", "Alpha"]` | `["Tab", "Enter", "Escape"]` | `PASS` / `null` / `focus-restored` | `Delta/Edit` -> `Delta/Edit` (`final_matches_invoker: true`) |
| `blocked_open.json` | Candidate (`block_open=True`) | `["Alpha", "Delta"]` | `["Tab", "Tab", "Enter"]` | `UNREACHED` / `open` / `dialog-not-open` | `Delta/Edit` -> `null` (`final_matches_invoker: null`) |
| `comparison_alpha_delta.json` | Pair comparison (`("Alpha", "Delta")`) | `["Alpha", "Delta"]` | Identical | `discriminates: true`, `pre_final_stages_match: true`, `stage_diffs: []` | `Alpha/Edit` vs `Delta/Edit` |
| `comparison_delta_alpha.json` | Pair comparison (`("Delta", "Alpha")`) | `["Delta", "Alpha"]` | Identical | `discriminates: true`, `pre_final_stages_match: true`, `stage_diffs: []` | `Alpha/Edit` vs `Delta/Edit` |

## Stage-by-stage trace comparison & settle behavior

- Across both `("Alpha", "Delta")` and `("Delta", "Alpha")`, `candidate` and `reference` traces match identically through `initial`, `navigate`, `activate`, `open` (`dialog_visible=true`, `dialog_name="Edit booking"`, `dialog_subject="Delta"`, `focus_inside_dialog=true`, `active_identity={"role": "button", "name": "Cancel", "context": "Edit booking"}`), and `dismiss`, and both satisfy all `closed` lifecycle invariants (`dialog_visible=false`, `dialog_name=null`, `dialog_subject=null`, `focus_inside_dialog=false`) with `page_errors=[]` and `blocked_requests=[]`.
- An earlier capture observed a brief return to `Delta/Edit` before the candidate close listener moved focus to `Alpha/Edit`. The December 13 reordered capture observed `Alpha/Edit` from the first sample through 200 ms. Both captures meet the 100 ms stable-tail criterion.
- Under row reordering (`("Delta", "Alpha")`), `Tab` count dropped from 2 to 1 while `invoker_identity` remained `Delta/Edit`, reference still restored `Delta/Edit` (`PASS`), and candidate still diverted focus to `Alpha/Edit` (`FOCUS_MISMATCH`).
- Under `block_open=True`, `Tab` reached `Delta/Edit` and `Enter` was pressed, then `open` failed after `STAGE_WAIT_MS` (`2000 ms`) with `status="UNREACHED"`, `failed_stage="open"`, `reason="dialog-not-open"`, `final_identity=null`, and `final_matches_invoker=null`, and `compare_traces` returned `discriminates=false` without raising.

## Verification runs & 3x repetitions

The December 13 review found that the evidence command previously exited 0 even if its traces failed. It now writes the comparisons for both row orders and exits 1 if either pair fails the expected focus differential or if the blocked-open control fails. The command preserves the traces for diagnosis. The fixture source is unchanged. The live Step 1.2 receipts remain the provider evidence.

The review used a fresh environment from `uv sync --locked --offline`. It took approximately 0.1 hours of elapsed work. With the project-local Playwright browser and plugin autoload disabled, the review produced these results.

| Review command | Mode | Exit code | Result |
|---|---|---:|---|
| `python -m probes.focus_pair --write-evidence` | Sandboxed Chromium | 0 | Seven JSON artifacts. Both row orders discriminate. The blocked-open case stops at `open`. |
| `python -m pytest -q tests/browser/test_probe_pair.py` | Sandboxed Chromium and simulated command artifacts | 0 | 10 passed in 15.65 s |
| `python -m pytest -q -m 'not live_model'` | Offline including sandboxed Chromium | 0 | 19 passed, 5 deselected in 32.03 s |
| `ruff check .`, `ruff format --check .`, `git diff --check` | Static checks | 0 | Passed |

The receipt audit matched the browser traces to the probe and rendered fixture hashes, recomputed both comparisons, and checked the five previously recorded live Groq results. The following table records the original December 12 Experiment B run.

| Command | Mode | Exit code | Result |
|---|---|---|---|
| `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" .venv/bin/python -m probes.focus_pair --write-evidence` | Sandboxed Chromium | `0` | Wrote 6 JSON evidence files to `evidence/feasibility/B/` |
| `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q tests/browser/test_probe_pair.py` | Sandboxed Chromium (includes 3x repeat tests on both row orders, 2x `block_open` negative controls, fault-marker check, and JSON trace comparison) | `0` | `6 passed in 10.82s` |
| `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q -m 'not live_model'` | Offline + Sandboxed Chromium | `0` | `15 passed, 5 deselected in 21.17s` |
| `PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" .venv/bin/python scripts/check_environment.py` | Local host + Sandboxed Chromium | `0` | `3 passed in 2.43s` |
| `.venv/bin/ruff check . && .venv/bin/ruff format --check . && git diff --check` | Offline static checks | `0` | Clean |
