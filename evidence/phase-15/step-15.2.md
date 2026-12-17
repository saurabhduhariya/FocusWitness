# Step 15.2 · Hosted release candidate gate

Step 15.1 local packaging checkpoint `bd878e0a4947005a3e1ce72a5698ed42b8b32d24` passed on Garuda Linux. The [local receipt](step-15.1.md) records the exact versions, wheel hash, editable and wheel smoke results, detached failure location, 729 offline passes and zero skips. The [hygiene review](release-hygiene.md) and [installed license inventory](dependency-licenses.md) passed their bounded checks.

The [offline distribution workflow](../../.github/workflows/ci.yml) replaces the preliminary setup smoke with a serial Ubuntu 24.04 x86-64 qualification job on push and pull requests. It verifies the published uv 0.13.14 archive checksum, acquires CPython 3.11.18 with the exact judge-card command, checks the app lock export, installs the existing hashed build, runtime and detached dependencies, and builds the wheel offline with its pinned backend. It installs the Playwright Chromium revision and matching Ubuntu libraries, applies a browser-specific AppArmor user-namespace profile when needed, and requires successful browser launch with Chromium's sandbox enabled. Ruff, complete offline pytest with strict markers and JUnit, and the installed editable and wheel judge workflows are mandatory. The JUnit check rejects errors, failures and skips. The unchanged standalone test must still fail on the candidate at the final focus assertion and pass on the reference.

The job uses read-only repository permissions, a revision-pinned checkout with credentials persistence disabled, and key-free subprocess environments. It writes sanitized verification facts to the job summary. The full JUnit file stays in runner temporary storage. Workflow YAML and Bash syntax checks passed locally. The local CI-equivalent used cached CPython, libraries and browser, so fresh hosted acquisition and Ubuntu package installation remain part of the hosted gate.

The dedicated `phase-15-rc1` branch triggered [hosted run 49979284919](https://github.com/saurabhduhariya/FocusWitness/actions/runs/49979284919) on `eb3a7e7f621ba2194abc147bc3ca7ba21813e8d5`. The hosted checksum and fresh CPython acquisition step passed, as did the three hashed installs, Ubuntu Chromium setup and Ruff. The suite returned 721 passed, eight failed and 16 deselected in 753.67 s. JUnit recorded zero skips. All eight failures were generated-render smoke tests that overrode the configured Chromium cache with the checkout's `.ms-playwright` path. The test launcher now honors `PLAYWRIGHT_BROWSERS_PATH` and retains its checkout fallback. The generated test bytes, sandbox, fixture and assertion logic are unchanged. The second hosted run must qualify the corrected SHA. The proposed tag is `v0.1.0rc1`.

The targeted `pytest -q --strict-markers tests/unit/test_render.py` passed all 12 tests in 14.01 s from a temporary source tree with no checkout-local browser cache, using the existing Chromium through `PLAYWRIGHT_BROWSERS_PATH`. Ruff lint and format checks also passed.

## Hosted pass and candidate approval

[Hosted run 49981347780](https://github.com/saurabhduhariya/FocusWitness/actions/runs/49981347780) completed successfully on candidate `d696f47180a55cc4c624e3e2902c25f3a40a9d7d`, branch `phase-15-rc1`, on December 17, 2026. The Ubuntu 24.04 x86-64 job ran from 05:09:29 to 05:27:11 UTC. The job summary and sanitized step output are available on the run page.

| Gate | Hosted observation |
|---|---|
| Fresh acquisition and locks | The exact judge-card bootstrap passed with checksum-verified uv 0.13.14, CPython 3.11.18 and independent hashed editable, wheel and detached installs. |
| Browser | Playwright 1.66.0, Chromium Headless Shell 160.0.8195.19 revision 1259. Ubuntu library installation and sandboxed doctor probes passed. |
| Full offline suite and Ruff | **729 passed, 16 live tests deselected** in 941.87 s. JUnit recorded zero failures, zero errors and zero skips. Ruff lint and format passed. |
| Installed distribution | Editable and wheel smoke passed outside the checkout. Doctor, recorded inspection, fresh verification, reordered export verification and the plain TUI each exited 0. The wheel contained all 43 expected package files, plus its distribution metadata and MIT license. |
| Detached execution | Candidate exit 1 at `FocusReturnMismatch` line 785. Reference exit 0 with one pass. The file SHA-256 was `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce` across both. The reordered pair produced three candidate failures and three reference passes. |
| Wheel | `focuswitness-0.1.0rc1-py3-none-any.whl`, hosted SHA-256 `4d45e292c6eb35c4cb48f48581dfb3b07d10528b8ce5fba3973b4cdfce082bc3`. The locally tested build has its own hash in the Step 15.1 receipt. |

**Step 15.2 verified. GO for Phase 16.** The candidate passed the exact hosted gate with zero hosted model requests and the frozen evidence preserved. The proposed `v0.1.0rc1` tag awaits operator authorization and must target the CI-qualified commit above. The final receipt is recorded in a separate evidence commit. Phase 16 work remains separate.

```bash
git tag -a v0.1.0rc1 d696f47180a55cc4c624e3e2902c25f3a40a9d7d -m 'FocusWitness 0.1.0rc1'
git push origin refs/tags/v0.1.0rc1
```
