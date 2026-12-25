---
work_package_id: WP02
title: The Charter route writes the served lifecycle and guards into the record
dependencies:
- WP01
requirement_refs:
- FR-001
- FR-002
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ
base_commit: d89cd8c48bce57b4300fb865a38d71739f031a3a
created_at: '2026-12-24T21:56:09.258474+00:00'
subtasks:
- WP02-T1
phase: S1
history:
- at: '2026-12-24T20:20:00Z'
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
tags: []
task_type: implement
tracker_refs: []
---
# Work Package Prompt: WP02 – The Charter route writes the served lifecycle and guards into the record

**Requirements:** FR-001, FR-002. **Depends on:** WP01.

## Objective

A governed `agent mission create` records Charter rc.10's resolved lifecycle and guards as authored files, in the WP01 layout. The one reader then judges them exactly as it judges a supplied definition.

## Design

**Client attribute names**, verified in `.venv`:
- `MissionType.work_package_lifecycle`: `.ref .pack .id .title .description .initial .states .transitions`;
- states: `.id .title .description .terminal .outcome`;
- transitions: `.var_from .to .event .guards`;
- `MissionGuardEntry`: `.guard .pack .config` (JSON text) `.blocking .source`;
- `MissionType.guards`: `.id .pack .implemented_by .config_schema` (JSON text) `.limits .on_indeterminate .links`;
- `MissionStepTransition.to .event .guards .implicit`.

**`_write_definition` (:364):**
- Replace :413–414. Write `lifecycles/<id>.lifecycle.yaml` from the served expanded transitions: parse the `config` JSON; drop `event` when it is `next`.
- Write `guards/<id>.guard.yaml` per served guard.
- Record `work_package_lifecycle: {lifecycle: <id>}` and no `add_guards`, because the served edges already carry the merged entries.
- `_Files.add` already refuses collisions.
- An `asset:` guard is refused by the reader (C-006). Do not fetch its asset in S1.

**`_transition` (:586):** write the authored `guard: [{ref, config, blocking}]`, not `{guard, pack}`.

**`_step` (:568–571):** already writes moves and `completes_when`. Verify it.

**Provenance** (`mission_creation.py:286`, an out-of-map edit, so give the one-line rationale): add `lifecycle_pack`.

## Tests

- Re-pin `tests/core/test_charter_provider.py:505–536` to round-trip acceptance. A served software-dev with the foundation lifecycle records and reloads equal to what was served. Keep the research-inquiry row, now expecting `LIFECYCLE_NOT_RECORDABLE`.
- Re-pin `tests/core/test_governed_mission_create.py:100–108` to `LIFECYCLE_NOT_RECORDABLE` and keep "nothing created".

## Working rules

- First read the Mission's `spec.md` (C-001 to C-007), `plan.md` (decisions D1–D9) and the umbrella `kitty-specs/definition-driven-work-package-execution-01MAMCBB/` (`data-model.md`; `research.md` R-3/R-4/R-9).
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Don't write coverage-only tests or assert private structure. Use acceptance-test-first where it gives feedback, and report the real sequence.
- **Tests to run:** the tests you write or change, your blast radius, `make test-fast`, and the specific architectural gate files you touch. Never a whole-suite run. If you touch `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml`, tell the orchestrator so a full run is dispatched (C-003). Record commands and counts with `spec-kitty agent tasks add-history <WP> --note`.
- **Lint and typing:** `ruff check`, `ruff format --check` and `mypy` clean on touched files, with no new suppressions.
- **Escalation:** take anything you can't settle to the orchestrator. Operator decisions go through AskUserQuestion only. Never invent an obligation or a workaround.
