# Phase 11 recovery · Gemini and corpus qualification

The operator selected `gemini-3.5-flash-lite` and independently reported two successful direct REST calls totaling 145 tokens. Those calls established connectivity and one native function selection. FocusWitness did not repeat them. The previous Phase 11 offline exit decision and Groq receipts remain historical records. [Previous phase report](README.md)

## SDK compatibility and containment

The installed OpenMinion 0.1.26 setup catalog returned the `gemini` preset using the OpenAI-compatible `https://generativelanguage.googleapis.com/v1beta/openai/` endpoint, `GEMINI_API_KEY`, and recommended `gemini-3.6-flash`. The installed adapter serializer reconstructs each tool call from ID, name and arguments. The canonical SDK tool model has no field for signed Gemini parts. The codec regression demonstrates the gap and refuses a mismatched function response ID.

FocusWitness uses the installed SDK's agent loop, tool permission checks and canonical actions. A provider-specific transport encodes Gemini native `generateContent` requests, receives unmodified parts and associates signed replies with the original IDs. Earlier model parts and later function responses retain those IDs in the native request. The Gemini browser-facing opening tool accepts `target_ref` and `activation_key`. The host compiles them into the previously guarded tab-until and activation operations. Initial observation and terminal JSON are separated. Gemini uses native SDK control calls and retains signed history during finalization.

The only live Gemini route is an HTTPS POST to `/v1beta/models/gemini-3.5-flash-lite:generateContent` on `generativelanguage.googleapis.com`. The native transport disables redirects and proxy environment inheritance. The selected key is sent through the `x-goog-api-key` header. The known alternate provider key is removed from the isolated runtime environment. Hosted consent, candidate scope, session IDs and independent publication review remain checked. No application setting changes billing or confirms which external tier issued a key. The live qualification requires a project without billing. [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling) · [Native thought signatures](https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures) · [Flash-Lite pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite)

Gemini HTTP 400, 401, 403, 429 and 503 terminate the attempt without repeating the request. Only safe HTTP status, usage and applicable quota/retry metadata go to receipts. SDK-level budgets still cap requests and wall time. Prompt and completion counts come from provider usage metadata. Completion includes separately reported thinking tokens, and the provider's reported total is stored separately. Raw Gemini signatures and candidate messages stay out of evidence.

## Corpus requalification

Compared Pydantic schemas generated with the locked environment from Phase 3 commit `28f5bbd` and the current contracts. `ExpectedBehavior`, `KeyboardAction`, `Proposal` and `ActionPlan` were identical. `VerificationResult` gained `expected_behavior` and definitions for `ExpectedBehavior` and `VerificationBinding`. `ReplayResult` and `TestCheck` changed to carry later verification evidence. Historical verdict receipts remain bound to the grammar under which they were recorded.

Preserved the byte-exact [original freeze](corpus-v1/freeze.json), [development split](corpus-v1/dev.json) and [held-out split](corpus-v1/heldout.json). Verified both original split manifests against their pinned SHA-256 and historical grammar using `verify_split_manifest`, which read and validated actual case, oracle and build bytes. Rebuilt each split using the same cases, digests, seed and fixture freeze timestamp. The new metadata was produced by `compute_grammar_hash`, `compute_split_manifest_hash` and `compute_corpus_freeze_hash`, then checked with strict `verify_corpus_freeze(expected_freeze_hash=...)`. A regression test asserts unchanged case records and digest inventories for both splits. The current freeze is `corpus-v2` with ID `a1df3012cee1aca01af522e40bbf98940b6a7ccaac47b3af4e98a17de0e505d3`. The historical receipt still points to the original freeze.

No case report, oracle label or fixture byte was edited during requalification. The offline `evaluate` boundary validates the current grammar and still returns engine-unavailable. No scoring or Phase 12 implementation began.

## Offline evidence

- Corpus unit checks and the CLI inventory boundary passed **16**, exit 0.
- Nine real Chromium corpus checks and the first signed native SDK fixture passed **10** with 24 deselected, exit 0. These recovered the earlier setup errors against the strict grammar check.
- The first Gemini fixture run passed 9 and failed 1 because the mock did not unwrap OpenMinion's real tool result envelope. The corrected mock proves both exact signed call parts and matching results on the next native requests.
- The expanded native Gemini fixture completed an actual paired browser replay using a model fixture, then produced candidate/reference detached outcomes `[1, 1, 1, 0, 0, 0]` at the intended assertion site. All 10 Gemini tests passed in the mixed targeted run. One older intent test still expected multi-model consent from the Groq default. Its expectation now matches the single-model CLI policy, and the targeted intent and bundled Gemini selection run passed **14**, exit 0.
- Provider status tests use injected HTTP responses and synthetic keys. No new hosted request is part of the offline work.

## Live gate

The bounded command selects the booking witness test alone, enforces an eight-request maximum, and supplies denial for any publication prompt. Separate operator approval is required for a hosted run and for a later abstention run. A prerelease result needs an actual model-selected opener, tool-body receipts, a validated proposal, paired replay and matching standalone pytest results. A second fixture checks genuine grounded abstention only after a witnessed run.

The final Gemini-only check passed **11 tests in 43.76 seconds**, exit 0. It includes both the signed Gemini mock witness with differential export and the signed ambiguity mock with zero prefix calls. The transport receipt now records Gemini's actual native tool fields and encoded request size. The preliminary broad run was stopped after 58 passes and 16 deselections, exit 2, so the complete checkpoint would include that final telemetry correction. No hosted credentials were present in either run.

[Redacted mock receipts](gemini-offline-receipts.json) retain both outcome IDs, tool names and differential results. Usage values in those receipts are synthetic. The mock witness sent seven native request envelopes totaling about 83 KiB of JSON, which informs the live token estimate. An offline reproduction passed a synthetic `thoughtSignature` to OpenMinion's canonical `ToolCall.model_validate` and observed `extra_forbidden`, independently confirming that the compatibility layer cannot carry that field in the canonical object.

## Pre-qualification offline checkpoint

The complete `python -m pytest -q -m 'not live_model' --tb=short --show-capture=no --junitxml <private-dir>/offline.xml` command on the local Chromium host passed **641 tests**, with **16 live tests deselected**, zero failures or skips, and exit 0 in 556.83 seconds. The environment disabled pytest plugin autoload, selected the existing export-only interpreter and removed hosted credentials. Ruff lint and format passed on 98 files. `uv lock --check --offline` and `uv pip check` passed for 50 packages. The environment diagnostic launched and closed sandboxed Chromium and passed three checks in 2.67 seconds. The final checkpoint below covers the live-proven handoff.

The operator confirmed the existing key is on a project without billing and authorized one Gemini witness after the offline gate. The launched command selects only `tests/live/test_author_e2e.py::test_live_author_with_denied_publication` with `FOCUSWITNESS_PHASE11_LIVE=1` and `FOCUSWITNESS_LIVE_PROFILE=examples/gemini.json`. It allows eight requests and uses denial for the publication prompt. Estimate at approval was 20,000–30,000 tokens, based on the mock's encoded request sizes.

## First authorized Gemini witness

The first live witness made seven HTTP 200 requests on `gemini-3.5-flash-lite`, with 19,141 prompt tokens, 728 completion tokens including reported thinking when present, and 19,869 total reported tokens. There were no rate-limit or HTTP errors. The real `describe_controls` and `try_path` bodies both returned. Requests 4 and 6 were tool-free structured finalizations, separated by the one bounded host revision. Both terminal attempts ended in host `invalid-input`. The CLI sealed an inconclusive run, exit 4. Pytest exited 1 in 26.14 seconds. There was no detached attempt or project write. [Redacted live witness receipt](gemini-live-witness-01.json)

The signed native tool loop worked in the live run. The redacted event log identifies terminal validation as the failing stage, but it does not contain the raw model proposals or enough detail to identify the exact invalid field. The follow-up keeps the Gemini terminal reply in attempt-local memory for host validation, without relying on later SDK text rendering. It constrains the finalization status fields and reduces Gemini's proposal to model-selected references and dismissal actions. The host reconstructs the previously executed opening only if the proposed opener and dialog reference match a returned receipt for the compact prefix, then applies the original grounding checks. The worker now emits a finite terminal-rejection phase and reason for future diagnostics. The shared ActionPlan and corpus grammar are unchanged.

The compact handoff, Groq-compatible investigation checks and corpus unit suite passed **38 tests** in 55.03 seconds, exit 0. The explicit wrong-opener receipt test passed separately in 1.97 seconds. The complete 641-test checkpoint predates the live-driven Gemini finalization correction, so these newer runs are tracked separately.

## Corrected live witness

The revised prompt and terminal transport passed both focused mock outcomes in 24.77 seconds. The subsequent separately authorized Gemini witness passed in 34.84 seconds, pytest exit 0. It made seven HTTP 200 requests with 19,031 prompt tokens, 694 completion tokens and 19,725 total reported tokens. It returned from both actual browser tools, passed host grounding, and certified file SHA-256 `d02c3b35291b7d6b435057792642f8cf7a722e9665f98e15d6caef2a4bc4b65e`. Candidate and reference subprocess exit codes were `[1, 1, 1, 0, 0, 0]`. The CLI returned its publication-denied status 6 and the destination remained absent. [Live witness receipt](gemini-live-witness-02.json)

## Authorized live abstention

The duplicate-row abstention received seven HTTP 200 responses, using 17,651 prompt and 963 completion tokens, total 18,614. The actual `describe_controls` body returned. No opening attempt entered and no test or destination file was created. The signed tool result moved to a tool-free `GeminiProposalReply` response. Both host reviews reported `proposal-schema/invalid-input`, including the bounded revision. The CLI sealed `INCONCLUSIVE/invalid-input`, exit 4, rather than the required `NEEDS_CLARIFICATION/ambiguous-subject`. Pytest exited 1 in 18.50 seconds. The receipt gives the exact rejection stage and outcome. It cannot identify a specific invalid field because raw rejected model output is discarded by design. [Abstention receipt](gemini-live-abstention-01.json) · [Live JUnit projection](gemini-live-junit.xml)

The three separately authorized attempts used **21 requests and 58,208 reported tokens** in total (55,823 prompt, 2,385 completion). All returned HTTP 200. There was no rate-limit or authentication error, provider fallback or paid model use. The operator's two earlier direct calls and 145 tokens are separate from these application totals. Live testing stopped after the abstention. The resulting phase blocker is the absence of a genuine grounded abstention on the selected provider.

The public witness projection includes the selected Delta opener, the actual open-prefix stages, the observed candidate and reference focus destinations, and the common failure assertion site. That run used its single permitted revision after an opening-receipt rejection. The abstention projection records both proposal-schema rejections and the absence of any opening trace. These fields were read from manifest-verified sealed runs. The rejected Gemini text and thought signatures were not exported.


## Final checkpoint and phase decision

The full key-free suite on the exact code used for the corrected live witness and the live abstention passed **642 tests**, with **16 live cases deselected**, zero failures or skips, exit 0, in 570.51 seconds. This latest run includes the added opening-receipt rejection check. It used the same host, sandboxed Chromium, disabled pytest plugin autoload, and separate export interpreter as the pre-qualification checkpoint. [Final offline JUnit](gemini-offline-junit.xml)

**NO-GO for Phase 12.** The corpus, final complete offline suite and genuine Gemini witness pass. Live ambiguity still needs a schema-valid grounded clarification. The most recent attempt reached proposal-schema validation twice and stopped safely. A future attempt requires targeted investigation of that rejected shape and fresh authorization. No Phase 12 scoring or implementation began. The original contracts and fixture bytes remain unchanged, and no dependency was added.
