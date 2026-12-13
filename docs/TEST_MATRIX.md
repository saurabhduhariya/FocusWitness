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

| Step 2.2 check | Test in `tests/unit/test_state.py` | Mode |
|---|---|---|
| Zero SDK/Playwright AST or runtime imports in `state.py`, `evidence.py`, `cli.py` | `test_no_sdk_or_playwright_imports_in_step22_modules`, `test_fresh_subprocess_imports_zero_sdk_or_playwright` | Host unit / subprocess |
| All valid/invalid investigation & export edges, single `EXPLORING` retry, linked replay start, stale/expired approvals | `test_full_witnessed_and_observed_mismatch_paths`, `test_all_disallowed_investigation_edges_raise_state_conflict`, `test_all_disallowed_export_edges_raise_state_conflict`, `test_export_rejects_ineligible_runs_and_stale_or_mismatched_approvals` | Host unit |
| Central error→state disposition & CLI exit-code mapping across all nonterminal/export axes | `test_error_mapping_and_cli_exit_codes`, `test_every_mapped_error_disposition_is_a_legal_transition` | Host unit |
| Exclusive UUID4 `0o700`/`0o600` dirs, concurrent duplicate finalization, disk write `ENOSPC`, crash tail recovery, linked retries | `test_exclusive_run_allocation_permissions_and_isolation`, `test_concurrent_duplicate_finalization_only_one_succeeds`, `test_failed_disk_write_never_advances_state`, `test_restore_run_recovers_last_durable_event_and_creates_linked_retry`, `test_restore_run_rejects_tampered_run_created_seq_gap_and_monotonic_regression` | Host unit / threads |
| `focuswitness --help`, `--json` output envelopes, usage/symlink/empty-path rejections | `test_cli_help_json_and_usage_errors` | Host unit / subprocess |
| Required verifier evidence, reserved audit events, concurrent tail recovery and consistent replay source state | `test_checked_mismatch_requires_verifier_and_evidence`, `test_diagnostic_writer_rejects_reserved_event_types`, `test_recovery_keeps_newly_appended_durable_event`, `test_restore_rejects_inconsistent_source_state` | Host unit / simulated interleaving |

| Step 3.1 check | Test in `tests/browser/test_fixture_truth.py` | Mode |
|---|---|---|
| Clean static roots, `resolve_build_ref` manifest hash parity, and zero fault markers | `test_fixture_builds_separated_from_oracle_valid_manifests_and_clean_sources` | Host unit |
| Paired candidate/reference byte-identical HTML/CSS and open-dialog AX snapshots | `test_paired_builds_share_identical_html_css_and_accessible_structure` | Sandboxed Chromium |
| 3x clean resets per authored variant (19 variants) matching independent oracle truth | `test_oracle_outcome_stable_across_three_resets` | Sandboxed Chromium |
| Row reordering reduces Tab count while preserving semantic PASS/MISMATCH outcome | `test_reordered_rows_reduce_tab_count_preserving_semantic_outcome` | Sandboxed Chromium |
| `Space` activation, button dismissal, hidden-dialog rejection, hidden-vs-removed opener distinction, and confirmed alternative toggle | `test_space_activation_and_button_dismissal_and_distinctions` | Sandboxed Chromium |
| Recorded trace receipt parity against Step 3.1 oracle matrix | `test_step31_trace_receipt_matches_oracle_matrix` | Host artifact check |

| Step 3.2 check | Test in `tests/unit/test_corpus.py` | Mode |
|---|---|---|
| Zero SDK/Playwright AST or runtime imports in `corpus.py` | `test_corpus_module_imports_zero_sdk_or_playwright` | Host unit / subprocess |
| Sealed corpus cardinality (2 dev, 6 heldout), seed 17, grammar hash, exposure, and split disjointness | `test_sealed_corpus_verifies_cardinality_disjointness_and_exposure` | Host unit |
| Zero fault markers in `fixtures/heldout/*` and parity with Chromium hand-run truth receipt | `test_heldout_fixtures_contain_no_fault_markers_and_match_hand_truth` | Host unit |
| Single opaque root projection without case IDs, paths, oracle labels, or reference leakage | `test_opaque_blind_projection_serves_single_root_without_leaking_labels` | Host unit |
| Freeze invalidation on asset change, input change, oracle edit, candidate/reference reversal, and grammar drift | `test_tampering_asset_input_oracle_swap_or_grammar_invalidates_freeze`, `test_grammar_drift_rejects_an_unchanged_freeze` | Host unit |
| Reject wrong split cardinality, dev/heldout path overlap, and symlinked manifests | `test_cardinality_overlap_and_symlink_checks_reject_invalid_corpus` | Host unit |
| Keep `fixtures`, `server`, and host `browser` imports free of `playwright` and `openminion` (`Step 4.1`) | `tests/browser/test_isolation.py::test_fixtures_and_server_have_no_playwright_or_sdk_imports` | Subprocess host check |
| Reject checkout roots, `.map` files, symlinks, oversize builds, and TOCTOU mutations; keep served snapshots immutable after disk deletes (`Step 4.1`) | `tests/browser/test_isolation.py::test_snapshot_rejects_checkout_symlinks_source_maps_oversize_and_changing_contents` | Snapshot + HTTP loopback |
| Reject HTTP non-GET methods, directory listing, query params, path traversal, wrong tree hashes, and stale/closed origins before browser launch (`Step 4.1`) | `tests/browser/test_isolation.py::test_server_http_hardening_and_stale_registry_rejection` | Host + HTTP loopback |
| Isolate browser context cookies/storage/`window.name` across builds and exclude `GROQ_API_KEY`/`OPENAI_API_KEY` from worker env (`Step 4.1`) | `tests/browser/test_isolation.py::test_two_contexts_isolate_storage_and_exclude_provider_secrets` | Live Chromium (`chromium_sandbox=True`) |
| Block external/same-origin disallowed HTTP, CSS `@import`, `sendBeacon`, popups, downloads, `alert()`, child `iframe`, workers, and page errors (`Step 4.1`) | `tests/browser/test_isolation.py::test_adversarial_egress_and_containment_scenarios` | Live Chromium (`chromium_sandbox=True`, 17 cases) |
| Abort `WebSocket` and HTTP `302` redirects without leaking packets or HTTP `GET` requests to external loopback recorders (`Step 4.1`) | `tests/browser/test_isolation.py::test_websocket_blocked_before_tcp_handshake_reaches_recorder`, `test_http_redirect_aborted_without_reaching_redirect_target` | Live Chromium + raw TCP / HTTP loopback |
| Enforce strict CSP inline/eval blocking, pre-existing dialog refusal, unlisted/404 asset failure, and hidden-body readiness timeout (`Step 4.1`) | `tests/browser/test_isolation.py::test_csp_blocks_inline_script_and_eval_and_detects_missing_or_unready_content` | Live Chromium (`chromium_sandbox=True`) |
| Enforce IPC pipe byte cap, pre/active cancel events, `SIGKILL` crash reaping, repeated worker clean exit, and `ConnectionRefusedError` after server close (`Step 4.1`) | `tests/browser/test_isolation.py::test_pipe_bounds_cancel_crash_recovery_and_repeated_teardown_cleanup` | Worker IPC + `SIGKILL` + TCP loopback |
| Reject a projection after case, report, oracle or fixture changes. Reject contradictory outcome labels | `test_blind_projection_rejects_changes_since_freeze`, `test_oracle_rejects_contradictory_labels` | Host unit |
| Both builds of all eight sealed cases, three fresh physical-key runs per build, plus supported reorders | `tests/browser/test_fixture_truth.py::test_sealed_corpus_truth_in_fresh_browser_contexts` | Sandboxed Chromium |
| A served build exposes only its own assets | `tests/browser/test_fixture_truth.py::test_selected_fixture_server_exposes_only_its_assets` | Loopback HTTP |
| Keep `observe.py` free of `openminion` and top-level `playwright` imports (`Step 4.2`) | `tests/browser/test_observe.py::test_observe_has_no_sdk_or_top_level_playwright_imports` | Subprocess host check |
| Resolve real `h3`/`h5`/`hidden-dialog` static fixtures over loopback HTTP cleanly, reporting ambiguity counts on duplicate rows (`Step 4.2`) | `tests/browser/test_observe.py::test_real_fixtures_served_over_loopback_ground_rows_groups_and_hidden_dialogs` | Loopback HTTP + Sandboxed Chromium |
| Normalize ARIA `aria-label`/`aria-labelledby` names, exclude hidden clones/disabled targets/ambiguous disabled twins, and leak zero private DOM/script secrets (`Step 4.2`) | `tests/browser/test_observe.py::test_aria_icon_button_labelledby_whitespace_and_no_private_leakage`, `test_mixed_anchored_unanchored_collisions_and_multi_rowheader_rejection`, `test_hidden_clones_and_disabled_targets_filter_cleanly`, `test_disabled_twin_under_identical_locator_still_marks_ambiguity` | Sandboxed Chromium |
| Distinguish DOM `activeElement` focus from `aria-selected`, flag shadow-root focus, preserve semantics on reorder without ordinals, and detect remounted handles (`Step 4.2`) | `tests/browser/test_observe.py::test_selected_unfocused_returns_focused_false_and_shadow_host_marked_unsupported`, `test_reordered_rows_and_remount_handle_vs_semantic_identity` | Sandboxed Chromium |
| Scope open modals vs non-modal dialogs, validate delimited/conflicting `SubjectBinding` proofs, reject multiple dialogs, and traverse 3-stage `h2-candidate` lifecycle (`Step 4.2`) | `tests/browser/test_observe.py::test_open_modal_scoping_subject_binding_and_multiple_dialog_rejection`, `test_lifecycle_h2_groups_stage_guards_quoted_dialog_and_child_frame_refusal` | Loopback HTTP + Sandboxed Chromium |
| Enforce `960` B / `4`-control early pagination, `32`-control/`2000`-AX caps, oversize control exclusion, idempotent cursors, and `stale-ref` cursor/token errors (`Step 4.2`) | `tests/browser/test_observe.py::test_pagination_byte_budget_early_spill_oversize_and_ax_node_cap`, `test_resolve_rejects_unnormalized_or_absent_targets_and_focus_probe_reads_safely` | Sandboxed Chromium |
| Keep `keyboard.py` free of SDK, top-level Playwright, mouse/click/focus/locator-press APIs, and injected `KeyboardEvent` (`Step 4.3`) | `tests/browser/test_keyboard.py::test_keyboard_purity_and_no_forbidden_mouse_or_focus_apis` | AST + subprocess host check |
| Exercise `Tab`/`Shift+Tab`/`Enter`/`Space`/`Escape`, `tab_until` cache tokens, partial/complete plans across `dev`/`h2`/`h3` fixtures and row reorders (`Step 4.3`) | `tests/browser/test_keyboard.py::test_partial_prefixes_every_key_and_loopback_pair_and_heldout_execution`, `test_modal_focus_miss_reopen_settle_js_alert_group_plan_and_midflight_cancel` | Loopback HTTP + Sandboxed Chromium |
| Block invalid grammar, stale refs, premature `Escape`, off-target activation before open and inside modal, missing focus ring, and duplicate labels (`Step 4.3`) | `tests/browser/test_keyboard.py::test_guards_reject_escape_before_open_off_target_both_stages_and_duplicates` | Sandboxed Chromium |
| Detect `(node_identity, stage)` cycles on empty pages, JS focus traps, and modal wraps, and enforce all logical/macro/prefix/cumulative/timeout/cancel caps (`Step 4.3`) | `tests/browser/test_keyboard.py::test_cycle_detection_and_all_caps_enforced` | Sandboxed Chromium |
| Enforce stage-fault precedence (`pageerror`, JS `alert`, doc replacement), `never-open`/`never-close`/`wrong-subject`/`focus-not-inside-dialog`, `removed-trigger`, and settle oscillation/reopen checks (`Step 4.3`) | `tests/browser/test_keyboard.py::test_fault_precedence_document_change_subject_guard_and_settle_oscillation`, `test_modal_focus_miss_reopen_settle_js_alert_group_plan_and_midflight_cancel` | Loopback HTTP + Sandboxed Chromium |
| Require the registered asset bytes, reject a nonregular asset, and stop a guarded prefix after blocked egress | `tests/browser/test_isolation.py::test_registered_server_still_has_to_serve_approved_bytes`, `test_changed_asset_cannot_block_snapshot_on_a_fifo`, `test_guarded_worker_prefix_aborts_before_activation_after_blocked_request` | Host and sandboxed worker with loopback recorder |
| Bind accessible names to the actual modal and block background resolution during an open modal | `tests/browser/test_observe.py::test_dialog_name_and_resolution_are_bound_to_the_actual_modal` | Sandboxed Chromium |
| Reject replacement of the original modal and verify a grounded typed prefix through the worker, including stale references | `tests/browser/test_keyboard.py::test_replacement_modal_with_identical_semantics_blocks_dismissal`, `test_isolated_worker_uses_grounded_observation_and_bounded_keyboard` | Sandboxed Chromium and worker IPC |
| Keep `tools.py`/`sdk.py` free of Playwright imports, register strict `@tool` schemas (`KeyboardAction`, no `selector`, `extra="forbid"`), enforce cursor pagination and `<= 960`-byte envelopes (`Step 5.1`) | `tests/integration/test_tools.py::test_tools_and_sdk_have_no_playwright_imports_and_preserve_contracts`, `test_describe_pagination_byte_cap_foreign_tokens_and_reference_rejection` | Subprocess host check + Loopback HTTP + Sandboxed Chromium |
| Reject `reference` builds, foreign-session/stale tokens (zero keys), run each `try_path` in a fresh candidate worker while serving post-prefix modal cursors, enforce budgets counting failures, and persist paired/denied `ToolEvent` receipts (`Step 5.1`) | `tests/integration/test_tools.py::test_try_path_fresh_contexts_open_pagination_budgets_and_controller_receipts`, `test_partial_key_budget_accounting_cumulative_exhaustion_and_consecutive_sdk_turns` | Sandboxed Chromium + worker IPC + `RunController` |
| Execute offline OpenMinion `0.1.26` `Agent` turn against `heldout/h2-candidate` verifying wire payload parity, reject invalid args before `approval_callback`/body, block approval denials and unapproved wire tools/models, verify clean consecutive turns, and refuse live calls without credentials (`Step 5.1`) | `tests/integration/test_tools.py::test_sdk_runtime_factory_wire_payload_matching_and_end_to_end_turn`, `test_sdk_blocks_malformed_args_before_body_denies_unapproved_and_guards_wire_leaks` | OpenMinion `APIRuntime` + mock provider + Sandboxed Chromium |
