# Mission Specification: Lifecycle consumption and legality

**Mission Branch**: `kitty/mission-lifecycle-consumption-and-legality-01MAMSVZ`
**Created**: 2026-12-24
**Status**: Draft
**Input**: Slice S1 of the umbrella Mission `definition-driven-work-package-execution-01MAMCBB` (merged as #8539, tracking issue #8538). Its briefs are `slices/WP01`–`WP05`. The amendments recorded on #8538 (comment of 24 Dec 2026) apply. The umbrella's spec, plan, research (R-1 to R-9) and data model are this Mission's design input and aren't restated here.

**Why S1 also takes S3's steps.** #8529 records the lifecycle reference and refuses guarded step transitions. If S1 accepted `work_package_moves` and `completes_when` while Core still chose steps by the ids `implement` and `review`, Core would carry declarations it doesn't act on. That is the silent discarding the umbrella forbids (`definition-driven-work-package-execution-01MAMCBB#FR-002`). So this slice consumes the lifecycle *and* executes it, at both the Work Package level and the step level. It is one coherent landing.

## Intent Summary

- **Primary actor:** someone running software-dev, or any Mission Type whose definition authors a work-package lifecycle with states Events 12 can record (the nine incumbent names). The definition comes from Charter rc.10 or is supplied explicitly.
- **Outcome:**
  - Core records the definition's lifecycle, guards and assets in the Mission.
  - Core decides each Work Package move from that recorded lifecycle and its guards.
  - Core chooses steps by their declared moves, completion conditions and guarded transitions. No step id selects behaviour.
  - Core refuses by name anything it cannot execute.
- **Boundary:** no operational facts (S2b), no consolidation or acceptance changes (S4), no authored state names outside the nine (S5).

## User Scenarios & Testing *(mandatory)*

### User Story 1: software-dev runs from its authored lifecycle (Priority: P1)

A developer supplies the Open Packs software-dev definition from foundation 4.1.0 (#502/#503), or a governed project obtains it from Charter. Implement, review, rework and approval behave as today. Every move is checked against the recorded lifecycle's edges and builtin guards. The implement step is left once its `completes_when` holds; review likewise.

**Independent Test**: the software-dev journeys `move-task` and `next` (single_branch, lanes_with_coord) pass from the recorded definition. Then the same journeys are run with one edge removed from the definition, and that move is refused. This positive control proves the lifecycle is actually read.

**Acceptance Scenarios**:
1. **Given** software-dev with the foundation lifecycle, **When** a WP goes planned→claimed→in_progress→for_review→in_review→approved, **Then** each move is legal by the recorded edge and its guards pass.
2. **Given** a definition without the edge in_review→planned, **When** that move is attempted, **Then** it is refused by name and nothing is written.
3. **Given** a WP whose dependency is not ready, **When** it is claimed, **Then** `dependency-ready` fails and the move is refused.
4. **Given** WPs still in progress, **When** `next` is asked to leave implement, **Then** the step is not left, because its `completes_when` does not hold.

### User Story 2: a definition with differently named steps runs (Priority: P1)

An author renames the steps (for example `build` and `inspect`) and declares the same moves. Core runs them as it runs software-dev: no behaviour is tied to the ids `implement` or `review`.

**Independent Test**: the renamed definition runs end to end through `next` and `move-task`.

### User Story 3: what Core cannot run is refused by name (Priority: P2)

Each of these is refused at create, naming the code and the field, edge or guard concerned, with nothing created:
- a lifecycle with states Events 12 cannot record (e.g. research-inquiry): `LIFECYCLE_STATES_NOT_RECORDABLE`;
- an unknown builtin guard;
- an `asset:` guard from an untrusted pack.

### User Story 4: existing Missions keep running (Priority: P1)

A Mission created before this change, recorded without a lifecycle, runs exactly as today. Until S4's migration (C-013) writes the foundation lifecycle into such Missions, they use one confined interpretation function, which S4 deletes.

### Edge Cases

- A guard returns indeterminate: it counts as its authored `on_indeterminate`, and as a refusal when none is authored.
- An `asset:` guard times out, exits with a code other than 0, 1 or 2, or prints a malformed verdict: indeterminate.
- Two step transitions on one event: the one whose guards pass is taken. If more than one passes, or none does, the step is not left, and the refusal names why.
- A step declares moves but no `completes_when`: Core adds no completion rule of its own.
- `next` reported or replayed: it is the transition on no event (#8529).

## Requirements *(mandatory)*

### Functional Requirements

| ID | Requirement | Umbrella | Status | Delivery | No-op passable? |
|----|-------------|----------|--------|----------|-----------------|
| FR-001 | The recorded definition is self-contained. The lifecycle (initial state, states, expanded edges with guards), the guard definitions and the assets are recorded in `kitty-specs/<m>/mission-type/`, from Charter's resolved read or from a standalone supply. One reader loads both. #8529's reference-only record is replaced. | definition-driven-work-package-execution-01MAMCBB#FR-001 | Proposed | [build] | no |
| FR-002 | Anything Core cannot execute is refused at create, by name, with nothing created: `LIFECYCLE_NOT_RECORDABLE` (states and initial state), unknown builtins, `asset:` guards (C-006), fields outside the contract. A lifecycle edge Events 12 cannot record unforced is refused at the move instead, by name, with nothing written (Operator ruling, 25 Dec 2026). | definition-driven-work-package-execution-01MAMCBB#FR-002 | Proposed | [build] | no |
| FR-003 | A WP starts in the authored `initial` state. A move is legal only along a recorded edge whose blocking guards pass. `force` behaves as today. For Missions with a recorded lifecycle, no fixed edge table is consulted. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-004 | Core evaluates the six contract builtins, on WP edges and on step transitions. Guards record nothing and read no role (C-007). | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-005 | Steps are selected by the definition: a WP's activity is the step whose declared moves include an eligible edge from its standing; a step is left only when its `completes_when` and its transitions' guards pass; a guarded transition is chosen by its guards. No source file selects behaviour by a step id. | definition-driven-work-package-execution-01MAMCBB#FR-005 | Proposed | [build] | no |
| FR-006 | The step transition taken (from step, to step, event) is recorded in #8497's `mission-events.jsonl` using Events' existing `mission_next` shapes. No new shapes. Guard outcomes of step transitions are recorded once Events provides a carrier (spec-kitty-events #393, with #390). Operator decision, 24 Dec 2026. | definition-driven-work-package-execution-01MAMCBB#FR-006 | Proposed | [build] | no |
| FR-007 | The upgrade guide states the transitional limit: Core before this release refuses Open Packs foundation 4.1.0's software-dev. A changelog fragment names the first Core release that runs it. | definition-driven-work-package-execution-01MAMCBB#FR-013 | Proposed | [build] | no |

### Non-Functional Requirements

| ID | Requirement | Umbrella | Status |
|----|-------------|----------|--------|
| NFR-001 | Every refusal names its code and the field, edge or guard concerned. 100% of planted unsupported fixtures are refused with nothing written. | definition-driven-work-package-execution-01MAMCBB#NFR-002 | Proposed |
| NFR-002 | Missions created before this change run unchanged. | definition-driven-work-package-execution-01MAMCBB#NFR-004 | Proposed |

### Constraints

| ID | Constraint | Status |
|----|------------|--------|
| C-001 | All of the umbrella's constraints C-001 to C-014 apply, along with the amendments on #8538. | Fixed |
| C-002 | Events stays at 12. Only the nine incumbent state names are recordable in this slice. | Fixed |
| C-003 | Touching `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml` requires a full run dispatched by hand (#8204). | Fixed |
| C-004 | Operator, 24 Dec 2026: the authored meaning wins. Core follows the definition's `completes_when` as written: with #502, implement can be left while WPs are in_review, and review counts any cancel. The differences from today go in the release notes. | Fixed |
| C-005 | What Events 12 cannot record is refused as `LIFECYCLE_NOT_RECORDABLE` until S5. At supply: states outside the nine and an `initial` other than `planned`. At the move: an unforced edge Events 12's public `validate_transition` refuses, checked by `move-task` before anything is written. *Amended 25 Dec 2026 (Operator ruling): Core reads no private Events name, so the edge check moved from supply to the move.* | Fixed |
| C-006 | `asset:` guards are refused by name in S1. No S1-recordable definition needs one: the Crossroads guards belong to research-inquiry, which S5 unlocks. Asset execution under guard/1 (umbrella C-007), with its trust policy, lands with S5. | Fixed |
| C-007 | `review-approved` keeps today's predicate at the move: a recorded approval verdict. Review independence stays enforced at consolidation (#6715) until S4 re-homes it as a fact. US1 is "behave as today". | Fixed |

## Success Criteria *(mandatory)*

| ID | Criterion | Delivery | No-op passable? |
|----|-----------|----------|-----------------|
| SC-001 | Software-dev from foundation 4.1.0 runs implement→review→approve with every move decided from the recorded lifecycle. Removing an edge from the definition refuses that move. | [build] | no |
| SC-002 | A step-renamed definition runs end to end. | [build] | no |
| SC-003 | Existing Missions' journeys pass unchanged. | [ratchet] | yes (paired with SC-001's positive control) |

## Assumptions

- Charter contract rc.10 and openkitty-charter-client 0.2.0rc10 (already pinned) serve the resolved lifecycle, guards and asset links.
- The key names of guard/1's stdin are unpublished, a gap with the Lab. Core uses the names the Crossroads specimen assets read, and documents them.
