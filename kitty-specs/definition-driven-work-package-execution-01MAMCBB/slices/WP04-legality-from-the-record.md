---
work_package_id: WP04
title: A Work Package's moves are the recorded lifecycle's edges whose guards pass; it starts in the authored initial state
dependencies: [WP01, WP03]
requirement_refs:
- FR-003
- FR-004
- FR-012
- NFR-004
subtasks:
- T013
- T014
- T015
- T016
phase: S1 - Definition consumption and legality
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/status/
create_intent:
- tests/status/test_recorded_lifecycle_legality.py
execution_mode: code_change
owned_files:
- src/specify_cli/status/wp_state.py
- src/specify_cli/status/transitions.py
- tests/status/test_recorded_lifecycle_legality.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP04 – A Work Package's moves are the recorded lifecycle's edges whose guards pass; it starts in the authored initial state

**Requirements:** FR-003, FR-004, FR-012, NFR-004. **Depends on:** WP01, WP03.

## Objective

For a Mission whose recorded definition carries a lifecycle, legality comes from that lifecycle:
- the edge `(standing, to)` exists;
- its blocking guards pass, decided by WP03's `decide`;
- `force` keeps today's behaviour (C-012).

A WP is seeded into the authored `initial` state. In S1 that is always one of the nine names, because WP01 refuses any other.

## Open dependency

Q-L is ruled: "Record by migration" (C-013). Missions recorded without a lifecycle get the foundation lifecycle written into their record by WP09's upgrade migration. Until WP09 lands, keep today's `wp_state.py` machine for exactly those Missions, behind one named function (`legacy_interpretation()`) and nothing more. WP09 deletes it.

## Subtasks

- **T013** `transitions.validate_transition(from, to, ctx, *, lifecycle: RecordedLifecycle | None)`: with a lifecycle, decide from it; without one, use the interim above. Thread the Mission's recorded lifecycle from the existing call sites:
  - `status/transition_pipeline.py:445`;
  - `cli/commands/agent/tasks_transition_core.py:386`;
  - `lanes/recovery.py:83`.

  Edits to call sites outside `owned_files` are allowed with a one-line rationale each (ownership leeway); keep them minimal.
- **T014** Seeding: finalize-tasks' `genesis -> planned` seed becomes `genesis -> <recorded initial>`. Find the seeding site, and record the edit as an out-of-map change with a rationale.
- **T015** The fixed edge table is no longer consulted for lifecycle Missions. Keep `ALLOWED_TRANSITIONS` only where the legacy interpretation needs it. Remove any test that only pins the incumbent table as such: judge it the way DIRECTIVE_056 says.
- **T016** Acceptance tests at `move-task`:
  - software-dev with the #502 lifecycle accepts every incumbent move and refuses a move whose edge the definition removed (US2-3);
  - a guard failing on an edge refuses the move and writes nothing;
  - a legacy Mission without a lifecycle behaves exactly as today (NFR-004).

## Definition of done

- US2's legality scenarios pass from the record.
- The legacy path is unchanged and confined to one function.
- `tests/status/` and `make test-fast` pass.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
