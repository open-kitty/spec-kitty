---
work_package_id: WP06
title: Collapse the consolidation residue
dependencies:
- WP05
requirement_refs:
- FR-004
- FR-012
- NFR-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T027
- T028
- T029
- T030
phase: Phase 5 - Consolidation
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/consolidation/
create_intent: []
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/consolidation/entry_preflight.py
- src/specify_cli/consolidation/reconciliation.py
- src/specify_cli/consolidation/reconciliation_bound.py
- src/specify_cli/consolidation/approved_bound.py
- src/specify_cli/consolidation/preflight_retarget.py
- src/specify_cli/consolidation/reconciliation_other_mission.py
- src/specify_cli/consolidation/reconciliation_rendering.py
- src/specify_cli/consolidation/reconciliation_claim.py
- src/specify_cli/consolidation/executor.py
- src/specify_cli/consolidation/phase_teardown.py
- src/specify_cli/cli/commands/consolidate.py
- src/specify_cli/cli/commands/safe_commit_cmd.py
- src/specify_cli/git/commit_helpers.py
- src/specify_cli/missions/archive_reclaim.py
- tests/consolidation/test_merge_compat_surface.py
- tests/consolidation/test_merge_recovery.py
- tests/specify_cli/cli/commands/test_merge.py
- tests/specify_cli/test_runtime_hard_fail.py
- tests/cli/commands/test_merge_status_commit.py
- tests/specify_cli/cli/commands/test_merge_coord_topology_1772.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP06 – Collapse the consolidation residue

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
- **Report progress** with `spec-kitty agent tasks add-history WP06 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

`consolidation/` keeps one executor. No entry point remains whose only caller was the deleted `orchestrator_api/consolidation.py`. `consolidate` behaves exactly as before (FR-004). The never-raised backstop errors go (FR-012).

Done when the symbols below are gone and their `__all__` and re-exports are removed, and these pass:
- `tests/consolidation/`, `tests/terminus/`;
- the merge tests and the safe-commit tests;
- `tests/architectural/test_evidence_gates_check_origin.py`;
- `tests/consolidation/test_single_rollback_authority.py`.

## Context & Constraints

- **Callers verified at `050d77c8`** (verification items 3 to 8, 13 and 17). By now WP05 has deleted the only caller. Re-grep each symbol before deleting it.
- **S4 coordinates.** The Core rebuild's S4 plans `consolidation/` against this shape. Keep the diff to deletions and the edits they force.

## Subtasks & Detailed Guidance

### Subtask T027 – API-only entry points and `origin_gated`

- **`consolidation/entry_preflight.py`.** Delete the public alias `pre_mutation_safety_preflight` (around :271-273). The private `_pre_mutation_safety_preflight` stays.
- **`consolidation/reconciliation_bound.py`.** Delete `approved_bound_refusal` (around :598, `__all__` :706) and its re-export in `consolidation/reconciliation.py` (around :166).
  - Rewrite the docstrings in `reconciliation_claim.py` (around :190-193) and `approved_bound.py` (around :29) that mention it.
  - WP01 moved the tests off it. Confirm that `grep -rn approved_bound_refusal tests/` is empty.
- **`consolidation/approved_bound.py`.** Delete `refusal_codes` (around :359, `__all__` :991). `wp_evidence._refusal_codes` is a different function and stays.
- **`consolidation/preflight_retarget.py`.** Delete `persisted_retarget_refusal` (around :351).
- **`consolidation/executor.py`.** Remove the `origin_gated` parameter from `_run_lane_based_consolidation` (around :1066, :1096, :1139). The origin gate then always runs, as it already did for every caller left.
  - If `tests/architectural/test_evidence_gates_check_origin.py` (WP05's) still names the parameter, edit it (out-of-map, recorded) so its scan stays non-vacuous.

### Subtask T028 – The other-Mission claim-free form

- **`consolidation/reconciliation_other_mission.py`.** Delete `other_mission_status_changes_by_carrier` (around :195) and `_other_mission_status_changes_on_refs` (around :226), and their `__all__` entry (around :256).
  - Delete the `mission_branch` field (around :51), which only that path set.
- **`consolidation/reconciliation_rendering.py:80-82`.** Read `mission_branch_name(slug)` directly; that was the fallback for every remaining caller. Behaviour is unchanged for `consolidate`.

### Subtask T029 – `consolidate.py` re-exports (R2)

- **`src/specify_cli/cli/commands/consolidate.py`** (around :149-161 and `__all__` :1686-1711). Drop the re-exports of `_mark_wp_merged_done`, `_assert_merged_wps_reached_done`, `_assert_merged_wps_done_on_target`, `_has_transition_to`, `_reconcile_completed_wps_for_resume` and `_resolve_merge_actor`.
- **Repoint the importing tests** at `specify_cli.consolidation.done_bookkeeping` (or wherever each name lives):
  - `tests/specify_cli/test_runtime_hard_fail.py:287`;
  - `tests/specify_cli/cli/commands/test_merge.py:44,47`;
  - `tests/cli/commands/test_merge_status_commit.py:82`;
  - `tests/specify_cli/cli/commands/test_merge_coord_topology_1772.py:411`;
  - `tests/consolidation/test_merge_recovery.py:237-346`.
- **`tests/consolidation/test_merge_compat_surface.py`** (around :115-120, :225-228). Drop the six names from the pinned compat surface.
- Check that no test monkeypatches these names on the `consolidate` module by string.

### Subtask T030 – Never-raised backstop errors (FR-012)

- **`src/specify_cli/git/commit_helpers.py`.** Delete `SafeCommitBackstopError` (around :611), `UnexpectedStagedPath` (around :604) and the docstring note (around :52-58).
- **Catch sites to edit:**
  - `cli/commands/safe_commit_cmd.py` (around :89, :572);
  - `missions/archive_reclaim.py` (around :40, :342);
  - `consolidation/phase_teardown.py` (around :41, `_BOOKKEEPING_COMMIT_ERRORS` :103).
- **Check first.** Nothing raises them: `grep -rn "raise SafeCommitBackstopError\|raise UnexpectedStagedPath" src/` must be empty.

## Test Strategy

- Run `tests/consolidation/`, `tests/terminus/`, `tests/specify_cli/cli/commands/test_merge*.py`, `tests/cli/commands/test_merge_status_commit.py`, `tests/specify_cli/test_runtime_hard_fail.py`, the safe-commit tests (grep `safe_commit_cmd`) and `tests/specify_cli/missions/`.
- Run the architectural gates `test_evidence_gates_check_origin.py`, `test_layer_rules.py` and `test_destructive_op_routing.py`.
- Run `make test-fast`.

## Review Guidance

- The diff consists of deletions and the edits they force.
- `consolidate`'s behaviour and refusal codes are unchanged.
- The `__all__` lists are consistent.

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
