---
work_package_id: WP01
title: The recorded definition carries its work-package lifecycle; the loader accepts and refuses by name
dependencies: []
requirement_refs:
- FR-001
- FR-002
- NFR-002
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: S1 - Definition consumption and legality
assignee: ''
agent: claude
shell_pid: ''
history:
- at: '2026-12-24T17:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: implementer-ivan
authoritative_surface: src/runtime/next/
create_intent:
- src/runtime/next/lifecycle_definition.py
- tests/next/test_lifecycle_definition.py
execution_mode: code_change
owned_files:
- src/runtime/next/mission_definition.py
- src/runtime/next/lifecycle_definition.py
- tests/next/test_mission_definition.py
- tests/next/test_lifecycle_definition.py
role: implementer
task_type: implement
---
# Work Package Prompt: WP01 – The recorded definition carries its work-package lifecycle; the loader accepts and refuses by name

**Requirements:** FR-001, FR-002, NFR-002. **Depends on:** none.

## Objective

A Mission's recorded definition (`kitty-specs/<m>/mission-type/`) becomes self-contained and executable for its work-package lifecycle. The one reader (`load_mission_definition`) accepts:
- `work_package_lifecycle`;
- the steps' `work_package_moves` and `completes_when`;
- guarded Mission-level transitions;
- the lifecycle, guard and asset files the definition names.

It refuses by name what Core cannot execute. A locally supplied definition and a Charter-recorded one are judged the same way.

## Context

- #8524 / #8529 (must be merged first; C-001) records the lifecycle *reference* only and refuses it by name with `MISSION_DEFINITION_UNSUPPORTED_FIELD`. This WP removes that refusal deliberately: name it in the commit and in the docstring that replaces it.
- Charter's contract shapes, authored form (`contracts/packs/schemas/lifecycle.schema.json`, `guard.schema.json`, `mission-type` schema) and served form (`MissionWorkPackageLifecycle`, `MissionLifecycleTransition`, `MissionGuard`, `MissionWorkPackageMove`, `MissionCompletesWhen`) at rc.10. A copy is at `/tmp/claude-0/s/282842812668/scratchpad/charter-rc10/contracts/packs`; otherwise use spec-kitty-charter `service-v0.1.0-rc.10`.
- Authored examples:
  - Open Packs #502: `packs/foundation/missions/software-dev/software-dev.mission-type.yaml` and `packs/foundation/lifecycles/work-package.lifecycle.yaml`;
  - the Crossroads research-inquiry specimen in Wayfinder (`docs/research/operation-crossroads-2026-12/probes/definitions/`).

## Subtasks

- **T001 Record layout.**
  - In the recorded or supplied definition directory, `work_package_lifecycle: {lifecycle: <id>, add_guards?: [...]}` resolves to `lifecycles/<id>.lifecycle.yaml`.
  - Guards resolve to `guards/<id>.guard.yaml`, and assets to `assets/`.
  - A reference to another pack (`<pack>::lifecycle:<id>`) is accepted only if the record holds the resolved copy under the bare id. Write down the rule and refuse anything else by name.
- **T002 Typed model** (`lifecycle_definition.py`): `RecordedLifecycle` with these parts:
  - `id`, `initial` and states, each with `id`, `title`, `terminal` and `outcome?`;
  - expanded edges, `(from, to) -> {event, guards: [{ref, config, blocking}]}`, with `from` lists and `*` expanded as ADR-0050 decision 17 says;
  - guard definitions: `implemented_by` (builtin or asset), `config_schema`, `on_indeterminate` and `limits`;
  - `add_guards` merged onto the edges they target.

  Invariants:
  - every move and every `completes_when` state names an edge or a state;
  - `initial` is a state;
  - a terminal state has no outgoing edge that is not an override.

  Each invariant broken gets a named refusal code.
- **T003 Steps.**
  - `DefinitionStep` gains `work_package_moves` (`(from, to)` pairs), `completes_when` (`frozenset[str] | None`) and guarded transitions (`StepTransition.guards`).
  - #8529's refusal of transition `guard` is lifted. Two transitions on one event are allowed only when guards distinguish them; that ambiguity is now decided at run time (S3), not refused at load.
- **T004 Refusals by name** (NFR-002): each one creates nothing.
  - An `implemented_by: builtin:<id>` outside Charter's closed list (`transition-context-complete`, `dependency-ready`, `implementation-ready`, `review-approved`, `review-ref`, `spec-kitty-pre-review`).
  - An `asset:` guard whose asset file is missing or declares no executable block.
  - States that the pinned Events major cannot record: `LIFECYCLE_STATES_NOT_RECORDABLE`, with the unrecordable names listed. This is the honest limit until S5 (decision D-8). Read the recordable set from `spec_kitty_events` (`diary.Lane`) at run time, never from a copy.
  - Fields the contract does not define.
- **T005 Tests at the public entry**, `load_mission_definition` / `supply_definitions` / `frozen_definition`:
  - the software-dev definition from #502 loads with its lifecycle;
  - research-inquiry loads its structure and is refused `LIFECYCLE_STATES_NOT_RECORDABLE`;
  - each refusal fixture is refused with its code;
  - a definition without a lifecycle still loads and reads as "no work-package lifecycle".

## Docs and release notes

The next Open Packs release (foundation 4.1.0, with #502 and #503) ships without waiting for S1 (Operator decision, 24 Dec 2026). Until S1 is in a Core release, a project that supplies that software-dev definition to Core gets `MISSION_DEFINITION_UNSUPPORTED_FIELD` for `work_package_lifecycle`. S1 must therefore:
- update `docs/guides/how-to/installation/upgrade-to-4-0.md`'s transitional limitations: before this release, supply an Open Packs release earlier than foundation 4.1.0; from this release, the lifecycle is run;
- add a changelog fragment saying which Core release first runs it.

Edits outside `owned_files` here are recorded with a one-line rationale.

## Definition of done

- The by-name refusal of the lifecycle is gone, deliberately.
- Every planted unsupported fixture is refused with its code.
- The tests in `tests/next/` pass.
- No lane constant is introduced in these modules.

## Working rules (all WPs)

- Read the Mission's `spec.md` (constraints C-001 to C-012), `plan.md`, `research.md` (R-4, R-8, R-9 with decisions D-1 to D-13) and `data-model.md` before you start.
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points. Write no coverage-only tests, and assert no private structure.
- Use acceptance-test-first where it gives feedback. Report the real sequence of what you did.
- Run the tests you write or change, your blast radius and `make test-fast`, never the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and counts in the WP history.
- `ruff check`, `ruff format --check` and `mypy` must be clean on the files you touch, with no new suppressions.
- Anything you cannot settle is a question for the orchestrator. The Operator is asked through AskUserQuestion only; never invent an obligation or a workaround.
