# Step 9.1 durable run evidence

December 15, 2026 (IST). The supervisor seals a completed investigation under its existing private run directory. It stores the approved case and build manifests, canonical intent and plan, ordered events, available observations and semantic replay traces, generated source, detached checks and result. The final manifest binds the inventory, timestamps, runtime versions and available provider metadata. The result lists omitted stages and leaves unobserved usage null.

The offline reader walks existing directories without following symlinks and checks the exact inventory, sizes, file hashes, ordered events and terminal state. It validates a bounded in-memory snapshot. A failed or interrupted seal leaves the run inspectable as incomplete, with recovery through a new linked attempt. No SDK databases, raw model prompts, full browser recordings, screenshots or environment variables enter the bundle. Only the field-allowlisted summary is suitable for sharing by default.

## Verification

- The initial run of `.venv/bin/python -m pytest -q tests/integration/test_evidence.py tests/unit/test_state.py` reported one failure and 63 passes. The fixture assertion expected 11 entries. The verified inventory contains 12 payload files, including both build manifests, and the corrected assertion checks the exact inventory and digests.
- The corrected command passed **64 tests in 0.97 s**, exit 0. It exercised the event/state gate, private file modes, duplicate run IDs, null usage, secret and personal-data sentinels, invalid paths and schemas, symlinks, FIFOs, oversized payloads, ENOSPC and a child killed with SIGKILL after writing the result. The interrupted run had no manifest, and the reader refused it.
- The offline real-browser command `.venv/bin/python -m pytest -q --basetemp <fresh-temp>/pytest -m browser tests/export/test_detached.py` passed **2 tests in 24.90 s**, with 12 deselected, exit 0. It used `PLAYWRIGHT_BROWSERS_PATH=$PWD/.ms-playwright` and the Phase 8 export-only interpreter. The witnessed pair and provisional candidate-only result both sealed. No Groq calls were made.
- The [reviewed synthetic witness bundle](../../examples/recorded-run/step-9.1-witness.zip) contains run `58a3ecc4-7459-4112-9347-fabcceac46f3`, its manifest and all 12 payload files. It contains the approved synthetic booking fixture and typed semantic traces. The separate [public summary](../../examples/recorded-run/summary.json) contains only fixed labels and numeric measurements.

The step took approximately ten minutes elapsed. Files include the evidence manager, pinned filesystem helpers, exploration telemetry handoff, Phase 8 terminal sealing handoff and the integration fixture and tests. The Git example is a manually selected synthetic snapshot. Real private run directories stay local.

**GO for Step 9.2.** The publisher can take an integrity-checked bundle and evaluate a separate, human-approved write.
