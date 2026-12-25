---
work_package_id: WP04
title: Drop the API arms of the dual-door tests
dependencies:
- WP03
requirement_refs:
- NFR-001
- NFR-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T016
- T017
- T018
- T019
- T020
phase: Phase 3 - Tests before code
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: tests/
create_intent: []
execution_mode: code_change
model: ''
owned_files:
- tests/integration/test_sc008_topology_resolution.py
- tests/integration/test_planning_only_accept_8260.py
- tests/integration/test_default_mission_consolidate_lands_primary.py
- tests/integration/test_planning_evidence_window_e2e.py
- tests/terminus/test_consolidate_refuses_unaccepted_mission.py
- tests/terminus/test_consolidate_skip_worktree_checkout.py
- tests/terminus/test_coord_moved_after_landing_exit_code.py
- tests/terminus/test_other_mission_change_scope.py
- tests/consolidation/test_executor_coverage.py
- tests/consolidation/test_lane_cleanup_auto_rebase_6736.py
- tests/consolidation/test_lane_cleanup_module.py
- tests/consolidation/test_planning_write_ref_surfaces.py
- tests/lanes/test_claim_base.py
- tests/lanes/test_lane_tip_record_points.py
- tests/lanes/test_lane_allocation_integrity_e2e.py
- tests/specify_cli/lanes/test_lane_base_honoring.py
- tests/status/test_forced_rewind_door_parity.py
- tests/specify_cli/status/test_execution_mode_stamp_paths.py
- tests/specify_cli/cli/commands/agent/test_approval_after_forced_review_exit.py
- tests/specify_cli/cli/commands/agent/test_emit_review_result.py
- tests/specify_cli/cli/commands/agent/test_mission_cli_golden_contract.py
- tests/specify_cli/cli/commands/test_implement_claim_concurrency.py
- tests/specify_cli/cli/commands/test_coord_reader_fixes.py
- tests/specify_cli/acceptance/test_accept_requires_recorded_definition.py
- tests/specify_cli/regression/test_issue_1615_1616_1617_1618.py
- tests/specify_cli/git/test_commit_helpers.py
- tests/contract/test_machine_facing_canonical_fields.py
- tests/contract/test_terminology_guards.py
- tests/cli_gate/test_safe_commands.py
- tests/cli_gate/test_unsafe_commands.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP04 – Drop the API arms of the dual-door tests

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

If the profile cannot be loaded (for example `CHARTER_PROVIDER_NOT_ESTABLISHED`), run `spec-kitty agent profile show python-pedro` and follow what it returns, or say that it is unavailable.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status --mission orchestrator-api-retirement-01MAP9KQ`).
- **You must address all feedback** before your work is complete.
- **Report progress** with `spec-kitty agent tasks add-history WP04 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

Every test that drives both the CLI and the API keeps its CLI arm and loses its API arm. Afterwards no file under `tests/` imports `specify_cli.orchestrator_api` or invokes `orchestrator-api`, except the allow-lists and path pins WP05 owns.

## Context & Constraints

- **Function names come from the verification report** (research/verification-2026-12-25.md, "Dual-door arms", and the subagent report it summarises). Re-grep each file.
- **Keep the claim.** If an arm was the only evidence for its claim, the test keeps a non-API second writer. The known case is SC-008 in `test_sc008_topology_resolution.py`, whose evidence needs "another writer": use host `agent tasks add-history` or `agent status emit`.
- **Show the CLI arm survives.** For each dropped arm, name in `add-history` the remaining CLI arm that asserts the same outcome. This closes the inventory's "not verified" item on line-level arm equivalence.

## Subtasks & Detailed Guidance

### Subtask T016 – Integration and terminus

- **Integration:**
  - `tests/integration/test_sc008_topology_resolution.py`: 4 tests;
  - `test_planning_only_accept_8260.py::test_orchestrator_api_accepts_the_same_mission`;
  - `test_default_mission_consolidate_lands_primary.py::test_primary_landing_through_orchestrator_api`;
  - `test_planning_evidence_window_e2e.py`: the API step at around :339.
- **Terminus:**
  - `test_consolidate_refuses_unaccepted_mission.py`, `test_consolidate_skip_worktree_checkout.py`: `test_consolidate_mission_refuses_with_the_same_code`;
  - `test_coord_moved_after_landing_exit_code.py::test_orchestrator_api_moved_mission_branch_names_the_code`. It imports `orchestrator_api.consolidation` at module level, so the import goes too;
  - `test_other_mission_change_scope.py::test_orchestrator_consolidate_mission_refuses_before_its_first_merge`.
- **Module-level imports.** Remove any module-level use of the `orchestrator_experimental_opt_in` fixture or of `_envelope`.

### Subtask T017 – Consolidation, lanes, status

- **Consolidation:**
  - `test_executor_coverage.py`: two `test_orchestrator_execute_lane_merge_*`;
  - `test_lane_cleanup_auto_rebase_6736.py`: two `test_orchestrator_api_*`;
  - `test_lane_cleanup_module.py`: the list entry at around :96;
  - `test_planning_write_ref_surfaces.py`: the `"orchestrator._repo_root_lane_branch"` entries at around :193, :215 and :243.
- **Lanes:**
  - `tests/lanes/test_claim_base.py`: two `test_orchestrator_resolve_*`;
  - `test_lane_tip_record_points.py`: two `test_orchestrator_transition_*`;
  - `test_lane_allocation_integrity_e2e.py`: the "Caller 2" block;
  - `tests/specify_cli/lanes/test_lane_base_honoring.py::test_nfr004_orchestrator_envelope_carries_unhonorable_base_error_code`.
- **Status:**
  - `tests/status/test_forced_rewind_door_parity.py`: collapses to one door. Keep the CLI door's refusal and acceptance pair, and rename the file's docstring purpose. Renaming the file is optional; if you rename it, record the move;
  - `tests/specify_cli/status/test_execution_mode_stamp_paths.py`: two `test_orchestrator_*`.

### Subtask T018 – `cli/commands`, acceptance, regression, git

- **`tests/specify_cli/cli/commands/agent/`:**
  - `test_approval_after_forced_review_exit.py`: the `"orchestrator-api"` parameter (around :111);
  - `test_emit_review_result.py::test_both_verdict_surfaces_share_one_parser`: keep the CLI parser assertion if it stands alone;
  - `test_mission_cli_golden_contract.py::test_orchestrator_check_prerequisites_carries_the_definition_code`.
- **`tests/specify_cli/cli/commands/`:**
  - `test_implement_claim_concurrency.py`: the `_ORCHESTRATOR` parameter rows and `test_start_implementation_lets_a_lock_order_violation_propagate`;
  - `test_coord_reader_fixes.py`: the T018 class's four API tests, if they call the API. If they test `_read_path_resolver` directly, keep them and only fix the docstrings.
- **Others:**
  - `tests/specify_cli/acceptance/test_accept_requires_recorded_definition.py::test_orchestrator_accept_mission_carries_the_definition_code`;
  - `tests/specify_cli/regression/test_issue_1615_1616_1617_1618.py`: six tests. Keep any that test the shared resolver, and drop those that call the API;
  - `tests/specify_cli/git/test_commit_helpers.py::test_unrequested_paths_error_surfaces_as_did_land`: lines 918-919 assert against `upstream_contract.json`. Keep the did-land assertion and drop the contract-list assertion.

### Subtask T019 – Contract, `cli_gate`, ci

- **`tests/contract/test_machine_facing_canonical_fields.py`.** Drop three `test_orchestrator_*` tests. If the remaining file still uses the plugin fixture, remove that use, and delete the plugin here if WP03 deferred it.
- **`tests/contract/test_terminology_guards.py`.** Drop three `test_orchestrator_api_*` and `test_no_removed_orchestrator_api_command_names_in_live_docs`.
  - The latter's purpose (no live doc teaches a removed command) is covered by the removed-command scan for `src/`. For docs, check whether `test_docs_cli_reference_parity` covers it. If no gate covers docs, keep a narrowed version that asserts live docs do not name `orchestrator-api` (allowing ADRs, archive, reports and changelog), and record why.
- **`tests/cli_gate/test_safe_commands.py`** (two tests) and **`test_unsafe_commands.py`** (one test): drop the orchestrator cases.
- **`tests/ci/test_every_src_file_is_routed.py:82`.** WP05 owns this file. Leave it.

### Subtask T020 – Record removed functions

Add `removed_tests.json` rows with `"test": "<name>"` for each dropped function (WP03 owns the file; this is an out-of-map edit, recorded).

## Test Strategy

Run each touched file, then `tests/integration/` (only the touched files: integration is heavy), `tests/terminus/`, `tests/consolidation/`, `tests/lanes/`, `tests/status/`, `tests/specify_cli/lanes/`, `tests/specify_cli/status/`, `tests/specify_cli/cli/commands/agent/`, `tests/contract/`, `tests/cli_gate/` and `make test-fast`.

## Review Guidance

- For every dropped arm, a named surviving CLI arm.
- No `tests/` import of the package remains outside WP05's allow-lists and pins.

## Branch Strategy

- **Strategy**: `single_branch`. This work package runs in the write checkout on `kitty/mission-orchestrator-api-retirement-01MAP9KQ`. There are no lanes and no worktree.
- **Planning base branch**: `main`
- **Merge target branch**: `main`. The Mission lands as one PR (#8569), and the Operator merges it.

> These fields are populated by `spec-kitty agent mission finalize-tasks`.

## Standing rules for every work package of this Mission

- **Read first.** Read [spec.md](../spec.md), [plan.md](../plan.md) and [research.md](../research.md), including the adversarial review dispositions. Read the charter, `.kittify/charter/charter.md`.
- **Re-grep before editing.** Every file list here was taken at `050d77c8`, before S1 (#8565) merged. Re-grep your surface, and record any drift with `add-history`.
- **No replacement** (C-001). No shim, no compatibility layer, no relocated `CONTRACT_VERSION`.
- **History is kept** (C-003). Never edit a shipped migration, released changelog or release notes, `docs/archive`, `docs/reports`, another Mission's `kitty-specs/`, or the body of an existing ADR.
- **Recorded data stays readable** (C-005). A recorded acceptance mode `"orchestrator"` and API-written status rows (claims with no `agent` key) stay readable.
- **Purpose before proxy** (DIRECTIVE_056).
  - Do not port a test whose only guarantee was that two doors agree.
  - Do not keep production code only so that tests have something to call.
  - Do not add a new gate to prove adherence.
- **Recording removed tests.** Each deleted test file, and each deleted test function, gets a row in `tests/architectural/data/removed_tests.json`, shaped like this:
  ```json
  {"file": "...", "kind": "retired", "subject": "...", "reason": "...", "mission": "orchestrator-api-retirement-01MAP9KQ", "work_package": "WPxx"}
  ```
  Add `"test": "Class::name"` for a single function.
- **Tests to run.**
  - `make test-fast`.
  - Every test file of each module you touched.
  - The owning subsystem directories named below.
  - The named architectural gate files only, never the bare `tests/architectural/` directory and never `make test-full` (`NO_FULL_HEAVY_SUITES_IN_MISSION`).
  - Run `uv sync --frozen --all-extras` first and use the checkout's `.venv`.
  - Classify any red with the baseline-red rule in AGENTS.md.
  - Record commands and pass/fail counts with `add-history`.
- **Lint and format.** `uv run --frozen ruff check <files>`, `uv run --frozen ruff format --check --force-exclude <files>`, and mypy on changed source files. Zero new issues, and no new suppressions.
- **Escalate** any decision you need through the orchestrator. It asks the Operator with AskUserQuestion, never only in prose.
