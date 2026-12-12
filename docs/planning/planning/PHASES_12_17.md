# Work orders 12–17

[Master index](../IMPLEMENTATION_PLAN.md) · [Experiment protocols](VALIDATION.md) · [Delivery matrix](DELIVERY.md)

Detailed tables linked here are normative inputs to these steps. Commands describe interfaces to deliver. Publish externally only under the entrant's authorization.

## Phase 12 — Score the frozen comparison

**Priority** P0 · **Estimated effort** 3 focused hours · **Prerequisite phases** 11 and Phase 3 corpus freeze · **Critical path** yes

**Objective** Measure independent regression authoring quality, failures and cost.

**Starting conditions** A stable release candidate of the authoring workflow; blind labels still hidden from all authors.

### Implementation steps

#### Step 12.1 — Build fair A/B/C drivers and immutable trial log

**Priority and effort** P0, 1.5 h

**Objective** Expose all authors to identical cases and the same scorer.

**Prerequisites** 11.2, 3.2.

**Implementation instructions**

1. Implement baselines.py, benchmark.py and evaluate command. A uses normalized semantic matching, frozen synonyms, bounded deterministic navigation and newly revealed controls. B uses the same model through an SDK turn with explicit empty tool list and structured proposal from initial observation. C uses real browser tools; all arms receive same report, confirmed intent, initial snapshot and limits. Use groundable declarative future targets for B/A as specified in VALIDATION; apply identical independent grounding checks to C.
2. Preallocate attempt ledger before work, fork clean browser and fresh SDK session per trial, blind oracle to authors, interleave arms per seed. Record refusal/error/timeout, cost and execution receipts. Add mock-only smoke run marked mock and excluded from measurements.

**Expected behavior** One paired case can be scored without relying on model self-assessment.

**Edge cases and failure behavior** Missing auth records attempted arm failure, cap reached records incomplete schedule. Never substitute deterministic plans for B/C.

**Tests to implement** tests/integration/test_benchmark.py checks paired inputs, no answer leakage, same scorer, schedule, repeated attempt IDs and failure accounting.

**Success criteria** A, B and C each yield auditable attempt rows and a wrong-failure control is rejected identically.

**Verification commands or procedure** python -m pytest -q tests/integration/test_benchmark.py; run evaluate with dev manifest and one repetition before scoring.

**Expected artifacts** Baseline code, arm definitions, planned attempt ledger and smoke output.

**Failure and recovery** Repair unequal information or budgets before unblinding; version the protocol.

**Definition of done**

- [ ] A, B and C each yield auditable attempt rows and a wrong-failure control is rejected identically.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 12.1 in PROGRESS.md.

#### Step 12.2 — Run, audit and publish scores

**Priority and effort** P0, 1.5 h

**Objective** Measure the held-out outcomes and limits.

**Prerequisites** 12.1, locked code/prompts and fixture hashes.

**Implementation instructions**

1. Execute the exact evaluation commands in VALIDATION. Keep six cases, three reps for model arms, A once plus reorder. Save raw JSONL, hash manifests, per-case traces, startup vs warm times and failed attempts. Evaluate pair discrimination, target accuracy, abstentions and portable test under changed layout.
2. Aggregate per-case and per-arm with denominators using summarize; review at least one successful and every failed/inconclusive trial against independent oracle. Run context/paging and reference-removal sensitivity separately on dev data. Write docs/EVALUATION.md.

**Expected behavior** Report includes strongest cheap method, what new information the model used, and latency/call cost.

**Edge cases and failure behavior** If C ties or loses, disclose it, identify case-level reason without tuning the holdout. Smaller repetitions only by prospective declared budget reduction.

**Tests to implement** tests/unit/test_metrics.py verifies denominator handling including zero eligible cases, incomplete runs and repeated cases.

**Success criteria** Scheduled trial ledger reconciles to raw rows plus explicit unrun entries; headline ratios recomputable exactly.

**Verification commands or procedure** focuswitness evaluate --manifest cases/heldout/manifest.json --profile examples/groq.json --repetitions 3 --seed 17 --out evidence/evaluation/final; focuswitness evaluate --summarize evidence/evaluation/final; python -m pytest -q tests/unit/test_metrics.py

**Expected artifacts** Raw scores, case table, fairness declaration, machine/hardware, report.

**Failure and recovery** Retain original experiment if fixing product; issue separately versioned follow-up and label prior exposure.

**Definition of done**

- [ ] Scheduled trial ledger reconciles to raw rows plus explicit unrun entries; headline ratios recomputable exactly.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 12.2 in PROGRESS.md.

### Phase deliverables

Frozen evaluation outputs, paired metrics, fair baselines and raw attempts.

### Phase success criteria

Recomputed denominators equal attempt inventory and all failures visible. Zero false witnesses is a release target, comparative superiority is not a gate.

### Verification procedure

Re-run summarize and spot-recompute one positive and one negative row from actual check artifacts.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block competitiveness claims if data missing; cut second model/optional comparisons before controls. Record the decision and commit the verified slice.

## Phase 13 — Investigate OpenMinion building blocks

**Priority** P0 · **Estimated effort** 5.5 focused hours · **Prerequisite phases** 12; collect observations from 1 onward · **Critical path** yes for 13.1 only

**Objective** Turn actual behavior into reproducible engineering feedback.

**Starting conditions** Installed pin, synthetic inputs, matched controls and baseline evidence.

### Implementation steps

#### Step 13.1 — Run focused SDK probes and contextualize findings

**Priority and effort** P0, 1.5 h

**Objective** Explain what the SDK contributes and where it fails under measured conditions.

**Prerequisites** 12.2; reuse 1.2, 5.2, 6.2, 11.2 evidence.

**Implementation instructions**

1. Implement probes/sdk_matrix.py to run the experiment table in VALIDATION. Reuse stored controls and rerun only missing contrasts. Capture version/model, provider-side bounded metadata, effective tool inventory, compact response size, schema validation, cancellation/cleanup and session isolation. Distinguish fake transport, real provider and offline SDK policy.
2. Create BUILDING_BLOCKS_TESTED.md per-interface table and WHAT_WE_LEARNED.md finding cards. Link every statement about measured behavior to probe config, test, evidence path and counterexample/limitation. Include successes.

**Expected behavior** A reviewer can reproduce a specific tool-output/validation or policy observation from the tag.

**Edge cases and failure behavior** Missing token info stays null; an old issue or a provider-specific guess is a lead, not a finding.

**Tests to implement** tests/integration/test_sdk_probes.py verifies controls, data minimization and failure accounting; repeat at least one real controlled contrast.

**Success criteria** Each published claim cites installed version and reproducible evidence; at least one actionable improvement or verified integration guidance.

**Verification commands or procedure** python -m probes.sdk_matrix --profile examples/groq.json --out evidence/sdk/final; python -m pytest -q tests/integration/test_sdk_probes.py

**Expected artifacts** Probe matrix, actual measurements, both organizer notes.

**Failure and recovery** Reduce claim to supported scope and document unresolved mechanism. Do not block on a novel bug.

**Definition of done**

- [ ] Each published claim cites installed version and reproducible evidence; at least one actionable improvement or verified integration guidance.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 13.1 in PROGRESS.md.

#### Step 13.2 — Investigate a genuine upstream contribution

**Priority and effort** P1, 4 h

**Objective** Prepare a substantive upstream contribution only where warranted.

**Prerequisites** 13.1 plus a reproducible new candidate and time outside P0.

**Implementation instructions**

1. Follow current CONTRIBUTING.md, CODE_QUALITY.md and security policy. Search issue/PR title, symbol, error, version and commits. Compare clean .26 and exact dev SHA or .25 in isolated venv, minimal one-tool synthetic reproduction, healthy neighbor and expected effect. Rule out app bug, model decision and configuration.
2. With external posting authorized, file or update the correct report. For the bonus wait for maintainer acknowledgment and scope confirmation; prepare targeted regression and minimal fix, run required checks (focused pytest, make ci-check per current guide), open authorized PR to dev. Link issue/PR and actual status in release. Sensitive findings use private channel.

**Expected behavior** Evidence is useful even if upstream behaves as documented.

**Edge cases and failure behavior** Duplicate/known fixed case links to prior work; no acknowledgment or no time → defer fix. No issue quota.

**Tests to implement** Run reproduction and healthy control on affected and fixed versions; check contribution guide again before posting.

**Success criteria** Either evidence-backed contribution with accurate status, or DEFERRED with reason; no unsupported bug/bonus claim.

**Verification commands or procedure** Manually search upstream GitHub Issues and PRs; record URLs, versions, actual commands and maintainer response.

**Expected artifacts** Minimal repro, comparison and, only if applicable, issue/PR references.

**Failure and recovery** Do not consume release buffer waiting for feedback.

**Definition of done**

- [ ] Either evidence-backed contribution with accurate status, or DEFERRED with reason; no unsupported bug/bonus claim.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 13.2 in PROGRESS.md.

### Phase deliverables

Two engineering notes and reproducible probes; optional upstream work tracked separately.

### Phase success criteria

P0 findings survive clean rerun and separate runtime, model and application observations.

### Verification procedure

Rerun one synthetic probe and follow links from each note to input/output.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Fix missing evidence in notes; drop 13.2 if it delays P0. Record the decision and commit the verified slice.

## Phase 14 — Optional competitive enhancements

**Priority** P1 · **Estimated effort** 13 focused hours · **Prerequisite phases** all essential gates including 15–17; separate branch · **Critical path** no

**Objective** Extend relevance only after an independently reproducible submission exists.

**Starting conditions** P0 complete; optional changes may ship only if deadlines and retesting allow.

### Implementation steps

#### Step 14.1 — Document a real-world analogue or ecosystem control

**Priority and effort** P1, 4 h

**Objective** Test applicability outside the original toy data.

**Prerequisites** P0 complete, 13.1, provenance and authorized fixture.

**Implementation instructions**

1. In order of benefit first build a small original MIT fixture motivated by Radix #2270; document issue URL, date, reproduced observable behavior and source of each asset, link in docs/FIXTURES.md. Then if feasible try a pinned authorized ecosystem UI such as GraphFakos, checking whether its existing keyboard test has DOM focus within supported semantics. If it requires shadow DOM, synthetic focusNode or unsupported widget semantics, record scope mismatch and stop.
2. Use unmodified portable verifier and same paired controls; report independently witnessed behavior only if both real builds and matched expected contract verified. Keep synthetic mutation labelled.

**Expected behavior** Public analogue demonstrates relevance without claiming an upstream defect today.

**Edge cases and failure behavior** Unknown license or inaccessible supported keyboard path → skip.

**Tests to implement** tests/browser/test_external_analogue.py and same detached test on both controlled builds.

**Success criteria** Provenance documented and standalone test discriminates the labelled pair or scope limitation explicitly reported.

**Verification commands or procedure** python -m pytest -q tests/browser/test_external_analogue.py; run check-export on generated analogue bundle.

**Expected artifacts** Optional fixture, evidence and provenance note.

**Failure and recovery** Remove fixture/claims without touching core.

**Definition of done**

- [ ] Provenance documented and standalone test discriminates the labelled pair or scope limitation explicitly reported.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 14.1 in PROGRESS.md.

#### Step 14.2 — Select one measured stretch improvement

**Priority and effort** P2, 9 h

**Objective** Select by benefit/effort using ranked options below.

**Prerequisites** 14.1 or documented deferral and all P0 gates.

**Implementation instructions**

1. Select independent items from DELIVERY §24 within approved remaining capacity. Implement only as separate adapters/opt-in read-only views, test each named acceptance case and rerun affected P0 suites. Preserve CLI default and sealed benchmarks.
2. For a Portal trial require existing account authorization and use synthetic inputs; prove full native SDK/tool turn, log costs/latency and compare with pinned primary profile. For visual additions render existing manifest data with escaped text. No UI-required run path.

**Expected behavior** Each addition has an independently removable artifact and measured outcome.

**Edge cases and failure behavior** Unavailable access, new dependencies or extra contract semantics that cannot fit → defer.

**Tests to implement** For provider adapter repeat A; for display compare rendered tuples to trace; for additional contracts require new explicit human oracle and negative tests; for packaging rerun clean install.

**Success criteria** Only items with a working reproduction, corresponding tests and unchanged P0 results can enter a new release.

**Verification commands or procedure** Run the option-specific verification in DELIVERY §24 and python -m pytest -q -m 'not live_model'.

**Expected artifacts** Optional comparison/view or documented deferrals.

**Failure and recovery** Revert optional branch from release scope on the first core regression.

**Definition of done**

- [ ] Only items with a working reproduction, corresponding tests and unchanged P0 results can enter a new release.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 14.2 in PROGRESS.md.

### Phase deliverables

Selected removable enhancements or explicit DEFERRED record.

### Phase success criteria

Each shipped optional feature has evidence and the P0 suite still passes.

### Verification procedure

Repeat release candidate checks for every included change.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Skip this entire phase if the essential entry or submission timing is at risk. Record the decision and commit the verified slice.

## Phase 15 — Package, lock and reproduce

**Priority** P0 · **Estimated effort** 2.5 focused hours · **Prerequisite phases** 13.1; independent of 13.2/14 · **Critical path** yes

**Objective** Allow a judge to reproduce from a clean OS and tagged source.

**Starting conditions** Offline checks, real sample and both lock sets exist.

### Implementation steps

#### Step 15.1 — Build and reinstall in two clean environments

**Priority and effort** P0, 1.5 h

**Objective** Remove developer-machine assumptions.

**Prerequisites** 13.1, 8.2, 10.2.

**Implementation instructions**

1. Finalize pyproject package data, console script, release locks with hashes, exact browser revision/OS prerequisites, profile samples and MIT/third-party notices. Keep credentials in provider environment variables, explicitly document local data dir, FOCUSWITNESS_BASE_URL and export interpreter path. Check editable and wheel installation outside repo; package fixtures and template as data.
2. Follow judge command card from scratch including separate export-only environment, authorized Groq access, exact served model ID, clean SDK storage, fixture server and offline verify. Time installation and note cache requirements.

**Expected behavior** Fresh judge machine can reproduce without global Python packages, personal configs or API keys after installation.

**Edge cases and failure behavior** Missing libs or package data produces diagnostic; unsupported OS receives explicit status.

**Tests to implement** tests/integration/test_distribution.py verifies installed resources from unrelated cwd, independent executable and dependency inventory; repeat developer CLI workflow once.

**Success criteria** Pinned package and standalone environment both work from clean OS; wheel contains all run resources.

**Verification commands or procedure** Follow DELIVERY §27 judge card; python -m pytest -q tests/integration/test_distribution.py; python -m pip wheel --no-build-isolation --no-deps . -w dist

**Expected artifacts** Hashes, clean install transcript, third-party list and wheel.

**Failure and recovery** Fix package data/lock mismatch then recreate both environments.

**Definition of done**

- [ ] Pinned package and standalone environment both work from clean OS; wheel contains all run resources.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 15.1 in PROGRESS.md.

#### Step 15.2 — Run CI and approve a release candidate

**Priority and effort** P0, 1 h

**Objective** Publish reproducible checks for future changes.

**Prerequisites** 15.1.

**Implementation instructions**

1. Create .github/workflows/ci.yml on push/PR for supported Ubuntu/Python, minimal read permissions. Install locked deps/browser/alternate export venv, run offline pytest with JUnit, recorded-run verify/check-export, and wheel smoke. Upload sanitized failure output only. No provider credentials in PR runs. Optional operator-dispatched trusted live run separate and visibly labelled.
2. Review tracked files/history and staged release for credential patterns, sensitive logs, fixture/license notices, broken links and wheel hashes. Tag a release candidate only after actual pass; if GitHub access pending record local CI-equivalent evidence and still require real CI for release.

**Expected behavior** Offline suite makes no inference, installs only in setup; PR cannot access model keys.

**Edge cases and failure behavior** Cold cache/install and missing browser are installation failures, never passing skips.

**Tests to implement** Run on fresh hosted runner; inspect JUnit for skipped mandatory cases and check installed executable.

**Success criteria** CI run on exact candidate SHA passes all mandatory suites with no private credentials.

**Verification commands or procedure** Inspect workflow run URL and artifact; rerun judge verify/check-export from candidate SHA.

**Expected artifacts** CI config, URL, release candidate tag/SHA, scan receipt.

**Failure and recovery** Repair dependency or CI isolation, rerun clean build; hold release tag until green.

**Definition of done**

- [ ] CI run on exact candidate SHA passes all mandatory suites with no private credentials.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 15.2 in PROGRESS.md.

### Phase deliverables

Reproducible install, CI, RC and license inventory.

### Phase success criteria

Both judge environments pass on supported clean machine and CI matches tested commit.

### Verification procedure

Execute DELIVERY §27 install, offline and detached paths; separately verify the live setup instructions.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block public reproducibility claim on missing files, secrets or unverifiable tag. Record the decision and commit the verified slice.

## Phase 16 — Document the actual release

**Priority** P0 · **Estimated effort** 2 focused hours · **Prerequisite phases** 15 · **Critical path** yes

**Objective** Let maintainers, judges and contributors inspect the exact released behavior.

**Starting conditions** Green RC, final data and release notes draft.

### Implementation steps

#### Step 16.1 — Write operator and engineering documents

**Priority and effort** P0, 1.25 h

**Objective** Make every technical claim traceable.

**Prerequisites** 15.2, all measured results.

**Implementation instructions**

1. Write files and sections in DELIVERY §26, including README, architecture, fixture provenance, security, evaluation, both SDK notes, license/dependencies and requirements ledger. Put judge commands, supported OS/hardware, real vs recorded example and standalone test near top. Describe startup, known bad cases and actual best baseline.
2. Test instructions in new shell/cwd; link claims to checked-in redacted artifacts and release SHA. Keep synthetic examples labelled.

**Expected behavior** Judge can select offline review vs fresh generation immediately.

**Edge cases and failure behavior** Missing measurements or compatibility claims are explicitly unknown; timeouts and failed attempts included.

**Tests to implement** Walk every README command in order; open all relative links both standalone and under community subdirectory.

**Success criteria** All required documents meet section-by-section completion table and contain no unverifiable promise.

**Verification commands or procedure** Manual README walkthrough from RC plus python -m pytest -q -m 'not live_model'.

**Expected artifacts** Public docs, installation transcript and claim/evidence review.

**Failure and recovery** Narrow claims or supply real evidence before marking complete.

**Definition of done**

- [ ] All required documents meet section-by-section completion table and contain no unverifiable promise.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 16.1 in PROGRESS.md.

#### Step 16.2 — Finalize release identity and metadata

**Priority and effort** P0, 0.75 h

**Objective** Align version, status, ownership and public evidence.

**Prerequisites** 16.1.

**Implementation instructions**

1. Populate STATUS.md, RELEASE.md, PROJECTS.yml and docs/DEMO.md; include current limitations, pending upstream links and version/date. Sync community app path and registry entry schema from live main. Review original work, dependency licensing and asset notices.
2. Freeze source commit, annotate release tag after final doc build and CI. Avoid self-referential commit hash requirements in a tagged file; use tag or preceding tested code SHA and record resolved full tag SHA in receipt.

**Expected behavior** README, package metadata and submission all identify the same tested release.

**Edge cases and failure behavior** Metadata conflict with current registry handled explicitly as in index. Version change requires rebuilding/rechecking distributions.

**Tests to implement** Compare git rev-parse tag target with public CI SHA and build inputs; open sanitized evidence in a fresh checkout.

**Success criteria** Version, tag and metadata agree, link checks pass, no confidential artifacts included.

**Verification commands or procedure** git status --short; git show --no-patch --decorate HEAD; inspect tagged tree and CI URL.

**Expected artifacts** Release tag/SHA and registry-ready project files.

**Failure and recovery** Retag only via new version for published changes; do not silently move public tags.

**Definition of done**

- [ ] Version, tag and metadata agree, link checks pass, no confidential artifacts included.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 16.2 in PROGRESS.md.

### Phase deliverables

Complete documentation, release identity, community metadata.

### Phase success criteria

Every major claim has a reproducible reference and entry metadata identifies same version as CI.

### Verification procedure

Follow all internal links and four judge paths in DELIVERY, spot-check raw counts.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block submission if documentation attributes mocked runs to live inference or omits required materials. Record the decision and commit the verified slice.

## Phase 17 — Record demo and submit both entries

**Priority** P0 · **Estimated effort** 2.5 focused hours · **Prerequisite phases** 16 · **Critical path** yes

**Objective** Deliver a public reproducible entry inside the confirmed window.

**Starting conditions** Release tag, evidence, working real profile and authorized entrant accounts.

### Implementation steps

#### Step 17.1 — Record and validate the four-minute demonstration

**Priority and effort** P0, 1.5 h

**Objective** Demonstrate actual causal workflow within official limit.

**Prerequisites** 16.2.

**Implementation instructions**

1. Use timed storyboard in DELIVERY §27. Record full uninterrupted real inference first with clock, provider identity, role/context choice and tool-body execution visible; show both pages, keyboard outline and terminal. Capture paired standalone pytest output and one ambiguity. Edit for time, label edits/recorded inference, retain raw receipts.
2. Show one measured comparison and one SDK engineering result, the exact judge command/tag and repository. Hide keys and private paths. Verify video audio/text readable and public access.

**Expected behavior** Judge can connect a changed model choice to a real observation and test failure to the exact assertion.

**Edge cases and failure behavior** Provider outage uses archived genuine generation plus separately labelled fresh deterministic check; no genuine run means demo incomplete.

**Tests to implement** Time video, watch from start logged out and match run ID, hash and observed outcomes to release evidence.

**Success criteria** Video duration 1–5 min; all storyboard beats visible, public and verifiable.

**Verification commands or procedure** Manually play public video logged out, note runtime/timestamps and cross-check hashes.

**Expected artifacts** Video URL, timestamped script, raw local capture and redacted evidence link.

**Failure and recovery** Re-record unclear or unverified claim; cut optional slides before actual SDK execution.

**Definition of done**

- [ ] Video duration 1–5 min; all storyboard beats visible, public and verifiable.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 17.1 in PROGRESS.md.

#### Step 17.2 — Deliver community PR and DoraHacks BUIDL

**Priority and effort** P0, 1 h

**Objective** Complete both actual submissions before internal cutoff.

**Prerequisites** 17.1, live event form, publication authorization.

**Implementation instructions**

1. Follow entrant participation checklist. From fork developer branch dev-{userid} to community main or newly designated target, include apps/focuswitness, ownership entry and public source/tag, video, both notes, tests, dependencies and applicable upstream status. Fill current PR template and BUIDL fields. Verify both published and associated with event, not merely drafts.
2. Check URLs logged out, verify tag/PR paths/example, save redacted confirmation timestamps and IDs in private delivery log. Make authorized metadata corrections before deadline. Merge/award is outside completion criteria.

**Expected behavior** Two accessible submissions point to identical tested release.

**Edge cases and failure behavior** If auth, live destination or submission state unavailable, mark BLOCKED and give entrant exact pending action before cutoff; a fork/pushed branch alone is insufficient.

**Tests to implement** Open PR and BUIDL pages independently, verify event, owner, links, video and receipts; compare timestamps to platform cutoff.

**Success criteria** Both public entry and submitted PR have independently checked identifiers and on-time receipts.

**Verification commands or procedure** Use current authenticated form at dorahacks.io/hackathon/2418/detail and GitHub PR view; inspect public links signed out.

**Expected artifacts** Final checklist, PR/BUIDL links, receipts and submission time.

**Failure and recovery** Use protected buffer for recoverable publishing errors only; never claim submission confirmed from an unsent draft.

**Definition of done**

- [ ] Both public entry and submitted PR have independently checked identifiers and on-time receipts.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 17.2 in PROGRESS.md.

### Phase deliverables

Public tag, video, working community PR and event entry.

### Phase success criteria

Both submissions confirmed on time and all release checklist items evidenced.

### Verification procedure

Follow judge instructions from the public entry in a clean checkout; check links and receipts.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. NO-GO on missing real demo, mandatory files, authorization or submission receipts. Record actual status. Record the decision and commit the verified slice.
