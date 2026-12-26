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

Two releases on 26 Dec 2026 widened α (Operator rulings, 26 Dec 2026; Decision Moments listed under FR-016 to FR-019):
- Open Packs v0.5.0 puts `on_transition` actions on a work-package lifecycle edge (Charter ADR-0096). Core records them and does not execute them; execution is S4's.
- Charter `contract-charter-v0.2.0-rc.12` lets a definition declare the authority a decision requires, and an activation name where its holders are found (Charter ADR-0097). Core applies it at the move, per ADR-0097 decision 5 and Keystone D7.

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

**Independent Test**: on a Core built against Events 13, run any status-reading or status-writing command against a Mission made before S1b, which the Events services hold no ledger for (FR-004).

**Acceptance Scenarios**:

1. **Given** a Mission the Events services hold no ledger for (made before S1b, or made on this Core with its `kitty-events/` storage absent from this checkout), **When** any command reads or writes its status, **Then** it is refused by name, `MISSION_LEDGER_NOT_FOUND`, before anything is written, and the message names both routes; it is never shown as an empty Mission. Its old logs are unchanged.
2. **Given** a new Mission created on this Core, **When** it is created, **Then** its ledger exists (create writes `MissionCreated`) and its status reads; **When** its status is written, **Then** every row carries `definition`.

---

### User Story 4 - What Core does not act on is said, not silent (Priority: P3)

A definition declares things Core records but does not yet act on.

**Independent Test**: supply research-inquiry and read the supply output, then perform an auto-forced rollback with `move-task`.

**Acceptance Scenarios**:

1. **Given** a definition with WP-edge events, terminal `outcome`s or a guard's `limits.network`, **When** it is supplied, **Then** a notice names each as "recorded, not executed" and says why.
2. **Given** a rollback that `move-task` forces itself on a guarded edge, **When** it runs, **Then** its output names the guards it did not evaluate.
3. **Given** a lifecycle edge with `on_transition` actions (the Open Packs v0.5.0 `approved -> done` edge carries `executor_action: land`), **When** the definition is supplied, **Then** supply succeeds, the actions are recorded with the definition, and a notice names them as "recorded, not executed until S4". **When** a Work Package takes that edge, **Then** no action runs.

---

### User Story 5 - A decision that requires authority is taken only under it (Priority: P2)

A definition declares `authority: operator` on a lifecycle edge, or a step declares a `role`. The project's Charter activation may name an authority source.

**Why this priority**: Charter rc.12 states the authority a decision requires. Core must not take that decision on an actor's say-so where a source is named, and must not invent authority where none is.

**Independent Test**: supply a pack whose edge declares `authority: operator`, then move a Work Package across it three ways: with no source named, with a source a test resolver answers, and with a source whose scheme has no resolver.

**Acceptance Scenarios**:

1. **Given** no authority source named, **When** the move is made, **Then** it is admitted, and its output names the authority as asserted by the actor.
2. **Given** a named source that answers, **When** an actor that does not hold the authority makes the move, **Then** it is refused `AUTHORITY_NOT_HELD`, naming the kind, the edge and the actor, and nothing is written. **When** an actor that holds it makes the move, **Then** it is admitted as verified.
3. **Given** a named source with no resolver for its URI scheme, or one that does not answer, **When** the move is made, **Then** it is admitted as asserted, and its output carries the reported notice `AUTHORITY_SOURCE_UNAVAILABLE`, naming the source: the source is named but could not be queried. A move across an edge that declares no authority is admitted with no notice. (Transitional: authority never blocks for now, Operator ruling 26 Dec 2026, Decision Moment 01MARP9T6N420K2ANDKEMJ41ED; see FR-017.)
4. **Given** any of these, **When** the row is written on a Core that has adopted Events 13.0.0, **Then** it records the authority: its kind, whether it was asserted or verified, and the source when verified (spec-kitty-events #429).

### Edge Cases

- **A Mission Type with WP-moving steps but no `work_package_lifecycle`.** Supply and create refuse it by name as an insufficient definition, saying what to author. Core supplies no lifecycle of its own (Operator ruling, 25 Dec 2026).
- **A Mission Type with no WP steps** (the literary case). It is a legitimate undertaking without Work Packages. It records no lifecycle and writes no WP rows, and its Mission progresses through its own authored steps. A Work Package move attempted in it is refused by name.
- **A guard's parameters.** Core fills `parameters` from a published, generic set of execution facts (see FR-006); it never adds a Mission-Type-specific key. A key the guard needs that Core does not supply is absent, and the guard answers "could not evaluate", which refuses the move as unavailable.
- **Creating Work Packages without a `tasks` step.** The research-inquiry step `frame-question` opens one Work Package per line of inquiry through Core's generic Work Package creation (FR-015); no step id selects it.
- **An authority source Core cannot reach.** Core ships no resolver, so every named source counts as unavailable until a resolver for its URI scheme exists. For now nothing about authority blocks: the move goes through as asserted, with the notice `AUTHORITY_SOURCE_UNAVAILABLE` reported. This is a transitional departure from Keystone D7 and ADR-0097 decision 5, which refuse such decisions, retired with the first real resolver (Operator ruling, 26 Dec 2026, "Never block for now"; Decision Moment 01MARP9T6N420K2ANDKEMJ41ED).
- **Authority is never inferred.** A step name, a state, a guard that passed, a capability, a profile or a role pin does not establish authority (ADR-0097 decision 5). An actor label is passed to the source; Core never treats it as authority.
- **Cancelling the undertaking** always requires `operator` authority (ADR-0097, open question 1). Cancellation of the undertaking lives in S4, so the rule is built there, not here.
- **A mixed log.** Through Core a ledger never mixes rows: the write service refuses a row without `definition`. A ledger in the service's storage that holds such rows (only a hand edit puts them there) is answered `EVENTS_12_LOG` and refused `MISSION_LEDGER_NOT_FOUND`. A legacy `kitty-specs/<m>/status.events.jsonl` is never read: whether the service holds a ledger for the Mission decides (FR-004).
- **A Mission re-logged by hand** (Events' re-log guidance, never automated by Core) has a ledger, so it reads like any other S1b Mission.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Requirement | Umbrella | Status | Delivery | No-op passable? |
|----|-------------|----------|--------|----------|-----------------|
| FR-001 | Work-package status rows carry the recorded lifecycle's `definition` (lifecycle id, definition reference, revision) and the authored state names, in Events 13's shape (`lane.transitioned.v2`). They are written through the Events write service, via its released client; Core's direct writes to `status.events.jsonl` are retired (Operator ruling, 25 Dec 2026: services only; Decision Moment 01MAQ8GV65419AA7GFK3SQ01Q4). Every status read goes through the Events read service (mission-status) and its released client; Mission-level rows (creation, run, step and decision rows) are written and read the same way, through the clients (Operator ruling, 25 Dec 2026, Decision Moment 01MAQGSNWJHDT4FST18ME3T1TM). Core parses no status log itself (Operator ruling, 25 Dec 2026: services only covers reads; Decision Moment 01MAQ93ANZXV38N132XNQ5M67K). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-002 | S1's Events 12 limits are lifted. A lifecycle whose states or initial state lie outside the nine incumbent names is supplied and run. `move-task`'s Events 12 edge check is removed; legality comes only from the recorded lifecycle and Core's integrity checks. | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-003 | Core imports no Events state vocabulary or transition rule: no `Lane`, `validate_transition` or `_ALLOWED_TRANSITIONS`. Core keeps no work-package lifecycle of its own (see FR-005). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-004 | A Mission made before S1b (by any released Core before this one, rc9 included) is closed and kept: no row is rewritten, and its old logs keep their bytes. Before any status read or write, Core reads the Mission through the read service; when the service holds no ledger for its `mission_id` (`404 not_found`), or answers `EVENTS_12_LOG` / `ledger: events_12` (storage holding definition-less rows, which only a hand edit can put there), Core refuses with one code, `MISSION_LEDGER_NOT_FOUND`, and writes nothing. The message names both routes: made by an earlier Core, finish or close it on a 12.x release (or re-log it as Events' guidance describes); made on this Core, its ledger storage (`kitty-events/`) is not in this checkout. A missing ledger never reads as an empty Mission. Only `agent mission create` starts a ledger (its `MissionCreated` write); no other path writes to a Mission the service holds no ledger for, because the write service creates a ledger on its first write. Core keeps no marker and no discriminator (Operator ruling, 26 Dec 2026, "Adopt one-code design"; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70, which supersedes 01MASGBXV8RNGBYRT2MYCZR486). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-005 | Absence means none (direction §3.2; Operator ruling, 25 Dec 2026). A definition without a `work_package_lifecycle` has no Work Packages. If its steps declare Work Package moves, supply and create refuse it by name as insufficient. Core keeps four cases distinct, each named: a Mission without Work Packages (legitimate); an insufficient definition; an unavailable required input (for example, an unreadable record or provider); and unsupported authored semantics. Core's built-in incumbent lifecycle, `legacy_interpretation` and `legacy_step_work` are deleted, so no step id selects a lifecycle or a step's moves. The test fixtures are re-pinned to an Open Packs release whose software-dev authors the foundation `work-package` lifecycle (FR-011). The CLI verb split between `implement` and `review` stays until S1b-β. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-006 | `asset:` guards run under guard/1 when the project has granted their pack execution (FR-007). The input conforms to Charter's released `guard-1.input` (C-003): the guard's `definition`, its authored `config`, and `parameters` filled from a generic set of execution facts Core publishes (repository root, Mission directory, Work Package id and its workspace), with no Mission-Type-specific key. `limits.timeout_seconds` is enforced. Core keeps four outcomes distinct and names each: **passed**; **failed** (the guard's verdict); **unavailable** (it could not be evaluated: exit 2, timeout, crash, malformed output, a missing asset or runtime); **unauthorised** (no grant, so it did not run). Only passed admits the move; the others refuse it, naming the guard and the outcome (Architect ruling, 21 Dec 2026, §3). | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-007 | Execution of pack code is granted in the project, never conferred by where the pack came from (Operator ruling, 25 Dec 2026; Decision Moment 01MAQ8GM7J4SYNS2RZWYRC04YZ). A locally supplied pack is granted execution when `mission-type add` or `init --mission-type` is given `--trust-assets`. A Charter-served pack is granted execution by a grant the project records, scoped to the pack and its revision. Each grant is recorded with the Mission's copy of the definition and is covered by its fingerprint; the executed assets are copied into that record. An ungranted asset guard refuses its move as unauthorised, without running. | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-008 | What Core records but does not act on is reported, not silent. At supply, a notice names WP-edge events ("recorded, not used to choose the edge"), terminal `outcome`s ("recorded until S4") and a guard's `limits.network` ("recorded, not enforced"). `move-task` names the guards it did not evaluate on a rollback it forces itself. | definition-driven-work-package-execution-01MAMCBB#FR-002 | Proposed | [build] | no |
| FR-009 | Rules Events 13 no longer holds are Core's. The decision-point reopen pair `(deferred, resolved)` is defined once in Core. Force requires an actor and a reason, which is already Core's integrity check and stays covered by a test. | definition-driven-work-package-execution-01MAMCBB#FR-003 | Proposed | [build] | no |
| FR-010 | `spec-kitty-events` is consumed at `>=13,<14` from the release index, and the lockfile resolves the released artifact. The upgrade guide and changelog state the Events 13 move and the close-and-keep route. They say plainly that every Mission made by any released Core before this one, rc9 included, is refused on this Core (`MISSION_LEDGER_NOT_FOUND`), and they give the route: finish or close it on a 12.x release. These notes are written for the release candidate the Operator cuts once this slice lands (Operator ruling, 25 Dec 2026). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-015 | Work Packages are created by any authored step, with no step-name rule (Operator ruling, 25 Dec 2026; Decision Moment 01MAQ8GQ5DNTMH7QM6CN9CBEGG). Core's existing Work Package files and `finalize-tasks` work for a Mission whose recorded definition authors a `work_package_lifecycle`, from whichever step the definition is at; the Work Packages start in the lifecycle's initial state. The pack's step guidance names the route (Open Packs #507). | definition-driven-work-package-execution-01MAMCBB#FR-005 | Proposed | [build] | no |
| FR-011 | The research-inquiry fixture is re-pinned from Open Packs `packs/analysis-research`. The specimen matrix is re-run at each WP and reported, naming the first refusal. | definition-driven-work-package-execution-01MAMCBB#NFR-001 | Proposed | [build] | no |
| FR-016 | A lifecycle transition's `on_transition` actions (`executor_action`, `run` or `emit`, Charter ADR-0096; packs contract rc.6) are accepted at supply, kept in authored order and recorded with the definition, under its fingerprint, on the supplied and the Charter-served path alike. Core executes none of them; execution is S4's. Supply prints `TRANSITION_ACTION_RECORDED` for each ("recorded, not executed until S4"). A malformed action is refused by name (Operator ruling, 26 Dec 2026, "Record, don't execute"; Decision Moment 01MARNKGS9YAJR4JMPRTN23ZGD). | definition-driven-work-package-execution-01MAMCBB#FR-002 | Proposed | [build] | no |
| FR-017 | Core applies the authority a definition declares (Charter ADR-0097 decisions 1, 2 and 5; Keystone D7). A lifecycle edge's `authority` and a step's `role` each name an authority kind; a step that moves a Work Package across an edge is under both. With no authority source named, the move is taken and the decision is asserted by the actor. With a source named and answering, an actor that does not hold the kind is refused `AUTHORITY_NOT_HELD`; since Core ships no resolver, that refusal is exercised only through a test-registered resolver, and it becomes live with the first real resolver, which is future work outside S1b-α. With a source named and unavailable (no resolver for its scheme, or no answer), the move goes through as asserted and Core reports the notice `AUTHORITY_SOURCE_UNAVAILABLE` (a reported notice, not a refusal). With the Charter provider unavailable, the seam's existing `on_unavailable` handling applies, and an authority move goes through as asserted with the gap stated; no new refusal is added. Not blocking on an unavailable source is a transitional departure from ADR-0097 decision 5 and Keystone D7, recorded like the provider's `report`, and retired with the first real resolver (Operator ruling, 26 Dec 2026, "Never block for now"; Decision Moment 01MARP9T6N420K2ANDKEMJ41ED). A forced move does not bypass authority (Operator ruling, 26 Dec 2026, "Force doesn't bypass"; Decision Moment 01MARP9XKE14B02Z3YSTZFY29G). Core never infers authority from a step name, a state, a passed guard, a capability or a profile selection. The check is made at every status door and step transition, before any lock, like the guards (Operator ruling, 26 Dec 2026, "Take rc.12 now"; Decision Moment 01MARNKS01TWY42JTRY1GEGD1V). | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-018 | Core reads `ActivationConfig.authoritySource {uri}` through its Charter provider seam, and resolves holders only through a resolver port keyed by URI scheme. Core ships no resolver: a named source with no resolver for its scheme counts as unavailable, which for now is reported and does not block (FR-017; Decision Moment 01MARP9T6N420K2ANDKEMJ41ED). Connection and credentials stay consumer configuration (Keystone D7) (Operator ruling, 26 Dec 2026, "Port, no resolver"; Decision Moment 01MARNKWJJGMX9DCW8A5HH0S5V). | definition-driven-work-package-execution-01MAMCBB#FR-004 | Proposed | [build] | no |
| FR-019 | Core records the authority of each decision that requires one (`kind`, `basis` asserted or verified, and `source` when verified) on the work-package transition row, through the optional field Events 13.0.0 carries (spec-kitty-events #429), and on Mission-level step rows where #402's route carries it. It is written when Core adopts 13.0.0 (WP05, under C-001's gate). Until 13.0.0 is adopted, authority is enforced (FR-017) and shown in the move's output, but not recorded on rows (Operator ruling, 26 Dec 2026, "Ask Events for a field"; Decision Moment 01MARNM05GCCZFW2KV7F85Q561; #429 joins 13.0.0, Operator via the Root Dispatcher, 26 Dec 2026). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |
| FR-020 | Review independence read through the Events read service compares the actor that service serves, `{tool, role, profile}`. The read service carries no model (spec-kitty-events `contracts/mission-status/schemas/Actor.yaml`: "The model is not part of an actor"), so `status.actor_identities_independent` and `review_separation` compare on that served basis when they read approvals and reviews through the service, and never on the model. This is a deliberate, recorded change of basis, not a loss to be worked around: two actors that differ only in their model are no longer told apart, so such a reviewer is not shown independent of the implementer. Core does not keep a second record of the model to restore the old basis. **Separation rule (Operator, 26 Dec 2026, Decision Moment 01MASHG67RP3Y482Z5EJ4J2HHD):** two served actors are independent when their roles differ **and** their profile or tool differs; a role difference alone never separates them. This is proportionate to the intended usage (another profile, subagent or session), and is not locked down further (Operator ruling, 26 Dec 2026, "Use the one events offers: tool, role, profile"; Decision Moment 01MASGBS5MJAZFXC1VDHY892CD). | definition-driven-work-package-execution-01MAMCBB#FR-010 | Proposed | [build] | no |

### Non-Functional Requirements

| ID | Requirement | Category | Status |
|----|-------------|----------|--------|
| NFR-001 | Every refusal names its code and the state, edge, guard or Mission concerned. 100% of planted unsupported cases (untrusted asset guard, guard timeout, malformed guard output, a Mission made before S1b, an authority not held) are refused, with nothing written. An unavailable authority source is reported, not refused, for now (FR-017; Decision Moment 01MARP9T6N420K2ANDKEMJ41ED). | Reliability | Proposed |
| NFR-002 | An asset guard that exceeds `limits.timeout_seconds` is stopped and its move refused within the limit plus 2 seconds. With no limit declared, a default of 30 seconds applies. | Reliability | Proposed |
| NFR-003 | A Mission created on this Core, supplied from an unchanged definition, behaves as on S1 for every move a nine-state lifecycle allows. The S1 journeys pass unchanged, except where they assert Events 12 refusals this slice lifts. | Compatibility | Proposed |

### Constraints

| ID | Constraint | Status |
|----|------------|--------|
| C-001 | Implementation waits for the joint Events 13.0.0 release, which ships with its ledger services, the released write and read clients (#405), the launcher contract (#404) and the read API serving `evidence`, `review_ref`, the full `review_result` and `execution_mode` (#411), and Mission-level rows (#402) (Operator ruling, 25 Dec 2026). It also waits for a read-service launcher contract that mirrors the write service's: state dir, `endpoint.json`, single-instance lock, token, idle timeout and stop (spec-kitty-events #434, asked of Events for 13.0.0; Operator ruling, 26 Dec 2026, "Ask Events for 13.0.0"; Decision Moment 01MASGBMSBMAQ1QH8EZ0ZQ6K70). It also waits for every maintained reader Core relies on to be on Events 13 (Operator decision, 24 Dec 2026; the unmaintained SaaS is out of scope by Operator ruling, 25 Dec 2026). Planning, and tests against the published contracts, may proceed before. | Fixed |
| C-002 | No status history is rewritten. Missions with Events 12 rows are closed and kept (Operator ruling, 25 Dec 2026). The umbrella's C-013 migration is dropped, and nothing anticipates it: no lifecycle is recorded into an existing Mission (direction §3.7). | Fixed |
| C-003 | Asset guards and `land` share Charter's released guard/1 and action/1 interfaces. The packs contract is `contract-packs-v0.1.0-rc.7` (commit 96419b4; its interfaces are unchanged from rc.6, and it adds `authority` on a lifecycle `Transition`). The Charter client moves to `openkitty-charter-client==0.2.0rc12` (`contract-charter-v0.2.0-rc.12`) and the service pin to `service-v0.1.0-rc.12` (Operator ruling, 26 Dec 2026; Decision Moment 01MARNKS01TWY42JTRY1GEGD1V). | Fixed |
| C-004 | Core adds no Mission-Type-specific rule (Operator ruling, 25 Dec 2026, on `medium`). Step-level environment facts are forwarded generically once Charter serves them; that is not in this slice. | Fixed |
| C-005 | Out of scope: operational facts and the `land` action (S4); the state-name checks in consolidation and acceptance (`approved`, `done`, `canceled`), which S4 replaces with authored conditions and recorded facts (direction §3.4); recoverable action and recording outcomes (S4, direction §3.6); orchestrator-api, which Ghost Protocol retires first; per-actor holds; and the review-approved disposition. | Fixed |
| C-008 | Events owns where and how status ledgers persist, including how history reaches a fresh clone; consumers choose through the service's configuration (Operator rulings, 25 Dec 2026; Decision Moments 01MAQE78YVFPFHC1SV2XDPKB4P and 01MAQE7HSRH8VBEY1CEB12AAJY). Core never addresses a ledger file or its location, and does no git work for status: no commit, merge driver or committed-log guard for `status.events.jsonl`. Ledgers are addressed by `mission_id` (the Events 13.0.0 follow-up contract); the 13.0.0 default stores them in a service-owned folder inside the repository, which the project's own commits may carry to a clone as a property of that arrangement. Core never stages or commits them, and no demonstration claims portability from it. Continuity, meaning another checkout recovers authoritative history through the configured service, is required. Clone-local portability depends on the arrangement the Operator selects and is not claimed beyond it. A service shared by several projects is future design work, not a prerequisite (spec-kitty-events #417). A separate ledger worktree is opt-in and documented by Events (spec-kitty-events #419); Core neither selects nor requires it. Decision Moment rows and the Mission lifecycle rows go through #402's Mission-level route in 13.0.0 (Operator, 26 Dec 2026; spec-kitty-events #427). Core keeps no direct writer. Core-local rows that no Events route takes are retired, not kept beside the service: `MissionNextInvoked`, written on every `next` call (Operator ruling, 26 Dec 2026, "Retire it"; Decision Moment 01MASGC2E0CR4T75DPBNMESCCK), and the project-level `ProjectInitialized` with its `.kittify/canonical-events.jsonl` write (Operator ruling, 26 Dec 2026, "Retire it"; Decision Moment 01MASGC7MC7G20RYWWD1AMAYW4). Files already written are left as they are. | Fixed |
| C-007 | A closed Mission (Events 12 rows) is read and finished with the older release that wrote it. This Core builds no compatibility reader for it (direction §3.7). | Fixed |
| C-006 | S1's C-006 (refuse `asset:` guards) is reversed by Operator ruling (25 Dec 2026). The other S1 constraints stand. | Fixed |
| C-009 | Out of scope, owned by S4: executing `on_transition` actions (`land` among them), and the rule that cancelling the undertaking always requires `operator` authority (ADR-0097, open question 1), because undertaking cancellation lives in S4. Work Package cancellation by an authorised operator stays S1b-β's. | Fixed |

### Key Entities

- **Recorded lifecycle**: the Mission's copy of the authored lifecycle, its states, edges and guards, identified by the `definition` that every row carries.
- **Asset trust**: the record, kept with the Mission's copy, that its pack may run code: either the activation, or `--trust-assets` given at supply.
- **Guard input**: definition, authored config and named parameters (guard-1.input).
- **Transition action**: an `on_transition` entry recorded with its edge; not executed in this slice.
- **Authority requirement**: the kind an edge's `authority` or a step's `role` names; never a holder.
- **Authority source**: the activation's `authoritySource {uri}`, resolved through a port by URI scheme; Core ships no resolver.
- **Mission ledger**: the ledger the Events services hold for a `mission_id`, started only by `agent mission create`. No ledger means the Mission is refused `MISSION_LEDGER_NOT_FOUND` (FR-004).
- **Served actor**: the actor the read service serves, `{tool, role, profile}`, with no model; the basis of review independence read through the service (FR-020).

## Success Criteria *(mandatory)*

- **SC-001**: research-inquiry, supplied from Open Packs with `--trust-assets`, takes a Work Package from `proposed` to `accepted` through its guarded edges, in a scratch project. — [build] · no-op passable: no
- **SC-002**: a Mission written under Events 12 is refused by name on every status command, and its log's bytes are unchanged. — [build] · no-op passable: no
- **SC-003**: supplying research-inquiry prints a notice for each recorded-not-executed semantic, and the specimen matrix reports no "silently ignored" row. — [build] · no-op passable: no
- **SC-004**: Core's source imports no Events state vocabulary or transition rule, as checked by an architectural gate. — [build] · no-op passable: no
- **SC-005**: a Mission Type without Work Packages runs to its end; a type that declares Work Package moves without authoring a lifecycle is refused at supply; Core's source holds no work-package lifecycle of its own. — [build] · no-op passable: no
- **SC-006**: Core supplies the released Open Packs v0.5.0 software-dev unmodified, with its `land` action recorded and named in a notice; a move across an edge that declares `authority` is admitted as asserted with no source, admitted as asserted with the notice `AUTHORITY_SOURCE_UNAVAILABLE` with an unavailable source, and decided by a test resolver otherwise. — [build] · no-op passable: no

## Assumptions

- Events 13.0.0 ships `lane.transitioned.v2` with `definition {lifecycle_id, definition_ref, revision}` and a strict refusal of rows without it (`EVENTS_12_LOG`), as Events main shows at 8365615 (#382, #387, #396). Its fold applies rows by continuity only: no force exemption, terminal set or approval lift. Core, which decides legality, keeps the guarantees it relied on those for (plan, research R-3).
- Charter's guard/1 and action/1 interfaces are released (`contract-packs-v0.1.0-rc.6`). The research-inquiry guards on Open Packs main (0.5.0, not yet released) still read top-level keys; they run here only after the Lab's alignment under Open Packs #507 reads `parameters`. Until then, the specimen run reports them as unavailable, which is the honest outcome.
- The write service's client and launcher contract are released before implementation (C-001). The read service gains a launcher contract like the write service's in 13.0.0 (spec-kitty-events #434); its shape is Events', and until it lands WP05 and WP06 do not design discovery of their own.
- Charter rc.12 (`contract-charter-v0.2.0-rc.12`, `contract-packs-v0.1.0-rc.7`, `service-v0.1.0-rc.12`, all at 96419b4) is released, and `openkitty-charter-client==0.2.0rc12` is on core's release index (checked 26 Dec 2026).
- Open Packs v0.5.0 (1db6950a43) declares no `authority` yet: it pins the packs contract rc.6. Its foundation `cancel` edge gains `authority: operator` only when Open Packs moves its pin (ADR-0097 decision 6). The authority tests therefore build their own small pack.
- spec-kitty-events #429 (the optional authority record on transition rows) ships in Events 13.0.0 (Operator, 26 Dec 2026). **Until 13.0.0 is adopted**, authority is enforced and reported in the move's output, but not recorded on rows; WP05 writes the record when it adopts 13.0.0.

## Moved to S1b-β

These requirements were part of S1b until the Operator split it (25 Dec 2026). They are specified in the S1b-β Mission, which follows this one before the release candidate.

- Any authored step is performed generically; `implement` and `review` remain as entry points only; review-specific checks (review range, reviewer independence) apply only where a step or guard relies on a review (direction §3.1).
- Mission and Work Package progression are independent: the board dispatches work and never sets the Mission's step position or completion (direction §3.3).
- Move-time checks keyed on incumbent state names (`in_review`, fixed review-feedback edges, `approved`) are kept only where an independent guarantee justifies them, keyed to that guarantee (direction §3.4, move time).
- An authorised operator can cancel a Work Package without an authored cancel edge; history is kept and no fulfilment is claimed (direction §2). Cancelling a whole undertaking stays S4's.
- Research-inquiry's steps after `proposed` performed without any review command or review state.
