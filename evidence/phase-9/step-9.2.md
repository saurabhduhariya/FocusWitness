# Step 9.2 approved file publication

December 15, 2026 (IST). The publisher checks the sealed run, regenerates the test with the installed compiler and previews the focus comparison, verdict, run ID, SHA-256 and canonical destination. It requires an explicit `yes` for each transaction. The private write-ahead journal binds approval to that run, digest, basename and pinned directory identity. The sealed investigation stays immutable.

Publication uses Linux directory file descriptors and a private unnamed temporary inode in the selected existing directory. The file is synced before the final hard link, which cannot replace an existing name. The anonymous inode disappears when its descriptor closes if the link failed or the process died first. A successful link syncs the parent directory. An identical existing file is idempotent and a different or unsafe entry is preserved. Hosts without the required filesystem operations return an error. Recovery reads the journal and hashes the existing destination. It writes an audit receipt for the observed outcome, and a missing or changed output requires a fresh approval.

## Verification

- `.venv/bin/python -m pytest -q tests/integration/test_evidence.py tests/integration/test_publish.py` passed 49 checks in 3.09 s, exit 0, before the last symlink-race case was added. The two publishers reached the link operation concurrently. Different bytes produced one winner and one conflict. Matching bytes produced one write and one identical receipt.
- The crash tests delivered actual SIGKILL before and after the link. Recovery recognized a completed matching link, reported a missing output before the link and preserved later developer bytes after a crash. Keyboard interruption immediately after linking also produced a recovered receipt. The suite covered denial, EOF, cancellation, expiry, changed evidence, changed directories, inserted symlinks, an unsupported link, pre-existing files and a hash-consistent bundle with untrusted source.
- An offline smoke run imported the reviewed synthetic witness archive, verified both that paired record and the real candidate-only record from Step 9.1, and published each to an empty temporary project. It supplied scripted approval input solely for the test. Both published hashes matched their certified files, repeats reported `identical`, and denial left no output. The two seals verified unchanged. [Redacted publication receipts](step-9.2-publication.json)
- The first broader regression run reported 211 passes and two failures because its explorer doubles supplied only the existing `live` flag. The telemetry handoff now records provider metadata only when the SDK supplies a typed record. The final regression command below passed **213 tests in 9.40 s**, with two browser tests deselected, exit 0. This includes all 50 Phase 9 tests. Ruff lint, Ruff format and the diff check exited 0.
- Total Groq requests for Phase 9 were zero. The Step 6.2 live quota record remains in the tracker.

## Reproduction

```fish
.venv/bin/python -m pytest -q tests/integration/test_evidence.py tests/integration/test_publish.py
.venv/bin/python -m pytest -q -m 'not browser and not live_model' tests/integration/test_evidence.py tests/integration/test_publish.py tests/integration/test_investigate.py tests/unit/test_state.py tests/unit/test_contracts.py
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

Files include `publish.py`, the shared pinned filesystem helpers, `tests/integration/test_publish.py`, the typed synthetic run fixture, redacted receipts and tracker updates. The publication step took approximately seven minutes elapsed on the local Linux checkout. The tests exercised filesystem support on that checkout. Release installation and CLI work have separate gates.

**GO for Step 10.1.** Phase 9 meets the evidence integrity and publication requirements. The next step wires the verified backend into the CLI.
