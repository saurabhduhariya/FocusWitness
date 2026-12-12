# Manual setup checklist

## A. Mandatory before Phase 1

### Make one real model available

Phase 1 begins with a real model as a prerequisite. Ollama 0.40.21 is installed on Garuda. The system service is inactive. A temporary user-mode server passed `/api/version` and `/api/tags`; the current model stores contain only cloud references.

1. Review the [qwen2.5:3b model and license](https://ollama.com/library/qwen2.5:3b). The plan's trial is the Q4_K_M model, about **1.9 GB** to download. Budget roughly **2.5–3.5 GiB free for the CPU inference process** at short context as a planning estimate, plus memory for Chromium and the desktop. Available RAM during setup was 2.3 GiB. Close memory-heavy apps and use `free -h` before the trial. GPU acceleration was unverified. The model's tool support and the native local structured-output API make it a reasonable first test. Record actual memory and cold/warm timing in the feasibility step.
2. In a Fish terminal at the project root, start the local service. Leave this terminal open.

   ```fish
   mkdir -p .runtime/ollama-models
   env OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_MODELS="$PWD/.runtime/ollama-models" ollama serve
   ```

3. In a second terminal, run these commands when ready for the download.

   ```fish
   curl --fail --silent --show-error http://127.0.0.1:11434/api/version
   ollama pull qwen2.5:3b
   ollama list
   ollama show qwen2.5:3b
   curl --fail --silent --show-error http://127.0.0.1:11434/api/tags
   ```

   Expected results are a server version, a `qwen2.5:3b` manifest and its digest, and the model's declared capabilities. To check basic direct inference with a synthetic prompt, run `ollama run qwen2.5:3b 'Reply with the sum of 12 and 7.'`. An actual response verifies basic inference. The genuine SDK request and tool-call reliability are Phase 1 steps.

4. Tell the next session which model tag/digest is available and that it may run the synthetic Phase 1 requests. Report approximate remaining focused hours so the plan's 46-hour P0 schedule can be checked. If the model fails to fit, the smaller [qwen3:1.7b](https://ollama.com/library/qwen3:1.7b) is a 1.4 GB tool-capable candidate. Change the private profile explicitly and record the change. An already authorized hosted model with synthetic data is also a valid Phase 1 route.

If moving to another Garuda machine that lacks Ollama, use `sudo pacman -Syu ollama` with administrative approval, then `ollama --version` and the user-mode startup above. A privileged service is optional on this host. If you choose it, use `sudo systemctl start ollama.service` and check `systemctl is-active ollama.service`. The installed unit stores models in `/var/lib/ollama`. Avoid starting both instances on port 11434. [Arch Ollama instructions](https://wiki.archlinux.org/title/Ollama) · [Ollama local-only setup](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

## B. Recommended and non-blocking

- **Verify the live event clock early.** Sign in at the [DoraHacks event](https://dorahacks.io/hackathon/2418/detail), open the event's registration/submission form, and record the displayed deadline, local timezone, eligibility and PR destination. Exact controls and fields were unavailable in setup. Compare to the [organizer rules](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5), the December 17 23:30 IST internal target and the latest [Discord announcement](https://discord.gg/cortensor). Give the next session the verified cutoff and destination. Public confirmation of the date is enough to continue preparing the code.
- **Use an ordinary terminal for the browser check.** Chromium passed on this Garuda host with its sandbox enabled outside the restricted command environment. Run the README commands in Fish. Verify both setup tests pass. Use non-root Ubuntu 24.04 x86-64 if the host policy prevents a sandboxed browser. No Chromium libraries were missing. If another Arch host reports a missing soname, run `ldd` on the browser named in the error, then `pacman -F libNAME.so` using the reported soname to identify the supplying package. Install only that verified package with administrative approval. Common names already present here include `nss`, `nspr`, `glib2`, `gtk3`, `at-spi2-core`, `alsa-lib`, `libxkbcommon` and `libcups`. [Supported Linux targets](https://playwright.dev/python/docs/intro#system-requirements)
- **GitHub CLI, if convenient.** Git and repository identity are already configured. For a CLI workflow, install `github-cli` with `sudo pacman -Syu github-cli` if you authorize the system package operation. Then run `gh auth login --hostname github.com --web`, complete the browser authorization and verify `gh auth status`. GitHub's website also supports the account actions below. No credentials or auth status output are needed in chat.

## C. Required before submission

1. **Complete event participation.** Sign in to [DoraHacks](https://dorahacks.io/hackathon/2418/detail), register if the form requires it and confirm entrant eligibility. On [OpenMinion GitHub](https://github.com/openminion/openminion), click **Fork**, create the fork under your account, and click **Star** on the upstream repo. In a separate authorized checkout directory, clone your fork with `git clone https://github.com/YOUR_GITHUB_LOGIN/openminion.git`, replacing the login. Follow [OpenMinion](https://github.com/openminion) and [Cortensor](https://github.com/cortensor) on GitHub and [OpenMinion](https://x.com/OpenMinion) and [Cortensor](https://x.com/cortensor) on X. Verify each account shows its followed state and the local clone has the expected origin. [Organizer participation instructions](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5#how-to-participate)
2. **Prepare public source.** `git remote get-url origin` already identifies the existing FocusWitness GitHub remote. Open that repository in a signed-out window to verify visibility. If you own it and choose to make it public, use **Settings → General → Danger Zone → Change repository visibility** after reviewing what the tag and history disclose. If an entirely new repository is needed, open [GitHub New Repository](https://github.com/new), enter `focuswitness`, select **Public** and leave initialization unchecked. Then explicitly repoint the existing remote with `git remote set-url origin https://github.com/YOUR_GITHUB_LOGIN/focuswitness.git`. Verify with `git remote -v`. A new repository is unnecessary if the current remote is suitable.
3. **Publish and submit after release verification.** Confirm the current destination and cutoff from the event and organizer announcements. Publish the authorized release tag and source, then open a PR with the working example, SDK workflow, tested-building-blocks note, learning note and public 1–5 minute video. If the organizer confirms [community-projects](https://github.com/cortensor/community-projects), fork it, create the documented developer branch, add `apps/focuswitness/` and submit to the confirmed branch. Follow live ownership metadata instructions because the root listing currently lacks the README's named registry. In DoraHacks, use the event's submission control, enter the matching public project and demo URLs and submit. Validate the repository, tag, demo, PR and BUIDL in a signed-out window. Keep both submission URLs and redacted timestamps. Review original MIT work and third-party notices before public posting.

## D. Optional hosted access

Join the [Cortensor Discord](https://discord.gg/cortensor) and use the advertised event/support channel to ask the hackathon team for Portal access or capacity for Gemma4. Request the authorized endpoint, exact model alias, quota and terms. Access depends on provisioning. The [organizer brief](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5#what-to-build) states Portal is optional.

When the organizer supplies access and you authorize a hosted synthetic check, create a separate private SDK home using the procedure in [OpenMinion notes](OPENMINION.md). Begin with a fresh SDK root and do not copy the local Ollama profile into it. In Fish, load the key without echoing it with `read --silent --prompt-str 'Cortensor Portal key: ' --export CORTENSOR_API_KEY`. In the private SDK directory, use the isolated invocation from the notes with `CORTENSOR_API_KEY="$CORTENSOR_API_KEY"` included in the environment and `setup --provider cortensor-portal --agent cortensor-portal --model YOUR_AUTHORIZED_MODEL_ID --no-focus` in place of `doctor`. Run the normal `doctor` check and confirm the intended provider and alias. Request actual hosted inference separately using authorized synthetic content. Clear the temporary variable with `set --erase CORTENSOR_API_KEY`. Tell the next session only the authorized model alias, quota constraints and whether the check passed.
