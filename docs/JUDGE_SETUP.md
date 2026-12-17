# Judge installation and offline reproduction

Use a normal, unprivileged Linux x86-64 session. The release target is Ubuntu 24.04 LTS. Garuda can use the Ubuntu 24.04 browser build through Playwright's fallback. The first setup needs Git, curl, tar, sha256sum, and network access to GitHub, PyPI, Playwright's browser CDN, and Ubuntu package repositories. Subsequent verification uses local files and loopback servers.

## Acquire Python and build the wheel

From the checkout root in Bash, run the following as a normal user. The versioned uv archive and [published checksum](https://github.com/astral-sh/uv/releases/download/0.13.14/uv-x86_64-unknown-linux-gnu.tar.gz.sha256) pin uv 0.13.14 and its managed CPython 3.11.18 download. uv is an installation tool. The fresh hosted acquisition and sandboxed Ubuntu execution passed in [Phase 15](../evidence/phase-15/step-15.2.md#hosted-pass-and-candidate-approval).

```bash
repo="$PWD"
release=$(mktemp -d)
archive=uv-x86_64-unknown-linux-gnu.tar.gz
curl -fsSL --retry 2 "https://github.com/astral-sh/uv/releases/download/0.13.14/$archive" \
    -o "$release/$archive"
(cd "$release" && printf '%s  %s\n' \
    7102a7a85acbd33cd847451ead0b1e955ce28029e17ddb6bcc2bbc35f8fa2595 "$archive" \
    | sha256sum -c && tar -xzf "$archive") || exit 1
uv="$release/uv-x86_64-unknown-linux-gnu/uv"
export UV_PYTHON_INSTALL_DIR="$release/python" UV_CACHE_DIR="$release/cache"
"$uv" python install --no-bin 3.11.18
python=$("$uv" python find --managed-python 3.11.18)
printf '%s\n' "$python"
"$python" --version

for name in editable wheel export; do
    "$uv" venv --no-project --python "$python" "$release/$name"
done
for name in editable wheel; do
    "$uv" pip sync --python "$release/$name/bin/python" --require-hashes \
        --only-binary :all: requirements.lock
done
"$uv" pip sync --python "$release/export/bin/python" --require-hashes \
    --only-binary :all: requirements-export.lock
"$uv" pip install --offline --python "$release/editable/bin/python" \
    --no-build-isolation --no-deps --editable .
"$uv" build --offline --wheel --no-build-isolation \
    --python "$release/editable/bin/python" --out-dir "$release/dist"
wheel="$release/dist/focuswitness-0.1.0rc1-py3-none-any.whl"
sha256sum "$wheel"
"$uv" pip install --offline --python "$release/wheel/bin/python" --no-deps "$wheel"
"$uv" pip check --python "$release/wheel/bin/python"
```

## Install the browser

Playwright 1.66.0 installs Chromium Headless Shell 160.0.8195.19, revision 1259, and FFmpeg revision 1013. The absolute cache path below is shared by the application and detached interpreter. Keep it set in both terminals. The initial download and browser cache are separate from the wheel. `--with-deps` installs Ubuntu's required X11, NSS, GLib, ALSA, GBM, font and other runtime packages and may require sudo. Use the Playwright installer to obtain the version-specific package list. On Garuda, omit `--with-deps` and use the [host library checklist](planning/MANUAL_SETUP.md). The browser requires user namespaces for its sandbox. If local Ubuntu AppArmor policy blocks them, ask the machine administrator to permit `userns` for the installed browser executable. [Playwright browser installation](https://playwright.dev/python/docs/browsers)

```bash
export PLAYWRIGHT_BROWSERS_PATH="$release/chromium"
export FOCUSWITNESS_EXPORT_PYTHON="$release/export/bin/python"
app="$release/wheel/bin/focuswitness"
"$release/wheel/bin/python" -m playwright install --with-deps --only-shell chromium
```

## Run the offline checks

```bash
outside=$(mktemp -d)
cd "$outside"
"$app" --version
"$app" doctor
"$app" inspect recorded-run
"$app" verify recorded-run --fresh-browser
"$app" check-export recorded-run --shuffle-rows
"$app" tui --plain
```

From the checkout, `examples/recorded-run` selects the same reviewed archive. `inspect` reads the sealed recording, including its historical authoring provenance. `verify` launches fresh sandboxed Chromium. `check-export` checks the same certified test against both reordered fixtures in the detached Python environment. These commands require no credentials and send no hosted requests. The default private run directory is `./runs`. Use `--run-root /absolute/private/path` to select another location. Use `"$app" tui` in an interactive terminal.

Run the automated editable and wheel checks plus the complete offline test suite from the checkout. The script below verifies the wheel inventory and performs the same independent pytest runs described in the next section.

```bash
cd "$repo"
"$release/editable/bin/python" scripts/check_distribution.py \
    --export-python "$FOCUSWITNESS_EXPORT_PYTHON"
"$release/wheel/bin/python" scripts/check_distribution.py \
    --export-python "$FOCUSWITNESS_EXPORT_PYTHON" --wheel "$wheel"
"$release/editable/bin/ruff" check .
"$release/editable/bin/ruff" format --check .
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 "$release/editable/bin/python" -m pytest -q \
    --strict-markers -m 'not live_model' --junitxml="$release/offline.xml"
```

## Run the unchanged standalone test yourself

In terminal A, from the unrelated directory, start `"$app" fixtures --set dev --port 8765`. Read the two printed entry URLs. The candidate uses port 8765 and the reference uses a port selected by the OS. Leave the server running. In terminal B, carry over the absolute `app`, `FOCUSWITNESS_EXPORT_PYTHON` and `PLAYWRIGHT_BROWSERS_PATH` values, then run:

```bash
judge_dir=$(mktemp -d)
cd "$judge_dir"
"$app" export recorded-run --to "$judge_dir/test_focus.py"
# Review the digest and destination, then enter yes at the approval prompt.
sha256sum test_focus.py
printf '[pytest]\n' > pytest.ini
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
read -r -p 'Candidate entry URL: ' candidate_url
read -r -p 'Reference entry URL: ' reference_url
FOCUSWITNESS_BASE_URL="$candidate_url" "$FOCUSWITNESS_EXPORT_PYTHON" \
    -I -m pytest --noconftest -c pytest.ini --tb=short -q test_focus.py
echo "candidate exit $?"
FOCUSWITNESS_BASE_URL="$reference_url" "$FOCUSWITNESS_EXPORT_PYTHON" \
    -I -m pytest --noconftest -c pytest.ini --tb=short -q test_focus.py
echo "reference exit $?"
sha256sum test_focus.py
"$FOCUSWITNESS_EXPORT_PYTHON" -I -c 'from importlib.util import find_spec; assert find_spec("openminion") is None and find_spec("focuswitness") is None'
```

Expect candidate exit 1 at `raise FocusReturnMismatch(expected, actual)` in `test_focus_return`, with Delta's Edit expected and Alpha's Edit observed. Expect reference exit 0 with one pass. The hashes must match. Stop terminal A with Ctrl-C.

## Optional hosted use after offline verification

The qualified hosted path is Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) through OpenMinion 0.1.26. Set `GEMINI_API_KEY` privately for an eligible free-tier project and use `"$app" author "$repo/examples/booking.json" --provider gemini --max-provider-requests 8` for authorized synthetic data. Review and approve hosted data disclosure and confirm the intent when prompted. `examples/gemini.json` is the corresponding profile. Groq GPT-OSS 120B is an explicitly selected alternative. Gemini can return HTTP 503 during high demand. Earlier Team Access Management attempts ended inconclusive during provider outages. A later manual run verified the Finance focus regression with a supplied draft. [Manual live evidence](../evidence/phase-16/team-permissions.md) [Gemini qualification](../evidence/phase-11/gemini-recovery.md) · [Provider outage evidence](../evidence/phase-14/README.md#descriptor-level-terminal-isolation)

## Lock maintenance

`uv.lock` is the source resolution for Linux x86-64. `uv export --locked --group build --no-emit-project --no-header --output-file requirements.lock` materializes the hashed app, development and build closure. The `build` group mirrors `[build-system]` so wheel and editable builds run with the installed, hashed backend. The wheel declares the app requirements only. For a wheel environment with no development tools, export the runtime closure with `--no-dev` in place of `--group build`, sync it with `--require-hashes` and install the wheel with `--no-deps`.

`requirements-export.in` declares the detached roots. `requirements-export.lock` records one hash per selected compatible wheel for those roots and their dependency closure, using versions and wheel hashes from `uv.lock`. On a deliberate update, resolve the two roots against the application lock and select CPython 3.11 Linux x86-64 glibc-compatible wheels, including platform-independent wheels. Run `python scripts/build_cli_assets.py` to copy the export lock into package resources and rebuild the reviewed resource archive. Requalify both interpreters with `doctor` and the detached checks. The detached environment is audited against the exact distribution inventory, so keep it free of additional packages.

## Reuse an existing local cache

When the pinned interpreter, wheels and Chromium are already on disk, set the values below from the checkout root. Continue with the venv, lock sync and wheel commands above, then run the offline checks with the existing browser cache.

```bash
repo="$PWD"
release=$(mktemp -d)
uv=$(command -v uv)
python="$repo/.uv-python/cpython-3.11.18-linux-x86_64-gnu/bin/python3.11"
"$uv" --version  # 0.13.14
"$python" --version  # Python 3.11.18
export UV_CACHE_DIR="$repo/.uv-cache" UV_OFFLINE=1 UV_LINK_MODE=copy
export PLAYWRIGHT_BROWSERS_PATH="$repo/.ms-playwright"
export FOCUSWITNESS_EXPORT_PYTHON="$release/export/bin/python"
app="$release/wheel/bin/focuswitness"
```
