# Frozen FocusWitness comparison

Phase 12 compares regression authoring on corpus v2. The hosted profile is Gemini `gemini-3.5-flash-lite` in `examples/gemini.json`. This replaces the Groq profile named in the historical work order. The operator authorized entering Phase 12 with the Step 5.2 Groq matrix and Step 6.2 hidden-Cancel live case still outstanding. [Phase 11 handoff](../evidence/phase-11/gemini-recovery.md#earlier-live-gates)

## Reliability v2 follow-up

**GO for Phase 13.** The follow-up used the six previously exposed cases, one repetition per model arm, both deterministic layouts and seed 18. All 24 scheduled attempts produced terminal rows and valid seals, including the four unsuccessful outcomes. Twenty of 24 matched the recorded oracle, zero attempts remain unrun, and none of the 12 negative attempts produced a false witness. Independent audit reproduced the oracle scores and all seven original-layout witnesses passed unchanged on the reordered pairs. These results measure reliability on known cases. Generalization to unseen cases requires a new frozen holdout. [Reliability report](../evidence/phase-12/reliability-recovery.md#reliability-v2-results-and-gate)

| Original-layout metric | A · Deterministic | B · One-shot Gemini | C · Interactive Gemini |
|---|---:|---:|---:|
| Correct disposition | 4/6 → 6/6 | 1/6 → 4/6 | 0/6 → 4/6 |
| Target accuracy | 3/5 → 5/5 | 1/5 → 4/5 | 2/5 → 4/5 |
| Positive recall | 2/3 → 3/3 | 1/3 → 2/3 | 0/3 → 2/3 |
| False witnesses | 0/3 → 0/3 | 0/3 → 0/3 | 0/3 → 0/3 |
| Correct ambiguity abstention | 1/1 → 1/1 | 0/1 → 0/1 | 0/1 → 1/1 |
| Portable tests per positive | 2/3 → 3/3 | 1/3 → 2/3 | 0/3 → 2/3 |

Each arrow shows the original run followed by v2. Arm A also improved from 5/6 to 6/6 in the separate reordered authoring runs. It had the strongest overall results with zero model requests. B and C tied on correct dispositions and differed by case. B received HTTP 200 in all six attempts and missed two decisions. C's two unsuccessful outcomes ended in HTTP 503. A third 503 followed receipt of a grounded plan that the independent verifier certified. The runs provide no evidence of interactive superiority or an estimate of run-to-run variability. [Original scores](../evidence/phase-12/heldout-r1/summary.md) · [Reliability v2 scores](../evidence/phase-12/reliability-v2/summary.md)

| Operational metric | Original | Reliability v2 |
|---|---:|---:|
| Scheduled evidence seals | 19/24 | 24/24 |
| HTTP 200 / HTTP 503 | 10 / 4 | 31 / 3 |
| Provider receipts | 14, with seven model attempts lacking receipts | 34 receipts for 34 recorded starts |
| Observed input / output tokens | 26,291 / 719 | 87,235 / 2,217 |
| Observed thinking tokens | 0 | 0 |
| Ledger wall time | 26 min 36 s | 15 min 44 s |

In v2, B used 6 requests and C used 28. The 31 metered responses account for 89,452 tokens. The observed project had billing disabled. The token totals describe measured usage, without estimating a paid bill. The three HTTP 503 responses carry no token usage. The 16-second request interval and cooldown held, and v2 recorded zero HTTP 429s, transport timeouts or interrupted attempts. Median end-to-end times on the original layout were 22.25 s for A, 16.85 s for B and 87.46 s for C, with six measured attempts per arm. Provider availability remains a limitation on the observed comparison. The failed rows remain in the denominators. [Request accounting and timings](../evidence/phase-12/reliability-recovery.md#reliability-v2-results-and-gate)

## Held-out results

**Original decision was NO-GO for Phase 13.** All 24 scheduled attempts have terminal ledger rows and zero remain unrun. Ten matched the independent oracle and 14 were unsuccessful. Four evidence seals failed and one attempt was interrupted. The five affected rows remain in their assigned denominators and carry no witness credit. The remaining 19 attempts sealed. [Frozen ledger](../evidence/phase-12/heldout-r1/attempts.jsonl) · [All case outcomes](../evidence/phase-12/heldout-r1/summary.md)

| Original layout | A · deterministic | B · one-shot Gemini | C · interactive Gemini |
|---|---:|---:|---:|
| Correct disposition | 4/6 | 1/6 | 0/6 |
| Positive recall | 2/3 | 1/3 | 0/3 |
| Target accuracy | 3/5 | 1/5 | 2/5 |
| Paired discrimination | 3/4 | 1/4 | 0/4 |
| False witnesses on negatives | 0/3 | 0/3 | 0/3 |
| Wrong-target witnesses | 0 | 0 | 0 |
| Correct ambiguity abstention | 1/1 | 0/1 | 0/1 |
| Correct unreachable disposition | 0/1 | 0/1 | 0/1 |
| Correct clean disposition | 1/1 | 0/1 | 0/1 |
| Portable test yield per positive | 2/3 | 1/3 | 0/3 |
| Same bytes certified on reordered pair | 2/2 | 1/1 | 0 eligible |

Arm A produced the most correct outcomes and portable tests in this batch, with no provider calls. Its separate reordered authoring runs matched 5/6 expectations, selected 4/5 eligible targets, correctly handled the unreachable dialog, and recorded 0/3 false witnesses on negatives. The B witness used one tool-free model request for the alternate-dismissal case. C reached the correct control in the alternate-dismissal and crowded clean cases using both browser tools. HTTP 503 ended those investigations before they produced certifiable decisions. On the ambiguous case C completed observation before HTTP 503. The results capture both authoring and operational failures. One repetition per model arm limits conclusions about run-to-run variability. The batch provides no evidence of interactive-arm superiority. [Independent audit](../evidence/phase-12/heldout-r1/audit.json)

| Arm | HTTP receipts | Input tokens observed | Output tokens observed | Thinking tokens observed | Median end-to-end, range |
|---|---:|---:|---:|---:|---:|
| A original | 0 | 0 | 0 | 0 | 17.79 s, 1.08–28.07 s (4 measured) |
| B | 2 | 2,703 | 67 | 0 | 180.27 s, 6.11–180.33 s (5 measured) |
| C | 12 | 23,588 | 652 | 0 | 88.38 s, 29.94–182.04 s (5 measured) |
| A reordered | 0 | 0 | 0 | 0 | 8.08 s, 1.43–15.65 s (5 measured) |

The ledger spans 26 min 36 s from first claim to last terminal row. Ten HTTP 200 receipts carry 26,291 input and 719 output tokens, or 27,010 total. Four HTTP 503 receipts carry no token counts. The five model timeouts and two workspace-cancelled model trials carry no HTTP receipt. The provider-side totals for those trials are unknown. There was no recorded HTTP 429 or retry metadata. The schedule remained within its 54-request bound and used the operator's billing-disabled project. Latencies include pacing, timeout handling and browser work through certification when applicable. Timing distributions omit attempts with no measured end-to-end value. [Audit and reconciliation](../evidence/phase-12/README.md#step-122-audit-and-gate)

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

The historical protocol has 48 investigations, comprising 12 A runs, 18 B runs and 18 C runs. The operator approved the prospectively reduced protocol with all six cases, both A layouts and both model arms, using one B and one C repetition per case. One repetition provides no within-case estimate of run-to-run variability for either model arm. Seed 17 fixes the case order with alternating B/C order inside the blocks. [Prospective schedule](../evidence/phase-12/heldout-schedule.json)

| Budget | Full 3 repetitions | Approved 1 repetition |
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

The single-day plan reserved up to 54 remaining daily requests, with at least 4 RPM and roughly 20,000 input TPM at the chosen pacing. The operator reported a 20 RPM limit and authorized only the billing-disabled project. The planning allowance was roughly 122,000 estimated tokens plus headroom for up to 54 requests. Around 270,000 total tokens allows for 4,200 input tokens per request plus the output cap. The full design would require up to 162 remaining daily requests at the same pacing. [Gemini API limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Gemini Flash-Lite pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite)

## Reproduce from frozen receipts

The read-only reconstruction uses the existing ledgers and archived runs. It performs no browser authoring and no provider requests. Use the [locked judge environment](JUDGE_SETUP.md) and run from the repository root. The local Python and console paths below refer to the editable environment created in the judge card.

```bash
python="$release/editable/bin/python"
app="$release/editable/bin/focuswitness"
for variant in heldout-r1 reliability-v2; do
    record="evidence/phase-12/$variant"
    snapshot=$(mktemp -d)
    cp "$record/protocol.json" "$record/attempts.jsonl" "$snapshot/"
    "$python" -m zipfile -e "$record/runs.zip" "$snapshot"
    "$app" evaluate --summarize "$snapshot"
    "$python" evidence/phase-12/audit.py "$snapshot" "$snapshot/summary.json" \
        >"$snapshot/audit.json"
    for output in summary.json summary.md audit.json; do
        cmp "$snapshot/$output" "$record/$output" || exit 1
    done
    if [ "$variant" = reliability-v2 ]; then
        "$python" evidence/phase-12/reliability-operations.py "$snapshot" \
            >"$snapshot/operations.json"
        cmp "$snapshot/operations.json" "$record/operations.json" || exit 1
    fi
done
```

The [original evidence](../evidence/phase-12/README.md) and [reliability recovery](../evidence/phase-12/reliability-recovery.md) preserve the original protocols, failed attempts and execution commands. The [manually authored Team Access Management witness](../evidence/phase-16/team-permissions.md) is a separate live example, outside the frozen denominators.
