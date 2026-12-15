# Frozen FocusWitness comparison

Phase 12 compares regression authoring on corpus v2. The hosted profile is Gemini `gemini-3.5-flash-lite` in `examples/gemini.json`. This replaces the Groq profile named in the historical work order. The operator authorized entering Phase 12 with the Step 5.2 Groq matrix and Step 6.2 hidden-Cancel live case still outstanding. [Phase 11 handoff](../evidence/phase-11/gemini-recovery.md#earlier-live-gates)

## Fairness and scoring

| Arm | Input and permitted authoring |
|---|---|
| A | Starts from the common initial browser page. Exact role, name and subject matching comes first, with whitespace normalization and the frozen edit/modify and cancel/close synonym sets. It can read bounded pages, try the supported keyboard routes, inspect an opened dialog and select an eligible dismissal control. No provider calls. |
| B | Gemini via one OpenMinion request with an empty browser tool list and the same initial page. Its declarative decision uses an observed opener ID, an activation key, a modal constraint and an accessible name for a future dismissal target. The binder resolves those values once with actual browser evidence. |
| C | Gemini via the existing OpenMinion investigation. The observation-first browser loop can read pages and attempt a guarded keyboard prefix, then submit a grounded proposal or clarification. The existing revision cap applies. |

The report, locale and frozen human expectation are identical in all arms. Each fresh browser session creates its own opaque observation IDs. An initial-view digest compares the rest of the page and controls across trials on the original layout. A and C can page within the same browser cap. B receives only the initial page and receives no browser feedback after its proposal. All arm decisions use the same semantic grounding, paired browser replay, classifier, compiler, and detached pytest checks. A bad decision in B or C remains assigned to that arm.

The protocol pins the full corpus freeze, planned IDs, seed, code and profile digests, runtime caps and host versions before scorer access. The corpus inventory is verified by digest first. A separate process extracts only the previously confirmed intent from the frozen source. The author inputs contain the candidate observation and the confirmed contract, with no reference build, verdict label or scorer response. Audit and report generation use a separate command. The deterministic layout control reverses the reviewed rows or sibling named sections in private static snapshots. Each eligible original witness also runs its exact certified bytes against the reordered pair.

Every claim and terminal attempt row is appended and linked to the preceding row hash. The immutable protocol enumerates every attempt before execution. The summary includes unrun IDs and counts failures in the relevant attempted denominators. Restart uses the same schedule, skips recorded attempts, and records an interrupted claim without rerunning it. A 429 ends the batch. A later resume respects the recorded cooldown, conservatively using 24 hours for daily or unknown reset timing. Model calls are sequential and spaced at least 16 seconds apart within an investigation, with cooldown between model investigations.

## Prospectively reduced held-out protocol

The historical protocol has 48 investigations, comprising 12 A runs, 18 B runs and 18 C runs. The proposed reduced protocol retains all six cases, both A layouts and both model arms, using one B and one C repetition per case. The reduction is prospective and preserves the positives and all controls. It reduces estimates of run-to-run variability. Seed 17 fixes a reproducible case/repetition order, with alternating B/C order inside the blocks.

| Budget | Full 3 repetitions | Proposed 1 repetition |
|---|---:|---:|
| Scheduled investigations | 48 | 24 |
| Model-backed investigations | 36 | 12 |
| A estimated / maximum requests | 0 / 0 | 0 / 0 |
| B estimated / maximum requests | 18 / 18 | 6 / 6 |
| C estimated / maximum requests | 108 / 144 | 36 / 48 |
| Total estimated / maximum requests | 126 / 162 | 42 / 54 |
| Estimated input tokens | 351,000 | 117,000 |
| Estimated output and thinking tokens | 14,400 | 4,800 |
| Estimated total tokens | 365,400 | 121,800 |
| Maximum output and thinking tokens requested | 124,416 | 41,472 |
| Estimated end-to-end time | 65–110 min | 25–50 min |

The estimates use one B request at roughly 2,500 input and 200 output-plus-thinking tokens, and six C requests totaling roughly 17,000 input and 600 output-plus-thinking tokens. Phase 11 recorded four requests, 10,219 input tokens and 286 completion-plus-thinking tokens for abstention, and seven requests, 19,031 input tokens and 694 completion-plus-thinking tokens for a witness. The original receipts combine output and thinking, so they do not support separate estimates for those components. The benchmark captures thinking usage separately when the provider supplies it. Actual prompt tokens vary with the number of observations and the SDK history. [Witness receipt](../evidence/phase-11/gemini-live-witness-02.json) · [Abstention receipt](../evidence/phase-11/gemini-live-abstention-03.json)

Reserve up to 54 remaining daily requests for the proposed single-day run, with at least 4 RPM and roughly 20,000 input TPM at the chosen pacing. If the project has a daily token quota, reserve roughly 122,000 estimated tokens plus headroom for up to 54 requests; around 270,000 total is a conservative planning allowance based on 4,200 input tokens per request plus the output cap. The full design would require up to 162 remaining daily requests at the same pacing. Project limits and available capacity come from the operator's AI Studio project. Use the existing billing-disabled project only. [Gemini API limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Gemini Flash-Lite pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite)

## Reproduction

From the checkout, use the locked runtime, local Chromium, and the validated export-only interpreter.

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON=/tmp/focuswitness-step81-export/bin/python

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --manifest cases/dev/manifest.json \
    --profile examples/gemini.json --repetitions 1 --seed 17 --mock --out /tmp/focuswitness-phase12-dev

.venv/bin/focuswitness evaluate --summarize /tmp/focuswitness-phase12-dev

.venv/bin/focuswitness evaluate --manifest cases/heldout/manifest.json \
  --profile examples/gemini.json --repetitions 1 --seed 17 --plan-only \
  --out evidence/phase-12/heldout-r1
```

After separate authorization and with the existing free-tier `GEMINI_API_KEY` available to the command, run the frozen schedule exactly once. Use the same resume command only for remaining unstarted attempts. Summarization can be run with provider keys unset.

```bash
env -u GROQ_API_KEY -u OPENAI_API_KEY \
  PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright" \
  FOCUSWITNESS_EXPORT_PYTHON=/tmp/focuswitness-step81-export/bin/python \
  .venv/bin/focuswitness evaluate --resume evidence/phase-12/heldout-r1 \
    --profile examples/gemini.json --live

env -u GEMINI_API_KEY -u GROQ_API_KEY -u OPENAI_API_KEY \
  .venv/bin/focuswitness evaluate --summarize evidence/phase-12/heldout-r1
```

The summary separates the original layout comparison from A's reordered authoring control. It reports positive recall, false negatives, false witnesses, target accuracy, correct negative dispositions, paired discrimination, export and reorder yield, costs, latency, provider failures, and coverage. An unavailable observation or usage count remains visible. Development mock scores exercise the software and provide no model performance evidence.
