---
work_package_id: WP15
title: Mission-level rows through the Events services
dependencies:
- WP05
- WP06
requirement_refs:
- FR-001
- C-008
- FR-019
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T070
- T071
- T072
- T073
- T090
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: MissionNextInvoked and ProjectInitialized retired (T090; DMs 01MASGC2E0CR4T75DPBNMESCCK, 01MASGC7MC7G20RYWWD1AMAYW4); WPCreated added; zeitgeist bound moved to WP18; payload builders moved to WP05; depends on WP07 for its refusal helper; brief corrections from the audit'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70): no longer depends on WP07; WP07 depends on this WP so the MISSION_LEDGER_NOT_FOUND refusal lands with or after the create-time write; marker and discriminator references removed'
agent_profile: python-pedro
authoritative_surface: src/runtime/next/progression_record.py
create_intent:
- tests/next/test_mission_rows_through_services.py
execution_mode: code_change
model: ''
owned_files:
- src/runtime/next/progression_record.py
- src/runtime/next/next_invocation_lifecycle.py
- src/specify_cli/status/lifecycle_events.py
- src/specify_cli/decisions/emit.py
- tests/next/test_mission_rows_through_services.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP15 – Mission-level rows through the Events services

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP15 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release, now including #402 (Mission-level rows) with #418 and #411 (spec C-001; Operator ruling, Decision Moment 01MAQGSNWJHDT4FST18ME3T1TM). Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- A Mission's own progression is written only through the Events write client, under the #402 contract:
  - Mission creation;
  - run started;
  - step issued;
  - decision input requested and answered;
  - step completed;
  - run completed.

  `MissionNextInvoked` is not among them: it is retired (T090).

  It is read only through the read client (FR-001; Decision Moment 01MAQGSNWJHDT4FST18ME3T1TM).
- Core keeps no direct history writer. Direct appends to, and reads of, `kitty-specs/<m>/mission-events.jsonl` are removed (spec C-008).
- Rows no Events route takes are retired with their writers and readers, not kept beside the service (T090): `MissionNextInvoked` (Operator ruling "Retire it", 26 Dec 2026, Decision Moment 01MASGC2E0CR4T75DPBNMESCCK) and `ProjectInitialized` with its `.kittify/canonical-events.jsonl` write (Operator ruling "Retire it", 26 Dec 2026, Decision Moment 01MASGC7MC7G20RYWWD1AMAYW4).
- Mission-level rows carry `definition`: the Mission Type definition as frozen at creation, with its fingerprint (`provenance.yaml` `id` and `sha256`).
- Replay (`recorded_run_rows`, `engine.recorded_transition_target`) reads through the read client. A fresh checkout configured against the same service rebuilds its run from that history (continuity, spec C-008).
- The progression guarantees are kept: the advance's rows are recorded before the engine writes its journal and cursor, and an advance whose rows cannot be recorded does not happen (`ProgressionRecordUnwritable`).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Today.** `src/runtime/next/progression_record.py` writes the `mission_next` payloads to the committed `mission-events.jsonl` with the envelope (`type`, `timestamp`, `mission`, `payload`). `next_invocation_lifecycle.py` writes `MissionNextInvoked` (retired here, T090). Find the `MissionCreated` writer with `grep -rn "MissionCreated\|MISSION_CREATED" src`.
- **Contract.** The #402 row shapes, the previous-row precondition if Events ships it (refused rows are re-read and re-decided, never retried blindly), and `mission_id` addressing come from the released 13.0.0 contract. Read it before starting.
- **Out of scope.** The board's authority over Mission position is S1b-β's. This WP changes where rows go, not how `next` decides.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/specify_cli/core/mission_creation.py`: Mission-created row through the client (T071)
- `src/runtime/next/_internal_runtime/engine.py`: replay source (T072)
- `src/specify_cli/audit/classifiers/mission_events.py`: retire for new Missions (T072)
- `src/specify_cli/decisions/index_fold.py`: rebuild the index from the history route (T070); WP18 owns the file
- `src/specify_cli/core/mission_payload.py`: only if the route needs more than WP05's builder (T071); WP05 owns the file
- `src/specify_cli/cli/commands/init.py`, `src/specify_cli/status/locking.py`, `src/specify_cli/cli/commands/_events_tail_logs.py`, `src/kernel/event_log_append.py`, `src/specify_cli/status/store.py` (docstring): retire `ProjectInitialized` and its file's readers (T090)
- `src/specify_cli/cli/commands/next_cmd.py`, `src/specify_cli/audit/shape_registry.py`, `src/specify_cli/consolidation/drivers.py`, `src/specify_cli/lanes/consolidation.py`, `src/specify_cli/mission_v1/`: retire `MissionNextInvoked` readers (T090)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP15 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

**#402 rulings (Operator, 25 Dec, relayed from the #402 session):**
- The existing `mission_next` rows are extended, not replaced. Each gains `mission_id` (never null), `definition`, and, on the row that moves the step, from-step, to-step and the triggering event.
- Events checks Mission continuity by state: the last to-step against the row's from-step. A second performer's row from an already-left step is refused; re-read and decide again.
- An expected-previous-id precondition is optional.
- Event ids are minted by the service and returned in the ack. The client may send an idempotency key.
- `definition` carries `definition_ref` plus `revision: "sha256:<digest>"`; `lifecycle_id` isn't required on Mission rows. A Mission with no executable definition carries a declared marker (`ungoverned` or `user-defined`) and an optional label.
- Field names come from the #402 spec.
- **Further rulings (25 Dec):** recorded in spec-kitty-events `kitty-specs/mission-level-rows-01MAQGRN/research/operator-rulings-2026-12-25.md` @967b666.
  - The seven Mission-level event types go v1 → v2, with v1 removed.
  - `mission_id` is required and non-null on every row, `mission.created` included. Core's `MissionCreated`, now written to `status.events.jsonl`, moves to this Mission-level stream (T071).
  - `definition` is required: a reference, or a marker plus a label.
  - `from_step` and `event` go on `NextStepIssued` and `MissionRunCompleted`.
  - Rows without `definition` are refused as `EVENTS_12_LOG`; only a hand edit of the service storage can produce one, since the route refuses such rows on write. A Mission made before S1b has no ledger in the service: WP07 refuses it `MISSION_LEDGER_NOT_FOUND` before any write (FR-004, Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70).

### Subtask T070 – Write Mission-level rows through the write client

- **Steps**:
  1. Replace each append to `mission-events.jsonl` with the client call, addressed by `mission_id`, rows per #402 carrying `definition` (the frozen Mission Type definition and fingerprint).
  2. Keep the record-before-journal ordering, and `ProgressionRecordUnwritable` on failure.
  3. Map the previous-row refusals to named refusals; the contract has them (`WriteRefusalReason.yaml`): 409 `TRANSITION_REJECTED` `stale_from_step` (a stale move), `stale_previous_event` (when `expectedPreviousEventId` is sent), and 409 `LEDGER_UNPARSEABLE` (a manual fix). Re-read and decide again; never retry blindly.
  4. The route (#428 `e8b14eb3`): `POST /missions/{id}/mission-rows`, `MissionRowsRequest{rows[1..64], context{actor}, expectedPreviousEventId?}`, all or nothing, no `event_id`, an `Idempotency-Key` scoped per ledger. Three envelopes (`schemas/MissionRow.yaml`): journal `{row_version, event_type, timestamp, payload}`; lifecycle `{event_type, aggregate_id, aggregate_type, schema_version, timestamp, payload, project_uuid, project_slug}`; decision `{at, event_type, payload}`. Validate each row with `spec_kitty_events.conformance.validate_event` before sending. #428 is not merged: recheck on the 13.0.0 tag.

- **Authority (FR-019).** Where #402's route carries the optional authority record (spec-kitty-events #429, in 13.0.0), write it on a step row from WP17's decision for a step with a `role`; leave it absent otherwise. **OPEN:** #428 carries no `authority`, and #429 has no PR yet. If 13.0.0 ships without it, the DM 01MARNM05GCCZFW2KV7F85Q561 fallback applies (enforced, shown in output, not recorded; state the gap).

### Also in scope (Operator, 26 Dec; spec-kitty-events #427)

The Mission-level route also carries:
- the four DecisionPoint types, written by `decisions/emit.py` today in the envelope `event_id, at, event_type, payload`; drop the Core-minted id;
- the Mission lifecycle rows: `SpecifyStarted/Completed`, `PlanStarted/Completed`, `TasksStarted/Completed`, `ReviewerSelfApproval`, `MissionReopened`, `FollowUpRecorded`, `WPCreated` (which #427/#428 also carry; Core's writer is `lifecycle_events.py:872`, called by finalize), plus `MissionCreated` (T071). WP10 routes the finalize leg (`WPCreated`, `TasksCompleted` in `mission_finalize_bootstrap.py`) through this route, so WP10 depends on this WP.

Move every writer to the route. `decisions/index_fold.py` rebuilds the index from the history route instead of the file. Per the #402 Operator ruling of 26 Dec (about 00:30 UTC), each of the 14 types becomes `.v2`, with v1 removed. `definition` is required (a reference, or the `ungoverned`/`user-defined` marker), `mission_id` is a ULID, the `Idempotency-Key` is scoped per ledger, and the service keeps them in its Mission ledger. Exact field shapes come from #402.

**Decision rows: one form (Operator, first-hand, 26 Dec, Decision Moment 01MAS5YB7F51P5FPMCF4NTT22A; Core's shapes sent to #402, built on #428 at cf96e30).**
- Deferral and cancellation are written as their own rows: `event_type` `DecisionPointDeferred` / `DecisionPointCanceled` (CloudEvents names `decision.deferred.v2` / `decision.canceled.v2`; the route refuses those as `event_type`). Add `emit_decision_deferred` / `emit_decision_canceled` and call them where `decision defer` / `decision cancel` reach `emit_decision_resolved` today.
- `decision.resolved.v2`'s `terminal_outcome` is the constant `resolved`. Never write a deferral or cancellation as Resolved.
- Deferred/Canceled payload: `decision_point_id`, `origin_surface`, `run_id`, `mission_slug`, `mission_type`, `rationale` (required, non-empty), `deferred_by` / `canceled_by`, `state_entered_at`, `recorded_at`, plus `definition` and ULID `mission_id`. No `deferred_until`.
- `decisions/index_fold.py` reads the three terminal types. Events enforces no ordering or finality: Core keeps deferred → resolved allowed (`is_allowed_terminal_reopen`) and canceled final.

**#428 scope (Operator, 26 Dec, relayed by the Root Dispatcher).** #428 moves 29 Mission-level types to `.v2`. That adds `run.significance.evaluated`, `run.decision.timeoutexpired`, `run.decision.denied`, `mission.started`, `mission.closed`, `mission.completed`, `mission.cancelled` and `mission.phase.entered`. Checked on lane-q (readiness audit, 26 Dec): Core writes none of the eight (no writer of significance, timeout, denied or `mission.*`), so there is nothing to move; recheck on the 13.0.0 tag. A foreign row (one naming another Mission) in either ledger makes the Mission unknown on every route, reads and writes alike: WP writes, `mission-rows` and repair refuse with `MISSION_NOT_FOUND` (Operator, "Write routes too", 26 Dec). Writes give a distinct `MISSION_NOT_FOUND` (a foreign row only; a first write creates the ledger); map it to a typed refusal here, which WP07's helper renders as `MISSION_LEDGER_NOT_FOUND`. Reads give a generic `404 not_found`, which is `MISSION_LEDGER_NOT_FOUND` too (WP07): Core does not tell the causes apart.
  - Details from #402/#428 (26 Dec): none of the eight moves the position. The five `mission.*` types had no persisted form before; their `.v2` uses the lifecycle envelope, like `MissionCreated`. RACI `actor_id` stays optional and nullable on the significance and timeout rows (Operator, "Keep optional", 26 Dec): write no sentinels. Exact shapes: `src/spec_kitty_events/producer_contract/composed/legacy/*.v2.legacy.schema.json` on the 13.0.0 tag.

**Lifecycle rows** (#402 branch `issue-402-mission-level-rows`, COMPATIBILITY.md 13.0.0 section; schemas in `src/spec_kitty_events/producer_contract/composed/legacy/*.v2.legacy.schema.json`):
- (1) `payload.mission_id` (ULID) and `payload.definition` are required on all ten.
- (2) `aggregate_id` is the Mission's ULID, not its slug, on `MissionCreated`, `Specify/Plan/Tasks` `Started`/`Completed`, `MissionReopened` and `FollowUpRecorded`. A slug is refused, and a mismatch is `MISSION_ID_CONFLICT`. `WPCreated` and `ReviewerSelfApproval` keep the WP as `aggregate_id`.
- (3) There is no `event_id`; use the `Idempotency-Key` header.
- (4) Date-time members (`at`, `created_at`, `ReviewerSelfApproval.timestamp`) follow RFC 3339.

### Subtask T071 – Mission creation through the client

- **Moved:** the zeitgeist bound retirement (#8581 item 1) is WP18's (T086), ahead of the pin bump (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D). The `mission_id` and `definition` members on `MissionCreatedPayload` and the other lifecycle payloads are WP05's (T087). This subtask moves the writer to the route.

- **Steps**: write the Mission-created row through the client at `agent mission create`. This is the only write that starts a ledger (FR-004, Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70): every other write is refused by WP07's read-before-write guard when the service holds no ledger. From here a Mission made on this Core always has a ledger, so a `404` means its storage is missing (`MISSION_LEDGER_NOT_FOUND`, WP07). Add the test that a freshly created Mission reads, not refuses. Out-of-map in the creation module; record it.
- **Land together.** WP07's refusal depends on this WP, so it never lands before create writes the first row. Until WP07 lands, write nothing else that would start a ledger for a Mission with none: the first `NextStepIssued` (null `from_step`) and finalize seeding are writes to a Mission whose ledger `MissionCreated` already started.

### Subtask T090 – Retire `MissionNextInvoked` and `ProjectInitialized`

- **Rulings:** "Retire it" for both (Operator, first-hand, 26 Dec 2026; Decision Moments 01MASGC2E0CR4T75DPBNMESCCK and 01MASGC7MC7G20RYWWD1AMAYW4). No Events route takes either (`mission-rows` refuses `MissionNextInvoked` as `REQUEST_MALFORMED`; `ProjectInitialized` is a project-level row), and Core keeps no direct history writer.
- **Steps**:
  1. `MissionNextInvoked`: drop the row and its writer in `next_invocation_lifecycle.py` (`:323-463`), and its readers: `progression_record.py`, `cli/commands/next_cmd.py`, `audit/shape_registry.py`, `consolidation/drivers.py`, `lanes/consolidation.py`, `mission_v1/events.py` and `mission_v1/__init__.py` (`git grep -n MissionNextInvoked src`). Keep whatever `next` needs from an invocation that is not that row.
  2. `ProjectInitialized`: drop `emit_project_initialized` (`status/lifecycle_events.py:559-595`) and its call in `spec-kitty init` (`cli/commands/init.py:1587-1602`), `PROJECT_INITIALIZED` from the registry, `PROJECT_EVENTS_FILENAME`, and the project-level lock (`status/locking.py::project_event_log_lock`). Retire the readers of `.kittify/canonical-events.jsonl`: the `canonical` kind of `spec-kitty events tail` (`cli/commands/_events_tail_logs.py:60, 118`; its tests `tests/cli/test_events_tail_log_selector.py`, `test_events_tail_logs_unit.py`) and the docstring mentions in `kernel/event_log_append.py` and `status/store.py`. A file already written is left as it is; Core neither deletes nor reads it (C-002).
  3. Tests: `next` writes no `MissionNextInvoked`; `init` writes no `.kittify/canonical-events.jsonl`; `events tail` no longer offers the `canonical` kind, and names that it was retired if asked for it.

### Subtask T072 – Read and replay through the read client

- **Steps**:
  1. Route `recorded_run_rows` and every reader of `mission-events.jsonl` (`grep -rn "mission-events.jsonl" src`) through the read client.
  2. Delete the file readers.
  3. The audit classifiers that inspect `mission-events.jsonl` shape (`specify_cli/audit/classifiers/mission_events.py`) are retired for new Missions; a closed Mission is refused, per FR-004.

### Subtask T073 – Tests

- **Steps**: in `tests/next/test_mission_rows_through_services.py`:
  - `next` issues and completes a step, and the rows arrive through the client with `definition`;
  - an unwritable record refuses the advance;
  - a fresh checkout against the same service replays the run (continuity);
  - no code path writes `mission-events.jsonl`.
  - a freshly created Mission reads through the service, and is not refused as missing (T071).

## Test Strategy

- `python -m pytest tests/next tests/runtime tests/decisions tests/status/test_lifecycle_events.py tests/cli/test_events_tail_log_selector.py tests/cli/test_events_tail_logs_unit.py -q`, plus `make test-fast`.

## Risks & Mitigations

- **The ordering guarantee** (record before journal) is the subtle part. Keep it under the client's failure modes: timeout, refusal and unreachable service.

## Review Guidance

- No direct writer or reader of `mission-events.jsonl` remains.
- No `MissionNextInvoked` or `ProjectInitialized` writer or reader remains.
- Rows carry the frozen definition.
- The progression guarantees hold.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP15 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
