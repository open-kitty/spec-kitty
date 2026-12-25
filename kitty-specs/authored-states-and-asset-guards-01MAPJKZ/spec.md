# Mission Specification: Authored states and asset guards (S1b)

**Mission Branch**: `kitty/mission-authored-states-and-asset-guards-01MAPJKZ` (lands on `feat/authored-states-and-asset-guards`, then a PR to `main`)
**Created**: 2026-12-25
**Status**: Draft
**Input**: Slice S1b of umbrella #8538 (`definition-driven-work-package-execution-01MAMCBB`), brought forward ahead of S4 by Operator ruling (25 Dec 2026). The Intent Summary was confirmed in the specify interview (Decision Moments 01MAPJMJK5NS7RS24Q4AFQV555 and 01MAPM324MFSQ9C9F37ND00PWE).

## Purpose

S1 lets Core execute a work-package lifecycle it did not know in advance, provided the lifecycle uses the nine state names Events 12 can record and only built-in guards. The Operator's central requirement is that Core run an *unfamiliar* undertaking. The specimen is the research-inquiry Mission Type, now in Open Packs (`packs/analysis-research`, c17bec1). Today it is refused at supply, because its five states cannot be recorded. Behind that it uses pack-supplied guards, which S1 refuses.

S1b removes both stops:
- Core records Work Packages under the state names the Mission Type authors, through Events 13.
- Core runs a pack's guard code when the project trusted that pack at supply.

S1b also states plainly what Core accepts but does not yet act on. Events 13 is becoming a simple ledger, so S1b takes into Core the rules Events no longer holds.

S1b also removes the S1 residues the Operator-endorsed direction of 25 Dec 2026 names (§3.1 to §3.3), because the research-inquiry run on the release candidate after S1b depends on them:
- Core performs any authored step generically, instead of classifying steps as `implement` or `review`.
- A definition without a work-package lifecycle has none; Core's built-in incumbent lifecycle is deleted.
- The work-package board does not decide the Mission's own position.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - An unfamiliar lifecycle runs past supply (Priority: P1)

A project supplies research-inquiry from its Open Packs pack root and creates a Mission. The lifecycle's states are `proposed`, `investigating`, `challenged`, `accepted` and `rejected`.

**Why this priority**: this is the Operator's central requirement. Without it, Core runs only lifecycles shaped like the one it already knew.

**Independent Test**: supply the specimen, create a Mission with one Work Package, and move it `proposed -> investigating` through `move-task`. Read the state back from the status surface, with no guards involved.

**Acceptance Scenarios**:

1. **Given** research-inquiry supplied from its pack root, **When** a Mission is created, **Then** supply and create succeed, and the Work Package starts in `proposed`.
2. **Given** that Mission, **When** the Work Package is moved along an authored edge, **Then** the move is recorded under the authored state names, with the lifecycle's `definition`, and the status surface shows the new state.
3. **Given** that Mission, **When** a move is attempted along an edge the lifecycle does not declare, **Then** it is refused by name and nothing is written.

---

### User Story 2 - Trusted pack guards run, untrusted ones are refused (Priority: P1)

The research-inquiry edge `investigating -> challenged` is guarded by `evidence-cited`, which is pack code (`asset:`). The project trusted the pack when it supplied it.

**Why this priority**: research-inquiry cannot reach a challenge without it.

**Independent Test**: supply the pack with `--trust-assets`, then move a Work Package to `challenged` with and without cited evidence. Supply it without `--trust-assets` and attempt the same move.

**Acceptance Scenarios**:

1. **Given** a pack supplied with `--trust-assets`, **When** a guarded move is attempted, **Then** the guard code runs under guard/1, and its verdict decides the move.
2. **Given** a pack supplied without trust, **When** a move reaches an asset guard, **Then** the move is refused by name, the guard code does not run, and nothing is written.
3. **Given** a guard that exceeds its `limits.timeout_seconds`, crashes or answers malformed output, **When** it is evaluated, **Then** the move is refused (fails closed), naming the guard and the cause.
4. **Given** a Charter-established activation, **When** it serves a pack with asset guards, **Then** those guards run without `--trust-assets`, because the activation is the trust.

---

### User Story 3 - Existing Missions are closed and kept (Priority: P2)

A repository has Missions whose status logs were written under Events 12.

**Why this priority**: Events 13 refuses such logs. Core must say so plainly and never rewrite history.

**Independent Test**: on a Core built against Events 13, run any status-reading or status-writing command against a Mission whose log holds an Events 12 row.

**Acceptance Scenarios**:

1. **Given** a Mission with Events 12 rows, **When** any command reads or writes its status, **Then** it is refused by name: "finish or close this Mission on a 12.x release". The log is unchanged.
2. **Given** a new Mission created on this Core, **When** its status is written, **Then** every row carries `definition`.

---

### User Story 4 - What Core does not act on is said, not silent (Priority: P3)

A definition declares things Core records but does not yet act on.

**Independent Test**: supply research-inquiry and read the supply output, then perform an auto-forced rollback with `move-task`.

**Acceptance Scenarios**:

1. **Given** a definition with WP-edge events, terminal `outcome`s or a guard's `limits.network`, **When** it is supplied, **Then** a notice names each as "recorded, not executed" and says why.
2. **Given** a rollback that `move-task` forces itself on a guarded edge, **When** it runs, **Then** its output names the guards it did not evaluate.

### Edge Cases

- **A Mission Type with WP-moving steps but no `work_package_lifecycle`.** Supply and create refuse it by name as an insufficient definition, saying what to author. Core supplies no lifecycle of its own (Operator ruling, 25 Dec 2026).
- **A Mission Type with no WP steps** (the literary case). It is a legitimate undertaking without Work Packages. It records no lifecycle and writes no WP rows, and its Mission progresses through its own authored steps. A Work Package move attempted in it is refused by name.
- **Cancelling a Work Package whose lifecycle authors no cancel edge.** An authorised operator may still cancel it (direction §2). History is kept, and cancelling neither undoes work nor claims fulfilment.
- **A guard's parameters.** A guard whose guidance names a parameter that Core cannot fill from the execution context gets it absent. The guard decides what an absent parameter means. The specimen's `details.inquiry_workspace` is filled from the Mission's workspace.
- **A mixed log.** A log with both Events 12 and Events 13 rows is refused like an Events 12 log.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Requirement | Umbrella | Status | Delivery | No-op passable? |
|----|-------------|----------|--------|----------|-----------------|
| FR-001 | Work-package status rows carry the lifecycle's `definition` (lifecycle id, definition reference, revision) and the authored state names, written in Events 13's shape (`lane.transitioned.v2`). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-002 | S1's Events 12 limits are lifted. A lifecycle whose states or initial state lie outside the nine incumbent names is supplied and run. `move-task`'s Events 12 edge check is removed; legality comes only from the recorded lifecycle and Core's integrity checks. | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-003 | Core imports no Events state vocabulary or transition rule: no `Lane`, `validate_transition` or `_ALLOWED_TRANSITIONS`. Core keeps no work-package lifecycle of its own (see FR-005). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-004 | A Mission whose status log holds any row without `definition` is refused by every status read and write, by name, with the route "finish or close this Mission on a 12.x release". No row is rewritten. | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-005 | Absence means none (direction §3.2; Operator ruling, 25 Dec 2026). A definition without a `work_package_lifecycle` has no Work Packages. If its steps declare Work Package moves, supply and create refuse it by name as insufficient. Core keeps four cases distinct, each named: a Mission without Work Packages (legitimate); an insufficient definition; an unavailable required input (for example, an unreadable record or provider); and unsupported authored semantics. Core's built-in incumbent lifecycle, `legacy_interpretation`, `legacy_step_work` and every behaviour chosen by the step ids `implement` and `review` are deleted. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-006 | `asset:` guards run under guard/1 when their pack is trusted. The input is the guard's definition, its authored config and generic named parameters filled from the execution context under the names the guard's guidance declares, with no fixed WP-id or repository-root key. `limits.timeout_seconds` is enforced. A timeout, crash, non-zero exit without a verdict, or malformed output refuses the move, naming the guard. | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-007 | Trust is granted at supply. Packs a Charter-established activation serves are trusted. A locally supplied pack is trusted only when `mission-type add` was given `--trust-assets`, which is recorded with the Mission's copy of the definition. An untrusted asset guard refuses its move by name, without running. | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-008 | What Core records but does not act on is reported, not silent. At supply, a notice names WP-edge events ("recorded, not used to choose the edge"), terminal `outcome`s ("recorded until S4") and a guard's `limits.network` ("recorded, not enforced"). `move-task` names the guards it did not evaluate on a rollback it forces itself. | definition-driven-work-package-execution-01MAMCBB#FR-002 | Proposed | [build] | no |
| FR-009 | Rules Events 13 no longer holds are Core's. The decision-point reopen pair `(deferred, resolved)` is defined once in Core. Force requires an actor and a reason, which is already Core's integrity check and stays covered by a test. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-010 | `spec-kitty-events` is consumed at `>=13,<14` from the release index, and the lockfile resolves the released artifact. The upgrade guide and changelog state the Events 13 move and the close-and-keep route. They say plainly that every Mission made by any released Core before this one, rc9 included, is refused on this Core, and they give the route: finish or close it on a 12.x release. These notes are written for the release candidate the Operator cuts once this slice lands (Operator ruling, 25 Dec 2026). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-012 | Any authored step is performed generically (direction §3.1; Operator ruling, 25 Dec 2026). Core does not classify a step as `implement` or `review`. A Work Package is handed out for the step its authored moves and `completes_when` name, and the move the performer makes is an authored edge. The `implement` and `review` entry points remain as conveniences. Review-specific checks (review range, reviewer independence) apply only where the authored step or guard relies on a review, not because a state or step has a particular name. | definition-driven-work-package-execution-01MAMCBB#FR-005 | Proposed | [build] | no |
| FR-013 | Mission and Work Package progression are independent (direction §3.3). The board of Work Packages identifies available work and dispatches performers. It does not set the Mission's step position. The Mission advances only through its authored transitions and `completes_when` conditions, and its completion is never derived from Work Package state, count or board activity alone. | definition-driven-work-package-execution-01MAMCBB#FR-005 | Proposed | [build] | no |
| FR-014 | An authorised operator can cancel a Work Package from any non-terminal state, whether or not its lifecycle authors a cancel edge (direction §2). The cancellation is recorded as such, with actor and reason. It keeps history, undoes no work and claims no fulfilment. Cancelling a whole undertaking is S4's. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-011 | The research-inquiry fixture is re-pinned from Open Packs `packs/analysis-research`. The specimen matrix is re-run at each WP and reported, naming the first refusal. | definition-driven-work-package-execution-01MAMCBB#NFR-001 | Proposed | [build] | no |

### Non-Functional Requirements

| ID | Requirement | Category | Status |
|----|-------------|----------|--------|
| NFR-001 | Every refusal names its code and the state, edge, guard or Mission concerned. 100% of planted unsupported cases (untrusted asset guard, guard timeout, malformed guard output, Events 12 log) are refused, with nothing written. | Reliability | Proposed |
| NFR-002 | An asset guard that exceeds `limits.timeout_seconds` is stopped and its move refused within the limit plus 2 seconds. With no limit declared, a default of 30 seconds applies. | Reliability | Proposed |
| NFR-003 | A Mission created on this Core, supplied from an unchanged definition, behaves as on S1 for every move a nine-state lifecycle allows. The S1 journeys pass unchanged, except where they assert Events 12 refusals this slice lifts. | Compatibility | Proposed |

### Constraints

| ID | Constraint | Status |
|----|------------|--------|
| C-001 | Implementation waits for the joint release of Events 13.0.0 and its ledger-only services. Planning and tests against the published contracts may proceed before it. | Fixed |
| C-002 | No status history is rewritten. Missions with Events 12 rows are closed and kept (Operator ruling, 25 Dec 2026). The umbrella's C-013 migration is dropped, and nothing anticipates it: no lifecycle is recorded into an existing Mission (direction §3.7). | Fixed |
| C-003 | Asset guards and `land` share Charter rc.11's guard-1/action-1 input contract. Until rc.11 is released, the input shape is provisional and is re-checked against the published contract before release. | Fixed |
| C-004 | Core adds no Mission-Type-specific rule (Operator ruling, 25 Dec 2026, on `medium`). Step-level environment facts are forwarded generically once Charter serves them; that is not in this slice. | Fixed |
| C-005 | Out of scope: operational facts and the `land` action (S4); the state-name checks in consolidation and acceptance (`approved`, `done`, `canceled`), which S4 replaces with authored conditions and recorded facts (direction §3.4); recoverable action and recording outcomes (S4, direction §3.6); orchestrator-api, which Ghost Protocol retires first; per-actor holds; and the review-approved disposition. | Fixed |
| C-007 | Move-time checks that name incumbent states (`in_review`, fixed review-feedback edges, `approved`) are kept only where a guarantee independent of the name justifies them, and then are keyed to that guarantee (FR-012). | Fixed |
| C-006 | S1's C-006 (refuse `asset:` guards) is reversed by Operator ruling (25 Dec 2026). The other S1 constraints stand. | Fixed |

### Key Entities

- **Recorded lifecycle**: the Mission's copy of the authored lifecycle, its states, edges and guards, identified by the `definition` that every row carries.
- **Asset trust**: the record, kept with the Mission's copy, that its pack may run code: either the activation, or `--trust-assets` given at supply.
- **Guard input**: definition, authored config and named parameters (guard-1.input).

## Success Criteria *(mandatory)*

- **SC-001**: research-inquiry, supplied from Open Packs with `--trust-assets`, takes a Work Package from `proposed` to `accepted` through its guarded edges, in a scratch project. — [build] · no-op passable: no
- **SC-002**: a Mission written under Events 12 is refused by name on every status command, and its log's bytes are unchanged. — [build] · no-op passable: no
- **SC-003**: supplying research-inquiry prints a notice for each recorded-not-executed semantic, and the specimen matrix reports no "silently ignored" row. — [build] · no-op passable: no
- **SC-004**: Core's source imports no Events state vocabulary or transition rule, as checked by an architectural gate. — [build] · no-op passable: no
- **SC-005**: research-inquiry's steps after `proposed` (investigation, challenge, conclusion) are performed without any review command or review state, and its back-edge is taken. A Mission Type without Work Packages runs to its end. A type that moves Work Packages without authoring a lifecycle is refused at supply. Core's source selects no behaviour by a step id. — [build] · no-op passable: no

## Assumptions

- Events 13.0.0 ships `lane.transitioned.v2` with `definition {lifecycle_id, definition_ref, revision}` and a strict refusal of rows without it (`EVENTS_12_LOG`), as the Events session reported (#382, #387, #396).
- Charter rc.11 publishes `guard-1.input` and `guard-1.output`. Research-inquiry's guards name `details.inquiry_workspace` as a parameter.
- A Work Package's workspace is the parameter the specimen needs. Other parameters are filled only when the execution context has them.
