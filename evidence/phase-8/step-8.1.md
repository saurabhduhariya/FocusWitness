# Step 8.1 standalone test renderer

December 15, 2026 (IST). Step 7.2 provided the verified replay input. Step 8.1 made zero Groq requests.

`export.render(intent, validated_plan)` revalidates the frozen intent, portable plan and keyboard grammar. It embeds semantic names and actions as Python literals, then parses, compiles and checks the rendered import allowlist. The wheel includes the reviewed template. The file reads its entry from `FOCUSWITNESS_BASE_URL` on numeric loopback, uses sandboxed Chromium and restricts loads to the entry and same-origin static resources. The approved build registry and same-bytes subprocess certification belong to Step 8.2.

The template shares the replay engine's visibility, focus and subject probes. Real keyboard navigation resolves exact roles and names in the current case, including after a row reorder. The generated test checks the original opener, visible subject-bound modal, focus inside it, dismissal, closure and settled focus. Browser faults and unsupported identity changes interrupt the comparison. A reached mismatch raises `FocusReturnMismatch` at one named site and carries machine-readable actual and expected identities for the next step's harness.

[Reviewed generated source](step-8.1-test_focus.py.txt) has SHA-256 `54615726f0ea6f5ea009656eb79d58673172e336642b68e6651284e8e6f9adee`. The fixture retains the `.txt` suffix so ordinary project test discovery cannot collect it directly. Smoke tests wrote the identical rendered bytes to `test_focus.py` in a temporary directory.

Step 8.2 retained these historical bytes and added the version 2 renderer fixture with structured pytest observations. [Certified source](step-8.2-test_focus.py.txt)

## Verification

- The first unit run had three passes and one failure. The unsupported navigation correctly raised a keyboard boundary error. The renderer now reports such failures as contract errors before rendering.
- The first export-only browser and unit run passed 10 checks in 18.36 s. The final run passed **12 checks in 22.48 s**, exit 0. The reference and reordered reference passed. The candidate raised the named final-focus mismatch. Page error, close timeout and opener removal raised guards. The optional return target and the hidden Close control passed on independent fixtures.
- The export lock was produced from the exact dependency and wheel metadata already pinned in `uv.lock` after the initial offline compilation could not resolve the default index. Hash-enforced offline installation from the explicit PyPI cache installed seven packages into a fresh CPython 3.11 export environment. A process in that environment confirmed that neither FocusWitness nor OpenMinion was importable.
- Ruff lint, Ruff format, the offline project lock check and `git diff --check` passed. The offline wheel build succeeded and the wheel resource listing included the template. Fixture sources, oracle labels and the project lock were preserved.

## Reproduction

```fish
set -lx UV_CACHE_DIR "$PWD/.uv-cache"
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
uv venv --offline --python .venv/bin/python /tmp/focuswitness-step81-export
uv pip sync --offline --default-index https://pypi.org/simple --python /tmp/focuswitness-step81-export/bin/python --require-hashes --only-binary :all: requirements-export.lock
set -lx FOCUSWITNESS_EXPORT_PYTHON /tmp/focuswitness-step81-export/bin/python
.venv/bin/python -m pytest -q --tb=short tests/unit/test_render.py
uv build --offline --no-sources --default-index https://pypi.org/simple --wheel --out-dir /tmp/focuswitness-step81-wheel
```

**GO for Step 8.2.** The current checks cover rendering, import restrictions, literal handling and single executions on the assigned controls. They establish the renderer gate. Witness certification requires three matching detached outcomes per relevant build under the trusted supervisor.

Files include `export.py`, the packaged template, the two export requirements files, `pyproject.toml`, renderer tests, the reviewed source fixture and the verification records. The step took approximately 10–15 minutes elapsed from `2915e76`, including offline setup and checks. No commit was made.
