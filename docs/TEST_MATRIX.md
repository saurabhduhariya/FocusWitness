# Test matrix

The approved [requirements-to-test matrix](planning/planning/VALIDATION.md#20-requirement-to-test-traceability-matrix) covers every FR, NFR, SEC, EVAL and SUB requirement. The [work orders](planning/README.md) name individual commands, artifacts and stop rules.

| Setup check | Test | Purpose |
|---|---|---|
| SDK and editable install | `tests/integration/test_preflight.py::test_editable_package_and_sdk_imports` | Verify imports, pinned SDK and editable package path without inference |
| Groq profile | `tests/integration/test_preflight.py::test_groq_profile_configures_gpt_oss_without_an_inline_key` | Parse the profile with the pinned SDK and verify the model, adapter settings and credential reference offline |
| Chromium | `tests/integration/test_preflight.py::test_sandboxed_chromium_opens_and_closes_an_in_memory_page` | Start sandboxed Chromium, create a clean context, navigate, observe and release resources |

The [Step 1.1 receipt](../evidence/feasibility/step-1.1.md) records the wheel verification and no-tool OpenMinion completion. The [setup report](planning/SETUP_REPORT.md) records the initial environment results.

| Step 1.2 check | Test in `tests/live/test_grounding.py` | Mode |
|---|---|---|
| Reordered rows, actual accessible roles and fresh IDs, checked against DOM row headers | `test_snapshot_roles_reorder_and_fresh_tokens` | Sandboxed Chromium |
| Native read-only observation, result correlation and closure answer preservation | `test_mock_provider_dispatches_only_the_native_observation` | Sandboxed Chromium and mock provider |
| Registered, unlisted tool cannot execute | `test_mock_unlisted_capability_has_no_effect` | Sandboxed Chromium and mock provider |
| Reject prose, extra keys and duplicate keys | `test_choice_parser_requires_one_json_token` | Host parser |
| Correct fresh ID in all four booking cases | `test_live_groq_grounds_edit_by_booking_context` | Sandboxed Chromium and live Groq |
| Withheld observation yields no valid fresh ID, tool exposure or dispatch | `test_live_groq_cannot_select_an_unseen_token` | Sandboxed Chromium and live Groq |

| Step 1.3 check | Test in `tests/browser/test_probe_pair.py` | Mode |
|---|---|---|
| Identical accessible table/dialog structure without fault markers | `test_fixtures_share_accessible_structure_without_fault_markers` | Sandboxed Chromium |
| 3x repeated pair differential (`Alpha/Edit` mismatch vs `Delta/Edit` pass, 200 ms settle) | `test_pair_differential_repeats_three_times` | Sandboxed Chromium |
| 3x repeated pair differential under row reordering (`("Delta", "Alpha")`, fewer Tabs) | `test_pair_differential_under_row_reordering` | Sandboxed Chromium |
| Blocked-open negative control rejected at `open` (`UNREACHED`/`dialog-not-open`) | `test_blocked_open_negative_control_rejected_at_open` | Sandboxed Chromium |
| Round-tripped trace JSON stage-by-stage and identity comparison | `test_trace_json_comparison_by_stage_and_identity` | Sandboxed Chromium |
| Evidence command returns exit code 1 for either failed row order or the failed blocked-open control | `test_evidence_command_exit_status` | Simulated command artifacts |
