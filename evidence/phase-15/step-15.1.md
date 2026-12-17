# Step 15.1 · Clean installation and detached reproduction

**Baseline** `c957d98c2dcfbc41a5a505dcce0fbf407f9f5c67`, clean `main` matching `origin/main`. The previous comprehensive checkpoint was Phase 14's 712 offline tests with 16 live tests deselected. The terminal-worker fixes after it had targeted offline coverage. [Phase 14 checkpoint](../phase-14/README.md#offline-checkpoint)

## Changes and release inputs

The release candidate is `0.1.0rc1`, following the initial `0.0.0` development package. `pyproject.toml` sets the version and release description and retains the MIT license, README, CPython 3.11 range, console entry point and runtime pins. `focuswitness --version` reads installed metadata. `doctor` reports the supported platform, Rich version and required package resources, including missing resources and the reinstall remedy. The packaged archive still provides the trusted dev and reordered fixtures, Groq and Gemini profiles and sealed booking example. The installed package also includes the standalone template, detached lock, certification bootstrap and TUI insight data.

The baseline provided `uv.lock` and `requirements-export.lock`. Phase 15 generated `requirements.lock` with `uv export --locked --group build --no-emit-project --no-header --output-file requirements.lock`. A second export compared byte-for-byte. `uv lock --check --offline` exited 0. The two build pins were already declared by setuptools' build system and now also have hashes in the build group. All 49 prior third-party lock records retained their versions and artifact hashes. All seven detached pins and selected hashes match wheel entries in the application lock. The shipped export lock and reviewed resource archives retained their original bytes. `.gitignore` adds `*.local.md` and `/NOTES.local/` for private Markdown drafts. The baseline had no untracked Markdown outside existing ignore rules.

The [judge command card](../../docs/JUDGE_SETUP.md) supersedes the older Groq-primary judge example and uses the established explicit Gemini profile for optional future inference. The fixture CLI prints the actual selected reference port. The offline command card and harness read the sealed packaged recording. The Team Access Management investigation remains inconclusive. [Release decisions](../../docs/DECISIONS.md) · [Dependency licenses](dependency-licenses.md)

## Host, tooling and browser

| Item | Observed result |
|---|---|
| Host | Garuda Linux x86-64, Linux `7.3.8-zen1-1-zen`. Judge target is Ubuntu 24.04 LTS x86-64. |
| uv | Official standalone `0.13.14`, archive verified against published SHA-256 `7102a7a85acbd33cd847451ead0b1e955ce28029e17ddb6bcc2bbc35f8fa2595`. |
| Python | CPython `3.11.18`. After the bandwidth instruction, fresh venvs used `$repo/.uv-python/cpython-3.11.18-linux-x86_64-gnu/bin/python3.11`, independent prefixes and no system site-packages. The earlier local uv download used a disposable Python directory and reported an existing user-bin alias. The downloaded and cached interpreter executables have the same SHA-256 `eed32a3ff756abe8dfd01a29afe8044f3ce63928aedd5767b92f106a097aebd1`. The exact fresh judge-card bootstrap with `--no-bin` remains pending hosted CI. |
| Build tools | setuptools `80.9.0`, wheel `0.45.1`, Ruff `0.17.7`. |
| Browser | Playwright `1.66.0` installed Chrome for Testing Headless Shell `160.0.8195.19`, revision `1259`, and FFmpeg revision `1013` with `install --only-shell chromium`. Garuda selected Playwright's Ubuntu 24.04 fallback. Both interpreter types selected the same cache and revision. |
| Executable | `$PLAYWRIGHT_BROWSERS_PATH/chromium_headless_shell-1259/chrome-headless-shell-linux64/chrome-headless-shell`. Fresh cache and existing cache executable SHA-256 matched at `62404d328d63a83b1c99116d53f3df17e51b9e7a2804edb9d7b99c829b63c06f`. `ldd` reported no missing libraries. |
| Sandbox | Actual Chromium launch and disposable contexts passed with `chromium_sandbox=True`. Ubuntu system-package installation and the AppArmor user namespace profile require hosted verification. Garuda has no `apt-get`. |

Ubuntu system dependencies include GLib, NSS/NSPR, ATK, CUPS, X11/XCB/XKB, GBM, Pango, Cairo, ALSA, D-Bus, fonts and supporting libraries. `python -m playwright install --with-deps --only-shell chromium` resolves the pinned Playwright Ubuntu package list. [Browser installation reference](https://playwright.dev/python/docs/browsers)

## Clean installs and wheel

Clean directories were created outside the checkout with `uv venv --no-project --python "$python"`. `uv pip sync --require-hashes --only-binary :all:` installed 51 locked dependencies in each application environment and seven in the export environment. `uv pip install --offline --no-build-isolation --no-deps --editable .` installed the application in the first venv. `uv build --offline --wheel --no-build-isolation --python "$release/editable/bin/python" --out-dir "$release/final-dist"` built the wheel, and `uv pip install --offline --no-deps` installed it in the second venv. `uv pip check` reported 52 compatible distributions in each app venv and seven in the detached venv. The runtime-only wheel smoke also passed doctor, dashboard and fresh replay after syncing 44 runtime dependencies, with pytest, Ruff, setuptools, wheel and packaging absent from the application interpreter.

The later clean reinstall ran all uv commands offline using the existing 330 MB project `.uv-cache`. It used new editable, wheel and export venvs under `/tmp/focuswitness-phase15-offline.3egYeo` and the existing browser cache. The locked installation and dependency checks exited 0. There were zero local artifact downloads after the 20 MB instruction. The earlier standalone uv, Python, dependency and browser downloads predated that instruction and had already exceeded 20 MB.

The installed wheel imported from its own `site-packages` while the working directory was outside the repository and its Python path was isolated. The wheel contained the expected 43 package files plus six metadata and license files, and the package files matched their source bytes. Inspection confirmed `focuswitness = focuswitness.cli:main`, package version and description, README payload, four direct runtime requirements and the MIT license file. The final locally tested `focuswitness-0.1.0rc1-py3-none-any.whl` is in the ignored `dist/` directory, SHA-256 `267d74949e942ac06e5d4e78ec0db4d9cf998e1b85cf353d13362b9603b53dc6`. Earlier rebuilds produced different wheel hashes. Comparing two earlier builds found the same bytes in all 49 members and different ZIP timestamps in six members.

Detached inventory from `requirements-export.lock` and the installed interpreter audit: `greenlet 3.5.6`, `iniconfig 2.3.1`, `packaging 26.4`, `playwright 1.66.0`, `pluggy 1.7.0`, `pygments 2.21.0` and `pytest 9.2.0`. Both `openminion` and `focuswitness` were absent. `doctor` rejected a non-detached interpreter and reported a missing browser and missing resources in the targeted regression test.

## Actual judge workflows

Both clean application installs passed `scripts/check_distribution.py` using the freshly downloaded browser cache and the fresh detached venv. The commands ran in unrelated temporary directories with an allowlisted environment. The checkout path `examples/recorded-run` and its packaged `recorded-run` alias were exercised by the CLI tests and the outside-checkout harness respectively.

| Command | Exit | Result on both installations |
|---|---:|---|
| `focuswitness --version` | 0 | `focuswitness 0.1.0rc1` |
| `focuswitness doctor` | 0 | All components healthy, including Chromium `160.0.8195.19`, required data and exact detached inventory. |
| `focuswitness inspect recorded-run` | 0 | Sealed `recorded` `WITNESSED`. |
| `focuswitness verify recorded-run --fresh-browser` | 0 | New linked `replay` `WITNESSED` with identical generated bytes and six detached results `1,1,1,0,0,0`. |
| `focuswitness check-export recorded-run --shuffle-rows` | 0 | `shuffled` comparison, fresh `replay` `WITNESSED`, identical generated bytes and six results `1,1,1,0,0,0`. |
| `focuswitness tui --plain` | 0 | Plain FocusWitness dashboard and environment diagnostics rendered. |
| `focuswitness fixtures --set dev` and approved `export recorded-run` | 0 (ready and export) | Both loopback roles served from installed resources. The exported file matched the certified recording. |
| Standalone `pytest` on candidate | 1 | Exactly one failure, `FocusReturnMismatch` in `test_focus_return` at line 785. Expected Delta's Edit, observed Alpha's Edit. |
| Standalone `pytest` on reference | 0 | Exactly one pass. |

The independently executed file had SHA-256 `533c20900d079bd697d6053531048157648760c542a68ef756c30f91ccb7e3ce` before and after both runs. Detached execution used isolated mode, `--noconftest`, an empty pytest configuration and no plugin autoload. Both replay envelopes reported no new provider requests. The sealed example archive SHA-256 was `1c0f887cf894d1f4a8bad9dd4eb618a9cee880dfe06b3451a3525159c920d659`. Historical fixture, corpus, evaluation, SDK and example paths had zero Git differences against baseline.

## Offline release checkpoint

Targeted `pytest -q --strict-markers tests/integration/test_distribution.py tests/integration/test_preflight.py tests/e2e/test_cli_offline.py` returned exit 0, **13 passed** in 38.46 s. It used the clean editable and detached interpreters with the existing sandboxed Chromium revision 1259. The full offline run used the same qualified browser executable. Ruff lint, Ruff formatting and whitespace checks passed.

The first full run overlapped with installed smoke testing. Two worker-cleanup assertions in `tests/integration/test_exposure.py` saw browser workers owned by the other verification process. It was interrupted with exit 2 after 236 passes and two failures. A subsequent serial attempt was interrupted before its report could be retained. The final run used fresh cached-interpreter environments and ran browser workflows serially. `pytest -q --strict-markers --tb=short --show-capture=no -m 'not live_model' --junitxml=...` exited 0 with **729 passed, 16 deselected** in **850.93 s**. JUnit confirmed 729 test cases, zero failures, zero errors and zero skips. The final editable and wheel smoke, Ruff lint, Ruff formatting and whitespace checks all exited 0. Private transcripts and JUnit are under the ignored `.runtime/phase15-validation/` directory. No hosted inference or measured benchmark runs were executed.

**Provisional local pass. GO for Step 15.2.** The final offline test and smoke batch occupied approximately 15 minutes. At the local gate, fresh acquisition with the exact judge card, Ubuntu system library installation and sandboxed replay on hosted Ubuntu were pending. [Subsequent hosted qualification](step-15.2.md#hosted-pass-and-candidate-approval)
