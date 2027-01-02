---
work_package_id: WP02
title: Work packages run in the Mission's checkout
dependencies:
- WP01
requirement_refs:
- FR-010
- FR-011
- FR-012
- FR-019
- NFR-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T006
- T007
- T008
- T009
- T010
phase: Readers
history:
- at: '2027-01-02T09:00:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/
create_intent:
- tests/integration/test_mission_worktree_work_packages.py
execution_mode: code_change
owned_files:
- src/specify_cli/workspace/context.py
- src/specify_cli/lanes/checkout_occupancy.py
- src/specify_cli/lanes/implement_support.py
- src/specify_cli/cli/commands/agent/workflow*.py
- src/specify_cli/cli/commands/agent/tasks_*.py
- src/specify_cli/cli/commands/implement*.py
- src/specify_cli/core/worktree_topology.py
- src/runtime/next/prompt_builder.py
- tests/integration/test_mission_worktree_work_packages.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 - Work packages run in the Mission's checkout

## Do This First: Load Agent Profile

Read the profile named in the frontmatter from the project's Charter (activation `spec-kitty`, kind `agent_profile`) and work by it.

## Objective

Work packages run in the Mission's checkout. The spec, `research.md` (evidence table) and `plan.md` (design decisions D-1 to D-7) in this Mission's folder are the context; read them before the code.

## Definition of done

- Requirements FR-010, FR-011, FR-012, FR-019, NFR-002 hold for a Mission whose branch its worktree holds, shown by tests that run the commands on a real repository.
- A Mission whose branch the root checkout holds behaves as before.
- The tests of every touched module pass; ruff and mypy are clean on the touched files.

## Subtasks

### Subtask T006 - Resolve a one-branch Mission's work packages to the checkout that holds its branch

Lift the `single_branch` exemption in `planning_mission_branch_target` when the holder is not the root checkout. A branch held by root keeps the repo-root workspace.

### Subtask T007 - Count writers in that checkout

The occupancy scan, the advisory writer list and the claim lock take the resolved checkout. Change this together with the first subtask.

### Subtask T008 - Take the target branch from the Mission's record

`_ensure_target_branch_checked_out` (two copies) answers with the branch the root checkout is on. The pre-review base and the done-ancestry check depend on it.

### Subtask T009 - Check uncommitted Mission files where they are

The research and artifact check before `for_review` runs `git status` in the root checkout.

### Subtask T010 - Say the right place in prompts and messages

Implement, review and `next` prompts name the worktree, the branch and the folder with the planning files; nothing tells the agent to work in the root checkout or that the files are elsewhere.

## Review guidance

Check that which checkout holds the Mission is asked through the existing lookup only, that no failure path removes the Mission's worktree or files, and that no message tells the reader to switch the root checkout.
