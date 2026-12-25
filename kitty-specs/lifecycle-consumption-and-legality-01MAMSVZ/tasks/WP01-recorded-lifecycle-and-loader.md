---
work_package_id: WP01
title: The recorded definition carries its lifecycle and guards; the loader accepts, validates and refuses by name
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-007
- NFR-001
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ
base_commit: 06becfccd4666456624dbf54025f2db889bb6837
created_at: '2026-12-24T20:19:39.375215+00:00'
subtasks:
- WP01-T1
phase: S1
history:
- at: '2026-12-24T20:20:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/runtime/next/
create_intent:
- src/runtime/next/lifecycle_definition.py
- tests/next/test_lifecycle_definition.py
- docs/changelog/unreleased/8538.added.md
execution_mode: code_change
owned_files:
- src/runtime/next/mission_definition.py
- src/runtime/next/lifecycle_definition.py
- src/specify_cli/cli/commands/mission_type.py
- tests/next/test_mission_definition.py
- tests/next/test_lifecycle_definition.py
- tests/next/fixtures/lifecycles/**
- tests/specify_cli/cli/commands/test_mission_type_supply.py
- docs/guides/how-to/installation/upgrade-to-4-0.md
- docs/changelog/unreleased/8538.added.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---
# Work Package Prompt: WP01 – The recorded definition carries its lifecycle and guards; the loader accepts, validates and refuses by name

**Requirements:** FR-001, FR-002, FR-007, NFR-001. **Depends on:** none.

## Objective

`load_mission_definition` reads a definition whose `work_package_lifecycle`, steps' `work_package_moves` and `completes_when`, and guarded step transitions are all executed. It refuses by name, creating nothing, anything this slice can't execute.

## Design (verified on main cf4b560f by the planning survey)

- **Layout.** In the definition or record directory:
  - `lifecycles/<id>.lifecycle.yaml` (authored, `lifecycle.schema.json`);
  - `guards/<id>.guard.yaml`.
  - `<pack>::lifecycle:<id>` and `<pack>::guard:<id>` are accepted only if the bare-id file exists. Two packs giving one bare id is refused.
  - Read every file through `_Reader.file()`. Then `_digest`, `frozen_definition`, `freeze_definition`, `frozen_paths` and `recorded_integrity` cover them unchanged (mission_definition.py :432, :582, :609, :660, :689).
- **New `lifecycle_definition.py`:**
  - `RecordedLifecycle(id, initial, states, edges: Mapping[(from,to), Edge], guards)`, `Edge(event|None, guards: tuple[GuardEntry])`, `GuardEntry(ref, config, blocking=True)`, `GuardDefinition(id, implemented_by, config_schema, on_indeterminate, limits)`.
  - `expand_transitions` handles list `from` and `*` = every non-terminal state other than the target.
  - `merge_add_guards`.
  - Invariants, each with a named code:
    - `initial` is a state;
    - moves and `completes_when` name edges and states;
    - terminal states have no out-edge;
    - `config` validates against `config_schema` (jsonschema; note RE2 vs `re`).
- **Refusal codes:**
  - `LIFECYCLE_NOT_RECORDABLE` (C-005, D8): a state outside `spec_kitty_events.diary.Lane` minus genesis/uninitialized; `initial != planned`; an edge outside `spec_kitty_events.status._ALLOWED_TRANSITIONS`. Read those at run time, never copy them.
  - `GUARD_BUILTIN_UNKNOWN`: outside the six in `guard.schema.json`.
  - `GUARD_ASSET_UNSUPPORTED` (C-006): any `asset:` guard.
  - `LIFECYCLE_REFERENCE_UNRESOLVED`.
  - `MISSION_DEFINITION_UNSUPPORTED_FIELD` stays for keys outside the contract.
- **`mission_definition.py` changes:**
  - `work_package_lifecycle` goes in `DEFINITION_FIELDS` (sub-keys `lifecycle`, `add_guards`); `work_package_moves` and `completes_when` go in `STEP_FIELDS`; `TRANSITION_FIELDS = {to, event, guard}`.
  - `StepTransition.guards`, `DefinitionStep.work_package_moves` / `completes_when`, and `MissionDefinition.lifecycle`.
  - **Delete the refusals at :507 (guard) and :520 (duplicate event) deliberately.** Name #8524 and the removal in the docstring and commit. Still refuse two *unguarded* transitions on one event.
  - Rewrite the module docstring (:20–44).
  - `code_producing()` keeps its API: `lifecycle is not None or legacy_interpretation(self) is not None`. `legacy_interpretation` is WP04's; stub its import contract with WP04, or land the signature here.
- **Pack-root supply (D9):**
  - `mission-type add <pack-root> --mission-type <id>` resolves the type and its referenced lifecycle and guards from the pack's own `missions/`, `lifecycles/` and `guards/`, and records a self-contained copy.
  - The current single-directory supply stays.
  - Today `missions/software-dev/` from Open Packs #502 can't be added, because the lifecycle lives in the pack root.
- **Docs (FR-007):** `upgrade-to-4-0.md`, the transitional limitations near :160. Add a changelog fragment.

## Tests

**Fixtures** (`tests/next/fixtures/lifecycles/`, not `tests/_support`):
- the #502 bundle (copy it from open-packs main f7b5899 / d9302ce);
- research-inquiry, expected `LIFECYCLE_NOT_RECORDABLE`;
- one fixture per refusal;
- a step-renamed software-dev copy.

**Test changes:**
- Re-pin `tests/next/test_mission_definition.py:301`: drop `work_package_lifecycle` from the refusal parametrisation, and replace the guard and duplicate-event refusals.
- `test_mission_type_supply.py:211` stays.
- Add the pack-root supply test.

## Working rules

- First read the Mission's `spec.md` (C-001 to C-007), `plan.md` (decisions D1–D9) and the umbrella `kitty-specs/definition-driven-work-package-execution-01MAMCBB/` (`data-model.md`; `research.md` R-3/R-4/R-9).
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Don't write coverage-only tests or assert private structure. Use acceptance-test-first where it gives feedback, and report the real sequence.
- **Tests to run:** the tests you write or change, your blast radius, `make test-fast`, and the specific architectural gate files you touch. Never a whole-suite run. If you touch `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml`, tell the orchestrator so a full run is dispatched (C-003). Record commands and counts with `spec-kitty agent tasks add-history <WP> --note`.
- **Lint and typing:** `ruff check`, `ruff format --check` and `mypy` clean on touched files, with no new suppressions.
- **Escalation:** take anything you can't settle to the orchestrator. Operator decisions go through AskUserQuestion only. Never invent an obligation or a workaround.
