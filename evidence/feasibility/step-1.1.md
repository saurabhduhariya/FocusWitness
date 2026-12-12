# Step 1.1 · Pinned runtime preflight

**VERIFIED on December 12, 2026 (IST).** The sandboxed browser and the installed OpenMinion LLM client passed. The next gate is Step 1.2, which exercises an actual agent tool loop.

## Environment

| Component | Observed value |
|---|---|
| Host | Garuda Linux rolling, x86-64, kernel 7.3.8-zen1-1-zen |
| Resources | AMD Ryzen 5 5600H, 12 logical CPUs, 7,255 MiB RAM, 1,538 MiB available at capture, 5.5 GiB free on the workspace filesystem |
| Bootstrap | CPython 3.11.18, uv 0.13.14, editable `.venv` installation |
| Dependencies | OpenMinion 0.1.26, Playwright 1.66.0, Pydantic 2.14.4, pytest 9.2.0, Ruff 0.17.7 |
| Browser | Playwright Chromium Headless Shell 160.0.8195.19, revision 1259, Chromium sandbox enabled |
| Lock SHA-256 | `9eafabf365b5e2b54ca14c6ebe91094f50830c8edc03225ce2ebba25e4c39502` |
| Official SDK wheel SHA-256 | `5979610bb7039f402bfa4342901661c106db22bb54736da506723ff53e168d5d` |
| Sanitized [Groq profile](../../examples/groq.json) SHA-256 | `7a7eebbe1695cc15deb4f437b37ee6de243adf393042d88f5abb4f26c244aa3b` |

## Checks executed

| Check | Mode | Result |
|---|---|---|
| `uv sync --locked --offline` | Offline from cache | Editable reinstall succeeded. |
| `uv pip check --python .venv/bin/python` | Offline | 50 packages checked and compatible. |
| Download official wheel, hash, and compare installed SDK Python sources | Public artifact, credential-free | Wheel hash matched the lock. All 2,780 installed SDK Python files matched their wheel entries. |
| `openminion setup --list-providers --json` | Isolated SDK root with empty credential environment | 20 presets. The Groq preset declared `GROQ_API_KEY`. |
| `python -m pytest -q tests/integration/test_preflight.py -m 'not browser'` | Offline | 2 passed, 1 deselected in 5.12 s. |
| `python -m pytest -q -s tests/integration/test_preflight.py` | Local host, Chromium sandbox enabled | 3 passed in 5.61 s. The test created a disposable context, opened an in-memory page, and closed the context and browser. |
| `ruff check .`, `ruff format --check .` and `git diff --check` | Offline | Passed. |

## Live OpenMinion receipt

Command from the project root. It reads the key from the ignored file when explicitly selected.

```fish
.venv/bin/python scripts/check_groq_runtime.py --live --env-file .env
```

The script copied the credential-free profile into a temporary SDK home, passed only the Groq credential and the isolated paths to the worker, and cleaned up the runtime. It allowed a single non-streaming Groq completion with a 256-token ceiling and low reasoning effort. Request and output logging use an allowlist of fields.

| Field | Result |
|---|---|
| SDK entry point | `APIRuntime.llm.client.complete` with an empty tool list |
| Requested and served model | `openai/gpt-oss-120b` |
| Synthetic prompt | What is 23 plus 36? Reply with just the number. |
| Groq answer and SDK answer | `59` |
| Provider calls and tool definitions sent | 1 provider call, 0 additional calls, 0 tool definitions |
| Finish reason | `stop` |
| Usage | 85 prompt, 17 completion, 102 total tokens |
| Timing | 1,076 ms provider round trip, 2,185 ms SDK worker elapsed |
| Provider request ID SHA-256 | `9a3cef4362ba826b843b9948e52ee7d60acfcfc5d9e806d6081168c2a67d59c6` |
| Runtime shutdown and exit | Closed, exit 0 |

Two earlier genuine `Agent.run` attempts exercised the configured Groq adapter but did not pass the one-request check. Each forwarded one request. The first consumed the 128-token cap and returned a `ProviderError` after six blocked follow-up attempts (1,923 input tokens, 128 completion tokens). The second used low reasoning effort and a 256-token ceiling, finished the provider response, and did not return the expected answer through the agent (1,924 input tokens, 52 completion tokens, three blocked follow-up attempts). An offline mock replay of the original agent probe was interrupted and supplied no acceptance evidence. The final text preflight uses the installed SDK's LLM client directly. The complete `Agent.run` tool loop remains part of Step 1.2.

Actual provider billing was unavailable. Across the three Step 1.1 attempts Groq reported 3,932 input tokens and 197 completion tokens. The first two attempts are retained as failures.

The host evidence is from Garuda. The updated Ubuntu 24.04 workflow requires a new GitHub Actions run for hosted confirmation.
