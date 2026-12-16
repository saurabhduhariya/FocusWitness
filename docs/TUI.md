# FocusWitness terminal workspace

From the project root with the locked environment and Linux terminal:

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
.venv/bin/focuswitness tui
```

The dashboard runs local diagnostics in the background. Opening it requires no provider credential. Rich 15.0.0 is a direct dependency and was already in the project lock through OpenMinion. The terminal driver uses Python's curses support. Run `focuswitness tui --plain` for a text dashboard or use the existing CLI commands for scripted and JSON output.

**Workspace** has the daily actions for starting an investigation, opening saved evidence, and verifying a regression test. **Resources** has the bundled demonstration, project insights, diagnostics, and exit. The readiness panel reports local checks and the selected profile. At narrow widths the information moves below the menu.

## Judge walkthrough

1. Choose **Quick-start demonstration** or press **4** on the dashboard to open the bundled verified witness directly. Use **Investigations & evidence** to browse up to six saved runs from the first 256 entries in the configured run root. The list shows verified report summaries, modes, verdicts and seal timestamps. Missing seals are marked incomplete and failed checks are marked invalid. **Open saved investigation** accepts a path directly. The recorded label stays visible as you move through the evidence.
2. The recording opens with the complaint, confirmed behavior and completed verdict. Press **←/→** to step, **Space** to play or pause, and **R** to restart. The archive contains independent browser traces and detached test results. SDK observation pages and provider measurements are unavailable in this example.
3. Open **View verdict** and **Compare builds**. Both builds open and dismiss Delta's booking dialog. The candidate lands on Alpha's Edit button. The reference returns to Delta's Edit button. The same standalone test failed three times on the candidate and passed three times on the reference. **Focus trace** aligns the recorded lifecycle steps, highlights the first observed divergence, and shows the actual dismissal key. **Full trace and times** opens the original traces. **Detailed comparison** shows the separate dialog observations.
4. Use **Preview test** to review the generated source. **Evidence details** shows the verified manifest inventory and sizes. **Full paths and SHA-256** opens the complete source and digest list. From there, **Observed controls** shows what was captured. **Export test** opens the separate approval prompt for an exact file hash and destination. Enter `yes` only when you want to write that file.
5. Choose **Run offline replay** to create a new linked run with sandboxed Chromium and the detached pytest environment. The replay has its own mode banner, separate candidate and reference progress, and completed detached check counts. From **Verify regression test**, **Check test on reordered fixtures** runs the existing exact-byte portability check.
6. Open **Project insights** to find **Evaluation dashboard** for the original and reliability v2 scores and **SDK engineering findings** for the measured adapter limitations and their evidence paths.

Use **↑/↓**, **Tab**, **Enter**, or the number shown next to an action. Use **Page Up/Down** to scroll. **Esc** goes back or requests cancellation during an operation. **?** opens help. **Q** exits the workspace. At an active approval or investigation, **Ctrl+C** requests cancellation and waits for cleanup.

## Run a live investigation

```bash
.venv/bin/focuswitness tui --provider gemini --project-root . --run-root runs
```

Choose **New investigation** and pick a source.

- **Try the booking example** opens the reviewed bundled pair with its complaint and supplied intent draft.
- **Open an existing case** reads a reviewed case JSON describing the complaint, build locations, and any supplied draft.
- **Investigate your own application** asks for a complaint, a reviewed static candidate, an optional reference, and an optional entry document. The default entry is `index.html`. Press **F2** to insert the bundled complaint for editing. Build authorization uses the existing CLI rules.

The consent screen shows the selected provider, data categories, reference isolation, and existing request and exploration limits. Choose **Authorize hosted requests** explicitly. If the case has no supplied draft, this permits the optional hosted extraction of the complaint. When drafting falls back to manual entry, the review shows the sanitized failure category and any HTTP status received. The reference build stays local.

Read **Expected final focus** and **Reported incorrect focus** separately. The latter is part of the complaint. Use **Edit individual fields** for guided corrections or **View or edit advanced JSON** to change multiple fields together. Both editors use the same validation as the CLI. Select **Confirm expected behavior** to finalize the intent and begin exploration.

Use **Esc** to return to earlier input screens with entered values intact. Going back from disclosure or intent review closes the pending run through the cancellation workflow. Retrying from the inputs requires new consent. Once exploration is active, **Esc** requests cancellation and waits for cleanup.

For a recorded case with nonbundled builds, select **Replay with local builds** to provide the authorized build paths. The workflow uses the existing CLI snapshot, approval, evidence and verifier paths. New runs and export receipts use the selected private run root.

The timeline displays the stages and measurements the active adapter emitted. An unavailable request-start, HTTP or token measurement stays unavailable. Late cancellation waits for bounded network or browser cleanup. If you already approved an export, review its final publication receipt to see whether the write completed.

When the hosted provider becomes unavailable during exploration, the result is **INCONCLUSIVE**. The complaint remains unresolved, and any sealed evidence is still available to inspect.

Interactive CLI jobs run in detached subprocesses. Their standard streams go to the null device, and the activity panel receives structured events over a private channel. Curses keeps control of the interactive terminal through screen changes, resize, and worker cleanup. The plain dashboard and scripted CLI continue to use their usual output streams.

[Phase 14 verification](../evidence/phase-14/README.md) · [Recorded bundle](../examples/recorded-run/README.md) · [Evaluation protocol](EVALUATION.md)
