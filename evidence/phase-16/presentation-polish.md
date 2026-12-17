# Phase 16 presentation polish

This follow-up covers presentation and reproducibility for Steps 16.1 and 16.2. The previous qualified SHA is `fc67fe45fd53ea1c3c5f8853d6bb56e8449f8b8e`, and the starting checkout was the subsequent evidence commit `9fee6e270bd2c030f954c8b2d018f654fb3caf77`. The remote matched the checkout, had the expected Phase 15 and Phase 16 branches, and reported a private repository with no remote tags. The local `corpus-v1` tag identifies historical corpus work. [Previous hosted qualification](https://github.com/saurabhduhariya/FocusWitness/actions/runs/49987378887)

The presentation candidate uses the private `phase-16-presentation` branch. The workflow records the exact checked-out SHA, full Ubuntu job result, and wheel digest for the candidate. Use that job to qualify this tree independently of the earlier Phase 16 run. [Presentation branch CI](https://github.com/saurabhduhariya/FocusWitness/actions/workflows/ci.yml?query=branch%3Aphase-16-presentation)

## Documentation and visual evidence

- The flagship README leads with the certified booking comparison, then covers key-free reproduction, live authoring, the runtime and verifier boundaries, SDK findings, the test artifact, and the separate experimental denominators. The original had 659 whitespace-delimited words. The rewrite has 2,909 including navigation, tables and code. [README](../../README.md) · [Documentation index](../../docs/README.md)
- Both editable scenes were imported and exported by Excalidraw 0.18.1 in the existing sandboxed Chromium cache. The exported SVGs were rasterized for inspection at GitHub-sized widths. The labels, paths, arrows and contrast were reviewed on the rendered previews. There is no embedded scene payload or external font or image dependency. The only added screenshot is a crop of the booking comparison. The dashboard and genuine live pipeline reuse original reviewed assets. [Diagram sources and screenshot provenance](../../docs/assets/README.md)
- The December 17 local capture matched the already reviewed live pipeline image. The corresponding final Team Access Management capture remains pending. Place the original at `docs/assets/team-permissions-witness.png` for redaction and review before adding it to the gallery. The certified hero shows the synthetic booking recording. The final video remains pending Phase 17. [Storyboard and captures](../../docs/DEMO.md#reviewed-captures)
- The custom example contains the six original static files. A snapshot of each new path matched the saved tree hash, the case draft matched the reviewed expectation, and the original private manifest hash and 13 payloads verified locally. Candidate and reference differ only in the close handler's focus destination. The case paths were adjusted for project-root use. The public-facing example has no private bundle, browser profile or SDK state. [Example](../../examples/team-permissions/README.md) · [Live evidence projection](team-permissions.json)
- The read-only audit inspected the frozen ledgers, archive inventories, oracle dispositions and operational receipts. Original results were 10/24 with 19 seals. The known-case follow-up was 20/24 with 24 seals, 6/6 for each deterministic layout and 4/6 each for one-shot and interactive inference. There were zero false witnesses in 12 negative attempts, and 34 starts yielded 31 HTTP 200 and three HTTP 503 receipts. The separate Team Access Management projection accounts for six HTTP 200 responses, 19,946 input and 385 output tokens, three completed calls, and a 3/3 fail/pass split. An arbitrary inconclusive label does not match an oracle requiring a specific unreachable-dialog disposition. [Evaluation](../../docs/EVALUATION.md) · [SDK probes](../phase-13/README.md)

## Repository and publication review

| Tracked area | Classification and disposition |
| --- | --- |
| `src/`, `tests/`, `fixtures/`, `cases/` | Application, tests, required static inputs and sealed corpus. Keep the shipped template and CLI resources. |
| `examples/`, `probes/`, `scripts/`, `.github/`, lock files and build metadata | Runnable examples, SDK experiments, release tooling, and qualification. |
| `README.md`, `docs/README.md`, `docs/JUDGE_SETUP.md`, `docs/DEMO.md`, `STATUS.md`, `RELEASE.md`, `PROJECTS.yml` | Judge and operator materials. |
| `docs/`, SDK notes, `SECURITY.md`, `AGENTS.md`, `PROGRESS.md`, license and notices | Engineering records, contributor guidance, trust model, and progress. |
| `evidence/` and `docs/assets/` | Verification evidence and reviewed documentation assets. Preserve failure records and frozen bytes. |
| `docs/planning/` | Original work orders and research. The index labels their historical purpose. |
| Local environments, SDK and runtime state, logs, databases and recordings | Keep outside tracked source. The ignore rules add common editor directories, local recording and submission directories, Thumbs.db and wheel output. |

The early competition-strategy text forecasts scores and studies unrelated proposals. Keep it in the private history and omit it from a future reviewed public snapshot after adjusting the planning index and research input link. The earlier `deep-research-report.md` overlaps the independent report and includes speculative scoring and a superseded A11yProof design. It is another optional omission if the snapshot keeps the independent report's accessibility rationale and source references. Keep `Cortensor-Hackathon-5-Independent-Research.md` as a historical rationale and source audit. Its competitor inventory and forecasts are dated competition research. The implementation plan cites it and its input references point back to both earlier documents. The only additional direct reference to the earlier report is a Ruff exclusion in `pyproject.toml`. The wheel inventory, package resources, tests and CI have no dependency on those research inputs. All documents and references were retained in this pass. Removing a tracked file now would leave its blobs in existing history.

A personal absolute workspace path remains in an older setup-report revision. The current report redacts the path. The audit identifies the file without reproducing the value. [Historical exposure record](step-16.2.md)

| Operator choice | Trade-off |
| --- | --- |
| A · Publish the original repository | Retains development history, SHA continuity and existing CI references. Publishing also exposes reachable historical material, including the old path. Choose this only after explicitly accepting the reviewed exposure. Review Actions and artifact accessibility while signed out. |
| B · Publish a reviewed source snapshot in a separate repository | Retains the original privately and limits disclosure to reviewed files. Commit and tag identity will belong to the new repository. Replace or explain private CI links, keep the reviewed evidence and installation instructions, and run fresh public CI for the snapshot SHA before presenting it as qualified. |

**Recommendation** · Use option B after review. No visibility, tag, metadata or submission changes are part of this pass. The currently released package version remains `0.1.0rc1`. The new README is wheel metadata, so the rebuilt wheel has a distinct digest even though source and locks match the qualification baseline. The proposed release tag remains an operator decision.

Suggested description for the public destination: “OpenMinion-powered agent that turns keyboard focus-restoration complaints into independently verified Playwright regression tests.”

Suggested topics: `accessibility`, `accessibility-testing`, `keyboard-navigation`, `openminion`, `ai-agent`, `playwright`, `pytest`, `python`, `regression-testing`, `developer-tools`, `cortensor`. Leave the website field empty until the operator supplies a verified demo URL.

## Local verification

Use the [README commands](../../README.md#quick-start-without-an-api-key) and the [judge card's cached path](../../docs/JUDGE_SETUP.md#reuse-an-existing-local-cache) to reproduce the checks. The pinned Python, app wheels and Chromium cache were reused. Browser jobs run with Chromium's sandbox enabled on an unprivileged session. The Excalidraw renderer was acquired separately with approval in a temporary directory. The project includes only the two scenes and their exported SVGs.

| Check | Recorded result |
| --- | --- |
| Hashed cached editable, wheel and export-only installs | Exit 0. CPython 3.11.18 and uv 0.13.14. The detached environment has seven locked packages. |
| Installed `doctor`, `inspect recorded-run`, `verify recorded-run --fresh-browser`, `check-export recorded-run --shuffle-rows`, `tui --plain` | Exit 0 outside the checkout. Both distribution smokes repeated them. The fresh and reordered pairs each returned WITNESSED with three candidate exits 1 and three reference exits 0. The previously reviewed TUI captures supply visual evidence for interactive mode. |
| `scripts/check_distribution.py` for editable and wheel | Both exit 0. The wheel's 43 package files matched the checkout and its metadata body matched the README. The approved standalone file had SHA-256 `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce`. Ordinary detached pytest failed on the candidate at the final `FocusReturnMismatch` assertion (exit 1) and passed the reference (exit 0). |
| Fresh replay of the copied Team Access Management pair using the verified saved plan | Exit 0, WITNESSED. Engineering received focus on the candidate and Finance on the reference. The detached checks again produced exits 1, 1, 1 and 0, 0, 0. |
| Ruff lint and format, Git whitespace | Exit 0. Ruff checked 154 Python files for formatting. |
| Links and visual asset validation | 158 local targets including heading and code line anchors in the root and an extracted `apps/focuswitness/` tree. Architecture contains 76 editable elements and 39 SVG labels. Workflow contains 34 elements and 24 labels. Both SVGs rendered legibly at 800 px, with no clipped labels, executable content, remote references or embedded scene metadata. |
| Bounded hygiene scan | 1,279 current files or archive members, 81 wheel files or members and five setup-report revisions checked. The only current token-shaped match was a synthetic environment value in an existing isolation test. The personal path matched historical setup-report revisions only. Authentic screenshot files have no embedded EXIF, XMP or ICC profiles. |
| Git ignore checks | Representative local editor settings, recording, submission, wheel, key configuration, Chromium, runtime and run paths are ignored. The tracked environment template, sample profiles, reviewed evidence and package resources remain visible. The audit covered all 409 starting tracked files. |

The default outer sandbox prevented browser and loopback tests from starting correctly. That exploratory run was stopped and is separate from the Chromium-enabled checks. The full offline suite gate is the strict-marker run with `-m 'not live_model'` in the qualified environment and the independently triggered Ubuntu job.

The local wheel built from the revised README has SHA-256 `f872643cc6deff225713e5ebff4442de732d84a54f4434177f71dd65c4a4a101`. The presentation does not change runtime code, prompts, provider behavior, dependency pins or the original evidence bytes. This pass makes zero hosted inference requests and does not execute the frozen benchmark.

The gate is operator review after current local and exact-SHA hosted verification. Phase 17 recording, publication choice, tag authorization, signed-out checks and formal submissions are separate operator actions.
