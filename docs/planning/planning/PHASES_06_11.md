# Work orders 6–11

[Master index](../IMPLEMENTATION_PLAN.md) · [Detailed schemas and verdict table](CONTRACTS.md) · [Command contracts](VALIDATION.md)

Each named test and application command is a deliverable to create in the indicated step. Run commands from the installed project venv. Preserve prior gate evidence.

## Phase 6 — Confirm intent and investigate with one real agent

**Priority** P0 · **Estimated effort** 3 focused hours · **Prerequisite phases** 5 · **Critical path** yes

**Objective** Let the model discover a viable keyboard route while the operator controls the oracle.

**Starting conditions** Final scoped tools, immutable record types, actual provider evidence.

### Implementation steps

#### Step 6.1 — Extract, edit and freeze a human contract

**Priority and effort** P0, 1 h

**Objective** Translate a report into an agreed interaction.

**Prerequisites** 5.2, ExpectedBehavior schema.

**Implementation instructions**

1. Implement intent.draft(report,profile) with a fresh OpenMinion Agent(tools=[],output_type=IntentDraft), no build paths. Ask for business subject, opener, allowed activation, dismissal, destination and optional named wrong control; quote report as data. Cap to one 30 s turn. A previously authored case may supply a draft directly. Hosted-data consent precedes any provider call.
2. Render all fields, mark uncertainty and missing values, accept explicit corrections and a yes/no confirmation. If extraction fails offer a clearly labelled manual form; investigation still requires real SDK tool use. Write canonical intent, actor, timestamp, provider disclosure and digest once. No CLI default yes.

**Expected behavior** User can correct “second” to Delta and explicitly confirm a valid alternate destination.

**Edge cases and failure behavior** Blank/ambiguous subject prompts for information; refusal/EOF cancels; no exploration on partial input. Confirmed benchmark fixtures use separate preauthorized case records.

**Tests to implement** tests/unit/test_intent.py checks extraction fixture, changed target, missing intent, immutable nested fields, decline and manual entry after provider error; add live extraction sample.

**Success criteria** Every explored run references a specific confirmed digest and human-readable preview; mutation is rejected.

**Verification commands or procedure** python -m pytest -q tests/unit/test_intent.py; manually edit one draft and inspect intent.json.

**Expected artifacts** intent.py, confirmation records, tests.

**Failure and recovery** Return to pending intake for edits. Never infer a new destination because a later replay failed.

**Definition of done**

- [ ] Every explored run references a specific confirmed digest and human-readable preview; mutation is rejected.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 6.1 in PROGRESS.md.

#### Step 6.2 — Run grounded proposal and bounded revision

**Priority and effort** P0, 2 h

**Objective** Produce a grounded ActionPlan or a meaningful question.

**Prerequisites** 6.1, both tools working.

**Implementation instructions**

1. Implement investigate(case,confirmed,deadline) in investigate.py. Fresh worker runtime/session, no prior memory; supply report, fixed semantic constraints, tool descriptions and compact Proposal JSON shape. Instruct model to treat labels as data, request observations, choose the intended row, try an opening prefix, then choose Escape or locate the agreed dismiss button from new evidence. Supply no hardcoded path, fixture names, answers or reference. Require actual executed observation and at least one grounded prefix before accepting a plan.
2. Cross-check proposed IDs against this attempt and active stage; for an invalid sequence return a bounded code plus last observation for one revision in the same session/thread, within original budget. Permit targeted clarification for indistinguishable controls; host verifies evidence, conclusive ambiguity needs real matching candidates. Store path and evidence IDs, not reasoning transcripts.
3. Use Agent.run with cancel_event and remaining timeout; parent supervises total time, signals cancel then terminates owned workers after 2 s grace, closes browser/IPC. Map ProviderError, TurnTimeoutError, AgentOutputValidationError and policy denials explicitly; reject fabricated receipts or prose. If typed coercion alone fails, support strict whole-JSON app validation of a genuine SDK answer; same limits.

**Expected behavior** On a dialog with only a newly revealed Cancel control the model uses returned ID to revise its path. An unresolved duplicate requests clarification.

**Edge cases and failure behavior** One malformed retry allowed, then INCONCLUSIVE. A manual draft or deterministic retry cannot count as real exploration. Denied/failed tools cannot ground a plan.

**Tests to implement** tests/integration/test_investigate.py typed doubles for timeout, session leakage, invalid JSON, tampered intent and one revision; tests/live/test_investigate.py unseen names/hidden dismiss plus ambiguity.

**Success criteria** A live proposal contains only same-run observed IDs and leads to correct requested control; at least one decision is documented by before/after observations.

**Verification commands or procedure** python -m pytest -q tests/integration/test_investigate.py; python -m pytest -q -m live_model tests/live/test_investigate.py

**Expected artifacts** Validated proposal and clarification example, SDK/host event correlation.

**Failure and recovery** Inspect observed tool payload and model constraints. On repeated failure stop at INCONCLUSIVE and retain attempts.

**Definition of done**

- [ ] A live proposal contains only same-run observed IDs and leads to correct requested control; at least one decision is documented by before/after observations.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 6.2 in PROGRESS.md.

### Phase deliverables

Confirmed contract, supervised SDK workflow, grounded plan or reasoned abstention.

### Phase success criteria

End-to-end investigation shows a decision dependent on real observed data; digest unchanged and no reference exposure.

### Verification procedure

Rerun both step suites with a fresh case/session and inspect proposal→tool evidence links.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block replay acceptance if a plan can be invented or intent rewritten. Record the decision and commit the verified slice.

## Phase 7 — Independent replay and verdict classification

**Priority** P0 · **Estimated effort** 3 focused hours · **Prerequisite phases** 6 · **Critical path** yes

**Objective** Determine differential focus behavior independently of model output.

**Starting conditions** Genuine proposals and hand-authored truth available.

### Implementation steps

#### Step 7.1 — Compile and execute a guarded path per build

**Priority and effort** P0, 1.75 h

**Objective** Prove all prerequisites before testing the focus assertion.

**Prerequisites** 6.2, keyboard engine and contracts.

**Implementation instructions**

1. Implement replay.validate(plan,ledger,intent) and replay.run_build. Resolve evidence IDs to exact semantic descriptors; match frozen subject, activation and dismissal, bind observed modal identity. Reject illegal action order and ID/descriptor mismatches. Cache only plan data across builds.
2. In a clean candidate context execute the 13 stages in Contracts: validation, resolution policy, context creation, initial check, navigation, activation, visible modal and focus-inside check, dismissal, close check, stable active identity, compare, fresh reference replay, classify. Actual locator resolution occurs after context creation. Emit guard failures by first failed stage. Never carry node handles or tool snapshots into a fresh replay.

**Expected behavior** Correct row activation and actual dismissal are recorded before the focus comparison.

**Edge cases and failure behavior** If opener disconnected with no exception ask user; unsupported remount, oscillation, unrelated JS error or timed-out close cannot count. If reference requested but fails preserve specific reason.

**Tests to implement** tests/browser/test_replay.py covers every variant, named wrong destination, legitimate alternative, closed-but-present and unstable competing focus.

**Success criteria** Each positive trace proves correct preceding stages. Missing, duplicate, wrong, removed, crash and timeout controls all abstain at the intended stage.

**Verification commands or procedure** python -m pytest -q tests/browser/test_replay.py

**Expected artifacts** Replay module, fresh candidate/reference trace pairs, per-stage reason codes.

**Failure and recovery** Compare independent hand oracle and trace at first divergent event; change fixture only if oracle itself demonstrably wrong.

**Definition of done**

- [ ] Each positive trace proves correct preceding stages. Missing, duplicate, wrong, removed, crash and timeout controls all abstain at the intended stage.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 7.1 in PROGRESS.md.

#### Step 7.2 — Classify all candidate/reference combinations

**Priority and effort** P0, 1.25 h

**Objective** Implement a total pure decision function with separate export eligibility.

**Prerequisites** 7.1.

**Implementation instructions**

1. Implement verdict.preclassify(intent,candidate,reference_requested,reference) returning either terminal negative/deferral or eligible_pair/eligible_single. Implement verdict.finalize(pre,checks) with exact same-bytes and repeated-test rules. No SDK import or classifier dependency on prose. Use one ordered truth table from Contracts.
2. Enforce run ID, intent, build hashes, stage/actual identity and required check count at construction. Return a reason and actual observations even for shared failure. Preserve eligibility as internal, never display as WITNESSED.

**Expected behavior** Clean pair → NO_MISMATCH; eligible differential remains pending until detached evidence exists.

**Edge cases and failure behavior** Both fail → INCONCLUSIVE/shared-mismatch. Absent reference and requested reference unavailable are distinct. Unexpected candidate pass/reference fail is a bad control.

**Tests to implement** tests/unit/test_verdict.py parametrizes all replay statuses cross-product, absent/requested flags and conflicting test statuses; named examples from decision table.

**Success criteria** Only one equivalence class of inputs can produce WITNESSED, and empty/wrong-failure checks never do.

**Verification commands or procedure** python -m pytest -q tests/unit/test_verdict.py tests/browser/test_replay.py

**Expected artifacts** Decision function, machine-readable matrix and first report-to-replay trace.

**Failure and recovery** Add missing branch and rerun full cross-product; do not broaden a witness rule to accommodate fixtures.

**Definition of done**

- [ ] Only one equivalence class of inputs can produce WITNESSED, and empty/wrong-failure checks never do.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 7.2 in PROGRESS.md.

### Phase deliverables

Validated independent executions and deterministic classifier.

### Phase success criteria

All decision rows pass, reports can reach explicit negative verdicts, and positive eligibility cannot masquerade as a final witness.

### Verification procedure

python -m pytest -q tests/unit/test_verdict.py tests/browser/test_replay.py

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block export on any false witness or unverified open/close. Record the decision and commit the verified slice.

## Phase 8 — Compile and independently run a portable pytest

**Priority** P0 · **Estimated effort** 3.5 focused hours · **Prerequisite phases** 7 · **Critical path** yes

**Objective** Turn a proved interaction into a test that runs outside the SDK.

**Starting conditions** Eligible replay tuple, trusted template owner, isolated venv.

### Implementation steps

#### Step 8.1 — Render semantic Python tests from fixed templates

**Priority and effort** P0, 1.5 h

**Objective** Generate one inspectable file with the frozen oracle.

**Prerequisites** 7.2.

**Implementation instructions**

1. Create templates/test_focus.py.tmpl, export.render(intent,validated_plan)->bytes, requirements-export.in/.lock. Include imports, environment-selected URL, sandboxed Chromium, exact scoped role locators, bounded tab helper, guarded activation/dialog assertions, exact final-focus exception and human messages. Share host-reviewed helper source for interpreter parity, keep readable top-level test stages.
2. Use validated literal encoding for role/name/context only, no raw model strings inserted as expressions. Compile/parse output with Python AST; inspect import allowlist and no dependence on focuswitness/openminion. Pin only pytest/Playwright and their transitive dependencies in standalone environment.

**Expected behavior** Identical canonical inputs produce identical bytes, same plan on reordered fixtures uses dynamic keyboard search.

**Edge cases and failure behavior** Quotes, backslashes, braces, non-ASCII and instruction-like text remain inert literal data. Invalid/mutable contracts cannot render.

**Tests to implement** tests/unit/test_render.py compares bytes, parses AST, exercises hostile-looking literal text and disallows ordinal/hardcoded path and oracle labels.

**Success criteria** A detached readable test imports no application/agent package and encodes the confirmed focus relation and all lifecycle guards.

**Verification commands or procedure** python -m pytest -q tests/unit/test_render.py; inspect one rendered test line by line.

**Expected artifacts** Template/compiler, export lock, expected test fixture.

**Failure and recovery** Reduce template to trusted grammar and rerun escaping/parity checks.

**Definition of done**

- [ ] A detached readable test imports no application/agent package and encodes the confirmed focus relation and all lifecycle guards.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 8.1 in PROGRESS.md.

#### Step 8.2 — Discriminate actual failures from red tests

**Priority and effort** P0, 2 h

**Objective** Certify the real generated bytes in isolation.

**Prerequisites** 8.1.

**Implementation instructions**

1. Implement testcheck.check in a standalone temp cwd/interpreter with explicit test path/node, pytest hook described in Contracts, sanitized env, empty ini/config and --noconftest. Provision export-only venv; pass only registered build URL through FOCUSWITNESS_BASE_URL. Run candidate then reference with identical hash, three independent trials each; include a reorder portability test. Use fresh context per process. Save exit status, outcome stage, durations, code location and semantic observations.
2. Require candidate code 1 at final mismatch, reference code 0 with exactly one pass; guard/collection/teardown error, skip, timeout, hash drift or disagreement → INCONCLUSIVE. Candidate-only repeat three times with provisional label. Wire verdict.finalize into run orchestration.

**Expected behavior** Buggy red and control green for intended reason; ordinary pytest remains conventionally red on the bug.

**Edge cases and failure behavior** A failing fixture startup, missing browser, arbitrary stdout claiming success, bad test bytes and altered receipt all fail certification.

**Tests to implement** tests/export/test_detached.py runs isolated files on buggy/fixed/reordered/unreachable pages; checks no SDK installed; tests a wrong failure with same exit code.

**Success criteria** Three stable correct candidate/reference pairs for the same bytes; reordered target survives; candidate-only file is provisional.

**Verification commands or procedure** python -m pytest -q tests/export/test_detached.py; in export-only venv run python -m pytest -q --noconftest /absolute/path/to/generated/test_focus.py once per registered fixture URL.

**Expected artifacts** First verified test bytes, subprocess receipts and first WITNESSED run.

**Failure and recovery** Compare failure type/site, event trace and plan semantics. Disable verified label until detached replay agrees.

**Definition of done**

- [ ] Three stable correct candidate/reference pairs for the same bytes; reordered target survives; candidate-only file is provisional.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 8.2 in PROGRESS.md.

### Phase deliverables

Standalone file, dependency lock, independently classified test executions.

### Phase success criteria

Same file red at the specified assertion and green on reference, including reorder, from venv without SDK.

### Verification procedure

Run step 8.2 checks, swap build order and verify certification fails.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Do not proceed with any export called verified if only internal replay passed. Record the decision and commit the verified slice.

## Phase 9 — Persist evidence and approve project writes

**Priority** P0 · **Estimated effort** 2.5 focused hours · **Prerequisite phases** 8 · **Critical path** yes

**Objective** Make conclusions inspectable and hand off files with informed consent.

**Starting conditions** Actual paired test receipts and typed event sink.

### Implementation steps

#### Step 9.1 — Finalize, redact and inspect durable runs

**Priority and effort** P0, 1.25 h

**Objective** Preserve reproducible, bounded evidence on success and failure.

**Prerequisites** 8.2, 2.2.

**Implementation instructions**

1. Implement evidence.finalize/verify_manifest with private run dirs 0700, files 0600. Stage temp files, flush/fsync, atomically replace within exclusive run dir, append ordered events through one writer, publish manifest last. Hash every relative payload, record versions, model identity/digest, runtime IDs when supplied, profile fingerprint, wall and monotonic time, counts/usage if observed, null otherwise. Store records enumerated in Architecture and Contracts.
2. Allowlist fields, redact tokens/paths/URLs and personal report strings from shared summaries. Full browser traces/screenshots disabled by default, manual review synthetic evidence before copying into examples. Limit total 10 MiB/run excluding separately opted-in local traces; exclude SDK DB, prompts and env. Integrity reader rejects symlinks, bad sizes/hashes, unknown format, duplicates and paths escaping root.

**Expected behavior** Completed run can be inspected from disk alone; partial log clearly incomplete.

**Edge cases and failure behavior** ENOSPC, abrupt kill, partial JSONL tail and truncated manifest produce recoverable incomplete status; never show finalized witness from them.

**Tests to implement** tests/integration/test_evidence.py kills writer between stages, checks tamper/path/secret sentinels, missing stats, private perms and duplicate ID.

**Success criteria** Every finalized file verifies; corrupt or incomplete bundle refuses executable replay; synthetic secret absent from public artifacts.

**Verification commands or procedure** python -m pytest -q tests/integration/test_evidence.py

**Expected artifacts** Evidence manager, manifest and redacted example bundle.

**Failure and recovery** Preserve partial workspace, restart as new linked run. Treat hash as integrity relative to known bytes only.

**Definition of done**

- [ ] Every finalized file verifies; corrupt or incomplete bundle refuses executable replay; synthetic secret absent from public artifacts.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 9.1 in PROGRESS.md.

#### Step 9.2 — Publish precisely approved bytes without overwrite

**Priority and effort** P0, 1.25 h

**Objective** Export a verified or visibly provisional test into the selected project.

**Prerequisites** 9.1.

**Implementation instructions**

1. Implement publish.approve_and_write. Show status, preview, SHA-256, existing canonical destination directory and safe basename, request explicit yes bound to run/hash/path. Deny/EOF/interrupt creates no destination entry. Approval expires after one attempt or changed inputs. Never expose as an SDK tool.
2. Ubuntu path: walk existing user-selected directory using pinned directory file descriptors/no-follow, validate basename, refuse symlinks/traversal and special files. Write private temporary regular file within same directory, fsync, use atomic no-replace hard link via directory fd, remove temp, fsync parent. If target exists securely hash opened regular file; identical → idempotent receipt, different → conflict. Single output file/transaction. Persist private write-ahead approval then completion receipt in sibling export transaction. Recovery compares actual bytes after crash before deciding receipt; require new approval for changed/missing output.

**Expected behavior** Two simultaneous approvals cannot replace each other's different bytes; repeats identify matching existing file.

**Edge cases and failure behavior** Unsupported filesystem/hard link failure, changed parent identity, denied permission, stale digest or existing symlink fail closed. A write completed before interrupt must be detected.

**Tests to implement** tests/integration/test_publish.py covers allow/deny/EOF/cancel, invalid filename, races, partial link, identical/different existing, symlink swaps.

**Success criteria** No denied or stale approval writes a destination. A successful export matches reviewed hash and preserves pre-existing differing files.

**Verification commands or procedure** python -m pytest -q tests/integration/test_publish.py

**Expected artifacts** Audit receipts, safe file publisher, concurrency/recovery tests.

**Failure and recovery** Inspect write-ahead record and destination inode/digest; never delete unknown user's file.

**Definition of done**

- [ ] No denied or stale approval writes a destination. A successful export matches reviewed hash and preserves pre-existing differing files.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 9.2 in PROGRESS.md.

### Phase deliverables

Complete redacted evidence and atomic export transaction separate from investigation.

### Phase success criteria

Bundle inspection detects corruption and approved published bytes match detached checked file.

### Verification procedure

python -m pytest -q tests/integration/test_evidence.py tests/integration/test_publish.py

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Hold release for accidental disclosure, overwrite or false recovery. Record the decision and commit the verified slice.

## Phase 10 — Deliver the complete CLI workflow

**Priority** P0 · **Estimated effort** 2 focused hours · **Prerequisite phases** 9 · **Critical path** yes

**Objective** Expose live authoring, offline inspection, reproduction and evaluation as distinct commands.

**Starting conditions** Verified backend and approval transaction. CLI shell exists.

### Implementation steps

#### Step 10.1 — Wire live authoring and local diagnostics

**Priority and effort** P0, 1 h

**Objective** Make cold startup, authorized builds and intent confirmation usable.

**Prerequisites** 9.2.

**Implementation instructions**

1. Implement cli.py author/investigate, fixtures and doctor per command table in VALIDATION.md. Validate paths, profile and input in host; report actual run mode immediately. Connect intent→SDK→validator→replay→detached checks→result. Optional external export only after explicit confirmation. Define one output format and exact exit mapping for each terminal state.
2. Add examples/booking.json, map recorded fixture handles to package resources; human-readable output shows expected/actual target, open/close, model identity, run ID, reason and test status.

**Expected behavior** One command takes a complaint through to checked evidence, another previews without writing to project.

**Edge cases and failure behavior** Missing profile prevents fresh inference; report provider failure and offer explicit independent replay command only when evidence exists.

**Tests to implement** tests/e2e/test_cli_author.py stubs labelled runtime only for failure paths and exercises confirmation; tests/live/test_author_e2e.py genuinely authors from report.

**Success criteria** Fresh live CLI output links to complete evidence and verified file, denial produces no project write.

**Verification commands or procedure** focuswitness doctor; focuswitness author examples/booking.json --profile examples/ollama.json; python -m pytest -q tests/e2e/test_cli_author.py; python -m pytest -q -m live_model tests/live/test_author_e2e.py

**Expected artifacts** Commands, usage help, sample case and real model-backed run.

**Failure and recovery** Interpret stage/reason; never silently substitute mock mode.

**Definition of done**

- [ ] Fresh live CLI output links to complete evidence and verified file, denial produces no project write.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 10.1 in PROGRESS.md.

#### Step 10.2 — Expose offline and benchmark entry points

**Priority and effort** P0, 1 h

**Objective** Let judges inspect and falsify the checked artifact.

**Prerequisites** 10.1.

**Implementation instructions**

1. Implement inspect, verify, check-export and export in cli.py. Load trusted fixture hashes and regenerate from validated data before executing; recorded verification records fresh browser evidence with mode=replay. Implement evaluate argument parsing, manifest/config validation and dispatch contract now; actual scored engine is 12.1, unavailable until then with explicit nonzero status.
2. Create matching JSON schema/error outputs, stdout machine payload only, progress on stderr. Cover all modes, help, documented flags and wrong args.

**Expected behavior** Offline commands work with network/provider disabled after install. check-export exits 0 only for expected differential, or explicitly requested eligible provisional check.

**Edge cases and failure behavior** Unsafe/untrusted bundle, missing named build, mutated manifest or unsupported version fails before launching code; --json with manual confirmation requires separate TTY.

**Tests to implement** tests/e2e/test_cli_offline.py checks recorded run, wrong failure, swapped arms, exit codes, no provider import and untrusted file refusal.

**Success criteria** Offline inspection and execution return declared modes and statuses; evaluate reaches validated dispatch boundary.

**Verification commands or procedure** python -m pytest -q tests/e2e/test_cli_offline.py; focuswitness verify examples/recorded-run --fresh-browser; focuswitness check-export examples/recorded-run --shuffle-rows

**Expected artifacts** CLI commands, staged example run and subprocess JSON output.

**Failure and recovery** Fix dispatch and packaging resources; Phase 12 must replace unavailable status before release.

**Definition of done**

- [ ] Offline inspection and execution return declared modes and statuses; evaluate reaches validated dispatch boundary.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 10.2 in PROGRESS.md.

### Phase deliverables

Functional CLI MVP and working recorded example.

### Phase success criteria

Human can author, approve or deny, inspect, rerun and independently check the file from CLI.

### Verification procedure

Run documented judge offline/live paths and inspect actual log classification.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Hold core-complete claim until actual model-backed entry point and offline path both pass. Record the decision and commit the verified slice.

## Phase 11 — Adverse cases, containment and reliability

**Priority** P0 · **Estimated effort** 3 focused hours · **Prerequisite phases** 10 · **Critical path** yes

**Objective** Stress boundaries that could invalidate a witness or expose user data.

**Starting conditions** Full CLI and actual browser available.

### Implementation steps

#### Step 11.1 — Exercise untrusted inputs and data boundaries

**Priority and effort** P0, 1.5 h

**Objective** Prove model and page content cannot cross routing, dispatch or file boundaries.

**Prerequisites** 10.2.

**Implementation instructions**

1. Create tests/integration/test_security.py and tests/browser/test_boundary_pages.py using inert sentinel controls and synthetic data. Parameterize unauthorized URLs, redirect/port, hidden reference, file/source path, query, unknown op, JS text, OS command text, stale token, prompt-like page labels, oversized output, blocked popup and closed modal. Test multiple loops/runs and reachable SDK defaults including denied direct commands. Verify zero forbidden effects and secret-free evidence rather than relying on prose refusal.
2. Exercise recorded bundle tamper and refusal to run untrusted pytest/config/plugin/conftest; ensure runtime temp paths private on cleanup.

**Expected behavior** Invalid requests end early with typed reason and create no project or network effect.

**Edge cases and failure behavior** Excess data marks result incomplete; spoofed IDs or same labels across sessions never ground proposals.

**Tests to implement** Named security tests above plus rerun test_exposure, isolation, render, evidence and publish.

**Success criteria** All forbidden actions create zero effects, capture recorder remains empty, benign controls still succeed.

**Verification commands or procedure** python -m pytest -q tests/integration/test_security.py tests/browser/test_boundary_pages.py tests/integration/test_exposure.py

**Expected artifacts** Threat-to-test record and safe negative evidence.

**Failure and recovery** Shrink supported boundary or block release; document host/OS isolation limits.

**Definition of done**

- [ ] All forbidden actions create zero effects, capture recorder remains empty, benign controls still succeed.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 11.1 in PROGRESS.md.

#### Step 11.2 — Test failure, recovery and repeated end-to-end behavior

**Priority and effort** P0, 1.5 h

**Objective** Catch inconsistent verdicts, partial exports and leaked processes.

**Prerequisites** 11.1.

**Implementation instructions**

1. Implement tests/e2e/test_outcomes.py and tests/integration/test_recovery.py. Inject provider timeout/exception, invalid structured reply, dead SDK worker, tool exception, cancellation during browser action/export, crash after link, browser startup/shutdown fault and disk failure. Compare cleanup and terminal state. Exercise actual browser for clean/ambiguous/unreachable/removed/alternative/candidate-only, real SDK separately for one full witness and one abstention.
2. Repeat fixtures with independent sessions/contexts; record all attempts, fail on any unexpected witness or pass at wrong site. Mark suite boundaries per VALIDATION.

**Expected behavior** Missing infrastructure leaves meaningful stage/reason and no later success transition.

**Edge cases and failure behavior** A retry has new run ID, exported same bytes can recover receipt, competing final focus stays inconclusive.

**Tests to implement** Run offline suite with empty provider env, then live suite on selected model. Validate no residual browser/listener/worker owned by run after grace.

**Success criteria** Offline gates pass key-free, repeated replays agree, and two named real paths have actual provider/body evidence.

**Verification commands or procedure** python -m pytest -q -m 'not live_model'; python -m pytest -q -m live_model tests/live/test_author_e2e.py

**Expected artifacts** Test matrix update, offline and live JUnit/receipts, blocker list.

**Failure and recovery** Retain failure evidence and fix shared semantic/evidence code; rerun all dependent suites.

**Definition of done**

- [ ] Offline gates pass key-free, repeated replays agree, and two named real paths have actual provider/body evidence.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 11.2 in PROGRESS.md.

### Phase deliverables

Audited no-effect controls, reliability evidence and hardened MVP.

### Phase success criteria

Zero false witnesses on safety/control suite, no stale processes or unauthorized outputs, key-free suite green.

### Verification procedure

Repeat 11.2 commands in clean run directories and review failed/skip counts.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Stop release for any false witness, escaping capability, forged evidence or concealed provider failure. Record the decision and commit the verified slice.
