# FocusWitness architecture

FocusWitness verifies a single expectation about keyboard focus after a same-document modal is dismissed. A model proposes an interaction. A deterministic verifier determines whether the confirmed behavior holds.

```mermaid
flowchart TB
    A["CLI or terminal workspace"] --> B["Resolve and hash authorized static builds"]
    A --> C["Review provider disclosure and confirm intent"]
    C -. "optional draft" .-> D["Hosted provider"]
    B --> E["Candidate-only browser worker"]
    C --> F["OpenMinion agent in a scoped runtime"]
    F <-->|"describe_controls and try_path"| E
    F <-->|"one configured adapter"| D
    F --> G["Host grounds and validates proposal"]
    G --> H["Fresh Chromium replay on candidate and reference"]
    B --> H
    H --> I["Verdict classification and trusted compiler"]
    I --> J["Separate interpreter runs generated pytest test"]
    J --> K["Sealed run and reviewable evidence"]
    K --> L["Separate approval for file publication"]
```

## Intake, consent and grounding

The CLI accepts a case JSON or an inline complaint. Intake resolves explicitly authorized static roots, bundled fixtures, and URLs registered by the local fixture server. Snapshotting validates the build, bounds its files and hashes their contents. The human reviews an expectation assembled manually or with optional model-assisted drafting. Disclosure approval precedes provider use. Confirmation binds the behavior and the approved builds to an immutable intent. [CLI](../src/focuswitness/cli.py) · [Static input](../src/focuswitness/fixtures.py) · [Confirmation](../src/focuswitness/intent.py)

An OpenMinion 0.1.26 runtime uses one explicitly chosen model and a scoped session and data root. The qualified Gemini native adapter keeps signed function-call parts and compatible IDs in memory across turns. Groq uses an explicitly selected profile. The agent only receives candidate observations. Its browser tools page accessible controls and try a bounded prefix of supported physical keys on a uniquely grounded opener. The agent can propose an interaction or ask for clarification. Tool dispatch and results produce separate observations from provider replies. [SDK boundary](../src/focuswitness/sdk.py) · [Gemini adapter](../src/focuswitness/gemini.py) · [Tools](../src/focuswitness/tools.py)

The host validates structure, observation references and their semantic meaning. Accessible role and name are combined with context such as a row header or named group. An opener with a duplicate label needs unique context. The visible modal must match the confirmed contract and subject. A proposal that fails a guard cannot become a witness. [Investigation](../src/focuswitness/investigate.py) · [Replay validation](../src/focuswitness/replay.py)

## Independent replay, certification and publication

Fresh sandboxed Chromium contexts replay the validated path against the candidate and, when supplied, the reference. The reference is available to this verifier after authoring. The verifier records whether each build reached the expected dialog, dismissed it, and restored focus to the confirmed target or an explicitly approved alternative.

| Result | Meaning |
|---|---|
| `WITNESSED` | Candidate fails the final focus assertion and the paired reference passes. The identical generated test confirms the contrast in three fresh detached trials per build. |
| `OBSERVED_MISMATCH` | Candidate-only mismatch with reproducible failure. Test is provisional. |
| `NO_MISMATCH` | The candidate met the confirmed contract and any supplied reference also passed. |
| `NEEDS_CLARIFICATION` | The available evidence leaves the intended target or behavior ambiguous. |
| `INCONCLUSIVE` | A guard, comparison, provider, budget, or certification problem prevented a trustworthy verdict. |

The application renders the test from a trusted template and a validated plan. The export-only interpreter has pinned Playwright and pytest dependencies and receives a sanitized environment. Certification checks exact file bytes, structured trial receipts, the failure stage, and the focus assertion rather than treating a nonzero exit as evidence by itself. [Classifier](../src/focuswitness/verdict.py) · [Compiler](../src/focuswitness/export.py) · [Detached verifier](../src/focuswitness/testcheck.py)

A run seal binds artifact hashes and validated state. Inspecting a recording checks its evidence without executing model-supplied code. Fresh verification creates a linked replay using reviewed snapshots or separately authorized builds. Publishing an eligible test requires approval of its digest and destination. [Evidence seal](../src/focuswitness/evidence.py) · [Publication](../src/focuswitness/publish.py)

## Worker lifecycle

The interactive terminal workspace delegates CLI jobs to a detached subprocess. Standard descriptors are isolated from curses, and the parent receives structured progress and approval exchanges over a private channel. Browser and detached pytest work use separate owned subprocesses. Cancellation and deadlines close owned resources and preserve the evidence appropriate to the outcome. A provider outage can produce a sealed inconclusive run while sealed recordings remain reviewable offline. [Terminal worker](../src/focuswitness/tui/worker.py) · [Browser worker](../src/focuswitness/browser.py) · [Security and privacy](../SECURITY.md)
