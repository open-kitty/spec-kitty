# Verification of the inventory on `origin/main` `050d77c8` (2026-12-25)

## Method and status

Two read-only Explore subagents checked the inventory's claims by grep:

- one checked the code claims;
- one checked the tests, CI, packaging, skills and docs.

The orchestrator then re-checked three of them first-hand: `_backfill_context_if_missing` callers, `SafeCommitBackstopError` sites, and the imports of `specify_cli.orchestrator_api` from outside the package.

Status of this record:

- It is evidence for planning, not a substitute for each work package's own reading of the files it changes.
- Delegated review is not independent: same model, and the subagents read only what was grepped.

## Code claims (inventory §2)

| # | Claim | Verdict | Evidence / correction |
|---|---|---|---|
| 1 | Registration in `cli/commands/__init__.py` | CONFIRMED plus one line | :334-337, :481, :536; **plus :36** (`_TOP_LEVEL_GROUP_EMPTY_INVOCATION_EXCEPTIONS`) |
| 2 | `contract_gate` is API-only | CONFIRMED in src | Importers: orchestrator_api/{wp_lifecycle,design_phase,consolidation,commands,design_status,decision_verbs}. Test readers: see the table below. The JSON's other sections are dead. |
| 3 | `pre_mutation_safety_preflight` alias | CONFIRMED | entry_preflight.py:273; callers orchestrator_api/consolidation.py:923,:1037. The private function stays (resume_recovery.py:438, executor.py:1266). |
| 4 | `approved_bound_refusal` | CONFIRMED | reconciliation_bound.py:598, re-exported in reconciliation.py:166; only production caller is orchestrator_api/consolidation.py:708-715. Test callers are listed under "Tests that need care". |
| 5 | `refusal_codes` API-only | PARTIAL | Only production caller is the API (:705,:726). Tests use it as a helper: terminus/test_approved_lane_resolution_route.py, consolidation/test_resolution_merge_unreviewed.py, test_write_branch_bound.py, test_approved_bound.py. |
| 6 | `persisted_retarget_refusal` | CONFIRMED | preflight_retarget.py:351; sole caller the API (:637). No tests. |
| 7 | Other-Mission claim-free form | CONFIRMED | reconciliation_other_mission.py:195,:226 called only by the API (:775,:782). `mission_branch` is set only at :222. reconciliation_rendering.py:80-82 falls back to `mission_branch_name(slug)`. |
| 8 | `origin_gated` | CONFIRMED | executor.py:1066/:1139; only the API passes True (:300). Pinned by tests/architectural/test_evidence_gates_check_origin.py:384-386. |
| 9 | design/ authoring and context API-only | CONFIRMED | `enable_authoring` is reached only via `submit_artifacts` (authoring.py:248). |
| 10 | `planned_claim_release_delta` | CONFIRMED | status/claim_release.py:39, status/__init__.py:169/:658; test tests/status/test_claim_release.py:50 |
| 11 | safety_modes / migration gate | CONFIRMED | compat/safety_modes.py:116-209, compat/__init__.py:70 (comment), migration/gate.py:68-72 |
| 12 | incumbent_notice import | CONFIRMED | upgrade/incumbent_notice.py:44, used at :97-99 |
| 13 | consolidate.py re-exports | PARTIAL | Tests import 5 of the 6 names from the shim, and tests/consolidation/test_merge_compat_surface.py:115-120,:225-228 pins them all |
| 14 | Receipt gates | CONFIRMED | next_cmd.py:173,:355 and mission_finalize.py:1179-1209,:1713,:1853. Both are no-ops without the marker, and only `enable_authoring` writes the marker. |
| 15 | `_backfill_context_if_missing` is an API path | **WRONG** | Called only inside `allocate_lane_worktree` (:1263, :1340, :1518), which native implement uses (implement_support.py:542). Keep it; only the docstring at :982-984 is false. |
| 16 | Acceptance mode `"orchestrator"` | CONFIRMED | Writer orchestrator_api/consolidation.py:1132. Readers test only for `"pr"`. Tests: tests/specify_cli/test_canonical_acceptance.py:523-755. |
| 17 | `SafeCommitBackstopError` kept | — | Never raised in src. Caught at safe_commit_cmd.py:89/:572, archive_reclaim.py:40/:342, phase_teardown.py:41/:103. Only test use: tests/contract/test_orchestrator_api.py. |
| 18 | Other src importers | CONFIRMED | Only `cli/commands/__init__.py:335` and `upgrade/incumbent_notice.py:44`. About 60 src files mention it in comments or docstrings only. No import from scripts. |

## Tests, CI, packaging, skills, docs (inventory §2, R4–R9)

### Test directories

- `tests/orchestrator_api/`: 24 test files, no `__init__`.
- `tests/specify_cli/orchestrator_api/`: 23 test files plus `__init__`.
- In total, 168 test files mention the interface.
- `tests/agent/test_orchestrator_*` all drive the API in-process through `CliRunner`. They do not drive a host orchestrator, so they are API-only:
  - `test_envelope_unit.py`
  - `test_json_envelope_contract_integration.py`
  - `test_json_group_typer_surface.py`
  - `test_orchestrator_append_history_coord.py`
  - `test_orchestrator_commands_integration.py`
  - `test_orchestrator_lane_allocation.py`
  - `test_orchestrator_lane_context_refresh.py`
  - `test_orchestrator_merge_target.py`
  - `test_orchestrator_primary_read_surface_coord.py`

### Other API-only files

- `tests/contract/test_orchestrator_api.py`
- `tests/specify_cli/core/test_contract_gate.py`
- `tests/ci/test_orchestrator_api_contract_routing.py`
- `tests/architectural/test_orchestrator_api_per_pr_claim.py`
- `tests/docs/test_orchestrator_api_verb_doc_presence.py`
- `tests/_support/orchestrator_experimental.py`, registered as a plugin at `tests/conftest.py:57`

### Decision verbs

- The API decision-verb tests have host twins in `tests/specify_cli/cli/commands/test_decision.py` and `test_decision_owned_checkout.py`.
- These arms have no exact host twin:
  - whitespace-only rationale or answer;
  - the unregistered-decision fallback;
  - the order in which a missing Mission and an empty rationale are checked.
- The plan checks each against host `agent decision`.

### Dual-door arms (drop the API arm)

The arms are named per file in the subagent report and summarised here.

- **integration:**
  - `test_sc008_topology_resolution.py`, 4 of its 6 tests: SC-008 needs another writer as evidence;
  - `test_planning_only_accept_8260.py`;
  - `test_default_mission_consolidate_lands_primary.py`;
  - `test_planning_evidence_window_e2e.py:339`.
- **terminus:** 4 files.
- **consolidation:**
  - `test_executor_coverage.py`;
  - `test_lane_cleanup_auto_rebase_6736.py`;
  - `test_lane_approval_windows.py`;
  - `test_single_rollback_authority.py` (`_LANE_MERGE_CALLERS`);
  - `test_planning_write_ref_surfaces.py`;
  - `test_lane_cleanup_module.py`.
- **lanes:**
  - `test_claim_base.py`;
  - `test_lane_tip_record_points.py`;
  - `test_lane_allocation_integrity_e2e.py`;
  - `tests/specify_cli/lanes/test_lane_base_honoring.py`;
  - `test_for_review_gate_parity.py`.
- **status:**
  - `test_forced_rewind_door_parity.py`;
  - `tests/specify_cli/status/test_execution_mode_stamp_paths.py`;
  - `test_optional_lamport_clock_consumers.py`.
- **cli/commands:**
  - `test_approval_after_forced_review_exit.py`;
  - `test_emit_review_result.py`;
  - `test_mission_cli_golden_contract.py`;
  - `test_implement_claim_concurrency.py`;
  - `test_coord_reader_fixes.py`.
- **other:**
  - `acceptance/test_accept_requires_recorded_definition.py`;
  - `regression/test_issue_1615_1616_1617_1618.py`;
  - `compat/test_safety_modes_classify_every_command.py`;
  - `git/test_commit_helpers.py:918`.
- **contract:**
  - `test_machine_facing_canonical_fields.py`;
  - `test_terminology_guards.py`.
- **cli_gate:**
  - `test_safe_commands.py`;
  - `test_unsafe_commands.py`.
- **ci:**
  - `test_ci_speed_hardening.py:94`;
  - `test_every_src_file_is_routed.py:82`.

### Path lists and allow-lists to edit

- `tests/architectural/`:
  - `test_destructive_op_routing.py`
  - `test_evidence_gates_check_origin.py`
  - `test_integration_boundary.py`
  - `test_no_write_side_rederivation.py`
  - `test_tid251_enforcement.py`
  - `test_no_legacy_terminology.py`
  - `test_no_unsandboxed_agent_dispatch.py`
  - `_gate_coverage.py`
  - `_interpreter_shard_roster.py`
  - `test_lane_context_single_writer.py`
- Elsewhere in `tests/`:
  - `tests/coordination/test_commit_outcome_consumer_pin.py`
  - `tests/kernel/test_byte_identity_mapping.py:395-418`
  - `tests/runtime/test_bridge_engine.py:144-148`
  - `tests/contract/test_example_round_trip.py:131`
  - `tests/status/test_status_model_reference.py:46`
  - `tests/specify_cli/assets/test_spk_skill_pack.py`
  - `tests/_support/base_capture.py:332`

### Tests that need care (sole coverage and fixtures)

- **`tests/orchestrator_api/test_accept_readiness_of_api_claimed_and_descoped_missions.py`.** Its `collect_feature_summary(strict_metadata=True)` halves need no API call. They move to `tests/specify_cli/acceptance/`:
  - API-claimed readiness;
  - a WP canceled before any claim (#5818);
  - the coordination-surface claim;
  - the profile-only review summary.
- **`tests/orchestrator_api/test_api_claim_sidecar_5781.py`.** Keep `test_status_emit_to_claimed_records_the_claiming_agent`, which is host-only.
- **`approved_bound_refusal` tests** (re-expressed through the claim path, decision 9):
  - `tests/consolidation/test_approved_bound.py:809`;
  - `test_lane_window_query_count.py`;
  - `test_reconciliation.py:3457-3474`;
  - `test_lane_approval_windows.py:674-712`.
- **Setup through the API:**
  - `tests/specify_cli/missions/test_lane_worktree_status_shadow.py` sets up all 9 tests through the API;
  - `tests/specify_cli/lanes/test_for_review_gate_parity.py` does the same.

### Baselines and data files

- **`cli_tree_base.json`:** 28 rows. It stays pinned; the removals are declared in `removed_commands_post_t001.json` (`orchestrator-api answer-decision` is already there at :57).
- **`delivered_surface_base.json`:** 24 skill entries.
- **`golden/install_hashes.json` and `declared_diffs.json`:** these hold the skills' install entries. `declared_diffs.json` has an `edited` rule for the operator skill's references.
- **`ci_topology_census.json:170-176,322`.**
- **`coverage_breadth_baseline.json:3435-3446`.** Line 4659 is already stale.
- **`ci_retirement_scrub.json`:** many rows, plus the group at 655-672.
- **`.github/ci-shard-timings.json`:** about 488 lines; regenerate it.

### CI

- **`ci-router.yml`:**
  - output :129-131;
  - filter groups :234, :269, :348, :473, :504, :542;
  - filter :295-319;
  - job :1812-1840;
  - needs :1990.
- **`scripts/ci/gate_selection.py:1218-1223`.**
- **`.github/ci-module-registry.yml`:**
  - six module rows;
  - test_dirs :537;
  - out-of-matrix :972-984;
  - prose :1054-1056.
- **`scripts/canonical_producer_lint_baseline.txt:21`.**

### Packaging and config

- `pyproject.toml`: :54, :58, :433, :489, :586 (stale), :633.
- `ruff.toml`: :51, :84.
- `pytest.ini:84`: prose only.
- `_completion_manifest.json`: generated, so regenerate it.
- `src/specify_cli/.contextive/orchestration.yml`: :23, :41, :77.

### Skills

- **Shipped files:**
  - `spec-kitty-orchestrator-api-operator/`: 3 files;
  - `spk-integrate-orchestrator-api/SKILL.md`.
- **Rows to remove:**
  - `assets/skills/README.md:108,122`;
  - `spk-skill-map.md:51,64`;
  - `docs/api/skills/README.md:110`.
- **Retirement path:**
  - Both names are already in `EVER_SHIPPED_SKILL_NAMES`.
  - Declare them in `src/specify_cli/skills/retired.py`.
  - Removal of installed copies is proven against `skills/data/historical_skill_renders.json`, which already holds the current bytes.
  - The precedent is `spk-charter-glossary`, together with the `RULED_RETIREMENTS` rows in `tests/_support/base_capture.py`.

### Docs

- **Dedicated pages:**
  - `docs/api/orchestrator-api.md`
  - `docs/guides/how-to/collaboration/{run-external-orchestrator,build-custom-orchestrator}.md`
  - `docs/guides/tutorials/orchestrator-quickstart.md`
  - possibly `docs/contracts/upstream-3.0.0-shape.json`
- **Indexes:**
  - `docs/api/README.md`
  - `collaboration/README.md`
  - `tutorials/README.md`
  - root `README.md:182,194`
- **Redirects:**
  - `site/moves.yaml`
  - `site/legacy-redirects.json`
  - `site/url-baseline.txt`
  - `tests/docs/test_redirect_spine.py:227`
- **About 35 live pages** have passages to edit; the subagent report lists them.
- **Historical, left untouched:**
  - ADRs, except the new ADR and its supersession note;
  - `docs/plans`;
  - the released changelog and release notes.
- **Unreleased changelog fragments** that mention the interface: 10. They describe released or pending changes, so they stay.
- **`AGENTS.md`** (`CLAUDE.md` is a symlink): 7 passages, at :624, :626, :640, :648, :652, :654 and :656.

## Not verified

- That each dropped dual-door arm has an equivalent CLI arm, line by line. The work package that drops an arm shows it.
- Private repositories.
- Each tracker issue in slice E. Read each one before commenting.
