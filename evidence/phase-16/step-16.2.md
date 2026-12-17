# Step 16.2 · Release identity and submission metadata

Step 16.1 passed at `70fad083d4504546c7bbbc299041be99bd5c6979`. This step adds [STATUS](../../STATUS.md), [RELEASE](../../RELEASE.md), [PROJECTS.yml](../../PROJECTS.yml), and a [four-minute storyboard](../../docs/DEMO.md). The Phase 15 implementation, dependency and browser pins remain the release baseline. Local results and the final hosted source identity are recorded independently.

## Community repository inspection

On December 17, 2026, the [official community repository](https://github.com/cortensor/community-projects) reported default branch `main`, inspected at `819739cd17d1327923fa60219367d040f89d831d`. Its tree has an `apps/` directory, per-app registries, and no root registry or PR template file. The [repository README](https://github.com/cortensor/community-projects/blob/819739cd17d1327923fa60219367d040f89d831d/README.md) describes a root registry and mentions a PR template. The checked-in [app template](https://github.com/cortensor/community-projects/tree/819739cd17d1327923fa60219367d040f89d831d/apps/hello-world-bot) has `README.md`, `STATUS.md`, `RELEASE.md`, a license and a per-app `PROJECTS.yml`. Its registry is a YAML list of mappings with `name`, `category`, `owner`, `collaborators`, `status`, `created`, `version` and `tags`.

The prepared entry follows that list schema and would be placed at `apps/focuswitness/PROJECTS.yml` alongside the app files. The documented branch convention yields developer branch `dev-saurabhduhariya` and feature branch `dev-saurabhduhariya-focuswitness`. Ownership uses Saurabh Prajapat and the verified GitHub handle `@saurabhduhariya`. The creation date is from the first FocusWitness commit, with no collaborators listed. [Public owner profile](https://github.com/saurabhduhariya)

The [Hackathon #5 instructions](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5) require public source, a working example, a real model demo of one to five minutes, and both SDK notes. The organizer page still describes a dedicated PR destination without linking it. The Cortensor public repository inventory did not expose a named Hackathon #5 repository. The [DoraHacks event](https://dorahacks.io/hackathon/2418/detail) or official organizer channel must confirm the submission controls and PR destination before any external submission. Community metadata is prepared separately.

## Release controls

The existing GitHub source repository is private. Authorize public visibility or designate a public source destination in Phase 17. Final video, signed-out link checks, submission actions and any tag creation or push require operator coordination. The optional final-result screenshot requires the existing capture for the verified custom run. The documentation includes a reviewed genuine capture and the genuine app's archived booking comparison.

The current setup report has the personal workspace path redacted. The prior value remains in preserved Git history. Before exposing repository history, choose a publication path that serves a reviewed source tree without exposing the old absolute path. No tag or source publishing action is recorded here.

## Local final-candidate checks

The offline uv lock and its re-export matched. A fresh wheel environment used the cached interpreter and installed all hash-locked dependencies before the local wheel. `scripts/check_distribution.py` verified the distribution metadata, 43 package files, license and console entry point. Its outside-checkout doctor, inspect, fresh replay, reordered replay and plain TUI checks passed. The detached candidate and reference exited 1 at `FocusReturnMismatch` line 785 and 0 respectively, with identical test SHA-256 `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce`. The wheel SHA-256 is `28dafb8f3638bfbec31f5cb4f034fd2d187085dfb6fdc64f2318c41e7c7222dd`. Unpacked application and license bytes matched Phase 15, and only README metadata and its wheel record differed.

Ruff lint, format and Git whitespace checks exited 0. The release link check resolved 470 local file and anchor targets. The bounded names-only scan covered 1,263 current files or archive members, 81 wheel records and 1,603 reachable historical files or archive members before the candidate commit. It found no credential or raw signature patterns or private runtime artifacts. The one personal-path hit is the historical setup report described above. The frozen sources and evidence matched the Phase 15 evidence baseline. The installed schema check also matched the registry owner, date, proposed version and per-app field set. No hosted inference, benchmark execution or local toolchain download occurred.

**Hosted candidate qualification pending.** The final run must test the exact documentation candidate and record its own wheel digest.
