---
description: "Work packages for S1b-α: authored states and asset guards"
---

# Work Packages: Authored states and asset guards (S1b-α)

**Inputs**: `kitty-specs/authored-states-and-asset-guards-01MAPJKZ/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md, decisions/)
**Prerequisites**: plan.md, spec.md, research.md

**Tests**: The spec requires acceptance evidence at public entry points (SC-001 to SC-005, NFR-001). Each work package verifies the behaviour it adds, as CLAUDE.md's test policy and DIRECTIVE_056 require. No coverage-only tests.

**Organization**: Subtasks (`Txxx`) roll up into work packages (`WPxx`). Record subtask completion with `spec-kitty agent tasks mark-status <Txxx> --status done`. The event log is the authority, so there are no boxes to tick here.

**External gates** (spec C-001; plan, Technical Context). A work package that depends on a gate must not be claimed until the gate holds. The two gates:
- **Open Packs 0.5.0 released** (with open-packs#511 renaming the guards' parameter to `mission_directory`): WP01. Holds since 26 Dec (v0.5.0, 1db6950a43); WP01 also waits for WP16.
- **The joint Events 13.0.0 release** (#404 launcher, #405 write and read clients, #411 read fields, spec-kitty-events #429, the authority record, and spec-kitty-events #434, the read-service launcher contract), with every maintained reader on 13: WP05 and everything after it. Open on 26 Dec: #428 unmerged, #429 with no PR, #431, #432, #434, no `v13.0.0` tag or `service-v*` release after rc.5, contracts still `-SNAPSHOT`.

WP02, WP03, WP04, WP11, WP16, WP17 and WP18 need no external gate. WP18 lands on Events 12 and is behaviour-preserving; WP05's pin bump depends on it (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D). WP17 needs only the Charter rc.12 releases, which are out (26 Dec). They can proceed now against Events 12, because their tests don't depend on the row shape.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Vendor the released Open Packs 0.5.0 definitions as the test pin | WP01 | |
| T002 | Teach the fixture loader to copy lifecycles, guards and assets | WP01 | |
| T003 | One shared status-row factory for tests | WP01 | [P] |
| T004 | Specimen matrix harness for research-inquiry | WP01 | [P] |
| T005 | Repair tests the re-pin breaks | WP01 | |
| T006 | Hoist the process-tree launch/kill/reap helper into `kernel` | WP02 | |
| T007 | Vendor Charter's guard/1 schemas from `contract-packs-v0.1.0-rc.6` | WP02 | [P] |
| T008 | Guard request, executable and outcome types | WP02 | |
| T009 | Run an asset guard: argv, env, caps, timeout, outcome mapping | WP02 | |
| T010 | Runner tests, including timing and process-tree cases | WP02 | |
| T011 | Carry a definition's assets into the recorded copy, under its fingerprint | WP03 | |
| T012 | Record the execution grant from `--trust-assets` | WP03 | |
| T013 | Project grant for a Charter-served pack and revision | WP03 | |
| T014 | Fetch a Charter-served pack's asset payloads into the record | WP03 | |
| T015 | Charter service pin to `service-v0.1.0-rc.12` (moved from WP03, then WP05) | WP17 | |
| T016 | Tests for carriage, grant scope and tamper detection | WP03 | |
| T017 | Load-time check of asset references and executables | WP04 | |
| T018 | Generic execution facts in the guard context | WP04 | |
| T019 | Dispatch built-in and asset guards; the four outcomes | WP04 | |
| T020 | Evaluate guards before the write, outside any lock | WP04 | |
| T021 | Name the outcome in every refusal (move-task, next, step transitions) | WP04 | |
| T022 | Move-level tests for all four outcomes | WP04 | |
| T023 | Dependency pins: Events 13 and both service clients | WP05 | |
| T024 | Launch or reach the write service under the #404 contract | WP05 | |
| T025 | `StatusEvent` with `definition`, open names, `from_lane: null` | WP05 | |
| T026 | Write rows through the client; stale `from_lane` is re-decided | WP05 | |
| T027 | Switch the row factory and repair the tests it breaks | WP05 | |
| T028 | Write-path contract and end-to-end tests | WP05 | |
| T029 | The read-client seam and its error mapping | WP06 | |
| T030 | Snapshots from the read service | WP06 | |
| T031 | `resolve_status_read` and `lane_reader` through the seam | WP06 | |
| T032 | History reads (approval stamps, windows, review fields) through the seam | WP06 | |
| T033 | Read-path tests | WP06 | |
| T034 | Move the remaining raw readers to the read seam | WP07 | |
| T035 | The single `MISSION_LEDGER_NOT_FOUND` refusal at every status door | WP07 | |
| T036 | The status-log merge driver under continuity folding | WP07 | |
| T037 | Refusal and byte-preservation tests (SC-002) | WP07 | |
| T038 | Core-local state constants replace Events `Lane` (moved from WP08) | WP18 | |
| T039 | Remove Events transition rules and the Events 12 checks (moved from WP08) | WP05 | |
| T040 | Remove the `doing` alias for recorded lifecycles (moved from WP08) | WP05 | |
| T041 | The decision-point reopen pair defined in Core; force-rule test (moved from WP08) | WP18 | [P] |
| T042 | Retire status migrations that write raw rows | WP08 | |
| T043 | Architectural gate: no Events state vocabulary or rules (SC-004) | WP08 | |
| T044 | Delete Core's incumbent lifecycle and its readers | WP09 | |
| T045 | Refuse a definition that moves Work Packages without a lifecycle | WP09 | |
| T046 | A named refusal wherever a lifecycle was assumed | WP09 | |
| T047 | Remove the incumbent machine in `wp_state.py` | WP09 | |
| T048 | Tests: no Work Packages, insufficient definition, legacy tests rewritten | WP09 | |
| T049 | Remove step-name gates from Work Package finalization | WP10 | |
| T050 | Seed Work Packages in the lifecycle's initial state | WP10 | |
| T051 | Lanes for Work Packages that own no code | WP10 | |
| T052 | `next` after finalization from a non-`tasks` step | WP10 | |
| T053 | Finalization tests from any step | WP10 | |
| T054 | Compute supply notices from the recorded definition | WP11 | |
| T055 | Print notices from `mission-type add` and `init` | WP11 | |
| T056 | Name the guards a forced rollback skipped | WP11 | |
| T057 | Notice tests (SC-003) | WP11 | |
| T058 | Upgrade guide: Events 13, close-and-keep, services, grants | WP12 | |
| T059 | Changelog fragments | WP12 | [P] |
| T060 | Architecture doc and CLAUDE.md sections | WP12 | |
| T061 | Terminology and docs gates | WP12 | |
| T062 | Research-inquiry acceptance journey (SC-001) | WP13 | |
| T063 | Negative journeys (NFR-001) | WP13 | [P] |
| T064 | Software-dev control journey (NFR-003) | WP13 | [P] |
| T065 | Run the specimen matrix and record the result | WP13 | |
| T066 | Align remaining D-6 wording in docs; issue dispositions | WP12 | |
| T067 | Charter amendment (approved wording) | WP14 | |
| T068 | ADR 2026-10-29-1 amendment superseding D-6 | WP14 | |
| T069 | AGENTS.md alignment and gates | WP14 | |
| T070 | Mission-level rows through the write client | WP15 | |
| T071 | Mission creation through the client | WP15 | |
| T072 | Mission-level reads and replay through the read client | WP15 | |
| T073 | Mission-level row tests | WP15 | |
| T074 | Read and record `on_transition` | WP16 | |
| T075 | The served path keeps the actions | WP16 | |
| T076 | The `TRANSITION_ACTION_RECORDED` notice | WP16 | |
| T077 | Transition-action tests | WP16 | |
| T078 | The Charter client to 0.2.0rc12 | WP17 | |
| T079 | The vendored packs fixtures to rc.7 | WP17 | [P] |
| T080 | Read `authority` on a transition | WP17 | |
| T081 | The authority source and the resolver port | WP17 | |
| T082 | Enforce authority at the four status doors | WP17 | |
| T083 | Step `role` where Core performs a step | WP17 | |
| T084 | Authority tests | WP17 | |
| T085 | Record the authority on rows (spec-kitty-events #429) | WP05 | |
| T086 | Retire the zeitgeist bound (#8581 item 1; moved from WP15 T071) | WP18 | |
| T087 | Events 13 payload builders (`mission_id`, `definition`; decision rows one form) | WP05 | |
| T089 | Core's guards know the service storage (`kitty-events/`) | WP05 | |
| T090 | Retire `MissionNextInvoked` and `ProjectInitialized` | WP15 | |

---

## Work Package WP01: Fixture re-pin and the row factory (Priority: P0)

**Goal**: Give the test suite Open Packs definitions that author work-package lifecycles, a single way to build status rows, and a harness for the specimen matrix.
**Independent Test**: The suite passes on the re-pinned fixtures. `python -m tests._support.specimen_matrix` prints the research-inquiry matrix and its first refusal.
**Prompt**: `tasks/WP01-fixture-repin-and-row-factory.md`
**Requirement Refs**: FR-011, FR-005, FR-001
**External gate**: Open Packs 0.5.0 released, with open-packs#511.

### Included Subtasks

T001 Vendor the released Open Packs 0.5.0 definitions as the test pin (WP01)
T002 Teach the fixture loader to copy lifecycles, guards and assets (WP01)
T003 One shared status-row factory for tests (WP01)
T004 Specimen matrix harness for research-inquiry (WP01)
T005 Repair tests the re-pin breaks (WP01)

### Dependencies

Depends on WP16 (Open Packs v0.5.0 carries `on_transition`; the external gate holds).

### Risks & Mitigations

The re-pin breaks tests that assert the legacy reading. Repair them here; don't delete coverage of a guarantee.

---

## Work Package WP02: Process-tree helper and guard/1 runner (Priority: P1)

**Goal**: A guard runner that conforms to Charter's released guard/1 interface and reports passed, failed or unavailable, within the time limit.
**Independent Test**: The runner tests cover pass, fail, exit 2, timeout, crash, malformed or oversize output, a verdict that disagrees with its exit code, and a grandchild that holds the pipe. Every guard stops within `timeout + 2 s`.
**Prompt**: `tasks/WP02-process-tree-and-guard-runner.md`
**Requirement Refs**: FR-006, NFR-002, C-003

### Included Subtasks

T006 Hoist the process-tree launch/kill/reap helper into `kernel` (WP02)
T007 Vendor Charter's guard/1 schemas from `contract-packs-v0.1.0-rc.6` (WP02)
T008 Guard request, executable and outcome types (WP02)
T009 Run an asset guard: argv, env, caps, timeout, outcome mapping (WP02)
T010 Runner tests, including timing and process-tree cases (WP02)

### Dependencies

None.

### Risks & Mitigations

The pre-review gate's behaviour must not change when the helper moves. Keep its tests green, unmodified.

---

## Work Package WP03: Asset carriage and the execution grant (Priority: P1)

**Goal**: A Mission's recorded definition carries the assets it may run, and the project's grant to run them, under the fingerprint.
**Independent Test**: Supply with `--trust-assets` records a grant. Supply without it records none. An edited asset makes the record unreadable. A Charter-served pack is granted only by a project grant for its revision.
**Prompt**: `tasks/WP03-asset-carriage-and-execution-grant.md`
**Requirement Refs**: FR-007, C-003

### Included Subtasks

T011 Carry a definition's assets into the recorded copy, under its fingerprint (WP03)
T012 Record the execution grant from `--trust-assets` (WP03)
T013 Project grant for a Charter-served pack and revision (WP03)
T014 Fetch a Charter-served pack's asset payloads into the record (WP03)
T016 Tests for carriage, grant scope and tamper detection (WP03)

### Dependencies

None.

---

## Work Package WP04: Asset guards decide moves (Priority: P1)

**Goal**: A move or step transition guarded by an `asset:` guard is decided by running it, only where granted, with each outcome named.
**Independent Test**: `move-task` across a guarded edge is admitted only on passed. Failed, unavailable and unauthorised moves are each refused by name, and nothing is written.
**Prompt**: `tasks/WP04-asset-guards-decide-moves.md`
**Requirement Refs**: FR-006, NFR-001, C-004

### Included Subtasks

T017 Load-time check of asset references and executables (WP04)
T018 Generic execution facts in the guard context (WP04)
T019 Dispatch built-in and asset guards; the four outcomes (WP04)
T020 Evaluate guards before the write, outside any lock (WP04)
T021 Name the outcome in every refusal (move-task, next, step transitions) (WP04)
T022 Move-level tests for all four outcomes (WP04)

### Dependencies

Depends on WP02 and WP03.

---

## Work Package WP05: Events 13 rows written through the write service (Priority: P0)

**Goal**: Every work-package row carries `definition` and authored state names, and is written by the Events write service through its client.
**Independent Test**: A `move-task` writes a row through the service. The row carries `definition`, and a Work Package's first row has `from_lane: null`. Core holds no direct append path.
**Prompt**: `tasks/WP05-events13-rows-through-write-service.md`
**Requirement Refs**: FR-001, FR-002, FR-003, FR-004, FR-010, FR-019, C-001
**External gate**: the joint Events 13.0.0 release (C-001), which carries spec-kitty-events #429 and #434.

### Included Subtasks

T023 Dependency pins: Events 13 and both service clients (WP05)
T024 Launch or reach the write service under the #404 contract (WP05)
T025 `StatusEvent` with `definition`, open names, `from_lane: null` (WP05)
T026 Write rows through the client; stale `from_lane` is re-decided (WP05)
T027 Switch the row factory and repair the tests it breaks (WP05)
T028 Write-path contract and end-to-end tests (WP05)
T085 Record the authority on rows (spec-kitty-events #429) (WP05)
T039 Remove Events transition rules and the Events 12 checks (WP05)
T040 Remove the `doing` alias for recorded lifecycles (WP05)
T087 Events 13 payload builders (WP05)
T089 Core's guards know the service storage (`kitty-events/`) (WP05)

### Dependencies

Depends on WP01, WP04, WP14, WP17 and WP18. The authority record (FR-019) is folded in here: this WP builds every row and adopts 13.0.0, which carries #429, so a separate WP would only edit these files from outside. T039, T040 and the Events 13 payload builders (T087) are folded in so the pin bump lands green (Operator ruling "Prep WP now + fold into WP05", 26 Dec 2026, Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D). It teaches Core's guards the service storage (T089). (T088, the `meta.json` marker, was retired with Decision Moment 01MASGBXV8RNGBYRT2MYCZR486, superseded by 01MASHVV1J2M2XNFXT3SX6YT70.)

---

## Work Package WP06: Status reads through the read service (Priority: P0)

**Goal**: Core's status read door reads through the Events read service, and Core parses no status log.
**Independent Test**: Snapshots, `resolve_status_read`, history-derived stamps and windows come from the read service, keyed by `mission_id`. A `404`, 422 `EVENTS_12_LOG` and `ledger: events_12` give the typed ledger-not-found that WP07 refuses as `MISSION_LEDGER_NOT_FOUND`; a `404` never reads as an empty overview or zero Work Packages (negative test); and a `discontinuous` anomaly to `STATUS_LOG_DISCONTINUOUS`. Review independence compares the served actor `{tool, role, profile}` (FR-020).
**Prompt**: `tasks/WP06-status-reads-through-read-service.md`
**Requirement Refs**: FR-001, FR-004, FR-020
**External gate**: the joint Events 13.0.0 release.

### Included Subtasks

T029 The read-client seam and its error mapping (WP06)
T030 Snapshots from the read service (WP06)
T031 `resolve_status_read` and `lane_reader` through the seam (WP06)
T032 History reads (approval stamps, windows, review fields) through the seam (WP06)
T033 Read-path tests (WP06)

### Dependencies

Depends on WP05.

---

## Work Package WP07: Remaining readers and the closed-Mission refusal (Priority: P0)

**Goal**: No status reader is left outside the seam, and a Mission the Events services hold no ledger for is refused by name everywhere, before any write, with its log unchanged.
**Independent Test**: Every status door refuses a Mission the service holds no ledger for (made before S1b, or its `kitty-events/` storage absent from the checkout) with one code, `MISSION_LEDGER_NOT_FOUND`, naming both routes, and writes nothing: no door starts a ledger. The old logs' bytes are unchanged (SC-002; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70).
**Prompt**: `tasks/WP07-remaining-readers-and-closed-missions.md`
**Requirement Refs**: FR-004, NFR-001, C-007, SC-002

### Included Subtasks

T034 Move the remaining raw readers to the read seam (WP07)
T035 The single `MISSION_LEDGER_NOT_FOUND` refusal at every status door (WP07)
T036 The status-log merge driver under continuity folding (WP07)
T037 Refusal and byte-preservation tests (SC-002) (WP07)

### Dependencies

Depends on WP06 and WP15. Land together: the refusal must not land before `agent mission create` writes the first row (WP15 T071), or every new Mission would be refused.

---

## Work Package WP08: Events vocabulary out of Core (Priority: P1)

**Goal**: Core imports no Events state vocabulary or transition rule, kept so by a gate, and no migration writes a raw row.
**Independent Test**: The architectural gate passes, and fails when an Events `Lane` import is planted. The retired migrations write nothing.
**Prompt**: `tasks/WP08-events-vocabulary-out-of-core.md`
**Requirement Refs**: FR-003, SC-004

### Included Subtasks

T042 Retire status migrations that write raw rows (WP08)
T043 Architectural gate: no Events state vocabulary or rules (SC-004) (WP08)

### Dependencies

Depends on WP07 and WP04. T038 and T041 moved to WP18, T039 and T040 to WP05 (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D).

---

## Work Package WP09: Absence means none (Priority: P0)

**Goal**: Core holds no work-package lifecycle of its own. A definition without one has no Work Packages; one that moves Work Packages without a lifecycle is refused.
**Independent Test**: A Mission Type without Work Packages runs to its end. A type with `work_package_moves` but no lifecycle is refused at supply. Every Work Package command on a Mission without Work Packages refuses `MISSION_HAS_NO_WORK_PACKAGES` (SC-005).
**Prompt**: `tasks/WP09-absence-means-none.md`
**Requirement Refs**: FR-005, SC-005

### Included Subtasks

T044 Delete Core's incumbent lifecycle and its readers (WP09)
T045 Refuse a definition that moves Work Packages without a lifecycle (WP09)
T046 A named refusal wherever a lifecycle was assumed (WP09)
T047 Remove the incumbent machine in `wp_state.py` (WP09)
T048 Tests: no Work Packages, insufficient definition, legacy tests rewritten (WP09)

### Dependencies

Depends on WP01, WP03 and WP08.

---

## Work Package WP10: Work Packages from any authored step (Priority: P0)

**Goal**: The Work Package files plus `finalize-tasks` work from any step of a Mission whose definition authors a lifecycle. Work Packages start in the lifecycle's initial state.
**Independent Test**: In a research-inquiry Mission at `frame-question`, `finalize-tasks` creates WP01 in `proposed`, and `next` then hands out `investigate`.
**Prompt**: `tasks/WP10-work-packages-from-any-step.md`
**Requirement Refs**: FR-015

### Included Subtasks

T049 Remove step-name gates from Work Package finalization (WP10)
T050 Seed Work Packages in the lifecycle's initial state (WP10)
T051 Lanes for Work Packages that own no code (WP10)
T052 `next` after finalization from a non-`tasks` step (WP10)
T053 Finalization tests from any step (WP10)

### Dependencies

Depends on WP05, WP09 and WP15 (the finalize leg's `WPCreated` and `TasksCompleted` go through WP15's Mission-level route).

---

## Work Package WP11: Notices for what Core records but does not act on (Priority: P2)

**Goal**: Supply names every recorded-but-unexecuted semantic, and a forced rollback names the guards it skipped.
**Independent Test**: Supplying research-inquiry prints a notice for each of: edge events, terminal outcomes, `limits.network`, and the read-only repository. A forced rollback lists the guards it did not evaluate (SC-003).
**Prompt**: `tasks/WP11-notices.md`
**Requirement Refs**: FR-008, SC-003

### Included Subtasks

T054 Compute supply notices from the recorded definition (WP11)
T055 Print notices from `mission-type add` and `init` (WP11)
T056 Name the guards a forced rollback skipped (WP11)
T057 Notice tests (SC-003) (WP11)

### Dependencies

Depends on WP03 and WP04.

---

## Work Package WP12: Release notes, upgrade guide and docs (Priority: P1)

**Goal**: The release candidate's notes say plainly what changed, that every pre-S1b Mission is refused, and the route to finish or close one.
**Independent Test**: The docs gates and the terminology guard pass. The upgrade guide names the route and the service requirement.
**Prompt**: `tasks/WP12-release-notes-and-docs.md`
**Requirement Refs**: FR-010

### Included Subtasks

T058 Upgrade guide: Events 13, close-and-keep, services, grants (WP12)
T059 Changelog fragments (WP12)
T060 Architecture doc and CLAUDE.md sections (WP12)
T061 Terminology and docs gates (WP12)
T066 Align remaining D-6 wording in docs; issue dispositions (WP12)

### Dependencies

Depends on WP07, WP09, WP10, WP11, WP15 and WP17.

---

## Work Package WP13: Research-inquiry journey and specimen matrix (Priority: P0)

**Goal**: Demonstrate S1b-α on the real specimen, with negative cases and the software-dev control.
**Independent Test**: The acceptance tests pass on the released Open Packs 0.5.0 specimen, and the matrix shows no refusal before `end`.
**Prompt**: `tasks/WP13-research-inquiry-journey.md`
**Requirement Refs**: FR-011, NFR-001, NFR-003, SC-001

### Included Subtasks

T062 Research-inquiry acceptance journey (SC-001) (WP13)
T063 Negative journeys (NFR-001) (WP13)
T064 Software-dev control journey (NFR-003) (WP13)
T065 Run the specimen matrix and record the result (WP13)

### Dependencies

Depends on WP04, WP07, WP10 and WP11.

---

## Work Package WP14: Charter and ADR amendment, services own status ledgers (Priority: P0)

**Goal**: Amend the charter, with the Operator's approved wording, and ADR 2026-10-29-1, so the Events work packages don't contradict governance (analysis C1 and C2).
**Independent Test**: The charter text matches the approved wording, and the terminology and docs gates pass.
**Prompt**: `tasks/WP14-charter-and-adr-amendment.md`
**Requirement Refs**: FR-001, C-008

### Included Subtasks

T067 Charter amendment (approved wording) (WP14)
T068 ADR 2026-10-29-1 amendment superseding D-6 (WP14)
T069 AGENTS.md alignment and gates (WP14)

### Dependencies

None. WP05 depends on it.

---

## Work Package WP15: Mission-level rows through the Events services (Priority: P0)

**Goal**: A Mission's own progression rows are written and read only through the Events clients (#402), and the progression guarantees are kept.
**Independent Test**: `next` rows arrive through the client with the frozen definition, and a fresh checkout replays the run through the read client.
**Prompt**: `tasks/WP15-mission-level-rows-through-services.md`
**Requirement Refs**: FR-001, C-008
**External gate**: the joint Events 13.0.0 release, including #402.

### Included Subtasks

T070 Mission-level rows through the write client (WP15)
T071 Mission creation through the client (WP15)
T072 Mission-level reads and replay through the read client (WP15)
T073 Mission-level row tests (WP15)
T090 Retire `MissionNextInvoked` and `ProjectInitialized` (WP15)

### Dependencies

Depends on WP05 and WP06. WP07 depends on this WP: its `MissionCreated` write at create is the only write that starts a ledger, so it lands before WP07's `MISSION_LEDGER_NOT_FOUND` refusal (Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70).

---

## Work Package WP16: Lifecycle transitions record their actions (Priority: P0)

**Goal**: Core supplies a lifecycle whose edges carry `on_transition` actions, records them with the definition, and executes none of them; supply names each.
**Independent Test**: The released Open Packs v0.5.0 software-dev supplies unmodified. A `tmp_path` pack with one action of each kind is recorded in order; a malformed action is refused; supply prints `TRANSITION_ACTION_RECORDED`; a move across the edge runs nothing.
**Prompt**: `tasks/WP16-transition-actions-recorded.md`
**Requirement Refs**: FR-016, FR-008, SC-006

### Included Subtasks

T074 Read and record `on_transition` (WP16)
T075 The served path keeps the actions (WP16)
T076 The `TRANSITION_ACTION_RECORDED` notice (WP16)
T077 Transition-action tests (WP16)

### Dependencies

Depends on WP11. No external gate. WP01 depends on it.

---

## Work Package WP17: Charter rc.12: authority on edges and steps (Priority: P1)

**Goal**: Core consumes Charter rc.12 and applies an edge's `authority` and a step's `role` per ADR-0097 decision 5 and Keystone D7, through a resolver port with no resolver shipped.
**Independent Test**: A move across an `authority: operator` edge is admitted as asserted with no source, decided by a test resolver when one is registered, refused `AUTHORITY_NOT_HELD` with nothing written when a test resolver answers "does not hold" (forced or not), and admitted as asserted with the notice `AUTHORITY_SOURCE_UNAVAILABLE` for a source with no resolver; an edge without `authority` is unaffected.
**Prompt**: `tasks/WP17-charter-rc12-authority-on-edges.md`
**Requirement Refs**: FR-017, FR-018, C-003, NFR-001, SC-006

### Included Subtasks

T078 The Charter client to 0.2.0rc12 (WP17)
T015 Charter service pin to `service-v0.1.0-rc.12` (moved from WP05) (WP17)
T079 The vendored packs fixtures to rc.7 (WP17)
T080 Read `authority` on a transition (WP17)
T081 The authority source and the resolver port (WP17)
T082 Enforce authority at the four status doors (WP17)
T083 Step `role` where Core performs a step (WP17)
T084 Authority tests (WP17)

### Dependencies

Depends on WP16 (both edit the transition reader and the served lifecycle). No Events gate. WP05 depends on it, because both edit `pyproject.toml` and `uv.lock`. T015 moved here from WP05 because the service pin needs no Events 13 and sits with the client pin.

---

## Work Package WP18: Events 12 vocabulary prep, ahead of the pin bump (Priority: P0)

**Goal**: Remove the Events imports that 13.0.0 deletes and that are behaviour-preserving to remove on 12, so WP05's pin bump lands green.
**Independent Test**: On Events 12, the existing tests pass unchanged (save those that asserted the Events import); `status_lanes.py` and `index_fold.py` import nothing from `spec_kitty_events`; nothing imports `zeitgeist_attrs`; the reopen-pair and force-rule tests pass.
**Prompt**: `tasks/WP18-events12-vocabulary-prep.md`
**Requirement Refs**: FR-003, FR-009

### Included Subtasks

T038 Core-local state constants replace Events `Lane` (WP18)
T041 The decision-point reopen pair defined in Core; force-rule test (WP18)
T086 Retire the zeitgeist bound (#8581 item 1) (WP18)

### Dependencies

Depends on WP17 (approved; its lane carries every approved lane). No external gate: it can start now. WP05 depends on it (Operator ruling "Prep WP now + fold into WP05", 26 Dec 2026, Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D).

---

## Sequencing

```mermaid
flowchart LR
  WP14 --> WP05
  WP04 --> WP05
  WP11 --> WP16 --> WP01
  WP16 --> WP17 --> WP05
  WP17 --> WP18 --> WP05
  WP17 --> WP12
  WP01 --> WP05 --> WP06 --> WP15 --> WP07 --> WP08 --> WP09 --> WP10
  WP02 --> WP04
  WP03 --> WP04 --> WP08
  WP03 --> WP09
  WP01 --> WP09
  WP03 --> WP11
  WP04 --> WP11
  WP05 --> WP15
  WP15 --> WP10
  WP07 & WP09 & WP10 & WP11 & WP15 --> WP12
  WP04 & WP07 & WP10 & WP11 & WP15 --> WP13
```

MVP: WP02, WP03 and WP04 (asset guards under a grant) can land before the Events gate lifts. The research-inquiry run (WP13) needs everything else.
