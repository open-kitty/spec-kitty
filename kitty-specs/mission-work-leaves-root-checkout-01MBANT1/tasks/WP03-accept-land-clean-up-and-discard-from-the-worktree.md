---
work_package_id: WP03
title: Accept, land, clean up and discard from the worktree
dependencies:
- WP01
requirement_refs:
- FR-013
- FR-014
- FR-015
- FR-016
- FR-019
- NFR-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T011
- T012
- T013
- T014
- T015
phase: Readers
history:
- at: '2027-01-02T09:00:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/
create_intent:
- tests/integration/test_mission_worktree_landing.py
execution_mode: code_change
owned_files:
- src/specify_cli/acceptance/**
- src/specify_cli/cli/commands/accept.py
- src/specify_cli/cli/commands/mission_type.py
- src/specify_cli/consolidation/**
- src/specify_cli/lanes/single_branch_landing.py
- tests/integration/test_mission_worktree_landing.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP03 - Accept, land, clean up and discard from the worktree

## Do This First: Load Agent Profile

Read the profile named in the frontmatter from the project's Charter (activation `spec-kitty`, kind `agent_profile`) and work by it.

## Objective

Accept, land, clean up and discard from the worktree. The spec, `research.md` (evidence table) and `plan.md` (design decisions D-1 to D-7) in this Mission's folder are the context; read them before the code.

## Definition of done

- Requirements FR-013, FR-014, FR-015, FR-016, FR-019, NFR-001 hold for a Mission whose branch its worktree holds, shown by tests that run the commands on a real repository.
- A Mission whose branch the root checkout holds behaves as before.
- The tests of every touched module pass; ruff and mypy are clean on the touched files.

## Subtasks

### Subtask T011 - Accept reads uncommitted work in the holder

Uncommitted code there refuses; unrelated changes in the root checkout do not.

### Subtask T012 - Consolidate refuses uncommitted work in the holder before any branch moves

Also on a fresh run, not only on `--resume`.

### Subtask T013 - Record the landing on the target's copy

After the landing of a one-branch Mission the run reads and writes the target checkout's Mission directory.

### Subtask T014 - Remove the worktree, then the branch

Through the guard, one decision for both; `--keep-worktree` or `--keep-branch` keeps both. `--abort` and `--resume` still work.

### Subtask T015 - Discard without switching the root checkout

Name uncommitted files first; remove worktree and branch.

## Review guidance

Check that which checkout holds the Mission is asked through the existing lookup only, that no failure path removes the Mission's worktree or files, and that no message tells the reader to switch the root checkout.
