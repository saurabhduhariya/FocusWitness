# Step 13.1 · OpenMinion engineering evidence

Started December 16, 2026 (IST) from `70727b7`. The [approved experiment matrix](../../docs/planning/planning/VALIDATION.md#22-sdk-experiment-matrix-and-upstream-triage) and [Step 13.1 work order](../../docs/planning/planning/PHASES_12_17.md#step-131--run-focused-sdk-probes-and-contextualize-findings) set the scope. The installed pin is OpenMinion 0.1.26. The wheel hash, Python and platform versions, profile digest and synthetic request metadata are in the [matrix receipt](sdk-matrix.json).

## Evidence inventory

| Matrix row | Existing evidence reused | Smallest missing contrast and result |
|---|---|---|
| Decorated registration and cleanup | [Phase 5 tool exposure](../phase-5.md) | Introduce the same declaration under a shared registry, a distinct duplicate name and a failing mock turn. Installed registration passed all conditions. |
| Semantic target selection | [Phase 1 four live positive controls and observation-withheld control](../feasibility/A/README.md#verified-live-grounding) · [Phase 11 Gemini witness](../phase-11/gemini-live-witness-02.json) | Recheck host rejection of a mismatched opening receipt. The targeted integration control passed. The original Groq trials remain historical. |
| Structured output after tools | [Phase 6 clarification](../phase-6/step-6.2.md) · [Phase 11 validation recovery](../phase-11/gemini-recovery.md#step-112--terminal-clarification-follow-up) | Matched valid no-tool and tool cases returned typed results. The invalid tool case recorded a completed body and rejected malformed JSON. The paired Gemini schema-toggle wire test passed offline. The real matched toggle is pending authorization. |
| Observation size and pagination | [Phase 5 and the SDK tool paging tests](../../tests/integration/test_tools.py) | Follow marker position through installed compaction and adapter serialization at 400, 900, 1,400 and 2,400 characters. The long trailing markers disappeared in the single-value condition and survived paging. Both sandboxed browser paging controls passed. |
| Tool policy, approvals and effects | [Phase 5 transient approval and tool receipts](../phase-5.md) · [Phase 11 containment](../phase-11/README.md) | Recheck callback permission, denial, exception and stale references via the existing scoped gate test. It passed. |
| Fresh session isolation | [Phase 6 attempt handling](../phase-6/step-6.2.md) | Inspect outgoing requests after an explicit same-thread continuation and a fresh session with a separate data root. The marker appeared only in the shared thread. |
| Timeout and cancellation | [Phase 12 typed transport diagnostics](../phase-12/reliability-recovery.md#gemini-timeout-diagnostics) | Recheck deadline exhaustion and active browser RPC cancellation. Both passed using installed workers, browser and fake provider transport. |
| Error propagation and cleanup | [Phase 11 recovery receipts](../phase-11/gemini-recovery.md) | Record the real tool effect before malformed output, verify cleanup, and check HTTP status retention on a read error. Both the SDK probe and targeted HTTP control passed. |
| Model and adapter compatibility | [Phase 12 live Gemini development A/B controls](../phase-12/dev-live-v1/summary.md) · [Phase 1 Groq context](../feasibility/step-1.1.md) | Compare signed with unsigned synthetic tool-call replay through the installed compatibility adapter. The call ID, arguments and tool reply round-trip. The signature does not appear in the outgoing history. [Standalone receipt](gemini-signature.json) |

## Offline verification

The full synthetic matrix exited 0 with **6/6 passing probe groups**. The final host verification of [test_sdk_probes.py](../../tests/integration/test_sdk_probes.py) passed **4 tests in 6.56 s**, exit 0. This repeats the synthetic matrix and checks redaction, failure accounting and a simulated live-contrast stop on HTTP 429. The standalone signature rerun reproduced the same measured result, exit 0. A serial suite of seven existing controls passed **7 tests in 25.58 s**, exit 0, including scoped approval, browser paging, opener grounding, browser-worker cancellation, the original investigation deadline, and HTTP read-timeout accounting. Execution used the locked virtual environment and the existing sandboxed Chromium. The matrix recorded zero hosted requests. A local link check verified 57 relative file and heading targets, and Ruff lint, Ruff format and Git whitespace checks exited 0.

The first sizing fixture omitted the SDK's required synthetic `ActionResult.command_id`, so that condition failed local validation. The first typed-tool fixture answered the SDK's closure request with the wrong reply shape, so even the valid candidate ended as an unverified closure followed by `AgentOutputValidationError`. The corrected synthetic fixture answers the closure judge separately, preserving the same terminal answer contrast. An exploratory run under the restricted command sandbox stalled during SDK runtime startup and was terminated after the host verification passed, exit 143. The recorded matrix and test commands ran on the host with scripted transport and blocked outbound probe HTTP. These exploratory failures are harness and execution observations.

```bash
scratch=$(mktemp -d)
unset GEMINI_API_KEY GROQ_API_KEY OPENAI_API_KEY
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"

timeout --kill-after=5s 90s .venv/bin/python -m probes.sdk_matrix \
  --profile examples/gemini.json --out "$scratch/matrix"
.venv/bin/python -m probes.sdk_signature
timeout --kill-after=5s 90s .venv/bin/python -m pytest -q --tb=short --show-capture=no \
  tests/integration/test_sdk_probes.py
.venv/bin/python -m pytest -q --tb=short --show-capture=no \
  tests/integration/test_exposure.py::test_scoped_approval_gate_enforces_preauth_budget_permanence_stale_and_exception \
  tests/integration/test_tools.py::test_describe_pagination_byte_cap_foreign_tokens_and_reference_rejection \
  tests/browser/test_observe.py::test_pagination_byte_budget_early_spill_oversize_and_ax_node_cap \
  tests/integration/test_recovery.py::test_cancellation_during_browser_rpc_reaps_the_worker \
  'tests/integration/test_recovery.py::test_provider_faults_seal_an_inconclusive_mock_run[timeout-timeout]' \
  tests/integration/test_investigate.py::test_compact_gemini_proposal_expands_only_matching_opening_receipt \
  tests/integration/test_gemini.py::test_gemini_body_timeout_preserves_available_http_status
```

Use an ordinary Linux host on which Chromium can launch with its sandbox enabled. The probe configuration is temporary and the stored receipts contain bounded facts rather than raw model messages or provider signatures. The matrix output directory is newly created per run. The recorded preset, model, profile and request limits are visible in the [probe source](../../probes/sdk_matrix.py).

## Upstream triage

**Step 13.2 DEFERRED.** Repository issue and PR searches used `Gemini`, `thoughtSignature`, `thought_signature` and `thought signature`. There was no direct signature-preservation match in the returned results. Adjacent reports cover the [Gemini preset model](https://github.com/openminion/openminion/issues/1032), [JSON string decoding](https://github.com/openminion/openminion/issues/1087), [schema propagation](https://github.com/openminion/openminion/issues/853), [truncation](https://github.com/openminion/openminion/issues/790), and [exception accounting](https://github.com/openminion/openminion/issues/990). The [Gemini compatibility PR](https://github.com/openminion/openminion/pull/351) addressed system-message composition.

The installed schema, adapter and setup catalog blob hashes respectively are `e4aaef69eba2f136c98a8da4ecb72d72a16444d1`, `703b70fc7262bb0c87f5bc5359a8b362ce3f9ca7` and `4056ce1f632451b157a6301889eb218b7d376715`. All three match the files fetched at upstream [dev commit `9240d6d`](https://github.com/openminion/openminion/commit/9240d6d7673e79846eb6714c0e7451fc4306984f). This is a source comparison. The documented native signature requirement and the compatible adapter representation explain the fixture result. Establishing supported behavior and a user-visible failure for the live compatibility route would require separate investigation. This is a documented local compatibility limitation with a minimal reproduction and a proposed regression criterion. [Google native contract](https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures) · [OpenMinion compatible provider guidance](https://www.openminion.com/docs/examples/providers/compatible-providers/)

The current [contribution guide](https://github.com/openminion/openminion/blob/dev/CONTRIBUTING.md) and [code quality guide](https://github.com/openminion/openminion/blob/dev/CODE_QUALITY.md) specify provider-free `make ci-check` and branch workflow. The [security policy](https://github.com/openminion/openminion/blob/dev/SECURITY.md) calls for private reporting of vulnerabilities. The finding is currently an interoperability observation. The contribution bonus remains unclaimed.

## Pending bounded live contrast

Phase 11 and Phase 12 use different prompts, tool histories and finalization modes. They cannot establish whether supplying an inline JSON schema changes output validity for an otherwise identical short Gemini SDK turn. The proposed controlled contrast sends the same synthetic Cedar row and ID `c_37` to Gemini 3.5 Flash-Lite twice, with fresh sessions, no tools, the same prompt and the same output type. The control omits the inline provider schema. The experimental condition includes it. Both run the same SDK output validation and whole-JSON application check.

- **Measurement** Record the wire schema name or its absence, HTTP status, SDK typed answer validity, exact whole JSON validity and selected ID, reported usage, and elapsed time. A valid answer in both arms is an interpretable observed tie for this fixture. The local synthetic comparison confirmed the schema toggle, with 9,056 and 9,234 request body bytes respectively.
- **Budget** One request per condition, two total, sequential with at least 16 seconds between conditions, 60 seconds per turn, and 128 requested output-plus-thinking tokens per request. Estimated combined input is 4,000–6,000 tokens. The output-plus-thinking ceiling is 256. The runner stops if the first condition lacks exactly one recorded start or HTTP 200, and uses the pinned billing-disabled Gemini profile.
- **Command after authorization** Supply the existing approved `GEMINI_API_KEY` privately in the shell. From the checkout root, use a fresh output directory.

```bash
mkdir -p .runtime
env -u GROQ_API_KEY -u OPENAI_API_KEY .venv/bin/python -m probes.sdk_matrix \
  --profile examples/gemini.json --live-schema-contrast --out .runtime/phase13-live-schema
```

**NO-GO for the Phase 13 exit gate.** The offline matrix, maintainer notes and upstream triage are complete. The required genuine controlled contrast is awaiting explicit operator authorization. The original Phase 12 archives remain the source of comparison and were verified against `70727b7`.
