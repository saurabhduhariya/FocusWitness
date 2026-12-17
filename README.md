# FocusWitness

**Don't just report accessibility bugs. Prove them.**

FocusWitness is an OpenMinion-powered keyboard accessibility regression testing agent. Give it a focus-restoration complaint and reviewed local builds. Confirm what should happen, let the agent find the keyboard interaction, and get a standalone Playwright pytest file when independent replay and certification establish the regression.

![Python 3.11](https://img.shields.io/badge/Python-3.11-356d9c) ![OpenMinion 0.1.26](https://img.shields.io/badge/OpenMinion-0.1.26-6550a3) [![MIT license](https://img.shields.io/badge/license-MIT-31735b)](LICENSE) [![Qualified version 0.1.0rc1](https://img.shields.io/badge/qualified-0.1.0rc1-31735b)](RELEASE.md)

![FocusWitness booking comparison with WITNESSED verdict. The candidate returns focus to Alpha's Edit button and the reference returns it to Delta's Edit button.](docs/assets/booking-comparison.png)

*Certified booking comparison in the terminal workspace, viewed from the bundled synthetic recording.*

| Verified result | What was counted |
| --- | --- |
| **729 offline tests passed** | Phase 16 qualification on Ubuntu 24.04. [Exact qualification receipt](evidence/phase-16/step-16.2.md) |
| **20 correct dispositions in 24 attempts** | Previously exposed reliability follow-up. [Frozen results](#evaluation) |
| **0 false witnesses in 12 negative attempts** | Negative subset of that follow-up. [Scoring and limits](docs/EVALUATION.md#reliability-v2-follow-up) |
| **3 candidate focus failures and 3 reference passes** | Detached certification of one identical test in the separate live Team Access Management scenario. [Run projection](evidence/phase-16/team-permissions.json) |

## Contents

[Problem](#the-problem) · [Workflow and features](#what-focuswitness-does) · [Demo](#demo) · [Architecture](#system-architecture) · [OpenMinion](#openminion-integration) · [Stack](#technology-stack) · [Installation](#installation) · [Key-free quick start](#quick-start-without-an-api-key) · [Live investigation](#live-investigation) · [Custom example](#team-access-management-example) · [Generated test](#generated-regression-test) · [Evidence](#verdicts-and-evidence) · [Evaluation](#evaluation) · [SDK findings](#sdk-engineering-findings) · [Security](#security-and-privacy) · [Testing](#testing-and-reproducibility) · [Repository](#repository-structure) · [Scope](#limitations-and-roadmap) · [Docs](#documentation-and-contribution) · [Author](#author-and-license)

## The problem

A keyboard user opens Finance's permissions dialog, presses Escape, and lands on Engineering's **Manage access** button. The next keystroke starts from the wrong team. A maintainer needs to identify the exact opener among repeated labels, prove that the intended dialog opened and closed, and check where focus settled against the user's confirmed expectation. The regression test also has to distinguish a faulty build from a working control.

FocusWitness turns that narrow, reviewed focus-restoration complaint into a reproducible test. It complements accessibility checks that identify other issues with focus and keyboard interaction.

## What FocusWitness does

1. Receive a complaint and explicitly authorized static builds. Supply an expectation or use optional hosted drafting after disclosure approval.
2. Confirm the intended opener, dialog, dismissal and final focus. The host binds the confirmed behavior and build hashes to immutable intent.
3. Let OpenMinion observe candidate controls, use semantic context to distinguish repeated names, and propose a bounded keyboard interaction grounded in actual tool returns.
4. Validate the proposal and independently replay it in fresh Chromium contexts against candidate and reference. The verifier checks dialog identity, lifecycle, keyboard effects and settled focus.
5. Render a standalone pytest test from a trusted template, certify identical bytes on both builds, and seal the evidence. Export requires separate approval of the test digest and destination.

Use the CLI or terminal workspace to review observations, compare traces, verify sealed runs offline or check an existing generated test. The terminal also reports provider failures, so an interrupted investigation remains distinguishable from a completed focus check.

## Demo

![FocusWitness dashboard offering the Quick-start demonstration and environment diagnostics.](evidence/phase-14/screens/dashboard-refined-120.png)

*Choose Quick-start demonstration to inspect the synthetic booking recording shown at the top of this page.*

![Genuine Team Access Management investigation showing six HTTP responses, three completed tool calls and the candidate focus mismatch on Engineering.](docs/assets/team-permissions-live.webp)

*The live pipeline shows the guarded Finance opener and the start of verification. In the completed run, Escape moved focus to Engineering on the candidate and returned it to Finance on the reference.*

The final video is pending Phase 17. [Four-minute demo storyboard](docs/DEMO.md)

## System architecture

![Architecture across intake and authorization, candidate-only OpenMinion exploration, and independent verification and certification.](docs/assets/architecture.svg)

The CLI/TUI accepts the complaint and creates hashed snapshots. With consent, OpenMinion runs one configured provider and observes the candidate through `describe_controls` and `try_path`. Its typed proposal crosses a host validation boundary. The verifier gets both snapshots and uses fresh browsers. A trusted renderer and detached pytest certify the file. The host seals the evidence before any approved export.

[Editable Excalidraw scene](docs/assets/architecture.excalidraw) · [Architecture and worker lifecycle](docs/ARCHITECTURE.md)

## OpenMinion integration

OpenMinion **0.1.26** runs the agent and its tool-call loop. A browser observation can lead to another page of controls or to a guarded opening prefix. The agent then uses the actual return to select the opener and justify its plan or ask for clarification.

| SDK building block | Role in FocusWitness |
| --- | --- |
| `APIRuntime.from_config_path` | Open a scoped runtime with a sanitized profile and temporary state. |
| `@tool`, `Agent(tools=...)`, runtime tool registry | Register the two typed browser capabilities for this investigation, constrain exposure and clear temporary entries. |
| `Agent.run` and `approval_callback` | Dispatch eligible calls under host policy and feed results into the next model turn. |
| `output_type` and typed-output errors | Recover the decision handoff while the host independently checks the full JSON and observed IDs. |
| Thread IDs, timeouts and cancellation | Continue a bounded correction in the same thread, isolate independent runs and close owned resources on exit. |

This excerpt is from the actual SDK boundary. The timeout, approval callback and cancellation event are supplied by the host. [Source](src/focuswitness/sdk.py#L1972-L1979)

```python
raw_res = agent.run(
    message,
    timeout_seconds=remaining,
    approval_callback=effective_approval_cb,
    cancel_event=cancel_event,
    thread_id=thread_id,
    resume=turn > 0 and thread_id is None,
)
```

The Gemini adapter keeps native function parts and thought signatures in memory, correlating call IDs when sending tool responses back to Gemini. A provider request or HTTP 200 counts transport activity. A completed tool receipt records a tool-body effect, and the host still checks whether the final decision is grounded in it. Tool exposure is limited to candidate observations and bounded keyboard prefixes. The reference and filesystem stay outside the agent's capabilities. [Adapter](src/focuswitness/gemini.py) · [Tools](src/focuswitness/tools.py)

**[OpenMinion building blocks tested](BUILDING_BLOCKS_TESTED.md) · [What we learned](WHAT_WE_LEARNED.md)**

## Technology stack

| Technology | Responsibility |
| --- | --- |
| CPython 3.11.18, argparse | Application, CLI and worker processes |
| OpenMinion 0.1.26, Gemini 3.5 Flash-Lite | Agent runtime, tool dispatch and qualified hosted inference |
| Playwright 1.66.0, Chromium Headless Shell | Keyboard interaction and sandboxed browser replay |
| Pydantic 2, SHA-256 | Contract validation and integrity of snapshots, tests and evidence |
| pytest, Ruff | Automated qualification, detached regression tests and linting |
| Rich, curses | Command output and interactive terminal workspace |
| uv, GitHub Actions | Locked installs and hosted Ubuntu distribution qualification |

## Installation

The qualified target is **Ubuntu 24.04 LTS, Linux x86-64, CPython 3.11.18**. Use an unprivileged session with Chromium sandbox support. Playwright installs the Ubuntu browser libraries with `--with-deps`, which may prompt for sudo. If AppArmor blocks user namespaces, have an administrator permit them for the installed browser executable. The first install needs internet access for source, dependencies and the browser. The key-free checks can then run locally.

Clone with GitHub access and run the following Bash commands from the checkout. They use the same hashed locks and editable install as the [checksum-pinned judge setup](docs/JUDGE_SETUP.md), which also covers uv acquisition, wheel installation and cache reuse.

```bash
git clone https://github.com/saurabhduhariya/FocusWitness.git
cd FocusWitness
repo="$PWD"
release=$(mktemp -d)
uv=$(command -v uv)  # Use uv 0.13.14 from the judge setup.
export UV_PYTHON_INSTALL_DIR="$release/python" UV_CACHE_DIR="$release/cache"
"$uv" python install --no-bin 3.11.18
python=$("$uv" python find --managed-python 3.11.18)

for name in editable export; do
    "$uv" venv --no-project --python "$python" "$release/$name"
done
"$uv" pip sync --python "$release/editable/bin/python" --require-hashes \
    --only-binary :all: requirements.lock
"$uv" pip sync --python "$release/export/bin/python" --require-hashes \
    --only-binary :all: requirements-export.lock
"$uv" pip install --offline --python "$release/editable/bin/python" \
    --no-build-isolation --no-deps --editable .

export PLAYWRIGHT_BROWSERS_PATH="$release/chromium"
export FOCUSWITNESS_EXPORT_PYTHON="$release/export/bin/python"
app="$release/editable/bin/focuswitness"
"$release/editable/bin/python" -m playwright install --with-deps --only-shell chromium
"$app" doctor
"$app" tui
```

## Quick start without an API key

Run these in the configured shell. The bundled `recorded-run` alias also works outside the checkout.

```bash
"$app" doctor
"$app" inspect recorded-run
"$app" verify recorded-run --fresh-browser
"$app" check-export recorded-run --shuffle-rows
"$app" tui --plain
"$app" tui
```

Doctor checks dependencies, the detached interpreter and sandboxed Chromium. Inspection checks the synthetic recording's seal. Fresh verification opens the browser and reproduces the mismatch. The shuffled check runs the exact test against both reordered fixtures, preserving the candidate failure and reference pass. In the interactive TUI, press **4** for **Quick-start demonstration** to explore the saved result. [Recording provenance](examples/recorded-run/README.md) · [Terminal guide](docs/TUI.md)

## Live investigation

Use the qualified Gemini 3.5 Flash-Lite model (`gemini-3.5-flash-lite`) through OpenMinion 0.1.26. Configure an eligible project key privately. Availability and free-tier quota vary. Review the hosted disclosure and approve it only for data you can share, then confirm the intent when prompted. The booking and Team Access Management cases supply drafts. You can also request hosted drafting or enter the expectation manually in the TUI.

```bash
cd "$repo"
read -r -s -p 'Gemini API key: ' GEMINI_API_KEY; printf '\n'
export GEMINI_API_KEY
"$app" author examples/booking.json --profile examples/gemini.json --max-provider-requests 8
"$app" author examples/team-permissions/case.json --provider gemini --max-provider-requests 8
unset GEMINI_API_KEY
```

The profile and `--provider gemini` are two ways to select Gemini explicitly. For your own reviewed pair, copy the [case JSON](examples/team-permissions/case.json) and set its local build roots and entry files. Relative roots resolve from the current working directory. Review the draft against your own intended behavior. [Gemini profile](examples/gemini.json) · [Fixture conventions](docs/FIXTURES.md)

## Team Access Management example

![Finance opens Team permissions and presses Escape. Candidate focus goes to Engineering, reference focus goes to Finance, and one detached test certifies the contrast.](docs/assets/workflow.svg)

Engineering, Finance and Support each have a **Manage access** button. OpenMinion used the **Finance** group to select the intended button. Enter opened **Team permissions**, and the opening observation bound the dialog to the Finance heading. Escape closed it in both builds. Candidate focus settled on Engineering, while reference focus returned to Finance.

This manually authored live scenario sits outside the frozen evaluation corpus. Its saved run recorded **six HTTP 200 responses**, **two `describe_controls` returns**, **one `try_path` return**, **19,946 reported input tokens** and **385 reported output tokens**. The unchanged generated test failed the candidate three times and passed the reference three times. Three other attempts with this case ID ended inconclusive after HTTP 503. The example includes both original static builds, verified against the recorded hashes, and a path-adjusted case file. [Runnable example](examples/team-permissions/README.md) · [Evidence](evidence/phase-16/team-permissions.md) · [Editable Excalidraw scene](docs/assets/workflow.excalidraw)

## Generated regression test

The renderer embeds semantic identities and a validated keyboard plan in an ordinary Playwright pytest file. This explanatory abridgment shows the booking test's target, dialog, keys and final assertion. The full implementation checks identity, lifecycle, visible focus, browser faults and settled focus before that assertion. [Complete generated test](evidence/phase-8/step-8.2-test_focus.py.txt)

```python
# Abridged from the booking regression.
TRIGGER = ("button", "Edit", ("row_header", "Delta"))
DIALOG = "Edit booking"
ACTIVATE, DISMISS = "Enter", "Space"
# The full test tabs to TRIGGER, opens DIALOG and presses Space on Cancel.
expected, actual = interaction.exercise()
if actual != expected:
    raise FocusReturnMismatch(expected, actual)
```

| Detached build | Certified outcome |
| --- | --- |
| Buggy candidate | Exit **1**, designated final focus assertion, three trials |
| Correct reference | Exit **0**, pass, three trials |

Use `"$app" fixtures --set dev --port 8765` in terminal A and copy both printed entry URLs. In terminal B, export the booking test into a fresh directory and approve its digest and destination. Use the same shell variables and replace each URL with its corresponding printed value.

```bash
judge_dir=$(mktemp -d)
cd "$judge_dir"
"$app" export recorded-run --to "$judge_dir/test_focus.py"
sha256sum test_focus.py
printf '[pytest]\n' > pytest.ini
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
read -r -p 'Candidate entry URL: ' candidate_url
read -r -p 'Reference entry URL: ' reference_url
for entry_url in "$candidate_url" "$reference_url"; do
    FOCUSWITNESS_BASE_URL="$entry_url" "$FOCUSWITNESS_EXPORT_PYTHON" \
        -I -m pytest --noconftest -c pytest.ini --tb=short -q test_focus.py
    printf 'pytest exit %s\n' "$?"
done
sha256sum test_focus.py
```

The hashes must match. The detached environment contains Playwright, pytest and their locked dependencies. It has neither FocusWitness nor OpenMinion. [Full detached instructions](docs/JUDGE_SETUP.md#run-the-unchanged-standalone-test-yourself)

## Verdicts and evidence

| Verdict | Meaning |
| --- | --- |
| `WITNESSED` | Candidate focus fails, reference passes, and detached certification reproduces both on identical test bytes. |
| `OBSERVED_MISMATCH` | Candidate-only focus mismatch reproduced independently. Any eligible export is provisional. |
| `NO_MISMATCH` | Candidate meets the confirmed contract and any supplied reference also passes. |
| `NEEDS_CLARIFICATION` | Target or expected behavior needs human clarification. |
| `INCONCLUSIVE` | A guard, budget, provider, comparison or certification problem prevents a verdict. |

HTTP 503 leaves the complaint unresolved. A successful paired bundle includes these files.

```text
case.json, intent.json             complaint and confirmed behavior
observations.jsonl, events.jsonl   browser observations and run history
plan.json, builds/                 semantic plan and snapshot manifests
traces/, verification.json         independent candidate/reference checks
checks/, generated/test_focus.py   detached receipts and the test
result.json, manifest.json          disposition and integrity seal
```

The seal checks the bundle's inventory, payload hashes and internal consistency. External provenance and behavior outside the recorded contract require separate evidence. [Evidence design](docs/ARCHITECTURE.md#independent-replay-certification-and-publication)

## Evaluation

The original evaluation recorded **10 correct dispositions out of 24**. The reliability follow-up recorded **20 out of 24** with **24 valid evidence seals** and **zero false witnesses across 12 negative attempts**.

| Follow-up arm | Correct dispositions | Provider requests |
| --- | ---: | ---: |
| A · deterministic, original layout | 6/6 | 0 |
| A · deterministic, reordered layout | 6/6 | 0 |
| B · one-shot model | 4/6 | 6 |
| C · interactive model | 4/6 | 28 |

The deterministic baseline performed best on this contract. It constructs a bounded plan from confirmed fields. The interactive arm can observe the candidate and explore a grounding path within the human-reviewed workflow. Of **34** follow-up requests, **31** returned HTTP 200 and **3** returned HTTP 503. The corpus was small and solo-authored, the recovery cohort had previously been exposed, and provider availability affected outcomes. The Team Access Management run is outside these totals. [Scoring, failures and frozen records](docs/EVALUATION.md)

## SDK engineering findings

| Observation | Mitigation and possible improvement |
| --- | --- |
| Canonical serialization in the tested compatible path omitted the synthetic signature marker. | The native adapter keeps signed function parts out of band. A provider-metadata extension could preserve required fields without weakening canonical validation. [Signature probe](evidence/phase-13/gemini-signature.json) |
| A tool body completed before malformed terminal JSON failed. In a genuine probe, an inline schema produced a typed but incorrect ID. | Persist tool receipts first and check current IDs and exact identity separately. Expose parsing and grounding outcomes as separate diagnostics. [SDK findings](WHAT_WE_LEARNED.md) |
| Compaction dropped trailing markers at 1,400 and 2,400 characters in controlled tests. | Short cursor pages keep semantic labels intact. Explicit truncation status and structured paging would help consumers locate missing observations. [Compaction and session matrix](evidence/phase-13/sdk-matrix.json) |
| Same-thread continuation retained its marker. A fresh session and data root isolated it. Interactive Arm C used 28 requests versus 6 for B, with equal disposition scores. | Scope registry, state and cleanup to the run. Compare provider availability and request cost separately from decision quality on a new cohort. [SDK isolation](BUILDING_BLOCKS_TESTED.md) · [Reliability accounting](evidence/phase-12/reliability-v2/operations.json) |

These are versioned integration findings. [Probe methods and upstream status](evidence/phase-13/README.md#upstream-triage)

## Security and privacy

Use reviewed static builds and approve any provider disclosure. Confirmed expectations are immutable. The agent sees candidate-only semantic observations, and the verifier accesses the reference independently. Browser workers use sandboxed Chromium, restricted keyboard operations, loopback serving and CSP. The host validates proposals and stores sealed evidence locally. Keep credentials in private environment variables and approve publication separately. Provider errors are recorded as operational failures. See the supported trust model and out-of-scope cases in [SECURITY.md](SECURITY.md).

## Testing and reproducibility

Phase 16 reported **729 passes**, **16 live tests deselected**, and **zero failures, errors or skips**. The qualified workflow checks clean editable and wheel installs, outside-checkout execution, the separate export interpreter, sandboxed Chromium and row reordering. The hosted job ran on Ubuntu 24.04. [Exact SHA, hosted result and distribution evidence](evidence/phase-16/step-16.2.md)

```bash
cd "$repo"
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 "$release/editable/bin/python" -m pytest -q \
    --strict-markers -m 'not live_model'
```

## Repository structure

```text
FocusWitness/
├── src/focuswitness/
│   ├── cli.py, intent.py, tui/               intake and operator workspace
│   ├── sdk.py, gemini.py, investigate.py    OpenMinion and proposal workflow
│   ├── tools.py, browser.py, replay.py      constrained input and fresh replay
│   └── verdict.py, export.py, testcheck.py, evidence.py
│                                           classification, certification, sealing
├── tests/, fixtures/, cases/               checks, static builds and frozen inputs
├── examples/, probes/, evidence/           reproduction, SDK probes and receipts
├── docs/, scripts/, .github/                guides, verification and CI
├── BUILDING_BLOCKS_TESTED.md, WHAT_WE_LEARNED.md
├── SECURITY.md, STATUS.md, RELEASE.md
└── pyproject.toml, README.md
```

## Limitations and roadmap

FocusWitness covers same-document modal focus restoration in reviewed local static builds, with a human-confirmed expectation and supported semantic anchors such as a named group or row header. Qualification is for sandboxed Chromium on the stated Linux target. Comprehensive audits, arbitrary sites, authenticated sessions, general browser automation, code modification and automatic fixes are outside scope. Future evaluation could repeat the comparison on new, independently authored cases and report provider availability separately.

## Documentation and contribution

| Reader | Starting point |
| --- | --- |
| Judges | [Setup](docs/JUDGE_SETUP.md) · [Demo storyboard](docs/DEMO.md) · [Release](RELEASE.md) |
| Operators | [Terminal guide](docs/TUI.md) · [Security](SECURITY.md) · [Status](STATUS.md) |
| Contributors | [Architecture](docs/ARCHITECTURE.md) · [Fixtures](docs/FIXTURES.md) · [Contributor instructions](AGENTS.md) |
| SDK maintainers | [Building blocks](BUILDING_BLOCKS_TESTED.md) · [Engineering findings](WHAT_WE_LEARNED.md) |
| Evaluation reviewers | [Protocol and results](docs/EVALUATION.md) · [Archived evaluations](evidence/phase-12/README.md) |
| Historical records | [Planning index](docs/planning/README.md) · [Decisions](docs/DECISIONS.md) · [Progress](PROGRESS.md) |

Keep new examples separate from the frozen corpus, add fixture truth and checks for behavior changes, and label offline, synthetic and live evidence explicitly. [Documentation index](docs/README.md)

## Author and license

[Saurabh Prajapat](https://github.com/saurabhduhariya) built FocusWitness for Cortensor Hackathon #5. [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY.md)
