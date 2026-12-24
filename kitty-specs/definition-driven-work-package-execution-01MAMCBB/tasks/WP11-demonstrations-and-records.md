---
work_package_id: WP11
title: Demonstrations on a released build, the Open Packs release, and Wayfinder records
dependencies:
- WP05
- WP07
- WP08
- WP10
requirement_refs:
- FR-011
- FR-013
- NFR-001
- NFR-003
- SC-001
- SC-002
- SC-003
- SC-004
subtasks: []
phase: S6 - Demonstrations
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:50:00Z'
  actor: claude
  action: Outline generated via /spec-kitty.tasks; subtasks are detailed when its
    gate opens
agent_profile: implementer-ivan
authoritative_surface: kitty-specs/definition-driven-work-package-execution-01MAMCBB/demonstrations/
create_intent: []
execution_mode: planning_artifact
owned_files:
- kitty-specs/definition-driven-work-package-execution-01MAMCBB/demonstrations/**
role: implementer
task_type: implement
---
# Work Package Prompt: WP11 – Demonstrations on a released build, the Open Packs release, and Wayfinder records

**Requirements:** FR-011, FR-013, NFR-001, NFR-003, SC-001, SC-002, SC-003, SC-004. **Depends on:** WP05, WP07, WP08, WP10.

## Objective

Run three journeys on a released build, with no manual event appends, lane translation or bypassed obligations (NFR-001):
- US1: research-inquiry, with its back-edges, authored outcomes, an interruption and a fresh clone;
- US2: software-dev on #502's lifecycle;
- US3: a literary undertaking with no work packages.

Record the evidence here.

Also:
- Track the Open Packs release that carries #502 (FR-011), after S1's Core release.
- Pack-author documentation is in WP05 (`docs/explanation/definition-driven-execution.md`).
- Write the consequential limitations and open decisions in Wayfinder, following its practice.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
