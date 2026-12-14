# Step 6.1 intake and confirmation

December 14, 2026 (IST). The operator authorized implementation under a Phase 5 gate override for this step. Step 5.2 retains its recorded live status.

- `intent.draft` sends the quoted report after hosted-model consent and runs one fresh tool-free typed OpenMinion turn with a 30-second cap. The fallback must be included in the authorized model list. The strict Groq response schema and the host's whole-payload validation enforce the draft shape independently.
- `intent.confirm` displays every interaction field, prompts on uncertainty and missing values, and accepts explicit corrections and a separate yes/no confirmation. Provider and schema failures offer a manual form. Decline or EOF cancels without an intent file.
- The host serializes a versioned `ConfirmedIntent` to private canonical bytes with no-clobber publication, then commits its intent and consent digests to the run. `load_confirmed` checks the canonical file and its case/run bindings before it can be handed to the investigation step. The Phase 10 CLI and Phase 6.2 investigation are separate work orders.

## Verification

| Check | Mode | Result |
|---|---|---|
| `python -m pytest -q tests/unit/test_intent.py` | Host unit and typed SDK double | Final exit 0. 13 passed in 2.14 s. Covers draft payload and response validation, uncertainty, corrections, cancellation, manual entry, and immutable confirmation and digest rejection. An earlier run found a test expected a list where the restored consent event exposes a tuple. |
| Interactive confirmation and inspection | Actual local terminal with a pre-authored synthetic draft | Exit 0. Entered hosted consent, corrected “second” to Delta, supplied “Add booking” as an explicit alternate, and entered yes after review. The terminal reloaded the same canonical `intent.json`. [Confirmation record](step-6.1-intent.json) |
| Initial primary/automatic live extraction | Genuine Groq, tool-free OpenMinion | Exit 1 in 4.91 s. SDK rejected the typed outcome. |
| Initial Qwen extraction | Genuine Groq, one Qwen turn | Exit 1 in 13.72 s. HTTP 429 with a five-second retry estimate. |
| Terminal wrapper probe | Genuine Groq, shape-only SDK diagnostic | Exit 1 in 4.30 s. SDK decoding completed and the host rejected the terminal wrapper. Added validation for a single JSON fence and a well-formed SDK finalization marker. |
| Whole-payload live retry | Genuine Groq, tool-free OpenMinion | Exit 1 in 6.52 s. SDK rejected the typed outcome. |
| JSON-object diagnostic | Genuine Groq, shape-only SDK diagnostic | Exit 1 in 29.65 s. The JSON used extra fields outside the contract. Replaced JSON-object mode with the strict schema derived from `IntentDraft`. |
| Strict-schema live attempts | Genuine Groq, tool-free OpenMinion | Exit 1 in 5.37 s on typed validation and exit 1 in 10.56 s on HTTP 429. The second attempt recorded the schema name `IntentDraft`, an empty tool list on each provider request, and an eight-second retry estimate. |
| Strict-schema Qwen extraction | Genuine Groq Qwen 3.8 27B, tool-free OpenMinion | Exit 1 in 4.67 s. The typed payload correctly extracted the Delta subject, Edit trigger, Enter activation, Escape dismissal, and invoker return. The live assertion on the explicitly named wrong destination failed because `reported_wrong` was null. The instruction now explicitly distinguishes the actual control from the intended return. |
| Qwen with explicit expected and wrong destinations | Genuine Groq Qwen 3.8 27B, tool-free OpenMinion | Exit 1 in 11.42 s. HTTP 429 with a five-second retry estimate. |
| Retry after the provider window | Genuine Groq Qwen 3.8 27B, tool-free OpenMinion | Exit 1 in 18.76 s. HTTP 429 with a 12-second retry estimate. The required live sample remains unverified. |
| `ruff check .`, `ruff format --check .`, `git diff --check` | Static | Final exit 0 for each. Ruff found 56 formatted files. |

The synthetic file SHA-256 is `ecb255859492bb6d794645a6561abaa0c50c1730cbe9bdd9c18cfaf8ca6058a9`. The confirmed intent digest inside it is `08a9d80fa0d596126179ad181dfa2bd564da29b20db2ee3f6b17ceebe57954d2`. Review used an existing authored draft and made zero provider calls. Live tests used the authorized credential from the environment or ignored `.env`. Diagnostics recorded schema and error shapes without retaining the raw SDK reply or account data.

## Reproduction

From the project root in the locked environment.

```fish
source .venv/bin/activate.fish
python -m pytest -q tests/unit/test_intent.py
env FOCUSWITNESS_PHASE6_LIVE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -s --tb=short --show-capture=no tests/live/test_intent.py
ruff check .
ruff format --check .
git diff --check
```

Add `FOCUSWITNESS_PHASE6_MODEL=qwen` for the explicitly pinned Qwen sample. The primary sample authorizes the existing Qwen rate-limit fallback. Each command selects only the Step 6.1 test.

## Gate decision

**Step 6.1 is implemented and verified offline. NO-GO for Step 6.2.** The focused genuine extraction still needs to pass on an authorized Groq model, including the named wrong destination. No Phase 5 live tests were rerun. The operator's Phase 5 override applies to Step 6.1. Full Phase 6 verification also requires a completed grounded investigation in Step 6.2.

About 13 minutes elapsed, including the focused retries. Files changed for this step include `intent.py`, the SDK and shared config, both intent tests, the tracker and test matrix, decision notes, and the synthetic receipt. Dependencies are unchanged. No commit was created.

## December 14 recheck

The focused live extraction passed on pinned Groq GPT-OSS 20B. The typed draft identified Delta's Edit button, Enter activation, Escape dismissal, invoker return and the observed wrong destination in Alpha. Hosted consent now covers the exact case and the ordered model IDs. Step 6.1 is verified. The Phase 6 exit still depends on the investigation gate. [Live extraction receipt](live-20b/intent.json) · [Phase 6 gate record](step-6.2.md)
