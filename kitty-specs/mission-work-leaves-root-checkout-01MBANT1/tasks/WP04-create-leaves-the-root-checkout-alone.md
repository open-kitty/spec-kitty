---
work_package_id: WP04
title: Create leaves the root checkout alone
dependencies:
- WP02
- WP03
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- FR-006
- FR-018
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
- T021
- T022
phase: Create
history:
- at: '2027-01-02T09:00:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/
create_intent: []
execution_mode: code_change
owned_files:
- src/specify_cli/core/mission_creation*.py
- src/specify_cli/cli/commands/agent/mission_create.py
- src/specify_cli/cli/commands/agent/mission_branch_context.py
- src/specify_cli/cli/commands/agent/mission_setup_plan.py
- src/specify_cli/meta_keys.py
- docs/api/cli-commands.md
- tests/_support/**
- tests/specify_cli/**
- tests/integration/**
- tests/core/**
- tests/lanes/**
- tests/coordination/**
- tests/mission_runtime/**
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP04 - Create leaves the root checkout alone

## Do This First: Load Agent Profile

Read the profile named in the frontmatter from the project's Charter (activation `spec-kitty`, kind `agent_profile`) and work by it.

## Objective

Create leaves the root checkout alone. The spec, `research.md` (evidence table) and `plan.md` (design decisions D-1 to D-7) in this Mission's folder are the context; read them before the code.

## Definition of done

- Requirements FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-018, NFR-001, NFR-002 hold for a Mission whose branch its worktree holds, shown by tests that run the commands on a real repository.
- A Mission whose branch the root checkout holds behaves as before.
- The tests of every touched module pass; ruff and mypy are clean on the touched files.

## Subtasks

### Subtask T016 - Mint the branch and its worktree before the scaffold

Refuse first; branch at the target's tip; record the rollback; add the worktree; write and commit there. No `create_return_branch`.

### Subtask T017 - Undo a failed create completely

Fault injection after the branch, after the worktree and after the commit; the root checkout's branch, index and files are as before; the same create then succeeds.

### Subtask T018 - Report the places and judge the verdict by the holder

`current_branch` is the caller's branch; `mission_checkout` is new; `branch_matches_target` is true while the holder is on the Mission branch.

### Subtask T019 - Notice a live Mission with the same slug in a worktree

Duplicate, recreate and resume-probe checks.

### Subtask T020 - Keep explicit `single_branch` as it is

A control on the same fixture.

### Subtask T021 - Move the shared test builders to the folder create reports

Keep one builder for a branch held by the root checkout, used for Missions under way.

### Subtask T022 - Drive a small and a large Mission from create to landing

Assert after every command that the root checkout's branch, tip and local edit are unchanged until the landing.

## Review guidance

Check that which checkout holds the Mission is asked through the existing lookup only, that no failure path removes the Mission's worktree or files, and that no message tells the reader to switch the root checkout.
