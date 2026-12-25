---
work_package_id: WP05
title: Delete the interface and design-authoring source
dependencies:
- WP04
requirement_refs:
- SC-004
- FR-001
- FR-002
- FR-003
- FR-005
- FR-009
- C-001
- C-005
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T021
- T022
- T023
- T024
- T025
- T026
phase: Phase 4 - Withdraw the interface
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/
create_intent: []
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/orchestrator_api/**
- src/specify_cli/design/**
- src/specify_cli/core/contract_gate.py
- src/specify_cli/core/upstream_contract.json
- docs/contracts/upstream-3.0.0-shape.json
- src/specify_cli/status/design.py
- src/specify_cli/status/__init__.py
- src/specify_cli/status/claim_release.py
- tests/status/test_claim_release.py
- src/specify_cli/cli/commands/__init__.py
- src/specify_cli/compat/safety_modes.py
- src/specify_cli/compat/__init__.py
- src/specify_cli/migration/gate.py
- src/specify_cli/upgrade/incumbent_notice.py
- tests/specify_cli/upgrade/test_incumbent_notice.py
- src/specify_cli/cli/commands/next_cmd.py
- src/specify_cli/cli/commands/agent/mission_finalize.py
- src/specify_cli/acceptance/summary_core.py
- src/specify_cli/.contextive/orchestration.yml
- src/specify_cli/_completion_manifest.json
- tests/contract/conftest.py
- tests/contract/fixtures/mission_write_refusal_parity.yaml
- tests/architectural/data/removed_commands_post_t001.json
- tests/architectural/_gate_coverage.py
- tests/architectural/test_destructive_op_routing.py
- tests/architectural/test_evidence_gates_check_origin.py
- tests/architectural/test_integration_boundary.py
- tests/architectural/test_no_write_side_rederivation.py
- tests/architectural/test_tid251_enforcement.py
- tests/architectural/test_no_legacy_terminology.py
- tests/architectural/test_no_unsandboxed_agent_dispatch.py
- tests/architectural/test_status_read_single_door.py
- tests/architectural/test_anchor_lock_path_single_owner.py
- tests/lanes/test_lane_context_single_writer.py
- tests/consolidation/test_single_rollback_authority.py
- tests/coordination/test_commit_outcome_consumer_pin.py
- tests/kernel/test_byte_identity_mapping.py
- tests/runtime/test_bridge_engine.py
- tests/contract/test_example_round_trip.py
- tests/status/test_status_model_reference.py
- docs/architecture/status-model.md
- tests/specify_cli/compat/test_safety_modes_classify_every_command.py
- tests/ci/test_every_src_file_is_routed.py
- .github/workflows/ci-router.yml
- .github/ci-module-registry.yml
- .github/ci-consumer-census.json
- .github/ci-shard-timings.json
- scripts/ci/gate_selection.py
- scripts/canonical_producer_lint_baseline.txt
- tests/release/ci_retirement_scrub.json
- tests/release/coverage_breadth_baseline.json
- pyproject.toml
- ruff.toml
- pytest.ini
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 – Delete the interface and design-authoring source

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
- **Report progress** with `spec-kitty agent tasks add-history WP05 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

These go, together with every registration, gate, allow-list, CI row and baseline that names them:
- `spec-kitty orchestrator-api`, all its verbs and its package;
- design authoring (`src/specify_cli/design/`, `status/design.py`) and its receipt gates in `next` and `finalize-tasks`;
- `core/contract_gate.py` with `core/upstream_contract.json`.

`spec-kitty upgrade` still works, with its notice saying the interface is withdrawn.

Done when:
- `spec-kitty orchestrator-api` exits as an unknown command;
- `python -c "import specify_cli.cli.commands"` works;
- `grep -rln "specify_cli.orchestrator_api\|specify_cli.design\b\|contract_gate" src/ tests/ scripts/` returns nothing;
- the tests listed below pass.

## Context & Constraints

- **The importers are known.** Verification items 1, 2, 9, 11, 12, 14 and 18 list them. The only `src` importers of the package are `cli/commands/__init__.py:335` and `upgrade/incumbent_notice.py:44`. The host imports `design/` only in `next_cmd.py:190-191` and `mission_finalize.py:64-68`.
- **`status/`.** S1 edited `status/__init__.py` (it added guard names and `lifecycle_allows_edge` to `__all__`). Keep S1's additions and remove only these names:
  - `check_no_snapshot_drift`;
  - `tasks_are_finalized`;
  - `planned_claim_release_delta`.
- **Legacy data needs no code.**
  - Acceptance mode `"orchestrator"`: no reader branches on it (C-005).
  - Design receipts left in users' clones are harmless, as are the files under `<git-common-dir>/spec-kitty-design/` and `spec-kitty-locks/design-*.lock`. No migration cleans them; WP07's upgrade note mentions them.

## Subtasks & Detailed Guidance

### Subtask T021 – `incumbent_notice` without the package (FR-003)

- **Source.** `src/specify_cli/upgrade/incumbent_notice.py:44` imports `CONTRACT_VERSION`, and :95-99 uses it in `_RELEASE_NOTES`.
  - Rewrite the note to say the `orchestrator-api` interface is withdrawn.
  - Point programmatic readers to `--json` on ordinary commands. The Mission Status Read API is pinned for CI conformance only and not launched by the CLI (AGENTS.md), so do not present it as runnable today (review finding 12).
  - Do **not** relocate the constant.
- **Test.** Rewrite `tests/specify_cli/upgrade/test_incumbent_notice.py` (around :145-153), which imports `CONTRACT_VERSION`, to assert the new text.
  - This directory runs only in the nightly, so **run it locally**: `tests/specify_cli/upgrade/`.

### Subtask T022 – Delete the source and its registrations

- **Delete:**
  - `src/specify_cli/orchestrator_api/`;
  - `src/specify_cli/design/`;
  - `src/specify_cli/status/design.py`;
  - `src/specify_cli/core/contract_gate.py` and `core/upstream_contract.json`;
  - `docs/contracts/upstream-3.0.0-shape.json`, which only pins the JSON.
- **`status`.**
  - `src/specify_cli/status/__init__.py`: drop the `.design` import (around :13) and the `__all__` entries (around :569-570). Drop `planned_claim_release_delta` (around :169, :658).
  - `status/claim_release.py`: delete `planned_claim_release_delta`. Keep `planned_claim_release_fields`.
  - `tests/status/test_claim_release.py`: drop its test, and record it in `removed_tests.json` (out-of-map, recorded).
- **`src/specify_cli/cli/commands/__init__.py`.** Remove:
  - `_register_orchestrator_api` (around :334-337);
  - the registrar list entry (around :481);
  - the mapping (around :536);
  - `"orchestrator-api"` in `_TOP_LEVEL_GROUP_EMPTY_INVOCATION_EXCEPTIONS` (around :36).
- **`src/specify_cli/compat/safety_modes.py`.** Remove the orchestrator section (around :116-209: the verb sets, `_orchestrator_api_predicate` and `register_safety(("orchestrator-api",), ...)`). Remove the comment in `compat/__init__.py:70`.
  - `tests/specify_cli/compat/test_safety_modes_classify_every_command.py`: drop its three orchestrator tests, and record them.
- **`src/specify_cli/migration/gate.py`.** Remove the `invoked_subcommand == "orchestrator-api"` special case (around :68-72).

### Subtask T023 – Receipt gates and the user-facing remedy

- **`src/specify_cli/cli/commands/next_cmd.py`.** Remove:
  - `_api_authoring_completion_gate` (around :173) and its call (around :355);
  - `_emit_design_refusal` (around :152), now dead;
  - the `design` imports (around :190-191).
  - `next --result success` must behave exactly as before for every Mission, because the gate was a no-op without a receipt.
- **`src/specify_cli/cli/commands/agent/mission_finalize.py`.** Remove the `DesignError` / `native_finalization_scope` imports (around :64-68), `_enter_api_authored_finalize_scope` (around :1179-1209), its call (around :1713) and `finalize_scope.confirm(...)` (around :1853).
  - Keep the `--validate-only` and `--refresh-planning-commit` paths unchanged.
- **`src/specify_cli/acceptance/summary_core.py:117-118`.** Drop "or `--actor <name>` for orchestrator-api" from the remedy. Name only the host flag. Update any test that pins the text.

### Subtask T024 – Gates, allow-lists and path pins

Edit each gate so that it keeps its guarantee and names no deleted path. Run each one.

| File | Edit |
|---|---|
| `tests/architectural/test_evidence_gates_check_origin.py` | `_SCAN_DIRS` and the expected root (around :50, :73). `test_origin_gated_bypass_sites_are_found` (around :384-386) used the API site as its non-vacuity control. Replace it with a planted fixture or the remaining real bypass site, so the scan is still shown to find one. Removing the parameter itself is WP06's job; if no real site remains, a planted fixture is required. |
| `tests/consolidation/test_single_rollback_authority.py` | `_LANE_MERGE_CALLERS` (around :64) and the assertion text (around :30, :277-279) drop `orchestrator_api/consolidation.py`. |
| `tests/architectural/test_no_unsandboxed_agent_dispatch.py` | Imports `BANNED_FLAGS` from `envelope.py` (around :24, :39). Inline the four flags with a one-line rationale, and drop the envelope's allowed-file row. |
| `tests/architectural/test_status_read_single_door.py` | Drop the `design/validation.py::_tasks_finalized` allow-list row (around :223) and `_DRIFT` (around :195) (review finding 2). |
| `tests/architectural/test_anchor_lock_path_single_owner.py` | `FIXED_NAME_PLACEMENTS` drops `design/receipts.py` (around :42). |
| Path lists | `_gate_coverage.py` (around :2190-2193), `test_destructive_op_routing.py` (around :260, :803, :817), `test_integration_boundary.py` (around :13, :76), `test_no_write_side_rederivation.py` (around :574), `test_tid251_enforcement.py` (around :153), `test_no_legacy_terminology.py` (around :587), `tests/lanes/test_lane_context_single_writer.py`, `tests/coordination/test_commit_outcome_consumer_pin.py` (around :83, :148), `tests/kernel/test_byte_identity_mapping.py` (around :395-418, the `RegisteredSite` for `orchestrator_api.commands#note_timestamp`), `tests/runtime/test_bridge_engine.py` (around :144-148), `tests/contract/test_example_round_trip.py` (around :131). |
| `tests/status/test_status_model_reference.py:46` and `docs/architecture/status-model.md` | Change together. The page stops naming `spec-kitty orchestrator-api transition`, and the pin follows. |

### Subtask T025 – Conftest, fixtures, removed commands, `.contextive`, completion manifest

- **`tests/contract/conftest.py`** (review finding 1, **blocker**). Remove `_load_upstream_contract`, `_CONTRACT` and every contract fixture. Keep `pytest_terminal_summary`. Without this, all of `tests/contract/` fails to collect.
- **`tests/contract/fixtures/mission_write_refusal_parity.yaml:13-16`.** Re-attribute `TRANSITION_REJECTED`, `WP_ALREADY_CLAIMED`, `DEPENDENCIES_NOT_SATISFIED` and `WP_NOT_FOUND` to their remaining origin (`status/write_service_protocol.py`, origin `protocol`). Run `tests/contract/test_mission_write_contract.py`.
- **`tests/architectural/data/removed_commands_post_t001.json`.** Add the 27 `orchestrator-api` paths not yet declared: the group plus 26 verbs, since `answer-decision` is already there. Give each its `reason`, `backend_module`, `ruling` (the Operator's decisions of 2026-12-25, #8569) and `work_package`. Do not edit `cli_tree_base.json`.
- **`src/specify_cli/.contextive/orchestration.yml`** (around :23, :41, :77). Rewrite or remove the "Command Envelope" and "Orchestrator API" entries and the API mention in the origin-freshness entry.
- **`src/specify_cli/_completion_manifest.json`.** Regenerate it with its generator (see `tests/architectural/test_completion_manifest_freshness.py`).
- **Then run** `tests/architectural/test_governance_package_absent.py`: the removed-command scan must be clean.

### Subtask T026 – CI and packaging for source paths

- **`.github/workflows/ci-router.yml`.**
  - Remove `src/specify_cli/orchestrator_api/**` from the filter groups (around :234, :269, :348, :473, :504, :542).
  - Remove `src/specify_cli/design/**` (around :533) and the comment at :402.
  - Remove the contract triggers if WP03 left any.
- **`.github/ci-module-registry.yml`.** Remove the roots and `cov_targets` for `specify_cli.orchestrator_api` in six modules, and `specify_cli.design` (around :598). Remove the prose at :664 and :1054-1056.
- **The census** (review finding 4).
  - Regenerate `.github/ci-consumer-census.json` with `scripts/ci/consumer_census.py --write`.
  - Drop `core_misc` from `GROUP_MODULE_FANOUT["cli_lifecycle"]` in `scripts/ci/gate_selection.py` (around :99).
  - Run `tests/ci/test_consumer_census.py` and `tests/ci/test_consumer_census_cost.py`.
- **Generated baselines.** Regenerate with their scripts, or edit only these rows and say so:
  - `.github/ci-shard-timings.json`;
  - `tests/release/ci_retirement_scrub.json` (the orchestrator and design rows, and the group at :655-672);
  - `tests/release/coverage_breadth_baseline.json` (:3435-3446; :4659 is already stale, remove it);
  - `scripts/canonical_producer_lint_baseline.txt:21`.
- **`tests/ci/test_every_src_file_is_routed.py:82`.** Replace the sample row.
- **`pyproject.toml`.** Lines :54/:58 are comments, :433 and :489 are mypy lists, :586 is a stale ignore, :633 is the mutmut copy list.
- **`ruff.toml`** (:51, :84) and **`pytest.ini:84`** (prose).

## Test Strategy

Run `make test-fast`, then:
- `tests/specify_cli/upgrade/`, `tests/status/`, `tests/contract/`, `tests/ci/`;
- `tests/specify_cli/compat/`, `tests/cli_gate/`, `tests/specify_cli/cli/commands/`;
- the `next` tests (`tests/next/` and `tests/specify_cli/next/`) and the finalize-tasks tests (grep `mission_finalize`);
- `tests/specify_cli/acceptance/`, `tests/lanes/test_lane_context_single_writer.py`, `tests/kernel/test_byte_identity_mapping.py`, `tests/runtime/test_bridge_engine.py`, `tests/coordination/test_commit_outcome_consumer_pin.py`.

Run every architectural gate file edited in T024 and T025, plus:
- `test_governance_package_absent.py`
- `test_completion_manifest_freshness.py`
- `test_module_shard_registry.py`
- `test_pyproject_shape.py`
- `test_layer_rules.py`

Also run `uv run --frozen spec-kitty orchestrator-api --help` (expect an unknown command) and `uv run --frozen spec-kitty upgrade --dry-run` in a scratch project.

## Risks & Mitigations

- **The largest work package.** Commit in reviewable steps: source and registration, then gates, then CI. The branch is green only at the end of the work package, and that is the work package's contract.
- **Hand-edited generated files.** Use the generators.
- **The census cost test.** It follows finding 4's recipe.

## Review Guidance

- No import of a deleted module remains.
- The upgrade notice renders.
- Every gate edit keeps a non-vacuous control.
- No source file other than those listed changed behaviour.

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
