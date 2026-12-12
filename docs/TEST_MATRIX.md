# Test matrix

The approved [requirements-to-test matrix](planning/planning/VALIDATION.md#20-requirement-to-test-traceability-matrix) covers every FR, NFR, SEC, EVAL and SUB requirement. The [work orders](planning/README.md) name individual commands, artifacts and stop rules.

| Setup check | Test | Purpose |
|---|---|---|
| SDK and editable install | `tests/setup/test_environment.py::test_editable_package_and_sdk_imports` | Verify imports, pinned SDK and editable package path without inference |
| Groq profile | `tests/setup/test_environment.py::test_groq_profile_configures_gpt_oss_without_an_inline_key` | Parse the profile with the pinned SDK and verify the model, adapter settings and credential reference offline |
| Chromium | `tests/setup/test_environment.py::test_sandboxed_chromium_opens_and_closes_an_in_memory_page` | Start sandboxed Chromium, create a clean context, navigate, observe and release resources |

The [setup report](planning/SETUP_REPORT.md) records each environment result. Phase 1 creates and verifies its own feasibility evidence before later implementation.
