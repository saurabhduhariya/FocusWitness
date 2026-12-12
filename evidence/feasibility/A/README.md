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

The intermediate profile passed Delta-second and changed-context, but Delta-first's closure requests returned no usable response. The next profile passed paraphrase with strict JSON for the standalone closure and finalization requests. It recorded HTTP 400 `tool_use_failed` on the no-tool benchmark even though no tools were sent. The no-tool worker now receives no snapshot and tells the model explicitly that the observation tool is unavailable. The report and answer format remain the same across both modes.

The first live failure printed a credential in pytest's traceback. The credential was removed from the test fixture's return value and the operator was notified to rotate it. The ledger stores synthetic data, usage counts, and hashed provider request IDs. The reproduction command uses short tracebacks.

## Verified live grounding

All four positive trials below used the same probe, fixture, SDK configuration, and Groq model. Each received a native `describe_controls` request, executed the read-only body, sent the tool result to Groq, and recovered a terminal token mapped independently to the requested row. The receipt check recalculated each tool result hash from the serialized browser observation and matched the dispatch call ID to the provider's original call.

| Trial | DOM row order | Expected and selected row | HTTP responses | Worker time |
|---|---|---|---|---:|
| Delta second | Alpha, Delta | Delta | 200, 200, 200, 200 | 14.381 s |
| Delta first | Delta, Alpha | Delta | 200, 200, 200, 200 | 10.675 s |
| Changed context | Cedar, Birch | Cedar | 200, 400, 200, 200, 200 | 17.666 s |
| Paraphrase | Aurora, Indigo | Indigo | 200, 200, 200, 200 | 14.901 s |

The changed-context trial recovered from `json_validate_failed` on the non-executable freshness classifier within the request budget. The pytest process started with an assertion that rejected any HTTP error even after a healthy retry. The receipt was then verified with the corrected assertion, which requires a matching successful request after an allowed transport or tool-free schema retry. The failed exchange remains in the ledger.

## Reproduction

Run from the project root with the locked environment and installed Chromium. If the account has just used the model, allow one minute for its token quota to refill before starting the live suite. The live command reads `GROQ_API_KEY` from the environment or ignored `.env` and appends to the ledger. Set `FOCUSWITNESS_GROUNDING_EVIDENCE` to write to a separate file.

```fish
env -u GROQ_API_KEY PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest --tb=short -q -m 'not live_model'
env FOCUSWITNESS_GROUNDING_LIVE=1 PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest --tb=short -q -s tests/live/test_grounding.py -m live_model
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```
