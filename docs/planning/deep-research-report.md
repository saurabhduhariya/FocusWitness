# Prize-Oriented Research Report: Cortensor Hackathon #5 on DoraHacks

## Event verification and what actually matters

The DoraHacks URL you provided corresponds to **Cortensor Hackathon #5**, not a generic DoraHacks AI competition. Independent indexing of that exact URL identifies `dorahacks.io/hackathon/2418/detail` as Cortensor Hackathon #5, and Cortensor itself has repeatedly linked that exact DoraHacks page in its official hackathon updates. citeturn868917search0turn315226search1

As of **December 11, 2026**, the event is still open. Cortensor's current public schedule says the builder period runs from **October 16 through December 18, 2026**. Cortensor's December updates continue to call **December 18 the submission deadline**. An Eventbrite mirror displays the event ending December 19/20 depending on timezone presentation, while an older Cortensor documentation page still says the dates are TBD. The most recent sponsor communications should therefore be treated as the operative source: **build toward a December 18 submission deadline, not December 19 or 20**. citeturn315226search1turn931569search5turn931569search1turn931569search0

That gives you roughly **seven days from December 11**. This is important because the right strategy is not to build the most ambitious application imaginable; it is to build the strongest reproducible project you can completely prove within one week.

The published prize pool is modest but real: **$1,150 equivalent in $COR**, with five placement awards. First place is $500, second $300, third $200, fourth $100 and fifth $50. For each prize, the published terms say 50% is distributed as liquid $COR and 50% allocated to a designated Cortensor staking pool under the winner's address with a one-month lock. Cortensor also reserves discretion to leave prizes unawarded, split awards or alter placements. citeturn931569search0

I found **no verified separate prize tracks or sponsor bounties** for this event in the currently accessible official Cortensor material. The published structure is placement-based rather than a collection of sponsor tracks, so you should optimize for the overall judging criteria rather than trying to force a project into an unverified bounty. citeturn931569search0

The official October 7 hackathon documentation describes the required runtime as **OpenMinion 0.1**, while subsequent Cortensor announcements describe **PyClaw 0.1 as the primary builder surface** and current screening posts repeatedly say meaningful **"PyClaw / OpenMinion" integration** is required. This naming is genuinely inconsistent across their public materials. The safe interpretation is that this is **not a general-purpose AI hackathon**: meaningful use of the Cortensor agent runtime is functionally mandatory for qualification. Do not build an application in LangGraph, CrewAI or plain OpenAI APIs and add one superficial PyClaw call at the end. citeturn315226search0turn315226search1turn567932search4

Cortensor describes PyClaw as a **local-first agent runtime** that can consume Cortensor router surfaces. Its public direction includes agent execution, tools, permissions, state/memory, delegation, handoffs, recovery, approvals and runtime diagnostics. The current OpenMinion documentation, updated during the hackathon, lists public preview **0.1.25** and exposes a Python SDK with typed tools, scoped permissions, durable sessions, typed structured output, explicit provider and timeout failures, cancellation, approval history and bounded delegation. citeturn294851search0turn294851search5turn294851search7

The published judging rubric is unusually revealing:

| Official criterion | Weight |
|---|---:|
| Working functionality and useful outcome | 25% |
| Meaningful OpenMinion SDK usage | 20% |
| Reproducibility and demo quality | 20% |
| Building-block findings and improvement feedback | 25% |
| Relevance to Cortensor builder workflows | 10% |

Cortensor explicitly says reproducible bugs, fixes, reusable tools, tests, documentation improvements and useful Portal/Gemma testing may receive additional consideration. citeturn931569search0

The **25% assigned to runtime findings and improvement feedback changes the competition strategy completely**. A visually impressive consumer app that happens to call an LLM is poorly aligned. A smaller application that stresses PyClaw in a real workflow, exposes failure cases, measures them and contributes actionable findings is much better positioned. This inference is reinforced by Cortensor's current screening activity: submissions are being filtered for actual source code, meaningful PyClaw integration, real-model execution, reproducibility, correctness and failure handling. Simple API wrappers, prompt-only applications, scripted demonstrations and unsupported functionality claims have explicitly been rejected during screening. citeturn444275search5turn216404search10

Competition is already substantial. A December 8 Cortensor update reported **304 participating builders, 130 listed submissions and 22 projects on the initial technical shortlist**. Those shortlisted projects already span release engineering, reproduction tooling, documentation validation, memory reliability, monitoring, security, issue triage and agent verification. citeturn931569search5

The shortlist includes projects such as **Release Minion, repro-check, docsrun, AgentAmnesia, Cortensor Probe, Issue Radar, Release Sheriff, Patchbrief, Cortensor Router Doctor, CommitSeam, DocTwin, Minionbench Ops, Finding Triage Agent, OpenMinion Verifier and Cortensor Sentinel**. That makes generic "developer productivity agent", "issue agent", "release assistant", "agent monitor" or "AI verifier" ideas bad strategic choices now because the competition is already concentrated there. citeturn567932search1

The sponsor's recent messages are even more useful than the old rubric. Cortensor says it wants applications that create repeat usage, expose SDK/runtime/documentation gaps, produce useful bug reports or fixes, and eventually create sustained inference workloads through Portal and the Cortensor network. Current PyClaw development is specifically focused on **memory, scheduling, recovery, reflection, permissions, approval controls, runtime reliability and reducing unnecessary LLM calls**. citeturn567932search6turn294851search4turn294851search6

I found **no public list of named final judges** in the official hackathon materials accessible through search, so claiming preferences of individual judges would be speculation. The defensible approach is to optimize for the published rubric and Cortensor's current technical-screening statements, not imagined judge personalities. citeturn216404search0turn216404search2

The official hackathon requirements call for a public source repository, clear setup/run instructions, a description of the SDK workflow, a working example, a **1–5 minute demo video**, a "Building Blocks Tested" section explaining what worked and failed, and a "What We Learned" section with actionable product feedback. The documentation also says to submit project materials through a dedicated hackathon repository PR. citeturn444275search0

I found **no explicit hackathon-specific prohibition on using pre-existing open-source components**. The official terms instead require properly licensed code and data, disclosure of external dependencies and exclusion of secrets/private data from the public submission. However, the active screening policy clearly requires **substantive custom functionality beyond existing PyClaw/OpenMinion features**, so submitting a modified template or wrapper is unlikely to qualify. citeturn444275search0turn444275search5

Eligibility is partly governed by DoraHacks' general terms and partly by Cortensor's discretion. DoraHacks excludes certain sanctioned jurisdictions and people who legally cannot use the platform; minors have additional consent/supervision requirements. Cortensor's hackathon terms also say identity or eligibility verification may be required for prize distribution. I did not find a hackathon-specific public team-size limit in the accessible official material, so do not assume one. citeturn444275search6turn444275search0

## AccessFix AI: select, modify or reject?

**Reject the current AccessFix specification as-is. Select a substantially upgraded version of it.**

The social problem is legitimate and important. WCAG itself says accessibility evaluation requires a combination of automated testing and human evaluation, and W3C recommends usability testing involving people with disabilities. Automated tools can find many concrete defects but cannot establish full WCAG conformance. citeturn725125search0turn725125search14

The technical loop you proposed—Playwright → axe-core → identify source → patch → rebuild → rescan → retry → PR—is also naturally agentic. It exercises browsers, code inspection, tool execution, structured results, failures, retries and human approval, exactly the kinds of capabilities PyClaw is meant to support. That is a genuine strength relative to a chatbot or simple summarization agent. citeturn294851search5turn294851search6

The problem is **novelty**.

Your original idea is no longer differentiated enough in late 2026. There are already several public projects doing extremely similar things.

AccessPilot describes itself as an autonomous accessibility repair agent using **Playwright + axe-core**, mapping findings back to source, generating repairs, rescanning and stopping at a human review gate before push or PR. Its implementation includes a bounded repair loop, specialist LLM agents and deterministic safety guards. citeturn910239search0

Another public `a11y-agent` performs essentially the same closed-loop pattern: detect WCAG issues, generate fixes, re-audit, retry failures and report unresolved issues, with axe-core serving as an independent verifier. citeturn910239search1

A separate GitHub project called `a11y-agent` runs axe on pull requests and can invoke a Claude fixing agent that applies accessibility corrections to the branch, while preserving baselines and offering revert support. citeturn910239search2

GroundLogic's AccessibilityAI already advertises URL scanning, AI-generated WCAG remediation, re-verification and report generation, combining axe-core with visual analysis. citeturn910239search3

Deque itself now offers an **Axe MCP Server for AI coding agents**, allowing coding agents to scan rendered applications, obtain accessibility remediation guidance and apply or reject fixes. Its agent-facing toolkit explicitly documents an **analyze → remediate → verify** loop, including AI-assisted keyboard, modal and interactive-element tests. citeturn910239search7turn910239search8

There are also lightweight open-source competitors such as `a11y-fix`, which scans in a browser with axe-core, has Claude modify source code and rescans to prove whether the fixes worked. citeturn910239search10

So **"AI automatically fixes accessibility violations and reruns axe" is not a winning novelty claim**. Presenting it as such risks making the project look unaware of the existing ecosystem.

There is another important weakness. A reduction from, for example, **32 axe violations to 4** proves only that the code satisfies more of axe's machine-testable rules. It does **not** prove the website is accessible, WCAG-conformant or usable with assistive technology. W3C explicitly says conformance testing requires human evaluation as well as automation. citeturn725125search0turn725125search28

Some seemingly simple repairs are semantically dangerous. An AI can eliminate an `image-alt` violation by inventing technically valid but misleading alt text. It can eliminate a labeling violation using an inaccurate label. It can change colors until a numeric contrast threshold passes while breaking a design system. It can add ARIA that passes syntax tests but produces a poor screen-reader experience. These are precisely the cases where passing an automated checker is not equivalent to solving the user's problem, which is why W3C recommends manual and usability evaluation. citeturn725125search14turn725125search0

The winning direction is therefore not **AccessFix AI**.

It is:

> **A11yProof: a bounded autonomous accessibility repair agent that proves exactly what it fixed, tests behavior that static accessibility scanners miss, refuses unsafe semantic repairs, and turns every execution into a reproducible PyClaw reliability benchmark.**

That distinction matters.

The project should not claim "we make a website WCAG compliant." It should claim:

> **We autonomously repair machine-verifiable accessibility defects while producing evidence for every patch and explicitly separating remaining human-judgment issues.**

That is technically defensible and much more sophisticated.

## Candidate comparison

I evaluated four project directions against both the published Cortensor rubric and the competitive landscape. The first five dimensions below are derived directly from the official rubric; originality, deadline feasibility and competition exposure are strategic modifiers I added because they materially affect your realistic prize position. The weighting is therefore **my prize-optimization model, not Cortensor's official scoring formula**. The official rubric remains the authoritative judging framework. citeturn931569search0

| Candidate | Useful working outcome 20 | PyClaw depth 18 | Reproducibility/demo 15 | Runtime findings 17 | Ecosystem relevance 8 | Originality 8 | 7-day feasibility 7 | Competition risk 7 | Total /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A11yProof — verified accessibility repair** | 19 | 17 | 15 | 16 | 7 | 6 | 7 | 5 | **92** |
| PyClaw ChaosLab — fault-injection/repro minimizer | 13 | 18 | 15 | 17 | 8 | 7 | 6 | 2 | **86** |
| Agent Action Firewall — policy gate for risky tool calls | 16 | 18 | 13 | 15 | 8 | 6 | 6 | 3 | **85** |
| BrowserFlow Repair — autonomous Playwright test repair | 17 | 16 | 15 | 14 | 7 | 5 | 7 | 3 | **84** |

**PyClaw ChaosLab** would inject timeouts, malformed tool results, approval failures, context loss and provider errors into agent workflows, automatically minimize failing traces and output reproducible bug cases. This maps almost perfectly to Cortensor's stated desire for reproducible bugs and runtime improvement feedback. citeturn931569search0turn294851search6 The reason I would not choose it now is competitive concentration: `repro-check`, Minionbench Ops, Cortensor Probe and AgentAmnesia already occupy neighboring runtime-testing/reliability territory on the technical shortlist. citeturn567932search1

**Agent Action Firewall** would intercept risky tool calls and require policy approval or independent validation before executing destructive actions. PyClaw's permission, approval and audit capabilities make this technically attractive. citeturn294851search5turn294851search7 But the current shortlist already contains security and agent-verification projects such as Cortensor Sentinel and OpenMinion Verifier, while the runtime itself already has permission/approval mechanisms. citeturn567932search1 It risks looking like a feature wrapper rather than a novel application.

**BrowserFlow Repair** would autonomously repair broken Playwright workflows or frontend regressions. It would demo well and be highly reproducible, but it enters a crowded code-agent/testing category and overlaps release/reproduction projects already shortlisted. Cortensor has explicitly listed QA helpers and release assistants as obvious project examples, making this direction less surprising. citeturn315226search0turn567932search1

**A11yProof wins the comparison because it occupies a less crowded domain inside this particular hackathon while still exposing PyClaw to a hard, measurable coding-agent workflow.** None of the 22 publicly named shortlisted projects is primarily an accessibility remediation product. citeturn567932search1 This is an inference from the published shortlist, not evidence that no later accessibility submission exists.

A11yProof also has a powerful evaluation advantage: accessibility gives you an unusually strong combination of **machine-verifiable failures, semantic edge cases and behavioral browser tests**. That means you can demonstrate both where AI autonomy succeeds and where it correctly refuses to pretend it knows the answer.

## Recommended project: A11yProof

The core thesis should be:

> **Autonomous coding agents should not be trusted because they changed code; they should be trusted only when they can produce reproducible evidence that the change solved the intended problem without creating regressions. Accessibility is the ideal proving ground.**

That makes accessibility the real-world impact story **and** a research harness for PyClaw.

The target user is a maintainer of a React or HTML website who has limited accessibility expertise. They give A11yProof an authorized repository and a start command. The agent creates an isolated worktree or branch, launches the app, discovers configured routes, runs accessibility and behavioral tests, maps failures to source, generates bounded patches, verifies the result, retries only when the verifier provides new evidence, and produces a human-reviewable pull request.

The architecture should look like this conceptually:

```text
Repository
   ↓
Sandbox / Git worktree
   ↓
Build + Playwright browser
   ↓
Evidence Collector
   ├── axe-core WCAG findings
   ├── keyboard navigation tests
   ├── focus visibility / focus-order checks
   ├── basic functional smoke tests
   └── screenshots + DOM/source map
   ↓
PyClaw Planner
   ↓
Repair classification
   ├── mechanically safe → autonomous repair
   ├── semantic ambiguity → request/review gate
   └── unsupported/manual → defer honestly
   ↓
PyClaw Repair Agent
   ↓
patch
   ↓
Rebuild
   ↓
Independent verification
   ↓
Regression gate
   ├── improved → keep
   └── worse/no improvement → rollback + replan
   ↓
Evidence-bound repair receipt
   ↓
Human approval
   ↓
Draft PR
```

The **mechanically safe repair tier** should cover problems such as missing input-label associations when an explicit nearby label already exists, invalid ARIA attributes that can be deterministically corrected, empty accessible button names where visible button text exists, duplicate IDs, certain landmark errors, and contrast defects where your design-token constraints identify an allowed replacement.

The **semantic tier** should not silently invent meaning. Missing alt text for an editorial image, ambiguous button labels, heading restructuring that changes information hierarchy and descriptive link text can require contextual human judgment. Those cases should be presented as proposals rather than automatically merged. This restraint directly addresses W3C's requirement for human evaluation beyond automated checking. citeturn725125search0turn725125search14

Your biggest differentiator should be the **A11yProof Receipt**. Every accepted repair generates a machine-readable artifact containing the original commit, changed files, original violation IDs, affected DOM nodes, patch diff hash, before/after axe results, keyboard/behavioral checks, functional test result, retry count, model/tool trace IDs, unresolved/manual issues and final decision.

That turns the project from "AI wrote accessibility code" into **auditable autonomous repair**.

PyClaw should be visibly central rather than hidden behind FastAPI. Use the current SDK's typed tools and explicit risk metadata for operations such as `scan_accessibility`, `read_source`, `apply_patch`, `run_build`, `run_browser_test`, `git_diff`, `rollback_patch` and `prepare_pr`. OpenMinion's current Python SDK supports run-scoped decorated tools, structured output, explicit failure classes, sessions and bounded delegation, making these suitable native primitives rather than homemade orchestration. citeturn294851search7

Use **structured output** for the repair plan:

```text
ViolationPlan
rule_id
wcag_reference
affected_node
source_file
source_range
repair_class
confidence
requires_human_judgment
proposed_patch
verification_plan
```

Make the agent return that structure before it gets write permission. Then use a separate repair executor.

For delegation, one strong implementation is a bounded **diagnostician → repairer → verifier** workflow. The diagnostician may inspect source and produce plans but cannot write. The repairer receives permission to edit only the repository worktree. The verifier is prohibited from editing and independently executes the test suite. PyClaw/OpenMinion supports bounded child agents/handoffs and explicit tool exposure, which makes this division technically meaningful instead of theatrical multi-agent branding. citeturn294851search7

Do not create six or ten agents. Cortensor explicitly says complexity for its own sake is unnecessary and that a simple reliable agent can score well. citeturn315226search0

The second technical differentiator is **behavioral accessibility verification**. Axe should remain one verifier, but not the only verifier. Deque's own newer tooling now supplements automated scanning with guided keyboard, interactive-element and modal testing precisely because static scanning does not cover all meaningful accessibility behavior. citeturn725125search5turn910239search8

Implement three small deterministic Playwright behavioral checks:

1. **Keyboard reachability:** enumerate interactive controls and test whether expected controls can be reached with Tab/Shift+Tab.
2. **Focus visibility:** capture focused elements and test that focus is not programmatically hidden using known CSS patterns; treat uncertain cases as manual review rather than pretending this proves WCAG compliance.
3. **Dialog behavior:** for one supported dialog pattern, open the dialog, test initial focus, keyboard traversal and Escape/close behavior.

These checks are narrow enough to finish in a week and dramatically strengthen the demo.

The third differentiator is **PyClaw runtime evaluation**. Every repair run should record:

```text
task success/failure
number of model calls
number of tool calls
repair attempts
rollback count
invalid structured outputs
provider failures
timeouts
permission approvals
agent completion judged correct/incorrect
wall-clock duration
```

Then summarize what broke in PyClaw and what you changed or recommend. This is directly aligned with the official 25% "building-block findings and improvement feedback" criterion. citeturn931569search0

If you discover a genuine PyClaw bug, reduce it to a minimal reproduction and report it separately. Cortensor has repeatedly said reproducible bugs and targeted fixes are valuable hackathon outputs. citeturn931569search0turn567932search6

Portal integration is optional rather than mandatory. Cortensor explicitly says builders without Portal/Gemma access will not be penalized. citeturn315226search0 If you already have Portal access, run the same repair benchmark through a Cortensor-hosted model and report latency, tool-use reliability and success rate. Do **not** risk the core demo depending on limited Portal capacity.

## Evaluation, dataset and seven-day build plan

A hackathon claim such as "we reduced 32 violations to 4" is weak unless those numbers come from committed, reproducible test fixtures. Cortensor's screening team is explicitly checking whether project claims match actual source and real execution. citeturn216404search9

Build a small **A11yRepairBench** inside the repository.

Use three sources of fixtures. First, create **12–20 deliberately broken HTML/React components** where you know the intended repair. Second, use W3C's **Before and After Demonstration**, which provides an inaccessible website and a retrofitted accessible version specifically for accessibility education and testing. citeturn376365search0turn376365search12 Third, use relevant W3C ACT rule test cases; W3C publishes passed, failed and inapplicable test cases specifically so accessibility testing methodologies and tools can consume them consistently. citeturn376365search1turn376365search5

Your primary metrics should be:

| Metric | Definition |
|---|---|
| Repair success rate | Known repairable fixtures solved / attempted |
| Verified issue reduction | Before vs after axe rule instances |
| Regression rate | Accepted patches introducing new axe or functional failures |
| Behavioral-test success | Keyboard/dialog fixtures fixed correctly |
| Semantic overreach rate | Ambiguous cases modified when they should have been deferred |
| First-pass repair rate | Successful repairs without retry |
| Mean repair attempts | Attempts per accepted patch |
| Runtime reliability | PyClaw runs reaching verified terminal state |
| Reproducibility | Identical fixture result across three fresh runs |
| Human-review precision | Percentage of deferred/manual flags that genuinely require judgment |

A very strong result is not "100% fixed."

A stronger result would look like:

> 18 repairable fixtures; 15 verified repairs; zero functional regressions; 3 semantic cases correctly deferred; all results reproduced three times from a clean checkout.

That demonstrates judgment, not marketing.

For the remaining seven days, I would use this schedule assuming one builder:

| Date | Deliverable |
|---|---|
| **Dec 11** | Install current PyClaw/OpenMinion SDK; prove one typed custom-tool call; create repo, worktree sandbox and one fixture. |
| **Dec 12** | Build Playwright + axe scanning pipeline; serialize deterministic finding format; add 8–10 fixtures. |
| **Dec 13** | Implement source-context extraction, structured repair plan and isolated patch application. |
| **Dec 14** | Complete rebuild → rescan → rollback/retry loop; add functional regression tests. |
| **Dec 15** | Add keyboard and dialog behavioral checks; classify safe vs semantic repairs. |
| **Dec 16** | Build A11yProof Receipt, benchmark runner, charts/report and minimal UI/CLI; run repeated evaluations. |
| **Dec 17** | Freeze features; reproduce from a clean machine/environment; write Building Blocks Tested + What We Learned; file any genuine PyClaw issues. |
| **Dec 18** | Record 1–5 minute demo, final README, architecture diagram, submission materials and submit well before the published deadline. |

Do not spend two days building a React dashboard. Cortensor's own hackathon instructions say a polished frontend is unnecessary. citeturn315226search0 A CLI plus a small before/after viewer is enough.

The demo should have one preselected deterministic repository so network problems or unexpected websites cannot destroy your presentation.

A good 4-minute demo sequence is:

**0:00–0:30 — Problem.** Show a broken form that visually works but has missing labels, poor focus behavior and another deterministic issue.

**0:30–1:00 — Evidence.** Run A11yProof. Show axe findings and keyboard failure, then show the agent mapping them to source.

**1:00–2:00 — Autonomous repair.** Show PyClaw producing a typed repair plan, requesting the permitted write action, patching the branch and rebuilding.

**2:00–2:40 — Independent verification.** Run the verifier. Show axe reduction, keyboard success, passing application tests and the exact patch receipt.

**2:40–3:15 — Controlled failure.** Give the agent an image whose meaning cannot be inferred safely. Show it **refusing to invent alt text**, putting the issue into the manual-review queue. This may impress more than another successful fix because it demonstrates you understand accessibility and autonomous-agent safety.

**3:15–4:00 — PyClaw contribution.** Show benchmark results, runtime statistics, any reproducible PyClaw problem discovered and your proposed fix or documentation improvement.

The fallback demo should be entirely local. Store your fixture application, expected baseline and recorded successful output in the repo. If external model/network inference is unavailable during judging, you can still demonstrate the previously recorded run and run all deterministic verification locally. Do not fake an agent execution; clearly distinguish a recorded real run from live deterministic verification.

Security boundaries matter. The repository must be treated as untrusted code: `npm install`, build scripts and arbitrary project scripts can execute malicious commands. For a hackathon MVP, only run **your own authorized fixture repositories** inside a disposable container or isolated worktree. Do not advertise arbitrary public-repository execution as safe. Any GitHub token should be scoped to the target repository, and the application should create draft PRs rather than merge changes automatically.

Similarly, browser scanning arbitrary URLs can expose the agent to prompt injection embedded in page content. Treat browser page text as data, not system instructions. The repair model should receive only bounded source and accessibility evidence rather than unconstrained page-generated instructions.

## How to pitch it and whether it has a real prize case

The weakest pitch would be:

> "Accessibility is important, so we built an AI agent that fixes accessibility."

That sounds like dozens of existing tools.

The pitch should instead be:

> **AI coding agents are becoming capable of changing entire repositories, but successful code execution is not evidence of correctness. A11yProof gives PyClaw a hard real-world autonomy test: inspect a web application, repair accessibility defects, prove the repair in an independent browser, roll back regressions and refuse changes that require human judgment. Every run produces a reproducible evidence receipt and feeds reliability findings back into PyClaw.**

Then accessibility becomes both the impact domain and the technical benchmark.

That story matches the current competition unusually well because Cortensor is explicitly asking builders to exercise PyClaw's runtime under real application workloads, expose rough edges, demonstrate reproducibility and provide actionable feedback. citeturn315226search1turn931569search0

Your strongest judging argument is not that autonomous accessibility repair has never existed; that would be false given AccessPilot, Deque's Axe MCP tooling and multiple open-source repair agents. citeturn910239search0turn910239search7turn910239search10

Your argument is that **existing repair systems show the category is useful, while A11yProof explores a narrower gap: evidence-bound autonomous repair, behavioral verification, explicit semantic refusal and PyClaw runtime measurement in one reproducible workflow.**

Before submitting, I would use five hard go/no-go tests:

- A completely fresh clone must install and execute the benchmark from the README without hand-editing source files.
- At least one repair must visibly require real PyClaw model reasoning rather than a predetermined replacement rule.
- At least one ambiguous accessibility case must be deferred instead of falsely "fixed."
- Every accepted patch must pass accessibility re-scan **and** application regression checks, with failed attempts rolled back.
- Your README must contain actual measured benchmark numbers, exact model/runtime versions, known failures, dependency licenses, and concrete PyClaw feedback; remove every hypothetical metric.

If any of those fail on December 17, cut features until all five pass.

The likely judge objection will be: **"Isn't this just axe-core plus an LLM?"**

Your answer should be demonstrated, not verbal: axe discovers some defects, but PyClaw must map rendered evidence to repository source, decide whether a repair is safe, execute through permissioned tools, recover from failed patches, call independent behavioral verifiers, preserve evidence across attempts and stop when the problem requires human judgment. PyClaw is orchestrating the reliability boundary rather than serving as a text-generation API. Its current runtime is explicitly designed around tools, permissions, sessions, delegation, recovery, approvals and diagnostics. citeturn294851search5turn294851search7

Another objection will be: **"Does passing axe mean the website is accessible?"**

The correct answer is **no**. W3C states that WCAG evaluation combines automation and human evaluation. A11yProof therefore labels its output as automated repair evidence, not a WCAG compliance certificate, and explicitly surfaces remaining manual checks. citeturn725125search0

Another objection will be: **"Why should Cortensor care about accessibility tooling?"**

Because the application is simultaneously a **PyClaw reliability workload**. It exercises tool execution, browser interaction, repository editing, permissions, structured output, retries, recovery, verification and bounded autonomy while generating reproducible failures that can feed directly into the runtime's development. Those are exactly the kinds of runtime behaviors Cortensor says it is trying to learn from during Hackathon #5. citeturn315226search1turn567932search6

My final decision is therefore:

**Do not submit the original AccessFix AI specification unchanged.**

**Build A11yProof, the verified version of AccessFix.**

Its realistic advantage is not that the underlying idea is unprecedented—it is not. Its advantage is that, among the publicly announced qualified Hackathon #5 projects, it occupies an underrepresented problem domain while naturally satisfying nearly every high-value judging behavior: useful outcome, meaningful PyClaw runtime usage, objective verification, reproducibility, failure handling and actionable framework feedback. citeturn567932search1turn931569search0

No evidence supports claiming that any project "must win." With five prize positions, a large submission pool and discretionary judging, such a guarantee would be dishonest. citeturn931569search0turn931569search5 But based on the verified rubric, current shortlist composition, sponsor statements, current PyClaw priorities and the competitive accessibility landscape, **A11yProof is the strongest project direction I would choose for the remaining week**.