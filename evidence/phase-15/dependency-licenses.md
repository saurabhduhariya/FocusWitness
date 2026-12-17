# Phase 15 dependency and license inventory

The inventory uses the distributions installed from the hash-locked Linux x86-64 wheels and the `METADATA` and license files they supply. It covers Python distributions. Playwright's separate browser download and its bundled third-party notices remain under the Playwright browser cache. The FocusWitness wheel contains the project's MIT license and reviewed project-authored fixtures and resources. Dependency code and notices stay in their own distributions. Preserve the original distribution notices if redistributing them, including both `LICENSE` and `NOTICE` from OpenMinion. [Project license](../../LICENSE) · [Application lock](../../requirements.lock) · [Detached lock](../../requirements-export.lock)

| Distribution | Version | Declared license | Install scope |
|---|---|---|---|
| FocusWitness | 0.1.0rc1 | MIT | Application |
| aiosqlite | 0.22.1 | MIT | App runtime |
| alembic | 1.18.4 | MIT | App runtime |
| annotated-doc | 0.0.7 | MIT | App runtime |
| annotated-types | 0.8.0 | MIT | App runtime |
| anyio | 4.16.0 | MIT | App runtime |
| attrs | 26.1.0 | MIT | App runtime |
| certifi | 2026.11.20 | MPL-2.0 | App runtime |
| cffi | 2.1.1 | MIT-0 | App runtime |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | App runtime |
| graphfakos | 0.0.14 | Apache-2.0 | App runtime |
| greenlet | 3.5.6 | MIT AND PSF-2.0 | App runtime and detached |
| h11 | 0.16.0 | MIT | App runtime |
| httpcore | 1.0.9 | BSD-3-Clause | App runtime |
| httpx | 0.29.0 | BSD-3-Clause | App runtime |
| idna | 3.22 | BSD-3-Clause | App runtime |
| iniconfig | 2.3.1 | MIT | Development and detached |
| jsonschema | 4.26.0 | MIT | App runtime |
| jsonschema-specifications | 2025.9.1 | MIT | App runtime |
| Mako | 1.4.3 | MIT | App runtime |
| markdown-it-py | 4.3.0 | MIT | App runtime |
| MarkupSafe | 3.0.4 | BSD-3-Clause | App runtime |
| mdurl | 0.1.2 | MIT | App runtime |
| OpenMinion | 0.1.26 | Apache-2.0 | App direct |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | Build, development and detached |
| Pillow | 12.3.0 | MIT-CMU | App runtime |
| platformdirs | 4.14.10 | MIT | App runtime |
| Playwright | 1.66.0 | Apache-2.0 | App direct and detached |
| pluggy | 1.7.0 | MIT | Development and detached |
| prompt_toolkit | 3.0.53 | BSD | App runtime |
| psutil | 7.2.2 | BSD-3-Clause | App runtime |
| pycparser | 3.12 | BSD-3-Clause | App runtime |
| Pydantic | 2.14.4 | MIT | App direct |
| pydantic_core | 2.50.5 | MIT | App runtime |
| Pygments | 2.21.0 | BSD-2-Clause | App runtime and detached |
| pytest | 9.2.0 | MIT | Development and detached |
| PyYAML | 6.0.4 | MIT | App runtime |
| referencing | 0.37.0 | MIT | App runtime |
| Rich | 15.0.0 | MIT | App direct |
| rpds-py | 2026.9.1 | MIT | App runtime |
| Ruff | 0.17.7 | MIT | Development |
| Send2Trash | 2.2.0 | BSD-3-Clause | App runtime |
| setuptools | 80.9.0 | MIT | Build |
| shellingham | 1.5.4 | ISC | App runtime |
| sophiagraph | 0.0.12 | Apache-2.0 | App runtime |
| SQLAlchemy | 2.1.10 | MIT | App runtime |
| Typer | 0.29.3 | MIT | App runtime |
| typing-inspection | 0.4.5 | MIT | App runtime |
| typing_extensions | 4.16.0 | PSF-2.0 | App runtime |
| tzdata | 2026.6 | Apache-2.0 | App runtime |
| wcwidth | 0.9.6 | MIT | App runtime |
| wheel | 0.45.1 | MIT | Build |

All 51 dependencies provided a license or copying file in the installed distribution metadata. Some distributions include additional notices and vendored license texts. The runtime versions and hashes are unchanged from the release baseline.
