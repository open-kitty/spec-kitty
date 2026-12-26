---
description: "Work packages for S1b-α: authored states and asset guards"
---

# Work Packages: Authored states and asset guards (S1b-α)

**Inputs**: `kitty-specs/authored-states-and-asset-guards-01MAPJKZ/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md, decisions/)
**Prerequisites**: plan.md, spec.md, research.md

**Tests**: The spec requires acceptance evidence at public entry points (SC-001 to SC-006, NFR-001). Each work package verifies the behaviour it adds, as CLAUDE.md's test policy and DIRECTIVE_056 require. No coverage-only tests.

**Organization**: Subtasks (`Txxx`) roll up into work packages (`WPxx`). Record subtask completion with `spec-kitty agent tasks mark-status <Txxx> --status done`. The event log is the authority, so there are no boxes to tick here.

**Re-plan, 26 Dec 2026: the Events 13.0.0 full cut (Option C).** The Operator ruled that Core consumes Events only through the OpenAPI contracts and their generated clients, keeps no reducer of its own, reads the projections Events serves and interprets them, and builds no compatibility machinery (Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). The interface is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`); its §9 Core items are applied as the Core owner decided (plan, "Core-owner positions"). WP05–WP10, WP12, WP13 and WP15 are re-planned; WP and lane ids are kept. Two Core-owner decisions are, confirmed by the Core owner 26 Dec 2026: the row-set guards (§9 item 10, WP07 T097/T036) and the launch client (§9 item 16, WP05 T092).

**Guarantee review, 26 Dec 2026.** The Operator clarified that Events dropping a methodological rule does not commission Core to reproduce it (Decision Moment 01MASSAXYSRYH01CRHPMT1Q9T5), and ruled on each incumbent mechanism (plan, "Guarantee review"):
- keep one generic Core invariant, only content covered by a recorded acceptance lands, re-keyed onto the authored accepting edge and the execution grant (01MASSBTG68SMCEZDNRXAV42TP);
- keep the canceled refusals even inside an accepted tip, through a fully canceled dependency lane and on a shared lane, with the per-WP and line attribution re-keyed off state names (01MASTTDMKW2N6WMJKJYDT6YP7; "Both, keep attribution", 01MASV9YAKVJ52D6WBXNSCMFQV, superseding 01MASSD87T65KYFAC7CHP35E02); the canceled-superseded attestation is kept as an authorised annotation on the canceled Work Package ("Keep as an authorised annotation", 01MASX80TY8X3N49VD3BSHH2XX; it needs room on Events 13's annotations, C-001);
- keep review independence and owned-file evidence as interim checks until a definition declares the guard (01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1; Charter #897, Open Packs #531, 01MASSDN0Q7VZ1BD3S90NTC0B6);
- retire the rest as incumbent methodology;
- force bridges guards only, on declared edges (01MASSDEFA844XX33R5JWQA7AR);
- terminal means terminal: no move leaves `done` or `canceled`; the only reopen is an authored `approved -> planned` on operator authority (01MASVE6ABTG14NRCDNFDK1V94, narrowing 01MASTTMMYDYFRQFSMWGHN0QE3).

WP06 gains T104 to T106 and rewrites T032. WP07 T097, WP09 T047, WP12, WP13 and WP15 T072 follow. WP18's approved force test is corrected in WP06 T104, not on its lane. WP and lane ids are unchanged.

**External gates** (spec C-001; plan, Technical Context). A work package that depends on a gate must not be claimed until the gate holds:
- **Open Packs 0.5.0 released** (with open-packs#511): WP01. Holds since 26 Dec (v0.5.0, 1db6950a43).
- **An Events `v13.0.0-rc.N` with the complete interface**: the two services, the three contract bundles (`mission-write`, `mission-status`, `service-launch`) and the generated client wheels `openkitty-events-mission-write-client` and `openkitty-events-mission-status-client`, all at the rc, carrying #429 (the authority record), #432 (the contract side), #434 (the read-service launcher) and the launch split. Gates WP05 and every WP after it. Open on 26 Dec: Events' full-cut Mission (#436) is planned, nothing is released; contracts are `-SNAPSHOT`.
- **Events `v13.0.0` tagged**: WP13 T103 only (the final pins).

**Release sequence, no circular dependency.** Events `v13.0.0-rc.N` → Core integrates on the rc (WP05 → WP06 → WP15 → WP07 → WP08 → WP09 → WP10 → WP12, WP13) → Events `v13.0.0` → Core's final pins (WP13 T103). Events never depends on a Core release; Core depends only on published Events artefacts. Core's rc feedback can delay Events' final tag, which is a schedule dependency, not a cycle.

WP02, WP03, WP04, WP11, WP14, WP16, WP17 and WP18 need no Events gate (all are approved). There is no Python `spec-kitty-events` 13: Core keeps its 12.x pin only until WP08 removes the dependency, and no new code imports it.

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
| T023 | Pins: the two generated clients and both services, at the rc (no `spec-kitty-events` 13) | WP05 | |
| T024 | Launch or reach both services under #434 | WP05 | |
| T025 | Core's row model is the Events 13 request form (moved from WP05) | WP06 | |
| T026 | Write work-package rows through the seam; appends deleted (moved from WP05) | WP06 | |
| T027 | The row factory seeds through the seam; test repairs (moved from WP05) | WP06 | |
| T028 | Write-path tests (moved from WP05) | WP06 | |
| T029 | The write and read client seams and their refusal map (moved from WP06) | WP05 | |
| T030 | Snapshots from the served projections; Core's reducer deleted | WP06 | |
| T031 | `resolve_status_read` and `lane_reader` through the seam | WP06 | |
| T032 | History walks over the served history, by guarantee-review disposition; review independence (interim, hand-off gap closed) | WP06 | |
| T033 | Read-path tests | WP06 | |
| T034 | Every remaining reader of the work-package log (moved from WP07) | WP06 | |
| T035 | The single `MISSION_LEDGER_NOT_FOUND` refusal at every status door | WP07 | |
| T036 | Retire the status-log merge driver and its registration | WP07 | |
| T037 | Refusal, byte-preservation, guard and repair tests (SC-002) | WP07 | |
| T038 | Core-local state constants replace Events `Lane` (moved from WP08) | WP18 | |
| T039 | Remove Events transition rules and the Events 12 checks (moved from WP08, then WP05) | WP06 | |
| T040 | Remove the `doing` alias (moved from WP08, then WP05) | WP06 | |
| T041 | The decision-point reopen pair defined in Core; force-rule test (moved from WP08) | WP18 | [P] |
| T042 | Retire the raw-row status migrations (moved from WP08) | WP06 | |
| T043 | Architectural gate: no Events package (SC-004) | WP08 | |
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
| T058 | Upgrade guide: the Events 13 cut, close-and-keep, services, grants | WP12 | |
| T059 | Changelog fragments | WP12 | [P] |
| T060 | Architecture doc and CLAUDE.md sections | WP12 | |
| T061 | Terminology and docs gates | WP12 | |
| T062 | Research-inquiry acceptance journey (SC-001) | WP13 | |
| T063 | Negative journeys (NFR-001) | WP13 | [P] |
| T064 | Software-dev control journey (NFR-003) | WP13 | [P] |
| T065 | Run the specimen matrix and record the result | WP13 | |
| T066 | Align remaining D-6 wording in docs; carries; issue dispositions | WP12 | |
| T067 | Charter amendment (approved wording) | WP14 | |
| T068 | ADR 2026-10-29-1 amendment superseding D-6 | WP14 | |
| T069 | AGENTS.md alignment and gates | WP14 | |
| T070 | Mission-level rows through the write seam | WP15 | |
| T071 | Mission creation through the seam | WP15 | |
| T072 | Mission-level reads, replay and the decision index over the Mission history | WP15 | |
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
| T085 | Record the authority on transition rows (moved from WP05) | WP06 | |
| T086 | Retire the zeitgeist bound (#8581 item 1; moved from WP15 T071) | WP18 | |
| T087 | Mission rows built as the write client's typed variants (moved from WP05) | WP15 | |
| T089 | Core's guards know the service storage (`kitty-events/`) | WP05 | |
| T090 | Retire `MissionNextInvoked` and `ProjectInitialized`, with their readers | WP15 | |
| T091 | The service test harness (real pinned services; no folding double) | WP05 | |
| T092 | The launch client (Core-owner decision on §9 item 16, pending) | WP05 | |
| T093 | Claims, implementer and annotation deltas in the Events 13 form | WP06 | |
| T095 | Retrospective rows on the Mission route | WP15 | |
| T097 | Retire the row-set guards; delete the claim-commit lookup (§9 item 10; guarantee review) | WP07 | |
| T098 | Status-log repair in the doctor | WP07 | |
| T099 | Remove the remaining `spec_kitty_events` imports | WP08 | |
| T100 | Delete the dossier emitters | WP08 | [P] |
| T101 | Drop the `spec-kitty-events` dependency | WP08 | |
| T102 | Reconcile WP14's amendment with the full cut (ADR, charter draft, AGENTS.md) | WP12 | |
| T103 | Final pins: Events `v13.0.0`, journeys re-run | WP13 | |
| T104 | Force bridges guards only, on declared edges; terminal means terminal; correct the tests that assert otherwise (WP18's included) | WP06 | |
| T105 | Retire the incumbent methodology (lift, review-state special cases, heuristics, attestations, stamp stripping); keep canceled-content and line attribution; re-record the canceled-superseded attestation as an authorised annotation (DM 01MASX80TY8X3N49VD3BSHH2XX) | WP06 | |
| T106 | Re-key the acceptance-coverage invariant and the canceled-content attribution; review range as presentation; interim evidence over the work window | WP06 | |

Retired ids: T088 (the `meta.json` marker, Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). T094 and T096 were not used.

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

## Work Package WP05: Events 13 clients, service launchers and the client seams (Priority: P0)

**Goal**: Core can reach both Events services and talk to them only through two seams over the generated clients, with every refusal named; nothing in Core reads or writes status through them yet.
**Independent Test**: Both services launch under #434 and answer through the seams; every refusal code and anomaly maps to a named outcome; a `404` never reads as empty; `make test-fast` passes.
**Prompt**: `tasks/WP05-events13-rows-through-write-service.md`
**Requirement Refs**: C-001, C-010, FR-001, FR-010
**External gate**: Events `v13.0.0-rc.N` with the complete interface.

### Included Subtasks

T023 Pins: the two generated clients and both services, at the rc (WP05)
T024 Launch or reach both services under #434 (WP05)
T092 The launch client (§9 item 16, pending) (WP05)
T029 The write and read client seams and their refusal map (WP05)
T091 The service test harness (WP05)
T089 Core's guards know the service storage (`kitty-events/`) (WP05)

### Dependencies

Depends on WP14, WP17 and WP18 (all approved). Re-planned 26 Dec (Option C): the `spec-kitty-events>=13` pin is removed; the write cut-over (T025–T028, T085, T039, T040) moved to WP06 and the payload builders (T087) to WP15.

---

## Work Package WP06: The work-package ledger through the Events services (Priority: P0)

**Goal**: Core writes and reads work-package rows only through the seams, in the Events 13 forms, and keeps no reducer: the snapshot comes from the served projections. Core keeps only the history walks the guarantee review kept, reading the served history: the acceptance-coverage invariant (re-keyed), the review range, and the two interim checks. It retires the rest, and force bridges guards only.
**Independent Test**: A `move-task` writes a `TransitionRow` through the service; a claim writes its annotation in the same unit; the snapshot matches the served `WorkPackageState`; the kept walkers' tests pass on served history, on a lifecycle whose accepting state is not named `approved`; a forced move across an undeclared edge is refused; a hand-off approval is refused; no status door parses a status log.
**Prompt**: `tasks/WP06-status-reads-through-read-service.md`
**Requirement Refs**: C-010, FR-001, FR-002, FR-004, FR-009, FR-019, FR-020, FR-021, FR-022, FR-024, FR-025
**External gate**: Events `v13.0.0-rc.N`.

### Included Subtasks

T025 Core's row model is the Events 13 request form (WP06)
T026 Write work-package rows through the seam; appends deleted (WP06)
T093 Claims, implementer and annotation deltas in the Events 13 form (WP06)
T085 Record the authority on transition rows (WP06)
T039 Remove Events transition rules and the Events 12 checks (WP06)
T040 Remove the `doing` alias (WP06)
T030 Snapshots from the served projections; Core's reducer deleted (WP06)
T031 `resolve_status_read` and `lane_reader` through the seam (WP06)
T032 History walks over the served history, by disposition; review independence (WP06)
T104 Force bridges guards only, on declared edges (WP06)
T105 Retire the incumbent methodology (WP06)
T106 Re-key the acceptance-coverage invariant and the canceled-content attribution; review range; interim evidence window (WP06)
T034 Every remaining reader of the work-package log (WP06)
T042 Retire the raw-row status migrations (WP06)
T027 The row factory seeds through the seam; test repairs (WP06)
T028 Write-path tests (WP06)
T033 Read-path tests (WP06)

### Dependencies

Depends on WP01, WP04 and WP05. One atomic cut-over (XL): Core keeps no reducer, so the write path and the read path move together.

### Risks & Mitigations

About 116 fold call sites and 90 test files. Keep each repair behaviour-preserving; a test of an Events 12 fold rule, or of a mechanism the guarantee review retired, is deleted with its reason or pointed at a guarantee Core keeps (FR-024, FR-025). Force no longer bridges a missing edge, and no move leaves `done` or `canceled` (DM 01MASVE6ABTG14NRCDNFDK1V94): the two S1 escape routes (withdrawal, and the reopen `approved -> planned` on operator authority) are refused until a pinned definition carries Open Packs #531's edges (DM 01MASTTMMYDYFRQFSMWGHN0QE3). `CANCELED_REACHABLE_VIA_DEPENDENCY` and the shared-lane canceled-content attribution are kept, re-keyed off state names (DMs 01MASTTDMKW2N6WMJKJYDT6YP7, 01MASV9YAKVJ52D6WBXNSCMFQV); the canceled-superseded attestation is kept as an authorised annotation on the canceled Work Package ("Keep as an authorised annotation", 01MASX80TY8X3N49VD3BSHH2XX; it needs room on Events 13's annotations, C-001); a definition without `land` refuses `ACCEPTANCE_NOT_DECLARED` (DM 01MASTTH4ZTWK1D8WMW98P6M1H). Every service write carries one `Idempotency-Key` per logical write.

---

## Work Package WP07: The one-code refusal, the row-set guards and status-log repair (Priority: P0)

**Goal**: A Mission the services hold no ledger for is refused by name everywhere, before any write; the guards that protected a git-held status log are retired; the doctor repairs a torn tail through Events.
**Independent Test**: Every status door refuses `MISSION_LEDGER_NOT_FOUND` with both routes and writes nothing, the old logs' bytes unchanged (SC-002); an unparseable line is refused `STATUS_LEDGER_UNPARSEABLE`; `doctor --fix` repairs a torn tail; no Core code looks up the commit that introduced a status row.
**Prompt**: `tasks/WP07-remaining-readers-and-closed-missions.md`
**Requirement Refs**: C-007, C-008, C-010, FR-004, FR-023, NFR-001, SC-002

### Included Subtasks

T035 The single `MISSION_LEDGER_NOT_FOUND` refusal at every status door (WP07)
T097 Retire the row-set guards; delete the claim-commit lookup (§9 item 10; guarantee review) (WP07)
T036 Retire the status-log merge driver and its registration (WP07)
T098 Status-log repair in the doctor (WP07)
T037 Refusal, byte-preservation, guard and repair tests (WP07)

### Dependencies

Depends on WP06 and WP15. Land together: the refusal must not land before `agent mission create` writes the first row (WP15 T071). T034 moved to WP06.

---

## Work Package WP08: No Events package in Core (Priority: P1)

**Goal**: Core imports nothing from `spec_kitty_events` and no longer depends on it, kept so by a gate.
**Independent Test**: The gate passes, and fails when an import is planted; `uv.lock` holds no `spec-kitty-events`; the clients' boundary entries pass the drift check.
**Prompt**: `tasks/WP08-events-vocabulary-out-of-core.md`
**Requirement Refs**: C-010, FR-003, FR-010, SC-004

### Included Subtasks

T099 Remove the remaining `spec_kitty_events` imports (WP08)
T100 Delete the dossier emitters (WP08)
T101 Drop the `spec-kitty-events` dependency (WP08)
T043 Architectural gate: no Events package (SC-004) (WP08)

### Dependencies

Depends on WP07 and WP04. T042 moved to WP06 (it used the appends WP06 deletes).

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

Depends on WP06 (the work-package write path), WP09 and WP15 (the finalize leg's `WPCreated` and `TasksCompleted` go through WP15's Mission-row writer).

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

**Goal**: The release candidate's notes state every break of the Events 13 cut honestly, that every pre-S1b Mission is refused and the route to finish or close one, and governance is reconciled with the full cut.
**Independent Test**: The docs gates and the terminology guard pass. The upgrade guide names the route, the service requirement and each retired surface; the ADR and charter drafts cite Wayfinder `612f2bf` and Events ADR-0011.
**Prompt**: `tasks/WP12-release-notes-and-docs.md`
**Requirement Refs**: C-010, FR-009, FR-010, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025

### Included Subtasks

T058 Upgrade guide: the Events 13 cut, close-and-keep, services, grants (WP12)
T059 Changelog fragments (WP12)
T060 Architecture doc and CLAUDE.md sections (WP12)
T061 Terminology and docs gates (WP12)
T066 Align remaining D-6 wording in docs; carries; issue dispositions (WP12)
T102 Reconcile WP14's amendment with the full cut (WP12)

### Dependencies

Depends on WP07, WP08, WP09, WP10, WP11, WP15 and WP17. The charter wording in T102 needs the Operator's confirmation before it lands.

---

## Work Package WP13: Research-inquiry journey and specimen matrix (Priority: P0)

**Goal**: Demonstrate S1b-α on the real specimen, with negative cases and the software-dev control, against the real Events services; then move to the final Events pins.
**Independent Test**: The acceptance tests pass on the released Open Packs 0.5.0 specimen, and the matrix shows no refusal before `end`, on the rc and again on `v13.0.0`.
**Prompt**: `tasks/WP13-research-inquiry-journey.md`
**Requirement Refs**: C-001, FR-009, FR-010, FR-011, FR-024, FR-025, NFR-001, NFR-003, SC-001

### Included Subtasks

T062 Research-inquiry acceptance journey (SC-001) (WP13)
T063 Negative journeys (NFR-001) (WP13)
T064 Software-dev control journey (NFR-003) (WP13)
T065 Run the specimen matrix and record the result (WP13)
T103 Final pins: Events `v13.0.0`, journeys re-run (WP13)

### Dependencies

Depends on WP04, WP07, WP10, WP11 and WP15. T103 waits for the `v13.0.0` tag, the last step of the release sequence.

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

**Goal**: A Mission's own rows are written and read only through the seams, in Events 13's one Mission envelope, and Core folds the decision index and run replay over the served Mission history.
**Independent Test**: `next` rows arrive through the seam with `definition` and `mission_id`; a fresh checkout replays the run; the decision index rebuilds from the Mission history; Retrospective rows are on the Mission route; no Mission-level file is written or read.
**Prompt**: `tasks/WP15-mission-level-rows-through-services.md`
**Requirement Refs**: C-008, C-010, FR-001, FR-004, FR-019, FR-021, FR-022
**External gate**: Events `v13.0.0-rc.N`.

### Included Subtasks

T087 Mission rows built as the write client's typed variants (WP15)
T070 Mission-level rows through the write seam (WP15)
T071 Mission creation through the seam (WP15)
T072 Mission-level reads, replay and the decision index over the Mission history (WP15)
T095 Retrospective rows on the Mission route (WP15)
T090 Retire `MissionNextInvoked` and `ProjectInitialized`, with their readers (WP15)
T073 Mission-level row tests (WP15)

### Dependencies

Depends on WP05 and WP06. WP07 depends on this WP: its `MissionCreated` write at create is the only write that starts a ledger (Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70).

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
  WP11 --> WP16 --> WP01
  WP16 --> WP17 --> WP05
  WP17 --> WP18 --> WP05
  WP17 --> WP12
  WP05 --> WP06 --> WP15 --> WP07 --> WP08 --> WP09 --> WP10
  WP01 --> WP06
  WP04 --> WP06
  WP02 --> WP04
  WP03 --> WP04 --> WP08
  WP03 --> WP09
  WP01 --> WP09
  WP03 --> WP11
  WP04 --> WP11
  WP05 --> WP15
  WP06 --> WP10
  WP15 --> WP10
  WP07 & WP08 & WP09 & WP10 & WP11 & WP15 --> WP12
  WP04 & WP07 & WP10 & WP11 & WP15 --> WP13
  EVrc[Events v13.0.0-rc.N] -.gate.-> WP05
  EVfinal[Events v13.0.0] -.gate.-> T103[WP13 T103]
```

The Events cut is serial in Core: WP05 (seams) → WP06 (work-package ledger) → WP15 (Mission rows) → WP07 (refusal, guards, repair) → WP08 (no package). WP15 could run beside WP06 once WP05 lands, at the cost of a wider test merge; the plan keeps them serial. The final pins (WP13 T103) are the only Core step after Events' final tag.
