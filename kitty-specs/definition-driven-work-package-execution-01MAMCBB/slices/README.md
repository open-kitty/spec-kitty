# Slice briefs: Definition-driven work-package execution

**This Mission is the umbrella** (Operator ruling Q-P, 24 Dec 2026: "Umbrella + slices"). It carries the spec, plan and research, and lands them on main as a planning PR. It has no work packages of its own. Each slice runs as its own small Mission:
- it cites this Mission's requirements as `definition-driven-work-package-execution-01MAMCBB#FR-001` and so on;
- it has its own review, consolidation and PR.

The `WP*` files here are **briefs** for those slice Missions, not this Mission's work packages. A slice Mission's tasks step turns them into its own work packages.

| Slice Mission | Briefs | Gate |
|---|---|---|
| S1: definition consumption and legality | WP01–WP04 | #8529 merged |
| S3: steps by definition | WP05 | S1 landed |
| S2b: operational facts | WP06 | spec-kitty-events 13.0.0 and its service release, and the Operator's bump |
| S4: consolidation, acceptance, legacy Missions | WP07–WP09 | S2b |
| S5: authored states and the write transport | WP10 | S2b |
| S6: demonstrations and records | WP11 | S1–S5 |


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

