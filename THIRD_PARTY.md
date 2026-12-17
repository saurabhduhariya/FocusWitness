# Third-party software and asset notices

FocusWitness source and the original bundled fixtures are licensed under MIT. The fixtures were authored for FocusWitness. Their reviewed provenance and oracle records are documented separately. [Project license](LICENSE) · [Fixture provenance](docs/FIXTURES.md)

| Component | Role and notice |
|---|---|
| OpenMinion 0.1.26 | SDK runtime, tool registration and provider orchestration. Apache-2.0. Retain the upstream distribution's license and NOTICE if redistributing it. |
| Playwright 1.66.0 | Browser automation and test execution. Apache-2.0. Chromium is installed separately through Playwright. Retain the browser distribution's notices if redistributing it. |
| Rich 15.0.0 | Terminal rendering. MIT. |
| Pydantic 2.14.4 | Host validation of structured inputs and outputs. MIT. |
| pytest 9.2.0 | Test runner in development and the separately locked detached environment. MIT. |

The Python wheel contains FocusWitness source, project assets and its MIT license. Dependencies are installed separately from pinned locks. The distribution does not contain browser binaries, model weights or provider credentials. The [Phase 15 dependency inventory](evidence/phase-15/dependency-licenses.md) lists the installed distributions and their declared notices.

Documentation captures are project screenshots. The booking comparison and dashboard came from the Phase 14 app walkthrough. The Team Access Management pipeline is an operator capture from the verified live application run, repackaged losslessly with image metadata stripped. The manually authored custom app and its private bundle are not distributed. [Screenshot provenance](evidence/phase-16/team-permissions.md)
