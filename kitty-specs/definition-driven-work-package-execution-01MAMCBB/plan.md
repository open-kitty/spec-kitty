# Implementation Plan: Definition-driven work-package execution

**Branch**: `kitty/mission-definition-driven-work-package-execution-01MAMCBB` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)
**Input**: the Mission specification, [research.md](./research.md), and the Operator's planning answers of 24 Dec 2026:
- Q1 "the mover declares";
- Q2 "record, don't move", refined by ruling C-008;
- Q3 "derive once";
- rulings C-008 and C-009.

## Summary

Core stops carrying a work-package lifecycle of its own. It runs the one the Mission's recorded definition declares, wherever that definition came from (Charter rc.10's resolved read, or a standalone supply):
- states, initial state, edges and guards;
- step moves and completion conditions;
- guarded Mission-level transitions.

Consolidation and acceptance keep their integrity guarantees by reading operational facts, not lane or step names. Those facts are:
- the admit/exclude decision the mover declares (Q1);
- the contribution boundary the mover declares (Q1);
- the landing fact (C-008).

They are recorded through the existing Events service and its client wherever the contract allows (C-009). Each genuine deficiency goes to the Events owner. History is interpreted once (Q3). It is delivered as mainline slices.

## Technical Context

**Language/Version**: Python 3.11+ (Core); the released spec-kitty-events services (Java) are consumed, not changed here.
**Primary Dependencies**:
- spec-kitty-events 12.x, then 13.0.0 once released (#377);
- openkitty-charter-client 0.2.0rc10;
- Open Packs (foundation `work-package` lifecycle; software-dev referencing it, G-A).

**Storage**: the recorded definition (`kitty-specs/<m>/mission-type/`), `status.events.jsonl`, and the progression record (#8497). The Events service is consumed where the experiment shows it works (R-8).
**Testing**:
- ATDD on the public entry points (`agent mission create`, `move-task`, `next`, `consolidate`, `accept`);
- the Departure journeys on a released build;
- targeted module suites, and the specific architectural gate files each slice touches (`NO_FULL_HEAVY_SUITES_IN_MISSION`).

**Target Platform**: the Core CLI on Linux, macOS and Windows.
**Project Type**: single.
**Performance Goals**: no regression in `move-task` or `next` latency beyond one recorded-definition read per operation (cached per process).
**Constraints**: spec C-001 to C-009.
**Scale/Scope**:
- ~600 lane-name references in 66 source files;
- step-id selection in ~10 files;
- consolidation's bound, window, evidence and attribution modules.

## Charter Check

| Charter rule | How the plan meets it |
|---|---|
| Single canonical authority | The recorded definition becomes the one lifecycle authority. `status/transitions.py`'s matrix, `status_lanes.py` and the step-id tests are removed, not kept beside it. Events records; Core decides; Charter supplies. |
| Architectural alignment | Charter is consumed through the provider seam. Events is consumed through `specify_cli/services` and `write_service_protocol`. No Charter field is added (C-003, C-004). |
| ATDD-first | Each slice opens with its acceptance test at the public entry point, red against main where that gives feedback. |
| Campsite cleaning | `runtime_bridge*`, `approved_bound.py` and `wp_window_selector.py` get tidy-first extraction ahead of their functional change, where the slice touches them. |
| Gate discipline (SO #5) | Gates that only preserve incumbent representations are retired (FR-012). Each surviving gate names its guarantee. |
| NO_FULL_HEAVY_SUITES_IN_MISSION | Targeted runs only; CI owns the full sweep. |
| Purpose before proxy | Guarantees are kept and mechanisms are not. A deficiency goes back as a question. |
| Operator merges | Draft PRs through the Core lander. |

The plan passes the check. An advisory adversarial squad runs before `tasks`; see "Planning review".

## Project Structure

### Documentation (this mission)

```
kitty-specs/definition-driven-work-package-execution-01MAMCBB/
├── spec.md, plan.md, research.md
├── data-model.md        # recorded lifecycle, WP standing, decision and contribution facts, landing fact
├── contracts/           # definition-reference row shape (agreed with #377); refusal codes
├── quickstart.md        # running the three journeys
└── tasks/
```

### Source code touched (repository root)

```
src/runtime/next/mission_definition.py         # loader: accept and record the lifecycle (S1)
src/specify_cli/core/charter_provider.py       # write the resolved lifecycle into the record (S1, with #8529)
src/specify_cli/status/transitions.py, status_lanes.py   # replaced by recorded-lifecycle legality (S2)
src/specify_cli/status/transition_pipeline.py  # mover's decision and contribution declarations; guard outcomes (S2/S4)
src/specify_cli/status/guards/ (new)           # builtin guard implementations, pure over the execution context (S2)
src/runtime/next/runtime_bridge*.py, decision.py, prompt_builder.py, mission_runtime/resolution.py,
  agent/workflow_cores.py, kernel/mission_runtime_shape.py   # declared moves and completes_when replace step ids (S3)
src/specify_cli/consolidation/approved_bound.py, write_branch_bound.py, wp_evidence.py, wp_attribution.py,
  reconciliation_*.py, done_bookkeeping.py, undertaking_landing.py   # facts, not names; landing fact (S4)
src/specify_cli/acceptance/                    # terminal progression, outcome, fulfilment, acceptance (S4)
src/specify_cli/services/, status/write_service_protocol.py   # Events service consumption where R-8 shows support (S5)
src/specify_cli/upgrade/migrations/            # derive-once migration of in-flight Missions (S4/S5)
```

## Slices (mainline PRs; each one is independently useful)

Per Operator ruling Q-P ("Umbrella + slices", 24 Dec 2026), this Mission is the umbrella. Each slice is its own Mission, citing these requirements, with its own review, consolidation and PR. The briefs are in [slices/](./slices/README.md).


| Slice | Delivers | Depends on | Requirements |
|---|---|---|---|
| S0 | Open Packs: software-dev references the foundation `work-package` lifecycle and declares moves and `completes_when` (through the Open Packs lander), then an Open Packs release | none | FR-011 |
| S1 | Definition consumption: the loader accepts and records the lifecycle, moves, `completes_when`, outcome and guarded step transitions; it refuses by name what Core can't execute; it removes #8524's refusal deliberately | #8529 | FR-001, FR-002 |
| S2 | Legality from the record: WPs start in the authored initial state; moves follow authored edges whose builtin guards pass; guard outcomes are recorded as provenance; the fixed matrix is retired; the mover's admit/exclude and new-contribution declarations are recorded | S0 released, S1 | FR-003, FR-004, FR-012 |
| S3 | Steps by definition: declared moves and `completes_when` replace the `implement`/`review` step ids; guarded Mission-level transitions are evaluated; the transition taken is recorded (#8497); the early commit check for lanes Missions (#8537's open item) | S1, S2 | FR-005, FR-006 |
| S4 | Consolidation and acceptance from facts: the bound reads the newest in-force admit; windows read contributions; landing is a recorded fact with declared-transition execution (C-008); acceptance separates progression, outcome, fulfilment and acceptance; the non-WP route comes from the definition; the derive-once migration (Q3) | S2, S3 | FR-007, FR-008, FR-009, NFR-004 |
| S5 | Authored state names in the record (Events 13), consumption of the Events service per R-8, and fresh-clone reconstruction | #377 released, Operator's bump; R-8 | FR-010 |
| S6 | Demonstrations on a released build (US1 to US3); Departure triage (FR-013); Wayfinder records of limitations | S1–S5 | NFR-001, FR-013 |

Where the facts in S2 and S4 are recorded depends on R-8. A fact the Events contract supports is written through it. A fact it doesn't support is returned to the Events owner as a deficiency. No Core-owned stand-in is built for it, unless the Operator disposes otherwise.

## Decisions taken in planning

- **Mover declares (Q1).** `move-task` and the step commands take an explicit admit, exclude or new-contribution declaration. The default is continuation with no decision. Nothing is inferred from state names or guards.
- **Landing (Q2, C-008, C-010).**
  - Consolidation records the landing fact: the content incorporated and the target SHA.
  - The landing is to become the action (`land`) of the authored `approved -> done` transition, performed under its guards. If the guards refuse, the landing still stands and the refusal is recorded beside it.
  - Charter rc.10 has no transition actions. The gap has gone to the Lab. Until then:
    - consolidation advances no WP;
    - software-dev WPs show `approved` after landing (noted in #502 and in the release notes);
    - the `land` action follows in an Open Packs PR once Charter supports it.
- **Derive once (Q3).** One recorded `migration:` actor derives decisions and contributions for in-flight Missions from their lane events. The derivation is an interpretation of history: no history is rewritten. After it runs, the lane-name readers are removed.
- **The non-owned `next` lifecycle records (dispatcher's open item).** They are committed with the Mission, because history must travel with the project (fresh-clone reconstruction, SC-004). They are decided in S3.

**Planning review folded:** research R-9, decisions D-1 to D-13. They re-cut the slices (D-8): S1 = consumption + legality; recording the facts, S4 and the migration are gated on Events 13's `operational_fact` family.

## Implementation Concern Map

### IC-01 Recorded lifecycle
One typed model of the recorded lifecycle, built by the loader. Every reader of legality, completion and terminality takes this model. None reads lane constants.

### IC-02 Guard evaluation
Builtins are pure over an execution context: WP facts, git, the dependency standing and `config`. A guard gives pass, fail or indeterminate, and `onIndeterminate` decides how an indeterminate result counts. Unknown guards and `asset:` guards are refused at load.

### IC-03 Operational facts
The mover's decision and contribution declarations, guard outcomes, step transitions taken, and the landing. They are recorded through Events where the contract supports them (R-8) and are never inferred from names.

### IC-04 Consolidation integrity
The approval bound, windows, evidence and attribution are re-expressed over IC-03. The refusal codes are kept where their guarantee is kept; renamed codes are listed in the release notes.

### IC-05 Acceptance
Fulfilment is declared requirements plus `completes_when` plus terminal states and outcomes. Acceptance is the authorised decision. The four are reported separately.

### IC-06 Migration
The derive-once migration over in-flight Missions, recorded in the migration ledger and idempotent.

## Planning review

An advisory adversarial squad, before `tasks`, with profile-loaded lenses:
- an architect lens: boundaries and ADR-0008 alignment;
- a consolidation-integrity lens, opposed: can S4 let unreviewed content land?
- a pack-author lens: can an unfamiliar lifecycle be expressed and run?

Findings are verified first-hand before they're folded in.

## Complexity Tracking

| Risk | Mitigation |
|---|---|
| A cross-cutting rewrite (66 files) | Slices land behind no flag. S2 retires the matrix only after S0 is released, so software-dev keeps running from its authored lifecycle |
| Consolidation regressions | S4 opens with the existing refusal corpus as a ratchet (SC-003), re-expressed over facts |
| Events service gaps (R-8) | Each gap is returned for disposition; nothing is built around it |
