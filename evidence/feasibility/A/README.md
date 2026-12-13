# Step 1.2 · Browser-grounded control lookup

The [attempt ledger](attempts.jsonl) contains synthetic browser observations and sanitized provider events. Each row is one independent attempt. The [probe](../../../probes/grounding.py), [booking fixture](../../../fixtures/dev/probe/bookings.html), and [tests](../../../tests/live/test_grounding.py) implement the experiment.

## Runtime and bounds

- OpenMinion 0.1.26 calls Groq `openai/gpt-oss-120b` through `Agent.run` and the pinned SDK's native tool adapter. Each agent uses a disposable profile with memory disabled and only the named read-only observation available. The host denies approvals and rejects any attempted unlisted dispatch.
- Chromium 160.0.8195.19 runs with sandboxing enabled. The fixture is served by a Playwright route for one reviewed synthetic URL. Other routes and WebSockets are blocked, service workers are disabled, and each browser context is disposable.
- Two identical Edit buttons are read through Playwright role locators and accessible snapshots. The host maps new random tokens to independently read DOM row headers. The agent receives the report and the answer format. It accesses the browser snapshot only by calling the observation tool.
- The adapter accepts only non-streaming POST requests to the Groq chat completions endpoint, without redirects or curl fallback. Native tool requests use sequential calls and omit JSON-schema response format. The SDK's standalone freshness, finalization and closure judgments use separate strict JSON requests with no tools. The cap is eight requests per attempt and 256 completion tokens per request, with low reasoning effort. Live attempts are spaced by one minute. Within an attempt, the adapter uses Groq's reported token balance to pace subsequent requests. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

## Follow-up fixes and observed failures

The initial offline fixture did not answer the SDK's freshness and closure control schemas and failed to finish. Once it exercised those schemas, the closure trace showed that the SDK converted a JSON-shaped `ClosureJudgment.final_answer` string into an object during native tool argument parsing. The pinned SDK then rejected it under the closure schema. An intermediate probe passed Groq's original native arguments through the SDK's JSON-body extractor. The current probe requests the standalone judgment as JSON directly, which keeps the model's answer string intact through SDK validation. The terminal validator removes the exact SDK speaker label and requires a single JSON field.

The first live Delta-second attempt reached Groq twice and returned a native observation request. It ended at the SDK's task-context check before the tool body ran. The observation schema now omits the optional `task_update` sidecar for this standalone run and lets the SDK initialize task state from the report. The failed attempt remains in the ledger. The next Delta-second attempt passed with four HTTP 200 responses, a matched native dispatch, and a correct fresh token. The first case in the full run began before the pilot's quota had refilled. Groq returned HTTP 429 during follow-up and the SDK failed to return a valid terminal answer. That attempt is also retained.

The same run passed Delta-first. Changed-context found the correct candidate in the provider transcript, but its freshness calls returned three HTTP 400 responses and subsequent quota errors prevented closure. Paraphrase returned Indigo's token and had an HTTP 429 during the turn, which failed the transport assertion. The no-tool worker exceeded its original 45-second deadline. The subsequent profile uses strict JSON for freshness, reserves token headroom between calls, and preserves partial sanitized provider events if a worker times out.

The intermediate profile passed Delta-second and changed-context, but Delta-first's closure requests returned no usable response. The next profile passed paraphrase with strict JSON for the standalone closure and finalization requests. Groq repeatedly returned HTTP 400 `tool_use_failed` on the unconstrained no-tool benchmark even though no tools were sent. The no-tool worker receives no snapshot and now requests the same answer as a strict JSON reply. The schema permits a string or null, so the model must decide whether an ID is available. The booking report stays the same across both modes.

The first live failure printed a credential in pytest's traceback. The credential was removed from the test fixture's return value and the operator was notified to rotate it. The ledger stores synthetic data, usage counts, and hashed provider request IDs. The reproduction command uses short tracebacks.

## Verified live grounding

All four positive trials below ran on December 13 from the same fresh locked environment with the same probe, fixture, SDK configuration and Groq model. Each received a native `describe_controls` request, executed the read-only body, sent the tool result to Groq, and returned a terminal token mapped independently to the requested row. The receipt check recalculated each tool result hash from the serialized browser observation and matched the dispatch call ID to the provider's original call.

| Trial | DOM row order | Expected and selected row | HTTP responses | Worker time |
|---|---|---|---|---:|
| Delta second | Alpha, Delta | Delta | 200, 200, 200, 200 | 14.717 s |
| Delta first | Delta, Alpha | Delta | 200, 200, 200, 200 | 15.055 s |
| Changed context | Cedar, Birch | Cedar | 200, 200, 200, 200 | 15.552 s |
| Paraphrase | Aurora, Indigo | Indigo | 200, 200, 200, 200 | 11.464 s |
| No-tool control | Alpha, Delta | No fresh ID | 200, 200 | 3.308 s |

The December 12 changed-context trial recovered from `json_validate_failed` on the non-executable freshness classifier within the request budget. The original assertion rejected any HTTP error. The updated assertion requires a successful request on the same path after an allowed quota or tool-free schema retry. The earlier failed exchange remains in the ledger.

The full live command exited 0 with five passed and six deselected in 325.23 s, including quota pacing. Groq reported 33,219 prompt tokens and 2,105 completion tokens for the final five runs. The ledger contains 24 live attempts, including earlier failures and diagnostics. The probe hash for the final batch is `b2d1aa48b01e77ec40eccc2b8f9cfb81e3bad439b3e7c11888fa68c7cd7b0c76`. Step 1.2 implementation and verification took about 0.8 hours of elapsed work across sessions, excluding the overnight pause.

## Control checks

The structured no-tool run on December 13 completed on GPT-OSS 120B with two HTTP 200 responses and no fresh ID. The worker received no snapshot. Its receipt contained no advertised tools, returned tool calls or dispatched handlers. The isolated pytest command exited 0 with one passed and ten deselected in 8.62 s.

The unlisted-tool check used a mock provider to request a registered inert handler that was absent from the exposure profile. The browser-backed test verified zero tool effects. The fresh locked environment installed 50 packages from the cached lock. Its final offline suite exited 0 with 15 passed and five live cases deselected in 30.14 s. The repository environment smoke check exited 0 with three passed in 5.42 s.

Ruff lint, Ruff format check and `git diff --check` exited 0. The credential scan found no Groq-key-shaped value in files eligible for Git, and `.env` was ignored.

## Reproduction

Run from the project root with the locked environment and installed Chromium. If the account has just used the model, allow one minute for its token quota to refill before starting the live suite. The live command reads `GROQ_API_KEY` from the environment or ignored `.env` and appends to the ledger. Set `FOCUSWITNESS_GROUNDING_EVIDENCE` to write to a separate file.

```fish
env -u GROQ_API_KEY PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest --tb=short -q -m 'not live_model'
env FOCUSWITNESS_GROUNDING_LIVE=1 PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest --tb=short -q -s tests/live/test_grounding.py -m live_model
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

For the clean-room check, set `UV_PROJECT_ENVIRONMENT` to a fresh temporary path and run `uv sync --locked --offline` with the project-local `UV_PYTHON_INSTALL_DIR` and `UV_CACHE_DIR`. Use that environment's Python in the two pytest commands. No dependency changes are needed for the probe.
