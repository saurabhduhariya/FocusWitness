# Step 10.1 live authoring and diagnostics

December 15, 2026 (IST). The installed CLI now supports case authoring, inline investigation, reviewed fixture serving and environment diagnostics. The author command freezes reviewed intent, uses the installed OpenMinion runtime, and advances a grounded plan to independent browser replay, detached certification and a sealed result. External publication requires a separate affirmative response.

## Offline verification

The CLI tests verified case and inline intake, the hosted consent and intent gates, refusal of JSON approval without a terminal, provider failure with a labeled test double, real sandboxed Chromium diagnostics, the export-only interpreter, and local fixture binding and cleanup. Denied authoring did not contact Groq or create a project file. The browser regression for investigation uses the installed SDK with a local test transport and real browser tools.

```fish
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
set -lx FOCUSWITNESS_EXPORT_PYTHON /tmp/focuswitness-step81-export/bin/python
.venv/bin/python -m pytest -q tests/e2e tests/integration/test_investigate.py tests/unit/test_intent.py tests/unit/test_state.py --tb=short
```

The combined offline run passed **85 tests in 49.67 s**, exit 0. Follow-up checks of the CLI and Phase 9 evidence and publication passed **60 tests in 6.28 s**, with five browser tests deselected, exit 0. These exercised the installed console script.

## Actual live verification

```fish
set -lx FOCUSWITNESS_PHASE10_LIVE 1
set -lx FOCUSWITNESS_PHASE10_EVIDENCE_DIR "$PWD/evidence/phase-10"
.venv/bin/python -m pytest -q -m live_model tests/live/test_author_e2e.py --tb=short
```

The opt-in test runs the documented author command with a human-reviewed synthetic draft, an eight-request investigation cap and the authorized Groq profile. Scripted inputs confirm the intent and deny a destination write. The test expects a freshly authored witness before the denial.

| Attempt | Actual provider requests | Actual outcome |
| --- | --- | --- |
| Initial | GPT-OSS 120B, five HTTP 200 responses | `describe_controls` entered and returned. The proposal stayed ungrounded after one bounded revision and the CLI sealed `INCONCLUSIVE/invalid-input`. CLI exit 4. Pytest exit 1 in 49.57 s. |
| One follow-up after an offline tool-sequencing check | GPT-OSS 120B, three HTTP 200 responses followed by five HTTP 400 `tool_use_failed` responses | `describe_controls` entered and returned. The opening-prefix tool body never entered. The request cap stopped the turn. The CLI sealed `INCONCLUSIVE/provider-unavailable`, exit 4. Pytest exit 1 in 161.17 s. |

[Initial live run](step-10.1-live-initial.json) · [Follow-up live run](step-10.1-live.json)

The attempts used **13 real Groq requests**. Neither encountered HTTP 429 or a daily quota error. The configured Qwen and GPT-OSS 20B fallbacks are authorized for HTTP 429. The experimental forced opening request was removed after the follow-up. The SDK guard now stops further provider requests after HTTP 400 `tool_use_failed` in a turn. The regression transport checks that this error yields just one request and that the three-model 429 chain still stops at the configured boundary. No further live calls were made.

The synthetic HTTP transport suite `python -m pytest -q tests/integration/test_exposure.py::test_groq_fallback_retries_only_a_consented_rate_limited_request` passed **10 tests in 22.17 s**, exit 0, in host mode. The sandboxed invocation was interrupted after stalling, exit 130. The separate intent and state check passed **60 tests in 2.70 s**, exit 0. These commands used no Groq requests.

Files include the CLI, the bundled fixture registry and resource archive, the booking example, request-budget and provider handling, intent telemetry and the named end-to-end tests. The local implementation and evidence took approximately 20 minutes elapsed.

**Live gate blocked.** A genuine model-backed run reached the candidate observation but produced no validated opening prefix or fresh witness. The existing Phase 6.2 assumption remains historical. Step 10.2 offline verification proceeded independently.
