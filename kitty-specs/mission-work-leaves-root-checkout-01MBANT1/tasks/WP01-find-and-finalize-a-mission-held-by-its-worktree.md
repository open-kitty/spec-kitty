---
work_package_id: WP01
title: Find and finalize a Mission that its worktree holds
dependencies: []
requirement_refs:
- FR-007
- FR-008
- FR-009
- FR-017
- FR-019
- NFR-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: Readers
history:
- at: '2027-01-02T09:00:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/
create_intent:
- tests/_support/mission_layout.py
- tests/integration/test_mission_worktree_finalize.py
execution_mode: code_change
owned_files:
- src/specify_cli/status/read_surface.py
- src/specify_cli/coordination/legacy_resolution.py
- src/specify_cli/lanes/topology_settlement.py
- src/specify_cli/cli/commands/agent/mission_finalize*.py
- src/mission_runtime/resolution.py
- tests/_support/mission_layout.py
- tests/integration/test_mission_worktree_finalize.py
- tests/lanes/test_topology_settlement_compensation.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 - Find and finalize a Mission that its worktree holds

## Do This First: Load Agent Profile

Read the profile named in the frontmatter from the project's Charter (activation `spec-kitty`, kind `agent_profile`) and work by it.

## Objective

Find and finalize a Mission that its worktree holds. The spec, `research.md` (evidence table) and `plan.md` (design decisions D-1 to D-7) in this Mission's folder are the context; read them before the code.

## Definition of done

- Requirements FR-007, FR-008, FR-009, FR-017, FR-019, NFR-001 hold for a Mission whose branch its worktree holds, shown by tests that run the commands on a real repository.
- A Mission whose branch the root checkout holds behaves as before.
- The tests of every touched module pass; ruff and mypy are clean on the touched files.

## Subtasks

### Subtask T001 - Add a test helper that puts a default Mission's branch in its worktree and the root checkout on the user's branch

Build it from a real create, `git` and `CoordinationWorkspace`, so that the later create change only replaces the helper's body.

### Subtask T002 - Make the status read door and the legacy check find a default Mission's directory in the checkout that holds its branch

`_locate_mission` adds a holder for explicit Missions only. A root without `meta.json`, with or without a leftover folder, must give the holder's directory. Reproduce first: a one-package finalize fails with `names no mission_id`.

### Subtask T003 - Settle with lanes from the worktree

Checks: branch not started, worktree clean, no lane branches. Steps: commit in the worktree, re-stamp `meta.json`, write `lanes.json`. The root checkout is not read. The existing step list stays for a branch that the root checkout holds.

### Subtask T004 - Undo without touching a checkout

Inject a failure in each step and after settlement. Branch tip, `meta.json`, files and the worktree are as before.

### Subtask T005 - Name the restoring command when no checkout holds the branch

Without `create_return_branch` the remedy is `git worktree add`, not `git switch` in the root checkout.

## Review guidance

Check that which checkout holds the Mission is asked through the existing lookup only, that no failure path removes the Mission's worktree or files, and that no message tells the reader to switch the root checkout.
