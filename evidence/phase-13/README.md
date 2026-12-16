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

## Bounded live contrast

The operator authorized a single two-request run from `98c53a5` on December 16, 2026 using the existing billing-disabled Gemini project. Both OpenMinion 0.1.26 turns used Gemini 3.5 Flash-Lite, the same Cedar prompt with expected ID `c_37`, the same `Answer` type and validators, fresh sessions and zero tools. The runner makes one request per condition, waits 16 seconds after the control returns, and enforces a 60-second deadline and 128 output-plus-thinking token cap per condition. Both conditions passed the request count, HTTP and wire shape stop checks. No retries, fallback or connectivity probes ran. [Runner](../../probes/sdk_matrix.py) · [Live receipt](live-schema-contrast.json)

The documented command ran from the checkout root with a fresh output directory. The existing `load_key` helper read only `GEMINI_API_KEY` from the ignored `.env` into the command environment.

```bash
mkdir -p .runtime
env -u GROQ_API_KEY -u OPENAI_API_KEY .venv/bin/python -m probes.sdk_matrix \
  --profile examples/gemini.json --live-schema-contrast --out .runtime/phase13-live-schema
```

The command exited 0 in about 31 seconds. Each condition recorded one request start, one HTTP 200 receipt and an empty tool list. Request ID hashes were null in both receipts. Latency measures the entire SDK condition.

| Condition | HTTP | Wire schema and body size | SDK typed validity | Whole-JSON validity | Selected ID | Prompt / completion / thinking / total tokens | Latency |
|---|---:|---|---|---|---|---|---:|
| Control | 200 | Absent, 9,056 bytes | `invalid-output` before any typed result reached the probe | Check did not run | No validated ID | 2,209 / 124 / 0 / 2,333 | 7.611 s |
| Experimental | 200 | `Answer`, 9,234 bytes | SDK completed and returned a schema-valid typed result | Indeterminate from the receipt | Typed ID differed from `c_37` (value unrecorded) | 2,203 / 19 / 0 / 2,222 | 6.986 s |

The control's wire receipt records `provider_error: other` despite HTTP 200. The native response path did not yield an accepted output, and the receipt does not identify the specific contract violation. The schema-enabled SDK result passed structural coercion because the installed `Agent` coerces output before returning and `Answer` accepts any string ID. Both match flags are false in both conditions. The whole-JSON flag combines structural validation with an ID equality check, and the probe discards the returned ID and terminal text. These observations establish a difference in SDK completion and a failed expected-ID check in both arms. One draw per condition leaves the effect of the schema on validity unresolved. [SDK result boundary](../../src/focuswitness/sdk.py) · [Probe](../../probes/sdk_matrix.py)

The targeted offline pacing and stop check used `env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q tests/integration/test_sdk_probes.py -k live_probe_budget_pacing_and_pause_without_any_http`. It exited 0 with 2 passed and 2 deselected in 1.84 s. The receipt audit checked the pinned profile hash, two starts and HTTP receipts, schema toggle, empty tool inventories, usage and deadline bounds, and absence of the credential. The published receipt matches the private runtime receipt byte for byte. Its SHA-256 is `0657d2dad05ae348f3b83ebff57e86d36c056302ec8fa94fcbdbbdda91007e62`.

**Original exit decision · NO-GO.** The real contrast used both authorized requests and verified the wire schema toggle. The original receipt left the exact experimental ID and separate whole-JSON validity unverified. The retained runtime receipt and committed copy contain the same match flags, timing and wire metadata. The temporary SDK state and response bodies were unavailable for recovery. [Exit criteria](../../docs/planning/planning/PHASES_12_17.md#exit-gate-1)

## Instrumented follow-up

The probe measures JSON syntax on the entire concatenated non-thought Gemini answer text before native decoding. It validates the parsed value independently against `Answer` and compares a string `control_id` with `c_37`. The SDK's actual coercion supplies the typed validity result and an ID when it recovers valid typed output from a wrapped reply. An unobserved field is null with a reason. Published IDs are limited to the synthetic format `c_` followed by one to eight ASCII digits. The probe delegates decoding and coercion to the installed implementation and writes only derived measurements, wire metadata and bounded failure reasons. [Instrumentation](../../probes/sdk_matrix.py)

Eight targeted offline checks passed with two deselected in 13.21 s, exit 0. They covered correct and incorrect IDs, malformed JSON, a schema-invalid value, a native rejection before typed coercion, valid SDK output after trailer removal, request pacing and the HTTP 429 stop. The initial sandboxed test command stalled during runtime startup and was interrupted, exit 130. The successful host run unset all three provider credentials, substituted provider replies and blocked outbound HTTP.

```bash
env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -q --tb=short --show-capture=no tests/integration/test_sdk_probes.py \
  -k 'schema_condition_measurements or schema_wire_keeps or live_probe_budget_pacing_and_pause_without_any_http'
```

Source comparison against `db025aa` verified that the prompt, output type, turn options, pacing and stop checks matched the original. The follow-up used the same billing-disabled project and private credential loading, with a separate output directory.

```bash
env -u GROQ_API_KEY -u OPENAI_API_KEY .venv/bin/python -m probes.sdk_matrix \
  --profile examples/gemini.json --live-schema-contrast --out .runtime/phase13-live-schema-follow-up 2>/dev/null
```

The follow-up exited 0 on December 16, 2026 in about 29 seconds. Both conditions recorded one request start, HTTP 200, zero tools and a null request ID hash. The runner waited 16 seconds after the control. There were no retries, fallback or connectivity probes. Latency is elapsed time for the whole SDK condition. [Follow-up receipt](live-schema-contrast-follow-up.json)

| Condition | HTTP | Wire schema and size | SDK typed validity | JSON syntax | Whole JSON schema | Selected synthetic ID | Expected-ID match | Failure stage and reason | Prompt / completion / thinking / total tokens | Latency |
|---|---:|---|---|---|---|---|---|---|---|---:|
| Control | 200 | Absent, 9,056 bytes | Null, coercion not reached | Invalid | Null, invalid syntax | Null, no parseable string ID | Null, no parseable string ID | Gemini response, `MAX_TOKENS` | 2,205 / 124 / 0 / 2,329 | 6.858 s |
| Experimental | 200 | `Answer`, 9,234 bytes | Valid | Valid | Valid | Null, returned string outside synthetic ID format | False | Expected ID, unexpected control ID | 2,211 / 19 / 0 / 2,230 | 5.631 s |

The control hit Gemini's finish limit before SDK coercion. The experimental response passed both structural checks and selected a string different from `c_37`. The size and validity observations describe one turn per condition. The original and follow-up receipts were independently matched byte for byte with their runtime copies. The audit checked the two starts, schemas, empty tool inventories, deadlines, usage, null reasons, absence of the credential and the probe and profile hashes. The original SHA-256 remains `0657d2dad05ae348f3b83ebff57e86d36c056302ec8fa94fcbdbbdda91007e62`. The follow-up SHA-256 is `2ce0780e2a387726a69396942af5c1ba9a5ccff9b95bff19d99b675152a90d47`.

**GO for the Phase 13 exit gate.** The follow-up separately measured syntax, schema validity, SDK coercion and ID matching. It explains each unavailable observation, including the absence of an ID in the published synthetic format in either condition. The gate assesses the completeness of the contrast and preserves both conditions' failure outcomes. Step 13.2 remains deferred. Work stopped at the Phase 13 gate. [Exit criteria](../../docs/planning/planning/PHASES_12_17.md#exit-gate-1)
