# Team Access Management live witness

**Additional manually authored live scenario outside the frozen evaluation corpus.** The operator supplied an expected-behavior draft and confirmed it. The model explored and proposed the path. The run provides evidence of live grounding and interaction with a supplied expectation.

The app presents repeated **Manage access** buttons for Engineering, Finance, and Support. The confirmed contract was to activate Finance's button with Enter, dismiss the **Team permissions** dialog with Escape, and return focus to Finance's button. The open observation bound the dialog to the exact **Finance** heading. The host validated a semantic plan for that opener 28.361 s after the recorded run start. The exploratory prefix used six physical keys up to and including activation. Independent replay then performed the dismissal and final assertion on each build.

| Verified fact | Saved evidence |
|---|---|
| Run | `461b949d…`, live, December 17, 2026, 04:35:00–04:35:53 UTC |
| Provider | Gemini `gemini-3.5-flash-lite` through OpenMinion 0.1.26 |
| Provider usage | 6 request starts, 6 HTTP 200 receipts, 19,946 reported input tokens, 385 reported output tokens |
| Completed tools | Two `describe_controls` returns and one `try_path` return |
| Candidate | Dialog opened and closed, final focus on Engineering's **Manage access**, all three detached trials failed at the final focus assertion |
| Reference | Dialog opened and closed, final focus on Finance's **Manage access**, all three detached trials passed |
| Certified outcome | `WITNESSED / candidate-only-failure`, same test SHA-256 `605a480e39981515f63ad0a8a09065305a510a238d18af0a2f809c83c737ad60` |
| Seal | 13 payloads accepted by `verify_manifest`. The original manifest SHA-256 is `f0c70dfa1671b93c0c8db5573cd0cc9718859c9e2a50d01a3ce7f10e244fcbc1`. |

The [review projection](team-permissions.json) contains the build hashes, confirmed behavior, semantic plan, per-request usage, both replay traces, and six detached results. It was derived from the verified private bundle and can be checked for consistency independently. The original build files, private bundle, and generated test remain local. This projection documents the custom run. Use the [bundled booking example](../../examples/recorded-run/README.md) for independent public reproduction.

Three other sealed bundles with the same case ID were inconclusive and ended with HTTP 503. Two recorded a single 503 in exploration. One recorded four HTTP 200 responses before its final 503. The earlier Phase 14 intake outage with a drafting 503 is documented in its own receipt. These records remain separate from the successful run and from the frozen benchmark. [Phase 14 provider outage](../phase-14/README.md#descriptor-level-terminal-isolation)

[Operator's live pipeline screenshot](../../docs/assets/team-permissions-live.webp) shows the verified run during independent replay. A matching final-result screenshot was not found in the local screenshot locations reviewed. To include it in the gallery, supply the existing certified-result capture for this run so it can be checked for private identifiers before publication.
