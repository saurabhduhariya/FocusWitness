# Delivery, risk and execution protocol

[Master index](../IMPLEMENTATION_PLAN.md) · [Phase work orders](PHASES_00_05.md) · [Validation](VALIDATION.md)

## 23. Solo schedule and checkpoints

As of December 12 at 06:39 UTC, plan against **December 17 at 18:00 UTC / 23:30 IST** for both submissions. Confirm the exact platform minute in 0.1. Reserve December 18 for permitted corrections and inaccessible submissions. Do not budget feature work against the secondary index's last minute. [Organizer dates](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5) · [Indexed cutoff](https://imd-explorer.up.railway.app/jobs/906d86a8-683e-435f-a4d7-8f255bd7ce51?batch=dsi-e04-open-snapshot&items=all)

The independent report budgeted roughly 30–42 focused hours, with a start on December 11. From an empty repository the requested containment, independent pytest execution, negative controls and three-arm benchmark cost more. **46 focused P0 hours** is a lean solo engineering estimate assuming an experienced Python/Playwright builder and a usable provider on day one. This includes writing tests, inspection and ordinary integration fixes. Reserve **another 4 focused hours** for unexpected failures; plan ~50 available focused hours over six dates, separate from downloads, CI and unattended benchmark wall time. This is demanding. At six focused hours/day only ~36 hours fit by the internal target. Do not represent the complete plan as achievable at that capacity. Confirm availability in 0.2. Without early reusable working components the realistic outcome at 36 hours may be a functioning tool with an incomplete competition entry.

| Phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Focused hours if all selected |1|5|2|2.5|4.5|2.5|3|3|3.5|2.5|2|3|3|5.5|13|2.5|2|2.5|

Critical path 0→1→2→3→4→5→6→7→8→9→10→11→12→13.1→15→16→17 = **46 h** exclusive of platform delays. P1 = **8 h** (upstream 4, analogue/ecosystem 4). P2 = **9 h capped stretch allocation**. Full allocated roadmap = **63 h** before contingency. Phase 14.2 is a menu within that allocation; implementing every stretch candidate would exceed it. Budget 1 h within preflight for dependency/model diagnosis, 1 h in browser/replay for identity/timing and 1 h in export/CI for parity/clean-install debugging, then use the separate 4 h reserve only against actual blockers. Timebox upstream work independently. Avoid concurrent mutation of shared environments, fixtures or a running benchmark.

| Date (IST workday) | P0 focused hours | Work and measurable checkpoints | Wall-clock allowance / stop rule |
|---|---:|---|---|
| Sat Dec 12 | 8 | 0–2. First genuine SDK selection by cumulative 4.5 h; paired browser proof and hard gate at 6 h; schemas/state by 8 h. | Begin browser downloads and confirm Groq access during requirements review. Allow ~1 h additional reserve for supported-host switch. No broader integration on failed A/B. |
| Sun Dec 13 | 9.5 | 3–5. Freeze corpus by 10.5 cumulative h; verified browser/worker + constrained SDK dispatch by 17.5 h. | Run independent fixture checks while reviewing watched output; freeze inputs before prompt work. |
| Mon Dec 14 | 9.5 | 6–8. Report-to-classification on clean/ambiguous cases and independent positive replay eligibility by 23.5 h; first full paired WITNESSED and detached test by 27 h. | Record first successful raw genuine inference immediately. If file does not distinguish by evening, drop all optional work. |
| Tue Dec 15 | 7.5 | 9–11. CLI handoff and complete functional MVP by 31.5 h; adverse/containment gates by 34.5 h. Core feature freeze target 18:00 UTC. | ~1 h additional reserve. No new feature after freeze; only planned evaluation, packaging, documentation, correctness fixes. |
| Wed Dec 16 | 7 | 12, 13.1, 15. Start benchmark early; benchmark and SDK notes by 39 h, clean-install candidate and CI by 41.5 h. | Reserve 3–4 h elapsed for scored runs and 30–90 min for cold install/CI. Review synthetic evidence and draft docs/video script while machines run. Carry over results if slow, prioritize P0. |
| Thu Dec 17 | 4.5 | 16–17. Documentation complete at 43.5 h, public release and first full demo by 45 h, dual submission by 46 h. | Reserve 2 more focused hours for re-recording, uploads or form issues. Submit as soon as ready before 18:00 UTC. |
| Fri Dec 18 | reserve only | Check public links, entrant status and organizer instructions. | Use contingency to finish essential verification or submission before actual cutoff if internal target slips. No external response/merge requirements on critical path. |

Earliest **functional product** is the Phase 8 vertical slice; complete user-facing MVP with approved export is Phase 10. Earliest technically **competitive package** is after 13.1 and 15–16 with actual baseline results, SDK findings and clean installation. Earliest **submission-ready** point is 17.1 with public demo and release; a submitted entry requires 17.2. No checkpoint means a prize is likely. Parallelizable wall time includes Groq access confirmation vs bootstrap, browser probes vs reading rule pages, scoring vs note drafting, CI vs recording rehearsal and video upload vs checking form fields. The solo engineer still owns each gate.

## 24. Priorities and scope reduction

Smallest complete submission: one English keyboard-focus relation (opener plus an explicitly confirmed exception where applicable), Chromium, static local builds, one proved model, two genuine bounded tools, one human-approved reusable test, positive/clean/ambiguous/unreachable controls, honest comparative data, engineering notes, reproducible public release and genuine demo. All P0 step IDs are mandatory for the specified release. Drop 13.2, 14.1 and 14.2 by default this week. Late feature additions require a new tested candidate.

| Optional work, ranked by expected value per hour | Effort | Prerequisite / implementation / measurable gate | Risk and removal |
|---|---:|---|---|
| Historical bug analogue | 1.5 h of 14.1 | Use original synthetic multi-trigger page, cite Radix #2270, record observed before/after and run same standalone test. | Misattribution; remove isolated fixture/note. [Historical report](https://github.com/radix-ui/primitives/issues/2270) |
| Side-by-side focus traces or read-only timeline | 1–1.5 h | Final manifest schema; render event pairs from stored data with escaped labels, test against mismatched/absent stages. | Misalignment; remove presentation command. |
| Pinned ecosystem positive control | 2.5 h of 14.1 | Inspect GraphFakos or another authorized UI's license/build and native focus meaning; run supported keyboard contract unchanged and label any seeded mutation. | Shadow roots/programmatic selection may be incompatible; remove external adapter. [Viewer tests](https://github.com/openminion/graphfakos/blob/main/web/tests/viewer.spec.js) |
| Portal or Gemma4 comparative live trial | 2 h | Existing access/consent, same synthetic case, real tool loop and identical scoring. Report success/failure, latency and alias. | Capacity/credential delays; omit second profile. |
| Additional focus contract | 2–4 h each | Confirm user need, separate intent enum/ADR, two positive/negative fixtures, deterministic oracle and detached parity. | Broader oracle invalidates claims; keep separate case family/flag. |
| Reusable tools packaging | 2–3 h | Second consumer that can use same bounded schema; package only existing tools with versioned contract; test in clean consumer env. | Extra distribution cost; keep tools app-local. |
| Minimal web UI | 3–6 h | All P0 done, genuine demo would materially benefit. Read-only local run inspection first, escape content, no new agent/approval endpoint; compare rendered result to inspect JSON. | Security/schedule overhead; delete optional viewer. |

If projected overrun: (1) drop UI, Portal, second browser/model, plugin, upstream fix and external fixtures; (2) use plain argparse text, JSON traces and the already required registry/docs, omit screenshots and optional comparative ablations beyond one meaningful SDK contrast; (3) predeclare one repetition instead of three for B and C if compute is the bottleneck (preserve all six cases, baseline A and export verification repeats); (4) consolidate fixture generation/CI onto one OS and share the tested keyboard helpers; (5) use approved time reserve for essential fixes and submission. Fewer model trials reduce machine time more than engineering time. If the feasibility gate, core evidence, controls or dual submission still cannot fit, report unmet requirements and NO-GO for a complete entry. Never recover schedule by fabricating a live run, relaxing the assertion, hiding errors, changing oracle labels or removing a fair baseline.

## 25. Risk and contingency register

L/I = prospective likelihood/impact, H/M/L. “Blocks” refers to a truthful complete submission if the failure persists. Assign owner = solo developer except platform/account decisions = entrant.

| ID | Risk | L/I | Earliest detection | Prevention | Mitigation → fallback | Steps | Blocks |
|---|---|---|---|---|---|---|---|
| R01 | No real SDK install | M/H | wheel/venv preflight | Python 3.11, verified wheel hash | clean supported OS → stop at gate | 1.1 | yes |
| R02 | Docs and wheel disagree | M/H | signature and schema probe | pin tag + inspect installed source | use verified public API → strict host validation for decoding only | 1.1,5.1,13.1 | if live loop fails |
| R03 | Provider incompatible | H/H | native tool attempt | quick small synthetic trial | check the Groq adapter and scoped request → stop if the selected model fails | 1.2,5.2 | yes |
| R04 | Unreliable tool selection | H/H | reorder/wording A cases | fresh tokens, compact observed context | improve schema on dev, change model → fail gate | 1.2,6.2 | yes |
| R05 | Invalid structured output | H/M | schema/extra-field errors | inline minimal versioned shape | bounded whole-JSON parsing and one retry → inconclusive | 2.1,6.2 | if pervasive |
| R06 | Model misses context or consumes the turn budget | H/H | missing later-page subject | short paged outputs and measured token budget | trim payload and verify Groq usage within the approved limits | 1.2,13.1 | if no compatible model |
| R07 | Chromium cannot start | M/H | browser startup/B | supported host, matched binary and sandbox | install OS libs/switch host → block | 1.1,1.3 | yes |
| R08 | Browser dependency conflict | M/H | pip check/CI cold install | exact locks and matching revision | separate export env and repair lock → single supported OS | 1.1,15.1 | yes |
| R09 | Wrong semantic target | M/H | repeated Edit/reorder/hidden case | exact context + unique resolve | fail closed, clarify → narrow supported roles | 4.2,7.1 | yes if false witness |
| R10 | Ambiguous complaint | H/M | draft and duplicate rows | human confirmation, immutable subject | one targeted question → terminal clarification | 6.1,6.2 | no if handled |
| R11 | Flaky focus timing | M/H | repeated clean contexts disagree | fixed stage/settle windows, no arbitrary sleeps | capture time series → unstable/inconclusive | 4.3,7.1,8.2 | yes on showcase |
| R12 | Incorrect focus oracle | M/H | removed/remounted/alternative control | hand oracle and W3C exception | correct contract/version → reverify corpus | 3.1,7.1 | yes |
| R13 | False witness on unrelated failure | M/H | forced stuck dialog/crash | strict guard precedence, exact failure site | stop release, retain pre-fix failures → new version | 7.2,8.2,11.2 | yes |
| R14 | Generated test drifts from internal replay | M/H | detached trace disagreement | trusted shared semantics and paired trials | align compiler and interpreter → inconclusive | 8.1,8.2 | yes |
| R15 | Page labels steer model beyond scope | M/H | instruction-like label control | untrusted typed observations, bounded broker | reject request/terminate → reviewed static inputs only | 4.1,5.2,11.1 | yes on unauthorized effect |
| R16 | SDK defaults expose stock tools | M/H | effective provider/dispatch inventory | explicit tools, restrictive isolated profile | disable capability and retest → stop real run if still reachable | 1.2,5.2 | yes |
| R17 | Model latency consumes week | H/M | cold/warm A timings | wall cap, measure pilot | trim observations and verify latency → predeclare fewer reps | 1.2,12.2 | if demo unavailable |
| R18 | API cost/quota/access restrictions | M/H | credential/preflight test | project key, account quota and explicit synthetic data consent | pause hosted work until access and budget are confirmed | 1.1,14.2 | only if all unavailable |
| R19 | Agent ties/loses to rule baseline | M/M | paired held-out comparison | fair baseline and dev-only tuning | publish tradeoffs → narrow value claim | 12.1,12.2 | no |
| R20 | Competitors offer similar outputs | H/M | registry review | demonstrate specific portable artifact and controls | show measured use case → avoid novelty claim | 0.1,16.1 | no |
| R21 | Upstream acknowledgment delayed | H/L | unacknowledged report | no bonus dependency | publish verified notes → defer PR | 13.2 | no |
| R22 | Incomplete/incorrect submission | M/H | live form and signed-out checks | early target and two receipts | correct metadata/login before cutoff → mark blocked | 0.1,17.2 | yes |
| R23 | Insufficient solo hours | H/H | daily cumulative gates slip | 46 h core estimate and protected buffer | scope ladder → mark incomplete if core cannot fit | all | yes |
| R24 | Secrets or private content reach evidence/provider | M/H | sentinel and pre-release scan | allowlisted fields, synthetic examples, consent | stop, quarantine/redact and rotate any exposed key → regenerate public run | 5.2,9.1,15.2 | yes |
| R25 | Approval race or partial writes | M/H | crash/symlink/concurrent tests | pinned dirfd, no-clobber atomic publish | reconcile digest/receipt → fresh human approval | 9.2,11.2 | yes |
| R26 | Replaying an edited bundle executes untrusted bytes | M/H | modify Python and manifest together | trusted schema validation and local template regeneration, isolated pytest config | refuse bundle → replay reviewed case from clean tag | 8.2,10.2 | yes |
| R27 | Held-out leakage or cherry-picking | M/H | projection and ledger audit | freeze hashes, separate oracle process | label contaminated study, publish failures → new separate cohort | 3.2,12.2 | yes for scored claims |

## 26. Documentation deliverables

| File | Reader and purpose | Required contents and evidence | Completion test |
|---|---|---|---|
| README.md | Judge/developer, first run | report, actual result/video, SDK decision, setup, offline/live commands, hardware, artifact export, scope, results and failures; tagged example + CI | run every command from clean clone |
| BUILDING_BLOCKS_TESTED.md | SDK maintainer | tested public APIs and mode/version matrix, requirements, expected/actual, receipts, controls, failures/workaround | each row names reproducible input and artifact |
| WHAT_WE_LEARNED.md | Maintainer and judge | measured integration findings, alternative explanations, user effect, actionable change, issue/PR status | reproduce at least one contrast and check all citations |
| STATUS.md | Adopter | working/partial/unsupported, release, roadmap, known unresolved issues, date | matches CLI and issue status at tag |
| RELEASE.md | Release reviewer | version/date, changes, verified platforms, breaking contract changes, links to tests | corresponds to package version and tag |
| LICENSE, THIRD_PARTY.md | Redistributor | original MIT text, distinct SDK/license, transitive deps/license inventory, browser/model installation/terms, attribution for any borrowed code/data | check every distributed asset/dependency; no bundled unlicensed weights |
| SECURITY.md | Operator | reviewed build scope, provider data, default redactions, local storage, egress/sandbox limits, approval, vulnerability reporting | list enforced controls vs host prerequisites; check boundary tests |
| docs/ARCHITECTURE.md, DECISIONS.md | Contributor | dataflow, actual runtime/worker lifecycle, invariants, schemas, supported semantic subset, choices/deviations | diagrams match tagged imports/interfaces and release tests |
| docs/FIXTURES.md | Evaluator | origin/license of each fixture, input version, fault injection, ground truth and split, historical analogue status | reproduce truth scripts and check manifest hashes |
| docs/EVALUATION.md | Judge/researcher | protocol, frozen cases, arms, actual raw and summarized data, denominators, best baseline, cost, errors, threats to validity | regenerate summary from raw trial inventory |
| docs/REQUIREMENTS.md, ACCEPTANCE_CRITERIA.md, TEST_MATRIX.md, RISK_REGISTER.md, PROGRESS.md | Implementer | IDs, tests, current evidence, scope/budget changes and gate decisions | no P0 completion lacking evidence |
| docs/DEMO.md | Judge/presenter | timestamps, live vs replay labels, public URLs, easy reproduction | video works logged out and fits time |
| PROJECTS.yml | Registry maintainer | name focuswitness, category apps, real owner, collaborators if any, status, creation date, version, tags in actual registry shape | current target template and README agree |
| Contributor instructions in README | Future contributor | install/test matrices, how to add fixture and oracle, evidence/privacy policy | a new case runs without editing product-specific branches |

## 27. Judge card, demo and submission

The following commands are the acceptance target for the implementation. Run from tagged project root. Initial package/browser installation and live Groq requests need network; documented OS package installation may require administrator help. On an approved Ubuntu 24.04 x86-64 host install Git and CPython 3.11 with venv support if absent; Phase 15 must publish the exact successfully tested acquisition method for that image, including interpreter patch version. A judge with another OS can use this supported OS environment. No assumption that host Python has any pip packages. Keep SDK/profile and standalone environments separate.

**1. Installation**

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m playwright install --with-deps chromium
python3.11 -m venv .venv-export
.venv-export/bin/python -m pip install --require-hashes -r requirements-export.lock
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
focuswitness doctor
```

For a Linux judge without Python 3.11, Step 15.1 must also exercise a user-local bootstrap. One supported acquisition path is a versioned official uv standalone binary with its published checksum, used only to obtain CPython: run `uv python install 3.11`, then `uv python find 3.11` and use the printed absolute interpreter for both venv commands. Pin the tested uv and 3.11 patch releases in the tag instructions. CI can provision the matching CPython with a revision-pinned setup-python action instead. No uv runtime dependency. Build the export lock using the same pinned Playwright and pytest versions as the app; verify both select the identical browser revision from the installed cache. [Python installation guide](https://docs.astral.sh/uv/guides/install-python/) · [Browser revision requirements](https://playwright.dev/python/docs/browsers)

**2. Offline deterministic verification**

```bash
python -m pytest -q --strict-markers -m 'not live_model' --junitxml=/tmp/focuswitness-offline.xml
focuswitness inspect examples/recorded-run
focuswitness verify examples/recorded-run --fresh-browser
focuswitness check-export examples/recorded-run --shuffle-rows
```

All three app commands distinguish stored observations, new browser replay, and actual detached pytest executions. Replacing candidate handler with reference handler should yield NO_MISMATCH on a new comparison; recreating the wrong-return callback should restore the differential. A missing opener produces an explicit missing-target stage. Swapping buggy and good roots cannot certify the original direction.

**3. Plain detached execution**

Start `focuswitness fixtures --set dev --port 8765` in terminal A. The command must bind the candidate to 127.0.0.1:8765 and, for this fixed-port judge example, reference to 127.0.0.1:8766, or fail visibly if either port is unavailable. Host-selected random ports remain default. In terminal B, from project root, copy the tagged generated file to an empty external directory. Run the same file twice. In the detached venv `python -m pip show openminion` must report no installed distribution.

```bash
judge_dir=$(mktemp -d)
cp examples/recorded-run/generated/test_focus.py "$judge_dir/test_focus.py"
FOCUSWITNESS_BASE_URL=http://127.0.0.1:8765/index.html PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv-export/bin/python -m pytest --noconftest -q "$judge_dir/test_focus.py"
FOCUSWITNESS_BASE_URL=http://127.0.0.1:8766/index.html PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv-export/bin/python -m pytest --noconftest -q "$judge_dir/test_focus.py"
```

First command should return 1 with the designated final focus mismatch; second should return 0. Inspect both separately. The paired checker additionally authenticates the failure location against trusted local template bytes and verifies stage traces. Reordering uses the fixture server flag, never changing the test file. Record the actual observed values in release docs.

**4. Fresh model-backed generation**

Use `examples/groq.json` with the served model `openai/gpt-oss-120b`. Load the project key as `GROQ_API_KEY` in the live command's environment, following the [manual checklist](../MANUAL_SETUP.md). Confirm project permission, quota and permitted synthetic data. Record the tested model ID, SDK/profile version, request latency and any provider revision in the release card. [Groq quickstart](https://console.groq.com/docs/quickstart) · [OpenMinion setup](https://github.com/openminion/openminion/blob/v0.1.26/docs/getting-started.md)

```bash
openminion setup --list-providers --json
focuswitness doctor --profile examples/groq.json --live
focuswitness author examples/booking.json --profile examples/groq.json
```

Confirm the intended subject and dismissal in the CLI. Check new run/session ID, actual completed tool calls, candidate/reference events and regenerated file; choose a new destination before approving export. Rename/reorder a development booking and rerun a paraphrase for a genuinely fresh demonstration.

**5. Full benchmark**

```bash
focuswitness evaluate --manifest cases/heldout/manifest.json --profile examples/groq.json --repetitions 3 --seed 17 --out evidence/evaluation/judge
focuswitness evaluate --summarize evidence/evaluation/judge
```

Use a new output directory for each series and preserve the originally published results. CI does not need a model key to verify a tagged export.

### Video storyboard (target 4:10, official range 1–5 minutes)

| Time | What the viewer sees | Evidence to display |
|---|---|---|
| 0:00–0:25 | Same-looking pages, focus outline on Delta/Edit. Enter then Escape; Alpha gets focus on the candidate. | Visible row name and real physical key sequence |
| 0:25–0:50 | Paste the clerk's complaint; correct/confirm named subject, dismissal and invoker relation. | Frozen intent and run ID |
| 0:50–1:40 | Launch real OpenMinion; display actual provider and tool-body records, two same-name controls and the choice attached to observed context. Try prefix, reveal dialog control, revise on actual evidence. | Separate request/start/return receipts, redacted time and served model ID |
| 1:40–2:15 | Independent replay opens and closes the intended dialog in both clean contexts. Compare actual final identities. | Candidate/reference stage rows |
| 2:15–2:55 | Open human-readable file, approve reviewed path/hash; run unchanged file. Show exact focus assertion red on candidate and green on control; shuffle row order. | Actual pytest summaries, file hash, approved receipt |
| 2:55–3:20 | Ambiguous row or unreachable dialog produces clarification/inconclusive. | Specific question or failed guard; no witness |
| 3:20–3:55 | Show measured A/B/C per-case counts, one failure, cost and one SDK comparison with its version. | Raw trial row and probe command |
| 3:55–4:10 | Show release tag, judge install/offline and live commands and public URLs. | README and short verification result |

Record a genuine whole run early, then edit for elapsed time with explicit “previously recorded genuine inference” label where used. Keep offline demonstration labelled “fresh deterministic replay”; a model outage can use recorded genuine inference and a new paired test run. Never substitute fixture scripts or fake transport for real agent footage. If no successful genuine run exists, stop the submission-ready claim. Confirm audio, readable terminal size, public permissions and duration.

Final publication procedure in 17.2. In registry metadata use authentic owner and collaborator values only. Link working example, versioned source, demo, learning/testing notes, appropriate disclosures and actual upstream status in both listings. Maintain a separate receipt for the application submission PR and any upstream fix PR.

## 28. Final project acceptance checklist

Attach evidence path + version + actual check result to each item. Every unchecked P0 item means the release is incomplete.

- [ ] **Functional.** Natural-language input with authorized candidate and optional reference; actual provider consent. User edits expectation, confirms subject and approved exceptions. Immutable bytes/digest survive all stages.
- [ ] **Grounding.** Real SDK model sees only candidate observations, picks correct duplicate Edit identity across names/order and takes an action conditioned on observed state. At least one live unseen paraphrase and one clear abstention.
- [ ] **Interaction.** Real page keyboard presses, bounded tab-cycle guard, unique semantic target, reached focused opener, focus inside the correct visible open dialog, observed dismissal/close. No forced focus in author/verifier.
- [ ] **Verdicts.** All five dispositions demonstrable; absent reference provisional; broken reference inconclusive; intended removal/alternative correct. Missing, ambiguous, stale, hidden, crashed, timed out or unopened paths produce zero false witnesses.
- [ ] **Test artifact.** Ordinary pytest file preserves confirmed oracle, no SDK/key required, safe literals, exact semantic locators. Same bytes fail at designated focus check three times and pass reference three times. Reordering preserves result. Swapping/breaking controls invalidates claim.
- [ ] **Audit/export.** Inspect observations, actual tool receipts, proposed plan, both replay traces, test checks, model identity, reason and hashes; distinguish recorded inference from fresh browser. Human reviews digest/path; deny, duplicate, cancellation and partial-write tests pass.
- [ ] **SDK.** Published wheel/hash, monitored genuine provider and declared scopes; output/approval/error/timeout/session/cleanup probes linked to measured evidence. No runtime success inferred from a requested tool.
- [ ] **Security.** Agent has no reachable generic shell, JS, filesystem/network or persistent write capability. Unauthorized navigation blocked; private data excluded; CSP, trusted static input assumption, host isolation and limitations documented. Tampered bundle never executed.
- [ ] **Reproducibility.** Both environments installed from clean supported image; locks, Chromium revision, profiles, exact model/OS/hardware, first-download and no-key paths documented. CI green on release SHA; shared helper parity verified.
- [ ] **Evaluation.** Frozen dev/held-out split, independent hand truth, fair A/B/C, declared trial counts, equal author constraints, all failures/denominators, reproducible raw scores, honest limitations and measured costs. No unsupported advantage claim.
- [ ] **Public package.** Required notes, README, STATUS/RELEASE, MIT and dependency notices, metadata, security scope and actual four-minute video verified from logged-out session; no complete-accessibility claims.
- [ ] **Submission.** Participant checks event instructions, current destination and cutoff. Authorized app PR and BUIDL both submitted on time and confirmed with accessible URLs and timestamps.

## 29. Persistent progress and checkpoints

Create PROGRESS.md in 0.2. Use the seed rows below; expand **each** row with columns `acceptance`, `test refs`, `evidence refs`, `blockers`, `actual completion notes`, `actual hours`, `commit`, `verified_at`. Initially use a local link to the corresponding step's success criteria and tests, empty evidence, “pending execution” notes. Record specific assertions/commands/outcomes as work proceeds. Store approved plan at repository root; docs/REQUIREMENTS.md, ARCHITECTURE.md, DECISIONS.md, ACCEPTANCE_CRITERIA.md, TEST_MATRIX.md and RISK_REGISTER.md track actual decisions and evidence without silently rewriting the baseline.

| Step | Work | Priority | Hours | Dependencies | Initial status |
|---|---|---|---:|---|---|
| 0.1 | Reconcile participation and clock | P0 | 0.5 | Plan approval and public sources in the index. | NOT_STARTED |
| 0.2 | Freeze the supported behavior and capacity | P0 | 0.5 | 0.1, architecture, contracts and traceability tables. | NOT_STARTED |
| 1.1 | Install and isolate pinned runtime | P0 | 1.5 | 0.2 and a supported Linux host with CPython 3.11, git, browser libraries and model disk/RAM. | NOT_STARTED |
| 1.2 | Experiment A — ground two identical controls | P0 | 2 | 1.1; actual SDK/model profile and Chromium. | NOT_STARTED |
| 1.3 | Experiment B — independently witness the focus change | P0 | 1.5 | 1.1; runs after A in this work order, independent of model behavior. | NOT_STARTED |
| 2.1 | Define versioned inputs and result records | P0 | 1.25 | 1.3, CONTRACTS.md. | NOT_STARTED |
| 2.2 | Create run controller and event boundary | P0 | 0.75 | 2.1. | NOT_STARTED |
| 3.1 | Author fixture family and independent oracle | P0 | 1.5 | 2.2, 1.3. | NOT_STARTED |
| 3.2 | Seal development and blind sets | P0 | 1 | 3.1. | NOT_STARTED |
| 4.1 | Constrain asset serving and browser lifetime | P0 | 1.5 | 3.2. | NOT_STARTED |
| 4.2 | Observe accessible identities and focus | P0 | 1.5 | 4.1. | NOT_STARTED |
| 4.3 | Execute bounded keyboard paths | P0 | 1.5 | 4.2. | NOT_STARTED |
| 5.1 | Register typed observation and prefix tools | P0 | 1.25 | 4.3, 1.2. | NOT_STARTED |
| 5.2 | Prove exposure, approval and live execution | P0 | 1.25 | 5.1 and enabled real profile. | NOT_STARTED |
| 6.1 | Extract, edit and freeze a human contract | P0 | 1 | 5.2, ExpectedBehavior schema. | NOT_STARTED |
| 6.2 | Run grounded proposal and bounded revision | P0 | 2 | 6.1, both tools working. | NOT_STARTED |
| 7.1 | Compile and execute a guarded path per build | P0 | 1.75 | 6.2, keyboard engine and contracts. | NOT_STARTED |
| 7.2 | Classify all candidate/reference combinations | P0 | 1.25 | 7.1. | NOT_STARTED |
| 8.1 | Render semantic Python tests from fixed templates | P0 | 1.5 | 7.2. | NOT_STARTED |
| 8.2 | Discriminate actual failures from red tests | P0 | 2 | 8.1. | NOT_STARTED |
| 9.1 | Finalize, redact and inspect durable runs | P0 | 1.25 | 8.2, 2.2. | NOT_STARTED |
| 9.2 | Publish precisely approved bytes without overwrite | P0 | 1.25 | 9.1. | NOT_STARTED |
| 10.1 | Wire live authoring and local diagnostics | P0 | 1 | 9.2. | NOT_STARTED |
| 10.2 | Expose offline and benchmark entry points | P0 | 1 | 10.1. | NOT_STARTED |
| 11.1 | Exercise untrusted inputs and data boundaries | P0 | 1.5 | 10.2. | NOT_STARTED |
| 11.2 | Test failure, recovery and repeated end-to-end behavior | P0 | 1.5 | 11.1. | NOT_STARTED |
| 12.1 | Build fair A/B/C drivers and immutable trial log | P0 | 1.5 | 11.2, 3.2. | NOT_STARTED |
| 12.2 | Run, audit and publish scores | P0 | 1.5 | 12.1, locked code/prompts and fixture hashes. | NOT_STARTED |
| 13.1 | Run focused SDK probes and contextualize findings | P0 | 1.5 | 12.2; reuse 1.2, 5.2, 6.2, 11.2 evidence. | NOT_STARTED |
| 13.2 | Investigate a genuine upstream contribution | P1 | 4 | 13.1 plus a reproducible new candidate and time outside P0. | NOT_STARTED |
| 14.1 | Document a real-world analogue or ecosystem control | P1 | 4 | P0 complete, 13.1, provenance and authorized fixture. | NOT_STARTED |
| 14.2 | Select one measured stretch improvement | P2 | 9 | 14.1 or documented deferral and all P0 gates. | NOT_STARTED |
| 15.1 | Build and reinstall in two clean environments | P0 | 1.5 | 13.1, 8.2, 10.2. | NOT_STARTED |
| 15.2 | Run CI and approve a release candidate | P0 | 1 | 15.1. | NOT_STARTED |
| 16.1 | Write operator and engineering documents | P0 | 1.25 | 15.2, all measured results. | NOT_STARTED |
| 16.2 | Finalize release identity and metadata | P0 | 0.75 | 16.1. | NOT_STARTED |
| 17.1 | Record and validate the four-minute demonstration | P0 | 1.5 | 16.2. | NOT_STARTED |
| 17.2 | Deliver community PR and DoraHacks BUIDL | P0 | 1 | 17.1, live event form, publication authorization. | NOT_STARTED |

Status lifecycle: NOT_STARTED → IN_PROGRESS → IMPLEMENTED → VERIFIED → COMPLETED. BLOCKED captures cause, evidence, owner and next permitted corrective action at any active stage. DEFERRED is for approved scope reductions/optional steps, with reason and effect on acceptance. Reopen a step with date and cause if a shared change invalidates evidence. IMPLEMENTED only means files exist. VERIFIED requires actual passing checks; COMPLETED additionally requires artifacts, tracker update, review and phase dependencies satisfied. Fields such as duration or token count unavailable from the provider are explicitly null.

After each step append timestamp, command, exit code, test mode, counts, artifacts/digests, actual hours and deviation; attach the acceptance rows. At each phase run its gate, update risk/traceability and write a short completion report. Commit coherent verified slices, e.g. scope + feasibility proof; contracts + fixtures; worker + tools; grounded author + replay; detached verification; evidence/export + CLI; hardening; frozen benchmark data; measured SDK notes; packaging/CI; docs/release. Commit corpus freeze independently before prompt tuning. Never include private run logs, tokens or entire SDK state. Capture actual SHA when created, never invent or rewrite history for appearance.

## 30. Execution protocol for the coding agent

1. Read this complete indexed plan and the primary independent report before editing the repository.
2. Understand the frozen expectation, trust diagram, explicit data owners, action semantics, verdict table and release checklist.
3. Inspect existing files, worktree, branch and applicable repository instructions. Preserve unrelated user work.
4. Observe the phase graph, including the separate optional branch and hard Phase 1 gate.
5. Execute only the assigned phase/step under the user's implementation authorization. Planning approval and external posting are distinct decisions.
6. Never silently skip a required step. Record scope changes with their acceptance consequences.
7. Never invent SDK names, parameters, provider features, endpoints or evidence fields.
8. Inspect the installed release signature/source, tagged examples, source tests and actual effective runtime behavior before integration.
9. Preserve architecture/contracts and application authority over business state.
10. Use only approved dependencies. Record and justify any required change before relying on it.
11. Write acceptance tests before or alongside each change.
12. Execute the tests in their declared modes and on real browser/model where required.
13. Inspect return codes, assertion site, counts, observed effect and actual artifacts.
14. Never fabricate passing results or treat unavailable evidence as measured.
15. Never hide failure with canned responses, silent provider substitution or scripted model decisions.
16. Restrict mocks to named offline tests and explicitly label their evidence.
17. Record architectural/behavioral deviations with reason, source and impact.
18. Report concrete blockers, unknown assumptions and feasible diagnostic experiments.
19. Update PROGRESS.md after each step, including failed trials.
20. Update documentation, contracts and traceability when verified behavior changes.
21. Commit coherent verified changes at the defined checkpoints and record SHA.
22. Leave unrelated code/data alone and avoid uncontrolled external effects.
23. Keep P1/P2 off the critical path; begin differentiators only after essential gates.
24. Preserve immutable human-confirmed contracts and fresh consent for changes.
25. Keep AI exploration and deterministic verification separate, including exported-file checks.
26. Rerun the applicable regression policy after shared changes.
27. Stop at a failed critical gate and preserve the failure evidence.
28. Propose corrective action, perform authorized fixes within the current step, retest and record the new gate result before continuing.
29. Mark complete only when the measurable acceptance conditions, artifacts and tests all exist.
30. Deliver a phase completion report, with an explicit GO/NO-GO and the next allowed work.

### Required phase completion report template

| Field | Required entry |
|---|---|
| Phase and status | Phase ID/name, priority, start/end time, updated tracker state |
| Work coverage | Completed step IDs, incomplete/deferred IDs and reasons |
| Changes | Files created, files modified, dependencies/versions added, effects on package/CLI |
| Decisions | Architectural decisions, deviations, reason, approver if applicable |
| Verification | Tests implemented, commands **actually executed**, environment, mocks/browser/live/replay/detached modes, actual exit codes and results including failures/skips |
| Acceptance | Criteria satisfied with evidence, criteria unsatisfied, remaining bugs/blockers |
| Boundaries | Security considerations, data exposure review, known limitations |
| Evidence | Artifact paths, hashes, private/public status, actual Git commit IDs if created |
| Handoff | Actual effort, schedule effect, progress update, corrective actions, explicit GO/NO-GO for named next phase |

A terminal report with an unverified essential property remains NO-GO. The operator can review this plan and authorize Phase 0 independently of any application or publication action.
