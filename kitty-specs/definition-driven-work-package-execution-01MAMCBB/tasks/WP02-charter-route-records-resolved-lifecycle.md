---
work_package_id: WP02
title: The Charter route records the resolved lifecycle, guards and assets into the Mission
dependencies: [WP01]
requirement_refs:
- FR-001
- FR-002
subtasks:
- T006
- T007
- T008
phase: S1 - Definition consumption and legality
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/specify_cli/core/
create_intent: []
execution_mode: code_change
owned_files:
- src/specify_cli/core/charter_provider.py
- tests/core/test_charter_provider.py
- tests/core/test_governed_mission_create.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP02 – The Charter route records the resolved lifecycle, guards and assets into the Mission

**Requirements:** FR-001, FR-002. **Depends on:** WP01.

## Objective

`agent mission create` under a governed project records what Charter's resolved read serves into the WP01 layout, then reads it back through the one reader. Charter's resolved read serves `workPackageLifecycle` (`initial`, states with `outcome`, transitions expanded with their guard entries and `source`), `guards` (`implementedBy`, `configSchema`, `onIndeterminate`, `limits`), and per step `workPackageMoves` and `completesWhen`. Nothing served is silently dropped (#8524).

## Subtasks

- **T006** `charter_provider._write_definition` and `_step`:
  - write `lifecycles/<id>.lifecycle.yaml` in authored form from the served resolved lifecycle (expanded edges are valid authored form);
  - write `guards/<id>.guard.yaml` for every guard named;
  - fetch the asset content each `asset:` guard names through the client (its `_links` read). If the client cannot fetch it, refuse create with a `CHARTER_*` code naming the guard. Never record the guard without its asset;
  - write `work_package_moves` and `completes_when` per step, and guard entries on step transitions.
  - Replace #8529's reference-only `work_package_lifecycle` record.
- **T007** Provenance: `provenance.yaml` records the activation, revision and the lifecycle's pack and ref. The fingerprint covers the new files.
- **T008** Tests (with the client faked at its boundary, as `tests/core/test_charter_provider.py` does):
  - a served software-dev with the foundation lifecycle records and reloads equal to the served definition;
  - a served lifecycle with a guard whose asset can't be fetched is refused by name;
  - a served type without a lifecycle records none.

## Definition of done

- A governed create's recorded definition round-trips through `frozen_definition`, with its lifecycle, guards and moves equal to what was served.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
