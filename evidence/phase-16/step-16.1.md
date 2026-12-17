# Step 16.1 · Judge and engineering documentation

Started December 17, 2026 from a clean `088026d1de70d40a11c7791cdba5d1db99da2fac`. The remote candidate `d696f47180a55cc4c624e3e2902c25f3a40a9d7d` and its successful Ubuntu workflow were confirmed. Neither the local nor the remote tag inventory contained `v0.1.0rc1`. [Phase 15 CI](https://github.com/saurabhduhariya/FocusWitness/actions/runs/49981347780)

## Deliverables and evidence

- The [README](../../README.md) starts with the bundled key-free path, separately labels the archived booking and genuine live Team Access Management screenshots, and points operators and SDK maintainers to distinct guides.
- The implemented [architecture](../../docs/ARCHITECTURE.md) and [security boundaries](../../SECURITY.md) reference the actual intake, model tools, host grounding, independent replay, detached certification, evidence, export approval, and worker lifecycle. The [license summary](../../THIRD_PARTY.md) points to the locked inventory and labels screenshot and fixture provenance.
- The original Phase 12 and reliability v2 ledgers were unpacked in private scratch directories. The installed `evaluate --summarize`, `audit.py`, and the v2 `reliability-operations.py` reproduced every archived report byte-for-byte, all exits 0. The original scored 10/24 with 19 seals. V2 scored 20/24 with 24 seals, A 6/6 on both layouts, B and C 4/6 each, zero false witnesses across 12 negative attempts, and 34 provider starts with 31 HTTP 200 responses and three HTTP 503s. Its 89,452 metered tokens split into 87,235 input and 2,217 output. The known-case and single-repetition limitations remain visible. [Evaluation](../../docs/EVALUATION.md)
- The [manual live receipt](team-permissions.md) and [redacted projection](team-permissions.json) came from a local read-only manifest check. The source passed all payload checks. Request indices, token totals, completed tool bodies, plan-to-observation references, both traces, and six detached receipts were cross-checked. The live screenshot shows the same run's pipeline. Lossless WebP encoding and metadata removal preserved all pixels. The screenshot of the final result can be added if the operator supplies that specific capture.
- The [SDK notes](../../BUILDING_BLOCKS_TESTED.md) explain the version pin, genuine versus stubbed dispatch, paging, schemas, session isolation, approval and observed adapter behavior. The offline signature probe reproduced its Phase 13 JSON byte-for-byte, exit 0. No upstream acknowledgment or fix PR is claimed.
- The documentation index now routes judges, operators and maintainers to separate entry points. The planning index explicitly identifies historical instructions. Historical work orders, raw ledgers, failed attempts, fixture and corpus files, and bundled resources were preserved. One personal workspace path in the historical setup report was replaced by its checkout-relative description.

## Focused engineering review

| Priority | Finding and action |
|---|---|
| P0 | No release blocker found in the reviewed boundaries. Inspected distribution resource loading, provider error handling, confirmation, candidate-only grounding, semantic replay, evidence verification, detached certification, export publication, and isolated worker cleanup. The architecture and security guide link the relevant regressions. |
| P1 | The public path could lead readers to historic Groq-oriented and benchmark-execution instructions. The README, judge card, terminal guide, planning index and evaluation audit path now route to the tested current workflow. The judge card also distinguishes the successful manual scenario from the earlier provider outages. |
| P2 | Additional custom result screenshots belong in the gallery only after asset review. The public booking controls already support independent reproduction. The private custom static app and unreviewed captures were left out of the release. |

There were no runtime, provider, prompt, fixture, test, lock or CI changes in this step.

## Verification

The previously qualified local wheel was exercised through `scripts/check_distribution.py` from an isolated shell using the independent detached environment. Doctor, recorded inspection, fresh verification, reordered verification, plain TUI and export all passed. The standalone booking test produced candidate exit 1 at `FocusReturnMismatch` line 785 and reference exit 0. The file digest stayed `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce`. The configured live CLI syntax was checked using `author --help` only. The new README sequences the same recorded commands and uses the installed `app` path created by the judge card.

The changed-document path and anchor check covered 181 internal targets without errors. Ruff lint, Ruff format and Git whitespace checks passed. A cached, offline wheel rebuild checked the revised README payload, license and existing 43 package files. This Step 16.1 build had SHA-256 `fa73537a096137501ef4e1e5b8e102365ea9ad0309c75d6a3ae7efbb02c43907`. The full serial checkpoint used cached CPython, Chromium and the isolated export interpreter with provider credentials absent. `pytest -q --strict-markers --tb=short --show-capture=no -m 'not live_model' --junitxml=...` exited 0 after 696.90 s with **729 passed and 16 deselected**. JUnit recorded zero failures, errors and skips. The JUnit and command transcripts are under ignored `.runtime/phase16-validation/`. No hosted inference requests or new benchmark runs occurred.

**Step 16.1 verified. GO for Step 16.2.**
