---
work_package_id: WP08
title: Acceptance judges declared fulfilment; the non-WP route comes from the definition
dependencies: [WP05, WP06]
requirement_refs:
- FR-007
- FR-009
- FR-013
subtasks: []
phase: S4 - Consolidation and acceptance
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:50:00Z'
  actor: claude
  action: Outline generated via /spec-kitty.tasks; subtasks are detailed when its gate opens
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/acceptance/
create_intent:
- tests/acceptance/test_definition_fulfilment.py
execution_mode: code_change
owned_files:
- src/specify_cli/acceptance/**
- src/specify_cli/consolidation/undertaking_landing.py
- tests/acceptance/test_definition_fulfilment.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP08 – Acceptance judges declared fulfilment; the non-WP route comes from the definition

**Requirements:** FR-007, FR-009, FR-013. **Depends on:** WP05, WP06.

## Objective

- `accept` reports four things separately:
  - terminal progression;
  - authored outcomes, as written;
  - fulfilment, read from the progression record, i.e. each step was left with its recorded conditions (D-11);
  - acceptance, the authorised decision.
- It never requires `approved` or `done` unless the definition declares it.
- `lands_without_work_packages` decides from whether the recorded definition declares a lifecycle, not from `tasks/WP*.md` / `lanes.json` (FR-009). Missions recorded before this change follow ruling Q-L.
- Departure triage in scope (FR-013): the artifact path check that looks at the repository root's `research/` instead of `kitty-specs/<m>/`. Triage the misleading governance-absence responses and fix or file them.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
