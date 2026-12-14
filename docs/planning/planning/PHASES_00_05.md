# Work orders 0–5

[Master index](../IMPLEMENTATION_PLAN.md) · [Contracts and invariant definitions](CONTRACTS.md)

All file paths, CLI names and tests in these orders are **proposed deliverables** unless explicitly identified as existing third-party tools. Create each named test in its assigned step before running it. Use the activated 3.11 venv from the project root for all later commands. Test commands assume the created paths. For documentation-only steps the listed review is the acceptance test. All gate checks accumulate. A deferred P1/P2 step cannot be a dependency of a P0 step.

## Phase 0 — Freeze scope and competition obligations

**Priority** P0 · **Estimated effort** 1 focused hours · **Prerequisite phases** approved plan · **Critical path** yes

**Objective** Make date, rules, product boundary and stop criteria explicit before coding.

**Starting conditions** Report, current rule links and entrant available to confirm live platform details.

### Implementation steps

#### Step 0.1 — Reconcile participation and clock

**Priority and effort** P0, 0.5 h

**Objective** Fix the actual submission obligations.

**Prerequisites** Plan approval and public sources in the index.

**Implementation instructions**

1. Record in docs/REQUIREMENTS.md the organizer date, observed live cutoff/timezone, PR target, form fields, participant eligibility check and timestamp; capture a redacted form view if accessible.
2. Compare rubric, public example and any dated announcements; list conflict, source and responsible human per unresolved field.

**Expected behavior** One checklist supports both submission routes.

**Edge cases and failure behavior** If live form inaccessible, keep exact minute pending, use conservative internal deadline and assign entrant to recheck before release.

**Tests to implement** Convert the live time independently to UTC and IST; compare PR destination with current examples.

**Success criteria** Every submission field has a source or an explicit pending owner and verification date.

**Verification commands or procedure** Open the current GitBook, DoraHacks form and community README side by side; review the saved dates and links.

**Expected artifacts** Requirements record and timebox.

**Failure and recovery** Move internal target earlier if necessary; do not wait for a minute-level answer to prototype.

**Definition of done**

- [ ] Every submission field has a source or an explicit pending owner and verification date.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 0.1 in PROGRESS.md.

#### Step 0.2 — Freeze the supported behavior and capacity

**Priority and effort** P0, 0.5 h

**Objective** Put operational definitions and capacity in the repository.

**Prerequisites** 0.1, architecture, contracts and traceability tables.

**Implementation instructions**

1. Create PROGRESS.md with every step from this package; seed docs/DECISIONS.md, TEST_MATRIX.md, RISK_REGISTER.md and ACCEPTANCE_CRITERIA.md from these linked specifications.
2. Record available focused hours, Ubuntu/browser permission, disk/RAM/accelerator and provider authorization, one-modal scope, key caps, threat assumptions, P0 stop dates; identify private vs public evidence.

**Expected behavior** A separate implementer can classify every decision-table example without choosing a policy.

**Edge cases and failure behavior** Unknown hardware/provider remains a 1.x experiment; a reduced calendar triggers the scope ladder.

**Tests to implement** Walk through named wrong focus, missing opener, absent reference and a denied export using only docs.

**Success criteria** All FR/NFR/SEC/EVAL/SUB IDs map to work and checks; all critical assumptions have a gate.

**Verification commands or procedure** Review [matrix](VALIDATION.md) and [delivery budget](DELIVERY.md); inspect every pending tracker row.

**Expected artifacts** Baseline decision/acceptance files and capacity record.

**Failure and recovery** Resolve contradictions in this plan before touching application files.

**Definition of done**

- [ ] All FR/NFR/SEC/EVAL/SUB IDs map to work and checks; all critical assumptions have a gate.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 0.2 in PROGRESS.md.

### Phase deliverables

Source-linked requirements, approved scope, initialized tracker.

### Phase success criteria

Single P0 contract family, earliest submission target, budgets and all external unknowns recorded.

### Verification procedure

Read docs/REQUIREMENTS.md and record the scope review in PROGRESS.md.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Correct the scope record and drop optional enhancements if capacity is insufficient. Record the decision and commit the verified slice.

## Phase 1 — Prove native tool use and a browser differential

**Priority** P0 · **Estimated effort** 5 focused hours · **Prerequisite phases** 0 · **Critical path** yes, hard stop

**Objective** Retire model-grounding, permissions and browser risks on the actual build host.

**Starting conditions** Dedicated authorized project directory, a Groq project with GPT-OSS 120B access, and approval for synthetic live requests within the agreed budget.

### Implementation steps

#### Step 1.1 — Install and isolate pinned runtime

**Priority and effort** P0, 1.5 h

**Objective** Make a clean reproducible experiment environment.

**Prerequisites** 0.2 and a supported Linux host with CPython 3.11, Git, browser libraries, and an exported Groq project key for the authorized live worker.

**Implementation instructions**

1. Inspect the worktree and existing setup. Reuse the `src/` layout, pinned Python version, `pyproject.toml` and `uv.lock`. Confirm OpenMinion 0.1.26, Pydantic 2 and the installed Playwright version with `route_web_socket` support.
2. Follow the [development setup](../../../README.md) for the isolated editable install with `uv sync --locked`. On supported Linux use `uv run --no-sync playwright install --with-deps chromium` when system dependency installation is authorized. Record the bootstrap versions and browser revision.
3. Create a private SDK working directory, data root and configuration. Use the sanitized `examples/groq.json` profile and the pinned `openminion setup --list-providers --json` catalog. Pass `GROQ_API_KEY` through an allowlisted environment to the authorized live worker only. Record host resources, exact model ID, profile hash, provider quota and approved cost ceiling. Send one genuine OpenMinion text prompt with an empty tool list using synthetic content. Record served model ID, elapsed time and request/usage data when available. Keep credentials out of configuration, command arguments and logs.

**Expected behavior** Venv imports public symbols; setup presents model; sandboxed Chromium opens/closes a local neutral page.

**Edge cases and failure behavior** Distinguish echo, missing or invalid credentials, model permission failures, rate limiting, absent browser libraries and missing user namespaces.

**Tests to implement** Create tests/integration/test_preflight.py for imports/signatures, clean config, browser launch and shutdown; verify wheel digest and a real non-echo request.

**Success criteria** One requested model identity and actual response recorded, browser starts, wheel and OS versions pinned.

**Verification commands or procedure** `uv pip check --python .venv/bin/python`, `uv run --no-sync pytest -q tests/integration/test_preflight.py` and isolated `openminion setup --list-providers --json`. Inspect the real provider record separately.

**Expected artifacts** Lock, sanitized profile examples/groq.json, environment inventory under evidence/feasibility/.

**Failure and recovery** Use a supported host with browser sandbox enabled; retry only after narrowing browser vs SDK vs provider fault.

**Definition of done**

- [ ] One requested model identity and actual response recorded, browser starts, wheel and OS versions pinned.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 1.1 in PROGRESS.md.

#### Step 1.2 — Experiment A — ground two identical controls

**Priority and effort** P0, 2 h

**Objective** Prove a consequential real tool-driven choice.

**Prerequisites** 1.1; actual SDK/model profile and Chromium.

**Implementation instructions**

1. Create probes/grounding.py, fixtures/dev/probe assets and tests/live/test_grounding.py. Serve one static page with two named rows each containing Edit; use real AX observation, exact role matching, per-load randomized control tokens. Register a READ_ONLY describe_controls through @tool and Agent(tools=[...]); run in disposable profile. Inspect outgoing schema and effective dispatch on synthetic input before enabling model interaction. Use sequential native function calls on Groq. Validate the terminal proposal in the host and inspect the SDK wire payload for unsupported tool/response-format combinations.
2. Prompt with report only plus response schema {control_id}; never reveal mapping/index. Run 4 independent attempts: Delta in second row; same report with reordered rows; new pair of names with target changed; different wording mentioning business context. Vary order and token values privately, hold answer key outside worker. Record entered/completed body with ID/result hash, provider exchange metadata and subsequent returned token.
3. Validate token from this snapshot resolves to requested row; baseline comparison with absent tool yields no valid fresh token. Include denied/unlisted inert capability control. Capture attempted failures before retry.

**Expected behavior** Agent must inspect returned semantic context and select the right observed token on all four final-profile cases.

**Edge cases and failure behavior** Tool request without body, guessed descriptor, echo, prose or reused token fails. Reject excess built-ins before turning loose the model.

**Tests to implement** Live four-way positive; no-tool and denied-call negative; reorder checks against independently read DOM row.

**Success criteria** 4/4 correct on frozen trial profile, with matched provider→body→choice evidence each time and safe effective exposure.

**Verification commands or procedure** python -m pytest -q -s tests/live/test_grounding.py -m live_model (step creates marker and test). Inspect evidence/feasibility/A/attempts.jsonl.

**Expected artifacts** A receipts, sanitized model settings, all attempted profiles and outcomes.

**Failure and recovery** Inspect actual wire schemas, permissions, bytes received, elapsed time. Try compact output and verify the Groq adapter's effective request. Pause if the selected model cannot pass; changing the model or provider requires explicit authorization. Only bounded app-side parsing may replace typed decoding. Never substitute a direct-provider loop or hand-picked choice.

**Definition of done**

- [ ] 4/4 correct on frozen trial profile, with matched provider→body→choice evidence each time and safe effective exposure.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 1.2 in PROGRESS.md.

#### Step 1.3 — Experiment B — independently witness the focus change

**Priority and effort** P0, 1.5 h

**Objective** Prove actual keyboard focus distinguishes equivalent pages.

**Prerequisites** 1.1; runs after A in this work order, independent of model behavior.

**Implementation instructions**

1. Create probes/focus_pair.py, tests/browser/test_probe_pair.py and two copies of same booking UI. First booking Alpha, requested Delta. Use <dialog>, explicit open/close handlers and visible outline. Both dismiss on Escape, one handler focuses Alpha, other restores captured invoking button. No fault marker in accessible content.
2. In clean contexts Tab to observed Delta/Edit, capture focused DOM handle, press Enter, assert dialog visible and focus inside, press Escape, assert closed, sample activeElement and compare handle. Repeat 3 times/pair and under reordering; disable opening as negative control. Record trace/key sequence, OS, build hashes and assertion site.

**Expected behavior** Only final focus differs between eligible pages.

**Edge cases and failure behavior** If native dialog restores focus before handler completes, measure after stable close. Startup failure or unopened dialog fails the gate.

**Tests to implement** Check open, inside, closed, expected target, wrong target and blocked-open precondition independently.

**Success criteria** Every eligible candidate run ends on the wrong named button and every reference on Delta, with the unopened variant rejected at open.

**Verification commands or procedure** python -m pytest -q tests/browser/test_probe_pair.py; compare two trace JSON files by stage and actual identity.

**Expected artifacts** B traces and hard-gate decision in evidence/feasibility/GO.md.

**Failure and recovery** Fix fixture timing or supported machine. If A or B is unproved by day-one gate, pause product phases and record NO-GO.

**Definition of done**

- [ ] Every eligible candidate run ends on the wrong named button and every reference on Delta, with the unopened variant rejected at open.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 1.3 in PROGRESS.md.

### Phase deliverables

Paired fixture, provider profile, dependency lock, four grounding cases, clean controls and feasibility receipts.

### Phase success criteria

Both A and B pass on named hardware; no authorized path to unrelated model effects; all failed attempts visible.

### Verification procedure

Run 1.1–1.3 commands in a fresh venv. Have another invocation select a different booking and inspect actual body output.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block 2–17 on missing real SDK loop or browser proof; drop second provider work after first passing profile. Record the decision and commit the verified slice.

## Phase 2 — Contracts, configuration and state

**Priority** P0 · **Estimated effort** 2 focused hours · **Prerequisite phases** 1 · **Critical path** yes

**Objective** Create a typed boundary for every later component.

**Starting conditions** Both feasibility experiments passed; projection/authority rules agreed.

### Implementation steps

#### Step 2.1 — Define versioned inputs and result records

**Priority and effort** P0, 1.25 h

**Objective** Represent all boundary data without importing SDK or Playwright.

**Prerequisites** 1.3, CONTRACTS.md.

**Implementation instructions**

1. Implement contracts.py strict Pydantic records in the contract table, including separate user input, grounded compiled actions and public response views. Implement canonical serialization, size/unknown-field and discriminated-union checks; reject invalid cross-record relations in host validator.
2. Create config.py and errors.py with named component/stage/reason, safe summary, retryable flag; disallow profile secrets in case files. Keep business verdict independent of runtime status.

**Expected behavior** Valid schema examples roundtrip byte-for-byte through canonical serialization.

**Edge cases and failure behavior** Unknown version, invalid references, mutated nested target, secrets or contradictory flags rejected before replay.

**Tests to implement** tests/unit/test_contracts.py parameterizes every valid/invalid row and polls strict scalar, duplicate keys and deep mutation cases.

**Success criteria** All contract examples roundtrip or reject as specified; changing any confirmed field changes digest.

**Verification commands or procedure** python -m pytest -q tests/unit/test_contracts.py

**Expected artifacts** Contracts/config/errors modules and validation output.

**Failure and recovery** Correct model ownership or migration handling; never silently accept unknown schema.

**Definition of done**

- [ ] All contract examples roundtrip or reject as specified; changing any confirmed field changes digest.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 2.1 in PROGRESS.md.

#### Step 2.2 — Create run controller and event boundary

**Priority and effort** P0, 0.75 h

**Objective** Allocate run identity and enforce permitted transitions.

**Prerequisites** 2.1.

**Implementation instructions**

1. Implement state.transition(run, expected_revision, event), seed evidence.py with append-only typed events (seq, run, UTC, monotonic, actor, type, safe payload); allocate fresh UUID4 directories exclusively.
2. Register argparse entry point in pyproject.toml and cli.py with --help; use a single serialized host writer. Add central error→state mapping and manifest-version constants.

**Expected behavior** Legitimate paths advance once; cancellation terminates any active stage.

**Edge cases and failure behavior** Wrong previous state/revision, duplicate finalization, failed disk write or stale approvals cannot produce a success.

**Tests to implement** tests/unit/test_state.py covers all graph edges and invalid transitions plus concurrent duplicate finalization.

**Success criteria** Two distinct runs cannot share state; verdict and export axes stay independent.

**Verification commands or procedure** python -m pip install --no-deps --no-build-isolation -e .; focuswitness --help; python -m pytest -q tests/unit/test_state.py

**Expected artifacts** CLI entry, typed events, state tests.

**Failure and recovery** Restore consistent last durable event; create a linked retry after a terminal attempt.

**Definition of done**

- [ ] Two distinct runs cannot share state; verdict and export axes stay independent.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 2.2 in PROGRESS.md.

### Phase deliverables

Typed models, isolated state and usable package entry.

### Phase success criteria

All data examples, ownership restrictions and state paths pass.

### Verification procedure

python -m pytest -q tests/unit

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Stop dependent work on mutable intent, unbounded input or ambiguous transitions. Record the decision and commit the verified slice.

## Phase 3 — Fixtures and ground truth

**Priority** P0 · **Estimated effort** 2.5 focused hours · **Prerequisite phases** 2 · **Critical path** yes

**Objective** Build repeatable local scenarios and seal evaluation labels before tuning.

**Starting conditions** Private oracle directory, verified probe pair and versioned contracts.

### Implementation steps

#### Step 3.1 — Author fixture family and independent oracle

**Priority and effort** P0, 1.5 h

**Objective** Exercise real accessible navigation and adverse states.

**Prerequisites** 2.2, 1.3.

**Implementation instructions**

1. Promote minimal pages to fixtures/dev and fixtures/controls, separate compiled roots from oracle/config. Create one booking table with rowheaders and one labelled group variant, unnamed duplicate Edit labels distinguished by row, initial body focus, keyboard focus indicators, named modal, first focusable Cancel. Use assets with identical observable semantics across paired builds except seeded callback.
2. Generate variants for reordered rows, changed names, duplicate row identity, missing button, never-open, never-close, removed trigger, confirmed alternative, pageerror, clean control. Keep original authored MIT assets and provenance in docs/FIXTURES.md. Use a hand-authored oracle test per variant independent of model/planner/production key interpreter.

**Expected behavior** Visually similar candidate/reference show intended seeded behavior under hand-played keys.

**Edge cases and failure behavior** Hidden dialog cannot count as visibly open; unremoved hidden opener and genuinely disconnected opener distinguished.

**Tests to implement** tests/browser/test_fixture_truth.py directly walks physical keys, records expected active node and lifecycle for every variant.

**Success criteria** Every authored variant has a stable manually established expected outcome across three resets.

**Verification commands or procedure** python -m pytest -q tests/browser/test_fixture_truth.py

**Expected artifacts** Private oracle matrix, versioned assets, fixture notes and traces.

**Failure and recovery** Repair misleading control pairs before use. Never tune expected labels to observed agent selection.

**Definition of done**

- [ ] Every authored variant has a stable manually established expected outcome across three resets.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 3.1 in PROGRESS.md.

#### Step 3.2 — Seal development and blind sets

**Priority and effort** P0, 1 h

**Objective** Prevent authoring shortcuts and post-selection.

**Prerequisites** 3.1.

**Implementation instructions**

1. Create cases/dev (two unscored reports), cases/heldout, cases/oracle, frozen manifest and hashes. Use six held-out reports and distinctions in VALIDATION.md. Hand-run truth first, freeze build/input/grammar/seed hashes and tag corpus commit locally before changing prompts.
2. Serve only one opaque asset root at a time; keep case IDs, paths, labels, fixture source and reference out of SDK inputs. Record known solo-author exposure and distinguish held-out-from-tuning from independently authored.

**Expected behavior** A changed asset or label invalidates freeze; reversing candidate/control is detectable.

**Edge cases and failure behavior** Reload/reshuffle without preserving semantic identity is a new case version.

**Tests to implement** tests/unit/test_corpus.py validates split disjointness, hashes, opaque projection and oracle cardinality.

**Success criteria** Exactly two dev and six held-out case IDs, all independently labelled; agent view has no arm/label/source/reference.

**Verification commands or procedure** python -m pytest -q tests/unit/test_corpus.py; inspect git diff of the frozen manifest.

**Expected artifacts** Corpus commit/hash, provenance and split manifest.

**Failure and recovery** Recut a version before tuning or explicitly label later changes exploratory.

**Definition of done**

- [ ] Exactly two dev and six held-out case IDs, all independently labelled; agent view has no arm/label/source/reference.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 3.2 in PROGRESS.md.

### Phase deliverables

Licensed fixture assets, oracle tests, frozen cases.

### Phase success criteria

All fixtures reach prescribed positive/control states or prescribed guard failures, blind input projection passes.

### Verification procedure

python -m pytest -q tests/browser/test_fixture_truth.py tests/unit/test_corpus.py

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block scored evaluation on leaked labels or incorrect ground truth. Record the decision and commit the verified slice.

## Phase 4 — Browser isolation, observation and keyboard interpreter

**Priority** P0 · **Estimated effort** 4.5 focused hours · **Prerequisite phases** 3 · **Critical path** yes

**Objective** Supply the same bounded physical actions and observations to exploration and verification.

**Starting conditions** Frozen fixtures, installed Chromium, feasibility keyboard trace.

### Implementation steps

#### Step 4.1 — Constrain asset serving and browser lifetime

**Priority and effort** P0, 1.5 h

**Objective** Ensure each interaction starts fresh and stays in the approved build.

**Prerequisites** 3.2.

**Implementation instructions**

1. Implement fixtures.snapshot, server.py and browser.py as specified in Architecture §10. Serve prevalidated immutable bytes on random loopback port; fixed origin/entry, CSP, MIME and length checks, no redirects or writes. Deny unregistered URLs. Start context routes before page creation; block WS/service workers and reject navigation, downloads, page errors or popups.
2. Single-thread Playwright worker via typed pipe, bounded reads, close page/context/browser/server in finally; check load event and visible main content within setup budget.

**Expected behavior** Two contexts see no shared cookies/storage and no external fetch can succeed.

**Edge cases and failure behavior** Crash, active frame, missing asset, stale server registry, changed root or sandbox failure aborts run.

**Tests to implement** tests/browser/test_isolation.py uses harmless loopback request recorder, two contexts, denied POST, redirect, WS and blocked popups, cancelled startup.

**Success criteria** No disallowed request reaches recorder, repeated teardown leaves no owned child/listener.

**Verification commands or procedure** python -m pytest -q tests/browser/test_isolation.py

**Expected artifacts** Snapshot server, isolation tests and cleanup receipts.

**Failure and recovery** Correct route/CSP before SDK use; restrict supported pages further if the boundary cannot be enforced.

**Definition of done**

- [ ] No disallowed request reaches recorder, repeated teardown leaves no owned child/listener.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 4.1 in PROGRESS.md.

#### Step 4.2 — Observe accessible identities and focus

**Priority and effort** P0, 1.5 h

**Objective** Match two identical buttons by their surrounding semantic evidence.

**Prerequisites** 4.1.

**Implementation instructions**

1. Implement observe.snapshot(page) and resolve(page,target) using Chromium AX role/name and exact scoped role locators per Contracts. Filter ignored, hidden, disabled action targets; record visibility/enabled separately. Cross-check activeElement and dialog containment via fixed read-only probes. Bound enumeration, cache stable snapshot pages/cursors; no ordinals in exported target.
2. Label ambiguous or ungroundable identity; finite AX scan (cap nodes at 2000, abort oversize). Maintain handle-based focus identities separate from persistent semantic descriptors.

**Expected behavior** ARIA-labelled icon button resolves even if text differs; Delta remains Delta after reorder.

**Edge cases and failure behavior** Two identical rowheaders request clarification, absent row returns missing; selected but unfocused returns focused=false.

**Tests to implement** tests/browser/test_observe.py for duplicates, hidden clone, aria-labelledby, reordered rows, remount, hidden dialog, pagination, stale token.

**Success criteria** Exact match/ambiguity/absent cases distinguish cleanly and no private source or hidden label appears in pages.

**Verification commands or procedure** python -m pytest -q tests/browser/test_observe.py

**Expected artifacts** Observer, resolver and sanitized sample pages.

**Failure and recovery** Compare browser AX node and Playwright counts; reject unsupported names/roles rather than guess.

**Definition of done**

- [ ] Exact match/ambiguity/absent cases distinguish cleanly and no private source or hidden label appears in pages.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 4.2 in PROGRESS.md.

#### Step 4.3 — Execute bounded keyboard paths

**Priority and effort** P0, 1.5 h

**Objective** Reach verified stages using physical keys.

**Prerequisites** 4.2.

**Implementation instructions**

1. Implement keyboard.execute and tab_until as in Contracts, with a typed prefix grammar; record before/after node and modal per physical key. Validate exact focus immediately before both activation points. Share reviewed pure Playwright helper semantics with future compiler.
2. Implement cycle detection on node identity+stage, hard physical/logical/time limits, and stage-fault precedence.

**Expected behavior** A reorder changes Tab count without changing selected row; partial prefixes can reveal an open dialog.

**Edge cases and failure behavior** Cannot activate off-target or press Escape before open. Repeated focus, pageerror, changed document or deadline produces structured failure.

**Tests to implement** tests/browser/test_keyboard.py exercises every key, prefix, off-target activation, duplicate labels, cycle and all caps.

**Success criteria** Trace contains actual key events and lifecycle guards; no mouse, locator.focus or model-JS path exists.

**Verification commands or procedure** python -m pytest -q tests/browser/test_keyboard.py

**Expected artifacts** Keyboard interpreter, trace vectors.

**Failure and recovery** Inspect exact trace and fix guard/action semantics in one place before exposing tools.

**Definition of done**

- [ ] Trace contains actual key events and lifecycle guards; no mouse, locator.focus or model-JS path exists.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 4.3 in PROGRESS.md.

### Phase deliverables

Local scoped worker, observer and tested key interpreter.

### Phase success criteria

Fresh authorized contexts, correct semantic identities, bounded navigation and demonstrable isolation.

### Verification procedure

python -m pytest -q tests/browser

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Block tools on unbounded actions, flaky identity or network leakage. Record the decision and commit the verified slice.

## Phase 5 — Expose and contain SDK browser tools

**Priority** P0 · **Estimated effort** 2.5 focused hours · **Prerequisite phases** 4 · **Critical path** yes

**Objective** Give the model enough information and exactly the effects it needs.

**Starting conditions** Safe browser worker and functioning real provider.

### Implementation steps

#### Step 5.1 — Register typed observation and prefix tools

**Priority and effort** P0, 1.25 h

**Objective** Adapt the browser pipe to verified OpenMinion interfaces.

**Prerequisites** 4.3, 1.2.

**Implementation instructions**

1. Implement tools.py with the two signatures, scope declarations, descriptions, cursor/byte limits and envelopes from Contracts. Capture explicit run capability in per-agent closures, keep annotations importable at module scope. Validate both directions and cumulative budgets in host; count failures as attempts. Bind receipt before dispatch and append completion after worker acknowledgment.
2. Implement sdk.py runtime factory using explicit config and decorated tools, finite timeout and clean exit. Compare actual provider payloads against declared shape on synthetic runs.

**Expected behavior** Describe returns a small typed page; try_path returns reached state from a fresh candidate-only context.

**Edge cases and failure behavior** Stale/foreign IDs, malformed nested actions, unsupported operations and truncated replies return short typed codes; no returning raw exception text.

**Tests to implement** tests/integration/test_tools.py for strict schemas, return-byte cap, independent contexts, try failure, one call logged twice only as distinct enter/exit events.

**Success criteria** Accepted tool outputs parse and cross-reference the correct snapshot; wrong-run tokens execute zero keys.

**Verification commands or procedure** python -m pytest -q tests/integration/test_tools.py

**Expected artifacts** Tools, factory, schema captures and tool receipts.

**Failure and recovery** Shrink page size or flatten documented application schema; preserve browser context and SDK ownership.

**Definition of done**

- [ ] Accepted tool outputs parse and cross-reference the correct snapshot; wrong-run tokens execute zero keys.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 5.1 in PROGRESS.md.

#### Step 5.2 — Prove exposure, approval and live execution

**Priority and effort** P0, 1.25 h

**Objective** Measure what policy and dispatch really permit.

**Prerequisites** 5.1 and enabled real profile.

**Implementation instructions**

1. Supply explicit [describe_controls,try_path], no forced interaction, unique empty worker storage. Map callback (name,args,approval_id) to preauthorized exact transient action after validating canonical args against scope and remaining budget; return false on unknown/stale/exception. Deny permanent grants. Body checks still apply when policy auto-allows.
2. Inspect actual provider-visible tools, runtime policy and effective tool dispatch with a harmless disallowed registered sentinel, unknown tool and direct-command-shaped *data*. If a stock operation is reachable, revise effective profile or isolate further and rerun before live page use. Capture separate provider request, policy outcome, body-start and body-end facts.

**Expected behavior** Real SDK invokes both tool bodies; denial never executes a body. Final prose cannot forge an enter/exit pair.

**Edge cases and failure behavior** Policy may omit callback; record path truthfully. Callback exceptions stop the action. Refuse unexpected stock dispatch even if hidden from prompt.

**Tests to implement** tests/integration/test_exposure.py offline policy controls and tests/live/test_browser_tools.py genuine model follows an observation with a valid candidate prefix.

**Success criteria** Two actual SDK tool completions, no unapproved effect, worker cleaned on success/exception/denial.

**Verification commands or procedure** Run `python -m pytest -q tests/integration/test_exposure.py` offline. Run `env FOCUSWITNESS_PHASE5_LIVE=1 python -m pytest -q -x --tb=short -m live_model tests/live/test_browser_tools.py` with the authorized Groq credential and project-local Chromium. The live suite includes one candidate prefix, the four Step 1.2 booking cases under final registration, and the withheld-observation control.

**Expected artifacts** Redacted tool inventory, approvals, body logs and provider evidence.

**Failure and recovery** Inspect tagged policy/profile and adapter; never widen to unrestricted tools for demo convenience.

**Definition of done**

- [ ] Two actual SDK tool completions, no unapproved effect, worker cleaned on success/exception/denial.
- [ ] Run the listed verification, inspect the actual output and attach the artifact references to 5.2 in PROGRESS.md.

### Phase deliverables

Scoped tools, measured effective exposure, live evidence.

### Phase success criteria

Real provider and both actual bodies linked by run; forbidden sentinel never executed.

### Verification procedure

Run both step suites and repeat 1.2 with the final registration method.

### Exit gate

**GO** when the phase criteria above have evidence and every P0 step is verified. **NO-GO** if any required observation, guard or result is missing. Any unconfined runtime capability blocks all later live runs; defer enhancements. Record the decision and commit the verified slice.
