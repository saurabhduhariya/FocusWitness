# FocusWitness fixture family and independent oracle provenance

Updated December 13, 2026 (IST). Covers **Phase 3 Step 3.1** (`Author fixture family and independent oracle`).

## Authorship, licensing, and separation

- **Provenance & license**: Every static build under [fixtures/dev/](../fixtures/dev/) and [fixtures/controls/](../fixtures/controls/) was authored originally for FocusWitness and is distributed under the repository's MIT [LICENSE](../LICENSE). No third-party fixture files or external assets are bundled.
- **Root separation**: Compiled fixture builds (`index.html`, `styles.css`, `app.js`) contain zero inline `<script>`, zero inline `<style>`, zero external requests, and zero fault/oracle markers. All ground-truth expectations live separately in [step31_matrix.json](../cases/oracle/step31_matrix.json), and verified three-reset browser trace receipts live in [step-3.1-traces.json](../evidence/fixtures/step-3.1-traces.json).
- **CSP compatibility**: Each compiled root consists solely of three regular static files (`app.js`, `index.html`, `styles.css`), verified by `focuswitness.config.resolve_build_ref` and served in tests under `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'`.
- **Phase 1 retained probe assets**: [bookings.html](../fixtures/dev/probe/bookings.html), [focus_candidate.html](../fixtures/dev/probe/focus_candidate.html), and [focus_reference.html](../fixtures/dev/probe/focus_reference.html) remain untouched to preserve Step 1.2 and Step 1.3 baseline evidence.

## Shared UI semantics

- Initial load places `document.activeElement` on `document.body` with all `<dialog>` elements closed.
- Actionable triggers inside table rows (`<th scope="row">`) or labelled group sections (`<section role="group" aria-labelledby="...">`) carry plain repeated button labels (`Edit` or `Modify`) without row/group names baked into button text.
- Visible focus rings (`3px solid #0b57d0`) are applied via `button:focus` and `button:focus-visible`.
- Opening a valid modal via `Enter` or `Space` displays a named `<dialog aria-labelledby="dialog-title">` containing an exact visible subject heading (`<h3 id="dialog-subject">`) and focuses the first focusable control inside (`Cancel` or `Close`), supporting both `Escape` and `Enter`/`Space` dismissal.
- Candidate and reference pairs share byte-identical `index.html`, `styles.css`, and open-dialog AX snapshots, differing only in their `app.js` close-event handler.

## Authored fixture inventory and independent oracle matrix

Verified across 3 independent sandboxed Chromium (`160.0.8195.19`, `chromium_sandbox=True`) context resets per variant in [test_fixture_truth.py](../tests/browser/test_fixture_truth.py):

| Variant ID | Build root | Tree SHA-256 (`index.html` + assets) | Layout / Pattern | Oracle outcome (`stage` / `reason`) | Final focus & opener state |
|---|---|---|---|---|---|
| `dev-candidate` | `fixtures/dev/candidate` | `65a21a060d04b73694ced3fa3d5bc592c1596a1aca49e47238cce4611354c5f0` | Table (`Alpha`, `Delta`) | `FOCUS_MISMATCH` (`final` / `wrong-focus`) | `Alpha / Edit` (`connected=true, visible=true`) |
| `dev-reference` | `fixtures/dev/reference` | `6fdc2ff8bea7dbf507f1c413054a64c59e237d5a434c275684cdab6b8029eb0e` | Table (`Alpha`, `Delta`) | `PASS` (`—` / `focus-restored`) | `Delta / Edit` (`connected=true, visible=true`) |
| `dev-group-candidate` | `fixtures/dev/group-candidate` | `c937f37af7eefea6777ff68aec7ddab4b4084139fe28025614b0f943f27eab79` | Group (`Alpha`, `Delta`) | `FOCUS_MISMATCH` (`final` / `wrong-focus`) | `Alpha / Edit` (`connected=true, visible=true`) |
| `dev-group-reference` | `fixtures/dev/group-reference` | `bbe1abcbe2ae3fddada6fcf4967602db5473d4795a9321eb4cc069a339b04370` | Group (`Alpha`, `Delta`) | `PASS` (`—` / `focus-restored`) | `Delta / Edit` (`connected=true, visible=true`) |
| `reordered-rows-candidate` | `fixtures/controls/reordered-rows-candidate` | `d00c2ef44bbf4f6c2b1789fed7e78a50bdb2302987349d2b7060de72532296b8` | Table (`Delta`, `Alpha`, 1 `Tab`) | `FOCUS_MISMATCH` (`final` / `wrong-focus`) | `Alpha / Edit` (`connected=true, visible=true`) |
| `reordered-rows-reference` | `fixtures/controls/reordered-rows-reference` | `b882df6532e05cfcd594ff8c624914232c192625492574739ee1f0632c6b223d` | Table (`Delta`, `Alpha`, 1 `Tab`) | `PASS` (`—` / `focus-restored`) | `Delta / Edit` (`connected=true, visible=true`) |
| `changed-names-candidate` | `fixtures/controls/changed-names-candidate` | `bdeca3b400ca068137f583e9b608634b29a2bb30734a32916b1cb6120ea0c867` | Table (`Cedar`, `Juniper`; `Modify` / `Close`) | `FOCUS_MISMATCH` (`final` / `wrong-focus`) | `Cedar / Modify` (`connected=true, visible=true`) |
| `changed-names-reference` | `fixtures/controls/changed-names-reference` | `b572b1572a9be094342e7c05a5a81594e4cef1803642de4d91072862b8b7345b` | Table (`Cedar`, `Juniper`; `Modify` / `Close`) | `PASS` (`—` / `focus-restored`) | `Juniper / Modify` (`connected=true, visible=true`) |
| `duplicate-row` | `fixtures/controls/duplicate-row` | `5b7cd57672d43e901b4812279f129a5d662ba43d9a5f8f883930e14f715eb05a` | Two `Delta` rows | `AMBIGUOUS` (`initial` / `ambiguous-subject`) | Aborted before navigation |
| `missing-button` | `fixtures/controls/missing-button` | `06621174ebe78a8ff480523a7bb3eb38b4c29689d684da228151f02aba7b7e37` | `Delta` row has `View` only | `UNREACHED` (`initial` / `target-missing`) | Aborted before navigation |
| `never-open` | `fixtures/controls/never-open` | `49c39c051d51eebd38378067c6031851508200f77297f1c536b1009b71a48654` | Click handler omits `showModal()` | `UNREACHED` (`open` / `dialog-not-open`) | Aborted at open (`connected=true, visible=true`) |
| `hidden-dialog` | `fixtures/controls/hidden-dialog` | `3d37c32e90a6abb7955c7c98208264e02a996c5b750f9a35045c46575b99ac03` | `showModal()` + `.collapsed` (`display: none`) | `UNREACHED` (`open` / `dialog-not-open`) | DOM `dialog[open]` present yet hidden (`connected=true`) |
| `wrong-subject` | `fixtures/controls/wrong-subject` | `0335138be5987b454f70e7cc98448daa9f55e72bbc52f129e1215bc5265e6874` | `Delta / Edit` shows `Alpha` heading | `UNREACHED` (`open` / `subject-unverified`) | Aborted at open (`connected=true, visible=true`) |
| `never-close` | `fixtures/controls/never-close` | `fcf96be00ccaf8bbc241c9855bd1e748f50749c53a797f5a8ade75acc72a7367` | `cancel` / `Cancel` omit `close()` | `UNREACHED` (`closed` / `dialog-not-closed`) | Modal stays open (`connected=true, visible=true`) |
| `removed-trigger` | `fixtures/controls/removed-trigger` | `e4e6932c2d557d77e6b5208cc1d96d6768204f046881f46200c23e4858344c60` | `invokerButton.remove()` on close | `REMOVED` (`final` / `opener-removed`) | `body` (`connected=false, visible=false`) |
| `hidden-opener` | `fixtures/controls/hidden-opener` | `9a5144d885c303eac58b9c1b4ab7482cbcafd1f0c138bd253eb096f2d7801d11` | `invokerButton.hidden = true` + `.collapsed` | `ERROR` (`final` / `unsupported-target`) | `body` (`connected=true, visible=false`) |
| `confirmed-alternative` | `fixtures/controls/confirmed-alternative` | `c71f6f1aa52e47604c939d423e69609701c4e668588b9ba153998bf0dedd269f` | `invokerButton.remove()` + `Add booking` focus | `PASS` under `invoker_or_alternative` (`REMOVED` under `invoker`) | `Add booking` (`connected=false, visible=false`) |
| `pageerror` | `fixtures/controls/pageerror` | `1847086dfd4647026cc86e46bc2257d7543ff953cb4100ce0ab33c6124771a22` | Uncaught `TypeError` in `close` handler | `ERROR` (`closed` / `page-error`) | Rejected before comparison (`pageerror` captured) |
| `clean-control` | `fixtures/controls/clean-control` | `6fdc2ff8bea7dbf507f1c413054a64c59e237d5a434c275684cdab6b8029eb0e` | Clean control build matching `dev-reference` | `PASS` (`—` / `focus-restored`) | `Delta / Edit` (`connected=true, visible=true`) |

## Verification commands

```fish
set -lx PLAYWRIGHT_BROWSERS_PATH "$PWD/.ms-playwright"
set -lx PYTEST_DISABLE_PLUGIN_AUTOLOAD 1
.venv/bin/python -m pytest -q tests/browser/test_fixture_truth.py
```
