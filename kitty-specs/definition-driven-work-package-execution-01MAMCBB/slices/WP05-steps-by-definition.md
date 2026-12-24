---
work_package_id: WP05
title: 'Steps by definition: declared moves and completion replace step ids; guarded
  step transitions; the transition taken is recorded'
dependencies:
- WP04
requirement_refs:
- FR-005
- FR-006
subtasks: []
phase: S3 - Steps by definition
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:50:00Z'
  actor: claude
  action: Outline generated via /spec-kitty.tasks; subtasks are detailed when its
    gate opens
agent_profile: implementer-ivan
authoritative_surface: src/runtime/next/
create_intent:
- tests/next/test_definition_driven_steps.py
- docs/explanation/definition-driven-execution.md
execution_mode: code_change
owned_files:
- src/runtime/next/runtime_bridge*.py
- src/runtime/next/decision.py
- src/runtime/next/prompt_builder.py
- src/runtime/next/next_invocation_lifecycle.py
- src/mission_runtime/resolution.py
- src/kernel/mission_runtime_shape.py
- src/specify_cli/cli/commands/agent/workflow_cores.py
- tests/next/test_definition_driven_steps.py
- docs/explanation/definition-driven-execution.md
role: implementer
task_type: implement
---
# Work Package Prompt: WP05 – Steps by definition: declared moves and completion replace step ids; guarded step transitions; the transition taken is recorded

**Requirements:** FR-005, FR-006. **Depends on:** WP04.

## Objective

Behaviour that today keys on the step ids `implement` and `review` comes from the definition instead. That covers `step_ids_declare_wp_iteration`, the ~dozen sites in R-3, and `code_producing()`.

## Executor semantics (decision D-9, from the architecture lens)

- (a) A WP's activity is the step whose declared moves include an edge from the WP's standing that is eligible, meaning its guards pass. Moves don't restrict timing (ADR-0089 ruling 2).
- (b) Declaration order breaks ties. This is a documented Core scheduling policy, not methodology.
- (c) A Mission step is left only when its authored `completes_when` and the guards on its transitions pass. Core adds no quiescence rule of its own.
- (d) An `in_review` WP is not reassigned, by today's claim binding.
- (e) Rework is WP-level.
- Step events are raised by the performer (`next --event`). Among the step's transitions on that event, the one whose guards pass is taken. If more than one passes, or none does, the step is not left and the refusal names the reason.
- The transition taken, with its event and guard outcomes, goes into #8497's progression record.
- The non-owned `next`'s lifecycle records are committed with the Mission (decision recorded 24 Dec).

## Also in scope

- The early check of #8537's open item for lanes Missions.
- Departure (2b) item 4: `next` reporting `mission_state: implement` for a type with no implement step.

## Documentation

Write `docs/explanation/definition-driven-execution.md` for pack authors. It covers Core's executor semantics, the reading of guard/1, the builtins Core implements, and how landing is to become a transition action (C-010).

## Definition of done

- No source file selects behaviour by step id (SC-002, for this WP's files).
- Software-dev runs unchanged from #502's definition, including its `implement.completes_when` if the lander added it.
- A definition with differently named steps runs.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
