---
work_package_id: WP03
title: Delete the API-only tests and the contract CI lane
dependencies:
- WP02
requirement_refs:
- FR-009
- NFR-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T011
- T012
- T013
- T014
- T015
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
- tests/orchestrator_api/**
- tests/specify_cli/orchestrator_api/**
- tests/agent/test_envelope_unit.py
- tests/agent/test_json_envelope_contract_integration.py
- tests/agent/test_json_group_typer_surface.py
- tests/agent/test_orchestrator_append_history_coord.py
- tests/agent/test_orchestrator_commands_integration.py
- tests/agent/test_orchestrator_lane_allocation.py
- tests/agent/test_orchestrator_lane_context_refresh.py
- tests/agent/test_orchestrator_merge_target.py
- tests/agent/test_orchestrator_primary_read_surface_coord.py
- tests/contract/test_orchestrator_api.py
- tests/specify_cli/core/test_contract_gate.py
- tests/ci/test_orchestrator_api_contract_routing.py
- tests/architectural/test_orchestrator_api_per_pr_claim.py
- tests/docs/test_orchestrator_api_verb_doc_presence.py
- tests/_support/orchestrator_experimental.py
- tests/conftest.py
- tests/specify_cli/design/**
- tests/specify_cli/cli/commands/test_next_api_authoring_gate.py
- tests/specify_cli/cli/commands/test_governed_mission_type_surfaces.py
- .github/workflows/ci-nightly.yml
- tests/architectural/_interpreter_shard_roster.py
- tests/architectural/ci_topology_census.json
- tests/ci/test_ci_speed_hardening.py
- tests/architectural/data/removed_tests.json
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP03 – Delete the API-only tests and the contract CI lane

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
- **Report progress** with `spec-kitty agent tasks add-history WP03 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

Delete every test file whose subject is the API or design authoring, and the CI rows that name those **test** directories, while the source still exists. The branch stays green.

Source CI rows (`src/specify_cli/orchestrator_api/**` and `design/**` roots, filters and cov targets) belong to WP05. Do not touch them here.

Done when:
- the files below are gone;
- `tests/conftest.py` no longer registers the plugin;
- the contract lane is gone from CI;
- `removed_tests.json` has a row for every deleted file and for each function WP01 retired;
- the fast tier, `tests/ci`, `tests/contract`, `tests/architectural/test_module_shard_registry.py`, `tests/architectural/test_interpreter_shard_coverage.py` and the topology census test pass.

## Subtasks & Detailed Guidance

### Subtask T011 – API-only files and the plugin

- **Delete:**
  - `tests/orchestrator_api/` (24 files) **after** confirming WP01 re-homed what it had to;
  - `tests/specify_cli/orchestrator_api/` (23 files plus `__init__.py`);
  - the nine `tests/agent/` files in `owned_files`. All drive the API in-process; the lane-context-refresh twin `tests/agent/test_agent_action_lane_context_refresh.py` stays;
  - `tests/contract/test_orchestrator_api.py`, `tests/specify_cli/core/test_contract_gate.py`, `tests/ci/test_orchestrator_api_contract_routing.py`, `tests/architectural/test_orchestrator_api_per_pr_claim.py`, `tests/docs/test_orchestrator_api_verb_doc_presence.py`.
- **The plugin.** Delete `tests/_support/orchestrator_experimental.py` and its plugin registration in `tests/conftest.py` (around :57).
  - Its fixture is still used by dual-door files that WP04 owns: `test_machine_facing_canonical_fields.py`, `test_default_mission_consolidate_lands_primary.py` and three terminus files.
  - **Decide by grep:** if any non-deleted file still uses the fixture, move this deletion to WP04 and record that. Never leave a dangling fixture reference.
- **Helpers imported across files** (verification, "Additions"):
  - `tests/terminus/test_consolidate_skip_worktree_checkout.py:82` imports `_envelope` from an API test;
  - `test_api_claim_sidecar_5781.py` imports `tests/agent/test_orchestrator_commands_integration.py` helpers.
  - Grep for `from tests.orchestrator_api`, `from tests.specify_cli.orchestrator_api` and `from tests.agent.test_orchestrator` across `tests/`. Any importer outside this work package's deletions must keep working: inline the helper there (an out-of-map edit, recorded), or defer that deletion to WP04.
- **`test_api_claim_sidecar_5781.py`.** WP01 decided which host-only test survives, namely `test_status_emit_to_claimed_records_the_claiming_agent`. If it was not moved, move it now to `tests/status/` or `tests/specify_cli/cli/commands/` before deleting the file.

### Subtask T012 – Design tests

Delete:
- `tests/specify_cli/design/`;
- `tests/specify_cli/cli/commands/test_next_api_authoring_gate.py`;
- the four `build_design_context` tests and the `DesignContextError, build_design_context` import in `tests/specify_cli/cli/commands/test_governed_mission_type_surfaces.py`:
  - `test_design_context_before_creation_reads_the_definition_create_would_record`;
  - `test_design_context_before_creation_refuses_when_charter_cannot_answer`;
  - `test_design_context_of_a_mission_in_flight_continues_under_its_recorded_definition`;
  - `test_design_context_refuses_a_definition_charter_served_under_another_id`.

Their guarantee now lives at create (WP01 T005 and the existing create tests). Name that in the removal reasons.

### Subtask T013 – The contract CI lane

- **`.github/workflows/ci-router.yml`.** Remove:
  - the `orchestrator_api_contract` output (around :129-131);
  - the filter (around :295-319);
  - the `tests-orchestrator-api-contract` job (around :1812-1840);
  - its `router-gate` needs entry (around :1990).
  The router is owned by WP05 for the source globs. This edit is the lane only, an out-of-map edit recorded with its rationale.
- **`scripts/ci/gate_selection.py`.** `CONTRACT_SHAPE_PR_PATHS` (around :1218-1223) holds only the deleted test.
  - Delete the lane constant and its consumers if nothing else uses them.
  - If the #7874 comment marks it as a home for future modules, leave an empty tuple and say why.
  - Record this edit as out-of-map too: WP05 owns the file.
- **`tests/ci/test_ci_speed_hardening.py:94`.** Drop `tests-orchestrator-api-contract` from the expected needs.

### Subtask T014 – Test-directory rows in CI data

- **`.github/ci-module-registry.yml`.** Remove `tests/specify_cli/orchestrator_api` from `execution_context` `test_dirs` (around :537, with its comments) and the out-of-matrix `tests/orchestrator_api` (around :972-984). Record as out-of-map: WP05 owns the file for source roots.
  - Also `tests/specify_cli/design` (around :663-668). Otherwise `test_declared_test_dirs_exist_and_are_directories` fails.
- **`.github/workflows/ci-nightly.yml:729`.** Remove both API test directories from the 3.13 interpreter shard.
- **`tests/architectural/_interpreter_shard_roster.py:220,228`.**
- **`tests/architectural/ci_topology_census.json:170-176,322`.** Regenerate it with its script if one exists.

### Subtask T015 – Record the removals

- Add rows to `tests/architectural/data/removed_tests.json` for every file deleted here and each function WP01 retired:
  - kind `retired`;
  - a subject naming the deleted interface module;
  - a reason citing #8569 and the Operator's decisions of 2026-12-25;
  - `mission`, and `work_package` as the work package that did the deletion.
- Keep the file valid JSON and sorted the way it already is.

## Test Strategy

Run `make test-fast` and `tests/ci/`, `tests/contract/`, `tests/specify_cli/cli/commands/test_governed_mission_type_surfaces.py`, plus these architectural gates:
- `tests/architectural/test_module_shard_registry.py`
- `test_interpreter_shard_coverage.py`
- the topology census test (grep `ci_topology_census` under `tests/architectural`)
- `test_ci_corpus_trigger_completeness.py`

## Risks & Mitigations

- **A deleted helper module is still imported elsewhere.** Grep before deleting.
- **A registry row removed for a directory that still exists.** Only remove rows for directories deleted here.

## Review Guidance

- Each deleted file has its `removed_tests.json` row.
- No CI file names a deleted test directory.
- Source roots are untouched; WP05 handles them.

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
