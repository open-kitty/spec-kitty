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

S1b is split in two (Operator ruling, 25 Dec 2026; Decision Moment 01MAQ8GS5EB8686Q97H7MN4SK3). This Mission is **S1b-α**. It also removes one S1 residue the Operator-endorsed direction of 25 Dec 2026 names, because Events 13 makes it unavoidable: a definition without a work-package lifecycle has none (§3.2). Core cannot cite a definition the Mission did not record, so its built-in incumbent lifecycle cannot write Events 13 rows and is deleted here.

**S1b-β**, a second Mission, takes the remaining residues: generic execution of any authored step instead of the `implement`/`review` verb split (§3.1), the board no longer deciding the Mission's position (§3.3), the narrowing of move-time checks keyed on incumbent state names (§3.4, move time), and Work Package cancellation by an authorised operator. Its requirements are listed under "Moved to S1b-β" below. The release candidate after S1b waits for both.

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

### User Story 2 - Guards run only where the project granted execution (Priority: P1)

The research-inquiry edge `investigating -> challenged` is guarded by `evidence-cited`, which is pack code (`asset:`). The project granted the pack execution when it supplied it.

**Why this priority**: research-inquiry cannot reach a challenge without it.

**Independent Test**: supply the pack with `--trust-assets`, then move a Work Package to `challenged` with and without cited evidence. Supply it without `--trust-assets` and attempt the same move.

**Acceptance Scenarios**:

1. **Given** a pack supplied with `--trust-assets`, **When** a guarded move is attempted, **Then** the guard code runs under guard/1, and its verdict decides the move.
2. **Given** a pack supplied without trust, **When** a move reaches an asset guard, **Then** the move is refused by name, the guard code does not run, and nothing is written.
3. **Given** a guard that exceeds its `limits.timeout_seconds`, crashes or answers malformed output, **When** it is evaluated, **Then** the move is refused (fails closed), naming the guard and the cause.
4. **Given** a Charter-established activation serving a pack with asset guards, **When** the project has not granted that pack's revision execution, **Then** a move reaching its guard is refused as unauthorised, by name, without running it. **When** the project has recorded a grant for that pack and revision, **Then** the guards run. The activation alone grants nothing (Architect ruling, 21 Dec 2026, §3; Operator ruling, 25 Dec 2026).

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
- **A guard's parameters.** Core fills `parameters` from a published, generic set of execution facts (see FR-006); it never adds a Mission-Type-specific key. A key the guard needs that Core does not supply is absent, and the guard answers "could not evaluate", which refuses the move as unavailable.
- **Creating Work Packages without a `tasks` step.** The research-inquiry step `frame-question` opens one Work Package per line of inquiry through Core's generic Work Package creation (FR-015); no step id selects it.
- **A mixed log.** A log with both Events 12 and Events 13 rows is refused like an Events 12 log.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Requirement | Umbrella | Status | Delivery | No-op passable? |
|----|-------------|----------|--------|----------|-----------------|
| FR-001 | Work-package status rows carry the recorded lifecycle's `definition` (lifecycle id, definition reference, revision) and the authored state names, in Events 13's shape (`lane.transitioned.v2`). They are written through the Events write service, via its released client; Core's direct writes to `status.events.jsonl` are retired (Operator ruling, 25 Dec 2026: services only; Decision Moment 01MAQ8GV65419AA7GFK3SQ01Q4). Every status read goes through the Events read service (mission-status) and its released client; Mission-level rows (creation, run, step and decision rows) are written and read the same way, through the clients (Operator ruling, 25 Dec 2026, Decision Moment 01MAQGSNWJHDT4FST18ME3T1TM). Core parses no status log itself (Operator ruling, 25 Dec 2026: services only covers reads; Decision Moment 01MAQ93ANZXV38N132XNQ5M67K). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-002 | S1's Events 12 limits are lifted. A lifecycle whose states or initial state lie outside the nine incumbent names is supplied and run. `move-task`'s Events 12 edge check is removed; legality comes only from the recorded lifecycle and Core's integrity checks. | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-003 | Core imports no Events state vocabulary or transition rule: no `Lane`, `validate_transition` or `_ALLOWED_TRANSITIONS`. Core keeps no work-package lifecycle of its own (see FR-005). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-004 | A Mission whose status log holds any row without `definition` is refused by every status read and write, by name, with the route "finish or close this Mission on a 12.x release". No row is rewritten. | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-005 | Absence means none (direction §3.2; Operator ruling, 25 Dec 2026). A definition without a `work_package_lifecycle` has no Work Packages. If its steps declare Work Package moves, supply and create refuse it by name as insufficient. Core keeps four cases distinct, each named: a Mission without Work Packages (legitimate); an insufficient definition; an unavailable required input (for example, an unreadable record or provider); and unsupported authored semantics. Core's built-in incumbent lifecycle, `legacy_interpretation` and `legacy_step_work` are deleted, so no step id selects a lifecycle or a step's moves. The test fixtures are re-pinned to an Open Packs release whose software-dev authors the foundation `work-package` lifecycle (FR-011). The CLI verb split between `implement` and `review` stays until S1b-β. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-006 | `asset:` guards run under guard/1 when the project has granted their pack execution (FR-007). The input conforms to Charter's released `guard-1.input` (C-003): the guard's `definition`, its authored `config`, and `parameters` filled from a generic set of execution facts Core publishes (repository root, Mission directory, Work Package id and its workspace), with no Mission-Type-specific key. `limits.timeout_seconds` is enforced. Core keeps four outcomes distinct and names each: **passed**; **failed** (the guard's verdict); **unavailable** (it could not be evaluated: exit 2, timeout, crash, malformed output, a missing asset or runtime); **unauthorised** (no grant, so it did not run). Only passed admits the move; the others refuse it, naming the guard and the outcome (Architect ruling, 21 Dec 2026, §3). | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-007 | Execution of pack code is granted in the project, never conferred by where the pack came from (Operator ruling, 25 Dec 2026; Decision Moment 01MAQ8GM7J4SYNS2RZWYRC04YZ). A locally supplied pack is granted execution when `mission-type add` or `init --mission-type` is given `--trust-assets`. A Charter-served pack is granted execution by a grant the project records, scoped to the pack and its revision. Each grant is recorded with the Mission's copy of the definition and is covered by its fingerprint; the executed assets are copied into that record. An ungranted asset guard refuses its move as unauthorised, without running. | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-008 | What Core records but does not act on is reported, not silent. At supply, a notice names WP-edge events ("recorded, not used to choose the edge"), terminal `outcome`s ("recorded until S4") and a guard's `limits.network` ("recorded, not enforced"). `move-task` names the guards it did not evaluate on a rollback it forces itself. | definition-driven-work-package-execution-01MAMCBB#FR-002 | Proposed | [build] | no |
| FR-009 | Rules Events 13 no longer holds are Core's. The decision-point reopen pair `(deferred, resolved)` is defined once in Core. Force requires an actor and a reason, which is already Core's integrity check and stays covered by a test. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-010 | `spec-kitty-events` is consumed at `>=13,<14` from the release index, and the lockfile resolves the released artifact. The upgrade guide and changelog state the Events 13 move and the close-and-keep route. They say plainly that every Mission made by any released Core before this one, rc9 included, is refused on this Core, and they give the route: finish or close it on a 12.x release. These notes are written for the release candidate the Operator cuts once this slice lands (Operator ruling, 25 Dec 2026). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-015 | Work Packages are created by any authored step, with no step-name rule (Operator ruling, 25 Dec 2026; Decision Moment 01MAQ8GQ5DNTMH7QM6CN9CBEGG). Core's existing Work Package files and `finalize-tasks` work for a Mission whose recorded definition authors a `work_package_lifecycle`, from whichever step the definition is at; the Work Packages start in the lifecycle's initial state. The pack's step guidance names the route (Open Packs #507). | definition-driven-work-package-execution-01MAMCBB#FR-005 | Proposed | [build] | no |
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
| C-001 | Implementation waits for the joint Events 13.0.0 release, which ships with its ledger services, the released write and read clients (#405), the launcher contract (#404) and the read API serving `evidence`, `review_ref`, the full `review_result` and `execution_mode` (#411), and Mission-level rows (#402) (Operator ruling, 25 Dec 2026). It also waits for every maintained reader Core relies on to be on Events 13 (Operator decision, 24 Dec 2026; the unmaintained SaaS is out of scope by Operator ruling, 25 Dec 2026). Planning, and tests against the published contracts, may proceed before. | Fixed |
| C-002 | No status history is rewritten. Missions with Events 12 rows are closed and kept (Operator ruling, 25 Dec 2026). The umbrella's C-013 migration is dropped, and nothing anticipates it: no lifecycle is recorded into an existing Mission (direction §3.7). | Fixed |
| C-003 | Asset guards and `land` share Charter's released guard/1 and action/1 interfaces, tagged `contract-packs-v0.1.0-rc.6` (commit 1f4775e, `contracts/packs/interfaces/guard-1.input`, `guard-1.output` and `action-1.input`). The Charter client and service pins move to rc.11 once the client wheel and service assets are published. | Fixed |
| C-004 | Core adds no Mission-Type-specific rule (Operator ruling, 25 Dec 2026, on `medium`). Step-level environment facts are forwarded generically once Charter serves them; that is not in this slice. | Fixed |
| C-005 | Out of scope: operational facts and the `land` action (S4); the state-name checks in consolidation and acceptance (`approved`, `done`, `canceled`), which S4 replaces with authored conditions and recorded facts (direction §3.4); recoverable action and recording outcomes (S4, direction §3.6); orchestrator-api, which Ghost Protocol retires first; per-actor holds; and the review-approved disposition. | Fixed |
| C-008 | Events owns where and how status ledgers persist, including how history reaches a fresh clone; consumers choose through the service's configuration (Operator rulings, 25 Dec 2026; Decision Moments 01MAQE78YVFPFHC1SV2XDPKB4P and 01MAQE7HSRH8VBEY1CEB12AAJY). Core never addresses a ledger file or its location, and does no git work for status: no commit, merge driver or committed-log guard for `status.events.jsonl`. Ledgers are addressed by `mission_id` (the Events 13.0.0 follow-up contract); the 13.0.0 default stores them in a service-owned folder inside the repository, which the project's own commits may carry to a clone as a property of that arrangement. Core never stages or commits them, and no demonstration claims portability from it. Continuity, meaning another checkout recovers authoritative history through the configured service, is required. Clone-local portability depends on the arrangement the Operator selects and is not claimed beyond it. A service shared by several projects is future design work, not a prerequisite (spec-kitty-events #417). **Dated exception (Operator, 26 Dec 2026):** until spec-kitty-events #427 serves a route for them, Core keeps a direct writer for its Decision Moment rows and the Mission lifecycle rows no route covers. It appends them to the service's ledger under the service's per-ledger lock. | Fixed |
| C-007 | A closed Mission (Events 12 rows) is read and finished with the older release that wrote it. This Core builds no compatibility reader for it (direction §3.7). | Fixed |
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
- **SC-005**: a Mission Type without Work Packages runs to its end; a type that declares Work Package moves without authoring a lifecycle is refused at supply; Core's source holds no work-package lifecycle of its own. — [build] · no-op passable: no

## Assumptions

- Events 13.0.0 ships `lane.transitioned.v2` with `definition {lifecycle_id, definition_ref, revision}` and a strict refusal of rows without it (`EVENTS_12_LOG`), as Events main shows at 8365615 (#382, #387, #396). Its fold applies rows by continuity only: no force exemption, terminal set or approval lift. Core, which decides legality, keeps the guarantees it relied on those for (plan, research R-3).
- Charter's guard/1 and action/1 interfaces are released (`contract-packs-v0.1.0-rc.6`). The research-inquiry guards on Open Packs main (0.5.0, not yet released) still read top-level keys; they run here only after the Lab's alignment under Open Packs #507 reads `parameters`. Until then, the specimen run reports them as unavailable, which is the honest outcome.
- The write service's client and launcher contract are released before implementation (C-001).

## Moved to S1b-β

These requirements were part of S1b until the Operator split it (25 Dec 2026). They are specified in the S1b-β Mission, which follows this one before the release candidate.

- Any authored step is performed generically; `implement` and `review` remain as entry points only; review-specific checks (review range, reviewer independence) apply only where a step or guard relies on a review (direction §3.1).
- Mission and Work Package progression are independent: the board dispatches work and never sets the Mission's step position or completion (direction §3.3).
- Move-time checks keyed on incumbent state names (`in_review`, fixed review-feedback edges, `approved`) are kept only where an independent guarantee justifies them, keyed to that guarantee (direction §3.4, move time).
- An authorised operator can cancel a Work Package without an authored cancel edge; history is kept and no fulfilment is claimed (direction §2). Cancelling a whole undertaking stays S4's.
- Research-inquiry's steps after `proposed` performed without any review command or review state.
