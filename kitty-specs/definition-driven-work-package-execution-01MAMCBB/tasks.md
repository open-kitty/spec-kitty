# Tasks: Definition-driven work-package execution

These are the work packages for slice **S1, definition consumption and legality** (plan.md, research R-9 decision D-8). The later slices get their work packages when their dependencies are met:
- S3 (steps by definition) once S1 is reviewed;
- S2b and S4 (operational facts, consolidation, acceptance, migration) once Events 13's `operational_fact` family is released;
- S5 (open state names, the write transport) once that release ships with its service release;
- S6 (demonstrations).

## WP01: The recorded definition carries its work-package lifecycle; the loader accepts and refuses by name
- [ ] T001 Record layout for the lifecycle, guards and assets in the definition directory
- [ ] T002 Typed `RecordedLifecycle` model and its invariants
- [ ] T003 Steps: `work_package_moves`, `completes_when`, guarded transitions
- [ ] T004 Refusals by name, including `LIFECYCLE_STATES_NOT_RECORDABLE`
- [ ] T005 Tests at the loader's public entry

Dependencies: none (lands after #8529, C-001).

## WP02: The Charter route records the resolved lifecycle, guards and assets into the Mission
- [ ] T006 `charter_provider` writes the resolved lifecycle, guards, assets, moves and completion
- [ ] T007 Provenance and fingerprint cover them
- [ ] T008 Round-trip and refusal tests

Dependencies: WP01.

## WP03: Core evaluates the guards a definition names: the six builtins and guard/1 assets [P with WP02]
- [ ] T009 The guard context
- [ ] T010 The six builtins, free of lane names (`dependency-ready` keeps its S1 interim)
- [ ] T011 The guard/1 asset runner: trust, timeout, fail closed
- [ ] T012 Tests

Dependencies: WP01.

## WP04: Moves are the recorded lifecycle's edges whose guards pass; WPs start in the authored initial state
- [ ] T013 `validate_transition` decides from the recorded lifecycle
- [ ] T014 Seeding into the authored initial state
- [ ] T015 The fixed table is retired for lifecycle Missions; the legacy interpretation is confined (Q-L open)
- [ ] T016 Acceptance tests at `move-task`

Dependencies: WP01, WP03.

## Later slices: outlined, and detailed when each gate opens

## WP05: S3: steps by definition
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP04.

## WP06: S2b: operational facts through Events' `operational_fact` family (gated on the Events 13.0.0 release and its service release)
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP04.

## WP07: S4: consolidation from facts
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP06.

## WP08: S4: fulfilment and acceptance, the non-WP route, Departure path triage
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP05, WP06.

## WP09: S4: Missions recorded before this change (gated on the Q-L ruling)
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP07.

## WP10: S5: authored state names and the write transport (gated on the Events release and the Operator's bump)
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP06.

## WP11: S6: demonstrations, the Open Packs release, docs and Wayfinder records
- [ ] Detail its subtasks when its gate opens (see its prompt file)

Dependencies: WP05, WP07, WP08, WP10.

