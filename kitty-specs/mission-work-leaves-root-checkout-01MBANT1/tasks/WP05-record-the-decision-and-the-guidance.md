---
work_package_id: WP05
title: Record the decision and correct the guidance
dependencies:
- WP04
requirement_refs:
- FR-020
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T023
- T024
- T025
- T026
phase: Record
history:
- at: '2027-01-02T09:00:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: scribe-sally
authoritative_surface: docs/
create_intent:
- docs/changelog/unreleased/7909.changed.md
execution_mode: code_change
owned_files:
- docs/**
- src/specify_cli/assets/skills/**
- AGENTS.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 - Record the decision and correct the guidance

## Do This First: Load Agent Profile

Read the profile named in the frontmatter from the project's Charter (activation `spec-kitty`, kind `agent_profile`) and work by it.

## Objective

Record the decision and correct the guidance. The spec, `research.md` (evidence table) and `plan.md` (design decisions D-1 to D-7) in this Mission's folder are the context; read them before the code.

## Definition of done

- Requirements FR-020 hold for a Mission whose branch its worktree holds, shown by tests that run the commands on a real repository.
- A Mission whose branch the root checkout holds behaves as before.
- The tests of every touched module pass; ruff and mypy are clean on the touched files.

## Subtasks

### Subtask T023 - Amend ADR 2026-11-06-3

The layout, the explicit way to use the root checkout, the settlement steps, what stays.

### Subtask T024 - Correct the guides, references and context pages

Everything research found false, including the two worktree pages that leave out `--owned-checkout`. No bot-generated index or inventory.

### Subtask T025 - Correct Core's skills and agent instructions

`spec-kitty-git-workflow`, `spec-kitty-mission-review`, `spec-kitty-implement-review`, `AGENTS.md`.

### Subtask T026 - Write the changelog fragment and regenerate the command reference through its generator

Run the docs gates and the terminology guard.

## Review guidance

Check that which checkout holds the Mission is asked through the existing lookup only, that no failure path removes the Mission's worktree or files, and that no message tells the reader to switch the root checkout.
