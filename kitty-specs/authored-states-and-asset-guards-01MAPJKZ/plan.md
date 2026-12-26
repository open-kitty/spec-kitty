# Implementation Plan: Authored states and asset guards (S1b-α)

**Branch**: `kitty/mission-authored-states-and-asset-guards-01MAPJKZ`, landing on `feat/authored-states-and-asset-guards`, then a PR to `main` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md`

## Summary

S1b-α lets Core run a work-package lifecycle it did not know in advance, under the state names its author chose, and the pack guard code the project allowed to run:
- Status rows move to Events 13 (`lane.transitioned.v2`, with `definition`). They are written through the Events write service, via its released client.
- Missions with Events 12 rows are refused by name, closed and kept.
- Core's built-in incumbent lifecycle is deleted, because a definition without a lifecycle has none.
- Any authored step can create Work Packages.
- `asset:` guards run under Charter's released guard/1 interface, only where the project has granted their pack execution. Each guard outcome is reported as one of four, kept apart.

Two releases on 26 Dec widened α (Operator rulings, 26 Dec 2026):
- `on_transition` actions on a lifecycle edge are recorded, not executed (FR-016); execution is S4's.
- Charter rc.12: an edge's `authority` and a step's `role` are applied at the move, against the activation's authority source through a resolver port with no resolver shipped (FR-017, FR-018). The record on rows is written when Core adopts Events 13.0.0, which carries spec-kitty-events #429 (FR-019, WP05).

The demonstration target is research-inquiry (Open Packs `packs/analysis-research`). S1b-β, a second Mission, follows with generic step execution, independent progression and Work Package cancellation (spec, "Moved to S1b-β").

Planning rulings (Operator, 25 Dec 2026), each recorded as a Decision Moment:

| Decision | Ruling | Decision Moment |
|---|---|---|
| Asset trust | Granted in the project for every pack, Charter-served included; four outcomes kept apart (Architect ruling 21 Dec §3) | 01MAQ8GM7J4SYNS2RZWYRC04YZ |
| Work Package creation | Generic `finalize-tasks` from any authored step; the pack's guidance names it (Open Packs #507) | 01MAQ8GQ5DNTMH7QM6CN9CBEGG |
| Slice shape | Split: this Mission is S1b-α; S1b-β follows; the release candidate waits for both | 01MAQ8GS5EB8686Q97H7MN4SK3 |
| Write route | Through the Events write service via its released client; Core's direct writes retired | 01MAQ8GV65419AA7GFK3SQ01Q4 |
| Read route | Through the Events read service via its released client, in this Mission; Core parses no status log | 01MAQ93ANZXV38N132XNQ5M67K |
| Transition actions (26 Dec) | Record, don't execute: `on_transition` accepted and recorded; execution is S4 (WP16) | 01MARNKGS9YAJR4JMPRTN23ZGD |
| Charter rc.12 (26 Dec) | Take rc.12 now: client 0.2.0rc12, packs contract rc.7, service rc.12; authority applied per ADR-0097 d5 (WP17) | 01MARNKS01TWY42JTRY1GEGD1V |
| Authority source (26 Dec) | Port, no resolver: a named source with no resolver for its URI scheme is unavailable | 01MARNKWJJGMX9DCW8A5HH0S5V |
| Unavailable authority (26 Dec) | Never block for now: an unqueryable source or a down provider is reported, the move goes through as asserted; `AUTHORITY_NOT_HELD` only from a resolver, live with the first real one (transitional departure from ADR-0097 d5 / Keystone D7) | 01MARP9T6N420K2ANDKEMJ41ED |
| Force and authority (26 Dec) | Force doesn't bypass authority (WP17 T082) | 01MARP9XKE14B02Z3YSTZFY29G |
| Authority record (26 Dec) | Ask Events for a field (spec-kitty-events #429, in 13.0.0); enforced by WP17, recorded by WP05 when it adopts 13.0.0 | 01MARNM05GCCZFW2KV7F85Q561 |
| Events 13 sequencing (26 Dec) | Prep WP now + fold into WP05: WP18 (T038, T041, the zeitgeist bound) lands on Events 12; WP05 takes T039, T040 and the Events 13 payload builders so its pin bump lands green (IC-13) | 01MASGBG66E2PQ8TDJQJJKMH5D |
| Read-service launcher (26 Dec) | Ask Events for 13.0.0: spec-kitty-events #434, a launcher contract mirroring the write service's; an external gate item | 01MASGBMSBMAQ1QH8EZ0ZQ6K70 |
| Served actor basis (26 Dec) | Use the one Events offers: `{tool, role, profile}`; review independence read through the service has no model (FR-020) | 01MASGBS5MJAZFXC1VDHY892CD |
| ~~Closed-Mission discriminator (26 Dec)~~ | **Superseded** by 01MASHVV1J2M2XNFXT3SX6YT70: ~~`meta.json` marker `status_ledger: "events-13"`; `MISSION_CLOSED_EVENTS_12` / `MISSION_LEDGER_MISSING`~~ | 01MASGBXV8RNGBYRT2MYCZR486 |
| Closed Missions, one code (26 Dec) | Adopt one-code design: before any status read or write, no ledger in the service (`404`), `EVENTS_12_LOG` or `ledger: events_12` → `MISSION_LEDGER_NOT_FOUND`, nothing written, message names both routes; only `agent mission create` starts a ledger; a `404` never reads as empty; the refusal lands with or after WP15's create-time write (WP07 depends on WP15). No marker, no discriminator | 01MASHVV1J2M2XNFXT3SX6YT70 |
| `MissionNextInvoked` (26 Dec) | Retire it (WP15) | 01MASGC2E0CR4T75DPBNMESCCK |
| `ProjectInitialized` (26 Dec) | Retire it, with its `.kittify/canonical-events.jsonl` write and that file's readers (WP15) | 01MASGC7MC7G20RYWWD1AMAYW4 |

## Technical Context

**Language/Version**: Python 3.11+ (Core). The Events write service runs as its pinned build: a native binary where one exists for the host, otherwise the jar on Java 25 (CLAUDE.md, "Events services").
**Primary Dependencies**:
- `spec-kitty-events>=13,<14`, from core's release index.
- The Events write-service client (`openkitty-events-mission-write-client`, Events #405), at the release that ships with `service-v*`.
- The write-service pin `pins/write-service.source.yaml`.
- `openkitty-charter-client==0.2.0rc12` and `pins/charter-service.source.yaml` at `service-v0.1.0-rc.12` (main pins rc10). Both were released on 26 Dec at 96419b4, and the client wheel is on core's release index. They are pinned in IC-11 (WP17), which needs no Events gate.
- Charter's released guard/1 interface and the lifecycle schema (`contract-packs-v0.1.0-rc.7`; its interfaces are byte-identical to rc.6), vendored as test fixtures, not as a runtime dependency.
- typer, rich and ruamel.yaml, as today.

**Storage**:
- Files.
- `kitty-specs/<mission>/status.events.jsonl`, written only by the Events write service.
- The recorded definition `kitty-specs/<mission>/mission-type/`, which gains `assets/` and the execution grant in `provenance.yaml` under its fingerprint.

**Testing**:
- pytest, with acceptance-first where it gives feedback, at the public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`).
- Contract tests against the vendored guard/1 schemas and the Events 13 package.
- The research-inquiry specimen matrix (FR-011) re-run at each work package.
- Blast radius per CLAUDE.md test policy, never the whole suite.

**Target Platform**: Linux and macOS. Windows only for the guard runner's process-group handling (`ci-windows.yml`, enrolled path-filtered tests).
**Project Type**: single. The `src/` packages `runtime`, `mission_runtime`, `specify_cli` and `kernel`.
**Performance Goals**: an asset guard is stopped within `limits.timeout_seconds + 2 s` (NFR-002); the default limit is 30 s.
**Constraints**:
- C-001: implementation is gated on the joint Events 13.0.0 release (#404 launcher, #405 clients, #411 read fields, #434 read-service launcher contract) and on every maintained reader being on 13; the unmaintained SaaS is out of scope. WP18 is the one exception: it lands on Events 12 and is behaviour-preserving (IC-13).
- C-003: the packs contract is Charter `contract-packs-v0.1.0-rc.7`; the client and service pins are rc.12.
- C-009: executing `on_transition` actions and the undertaking-cancellation authority rule are S4's.
- C-004: no Mission-Type-specific rule.
- C-007: no compatibility reader for closed Missions.
- The layer rule `kernel <- {runtime, mission_runtime} <- specify_cli`.
- ruff, mypy and `ruff format` must be clean.
- Complexity ≤ 15.

**Scale/Scope**: the change cuts across status writing and reading.
- About 50 Events import lines and about 545 `Lane.X` uses (most stay until S4/S1b-β; see IC-03).
- About 740 test files touch status logs, and about 265 of them write raw rows (IC-01 handles this through one row factory).
- All 866 status logs in this repository's `kitty-specs/` are Events 12. This Mission is itself driven by the released rc9 instrument, not by the product under test.

## Charter Check

Charter: `.kittify/charter/charter.md`. It is read directly; no Charter provider is established in this repository.

| Gate | Status |
|---|---|
| Single canonical authority | Pass. The recorded lifecycle is the only lifecycle (FR-005 deletes the incumbent). Events records; Core decides legality; there is no second writer (the service is the one writer, FR-001). |
| Architectural alignment / Wayfinder | Pass. ADR-0007, the Architect rulings of 21 Dec (§3 trust) and the 25 Dec direction (§3.2, §3.7) are applied. §3.1, §3.3 and §3.4 are scheduled in S1b-β (spec). |
| ATDD-first, purpose before proxy (DIRECTIVE_056) | Pass. Acceptance at public entry points; no coverage-only tests; the negative cases listed in NFR-001 are kept. |
| Terminology (Mission, not feature; name the sense of primary/merge/routing) | Pass. To watch: `feature_slug` fields stay only where the Events schema names them. |
| Supply-chain (DIRECTIVE_051) | Pending. The dependency changes are `spec-kitty-events` 13, the write-service client, the write-service pin and the Charter client rc.12. Each is resolved from core's release index or a pinned, digest-verified service release. No new third-party package. The checks are recorded in research R-6, and the adversarial pass is deferred to the pin work package, when the artifacts exist. |
| NO_FULL_HEAVY_SUITES_IN_MISSION | Pass. The targeted architectural gates are named per concern. |
| Operator merges; draft PR first | Pass. One PR from `feat/authored-states-and-asset-guards` to `main`. |

No violations need justification.

## Project Structure

### Documentation (this mission)

```
kitty-specs/authored-states-and-asset-guards-01MAPJKZ/
├── spec.md
├── plan.md              # this file
├── research.md          # R-1..R-8, decisions and open items
├── data-model.md        # row, grant, guard outcome, execution facts
├── quickstart.md        # the research-inquiry journey on this Core
├── contracts/           # guard-runner.md, status-row.md, cli.md
├── decisions/           # Decision Moments (specify and plan)
└── tasks.md             # /spec-kitty.tasks (not yet)
```

### Source Code (repository root)

```
src/runtime/next/
  lifecycle_definition.py      # remove Events-12 recordability, LegacyLifecycle, legacy_*; asset guard loading
  mission_definition.py        # carry assets/ and the execution grant under the fingerprint
  decision.py, runtime_bridge*.py, prompt_builder.py   # callers of the deleted legacy reading: refuse by name
src/specify_cli/status/
  models.py, emit.py, transition_pipeline.py, store.py, reducer.py, wire_payload.py
                                # definition on rows; write through the client; MISSION_LEDGER_NOT_FOUND refusal
  guards/ (evaluation.py, context.py, builtins.py, asset_runner.py [new])
  status_lanes.py, transitions.py  # drop Events vocabulary imports
src/specify_cli/services/       # write-service launcher binding (#6195) and client
src/specify_cli/cli/commands/
  mission_type.py, init.py     # --trust-assets; grant for Charter-served packs; supply notices
  agent/tasks*.py, mission finalize-tasks   # generic Work Package creation
src/specify_cli/decisions/index_fold.py      # the reopen pair, local (FR-009)
src/kernel/ (process helper)   # the process-group timeout helper, hoisted from review/pre_review_gate.py
pins/write-service.source.yaml, pyproject.toml, uv.lock
docs/guides/how-to/installation/upgrade-to-4-0.md, docs/architecture/definition-driven-execution.md
docs/changelog/unreleased/
tests/_support/mission_definition.py + fixtures/open_packs/<new sha>/   # re-pin
```

**Structure Decision**: single project. The changes follow the existing packages: no new top-level package, and no new layer edge. The asset runner lives under `status/guards/`, and the process helper in `kernel/`.

## Complexity Tracking

None. The Charter Check has no violations.

## Implementation Concern Map

### IC-01: Fixture re-pin and the row factory

- **Purpose**: give the test suite definitions that author lifecycles, and one way to make Events 13 rows, before anything is deleted.
- **Relevant requirements**: FR-011, FR-005 (prerequisite), FR-001.
- **Affected surfaces**:
  - `tests/_support/mission_definition.py` and `tests/_support/fixtures/open_packs/<sha>`: the released Open Packs 0.5.0 (not released as of 25 Dec; it must carry #511 with the generic parameter names), whose foundation software-dev authors `work-package`, plus `packs/analysis-research`.
  - A shared test factory for definition-bearing rows.
  - Tests that write raw rows move to it.
- **Sequencing/depends-on**: the Open Packs 0.5.0 release. It can start before C-001 lifts, because it is a test-only change against the 12 package.
- **Risks**:
  - The size of the raw-row rewrite.
  - The pinned research-inquiry guards don't speak guard/1 until #507. The matrix then records them as unavailable, not as a pass.

### IC-02: Events 13 rows, written through the service

- **Purpose**: every work-package row carries `definition` and authored names, and is written by the Events write service.
- **Relevant requirements**: FR-001, FR-002, FR-010.
- **Affected surfaces**:
  - `status/models.py` (`StatusEvent.definition`, open state names, `from_lane: null` for a first row).
  - `emit.build_status_event` and the `definition` mapping `(lifecycle.id, mission type id, sha256 digest)` (R-2).
  - `transition_pipeline`; `coordination/status_transition.py`.
  - `store.append_events*`, replaced by the client call.
  - The launcher binding of the EventBridge (#6195).
  - `pins/write-service.source.yaml`, `pyproject.toml` and `uv.lock`.
  - The CLAUDE.md note on the write-service pin.
- **Sequencing/depends-on**: IC-01; C-001.
- **Risks**:
  - The write launcher contract is settled (`contracts/mission-write/LAUNCHER.md`: `serve --root <main working tree> --state-dir <gcd>/spec-kitty-write-service`; `RequestContext` is `{actor}` only, closed; the Mission is the path id). The read service has no launcher contract yet: Events is asked for one in 13.0.0 (spec-kitty-events #434, Decision Moment 01MASGBMSBMAQ1QH8EZ0ZQ6K70).
  - Java 25 or a native build on user machines.
  - Core does no git work for status (spec C-008): no commit, placement or merge of status ledgers.

### Note: Events owns persistence (spec C-008)

The service owns where ledgers live and how history persists, including to a fresh clone. Core retires its git handling of status:
- the commit of `status.events.jsonl` after each move;
- the committed-log guard (`status_surface_guard`, the commit door's lost-events check);
- the status-log merge driver;
- placement on the coordination branch.

Core identifies a ledger by `mission_id`. The Events 13.0.0 follow-up to #416 addresses both contracts by `mission_id` (write `RequestContext {actor}`, Mission in the path; reads with no location parameter), and `--storage-dir` defaults to a service-owned folder under the root. Owned checkouts anywhere then need nothing special. Continuity is required. A separate ledger worktree is opt-in and documented by Events (#419); Core neither selects nor requires it. Portability depends on the arrangement: the 13.0.0 default keeps the ledgers in the repository, and the user's own commits may carry them. That is a property of the arrangement: Core never stages or commits them, and S6 claims no portability from it. Owned checkouts write through the clients by `mission_id`, independent of any location check. Demonstrated in S6: recovery through the clients from a fresh clone against the same history, including an independently located owned checkout.

The coordination branch keeps its other lifecycle surfaces (notes, trace, issue matrix). Whether it is still needed once status leaves git is S1b-β/S4's question.

### Note: ADR 2026-10-29-1 D-6 is retired

`services/policies.py` scopes both services to the git common dir and refuses to launch the read service. The charter (about line 427) and AGENTS.md say the same. The 25 Dec rulings supersede this: a configured root, no git, and services-only reads.
- WP05 changes the launch policies.
- WP12 changes the wording; the charter edit is confirmed by the Operator.
- Issue dispositions:
  - #6195: closed by S1b-α;
  - #6608 and #3893: commented on and retargeted;
  - #6609 and #6676: already closed as overtaken (Operator, 25 Dec).

### IC-08: Status reads through the read service

- **Purpose**: every status read goes through the Events mission-status read service and its client:
  - current state per Work Package: `GET /missions/{id}`;
  - history and anomalies: `/missions/{id}/work-packages/{wp}/history`;
  - Mission history.
  Core parses no status log.
- **Relevant requirements**: FR-001 (read half), FR-004, research R-3.
- **Affected surfaces**:
  - `status/store.py` reads, `reducer`/`materialize`, `read_surface.resolve_status_read`, `lane_reader`;
  - the raw readers listed under IC-03;
  - review range, approval stamps and windows (`policyMetadata`);
  - consolidation and acceptance reads, which change source but keep their rules until S4;
  - the read-client pin.
  Mapping (26 Dec, Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70, superseding 01MASGBXV8RNGBYRT2MYCZR486):
  - one code. The services never read `kitty-specs/`, so a Mission made before S1b answers `404 not_found`, exactly as a Mission made on this Core whose `kitty-events/` storage is not in this checkout does. Core does not tell them apart: `404 not_found` → `MISSION_LEDGER_NOT_FOUND`, whose message names both routes;
  - 422 `EVENTS_12_LOG` on the history routes, or the overview's `ledger: events_12` (answered 200), only from storage edited by hand → `MISSION_LEDGER_NOT_FOUND` too;
  - the seam reports `404` as a typed not-found, never as an empty `MissionOverview` or zero Work Packages (a contract line with a negative test, WP06);
  - the read happens before any status read or write, so a refused Mission is never written: the write service creates a ledger on its first write (spec-kitty-events `contracts/mission-write/LAUNCHER.md:67`), and this read-before-write guard is what keeps a stray write from forking a new ledger. Only `agent mission create` starts a ledger (WP15's `MissionCreated` write);
  - a served `discontinuous` anomaly → `STATUS_LOG_DISCONTINUOUS`; the other seven anomaly reasons are rendered by name, not as discontinuity.
  - The served actor is `{tool, role, profile}` with no model: review independence read through the service compares on that basis (FR-020, Decision Moment 01MASGBS5MJAZFXC1VDHY892CD).
  - Every route takes `mission_id` alone; there is no `missionDirectory`. Reaching the read service follows the launcher contract Events is asked for (spec-kitty-events #434).
- **Sequencing/depends-on**: IC-02. Gated on the read API serving `evidence`, `review_ref`, the full `review_result` and `execution_mode` (spec-kitty-events #411, filed 25 Dec).
- **Risks**:
  - The largest read-side blast radius in the Mission.
  - Latency of a service round trip on hot paths (`next`, the board): read the Mission once per operation.
  - Fresh-clone reads need the service running over the checkout.

### IC-09: Mission-level rows through the services

- **Purpose**: a Mission's own progression rows (creation, run, step, decision) go through the Events clients under #402. Core keeps no direct history writer (Decision Moment 01MAQGSNWJHDT4FST18ME3T1TM).
- **Relevant requirements**: FR-001, C-008.
- **Affected surfaces**: `runtime/next/progression_record.py`, `next_invocation_lifecycle.py`, the Mission-created writer, and the replay source.
- **Sequencing/depends-on**: IC-02 and IC-08. Gated on #402 in 13.0.0.
- **Risks**: keeping the record-before-journal guarantee under client failures.

### IC-03: Refusal of closed Missions, and Events vocabulary removed

- **Purpose**: a Mission the Events services hold no ledger for (made before S1b, or its `kitty-events/` storage absent from this checkout) is refused by name, `MISSION_LEDGER_NOT_FOUND`, on every status read and write, before anything is written (Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). Core imports no Events state vocabulary or rule.
- **Relevant requirements**: FR-003, FR-004, FR-009, C-007, SC-002, SC-004.
- **Affected surfaces**:
  - One refusal helper (FR-004): every status door reads the Mission through the seam first and maps `404` / `EVENTS_12_LOG` / `ledger: events_12` to `MISSION_LEDGER_NOT_FOUND`, rendered with both routes. No marker, no file stat, no legacy-file hint.
  - The raw readers (`read_events_lenient`, `event_log_merge`, `status/validate.py`, the doctor, `board_status`, `claim_commit`, `bookkeeping_projection`, `status_surface_guard`).
  - `status_lanes.py`, `transitions.ALLOWED_TRANSITIONS`, `tasks_transition_core` (`_wire_contract_allows_force_free`, `_events_records_unforced`) and `lifecycle_definition` (`_RECORDABLE_*`, `LifecycleNotRecordableError`).
  - `decisions/index_fold.py`: the local reopen pair.
  - The status backfill migrations, retired.
  - An architectural gate for SC-004.
- **Sequencing/depends-on**: IC-02; and IC-09's create-time `MissionCreated` write (WP15). Land together: the refusal must not ship before create writes the first row, or every new Mission would be refused (WP07 depends on WP15).
- **Risks**:
  - Consolidation and acceptance keep comparing the strings `approved`, `done` and `canceled` until S4. They become Core-local constants, not Events imports.
  - Tests that read this repository's real `kitty-specs/` logs.
- **Split (26 Dec, Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D):** the parts Events 13 breaks at import move ahead of the pin bump. `status_lanes.py`'s constants and the local reopen pair go to IC-13 (WP18); `transitions.ALLOWED_TRANSITIONS`, `tasks_transition_core`'s Events checks, `lifecycle_definition`'s Events 12 recordability (`diary.Lane` at `:73`, `validate_transition` at `:152`) and the `doing` alias go with the pin bump (WP05). WP08 keeps the retired migrations and the SC-004 gate.

### IC-13: Events 12 vocabulary prep, ahead of the pin bump

- **Purpose**: let IC-02's pin bump land green. On Events 13 `status.Lane`, `diary.Lane`, `validate_transition`, `DECISION_POINT_TERMINAL_REOPEN` and `zeitgeist_attrs` are gone, and Core imports them, some at module level (readiness audit B1, verified against the #428 package). The parts that are behaviour-preserving on Events 12 land first, in WP18.
- **Relevant requirements**: FR-003, FR-009.
- **Affected surfaces**:
  - `status_lanes.py`: Core-local state constants replace `spec_kitty_events.status.Lane` (T038);
  - `decisions/index_fold.py`: a Core-local reopen pair replaces `DECISION_POINT_TERMINAL_REOPEN` (T041), with `decisions/service.py` and the merge driver pointed at it;
  - `status/lifecycle_events.py`: the zeitgeist byte bound and the email-length degrade are retired (#8581 item 1; T086).
- **Sequencing/depends-on**: none beyond approved work (WP18 depends on WP17, whose lane carries every approved lane). No external gate. IC-02 (WP05) depends on it.
- **Folded into IC-02 instead** (not behaviour-preserving on Events 12, so they go with the bump): `validate_transition` and the Events 12 recordability (T039), the `doing` alias (T040), and the Events 13 payload builders: `mission_id` and `definition` on `MissionCreated`, `WPCreated`, `MissionReopened`, `FollowUpRecorded` and `ReviewerSelfApproval`, and `DecisionPointResolved` written for `resolved` only, with deferral and cancellation as their own rows.

### IC-04: Absence means none

- **Purpose**: delete Core's incumbent lifecycle.
  - A definition without a `work_package_lifecycle` has no Work Packages.
  - A definition that declares moves without one is refused at supply.
  - Every caller that assumed a lifecycle refuses with a named "this Mission has no Work Packages" code.
- **Relevant requirements**: FR-005, SC-005.
- **Affected surfaces**:
  - In `lifecycle_definition.py`: `LegacyLifecycle`, `legacy_interpretation`, `_incumbent_lifecycle`, `legacy_step_work`, `INCUMBENT_STEP_IDS`, `mission_work(None)` and the incumbent fallbacks in `decision.mission_work_for/at`.
  - The callers that need a lifecycle (research list Q4): `transitions.validate_transition`, `emit._resolve_work_package_lifecycle`, `transition_pipeline`, `tasks_transition_core._decided_by`, `lanes/recovery`, `_refuse_undeclared_withdrawal`, `decision_mapping._legacy_work`, `runtime_bridge_guards._no_definition_work`, `code_producing()`.
  - `status/wp_state.py`'s incumbent machine.
- **Sequencing/depends-on**: IC-01 (fixtures author lifecycles); IC-03 (vocabulary).
- **Risks**:
  - A Mission that recorded no definition at all loses its reading. It is refused, consistent with FR-004.
  - Open Packs `cave-dev` and `qa` declare `implement`/`review` steps without a lifecycle or moves. They become Missions without Work Packages; raise this upstream.
  - The `MissionWork.verb` split stays (S1b-β).

### IC-05: Work Packages from any authored step

- **Purpose**: `tasks/WP##.md` plus `finalize-tasks` work for any Mission whose definition authors a lifecycle, at whatever step it is on. Work Packages start in the lifecycle's initial state.
- **Relevant requirements**: FR-015.
- **Affected surfaces**:
  - `finalize-tasks` and its step or phase checks.
  - `lanes.json` and topology settlement.
  - The `next` refusal that holds a moving step with zero Work Packages (#8454), which stays an authored `completes_when`.
  - Status seeding at the initial state.
- **Sequencing/depends-on**: IC-02, IC-04.
- **Risks**:
  - Hidden `tasks`-step assumptions in finalize and its prompts.
  - Lanes and topology for non-code work. A Work Package that owns no code files gets a planning lane.

### IC-06: Asset guards under a project grant

- **Purpose**: run `asset:` guards under guard/1 only where the project granted execution, and report passed, failed, unavailable or unauthorised.
- **Relevant requirements**: FR-006, FR-007, NFR-001, NFR-002, C-003.
- **Affected surfaces**:
  - `lifecycle_definition._check_implementation`: the asset reference and sidecar `executable` are checked well-formed.
  - Staging and freezing copy `assets/` under the fingerprint.
  - `--trust-assets` on `mission-type add` and `init --mission-type`.
  - A project-recorded grant for a Charter-served pack and revision, plus fetching its asset payload.
  - `status/guards/asset_runner.py`: input built to `guard-1.input`, output read against `guard-1.output`, exit 0/1/2, caps, minimal env, `cwd` the recorded `assets/`.
  - `kernel` process-group timeout helper.
  - `GuardInputs` gains the generic execution facts.
- **Sequencing/depends-on**: IC-02 (moves recorded); independent of IC-04 and IC-05.
- **Risks**:
  - Running pack code with the user's privileges. There is no read-only or network sandbox; the grant is the barrier, and the fingerprinted assets are the integrity.
  - A subprocess inside the transition path while the write is pending: evaluate before the write, outside any lock (R-5).
  - The parameter names have to be agreed with the Lab (#507), R-1.

### IC-07: Notices and release notes

- **Purpose**: say what is recorded but not acted on, and what the upgrade refuses.
- **Relevant requirements**: FR-008, FR-010, US4.
- **Affected surfaces**:
  - The supply output of `mission-type add` and `init` gains a `notices` list (human and JSON): WP-edge events, terminal outcomes, `limits.network`, and read-only repository access not enforced.
  - The `move-task` forced-rollback output names the skipped guards.
  - `upgrade-to-4-0.md`, the changelog fragment and `definition-driven-execution.md`.
- **Sequencing/depends-on**: IC-03, IC-06.
- **Risks**: none beyond keeping the wording true.

### IC-10: Transition actions are recorded, not executed

- **Purpose**: Core supplies a lifecycle whose edges carry `on_transition` actions, as the released Open Packs v0.5.0 software-dev does, and executes none of them (FR-016; Decision Moment 01MARNKGS9YAJR4JMPRTN23ZGD).
- **Relevant requirements**: FR-016, FR-008, SC-006.
- **Affected surfaces**:
  - `lifecycle_definition.LIFECYCLE_TRANSITION_FIELDS` gains `on_transition`; each entry is read as exactly one of `executor_action` (with optional `config`), `run {asset, config?}` or `emit`, in authored order, and kept on the edge. A `"*"` or list `from` carries them onto every edge it expands to.
  - The Charter-served path re-emits `MissionLifecycleTransition.actions` as `on_transition` (`charter_provider.py`), so both paths record the same thing.
  - `definition_notices.notices_for` gains `TRANSITION_ACTION_RECORDED`, which WP11 planned but did not build (it waited on this ruling).
  - No move path reads the actions.
- **Sequencing/depends-on**: WP11 (the notices module). WP01's re-pin depends on it.
- **Risks**: an action naming another pack's asset (`<pack>::asset:<id>`) is recorded as authored; nothing runs it, so no grant is checked here. S4 checks the grant when it executes.

### IC-11: Authority on edges and steps (Charter rc.12)

- **Purpose**: a decision that requires an authority is taken only as ADR-0097 decision 5 and Keystone D7 allow (FR-017, FR-018; Decision Moments 01MARNKS01TWY42JTRY1GEGD1V and 01MARNKWJJGMX9DCW8A5HH0S5V).
- **Relevant requirements**: FR-017, FR-018, FR-019 (the gap), C-003, NFR-001, SC-006.
- **Affected surfaces**:
  - Pins: `openkitty-charter-client==0.2.0rc12` (pyproject `charter` extra, `uv.lock`, the compatibility record) and `pins/charter-service.source.yaml` at `service-v0.1.0-rc.12` (T015, moved here from WP05).
  - The vendored packs fixtures move to rc.7 and add `lifecycle.schema.json`.
  - `lifecycle_definition`: `authority` on a transition, a role token (the step `role` pattern; `generic` refused), carried onto every expanded edge.
  - The provider seam (`charter_provider`, `governance_provider`): read `authoritySource` from the activation within the operation's one consultation.
  - A new `specify_cli/core/authority.py`: the resolver port (`AuthorityResolver`, keyed by URI scheme), an empty registry, and one decision function with three answers: asserted (possibly with the reported notice `AUTHORITY_SOURCE_UNAVAILABLE` when a named source cannot be queried), verified, refused (`AUTHORITY_NOT_HELD`, produced only by a resolver that answers "does not hold").
  - The four status doors WP04 built (flat single, flat batch, transactional single, transactional batch), which serve `move-task`, `agent status emit` and the `agent action` moves: decide authority next to `_asset_guard_verdicts`, before any lock.
  - Step `role`: where Core performs a step, at `next`'s step transitions (`runtime_bridge_engine`) and at the moves `agent action implement/review` make for a step's `work_package_moves`. `move-task` and `agent status emit` are not step acts, so only the edge's authority applies there.
  - Output: the move's human and JSON output names the kind and basis, because the row cannot carry it yet.
- **Sequencing/depends-on**: IC-10 (both edit the transition reader and the served path). No Events gate. WP05 depends on it, because both edit `pyproject.toml` and `uv.lock`.
- **Risks**:
  - Every named source is unavailable until someone writes a resolver. Under the "Never block for now" ruling (Decision Moment 01MARP9T6N420K2ANDKEMJ41ED) the move goes through as asserted and the notice says the source could not be queried; refusals become live with the first real resolver, outside S1b-α. This departs from ADR-0097 d5 and Keystone D7 transitionally, like the provider's `report`.
  - A provider that is unavailable is not a named source that is unavailable. It keeps the seam's existing `on_unavailable` handling, and an authority move goes through as asserted with the gap stated; Core adds no new refusal. The notice names which case applies.
  - Force does not bypass authority (Decision Moment 01MARP9XKE14B02Z3YSTZFY29G); today that bites only under a test-registered resolver.
  - The actor passed to a resolver is the move's actor as stated. Core never treats that label as authority (ADR-0097 context).

### IC-12: Authority recorded on rows

- **Purpose**: record `{kind, basis, source}` on transition rows through the optional field Events 13.0.0 carries (spec-kitty-events #429; FR-019; Decision Moment 01MARNM05GCCZFW2KV7F85Q561).
- **Relevant requirements**: FR-019.
- **Affected surfaces**: the row builder and the write-client call (`emit.py`, `models.py`, `wire_payload.py`, `coordination/status_transition.py`); Mission-level step rows where #402's route carries the field (WP15).
- **Sequencing/depends-on**: folded into IC-02 (WP05), which already writes every row through the 13.0.0 client, depends on IC-11 (WP17) and sits behind the same gate (C-001). A separate work package would only edit WP05's files from outside them.
- **Risks**: none beyond IC-02's. Until 13.0.0 is adopted, the authority is enforced and shown in output, not recorded.

### Sequencing

```mermaid
flowchart LR
  IC01[IC-01 fixtures + row factory] --> IC02[IC-02 rows via service]
  IC02 --> IC08[IC-08 reads via read service]
  IC08 --> IC03[IC-03 closed Missions, vocabulary]
  IC01 --> IC04[IC-04 absence means none]
  IC03 --> IC04
  IC04 --> IC05[IC-05 WPs from any step]
  IC02 --> IC06[IC-06 asset guards + grant]
  IC03 --> IC07[IC-07 notices + release notes]
  IC06 --> IC07
  IC06 --> IC10[IC-10 transition actions recorded]
  IC10 --> IC01
  IC10 --> IC11[IC-11 authority, Charter rc.12]
  IC11 --> IC02
  IC02 --- IC12[IC-12 authority on rows, within IC-02]
  IC11 --> IC13[IC-13 Events 12 vocabulary prep]
  IC13 --> IC02
```

IC-10 needs IC-07's supply notices (WP11), which follow IC-06; it does not wait for IC-07's release notes.

The specimen matrix (FR-011) is re-run after each concern lands and its first refusal is reported.

Branch contract, restated:
- **Current branch:** `kitty/mission-authored-states-and-asset-guards-01MAPJKZ`.
- **Planning base and merge target:** `feat/authored-states-and-asset-guards`, which then goes to `main` by PR (the Operator merges).
