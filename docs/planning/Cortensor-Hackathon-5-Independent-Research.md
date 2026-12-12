# Cortensor Hackathon #5 · Independent prize strategy

**Research date:** 11 December 2026. **Decision horizon:** one solo builder starting now. **Evidence cutoff for time calculations:** 15:12 UTC / 20:42 IST. Estimates describe focused development hours, not the participant's experience or availability.

## 1. Executive summary and final project recommendation

**Build FocusWitness.** A tester reports, “When I close the editor for the second booking, my keyboard takes me back to the first booking.” FocusWitness turns that report into a small browser test. It shows exactly where focus went, runs the same test against a working version, and hands the maintainer a regression test they can keep. If two controls fit the report or the browser never reaches the dialog, it says what information is missing. A purported bug that a judge can make disappear and reappear is a memorable four-minute demonstration.

**Why this project earns the week.** The strongest part of the accessibility proposal is the user's observable problem. The weakest is asking an alpha coding agent to locate, edit and rebuild arbitrary applications, then establish that its own repair was appropriate. Stop one step earlier. Solve the handoff from a human report to a trustworthy failing test. Keep a human-confirmed expectation fixed while the agent finds the actions that reach the reported state. Ship the resulting test and a small set of blind cases as reusable engineering work. This targets both 25% categories and makes the 20% reproducibility category unusually easy to inspect. A real multiple-trigger focus report, an independent maintainer request for keyboard regression specs, and the ecosystem's own GraphFakos browser tests establish demand for the *output*. Demand for this particular agent still needs demonstration. [Radix issue][radix] · [OneTimeSecret issue][ots] · [GraphFakos test source][gf-tests] · [Official rubric][rules]

**What changed the recommendation.** OpenMinion **0.1.26** was released December 10. Both reports used 0.1.25 as current. Cortensor's final-week update reports **26** initially qualified, four more from 34 reviewed, and gives December 9 participation as **321 builders / 144 submissions**. Public code shows entrants already testing runtime upgrades across two copies of an agent, recording and replaying provider calls, writing tests from specifications, and gating Portal configuration changes. “Benchmark six features”, “publish a plugin”, “provide receipts” and even “check a failing test against fixed code” already have competition. The differentiator must be a useful result in a particular workflow. [Release][pypi] · [Organizer final-week update, mirrored][week] · [THESEUS][pr162] · [Cassette][pr151] · [MinionTest][pr141] · [Readiness Copilot][pr166]

**Event status:** open according to the organizer's December 11 update, through **December 18, Pacific Time**, confirmed by its live GitBook. The best independently corroborated clock time is **December 18, 23:59 UTC−8 = December 19, 07:59 UTC = December 19, 13:29 IST**. The minute is from an indexed event record. The live DoraHacks page could not be read directly. That gives **7 days 16 hours 47 minutes** at the stated cutoff, conditional on that timestamp. Plan to submit **December 17 by 18:00 UTC / 23:30 IST**, leaving 37 hours 59 minutes against the indexed time. Do not spend that reserve on extra features. [Official timeline][live] · [Organizer schedule][launch] · [Deadline index, row 79][clock] · [Event portal][dora]

**Decision confidence:** moderate. The event and release evidence are strong. A high-quality solo entry is plausible if the first real model can inspect browser evidence and independently choose a valid path on day one. There are no measured FocusWitness results, verified prize odds, or complete public leaderboard. Strong entries already have weeks of evidence. This recommendation maximizes the quality of the evidence a new entrant can realistically produce.

## 2. Verified hackathon rules and judging criteria

| Item | What can be established | Build or submission consequence |
|---|---|---|
| Event and dates | Cortensor’s current GitBook confirms October 16–December 18, 2026 in Pacific Time and refers to DoraHacks for the exact clock time. The October 7 docs-v2 copy still has placeholder dates. Eventbrite displays the end of an event listing across December 19/20 depending on presentation. No organizer extension surfaced. [Current GitBook][live] · [Launch][launch] · [Older rule page][rules] · [Eventbrite][eventbrite] | Use the organizer's submission date and the earlier internal deadline. Immediately inspect the authenticated DoraHacks countdown and save the timezone before relying on the last day. |
| Core entry | Build one repeatable useful agent workflow using the OpenMinion 0.1 Python SDK in its runtime. Show a real model completing work. AI-assisted development is permitted and the builder must be able to explain it. [Rules][rules] | Record executable code, model identity and tool actions. A canned output or echo-only demo cannot establish the requirement. |
| Eligibility | Public material contemplates individuals and teams, one payout recipient per winning project, with possible identity/eligibility checks. No independently verified #5-specific team cap, degree, residency, fee, or minimum number of commits. Platform terms exclude certain jurisdictions and individuals, prohibit registration under 13, or under 16 for UK/EU residents, and require guardian permission and supervision for eligible minors. [Rules][rules] · [DoraHacks terms, Eligibility][terms] | Check the entrant's situation against the terms and live form. Restrictions on grant *donations* are a separate provision. |
| Ecosystem access | Portal is explicitly optional with limited capacity. Gemma4 needs team coordination. No access penalty. A real local or supported third-party model can be used. No confirmed onboarding time, free allocation, network session, or fee schedule for this participant. [Rules][rules] · [Portal][portal] | A local model still needs compatible hardware, weights and a working tool path. Use synthetic **inputs** and local test doubles for CI. A simulated network provides evidence only about client behavior. |
| Participation | Official instructions include fork/clone/star OpenMinion, follow OpenMinion and Cortensor on GitHub and X, and submit a PR and demo. Host links the Discord for coordination. The rule page leaves the PR destination to a later announcement. Many actual #5 submissions target `cortensor/community-projects`. [Rules][rules] · [Registry][community] · [Example submission][pr164] | Prepare both the community PR and DoraHacks BUIDL. Use the logged-in listing for final fields and any channel instructions. A public demo posted to Discord may help discovery. I did not verify it as a #5 eligibility condition. |
| Repository and demo | Public source, install/run README, explanation of SDK workflow, working example, **1–5 minute video**, a building-block test note and actionable learning note. License code/data properly, document dependencies and exclude credentials/private data. [Rules][rules] | The rule page specifies content. The notes can be named files for easy discovery. A polished frontend, hosted deployment and multiple agents are optional. |
| Registry conventions | Community README expects `apps/`, `tools/` or `infras/`, README, STATUS, RELEASE, shared MIT terms, ownership metadata in `PROJECTS.yml`, and developer-branch → main PR workflow. Root registry file returned 404 on the checked main. An entrant independently notes this and includes app-local metadata. [Registry README][community] · [PR #155](https://github.com/cortensor/community-projects/pull/155) | Use MIT for original app code in this repo, retain third-party notices, add app-local metadata and update root registry if present at submission. No evidence that every dependency or independent source repo must be MIT. |
| Timing, awards and other terms | No verified final judging date, judge roster, conversion price/time, exact payout date, pool address, or universal rule on prior code. No verified separate fixed sponsor track. [Rules][rules] | Disclose prior components and original work. Do not budget around token liquidity or assume bonus cash. |

| Official placement | $COR equivalent total (USD value) | Liquid / one-month locked in designated staking pool |
|---|---:|---:|
| First | $500 | $250 / $250 |
| Second | $300 | $150 / $150 |
| Third | $200 | $100 / $100 |
| Fourth | $100 | $50 / $50 |
| Fifth | $50 | $25 / $25 |

The proposed pool totals **$1,150 equivalent**. Cortensor can leave tiers empty, change placement, split or tie awards, recognize an honorable mention, or award a separate discretionary contributor grant. I found no fixed grant amount or right to a monthly payment for #5. Prize terms belong to Cortensor. OpenMinion offers no staking program of its own. [Official prize terms][rules]

| Official criterion | Weight | Evidence a judge could actually inspect in the selected project |
|---|---:|---|
| Working functionality and useful outcome | 25% | A tester's complaint becomes a runnable test that identifies which control incorrectly received focus. |
| Meaningful OpenMinion SDK usage | 20% | A real agent requests a scoped browser observation, revises its navigation after seeing the actual controls, and returns a validated plan. |
| Reproducibility and demo quality | 20% | Fresh judge run, pinned browser, two controls, machine-readable reason, genuine model execution on video. |
| Building-block findings and improvement feedback | 25% | A versioned experiment shows where model/tool grounding, validation and errors succeed or fail, with minimal fixtures and actionable suggestions. |
| Relevance to Cortensor builder workflows | 10% | A reusable browser-tool example, fixture suite for evaluating agent behavior, and a plausible adopter among ecosystem UI maintainers. A tested ecosystem example would strengthen this row. |

Bonus consideration covers useful testing, reusable work and genuine findings, including Portal/Gemma4 where available. Sponsor commentary prioritizes impact and reproducibility over issue volume. Use the host’s current GitBook for bonus mechanics; it supersedes the less detailed October copy on this point. A submission PR containing the app and an upstream SDK fix PR are separate actions. The latter is a potential bonus. The current organizer GitBook resolves the discrepancy between the reports. For the **specific bug-fix bonus**, an original reproducible report must be acknowledged, the team must confirm the fix is in scope, and the entrant must submit and link a substantive fix PR. A report alone is ineligible for this bonus. The PR may be considered before merge, with a later dev merge possible. No extra prize is guaranteed. The broader 25% findings criterion remains available without a fix PR. [Current bonus rules][live] · [Older rubric][rules] · [Organizer clarification][bonus] · [Competition listing mirror][comphub]

## 3. Critical audit of both previous research reports

R1 is the supplied `deep-research-report.md` (A11yProof). R2 is `DoraHacks 2418 Winning Project Strategy.txt` (CorgentPrism). Confidence rates the conclusion in the last two columns. “Not addressed” expresses the scope of a report. R1's opaque search references and R2's `unknown_url` for its modeling claims make several numbers impossible to audit from the files alone.

| Major claim | R1 | R2 | Independently checked evidence | Conclusion | Confidence |
|---|---|---|---|---|---|
| Deadline | December 18, about a week | Exact Pacific minute and countdown | Current organizer GitBook gives the date and Pacific timezone, external snapshot gives 07:59Z Dec 19. [GitBook][live] [Launch][launch] · [Index][clock] | Date is strong. R2's conversion is right conditional on the timestamp. Its countdown expired as soon as it was written. | High date / medium minute |
| Field strength | 304/130/22 | 185–186 participants, ~89.4 leading score | Final-week organizer update gives Dec 9 counts and 26 qualified. [Update][week] | Both snapshots are stale for this decision. Neither a screening fraction nor a score is an entrant's chance of winning. | High |
| SDK identity | Branding ambiguous, calls for PyClaw/OpenMinion | PyClaw wording itself forfeits 45% | Official event links OpenMinion, sponsor calls builder surface PyClaw, current entrant uses both names and pins the package. [Rules][rules] · [Launch][launch] · [Night Shift][pr163] | Check actual imports and execution. Unrelated packages named PyClaw do not establish qualifying use. No automatic 45-point deduction is published. | High |
| Current wheel | 0.1.25 | Mandates pinning 0.1.25 | PyPI publishes 0.1.26 on Dec 10. Official mandate is a release **line**. [PyPI][pypi] · [Rules][rules] | Both missed the new release. Use 0.1.26 for the new project, 0.1.25 for historical contrasts only. | High |
| SDK breadth | Suggests scoped agents, says complexity optional | “10–16” surfaces needed, aims to exceed 14 | Rubric rewards meaningful use, explicitly allows small projects. [Rules][rules] | One necessary agent-tool feedback loop beats unused surfaces. There is no feature threshold. | High |
| Social impact | Useful visibility for accessibility | Essentially irrelevant without network integration | Practical outcomes carry 25%; a QA helper is a sponsor example; network is optional. [Rules][rules] | Genuine user value matters. No special impact prize or intrinsic advantage for disability-related branding. | High |
| AccessFix's novelty | Raw loop crowded, proposes behavioral checks and receipts | Even pivot redundant | AccessPilot already advertises keyboard tests and source repair. Deque has guided modal checks. Navigation-trace research exists. [AccessPilot][accesspilot] · [Deque][deque] · [A11yLTLNav][nav] | Neither “we also test keyboards” nor an audit receipt establishes a new product. Narrow the useful output and demonstrate it against alternatives. | High |
| Reparability | Bounded code edits, 12–20 components, behavior + receipts + draft PR | Static-page study rules out repair agents | Single-model study finds real improvement, limited complete resolution and costly iteration. Task distribution is different. [Oyelayo et al.][repair] | R2 overgeneralizes. R1 underprices source mapping, semantic validity and regressions. A worktree isolates changes, not untrusted build scripts. | High for scope, medium for effort |
| Certifying accessibility | Warns against claims of WCAG compliance | Cites regulatory case, coverage and rework statistics | APG describes contextual exceptions on focus return. FTC order concerns the vendor's own marketing. [APG][apg] · [FTC order](https://www.ftc.gov/news-events/news/press-releases/2025/04/ftc-approves-final-order-requiring-accessibe-pay-1-million) | Test a specific observable behavior. Vendor audit percentages vary with denominator and do not predict this app's effects. | High |
| Hosted inference and privacy | Portal optional | Optional key, yet design's headline relies on three remote rails | Portal docs distinguish hosted chat from router protocols; privacy docs distinguish policy, encrypted blobs, allowed miners and later TEE. [Portal][portal] · [Private inference][private] | Local model plus simulator can qualify for general app judging. Neither can establish a live encrypted miner run or deployed v3 validation. | High |
| CorgentPrism originality | Not addressed | Four “open frontiers” and first cross-package integration | CorDoctor and Cortensor Bridge already combine PoI, plugins and remediation. GraphFakos has first-party adapters. [CorDoctor][pr144] · [Bridge][pr139] · [GraphFakos][gf] | No defensible “first” finding. Distinct real private dispatch could matter, but access and correct threat model dominate feasibility. | High for overlap / low for exclusivity |
| PortalBench's empirical basis | Flags nearby benchmark competitors | 8× calls and 43,301 bytes treated as general targets, 3.5–4.5 days | Specific version/model/turn observations, other entrants already contribute probes and compact or replay paths. [Prompt Shield][pr107] · [Triage Minion][pr160] · [Route Bench][pr98] · [Cassette][pr151] | “Eight requests on one turn” needs a baseline before it means “8× overhead”. A shorter prompt can reduce success or suppress required tools. | High |
| Sponsor preference | Runtime workload and feedback over polish | Future infrastructure milestones predict today's winner | Organizer separates current PyClaw adoption from future Portal demand. Official score for relevance is 10%. [Sponsor][week] · [Rules][rules] | Optimize current rubric. A simulation of future network demand has weak evidentiary value. | High |
| Upstream work | Genuine bugs welcome | Acknowledged fix practically necessary, expects one or two on schedule | R2 is right about the special bonus process. For general contributions the guide accepts reports alone. Published .26 includes genuine fixes. [Current bug-fix bonus][live] [#810][fix810] · [#405][fix405] · [Contributing][contrib] · [Bonus][bonus] | A useful fix is compelling evidence. There is no winner sample supporting causation and maintainer response is outside the builder's schedule. | High |
| Upstream issue IDs and status | Little detail | Treats #1039 as Ollama schema propagation; #974 listed as issue/PR | #1039 actually concerns MemoryBundle JSON. #1024 is the Ollama issue. #974 merged Dec 4. [#1039](https://github.com/OpenMinion/openminion/pull/1039) · [#1024](https://github.com/OpenMinion/openminion/issues/1024) · [#974](https://github.com/OpenMinion/openminion/pull/974) | Recheck original records and release changelog before scoping a contribution. Even an open issue may await release verification. | High |
| Submission packaging | Public license, PR, video | MIT, zero-key suite under 30 seconds, Discord post called compulsory | Shared repo has MIT/metadata conventions, event asks for reproducibility and video. Repo structure and event eligibility come from different sources. [Registry][community] · [Rules][rules] | Use offline checks. A universal 30-second rule, exact filenames for feedback, mandatory Discord post and universal MIT dependency rule are unverified. | High |
| Scores, time and financial value | A11yProof 92/100 using a reweighted rubric | 23.8, 67.0, 89.4, 93.9, 95.2 and exact days; token-market extrapolation | Published rubric specifies weights only. Staking terms fixed in outline, actual token price and future grants uncertain. [Rules][rules] | Discard both numerical rankings. R2's 23.8 to 95.2 spread describes its assumptions. A first-place award is $500 equivalent *per project*, only half liquid upfront. | High |
| Historical #4 outcome | No strong inference | Claims no qualifying entry, uses it to justify #5 fix PR | #4 brief documents discretion and a different network-centric task. Its DoraHacks winner page was inaccessible here. [#4 brief][h4] · [Results page][h4winner] | Treat R2's quote as unverified, even if accurate it cannot establish an upstream requirement for #5. | High on inference, low on historical result |


## 4. Organizer priorities and ecosystem analysis

**Verified preference.** Cortensor is recruiting external builders to exercise a public-preview runtime with real applications. The organizer says it inspects implementation, real-model execution, evidence that the claimed outcome happened, handling of incomplete results and reproducibility. Earlier screening commentary identifies prompt wrappers, scripted demonstrations and deterministic fallbacks presented as model successes as recurring reasons for failing screening. In its final-week post it explicitly asks for correctness over feature count. Four of the latest 34 reviewed advanced. That is a description of one batch. It cannot be turned into an individual probability of a prize. [Screening commentary][screen] · [Final-week update][week]

**What maintainers are shipping.** The December release changes how a resumed agent picks its thread, how approval events appear in timelines, how identical shared tools are registered, how MCP metadata describes effects, and how accurately setup describes local model readiness. Its public compatibility contract and application guide separate user-owned business records from runtime state. The December 11 dev head adds documentation about who owns the SDK runtime and CLI daemon lifecycle. These are concrete signals of developer problems around embedding the runtime in another application. An installable example that distinguishes a successful SDK return from a successful business outcome would exercise active engineering concerns. [Release changelog][change] · [Application guide][appguide] · [December 11 commit][devhead]

**Strategic interpretation.** A maintainer has two reasons to recommend a project after the event: its artifact helps another person, and its engineering findings improve a part of the SDK. A small, real QA application can do both. Test corpora and narrow reproducible workflows are likely more reusable than a custom dashboard. A deployed recurring integration is stronger adoption evidence still, as Night Shift illustrates. There is no evidence of an intrinsic preference for accessibility, consumer vs developer interfaces, commercial revenue, a particular model, or maximizing SDK calls. Immediate developer adoption and empirical testing have direct support. Eventual Portal utilization is a longer-term goal. Social impact earns its weight by delivering a useful result. [Organizer growth rationale][growth] · [Night Shift field report][nightfield] · [Rubric][rules]

**Historical evidence has limits.** Earlier rounds asked for different things. #1 emphasized public working demos and Cortensor integration. #3 described possible ongoing support. #4 explicitly pursued delegation and network execution. I searched sponsor docs, winner pages, organizer posts and indexed participant records. I could not independently establish a placement-by-placement winner list, verified grant recipients or amounts paid, or individualized #4 rejection rationales. The existence of a grant program and a participant's “shipped” claim are insufficient evidence of payment. The #5 shortlist, early screening reasons and actual merged SDK changes are the better evidence for this decision. [#1 archive][h1] · [#3 program][h3] · [#4 brief][h4] · [#4 winner page][h4winner]

## 5. Competitive intelligence

**Coverage.** I searched DoraHacks, sponsor posts and their public mirrors, GitHub submission PRs, standalone entrant repositories, SDK issues and fixes, and public video listings and entrant-linked demonstrations. The most productive source was a GitHub search for community-projects PRs created October 16–December 11 inclusive. It returned **75 submission records, #91–#166 except #113**, through the research cutoff. I compared titles and submission descriptions across this set, then inspected selected source, tests, findings, evidence files and upstream records. The searchable inventory below links every PR. It counts records, not unique people, qualified entries, or every DoraHacks BUIDL. Video links are evidence of published materials, not independent verification of their runtime. No access to private Discord, organizer review notes, hidden submissions or live competitor credentials. [PR search][prsearch] · [DoraHacks builds][builds]

Cortensor also preserves earlier examples including Claim Check Oracle, Watcher Bot and Research Summarizer in its official catalog. Some original demos are archived. That is documented recognition of the work; the catalog does not assign it a prize tier or prove a maintenance grant. [Organizer app archive](https://docs-v2.cortensor.network/ecosystem/hackathon-apps/)

**Who has already advanced.** The sponsor's named 22-entry list includes Release Minion, repro-check, docsrun, AgentAmnesia, Cortensor Probe, Issue Radar, Release Sheriff, Patchbrief, Cortensor Router Doctor, CommitSeam, DocTwin, Minionbench Ops, Finding Triage Agent, Cortensor OpenMinion Verifier, FeedWatch, Daily Financial Agent, Cortensor Sentinel, Bounty Scout (SC0d3r), ADRS, Go-Live Gate, Airdrop Scout and MinionProbe. The organizer identifies all four further qualifiers by BUIDL ID: [54032, Night Shift](https://dorahacks.io/build/54032), [53968](https://dorahacks.io/build/53968), [53874](https://dorahacks.io/build/53874), and [53795](https://dorahacks.io/build/53795). Night Shift’s submission PR independently matches its ID. I could not verify names for the other three from the accessible pages. This brings the total to 26. Similarly named BUIDLs and similarly named PRs should not be merged by title alone. [Named organizer list][shortlist] · [Final-week update][week]

### Competitors most likely to change this decision

All test counts, model measurements, judgments about completed runs and operational histories below are **entrant-reported**, unless the cell specifically identifies a source file or an upstream merge. No competitor suite was executed during this investigation. The last column is strategic interpretation, not a judge's score.

| Project and workflow | SDK, completion, reproducibility, Cortensor and upstream evidence | Why it matters, and where comparison is limited |
|---|---|---|
| **Night Shift** — daily network report and node watch | Agent drafts from stored readings, verifier subagent, gated publication, SQLite and recovery. Public field diary describes a week of unattended operation, 215 tests, daily Portal probes and failures/fallbacks. Test source distinguishes template output from model output. #983 shipped in .26 per release notes. [PR][pr163] · [Field report][nightfield] · [Verifier tests][nighttests] | Strongest adoption comparator. A single video cannot match lived operational history. Its fallback and latency record make the evidence stronger. Its long service path is harder for a judge to independently replicate. |
| **THESEUS: The Kitchen** — carries a persistent agent across runtime upgrades | Copies a snapshot, continues control and upgrade branches, compares world state. Reports 21 Ollama runs and a temperature finding #1081. Actual submitted assertions distinguish snapshot integrity from behavioral outcomes. [PR][pr162] · [Assertion artifact][thesevidence] | Strongest experimental-design comparator. Synthetic kitchen semantics limit direct end-user utility but constitute a meaningful controlled workload. No Portal needed. |
| **DocTwin** — maintains translated SDK documentation | Gates code blocks and reviews sections with a subagent. Published findings record a completed two-agent oss-20b sync, three stalled Gemma4 attempts, and actual replay of native tool requests. #810 and #869 merges independently checked. [Findings][twin] · [#810][fix810] · [#869](https://github.com/OpenMinion/openminion/pull/869) | Direct use on the organizer's own material, strong diagnosis, honest negative results. Byte-identical code cannot establish equivalent prose. Hard benchmark for findings quality. |
| **docsrun** — executes documentation examples and checks fixes | Source-linked finding notes distinguish mock measurements, real request IDs and small repros. Implements pseudo-terminal reruns, deterministic classification, agent-assisted investigation and validation by rerunning examples. [PR](https://github.com/cortensor/community-projects/pull/129) · [Findings][docsfind] | Particularly strong working-outcome and feedback story. Counts depend on the documentation snapshot and how examples are classified. |
| **MinionTest** — writes tests from Python docstrings | Uses read-only spec tools, approval, pytest execution, skeptical review and fixed-copy check. Publishes real model example and model-answer replay. Seeded bug exposed, verified on a fixed module. [PR][pr141] · [README and results][mintest] · [Demo](https://youtu.be/CaOwwH-BJQA) | Closest in-event rival to FocusWitness. It already owns spec-first generation plus a fixed control. FocusWitness needs a keyboard interaction and an identity-sensitive behavioral oracle, independently reusable in a real browser. |
| **Cassette** — records and replays real provider exchanges | Protocol-aware proxy matches requests, accounts for volatile runtime-generated fields and detects drift. Offline tests actually stand up a fake local provider. Demo links a recorded real workflow, with a separate keyless replay. [PR][pr151] · [Test source][casstests] | Real competition for PortalBench, ChaosLab and claims about replay. Good CI replay still cannot establish fresh model performance. |
| **MinionProbe / FlakeScope / Minionbench Ops** | MinionProbe reports 18 probes with historical live models and discloses which versions were not rerun. FlakeScope repeats agent runs and classifies symptoms, with linked repros. Minionbench combines release workflow, six probes and a deliberately failing control. [Probe](https://github.com/cortensor/community-projects/pull/138) · [FlakeScope](https://github.com/cortensor/community-projects/pull/121) · [Ops](https://github.com/cortensor/community-projects/pull/102) | Substantial overlap with both diagnostics proposals. Test design and version labeling matter more than another reported pass count. |
| **Route Bench / Cortensor Agent Eval / Bridge / Readiness Copilot** | Route Bench reports 18 offline tests and 8 of 10 SDK probes passing. Agent Eval already probes provider profiles. Bridge supplies profile generation and PoI checks. Copilot reports 13 local tests, 20 real cloud hops, a Portal 401-only probe, and open upstream PRs #1069 and #1070. [Route Bench][pr98] · [Agent Eval](https://github.com/cortensor/community-projects/pull/114) · [Bridge][pr139] · [Copilot][pr166] | These cover preflight, benchmark, remediation and gated config writes. The 401 establishes reachability/auth behavior only. A new tuner must prove quality-preserving cost reductions to compete. |
| **Airdrop Scout / CorDoctor** | Scout publishes a 97.2-second Portal response, older-wheel truncation evidence and a constrained verifier. Upstream merges #383, #405, #436 verified; #528 remained open. CorDoctor reports multiple simulator scenarios, manifest tools, authorization cases and a genuine merged empty-storage-path fix #771. [Scout findings][airdrop] · [#405][fix405] · [CorDoctor][pr144] · [#771](https://github.com/OpenMinion/openminion/pull/771) | Shows both application and reusable tool paths can yield upstream value. Local PoI profiles establish handling of a protocol shape only. |
| **Cortensor Prompt Shield / Tripwire / MCP Policy Sentinel / CortensorSentinel** | Prompt Shield reports scoped tools and measured payload reductions. Tripwire observes actions and actual approval calls. MCP Policy Sentinel reports config-budget remediation with sanitized live runs. RPC sentinel links real probes plus a merged shared-tool registration fix. [Shield][pr107] · [Tripwire](https://github.com/cortensor/community-projects/pull/161) · [MCP Sentinel](https://github.com/cortensor/community-projects/pull/156) · [RPC sentinel](https://github.com/cortensor/community-projects/pull/128) | A generic approval gate or privacy scanner is already crowded. A tested policy for one action cannot establish an end-to-end privacy claim. |
| **Hallmarked / Smokejack / MinionForge** | Hallmarked uses code checks, model judges and signed evidence with offline tamper verification. Smokejack uses actual MCP discovery and reports three merged fixes. MinionForge authors, verifies and loads plugins with multi-OS CI evidence. [Hallmarked](https://github.com/cortensor/community-projects/pull/165) · [Smokejack](https://github.com/cortensor/community-projects/pull/153) · [MinionForge](https://github.com/cortensor/community-projects/pull/155) | Audit receipts, MCP integration and plugin packaging each have serious incumbents. A signature authenticates a record; usefulness depends on what was checked. |
| **CareRelay / Paperclerk** | CareRelay uses a local 1.5B Qwen to interpret a synthetic family handoff and checks lookup evidence. SQLite enforces family approval and acceptance. Paperclerk reports CPU runs of a 4B model and source-verifies numbers before moving files. [CareRelay][pr164] · [Paperclerk](https://github.com/cortensor/community-projects/pull/146) | Serious simple-app competitors missed by both reports. Good baselines for explaining a useful action in 30 seconds. Synthetic care requests and preselected documents limit the generality of their demos. |
| **CommitSeam / repro-check / Issue Radar / Release Minion** | CommitSeam records approved work with crash recovery; repro-check evaluates a draft's supporting passages and duplicate candidates; Issue Radar uses typed tools and evidence probes; Release Minion reports local Qwen2.5 7B execution and verifiable release notes. [Queue](https://github.com/cortensor/community-projects/pull/108) · [Repro](https://github.com/cortensor/community-projects/pull/130) · [Radar](https://github.com/cortensor/community-projects/pull/127) · [Release](https://github.com/cortensor/community-projects/pull/136) | Release, issue triage, evidence extraction and incident handling are established lanes. Repro-check's input is a report draft; FocusWitness must deliver a browser-executable artifact to justify differentiation. |

**Outside the contest.** Playwright already generates tests from user actions and ships planner/generator/healer agents. Deque's Axe MCP supports guided keyboard and dialog checks. An open-source keyboard-a11y-tester already drives a browser and emits evidence-linked findings. A11yLTLNav formalizes temporal failures across keyboard actions. AccessPilot already combines multiple accessibility tools with repair and reruns. None of these comparisons establishes exclusivity. The narrow case for entry is converting a concrete report to a *portable, discriminating regression* with the human's expectation locked and an independent check of what actually failed. [Playwright agents][pw-agents] · [Codegen][codegen] · [Deque][deque] · [Keyboard tester][keyboardtester] · [Navigation research][nav] · [AccessPilot][accesspilot]

**Where the field is thinner.** Public PRs show repeated clusters of release readiness, issue triage, router health, permission auditing and general-purpose probe suites. End-user workflows are already represented. Keyboard-focused regression authoring appears less represented in this sample. The evidence of a real problem comes from public UI issues and existing hand-written tests, independent of the number of competing submissions. [Radix case][radix] · [Requested keyboard coverage][ots] · [Ecosystem test][gf-tests]

### Public submission inventory

The list below is an index to the comparison. Each entry is a separate PR, including similarly named projects. Additional evidence, tests, non-advancement reasons and final ranking for uninspected entries remain unknown.


| Public submission | Purpose from the entry | Sample upstream links in submission text¹ |
|---|---|---|
| [91 · cortensor-openminion-verifier](https://github.com/cortensor/community-projects/pull/91) | Audits inference evidence across routes | [#773](https://github.com/OpenMinion/openminion/issues/773), [#775](https://github.com/OpenMinion/openminion/pull/775) |
| [92 · hackathon-scout](https://github.com/cortensor/community-projects/pull/92) | Discovers hackathon opportunities | — |
| [93 · cortensor-openminion-sentinel](https://github.com/cortensor/community-projects/pull/93) | Inspects network/contract signals | — |
| [94 · cortensor-release-gate](https://github.com/cortensor/community-projects/pull/94) | Gates a release with SDK checks | — |
| [95 · cortensor-paper-deadline-agent](https://github.com/cortensor/community-projects/pull/95) | Tracks paper submission deadlines | — |
| [96 · cortensor-hackathon-watch-agent](https://github.com/cortensor/community-projects/pull/96) | Watches hackathon updates | — |
| [97 · cortensor-issue-triage-agent](https://github.com/cortensor/community-projects/pull/97) | Classifies GitHub issues | — |
| [98 · cortensor-route-bench](https://github.com/cortensor/community-projects/pull/98) | Profiles provider routes and SDK behavior | — |
| [99 · openminion-github-triage](https://github.com/cortensor/community-projects/pull/99) | Turns issue/release payloads into reports | — |
| [100 · minion-radar](https://github.com/cortensor/community-projects/pull/100) | Radar for builder workflows | — |
| [101 · cortensor-release-guardian](https://github.com/cortensor/community-projects/pull/101) | Checks repository release readiness | — |
| [102 · minionbench-ops](https://github.com/cortensor/community-projects/pull/102) | Release guard and six runtime probes | — |
| [103 · fixbrief-agent](https://github.com/cortensor/community-projects/pull/103) | Multilingual phone repair briefs | — |
| [104 · cortensor-task-sentinel](https://github.com/cortensor/community-projects/pull/104) | Validates tasks and records evidence | [#733](https://github.com/OpenMinion/openminion/issues/733), [#734](https://github.com/OpenMinion/openminion/pull/734) |
| [105 · repo-triager](https://github.com/cortensor/community-projects/pull/105) | Repository triage from issue snapshots | — |
| [106 · cortensor-router-doctor](https://github.com/cortensor/community-projects/pull/106) | Router PoI/SLA diagnostics and gated remediation | [#872](https://github.com/OpenMinion/openminion/issues/872), [#873](https://github.com/OpenMinion/openminion/issues/873) |
| [107 · cortensor-prompt-shield](https://github.com/cortensor/community-projects/pull/107) | Tool/prompt audits and payload measurement | [#874](https://github.com/OpenMinion/openminion/issues/874), [#875](https://github.com/OpenMinion/openminion/issues/875) |
| [108 · commitseam](https://github.com/cortensor/community-projects/pull/108) | Approval-controlled crash-recoverable queue | — |
| [109 · releaseguard-minion](https://github.com/cortensor/community-projects/pull/109) | Release checks across providers | [#881](https://github.com/OpenMinion/openminion/issues/881), [#885](https://github.com/OpenMinion/openminion/pull/885) |
| [110 · openminion-job-digest](https://github.com/cortensor/community-projects/pull/110) | Collects job opportunities | — |
| [111 · cortensor-novatriage-minion](https://github.com/cortensor/community-projects/pull/111) | Triage with token and endpoint checks | — |
| [112 · golive-gate](https://github.com/cortensor/community-projects/pull/112) | Website launch validation | — |
| [114 · cortensor-agent-eval](https://github.com/cortensor/community-projects/pull/114) | Provider and agent evaluation suite | — |
| [115 · triageminion](https://github.com/cortensor/community-projects/pull/115) | Triage and persist issue records | [#893](https://github.com/OpenMinion/openminion/issues/893), [#894](https://github.com/OpenMinion/openminion/pull/894) |
| [116 · chainwatch-minion](https://github.com/cortensor/community-projects/pull/116) | Watches chain activity | — |
| [117 · cortensor-router-doctor](https://github.com/cortensor/community-projects/pull/117) | Interprets router configuration and logs | — |
| [118 · research-brief-agent](https://github.com/cortensor/community-projects/pull/118) | Writes research briefs | — |
| [119 · changewatch-minion](https://github.com/cortensor/community-projects/pull/119) | Change-impact reports | — |
| [120 · SolAuditMinion: Multi-Agent Solidity Security Audit Pipeline on OpenMinion](https://github.com/cortensor/community-projects/pull/120) | Multi-agent Solidity review | [#917](https://github.com/OpenMinion/openminion/issues/917), [#920](https://github.com/OpenMinion/openminion/pull/920) |
| [121 · flakescope](https://github.com/cortensor/community-projects/pull/121) | Measures repeated-run variability | [#925](https://github.com/OpenMinion/openminion/issues/925), [#996](https://github.com/OpenMinion/openminion/pull/996) |
| [122 · minioncheck](https://github.com/cortensor/community-projects/pull/122) | Checks project readiness | — |
| [123 · patchscout](https://github.com/cortensor/community-projects/pull/123) | Pre-merge change and dependency triage | — |
| [124 · cortensor-evidence-brief](https://github.com/cortensor/community-projects/pull/124) | Collects evidence for sourced briefs | [#940](https://github.com/OpenMinion/openminion/issues/940) |
| [125 · cortensor-openminion-verifier](https://github.com/cortensor/community-projects/pull/125) | Inspects inference consensus | — |
| [126 · minionmesh](https://github.com/cortensor/community-projects/pull/126) | Checks claims across three agents | — |
| [127 · issue-radar](https://github.com/cortensor/community-projects/pull/127) | Finds and classifies issues | — |
| [128 · cortensor-sentinel-minion](https://github.com/cortensor/community-projects/pull/128) | Router/RPC incident diagnostics | [#973](https://github.com/OpenMinion/openminion/issues/973), [#974](https://github.com/OpenMinion/openminion/pull/974) |
| [129 · docsrun](https://github.com/cortensor/community-projects/pull/129) | Executes docs examples and verifies repairs | — |
| [130 · repro-check](https://github.com/cortensor/community-projects/pull/130) | Checks bug-report evidence before filing | [#719](https://github.com/OpenMinion/openminion/issues/719), [#759](https://github.com/OpenMinion/openminion/issues/759) |
| [131 · release-gate-minion](https://github.com/cortensor/community-projects/pull/131) | Reviews releases with gated output | — |
| [132 · docdrift-minion](https://github.com/cortensor/community-projects/pull/132) | Checks docs against installed SDK | — |
| [133 · docs-drift-checker](https://github.com/cortensor/community-projects/pull/133) | Checks documentation drift | — |
| [134 · cortensor-pr-guardian](https://github.com/cortensor/community-projects/pull/134) | Assesses pull request readiness | — |
| [135 · feed-digest-minion](https://github.com/cortensor/community-projects/pull/135) | Produces a feed digest | — |
| [136 · release-minion](https://github.com/cortensor/community-projects/pull/136) | Writes and verifies release notes | — |
| [137 · minionaudit](https://github.com/cortensor/community-projects/pull/137) | Audits execution traces and PoI agreement | — |
| [138 · minionprobe](https://github.com/cortensor/community-projects/pull/138) | Tests SDK behaviors on providers | — |
| [139 · cortensor-bridge](https://github.com/cortensor/community-projects/pull/139) | Verifies and generates provider profiles | [#1009](https://github.com/OpenMinion/openminion/issues/1009), [#1013](https://github.com/OpenMinion/openminion/pull/1013) |
| [140 · minion-triage](https://github.com/cortensor/community-projects/pull/140) | Issue triage with real-model and replay paths | — |
| [141 · miniontest](https://github.com/cortensor/community-projects/pull/141) | Generates tests from Python docstrings | — |
| [142 · cortensor-release-guard](https://github.com/cortensor/community-projects/pull/142) | Checks release claims against source | [#1023](https://github.com/OpenMinion/openminion/issues/1023), [#1024](https://github.com/OpenMinion/openminion/issues/1024) |
| [143 · cronproof-minion](https://github.com/cortensor/community-projects/pull/143) | Checks scheduled endpoints and handoff claims | [#1025](https://github.com/OpenMinion/openminion/issues/1025), [#1026](https://github.com/OpenMinion/openminion/issues/1026) |
| [144 · cordoctor](https://github.com/cortensor/community-projects/pull/144) | Router diagnostics with plugin/PoI simulator | [#766](https://github.com/OpenMinion/openminion/issues/766), [#771](https://github.com/OpenMinion/openminion/pull/771) |
| [145 · bounty-scout](https://github.com/cortensor/community-projects/pull/145) | Ranks bounty opportunities | — |
| [146 · paperclerk](https://github.com/cortensor/community-projects/pull/146) | Extracts bill/deadline actions with literal evidence | — |
| [147 · regimedesk](https://github.com/cortensor/community-projects/pull/147) | Reports market regimes | — |
| [148 · specdrift](https://github.com/cortensor/community-projects/pull/148) | Checks API contracts against docs | [#1038](https://github.com/OpenMinion/openminion/issues/1038), [#1039](https://github.com/OpenMinion/openminion/pull/1039) |
| [149 · ClaimLedger](https://github.com/cortensor/community-projects/pull/149) | Checks atomic claims against local evidence | — |
| [150 · pinbump](https://github.com/cortensor/community-projects/pull/150) | Assesses SDK upgrade impact on actual usage | — |
| [151 · cassette](https://github.com/cortensor/community-projects/pull/151) | Records/replays agent provider exchanges | — |
| [152 · minionhelp](https://github.com/cortensor/community-projects/pull/152) | Grounds support answers in docs | — |
| [153 · smokejack](https://github.com/cortensor/community-projects/pull/153) | Inspects MCP server tools and behavior | [#514](https://github.com/OpenMinion/openminion/pull/514), [#656](https://github.com/OpenMinion/openminion/pull/656) |
| [154 · MinionTriage — OpenMinion 0.1 GitHub issue triage agent](https://github.com/cortensor/community-projects/pull/154) | Triages GitHub issues | — |
| [155 · minion-forge](https://github.com/cortensor/community-projects/pull/155) | Builds and verifies manifest plugins | — |
| [156 · mcp-policy-sentinel](https://github.com/cortensor/community-projects/pull/156) | Assesses MCP configuration and context cost | — |
| [157 · envlock-minion](https://github.com/cortensor/community-projects/pull/157) | Checks environment/config hygiene | — |
| [158 · openminion-triage-lab](https://github.com/cortensor/community-projects/pull/158) | Runs issue triage and SDK diagnostics | — |
| [159 · buidlproof](https://github.com/cortensor/community-projects/pull/159) | Checks entrants' claims against artifacts | [#1068](https://github.com/OpenMinion/openminion/issues/1068) |
| [160 · triage-minion](https://github.com/cortensor/community-projects/pull/160) | Issue triage with bug findings | — |
| [161 · tripwire](https://github.com/cortensor/community-projects/pull/161) | Tests declared agent permission boundaries | [#1086](https://github.com/OpenMinion/openminion/issues/1086) |
| [162 · theseus-kitchen](https://github.com/cortensor/community-projects/pull/162) | Compares persistent agents across versions | — |
| [163 · night-shift](https://github.com/cortensor/community-projects/pull/163) | Publishes recurring network reports | — |
| [164 · AI Missy CareRelay](https://github.com/cortensor/community-projects/pull/164) | Coordinates family-care logistics | — |
| [165 · hallmarked](https://github.com/cortensor/community-projects/pull/165) | Produces checked and signed code reviews | — |
| [166 · cortensor-copilot](https://github.com/cortensor/community-projects/pull/166) | Assesses router readiness and proposes configuration patches | [#1069](https://github.com/OpenMinion/openminion/pull/1069), [#1070](https://github.com/OpenMinion/openminion/pull/1070) |

¹ Maximum two fully qualified upstream issue/PR links per entry. A link may identify a known dependency rather than an entrant-authored fix. A dash means no such link extracted, not an absence of upstream work. See the closer comparisons above for verified merge status.


## 6. Verified technology capabilities and limitations

**Which runtime to install.** Cortensor is the decentralized execution/verification network and sponsor. Its product docs call the local agent/client layer **PyClaw**. Event instructions point to **OpenMinion** as the public Python SDK. Organizer posts use both names for this builder program. That establishes the supported builder path, without establishing source identity between every internal PyClaw module, Desktop build and public package. Install `openminion==0.1.26`, import `from openminion import Agent, tool` and demonstrate that this runtime owns the model/tool turn. Do not infer the correct PyPI package from the word “PyClaw.” [Product architecture][pyclaw] · [Event instructions][rules] · [Package exports][exports]

| Technology | Actual interface and evidence | Availability, friction and decision |
|---|---|---|
| OpenMinion releases | PyPI identifies .26 as latest, Dec 10, Python ≥3.11, alpha, Apache-2.0. Release promotion #1072; main metadata publication `737d4797`. Dev at `8b627058` on Dec 11 still declares **0.1.26**. Equal version strings do not imply identical code. [Wheel][pypi] · [Promotion][promotion] · [Dev version][devversion] | “Stable” means published release channel, not a production-maturity guarantee. Pin the wheel and lock transitive dependencies. A dev comparison needs its commit SHA. |
| Local runtime and tools | `Agent` composes with `APIRuntime.from_config_path`; decorated functions provide named tool specs. The application supplies tools, sessions, typed output and bounded timeouts. `AgentRunResult` includes text/output and runtime identifiers. Source rejects ordinary undecorated callables in the tool list. [Agent source][agent] · [Starter][quick] · [Shared runtime example][appruntime] | Ready for bounded workflows. Model tool fidelity varies. A requested/forced tool in the prompt is different from a tool body actually executing. Record the body call and result. Inspect runtime default tools as well. |
| Permissions / approval | Explicit read scopes and idempotence declare read effects. Bare tools default to a write posture. `approval_callback(name, args, reason)` returns a decision for an invocation. Prior grants and config can affect whether it is called. Durable resolution after a lost live handle records history without resuming the old turn. [Runtime contract][runtime] · [Risk registration tests][risktests] | Use an isolated profile, allowlisted observations, and a human decision bound to the exact export. The callback is not automatically an OS sandbox, replay protection, or a signature. |
| Sessions, memory, delegation | `session_id` identifies a session; `thread_id` and new `resume=True` select continuity. MemoryBundle exports portable memory. `Handoff` and `subagent` implement different delegation paths and tool/memory scopes. [Resume test][resumetest] · [Delegation example](https://github.com/OpenMinion/openminion/blob/main/examples/sdk/delegation.py) · [Exports][exports] | Available. Stateful restart, memory import and isolated child semantics each require their own tests. Use a session for one report. Keep immutable expected behavior and evidence hashes in application records. No delegated agent needed. |
| Streaming / daemon | `Agent.run_stream` supports progress callbacks. `APIRuntime.submit_turn` returns a handle for typed chunks/result, cancellation and approval. Simple `Agent.run` is blocking. `openminiond` is a different process lifecycle. [Stream example](https://github.com/OpenMinion/openminion/blob/main/examples/sdk/submitted_stream.py) · [App guide][appguide] · [Dev note][devhead] | Released. A status line is not a completed task. First build uses blocking bounded turns, an application wall-clock deadline and an explicit terminal state. |
| Plugin / MCP | Manifest-based local packages register tool families. Actual entrants publish and load them. The MCP published-tool server implements listing/calling and validates arguments; .26 changes published risk annotations. MCP consumption and publication are distinct. [Plugin entrant][pr144] · [Plugin forge](https://github.com/cortensor/community-projects/pull/155) · [MCP server source][mcp] · [Changelog][change] | Available, with environment/config, namespace and policy considerations. A checksum provides integrity relative to a trusted manifest, not trust in its author. Ordinary decorated tools suffice here. |
| Eval tooling | Standalone `openminion-eval` repo advertises 0.0.1. Example builds `EvalTranscript`, `EvalRunner(agent_executor=...)` and `EvalSuite`, then uses an exact-match scorer. Supports datasets, traces, baselines and diffs. [Eval repo][eval] · [Actual example][evalex] | Source usable as an evaluation library; PyPI distribution and universal .26 integration were not established here. It does not automatically measure provider bytes or UI correctness. Optional adapter later. |
| Local and hosted providers | SDK offers local/importable config and hosted presets. Local Ollama Qwen2.5 3B was used in THESEUS; Qwen 4B CPU and llama.cpp-compatible 1.5B appear in entrant evidence. OpenAI-compatible and other hosted profiles appear in working apps. [THESEUS][pr162] · [Paperclerk](https://github.com/cortensor/community-projects/pull/146) · [CareRelay][pr164] · [Provider example](https://github.com/OpenMinion/openminion/blob/main/examples/sdk/provider_switching.py) | Local weights require disk/RAM and first download. Hosted models require any applicable key, quota, billing and consent to send data. “Supported provider” does not guarantee this exact model handles tools. Start with one model proven on one's build machine. |
| Portal | Managed inference gateway; example POST `/v1/chat/completions`, bearer key, alias `oss-20b`, streaming examples. July docs say hosted compatibility routes do not expose tool calling. November DocTwin logs report successful direct tool calls on oss-20b and Gemma4, plus stalls and invalid-argument errors. [Gateway contract][portal] · [DocTwin evidence][twin] | Both facts matter. Probe the exact account, alias and route before claiming compatibility. One raw request or a reachable host does not establish a full SDK run. No assured invitation, SLA or verified current price for this builder. |
| Router / Corgent / Bardiel | Router handles sessions, queue, models and miners. Router v2/v3 completion paths use plural `completions`. Corgent describes versioned delegate/validate routes and policy/replica signals; Bardiel is a Virtual-oriented service agent using Cortensor. [Router][router] · [Corgent routes][corgent] · [Product distinction][bardiel] | Documented APIs and examples; endpoint, access, provisioned sessions and supported features are deployment-specific. Do not transplant Bardiel status strings or assume three replica results appear on every Corgent route. Running one's own infrastructure is substantial work this week. |
| PoI / PoUW | PoI compares independent executions for agreement. PoUW assesses usefulness against qualitative criteria. Thresholds and outputs vary by deployment. [Protocol explanation][poi] | Neither consensus nor an ordinary content hash verifies that a keyboard interaction worked. A fresh browser can directly observe that fact at lower complexity. |
| Private / encrypted inference | Session policy, allowed miners, versioned session/task keys, encrypted off-chain payloads/URNs and visible routing metadata. TEE-backed confidentiality is a later path. Sponsor communications discuss MVP testing. [Private inference][private] · [Progress report][privpost] | A client example, an announcement and a local simulated encrypted blob do not establish a publicly provisioned end-to-end service. Authorized processing endpoints may handle plaintext. No verified access, negotiated cost or repeatable live demo for this entrant. |
| PragmaGraph | 0.0.14 public alpha; deterministic observed facts from code, docs, artifacts and Git history. Optional richer indexing extras. [Repository][prag] · [Quickstart](https://github.com/OpenMinion/pragmagraph/blob/main/examples/quickstart_flow.py) | Local Python package, no remote key for basic use. An index cannot classify every secret or determine business sensitivity by itself. |
| SophiaGraph | 0.0.12 public alpha; typed durable memory, relations, provenance and portability, usable independently. The SDK package declares a SophiaGraph dependency. [Repository][soph] · [SDK package manifest][manifest] | A dependency does not create an automatic lossless bridge between arbitrary graph schemas and MemoryBundle. Appropriate if persistence is the actual product. |
| GraphFakos | 0.0.14 alpha; provider-neutral graph DTOs, HTML rendering, embedding and local preview. Its own browser suite already tests escape handling, menu/inspector state, focus and existing keyboard behavior. [Repository][gf] · [Actual viewer tests][gf-tests] | Directly relevant as a potential *user* and a positive control. Building a graph UI for this agent adds little. A graph node's selected state and browser keyboard focus are distinct measurements. |

No SDK or competitor benchmarks were run here. I inspected actual source, examples, test bodies and stored evidence via public GitHub access. In this research shell OpenMinion and Python Playwright were absent. A Chromium startup probe stopped at an OS sandbox permission error before the fixture ran. This constrains what can be claimed as independently measured. The first-day experiment below is deliberately a hard gate.

## 7. Evaluation of previously proposed projects

These are planning estimates for a solo developer new to the stack. Hours include integration, fixtures, clean setup, evidence and demo for the stated scope. They are neither vendor estimates nor guarantees. Official-criterion profiles appear in section 9.

| Proposal and verdict | User, value, distinctive mechanism, and competition | Execution, evidence and likely completion at a high standard |
|---|---|---|
| **AccessFix AI — REJECT as specified** | Website maintainers genuinely need remediation. A browser→source→patch loop can use agent judgment. Competes directly with AccessPilot and Deque. A reduction in rule violations can hide a semantic or functional regression. [AccessPilot][accesspilot] · [Deque][deque] · [Repair study][repair] | Approximately 65–100+ focused hours even with one frontend stack; general repositories substantially more. Browser, build, source mapping, GitHub permission and independent human evaluation all add risk. Low feasibility. A manual fixture-only patcher loses much of the advertised value. |
| **A11yProof — MODIFY** | Keep its independent behavioral verifier, abstention, application outcome and evidence. Drop autonomous repairs, DOM-to-JSX mapping, general-purpose crawling and PR creation. FocusWitness solves the preceding report-to-regression step. Real applications can adopt the generated test without trusting model-written fixes. [Radix][radix] · [Codegen][codegen] | Approximately 48–75 hours for R1's actual scope, moderate-to-low feasibility. Its proposed 12–20 components, site recovery, semantic review and several browser checks compete for evaluation time. Strong if narrowed; the changed deliverable merits a new baseline. |
| **CorgentPrism — REJECT** | Network builders could use verified dispatch of sensitive workloads. Its distinctive promise needs real authorization, real key management and real validator evidence. CorDoctor, Bridge and MinionAudit already cover neighboring surfaces. [Private inference][private] · [Bridge][pr139] · [MinionAudit](https://github.com/cortensor/community-projects/pull/137) | Roughly 80–120+ hours **after access**, plus unbounded external lead time, for credible encryption, PoI, redaction, plugin and evidence. Low feasibility. A simulator demonstrates policy branches, yet removes the central real-world claim. Human approval must precede any sensitive dispatch; retrospective approval cannot protect a sent prompt. |
| **PortalBench — MODIFY, do not choose the general tuner** | A builder cares about cost per *correct completed task*. Compare stock vs compact configuration on identical goal checks. Route Bench, Probe, Ops, Prompt Shield, Bridge and Copilot already cover much of the pitch. [Route Bench][pr98] · [Shield][pr107] · [Copilot][pr166] | 30–45 hours for a local fixed comparison, 50–75+ for a broadly reliable tuner and multiple providers. Moderate for a narrow harness, low for general configuration optimization. No Portal means results are local-model-specific. Dropping tools or safety checks invalidates a claimed speedup. A script suffices for many measurements. |
| **PyClaw ChaosLab — MODIFY** | Maintainers value a minimized example of a real reliability failure. Restrict to one benign failure category such as canceled work appearing complete. Cassette, FlakeScope, Theseus and repro-check cover neighboring record/replay and triage problems. [Cassette][pr151] · [THESEUS][pr162] | 32–50 hours for one working minimizer, longer for multi-surface fault diagnosis. Moderate. Useful offline, but without a natural failing workload the application can become a contrived SDK test with gratuitous model use. |
| **Agent Action Firewall — REJECT** | An operator wants to constrain writes. Runtime policy already exists, and several entrants inspect or test permissions directly. Another confirmation dialog adds little. [Runtime policy][runtime] · [Tripwire](https://github.com/cortensor/community-projects/pull/161) | 30–50 hours for a bounded demonstration, far more to justify broad guarantees. Moderate to finish narrowly, low to differentiate. Explicit, deterministic authorization is preferable to asking a model whether it is safe. |
| **BrowserFlow Repair — REJECT** | Test maintainers need help after UI changes. Playwright already offers planning, generation and healing. A healer can silently weaken the assertion that caught a real defect. [Playwright agents][pw-agents] | 40–65 hours for one framework and a useful regression corpus. Moderate-to-low. Reproducible if restricted, weak minimum product if it only updates selectors. Preserve the expected behavior instead. |

## 8. Newly discovered project opportunities

The six concepts below each produce a different artifact a person could use. They are design proposals. Evidence establishes the underlying need or integration challenge, not adoption, completion or performance.

| Concept and intended user | Problem and evidence; closest alternatives | Mechanism, SDK integration and Cortensor relevance | Demo, outcome, dependencies and risk |
|---|---|---|---|
| **FocusWitness. Turn a keyboard bug report into a reusable browser regression.** UI maintainer or tester. | Two “Edit” controls can look identical while returning focus to the wrong row. Existing scans, keyboard auditors, codegen and manual specs cover parts of the job. [Radix][radix] · [Keyboard tester][keyboardtester] · [GraphFakos suite][gf-tests] | Agent inspects semantic controls and tries a bounded route. A deterministic evaluator locks the expected focus relation, verifies the target was reached and compiles a portable test. Ecosystem teams can reuse the tool and workload. | Two visually identical dialogs, one wrong return. Count valid held-out regressions and false witnesses. Python + SDK + Playwright/browser + real local model. Medium complexity. Most important risk is value over a small hand-written test. |
| **ClockConsent. Preview an agent's recurring schedule through the next clock change before approving it.** Bot operators. | “Nine on weekdays” may be wall-clock or fixed UTC; scheduler timezone and weekday parsing have produced real issues. CronProof monitors endpoint execution; cron expression simulators already preview times. [Timezone report](https://github.com/OpenMinion/openminion/issues/327) · [Weekday issue](https://github.com/OpenMinion/openminion/issues/488) · [CronProof](https://github.com/cortensor/community-projects/pull/143) | Agent elicits timezone/holiday intent and proposes schedule. Independent timezone oracle and SDK schedule preview enumerate next occurrences on both sides of DST. Human approves exact timestamps/zone. | Show a duplicated or skipped hour, then an explicit disambiguation. Measure mis-scheduled previews and incorrect silent defaults. SDK scheduler, zoneinfo/tzdata, frozen clock, local model. Low–medium complexity. Pure cron preview may already solve most cases. |
| **RecallExpiry. Turn a corrected preference into a test for stale answers in the next agent session.** Agent app developers. | Multi-session agents can persist outdated facts. THESEUS tests continuity; official eval includes memory ablation, which limits novelty. [THESEUS][pr162] · [Eval][eval] · [Release memory changes][change] | Agent interprets an explicit correction with scope and expiry, queries session evidence and asks before ambiguous supersession. A harness advances a virtual date and checks specified answers in two sessions. | Synthetic equipment reservation changes pickup time. Compare stale answers, retention of unrelated facts, cross-session leakage, and correct abstention. SQLite + SDK + local model. Medium. Scope/expiration semantics must be declared by the app; synthetic data limits generality. |
| **SchemaReceipt. Reconcile a changing data export without silently inventing historical values.** Data maintainers. | NYC TLC warns about schema variation and documents a newly added congestion-fee column. Schema diffs detect additions; dataframe libraries and dbt tests already enforce constraints. [TLC data and dictionaries][tlc] | Agent reads old/new dictionary excerpts via typed tools, proposes a mapping, asks when “absent” could mean zero or unknown. Deterministic fixtures check row count, units, total conservation and nulls before approving a reusable transform spec. | Feed two tiny independently authored monthly extracts; inspect the unchanged total and unknown older fee. Measure mapping accuracy and silent coercions vs name-only diff. SDK + Python + tiny CSV samples derived from the documented schema. Medium. General tabular mapping is broad; ecosystem value mostly as a tool-use workload. |
| **ToolSlice. Find the smallest tool response that preserves the evidence a model needs.** SDK tool authors. | Builder reports show values lost at a truncation boundary. Generic compression reduces bytes; it can remove a decisive field. [Issue #790](https://github.com/OpenMinion/openminion/issues/790) · [Scout][airdrop] · [Prompt Shield][pr107] | An agent requests evidence by field/page. A deterministic reducer presents full, truncated and paged representations. Keep an independent answer key and compare quality at equal budgets. Export a suggested response schema and regression fixtures. | Put an essential value beyond a boundary and a contradictory decoy before it. Measure exact answer, field citation, bytes, calls, latency. SDK + loopback metering + local model; Portal optional. Medium. If .26 handles it well, the version comparison still has value; a generic profiler would overlap PortalBench. |
| **CitationCarry. Repair references in an agent's local runbook when upstream docs move.** SDK documentation and support teams. | Versioned docs and executable examples drift; docsrun and DocTwin already detect other forms of drift. PragmaGraph can identify deterministic source facts. [docsrun][docsfind] · [PragmaGraph][prag] | Agent compares a missing cited passage against bounded candidate paragraphs. It must either preserve the quoted claim with source evidence or mark the claim obsolete. Deterministic anchors check exact text and version before exporting a proposed cite-map. | Rename a heading, move a paragraph and reverse a claim. Measure correctly relinked, obsolete and falsely retained references vs fuzzy match. SDK + git snapshots + local model; graph optional. Low–medium. Paraphrases make truth preservation hard; crowded documentation lane. |


## 9. Comparative assessment and sensitivity analysis

**Method.** First ask whether a proposed, deliverable MVP provides direct evidence for each official criterion. **D** means a direct artifact is intrinsic to the product; **C** means the criterion depends on an extra experiment, unproven access or contested added value; **W** means the stated minimum product supplies little convincing evidence. These are evidence opportunities, not awarded points. The last column sums the *official weights* of D columns only. This exposes the consequences of the assumptions without inventing fractions of a judge's score. A single rating change moves an entire 10–25 weight points. Compare execution risk separately. No points for a hypothetical bug fix, future integrations, technical novelty by itself or social impact by itself.

| Buildable interpretation | Outcome 25 | SDK 20 | Reproduce/demo 20 | Findings 25 | Builder relevance 10 | Weight with direct evidence |
|---|---|---|---|---|---|---:|
| AccessFix, general repair | C | D | W | C | C | 20 |
| A11yProof with code repair | D | D | C | D | C | 70 |
| CorgentPrism, absent live rails | C | D | C | D | C | 45 |
| PortalBench, broad tuner | C | C | D | D | D | 55 |
| ChaosLab, one failure family | C | D | D | D | D | 75 |
| Action Firewall | C | C | D | C | D | 30 |
| BrowserFlow Repair | C | D | C | C | C | 20 |
| **FocusWitness** | **D** | **D** | **D** | **D** | **C** | **90** |
| ClockConsent | D | C | D | C | D | 55 |
| RecallExpiry | C | D | D | D | D | 75 |
| SchemaReceipt | D | D | D | C | C | 65 |
| ToolSlice | C | D | D | D | D | 75 |
| CitationCarry | D | D | D | C | C | 65 |

For FocusWitness, findings are direct **only if** the frozen benchmark includes the SDK ablations and adverse cases in section 14. Browser assertions alone move this cell to C and reduce direct coverage to 65. If generation is a canned prefix or inferior to a cheap rule on every case, SDK depth falls as well. For PortalBench, a proven end-to-end quality gain would make the outcome direct. For Prism, repeatable live network evidence changes outcome and relevance but also raises the burden of reproducibility. These swings are more meaningful than a decimal-place ranking.

| Candidate | Completion and dependencies | Competition, originality and reusable value | Failure recovery and minimum product |
|---|---|---|---|
| FocusWitness | Moderate; local browser and one functioning model, no hosted key requirement | Strong competition in general QA, differentiated artifact for a real UI complaint; exported test can outlive SDK | Narrow supported actions, report ambiguity, retain independently executable test. |
| A11yProof / AccessFix | Moderate-low / low; adds source/build and semantic repair | Existing repair products; real-world impact if edits are genuinely correct | Drop a repair type; lose broad promise quickly. |
| CorgentPrism | Low; gated infrastructure, cross-package engineering | Novel real dispatch possible, high sponsor relevance, neighboring simulator entrants | Simulated core preserves little of headline privacy/consensus value. |
| PortalBench / ToolSlice | Moderate / moderate; local comparisons affordable, live claims need access | Heavy competition for general diagnostics; evidence-preserving response schema more reusable | Reduce to one outcome and two payload representations. No claims about Portal from local data. |
| ChaosLab / RecallExpiry | Moderate; local controlled test, significant state attribution work | Strong engineering, overlap with Theseus, Cassette, AgentAmnesia and eval | One reproducible problem remains useful; runtime-only harness can lack user outcome. |
| Action Firewall / BrowserFlow | Moderate for demos, lower for trustworthy broad scope | Strong existing native policies and Playwright healing, verification expensive | Simple alternatives likely adequate. |
| ClockConsent | Relatively high for preview; platform time behavior needs independent checks | Immediately comprehensible, limited agent necessity compared with a form | Preview-only remains useful; no schedule creation needed. |
| SchemaReceipt / CitationCarry | Moderate; dictionaries or history snapshots needed | Strong end products, narrower SDK-specific findings and for CitationCarry crowded domain | Explicit unmapped fields or obsolete citations still useful. |

**Solo effort for the new alternatives.** My minimum-to-polished planning ranges are 30–42 focused hours for FocusWitness, 20–32 for ClockConsent, 32–48 for RecallExpiry, 28–44 for SchemaReceipt, 32–48 for ToolSlice and 24–38 for CitationCarry. Assumptions are one provider, small frozen inputs, existing open-source libraries, and no production deployment. FocusWitness can demonstrate the decisive technical experiment in an evening; the evidence and clean export account for most remaining work.

**Sensitivity.** Each row changes the decision objective or available capacity. These are counterfactual comparisons, not alternative recommendations to build in parallel.

| Scenario | Which direction leads under that assumption | Why |
|---|---|---|
| 1. Maximum technical originality | CorgentPrism **if** a real private session, verified miner evidence and engineering capacity already exist; otherwise ToolSlice's quality-preserving response experiments | Originality alone favors a new network path. Unsupported protocol simulation removes that advantage. |
| 2. Maximum official-rubric alignment | FocusWitness with actual SDK findings and a clean test export | Demonstrable user outcome, model-tool loop and independent replay; ecosystem example can strengthen the last 10%. |
| 3. Maximum probability of finishing something polished | ClockConsent's offline preview | Smaller deterministic surface. Less persuasive model necessity and less payoff for the actual prize objective. |
| 4. Maximum upstream opportunity | ToolSlice | Direct proximity to a documented SDK boundary and measurable alternate representations. The known issue itself is not a new contribution. |
| 5. No hosted Cortensor | FocusWitness | Local agent runs and detached browser verification are the designed paths. |
| 6. SDK bugs or dependency instability | FocusWitness with typed JSON parsed at the app boundary if only output coercion fails; ClockConsent has fewer browser dependencies if all that matters is implementation simplicity | Losing real, model-directed SDK execution invalidates every entry. A fallback parser preserves a valid proposal; it never fabricates one. |
| 7. Solo with limited time | FocusWitness for the scheduled ~36 hours. Under ~15 useful hours and no browser/model preflight, ClockConsent preview is simpler, though neither is a strong first-place bet | Two fixtures well validated can beat a broad unfinished tuner. The project has a stopping rule. |
| 8. Small parallel team | FocusWitness, with one member securing real-world fixture reproduction and another building a comparator independently | Greater external validity and lower author bias. Only reassess network-heavy scope if live access is already proven. |
| 9. Strong late submissions | FocusWitness if it demonstrates a real issue analogue and improves on a credible baseline. An identical public entrant with better proof would materially lower confidence | A test reusable outside the project and an untouched case run live are harder to duplicate than a polished video. No defensible idea-only moat. |

**Would a simpler entry beat an ambitious incomplete one?** In this round the organizer has already screened out applications lacking credible execution. A working, controlled example with measured limitations can demonstrate all of the 25/20/20/25 core dimensions. A simulated cryptographic workflow can exhibit technically interesting code and still leave judges unable to establish the outcome being sold. At the other extreme, a script with a model-generated caption fails the meaningful SDK test. [Screening statement][screen] · [Official evaluation][rules]

## 10. Final project selection and justification

**SELECT FocusWitness.** Its first useful unit is one test a maintainer can merge into CI. A judge can independently change which button receives focus and watch that exact assertion change result. The model's job is consequential: it interprets a human report, distinguishes similar controls from their enclosing row, discovers how to reach a state, and sometimes asks for clarification. The browser supplies the verdict. A polished two-screen comparison explains that division of labor without requiring a judge to learn the architecture.

CorgentPrism would be persuasive with public access and a genuine private network trace, conditions I could not verify. A narrower PortalBench would need to beat multiple active entrants and prove any time saved preserved correctness. A11yProof adds a second hard problem, writing safe source edits, *after* the first hard problem of identifying the right behavior. FocusWitness ends where a developer already gets a deliverable. Its hardest assets to copy are a fair blind case set, meaningful control pages, an inspectable test exporter and independently reproducible results. A long prompt and branded receipt are easy to copy. [Copilot][pr166] · [Route Bench][pr98] · [Repair study][repair]

The strongest case for ranking it above MinionTest is a browser regression with user intent that survives DOM and row rearrangement. The strongest case for ranking it above docsrun or Night Shift is a clean end-user artifact plus comparably candid SDK findings. If it produces only one hand-tuned demonstration, those existing entries have better claims. Assumptions are access to one compatible real model, a machine that can run a pinned browser, a meaningful focused-work budget and permission to use the fixture. No unresolved Cortensor-hosted dependency warrants a separate fallback project.

## 11. Simple explanation and complete user workflow

**Tagline:** Turn “my keyboard went to the wrong place” into a test you can keep.

A booking clerk opens **Edit** beside the second booking, then cancels. The page looks unchanged. Pressing Tab takes them somewhere unexpected because the keyboard returned to the first booking. A screenshot of the closed dialog looks fine in both versions. A maintainer needs to know which action caused the failure and whether a proposed change fixes it. A reported multi-trigger dialog issue illustrates this exact failure family. [Original user report][radix] · [Expected behavior and exceptions][apg]

1. **Input.** The tester supplies an authorized, locally served fixture or app build, a short report, and, if available, a known-good build with the same intended interaction. For example, “Open Edit on booking Delta, cancel with Escape, and put me back on the same Edit button.” The first release supports local prebuilt static pages. The human confirms the expectation “after close, focus returns to the invoking button” and identifies any permitted exception. No CSS selector or test code is required.
2. **Observe.** A fresh browser context opens the candidate. An SDK tool returns compact snapshots of roles, accessible names, enclosing context and current focus. The agent chooses the Delta row's button, even when the buttons share a label. If two rows still match, it asks which row was intended. The runner permits only supported actions on the local fixture.
3. **Explore.** The agent tries a short keyboard sequence and receives observed state, including whether the dialog opened and whether focus entered it. Incorrect navigation can be revised within a fixed budget. The expected behavior is already frozen. The reference page and hidden test labels are withheld from the model.
4. **Prove.** A separate runner repeats the proposed interaction in clean contexts against both builds. Both must reach the same named row, open the dialog and actually close it. The failure must be a **focus mismatch at the agreed step**. A missing button, timeout, script error or unopened dialog is an inconclusive run. The working control must pass the identical test.
5. **Deliver.** The terminal displays the focus path, report, expected and observed elements, and final status. A human can approve exporting a plain Python Playwright test and two trace records. Declining leaves the application and test suite untouched. Controlled run data lives in the run workspace. The caller decides whether to add the test to their repository.

**Illustrative output, not a recorded result:**

```text
Report         Cancel editing Delta; return to its Edit button
Contract       after dialog closes, focus equals its invoking control
Candidate      Delta / Edit → Edit booking dialog → Alpha / Edit
Reference      Delta / Edit → Edit booking dialog → Delta / Edit
Disposition    witnessed · final focus mismatch on candidate only
Export         test_booking_focus.py · case.json · observations.jsonl
```

With only one build, return `observed_mismatch` and an explicitly provisional test. If a deletion removes the invoking button and the report does not specify the next logical destination, return `needs_clarification`. A user's intended alternative is a legitimate case under APG. The output describes the tested browser, path and fixture. It does not certify a site's accessibility, a screen-reader experience, or the root cause of production code. [APG][apg]

## 12. Complete technical architecture and implementation blueprint

```mermaid
flowchart TD
    U[Tester: report and local build] --> C[Confirm expected behavior and scope]
    C --> A[OpenMinion Agent with a real model]
    A --> T[Observe controls or try bounded path]
    T --> B[Disposable Chromium context on candidate only]
    B --> T
    T --> A
    A --> P[Typed action plan or clarification]
    P --> V[Validate plan and freeze locators]
    C --> V
    V --> R[Independent replay on candidate and reference]
    R --> G[Classify reached state, focus and controls]
    G --> E[Evidence bundle and human-reviewed export]
    E --> J[Standalone Playwright regression in CI]
```

**Inputs and contracts.** `CaseSpec` holds case ID, human report, local fixture roots, route, starting state, expected relationship, and optional exception. Support `returns_to_invoker` first. Keep the user's confirmed row name and chosen control name in the case, independent of the model's output. The model returns `Plan` with a bounded list of typed actions, a target described by role/name/context, and either a proposed route or a clarification reason. Reject unknown actions, skipped preconditions, ambiguous exact matches, arbitrary URLs, paths, JS, regex code, and unknown keys. Semantic locators compile to fixed Playwright operations. Provide one bounded convenience instruction, `tab_until(target)`, which sends actual Tab keys, records every focus stop and stops on a uniquely resolved semantic target, a repeated cycle or a fixed step limit. The exported test implements that same loop. A change in row order can change the number of keystrokes while preserving the tested behavior. Avoid ordinal selectors on mutable rows. Match names with the browser's accessibility API or Playwright's role locators; visible text alone need not equal an accessible name. [Playwright locator API](https://playwright.dev/python/docs/api/class-locator) · [ARIA snapshot support](https://playwright.dev/python/docs/aria-snapshots)

**Tools and responsibilities.** The table describes proposed app tools, not methods exported by OpenMinion.

| Component / interface | Responsibility and reason for boundary |
|---|---|
| `describe_controls(scope_ref)` | Read-only, bounded list of available controls with stable role/name/context descriptors and ephemeral evidence IDs. Page through large lists. Never hand the model the fixture source or expected failure label. |
| `try_path(actions)` | Tests the candidate plan prefix in a new disposable context from a known start. Accept only Tab, Shift+Tab, Enter, Space and Escape. Observe active control after each event. Snapshot returned with bounded context and a trace ID. Allow navigation only within the designated static fixture. Interaction changes transient page state; its tool risk declaration must reflect that behavior. |
| Agent and runtime | One application-owned `APIRuntime` and one `Agent` per report. Use scoped functions, `session_id`, `timeout_seconds`, and `output_type=Plan`. The agent decides *which observed element* matches the report and what action to try next. A tool call forced on the first observation can aid onboarding; at least one consequential subsequent action must come from the model. [Runtime example][appruntime] · [Agent implementation][agent] · [Typed example][typed] |
| Contract and witness evaluator | Deterministic host resolves locators uniquely on both pages, captures the invoking DOM element immediately before activation, checks dialog lifecycle and compares actual focus after dismissal. Require keyboard origin. No programmatic `focus()` to make the tested route work. If a component remounts the opener, compare a unique semantic identity under the declared contract or flag unsupported identity. |
| Standalone exporter | Generates a Python test from a small template library and validated literals. No execution of model-written code. Requires the same interaction and assertions as the internal runner. Rerun the **exported file** on both pages before calling it verified. |
| Approval and evidence writer | Human confirms intent before exploration, then reviews exact output path and digest before persistent export. Default location is a new run directory; no external push. Use application-level confirmation for explicit CLI export. If SDK-controlled export is added, deny missing/mismatched arguments and require a fresh decision on change. Do not let the agent approve any write. |
| Storage | Immutable fixture snapshots or content hashes, JSON case/plan, append-only JSONL observations, stdout/exit code, optional trace/video and a manifest. Write via temp file and atomic rename, key by run ID and content hash, never overwrite a different export. Link SDK session/run ID and model version. Runtime SQLite is disposable and separate from judge evidence. |

**Concrete SDK skeleton.** These constructors and methods are present in the .26 source. `Plan`, the tools, `reject_unexpected_effects`, `profile`, `unique_run_session_id` and `case_prompt` are project code/configuration. Generate a fresh session for each benchmark attempt and store it alongside the case ID. Reuse it only within that attempt. The callback grants only a previously authorized disposable local interaction if the runtime requests it; everything else is denied. A callback exception or model-provided prose cannot mint an export.

```python
runtime = APIRuntime.from_config_path(profile)
try:
    with Agent(runtime=runtime, tools=[describe_controls, try_path],
               session_id=unique_run_session_id, output_type=Plan,
               instructions=bounded_planning_instructions) as agent:
        result = agent.run(case_prompt, timeout_seconds=90,
                           approval_callback=reject_unexpected_effects)
        plan = result.output
finally:
    runtime.close()
```

Explicitly include the short output schema in the instructions if the attached-tool/model combination needs it. Capture tool execution in the tool bodies. Do not parse a friendly completion sentence as a successful run. If typed coercion fails, a bounded structured JSON proposal validated by the application is an acceptable documented workaround. The same action policy and independent verifier apply. [Typed output example][typed] · [Related schema report](https://github.com/OpenMinion/openminion/issues/853)

**Data flow and recovery.** Use `intake → intent_confirmed → exploring → plan_valid → replaying → witnessed / no_mismatch / inconclusive / needs_clarification → optional exported`. Log candidate and reference outcomes separately. Cap at three exploratory tool calls or two model planning turns, whichever binds first; suggested 90 seconds per turn and 240 seconds total, adjustable with a recorded config. Impose a host-level process deadline as well as the SDK timeout. Retry a transient provider failure once within that budget. Reset the browser on retry. For invalid selectors or incomplete evidence, return the last observation for one revision. Never allow retries to alter the expected focus rule. Resume by starting a new bounded step with recorded state. A half-finished write or crashed browser cannot become a verified result. `Deny` or cancel ends export without mutation of the user's project.

**Security and privacy.** Only authorized prebuilt pages in the first release. Serve fixtures from a bound loopback origin, fresh browser profile, no authenticated sessions, no arbitrary remote asset loads or navigation, no repository install/build hooks, browser downloads, bearer tokens or model-executable shell. Constrain browser networking outside the model as well as inside the tool. Give the SDK process an empty dedicated workspace with restrictive runtime settings; verify actual available tools, since registering two functions alone does not prove that every stock capability is disabled. Inspect only synthetic/public page data in a hosted-model run. Store bounded element labels, not whole private documents. Escape literals in generated tests, validate canonical output paths, and document what traces can reveal. An untrusted arbitrary website or personal browsing profile is outside the tested boundary. [Runtime permissions][runtime] · [SDK README][sdkread]

**Integration decisions.** OpenMinion, a genuine model, the two bounded tools and real browser observation are mandatory to the design. Session identifiers connect evidence. SDK memory, streaming, handoffs, plugins, MCP, a daemon and graphs add no needed capability to P0. Portal is an optional second provider for the **same** synthetic case. First test authentication plus a simple answer, then the actual SDK tool path. Publish which step passed, including status/request ID after redaction. Router, Corgent, private inference and network consensus are excluded: the browser already provides a direct and inexpensive correctness check. GraphFakos is an optional *test subject* with existing focus behavior. A pinned positive-control example would add builder relevance without conflating package installation with ecosystem adoption. [Portal][portal] · [GraphFakos tests][gf-tests]

**Repository to create.** Split by responsibility so that a judge can run the verifier without loading a model. The following is proposed structure.

```text
apps/focuswitness/
  README.md  LICENSE  STATUS.md  RELEASE.md  PROJECTS.yml
  BUILDING_BLOCKS_TESTED.md  WHAT_WE_LEARNED.md
  pyproject.toml  requirements.lock
  src/focuswitness/
    cli.py        contracts.py    agent.py       tools.py
    browser.py    replay.py       export.py      evidence.py
  fixtures/       # authored static pages, correct and faulty controls
  cases/          # development and held-out reports, frozen oracle manifest
  tests/          # unit, browser, SDK integration, and export equivalence
  examples/       # provider profiles without secrets and one completed case
  evidence/       # sanitized real runs, baselines, all evaluation outcomes
  docs/           # install, dataset provenance, evaluation method and demo link
```

## 13. MVP, competitive features and stretch features

| Priority | Deliver and acceptance check |
|---|---|
| **P0 — essential** | One supported relation, return-to-invoker after closing a dialog. Match the correct row using semantic context. Real SDK model chooses at least one meaningful action from tool evidence. Keyboard-only browser replay checks both preconditions and terminal focus. Fixed and broken controls, reordered rows, ambiguity refusal, invalid-plan handling, standalone exported pytest, offline verification, measured baseline, findings and 1–5 minute video. |
| **P1 — competitive** | Recreate an independently documented real-world issue pattern with provenance, run a held-out paraphrase in the demo, compare to a competent script and a one-shot model, and make the evidence bundle independently recomputable. Add a tested GraphFakos positive control or licensed real before/after pair **only after** its applicable focus contract and fixture setup are verified. |
| **P2 — stretch** | Second browser engine, localized control labels, filterable static trace viewer, second real model or approved Portal comparison, upstream example or fix for a verified issue. Each must have a separate measurement. |
| **Excluded** | Autonomous source edits or PRs, whole-site scanning, WCAG certification, screen-reader simulation, arbitrary remote browsing, source builds, model-written test execution, open-ended multi-agent exploration, and new crypto/network layers. |

A small P0 works after the video ends: its exported test can be put directly in CI. A second browser or model is less valuable than one previously unseen page that distinguishes genuine grounding from memorization.


## 14. Benchmarking and evaluation strategy

**Question.** Given the same report and confirmed expectation, does tool-guided authoring yield more *valid reusable regressions* than a cheap deterministic author or a one-shot model, at a tolerable cost? Verification quality and authoring quality are different. Freeze the budget, fixture hashes, oracle rules and split before recording scored runs.

| Evidence class | What may be stated |
|---|---|
| Independently inspected in this investigation | There are 75 matched community PR records. Public code implements the SDK interfaces and tests discussed above. GraphFakos already includes a layered Escape/focus test. No FocusWitness effectiveness, model speed or false-positive rate was measured. |
| Outside developer observations | DocTwin's Portal request results; Scout's truncation/latency observations; the controlled repairs in the Kimi paper. Different models, releases, definitions and inputs preclude pooling them into a baseline. [DocTwin][twin] · [Scout][airdrop] · [Study][repair] |
| Proposed success targets | Every exported witness checks the declared mismatch, identifies the intended row, passes its good control and survives a fresh replay. No witnessed diagnosis on any clean, ambiguous or unreachable control. At least one untouched case where interactive authoring succeeds and the simple baseline fails. |
| Hypothetical demonstration | The Alpha/Delta path in section 11 illustrates the intended format. Counts and durations in the competition video must come from the final archived runs. |
| Measure during implementation | Raw paired outcomes by case/model/run, all error types, trial count, model/tool calls, request bytes, observation truncation, wall time, peak memory, installation time, cached vs cold run cost. Publish “unavailable” when a provider does not expose usage. |

**Corpus.** Author small licensed static pages with two independently editable builds. Start with a two-opener editor, then an alternative close control and varied roles/names. Reference each historical issue or APG requirement being modeled and label authored reproductions. Keep faults unrelated to markup such as a handler returning to the first row, closing via Escape using a different callback, or incorrect focus after a list reorder. Include legitimate return-to-next-action cases, an ambiguous duplicate name, a missing trigger after deletion, a clean pair, a page that never opens, and a page with an unrelated error. Match visual labels, layout and DOM where possible. Avoid fixture IDs, URLs or file names that reveal which arm is faulty. For a pinned external component, record commit, license, setup, exact expected path and which behavior is deliberately altered. A seeded mutation is never an upstream allegation. [APG rule and exceptions][apg] · [Original real-world case][radix]

**Minimum practical design.** Two development cases. Freeze six additional reports before tuning: three distinct positive cases, a clean pair, an ambiguous report and an unreachable path. Include row-order variation in at least one positive control. Run the two model-based conditions three times per held-out report, interleaving condition order with fresh sessions and browser contexts. The deterministic baseline runs once per case and again under row reorder. This is 36 model-assisted case attempts before reruns, which can run unattended with a cap. A second model/release is optional. If compute time is short, cut the second model and repetitions before dropping the clean/ambiguous or independent baseline controls. Declare the smaller sample and avoid broad generalization. A seed fixes fixture generation; providers may ignore a seed or temperature setting. Log actual request parameters if observable. [Example of entrant temperature report](https://github.com/OpenMinion/openminion/issues/1081)

| Condition | Fair implementation and interpretation |
|---|---|
| Human-authored oracle | Hand-write the shortest correct regression for every case without seeing model output. Used to label outcomes and maximum attainable coverage. If measuring author effort, use a different person or label solo timing exploratory. |
| Competent no-model baseline | Deterministic matcher with exact and normalized row/role/name matching, explicit common synonyms and keyboard search up to the same action budget. Same interpreter, assertions and export. A deliberately weak “always first button” is a negative control only. |
| One-shot model | Same provider, same report, same compact initial observation, same confirmed expectation, same schema, same validator, no opportunity to request more evidence. Record retries and charge failures to this arm. |
| FocusWitness | Same model and total budget. Tool feedback can reveal controls after the dialog actually opens, and help revise an incorrect initial route. Record which observed fact changed the decision. |
| Existing tool comparison | Once, have a tester record the same task with Playwright codegen and add the focus assertion. Describe exactly what had to be specified by hand. A Playwright planner/generator dry run on one case, if available, improves comparison. Publish version and prompt, or state it was a documentation-only comparison. [Codegen][codegen] · [Agents][pw-agents] |
| Ablations and controls | Remove row context while preserving names; cap the observation list or serve a paged list; remove independent reference check in analysis only. Reorder rows with the same identities, invert one expected outcome, and corrupt an artifact. The production witness rule stays fixed. |

**Acceptance math.** A true witness requires the correct action target, both transition preconditions, candidate failing *at the designated assertion*, reference passing, and successful re-execution of the exported test. Count witness recall over all positive cases, false witnesses over all negatives, false deferrals over clear positives, and correct deferrals separately. Report numerator/denominator and a per-case matrix; three repetitions on the same fixture are repeated observations, not three independent problem domains. Count every timeout, failure and discarded plan. Record ability to reach the state separately from whether it has the defect. Report median/range latency and peak RSS on named hardware, cold browser/model vs warm, request count and bytes per correct witness, and tokens/cost only where directly attributable. A faster unsuccessful method has no cost-per-success advantage. No inferential significance claims on six held-out cases.

**Quality gates.** Reject a run if it selected Alpha when Delta was requested, if the bad page failed to *open*, or if either page failed for a timeout. A green test on both pages is a clean/no-reproduction outcome. A failure on both suggests a bad expectation, shared defect or invalid control and must be investigated. Require all exported witnesses to discriminate again in at least three clean browser replays. Test cancellation, repeated export, missing model, malformed plan, control with confusing instruction-like text, oversized observations, duplicate locators, loading delay, competing focus movement and stale IDs. Explicitly abstain if a stable post-close observation cannot be obtained. A correct ambiguity result is valuable. A false witness invalidates the claimed precision; publish it, fix the error and keep the pre-fix evidence.

**Independent judge verification.** At the release tag, judge first runs the no-key validator and checks exit states. The suite executes the exported file in clean contexts. The judge changes the row order and reruns it, then swaps the defective callback for the correct callback and confirms the mismatch disappears; swapping the builds must invalidate the original direction. The judge can introduce a missing button and verify it produces “unreachable,” rather than a focus diagnosis. A second command generates a new plan with a local model on an unseen report, creating fresh session IDs and traces. Raw synthetic observations plus the separate verifier let the judge audit the result without trusting the model transcript or developer's summary. The verification interface is specified in section 17.

## 15. Upstream contribution strategy

**The useful finding is where a building block changes the user's result.** For example, a model could receive only the first of two equally named controls when a tool response is compacted. The important measurement is whether the SDK preserved the observation the application needed, and whether pagination restored the intended outcome. Even a correctly behaving SDK can yield a high-quality finding about an undocumented limit or a missing example. An application-level bug or a small model guessing wrong should be attributed to the application or model.

| Directly relevant behavior to test | Existing work checked | Legitimate new evidence |
|---|---|---|
| Typed output with a read-only custom tool on Ollama; invalid/missing schema; loss of run metadata on invalid output | [#853](https://github.com/OpenMinion/openminion/issues/853), [#1024](https://github.com/OpenMinion/openminion/issues/1024), [#990](https://github.com/OpenMinion/openminion/issues/990), [#810][fix810] | Same synthetic report and exact model, .25 vs .26, tool attached vs absent, inline schema vs default. Record request shape, validation error class and whether a valid action was actually executed. Comment on existing issue if same behavior. |
| Long tool observations with disambiguating row context near the end | [#790](https://github.com/OpenMinion/openminion/issues/790) · [Airdrop Scout findings][airdrop] | Sweep a short/long response and field position. Save what the tool produced vs what a loopback receiver saw, with counts. Verify whether the observed cutoff is still present on the published wheel. |
| Explicit thread continuity after an ambiguous report or denied export | [#941](https://github.com/OpenMinion/openminion/issues/941) · [.26 resume tests][resumetest] · [runtime contract][runtime] | Compare new run, explicit thread and resumed run with two independent case IDs. No cross-case decision or implicit write should appear. Distinguish persisted decision from live resumption. |
| Callback denial/exception, wrong arguments or invalid final plan after tool invocation | [#852](https://github.com/OpenMinion/openminion/issues/852) · [#883](https://github.com/OpenMinion/openminion/issues/883) · [#933](https://github.com/OpenMinion/openminion/issues/933) | Use a harmless counter in a temporary directory with known expected state. Compare recorded tool execution, refusal and actual file state. Validate output only after verifying effects; a later parse error cannot roll back a real side effect. |
| Repeated scoped tool registration in the same runtime | [#974](https://github.com/OpenMinion/openminion/pull/974) · [risk registration coverage][risktests] | Re-run only if actual application hits it. Identical declaration vs distinct same-name declaration has different defined behavior. Cite released fix if it works. |

**From finding to contribution.** Search issues *and* PRs by public symbol, version, symptom and exact error; inspect labels, release notes and corresponding tests. Record wheel hash, Python, OS, provider, model revision, minimal config, evidence, expected/actual, frequency and working control. Reduce ordinary reliability errors to one decorated tool, one turn and inert synthetic data. Try clean published wheel and current dev SHA separately. Keep the project workaround local and named. Offer a report to the correct owner with a small suggested regression test. For the event bug-fix bonus, wait for the team to acknowledge the original report and confirm scope before making the substantive fix attempt; link both report and PR. A report without that PR remains eligible as engineering feedback only. For another Cortensor product, include the report in the submission and coordinate with that team. [Current official bonus terms][live] Follow the security policy for sensitive reports. [Contribution guide][contrib] · [Security policy](https://github.com/OpenMinion/openminion/blob/main/SECURITY.md)

OpenMinion asks contributors to install development dependencies/hooks, add targeted coverage, complete its code-quality self-review and submit to **dev** with exact validation evidence. Follow the repository's current checks; test the failing case and its healthy neighbor. Maintainers explicitly accept a report without a fix and describe triage windows that can outlast this hackathon. There is no contribution quota or promised response date. An already-submitted PR can be considered before merge. The rules give no guaranteed credit for a PR first submitted after cutoff. [Official bonus terms][live] Include public issue/PR link and *actual* status in the submission. If every probe behaves as documented, publish the successful controls, measured limitations, and a small SDK example others can run. That still supports the official findings criterion. [Contributing][contrib] · [Organizer bonus guidance][bonus] · [Rules][rules]

## 16. Realistic solo development schedule

From the report clock to the independently indexed submission time there are 184 hours 47 minutes of wall time. The schedule uses **36 focused hours**, including four hours of planned contingency, and targets submission before the last calendar day. These are assumptions about a feasible working plan, not claims about the builder. Browser and model downloads need separate wall-clock allowance. Do the two preflights concurrently only if the machine can handle them. As a new SDK user, reserve debugging time before choosing enhancements. All dates below are December 2026.

| Date / budget | Work and dependency | Observable exit condition / cut |
|---|---|---|
| **Fri 11 · 2 h** | Verify live form, build links and clock. Start environment/weight/browser downloads. Run .26 starter, one actual tool call, one manual keyboard replay on two controlled static pages. Request Portal via the advertised channel only if desired. | Hard first experiment: give the model two same-name controls with different row context. Require a real tool call and an evidence-based choice. If setup consumes the evening, resume this gate first on the 12th. |
| **Sat 12 · 6 h** | 2 h reserved for real-model/browser integration and diagnosing failures, 2 h fixture/independent oracle, 2 h reading SDK, typed plan and model trace. Freeze input/expected-result contract. | By end of day, one actual live SDK turn chooses Delta after seeing runtime data; one deterministic replay yields the exact bad/good distinction. Test alternate wording. No Portal dependency. |
| **Sun 13 · 6 h** | Implement compact scoped observations, typed path actions, application budgets and deterministic replay from fresh contexts. Test broken, clean and unreachable. | One complete report-to-verdict from CLI. Inspect actual tool body calls, no automatic fake success. Drop additional dialog types if late. |
| **Mon 14 · 6 h** | 3 h standalone test/export and equivalence, 2 h fixtures/ground truth, 1 h hardening output paths and cancellation. Freeze six held-out reports and their hashes. | Judge can run exported test without SDK or model inference after installing its test dependencies. Human denial leaves output destination unchanged. |
| **Tue 15 · 5 h** | 2 h baselines, 2 h metered runs, 1 h investigate SDK findings. Start repeated runs early. If valid, prepare a minimal issue. | Case-by-case baseline matrix includes failures. **Feature freeze at 18:00 UTC**; omit additional providers, graphs, UI and upstream code changes if evidence is incomplete. |
| **Wed 16 · 5 h** | 2 h analyze repeat runs, 1 h clean-install check, 1 h findings and provenance, 1 h record first live video. Fix only correctness or reproducibility defects. | Tagged candidate, real trace, transcript, tests, portable artifact, notes; script shows expected vs actual exit reasons. |
| **Thu 17 · 6 h** | 2 h finalize README, video and dual submission. **4 h contingency** for browser packages, a failed real run, packaging or an inaccessible video. Verify links in a logged-out browser. | Submit by **18:00 UTC / 23:30 IST**. Preserve receipts/timestamps of GitHub PR and DoraHacks entry. |
| **Fri 18 · reserve only** | Check acceptance/status and correct recoverable packaging issues permitted by the organizer. Repeat minimal clean verification on any change. | No reliance on late submissions, extension, merge, credential approval or unverified last-minute updates. |

**If the first experiment fails.** If Playwright cannot start, try the pinned official browser setup on a supported machine and test browser-only first. If local tool use is unreliable, reduce response size, use the SDK's read-only schema example and try one already authorized real hosted model with synthetic inputs. If the runner executes the wrong tool, inspect the observed request and fix the profile. If only typed decoding fails, validate bounded JSON separately while preserving real SDK-tool execution. If a one-shot rule equals the agent on all realistic variants, test a case where new context becomes visible after opening. If the agent still adds no value, withdraw the prize-strength claim. If both core gates remain unproven by Dec 12, stop integrating new surfaces. A prerecorded fixture cannot replace genuine model execution.

## 17. Demo and submission strategy

**Opening hook:** “Both booking pages look right. Close the second booking with the keyboard. On one of them, you land back on the first booking. Here is the test a maintainer can keep.”

| Video time | What appears and what the narrator establishes |
|---|---|
| 0:00–0:25 | Side-by-side identical pages; emphasize the visible focus outline, row name and one keypress. Identify who loses their place. |
| 0:25–0:55 | Show the one-sentence report. Confirm the expected return to the invoking control. Show the pinned SDK/model and clear **real model** indicator. |
| 0:55–1:45 | Launch the actual SDK turn. Show the named observation tool executing, the two identically labeled controls, which context the model chooses and the actual reader-visible focus path. Show elapsed time if edited for length. |
| 1:45–2:35 | Show independent replay: both dialogs opened and closed; wrong focus on one build. Open the short exported test. Reorder rows and rerun the same file. Let the judge see the precise failed assertion and passing control. |
| 2:35–3:10 | Use a report where the invoking control vanishes. Show clarification or inconclusive result. A missing dialog or a timeout must never appear as a witnessed defect. |
| 3:10–3:45 | Show **actual** paired counts from the frozen benchmark, one honest failure, model calls/time and a concrete SDK finding with version and evidence. Name the strongest baseline. Remove speculative metrics from all slides. |
| 3:45–4:00 | Show the clean judge command and tag. Close: “The agent found the path. The browser recorded where the keyboard went. You can run that same test on your next change.” |

**Recording fallback.** Record the successful full model-backed run locally with the version, timestamps and logs visible. Archive raw run evidence plus a shorter narrated cut. A judge without a GPU/key can replay the independent test on demand. Clearly label recorded generation, deterministic verification and fresh inference in CLI, video and README. If the hosted provider fails, demonstrate the real local run. If no real run exists, the demo is incomplete. [Official video requirement][rules]

**Proposed submission description.** “FocusWitness helps maintainers reproduce keyboard-focus bugs from a user's description. An OpenMinion agent inspects the page and chooses a short interaction. A separate browser runner checks where focus landed on the reported build and on a working control. The output is a standalone Playwright regression test with the observed focus path. The submission includes offline verification, an actual model-backed run, a comparison with a deterministic author and one-shot generation, and versioned notes on OpenMinion tool and output behavior.” Use this copy only after those deliverables exist.

**README order.** Lead with the report, two-line observed result, video and tagged source. Give the offline verification command first, then separate fresh-model setup, hardware/download requirements, supported cases, what the agent decides, controls/oracle logic, evaluation with denominators, known failures, SDK feedback, security scope, license and fixture attribution. In `BUILDING_BLOCKS_TESTED.md` use one row per interface with version, purpose, expected/actual, live vs fake, and test or trace link. In `WHAT_WE_LEARNED.md` provide a small narrative for each engineering finding, including confounders, reproduction, a comparison that isolates it, and the requested improvement. In `STATUS.md` record current limitations and release commit; in `RELEASE.md` record changes. Publish every dependency/license and distinguish derived public examples from authored fixtures.

**Commands to implement and verify before submission.** The following is a proposed judge contract. FocusWitness and its fixtures do not exist in this research directory. Ship the matching console entry point, lock file, pinned browser version, example profile, built-in local fixture server and expected exit codes. A first install requires network or a prebuilt dependency cache. Offline verification after installation requires neither a model nor a private API key.

```bash
# From the tagged FocusWitness app directory, on the documented supported OS:
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps --no-build-isolation -e .
python -m playwright install chromium
python -m pytest -q -m "not live_model"
focuswitness verify examples/recorded-run --fresh-browser
focuswitness check-export examples/recorded-run --shuffle-rows
```

Include the editable-install build backend in the lock. Document required Linux browser system libraries or an optional version-matched container. Use `check-export` to orchestrate two pytest subprocesses and inspect assertion identity. Its exit code 0 means the expected pair was independently reproduced. An unexpected pass, wrong failure reason, or bad/missing control returns nonzero. Keep the plain exported test conventionally red on the buggy version, green on the good one.

```bash
# Separate genuine model path. Start Ollama per its platform instructions first.
ollama pull qwen2.5:3b
openminion --version
focuswitness author cases/booking-delta.json --profile examples/ollama.json
focuswitness evaluate --manifest cases/heldout.json --repetitions 3
```

If a different model passes the day-one gate, pin its exact digest/profile and update these commands. `author` opens the intent-confirmation step and uses the real model; a fixture name selects an input, never a prerecorded model response. `evaluate` logs all outcomes, including model failures. Interactive consent is recorded for manual runs; a benchmark can use a pre-approved fixture scope but must label this explicitly.

**Submission checklist.**

- Verify logged-in DoraHacks deadline, current entry fields, eligibility, and latest official announcements. Complete the organizer's fork/clone/star/follow instructions.
- Push a public release tag and verify the README commands in a clean setup. Check subdirectory-relative links, dependencies, browser installation and asset attribution.
- Include a working example, real model-backed 1–5 minute video, source, exact SDK workflow, both notes, tests, license, status/release files and project metadata. Check logs, fixtures and Git history for credentials and private data.
- Open the app submission PR to the currently designated repository using the community branch/template conventions. Link public source/tag, demo and findings. Add the DoraHacks BUIDL with matching URLs. Include real upstream links and status only when applicable.
- Open the video, repo, example and PR links in a logged-out session; rerun the recorded verification. Save submission confirmation. Last-mile edits to metadata should preserve the tagged artifact the judges tested.

## 18. Skeptical judge evaluation

| Judge's challenge | What would persuade me | What would make me withhold a prize |
|---|---|---|
| “Why should I care? We already use Playwright.” | A maintainer can take a complaint about two similar controls and obtain the actual missing regression, in ordinary Playwright, with a working reference and clear failure reason. The ecosystem already writes tests of this kind. [GraphFakos suite][gf-tests] | It produces a verbose report or a page-specific macro that cannot be used in CI. |
| “Is this new?” | Grounding a human-described identity in changing page state, preserving the expected relation, and rejecting tests that fail for an unrelated reason provide concrete differentiation. Show the case a recorder or simple author mishandled. | Claiming originality in keyboard testing, agent test generation or fixed-copy comparisons. Those all have antecedents. [MinionTest][pr141] · [Playwright agents][pw-agents] · [A11yLTLNav][nav] |
| “Could this exist without OpenMinion? Does the AI add anything?” | Yes, another runtime could host the planner. Here a real SDK agent chooses which observation to request and uses that result to navigate an unseen report. Compare with deterministic matching and a single prompt. | Forced calls and predetermined paths produce the same result without meaningful model choices. |
| “Is this a problem we have?” | Existing GraphFakos tests establish that keyboard state matters to a specific ecosystem project. An independent QA issue asks for this artifact. A working external fixture would materially strengthen the case. [GraphFakos][gf-tests] · [Independent maintainer request][ots] | Claiming Cortensor has a current defect, requested this project, or agreed to maintain it. None was established. |
| “How do I know the numbers are credible?” | Inspect all fixture hashes, raw results and failures. Shuffle the row order; break the control; replace the defective handler and rerun the exported test. | Reporting only successful attempts, equating timeouts with reproduced bugs, or comparing a carefully tuned agent to a deliberately weak baseline. |
| “Real model? What if it fails?” | Inspect the provider identity, actual executed tool trace, altered inputs and fresh SDK run. Replay only validates the stored test. Invalid plans yield explicit failure/clarification and leave source alone. | A network error switches silently to a canned plan. |
| “Do you establish accessibility or privacy?” | The report proves an observable focus relationship on named fixtures, with the test scope and keyboard-only method visible. Local fixture isolation and outbound data limits can be inspected. | Universal accessibility, confidentiality, safe arbitrary site execution or equivalence to assistive-technology user testing. |
| “Why ahead of Night Shift, MinionTest, THESEUS or DocTwin?” | Only if the held-out trace and portable test are immediately useful, the SDK findings are specific and the judge can reproduce the result with less effort. Other projects have stronger adoption or history. | If the single diagram/demo is all that works, those competitors have the better evidence. |
| “Would I recommend or maintain it?” | A small CLI, reusable fixture suite, inspectable browser tool and standalone tests can serve as a reference workload or CI input without committing a team to another service. | Maintenance requires the project's own hosted API, or exporting each new case requires editing program logic. |

The hardest objection is that a competent developer can hand-write this test in minutes. That objection forced two design changes: the deterministic author is a first-class baseline, and a held-out report with genuinely ambiguous page structure is part of the demo. If the agent cannot add value there, do not claim it saves developer time. The evidence may still validate a useful test harness, but the argument for a top SDK prize becomes weak.

## 19. Risks, contingencies, assumptions and final go/no-go checklist

| Risk | Earliest diagnostic | Contingency and effect on the recommendation |
|---|---|---|
| Unknown minute, submissions or changes under review | Check authenticated event form on day one and before publishing | Follow the earlier confirmed limit; submit Dec 17. Ranking remains conditional on unseen entries. |
| Local model too slow or poor at tool choice | Day-one two-control live test; measure cold start and one turn | Trim observations and try a proved compatible, authorized real model. Avoid attaching secret or private pages to a hosted run. Core needs no special Cortensor key. |
| SDK silently refuses or completes without effect | Compare actual tool-body log and focus trace to SDK status | Record “unreached” and inspect. Keep a bounded JSON-validation route. Absence of a real executed tool is a no-go for the project claim. |
| Browser, OS or fixture instability | Pin browser, run clean control three times, record rebuild/install steps | Freeze one supported browser/OS, use prebuilt static fixtures and deterministic ready signals. Treat unstable focus as inconclusive. |
| AI duplicates rules or incumbent tools | Run credible deterministic and one-shot baselines on withheld cases | Show actual tradeoff; if no operational advantage, avoid a superiority claim. Prioritize new real-world evidence over polishing the UI. |
| Oracle leakage, circular validation or accidental overclaim | Model sees only candidate page, human confirms expectation, validator owns the good reference | Review a sample blind; publish hidden labels after freezing. Reject wrong reasons for failure. Synthetic cases are labeled. |
| Nobody grants API access or responds upstream | No confirmed session by freeze; no issue reply | Finish the local real-model demo and honest findings. No fake network or SDK contribution. |
| Time short | Dec 14 export or Dec 15 controls absent | Drop GraphFakos demo, Portal, dashboard, second provider/browser and additional fault classes in that order; retain the independent control, real model, notes and video. |

**Go** if a real model changes its action based on a scoped observation, the same unchanged export fails for the specified reason and passes its reference, ambiguous/clean cases are handled, and another person can verify the claim from a fresh install. **No-go for a prize-strength claim** if the result comes from canned plans, requires a developer secret for verification, fails for unrelated reasons, or depends on an unimplemented network service. The remaining uncertainty is competitive performance under real judging. It is not resolved by a numerical prediction.


## 20. Sources and references

**Primary event records.** Use the current GitBook for the Pacific-date rule and the substantive fix PR process. The older docs-v2 page independently corroborates the rubric and placements but omits some later details. The secondary deadline index supplies the minute, and the organizer's dated public messages establish screening progress. I read the messages via public mirrors where direct X access was limited. The two counts in the final-week update have different reference points: participation as of December 9, screening as of the final-week update. [Current organizer rules][live] · [October 7 rule copy][rules] · [October 12 launch][launch] · [December 8 update](https://x.com/cortensor/status/2130297648951497117) · [Final-week post and four BUIDL IDs][week] · [Indexed UTC cutoff][clock] · [Platform terms][terms]

**Implementation and release records.** Public stable-channel tag v0.1.26 was published December 10 at 11:59 UTC; dev head checked December 11 was 8b627058. These links distinguish a source-level capability, a packaged release and a maintainer's intended behavior. The actual scoped-tool risk tests and resume tests are especially useful starting points for the implementation. [Release tag](https://github.com/OpenMinion/openminion/releases/tag/v0.1.26) · [PyPI distribution][pypi] · [Dev head][devhead] · [Agent implementation][agent] · [Risk tests][risktests] · [Resume tests][resumetest] · [Embedding guide][appguide] · [Contribution policy][contrib]

**Competition and attribution.** Section 5 contains direct links for all 75 registry records. Standalone competitor results are attributed to their authors. Source and tests substantiate that mechanisms exist. Only explicit upstream merge timestamps were used as merge evidence. The strongest counterexamples to the original rankings came from Night Shift, MinionTest, the Theseus experiment, the existing Portal diagnostics entries and DocTwin's actual gateway results. [PR search][prsearch] · [Night Shift evidence][nightfield] · [MinionTest][mintest] · [Theseus sample][thesevidence] · [Route Bench][pr98] · [DocTwin evidence][twin]

**Domain evidence and baselines.** W3C gives the applicable focus pattern and its exceptions. Radix and OneTimeSecret provide evidence of real developer problems. A closed historical issue is motivation for a fixture; it is not evidence that the latest component is defective. The research papers and pre-existing products bound novelty. [W3C APG][apg] · [Radix][radix] · [OneTimeSecret][ots] · [2026 repair study][repair] · [Navigation-failure study][nav] · [Deque release notes][deque] · [Playwright agents][pw-agents] · [GraphFakos test][gf-tests]

**Inputs audited.** [Research Report 1](./deep-research-report.md) and [Research Report 2](./DoraHacks%202418%20Winning%20Project%20Strategy.txt). Their scores and forecasts are not source data. The research deliverable is this report. App commands, benchmarks, submission text and schedule describe work to implement; no project, application PR, issue or event submission was created.

[rules]: https://docs-v2.cortensor.network/ecosystem/hackathon-5/
[live]: https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5
[dora]: https://dorahacks.io/hackathon/2418/detail
[builds]: https://dorahacks.io/hackathon/2418/build
[clock]: https://imd-explorer.up.railway.app/jobs/906d86a8-683e-435f-a4d7-8f255bd7ce51?batch=dsi-e04-open-snapshot&items=all
[launch]: https://x.com/cortensor/status/2109769985635856706
[week]: https://www.teapawt.org/cortensor
[shortlist]: https://teapaw.org/cortensor
[growth]: https://x.com/cortensor/status/2130163079656989103
[bonus]: https://www.teapawt.net/cortensor?cursor=DAAHCgABHXoOTfq__-sLAAIAAAATMjEyMTc3MzA3NjExOTc2NTQzNwgAAwAAAAIAAA
[screen]: https://www.teapawt.net/cortensor?cursor=DAAHCgABHXjEtuG__-sLAAIAAAATMjEyMTU2OTEzNDM5MTc5OTk5NwgAAwAAAAIAAA
[terms]: https://cdn.dorahacks.io/policy/dorahacks-terms-of-use-agreement-20251016.pdf
[eventbrite]: https://www.eventbrite.com/e/cortensor-hackathon-5-tickets-2003332988898
[comphub]: https://www.competehub.dev/en/competitions/dorahacks2418
[community]: https://github.com/cortensor/community-projects/blob/main/README.md
[prsearch]: https://github.com/cortensor/community-projects/pulls?q=is%3Apr+created%3A2026-10-16..2026-12-11
[pypi]: https://pypi.org/project/openminion/0.1.26/
[promotion]: https://github.com/OpenMinion/openminion/pull/1072
[devhead]: https://github.com/OpenMinion/openminion/commit/8b627058c3b6eb61674a3219397ae9cf3b44eb91
[devversion]: https://github.com/OpenMinion/openminion/blob/8b627058c3b6eb61674a3219397ae9cf3b44eb91/src/openminion/base/version.py
[pyclaw]: https://docs-v2.cortensor.network/products/pyclaw-progress/
[private]: https://docs-v2.cortensor.network/concepts/private-inference/
[privpost]: https://xitter.gq/cortensor?cursor=originals%3ADAAHCgABHYu15mp__-oLAAIAAAATMjEyNzIxMTUwNzY4MzY3NjM2NwgAAwAAAAIAAA
[poi]: https://docs-v2.cortensor.network/concepts/poi-and-pouw/
[portal]: https://docs-v2.cortensor.network/products/portal-and-api-gateway/
[router]: https://docs-v2.cortensor.network/products/router-node-progress/
[corgent]: https://docs-v2.cortensor.network/products/corgent-delegate-validate/
[bardiel]: https://docs-v2.cortensor.network/products/corgent-bardiel-progress/
[h1]: https://docs-v2.cortensor.network/ecosystem/hackathon-1/
[h3]: https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-3
[h4]: https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-4
[h4winner]: https://dorahacks.io/hackathon/1905/winner
[contrib]: https://github.com/OpenMinion/openminion/blob/8b627058c3b6eb61674a3219397ae9cf3b44eb91/CONTRIBUTING.md
[gf]: https://github.com/openminion/graphfakos
[prag]: https://github.com/openminion/pragmagraph
[soph]: https://github.com/openminion/sophiagraph
[gf-tests]: https://github.com/openminion/graphfakos/blob/main/web/tests/viewer.spec.js
[eval]: https://github.com/openminion/openminion-eval
[evalex]: https://github.com/openminion/openminion-eval/blob/main/examples/basic_usage.py
[mintest]: https://github.com/Cezar-Tosta/miniontest
[nightfield]: https://github.com/bck-stack/night-shift/blob/main/docs/FIELD-REPORT.md
[nighttests]: https://github.com/bck-stack/night-shift/blob/main/tests/test_morning_format_and_verifier.py
[thesevidence]: https://github.com/bilal-feroz/Theseus-The-Kitchen-Continuity-Lab/blob/main/evidence/20261210-085159-session-continuity-574c93/assertions.json
[casstests]: https://github.com/drchamchi2-oss/cassette/blob/main/tests/test_cassette.py
[docsfind]: https://github.com/ToukoUrsin/docsrun/blob/main/FINDINGS.md
[airdrop]: https://github.com/Afar88/airdrop-scout/blob/main/WHAT_WE_LEARNED.md
[twin]: https://github.com/bagusardin25/openminion-docdrift/blob/main/WHAT_WE_LEARNED.md
[accesspilot]: https://www.kaggle.com/competitions/vibecoding-agents-capstone-project/writeups/accesspilot-autonomous-accessibility-repair-agent
[radix]: https://github.com/radix-ui/primitives/issues/2270
[ots]: https://github.com/onetimesecret/onetimesecret/issues/3650
[nav]: https://arxiv.org/abs/2609.17959
[repair]: https://arxiv.org/abs/2605.27716
[apg]: https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/
[deque]: https://docs.deque.com/devtools-server/4.0.0/en/axe-mcp-server-1-8-0/
[keyboardtester]: https://github.com/ezufelt/keyboard-a11y-tester
[pw-agents]: https://playwright.dev/docs/test-agents
[codegen]: https://playwright.dev/python/docs/codegen-intro
[tlc]: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
[agent]: https://github.com/OpenMinion/openminion/blob/v0.1.26/src/openminion/api/agent.py
[exports]: https://github.com/OpenMinion/openminion/blob/v0.1.26/src/openminion/__init__.py
[change]: https://github.com/OpenMinion/openminion/blob/v0.1.26/CHANGELOG.md
[quick]: https://github.com/OpenMinion/openminion/blob/v0.1.26/examples/starter/quickstart.py
[runtime]: https://github.com/OpenMinion/openminion/blob/v0.1.26/docs/runtime-surfaces.md
[appguide]: https://github.com/OpenMinion/openminion/blob/v0.1.26/docs/building-agentic-applications.md
[appruntime]: https://github.com/OpenMinion/openminion/blob/v0.1.26/examples/sdk/application_runtime.py
[typed]: https://github.com/OpenMinion/openminion/blob/v0.1.26/examples/sdk/structured_output.py
[manifest]: https://github.com/OpenMinion/openminion/blob/v0.1.26/pyproject.toml
[sdkread]: https://github.com/OpenMinion/openminion/blob/v0.1.26/README.md
[mcp]: https://github.com/OpenMinion/openminion/blob/v0.1.26/src/openminion/tools/mcp/server/published.py
[resumetest]: https://github.com/OpenMinion/openminion/blob/v0.1.26/tests/api/test_agent_resume_param.py
[risktests]: https://github.com/OpenMinion/openminion/blob/v0.1.26/tests/api/test_tool_risk_registration.py
[pr98]: https://github.com/cortensor/community-projects/pull/98
[pr107]: https://github.com/cortensor/community-projects/pull/107
[pr139]: https://github.com/cortensor/community-projects/pull/139
[pr141]: https://github.com/cortensor/community-projects/pull/141
[pr144]: https://github.com/cortensor/community-projects/pull/144
[pr151]: https://github.com/cortensor/community-projects/pull/151
[pr160]: https://github.com/cortensor/community-projects/pull/160
[pr162]: https://github.com/cortensor/community-projects/pull/162
[pr163]: https://github.com/cortensor/community-projects/pull/163
[pr164]: https://github.com/cortensor/community-projects/pull/164
[pr166]: https://github.com/cortensor/community-projects/pull/166
[fix405]: https://github.com/OpenMinion/openminion/pull/405
[fix810]: https://github.com/OpenMinion/openminion/pull/810

