# FocusWitness terminal workspace

From the project root with the locked environment and Linux terminal:

```bash
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$PWD/.venv-export/bin/python"
.venv/bin/focuswitness tui
```

The dashboard runs local diagnostics in the background. Opening it requires no provider credential. Rich 15.0.0 is a direct dependency and was already in the project lock through OpenMinion. The terminal driver uses Python's curses support. Run `focuswitness tui --plain` for a text dashboard or use the existing CLI commands for scripted and JSON output.

## Judge walkthrough

1. Choose **Explore recorded investigation** and **Bundled verified witness**. The recorded label stays visible on the timeline, verdict, comparison, trace, and test preview.
2. Press **→** to step through recorded host events. **Space** plays or pauses. The archive contains independent browser traces and detached test results. The SDK observation pages and provider measurements are unavailable in this example. **Observed controls** shows what the browser trace actually captured.
3. Open **Verdict** and **Compare builds**. Both builds open and dismiss Delta's booking dialog. The candidate lands on Alpha's Edit button. The reference returns to Delta's Edit button. The same standalone test failed three times on the candidate and passed three times on the reference. **Focus trace** shows the actual keys and semantic focus at each recorded stage.
4. Use **Preview test** and **Evidence files** to review the generated source and sealed file inventory. **Approve export** shows a separate approval prompt for an exact file hash and destination. Enter `yes` only when you want to write that file.
5. Choose **Fresh offline replay** to create a new linked run with sandboxed Chromium and the detached pytest environment. The replay has its own mode banner and result. From the dashboard's **Verify regression test** menu, **Check test on reordered fixtures** runs the existing exact-byte portability check.
6. Open **Evaluation dashboard** for the original and reliability v2 scores, then **SDK engineering findings** for the measured adapter limitations and their evidence paths.

Use **↑/↓**, **Tab**, **Enter**, or the number shown next to an action. Use **Page Up/Down** to scroll. **Esc** goes back or requests cancellation during an operation. **?** opens help. **Q** exits the workspace. At an active approval or investigation, **Ctrl+C** requests cancellation and waits for cleanup.

## Run a live investigation

```bash
.venv/bin/focuswitness tui --provider gemini --project-root . --run-root runs
```

Select **New investigation** and choose the bundled booking example, an existing authorized case JSON, or reviewed local static builds within the project root. The selected profile is validated locally. The first prompt identifies the provider, model, and data disclosure. With no supplied draft, consenting permits bounded hosted extraction of the complaint. Review the proposed semantic opener, dismissal, and focus destination in the existing human confirmation prompt before authorizing exploration. The UI uses the CLI's existing limits of six drafting requests and eight exploration requests. Credential configuration and static-build policy are the same as for `author`.

For a recorded case with nonbundled builds, select **Replay an authorized local pair** to provide the build paths. The workflow uses the existing CLI snapshot, approval, evidence and verifier paths. New runs and export receipts use the selected private run root.

The timeline displays the stages and measurements the active adapter emitted. An unavailable request-start, HTTP or token measurement stays unavailable. Late cancellation waits for bounded network or browser cleanup. If you already approved an export, review its final publication receipt to see whether the write completed.

[Phase 14 verification](../evidence/phase-14/README.md) · [Recorded bundle](../examples/recorded-run/README.md) · [Evaluation protocol](EVALUATION.md)
