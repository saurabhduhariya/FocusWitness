# OpenMinion 0.1.26 reference

The `openminion` PyPI distribution imports as `openminion` and requires Python 3.11 or later. Upstream documents a Python venv and `pip install openminion` with activation for POSIX and Windows PowerShell. Individual features have platform-specific limits. This project installs the published wheel through uv and verified it on Linux x86-64. [PyPI release](https://pypi.org/project/openminion/0.1.26/) · [Installer and platform notes](https://github.com/openminion/openminion/blob/v0.1.26/docs/getting-started.md)

## Installed CLI and template

Run the following from the repository root in Fish. Use a new directory for each Phase 1 attempt. The example is an Ollama connection template derived from SDK setup output. It uses the tagged native adapter strategy, omits unrelated provider sections and absolute storage paths, and disables plugin loading, daemon auto-start, memory, debug and direct runtime fallback in the template. The diagnostic still registered built-in tool families. Effective model exposure and dispatch require the Phase 1 tests.

```fish
set -l sdk_root (mktemp -d)
mkdir -m 700 "$sdk_root/.openminion"
install -m 600 examples/ollama.json "$sdk_root/.openminion/agents.json"
set -l sdk_bin "$PWD/.venv/bin/openminion"
cd "$sdk_root"
env -i PATH=/usr/bin HOME="$sdk_root" OPENMINION_HOME="$sdk_root" OPENMINION_DATA_ROOT="$sdk_root/.openminion" "$sdk_bin" setup --list-providers --json
env -i PATH=/usr/bin HOME="$sdk_root" OPENMINION_HOME="$sdk_root" OPENMINION_DATA_ROOT="$sdk_root/.openminion" "$sdk_bin" doctor
env -i PATH=/usr/bin HOME="$sdk_root" OPENMINION_HOME="$sdk_root" OPENMINION_DATA_ROOT="$sdk_root/.openminion" "$sdk_bin" status readiness --json
cd -
```

To generate a fresh upstream profile in a different empty SDK root, run the same isolated environment with `setup --provider ollama --model qwen2.5:3b --agent focuswitness --no-focus` in place of `doctor`. That invocation generated the source profile without provider inference. The SDK's generated root contains `agents.json`, SQLite state, identity, operations, tool state, memory, retrieval, policy and telemetry stores. Keep the root private. Use `doctor` without `--check-turn` for environment validation. Run the SDK text smoke in the assigned Phase 1 step only after model permission. [CLI setup and readiness](https://github.com/openminion/openminion/blob/v0.1.26/docs/getting-started.md)

| Verified SDK surface | Future implementation notes |
|---|---|
| `APIRuntime.from_config_path(path)` and `Agent` | Pass the explicit runtime and configured agent name. Close the application-owned runtime in `finally` after the Agent context exits. `runtime` and `config_path` are mutually exclusive on Agent. [Application example](https://github.com/openminion/openminion/blob/v0.1.26/examples/sdk/application_runtime.py) |
| `@tool` and explicit tool list | Input schemas come from annotated parameters. The decorator rejects extra fields and validates before invocation. Validate outputs in the caller's boundary code. Use a per-attempt app-owned workspace and verify effective dispatch against the approved set. [Decorator source](https://github.com/openminion/openminion/blob/v0.1.26/src/openminion/tools/decorator.py) |
| Typed output | `output_type=Model` exposes a typed result in `AgentRunResult.output`. JSON recovery may precede validation, and `AgentOutputValidationError` can be raised before a result is returned. Enforce the app's whole-payload constraint and capture tool-body receipts separately. The tagged Ollama adapter adds native schema format for schema-only submit requests, with different handling when native custom tools are present. [Typed example](https://github.com/openminion/openminion/blob/v0.1.26/examples/sdk/structured_output.py) · [Ollama adapter](https://github.com/openminion/openminion/blob/v0.1.26/src/openminion/modules/llm/providers/ollama/adapter.py) |
| Session and cancellation | Pass a fresh `session_id`, use explicit `thread_id` if needed in the same attempt, and avoid cross-case resume. `run` accepts `timeout_seconds` and a cooperative `cancel_event`. The host owns the deadline and child cleanup. Exports include `ProviderError` and `TurnTimeoutError`. [Agent source](https://github.com/openminion/openminion/blob/v0.1.26/src/openminion/api/agent.py) · [Application guide](https://github.com/openminion/openminion/blob/v0.1.26/docs/building-agentic-applications.md) |
| Approval | The public callback receives `(tool_name, args, approval_id)` and returns bool or an awaitable bool. Policy may decide without a callback. The host must separately authorize persistent export. [Callback adapter](https://github.com/openminion/openminion/blob/v0.1.26/src/openminion/api/agent.py) |

The installed setup catalog returned 20 presets. Local Ollama defaults to `http://127.0.0.1:11434` without a key. Hosted presets include OpenAI, Anthropic, OpenRouter, Cerebras, Groq, MiniMax, Kimi, Z.ai, DeepSeek, Qwen/DashScope, Gemini, xAI, Mistral and Together, plus Portal, Router and two compatible custom endpoint formats. The installed CLI prints each preset's actual credential variable and adapter. Portal uses the OpenAI-compatible adapter, `https://api.cortensor.app/v1`, the `CORTENSOR_API_KEY` environment variable and the recommended alias `oss-20b`. Confirm any Gemma4 alias with the organizer. The release docs describe Portal tool continuations and known reliability limitations. Actual account/model access and the app's A/B feasibility remain pending. [Tagged setup catalog](https://github.com/openminion/openminion/blob/v0.1.26/src/openminion/modules/llm/setup_catalog.py) · [Cortensor Portal](https://docs-v2.cortensor.network/products/portal-and-api-gateway/)
