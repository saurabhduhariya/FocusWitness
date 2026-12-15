# Step 10.2 offline CLI verification

December 15, 2026 (IST). The installed CLI now inspects a sealed bundle, independently verifies its plan in a linked run, checks the exact regenerated file, and requests approval for publication. It rejects forged or corrupt inputs before starting browser execution. `evaluate` validates and reports its explicit engine boundary.

## Verification

| Procedure | Observed outcome |
| --- | --- |
| `focuswitness --json inspect examples/recorded-run` | Exit 0. One JSON result for the sealed witness, with the recorded candidate and reference stages and six checks. |
| `focuswitness --json verify examples/recorded-run --fresh-browser` | Exit 0. Fresh linked replay reached `WITNESSED` with three candidate failures at the final focus comparison and three reference passes. |
| `focuswitness --json check-export examples/recorded-run --shuffle-rows` | Exit 0. Reordered builds reached the same differential on the same certified test hash. |
| Fresh replay with swapped builds or a reference that cannot open its modal | Exit 4. `INCONCLUSIVE/control-mismatch` and `INCONCLUSIVE/reference-invalid` respectively. |
| Altered generated file in an imported bundle | Exit 7 before browser startup. |
| Offline publication | Explicit denial exited 6 and left the destination empty. A subsequent affirmative approval published the exact certified bytes into a temporary project, exit 0. |
| `evaluate --arms A --manifest cases/dev/manifest.json --out <new-dir>` | Recognized and verified the pinned historical two-case inventory, reported grammar drift and returned `benchmark-engine-unavailable`, exit 7. No benchmark output directory was created. |

The [recorded comparison receipts](step-10.2-offline.json) contain the actual replay IDs, parent IDs, semantic results, pytest statuses and hashes. The offline tests used an SDK import trap and removed the provider credential from the subprocess. The wheel built offline and its CLI loaded the recorded example from an unrelated working directory.

```fish
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
set -lx FOCUSWITNESS_EXPORT_PYTHON /tmp/focuswitness-step81-export/bin/python
.venv/bin/python -m pytest -q tests/e2e tests/integration/test_investigate.py tests/unit/test_intent.py tests/unit/test_state.py --tb=short
.venv/bin/python -m pytest -q -m 'not browser' tests/e2e tests/integration/test_evidence.py tests/integration/test_publish.py --tb=short
uv build --offline --no-sources --default-index https://pypi.org/simple --wheel --out-dir /tmp/focuswitness-phase10-wheel
```

The browser and offline runs passed 85 and 60 tests respectively. The broader diagnostic run that included the existing strict corpus suite exposed nine historical grammar mismatches. The current grammar includes the later verification schema. The frozen data and the strict scoring check were preserved, and the CLI validates the exact pinned historical splits only for the unavailable dispatch. Phase 12 needs to requalify the scoring inputs.

Files include the CLI, replay intent binding, resource builder and package data, benchmark validation boundary, and end-to-end tests. The offline command work and reviews took approximately 15 minutes elapsed and overlapped the live verification.

**Step 10.2 offline gate verified. Phase 10 is NO-GO for Step 11.1** until the live author command produces a witnessed run.
