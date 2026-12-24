---
work_package_id: WP06
title: Operational facts are produced through one seam to Events' operational_fact family
dependencies: [WP04]
requirement_refs:
- FR-008
subtasks: []
phase: S2b - Operational facts
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:50:00Z'
  actor: claude
  action: Outline generated via /spec-kitty.tasks; subtasks are detailed when its gate opens
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/status/
create_intent:
- src/specify_cli/status/operational_facts.py
- tests/status/test_operational_facts.py
execution_mode: code_change
owned_files:
- src/specify_cli/status/operational_facts.py
- src/specify_cli/status/transition_pipeline.py
- tests/status/test_operational_facts.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP06 – Operational facts are produced through one seam to Events' operational_fact family

**Requirements:** FR-008. **Depends on:** WP04.

## Gate

**Gated on spec-kitty-events 13.0.0 with the `operational_fact` family, and its service release, both released.** The Operator confirms the bump (C-002). Do not start before; no stand-in schema.

## Objective

Core produces these facts and keeps no copy of its own:
- admission (`decision`, `content_sha` stamped by Core from the move's lane-head reading, `basis`, `lane_event_id`);
- contribution boundary;
- progression outcome (requested moves and occurrences, with guard outcomes);
- landing.

They go through one seam to Events' typed facts. The seam writes diary rows, and through the write transport once WP10 exists.

## Rules

- The mover declares admit, exclude or new-contribution explicitly (Q1, C-011).
- An admit is eligible only when its move was unforced and its blocking guards all passed (D-4, C-011).
- A forced or `migration:` move opens no contribution (D-6).
- `dependency-ready` moves to its name-free form (WP03's S1 interim retires).

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
