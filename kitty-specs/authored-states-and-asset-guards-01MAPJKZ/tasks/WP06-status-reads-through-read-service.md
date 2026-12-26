---
work_package_id: WP06
title: The work-package ledger through the Events services
dependencies:
- WP01
- WP04
- WP05
requirement_refs:
- C-010
- FR-001
- FR-002
- FR-004
- FR-019
- FR-020
- FR-021
- FR-022
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T025
- T026
- T093
- T085
- T039
- T040
- T030
- T031
- T032
- T034
- T042
- T027
- T028
- T033
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: routes by mission_id, MissionOverview, error map corrected (404 for pre-S1b Missions, DM 01MASGBXV8RNGBYRT2MYCZR486), served actor basis (FR-020, DM 01MASGBS5MJAZFXC1VDHY892CD), read-service launcher from spec-kitty-events #434 (DM 01MASGBMSBMAQ1QH8EZ0ZQ6K70)'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70): 404, EVENTS_12_LOG and ledger: events_12 all give the typed not-found WP07 refuses as MISSION_LEDGER_NOT_FOUND; a 404 never reads as an empty MissionOverview or zero Work Packages (contract line, negative test)'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): now the work-package ledger cut-over, writes and reads together (Core keeps no reducer): T025-T028, T085, T039, T040 moved in from WP05, T034 from WP07, T042 from WP08; T093 added (claims as annotations in the transition''s unit, implementer at claim, shell_pid int, null release, tracker_refs and release_runtime_claim dropped, session-timestamp rewrite removed); lane_head on every transition; reducer fold deleted, snapshot from WorkPackageState/MissionOverview; history walks over the served history in event_id record order with after= paging; FR-020 revised (full actor served, DM 01MASHG67 rule kept); T029 moved to WP05; depends on WP01, WP04, WP05'
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- tests/status/test_events13_write.py
- tests/status/test_read_service_reads.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status/models.py
- src/specify_cli/status/emit.py
- src/specify_cli/status/transition_pipeline.py
- src/specify_cli/status/wire_payload.py
- src/specify_cli/status/write_service_protocol.py
- src/specify_cli/status/_unsafe.py
- src/specify_cli/status/reducer.py
- src/specify_cli/status/read_surface.py
- src/specify_cli/status/lane_reader.py
- src/specify_cli/status/store.py
- src/specify_cli/status/validate.py
- src/specify_cli/coordination/status_transition.py
- src/specify_cli/cli/commands/agent/tasks_transition_core.py
- src/runtime/next/_internal_runtime/events.py
- src/runtime/next/board_status.py
- src/specify_cli/migration/wp_status_backfill.py
- src/specify_cli/migration/verdict_provenance_backfill.py
- src/specify_cli/migration/backfill_runtime_state.py
- tests/status/test_events13_write.py
- tests/status/test_read_service_reads.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP06 – The work-package ledger through the Events services

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP06 --note "..."`.

---


> **External gate.** The same Events `v13.0.0-rc.N` as WP05 (spec C-001). Do not claim this WP before WP05 has landed on that rc; if it has not, stop and report.

> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). "The proposal" is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`). This WP is the **work-package ledger cut-over**: Core's writes and reads of work-package rows move to the services together, because Core keeps no reducer of its own (Operator ruling Q1, "Core interprets"), so a write path without the read path leaves nothing green. It is the largest WP of the Mission (XL): keep each test repair behaviour-preserving, and record the sequence.

## Objectives & Success Criteria

- **Writes (FR-001, FR-022).** Every work-package row Core writes is a generated `TransitionRow` or `AnnotationRow` request, sent through WP05's write seam:
  - `kind` on every row; `mission_id` (the path's), `wp_id`, `definition` `{lifecycle_id, definition_ref, revision}`, authored state names, `from_lane: null` when the Work Package holds no state; `reason_source` written where Core has one; **no** `mission_slug` or `feature_slug`, no `event_id`, no `idempotency_key` in a row;
  - `at` in the profile `YYYY-MM-DDTHH:MM:SS[.f]+00:00`, never earlier than the Work Package's last applied transition (`at_regressed`), at most 5 minutes ahead of the service clock;
  - `policy_metadata.lane_head` on **every** transition, planning-lane moves included (proposal §9 item 2);
  - a claim is an annotation in the same unit as its transition, carrying `agent`, `shell_pid` (an integer), `shell_pid_created_at` and `implementer` (item 1 and item 3); a release sends those members as `null`; `tracker_refs`, `tracker_refs_replace` and `release_runtime_claim` are gone (item 6); `review: null` clears the review slot;
  - no top-level session timestamps (item 8: no Core writer sends them); the sanitizer's session-timestamp rewrite goes with the direct-write path;
  - the authority record on each transition that required one (FR-019; T085).
- **Reads (FR-001, FR-021).** The snapshot, `resolve_status_read`, `lane_reader` and the board come from the served projections (`WorkPackageState`, `MissionOverview`). `status/reducer.py`'s fold over `spec_kitty_events.diary` is deleted, with `_project_implementer_attribution`, `_project_cancellation_provenance` and `_reduce_retrospective`. Core re-derives none of the generic projection: current state, claims, annotation slots, subtasks, recorded reviews, cancellation provenance.
- **Per-event walks stay Core's (FR-021).** The approval bound, work windows, review independence, review range, evidence windows, canceled-content attribution, commit-to-target stamp stripping, the arbiter classification, the hollow-review warning and the other history readers read WP05's `wp_history` (§4.2: record order by `event_id`, paged with `after=<event_id>`). Their rules do not change (S4 owns them); only the source does.
- **Legality is Core's alone (FR-002).** The Events 12 checks (`validate_transition`, the recordability limits, `ALLOWED_TRANSITIONS`) and the `doing` alias are gone.
- Core's direct appends to `status.events.jsonl` and the raw-row migrations are gone. No status door or history walker parses a status log; the text parser remains only for the row-set guards WP07 retires.
- No module this WP owns imports `spec_kitty_events`.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md` (R-3, R-11), `data-model.md` and `contracts/`, the proposal §2, §3.2, §3.3, §4.1, §4.2 and §4.4, and Core's inventory `research/core-projection-needs.md` (sections 0, 1 and 4 list every consumer site), before you start.

- **Field map (proposal §4.4)**: `lane` ← `state`; `actor` ← `lastTransition.actor` (Core renders the display string); `last_transition_at`, `last_event_id` ← `lastTransition.at`, `.eventId`; `force_count` ← `forceCount`; runtime slots ← `slots`, `subtasks`, `review`; `review_result` ← `reviewResult.value`; `implementer_of_record` ← `slots.implementer`; `summary` ← `stateCounts`; `event_count` ← `transitionCount`; `materialized_at` ← the Mission's `lastTransition.at`. `mission_slug`, `mission_number` and `mission_type` come from Core's own `meta.json`. Cancellation provenance is `lastTransition.reason` / `.reasonSource`, read when Core interprets `state` as cancelled; unlike Core's code, the projection never picks an unapplied row (a recorded change). The snapshot's `retrospective` block goes (WP15 reads the latest Retrospective row).
- **Changed fold facts to know** (proposal §0, §4.1): records fold in `event_id` order (in a ledger only the service wrote, that is append order); `reviewResult` is kept until a later transition carries a new one (Events no longer clears it on a forced exit from `in_review`, and no longer applies the #4941 approval lift or the claim sidecar). Where Core relied on one of those, it is now Core's own rule over history; find each with the inventory's section 4 and keep it, or record why the guarantee no longer applies.
- **Served actor** (proposal §3.2, §4.2): history serves the actor exactly as written, a handle string or `{role, profile, tool, model, profile_source?}`. Review independence keeps the Operator's separation rule: independent when the roles differ **and** the profile or the tool differs; a role difference alone never separates (Decision Moment 01MASHG67RP3Y482Z5EJ4J2HHD). The model is served now, but the rule does not use it (FR-020, revised). A handle-string actor has no role, so it never separates.
- **Writers today.** `build_status_event` (`emit.py`) and its callers `transition_pipeline.py`, `coordination/status_transition.py` and `emit.py`; the annotation writers `emit_inner_state_changed`, `emit_resolved_binding`, `emit_inner_state_changed_transactional`, `emit_runtime_annotation`; persistence through `store.append_events*` and `status/_unsafe.py`; the claim sidecar `build_claim_policy_metadata` / `claim_policy_metadata`. `bind_event_bridge` (`runtime/next/_internal_runtime/events.py`) is unbound (#6195).
- **Seeding is not Core's** (Core-owner position; proposal §9 item 13 overridden): no Core path writes rows for a Mission in flight on an earlier Core. A first write for a `mission_id` creates its ledger, so until WP07's read-before-write guard lands, only test fixtures and `agent mission create` (WP15) start one.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- **No compatibility machinery** (spec C-010; Operator ruling, Option C, Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1): no adapter, fallback reader, duplicate writer, Events 12 reading or migration of old ledgers. Core consumes Events only through the generated clients and does not re-fold the ledger: it reads the projections Events serves and interprets them. A break is documented (WP12), not bridged.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- Before moving this WP to `for_review`, run `python -m tests._support.specimen_matrix --json` (once WP01 has landed), and record its table and first refusal with `add-history` (spec FR-011).
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/runtime/next/lifecycle_definition.py`: delete the Events 12 recordability (`diary.Lane`, `validate_transition`, `_RECORDABLE_*`, `LifecycleNotRecordableError`) (T039); WP09 owns the file
- `src/specify_cli/status/transitions.py`: delete `ALLOWED_TRANSITIONS` and its users (T039); WP04 owns the file
- input-boundary modules calling `resolve_lane_alias`: drop the alias (T040)
- `src/specify_cli/events/sanitizer.py`: delete the session-timestamp rewrite (T093)
- `src/specify_cli/consolidation/*.py`, `src/specify_cli/review/*.py`, `src/specify_cli/lanes/*.py`, `src/mission_runtime/resolution.py`, `src/specify_cli/cli/commands/agent/workflow*.py`, `src/specify_cli/task_utils/support.py`, `src/specify_cli/core/subtask_rows.py`: switch history reads to the seam (T032, T034)
- `src/specify_cli/upgrade/supersession.py`: supersede the raw-row migrations, if registered (T042)
- `tests/_support/status_rows.py` (WP01's): rewrite to seed through the seam (T027)
- `tests/**`: repair tests that built Events 12 rows or read the reducer (T027)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP06 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T025 – Core's row model is the Events 13 request form

- **Steps**:
  1. `StatusEvent` (`models.py`) becomes Core's view of a transition it writes or reads; it is built into a generated `TransitionRow` at the seam and built from a served `StoredTransitionRow`. Open state names: `from_lane: str | None`, `to_lane: str`.
  2. `build_status_event` requires `definition`, resolved once per move from the recorded lifecycle (`_resolve_work_package_lifecycle`), mapped as data-model.md says (R-2). A Work Package's first row has `from_lane: None`.
  3. Drop `mission_slug` from rows; write `reason_source` where Core has one.
  4. Replace `models.py`'s `spec_kitty_events.diary` evidence and review types (`DoneEvidence`, `RepoEvidence`, `ReviewApproval`, `ReviewOverride`, `ReviewResult`, `VerificationResult`) with Core-local types: `evidence`, `review_result` and `review` are open objects in Events 13 (§3.0), so their shape is Core's vocabulary.
  5. Delete `wire_payload.py` and the ledger shapes in `write_service_protocol.py` the generated client supersedes.

### Subtask T026 – Write rows through the seam

- **Steps**:
  1. Replace every persistence call with WP05's write seam: transitions as a `TransitionUnit` (and the batch), annotations through the annotation route. Delete `store.append_events*`, `append_event_stream_atomic_verified` and `status/_unsafe.py`'s append primitives: nothing in Core appends to a status log.
  2. Stamp `policy_metadata.lane_head` on every transition through the one lane-head reading (`status/lane_head.py`), planning-lane moves included.
  3. Route the seam's named refusals (WP05 T029): `STATUS_STATE_MOVED` and `STATUS_AT_REGRESSED` tell the caller to re-read and decide again; nothing retries a fresh row.
  4. Idempotency: build the rows once and resend the same rows under the same key on `SERVICE_BUSY` / `SERVICE_DRAINING`; a replay is compared by JCS, so the rows must be equal, `at` included.
  5. Core does no git work for status (C-008): `BookkeepingTransaction` stops staging and committing `status.events.jsonl`, and keeps committing its other bookkeeping files.
  6. Bind the EventBridge (#6195) to the write seam so the produce seam fires on each acked row; if nothing needs the bridge once the seam exists, say so in the history and leave the port as the charter lists it (WP12 reconciles the wording).

### Subtask T093 – Claims, implementer and annotation deltas in the Events 13 form

- **Steps**:
  1. The move that claims a Work Package (the claim `implement` makes for a step's `work_package_moves`; no state-name rule) is sent as one unit: the `TransitionRow` plus an `AnnotationRow` whose delta carries `agent`, `shell_pid` (int), `shell_pid_created_at` and `implementer`. `build_claim_policy_metadata` / `claim_policy_metadata` (the sidecar) are deleted.
  2. `implementer` is the identity Core records as implementer at claim time (what `_project_implementer_attribution` derived after the fact, including the #6093 cases it handled); the seed rule falls away.
  3. A release sends `agent`, `shell_pid` and `shell_pid_created_at` as `null`. A review override clear sends `review: null`. Absent means "no change".
  4. Remove `tracker_refs`, `tracker_refs_replace` and `release_runtime_claim` from every delta Core builds.
  5. Remove the session-timestamp rewrite in `events/sanitizer.py` (no Core writer sends `session_started_at` / `session_ended_at`); keep what other writers still use, and say which in the history.

### Subtask T085 – Record the authority on rows (FR-019)

- **Steps**:
  1. In `build_status_event`, write `authority {kind, basis, source}` from WP17's decision for every move whose edge or step required one; absent otherwise. `source` is present exactly when `basis` is `verified`, and is a URI (proposal §3.6, closed form).
  2. Write it on all four doors; batch rows carry their own.
  3. Remove the "not recorded on rows" wording WP17 left in output and history; tell WP12.
  4. Tests: an asserted move records `basis: asserted` and no source; a verified move (test resolver) records the source; an edge with no authority records none; the service accepts each.
- **Notes**: Mission-level rows carry no `authority` member in Events 13 (§3.4); a step's `role` authority stays enforced and shown in output, not recorded (DM 01MARNM05GCCZFW2KV7F85Q561 fallback; WP15, WP12).

### Subtask T039 – Remove Events transition rules and the Events 12 checks (moved from WP05)

- **Steps**:
  1. Delete `_events_records_unforced`, `_wire_contract_allows_force_free` and their call sites in `tasks_transition_core.py`.
  2. Delete `_RECORDABLE_*`, `_events_accepts_first_move`, the `diary.Lane` import, the `validate_transition` probe and `LifecycleNotRecordableError` in `lifecycle_definition.py`, and the refusal `LIFECYCLE_NOT_RECORDABLE`.
  3. Delete `status/transitions.py` `ALLOWED_TRANSITIONS` and its users.
  4. Legality comes only from the recorded lifecycle and Core's integrity checks. Replace `test_recorded_lifecycle_legality.py`'s Events 12 limit test with one asserting a non-incumbent edge is admitted.

### Subtask T040 – Remove the `doing` alias (moved from WP05)

- **Steps**: stop resolving `doing` to `in_progress` at every input boundary (`resolve_lane_alias`, `status_lanes.LANE_ALIASES`). A `doing` typed against a lifecycle without that state is refused as an unknown state.

### Subtask T030 – Snapshots from the served projections

- **Steps**:
  1. Re-implement `materialize_snapshot` / `materialize` / `reduce` callers on `read_client.mission_overview` and `work_package`, filling `StatusSnapshot` by the field map above. Delete `status/reducer.py`'s fold and its `spec_kitty_events` imports.
  2. Drop snapshot fields that existed only for Events 12 semantics (summary counts of unheld states, `"uninitialized"`, the `retrospective` block); adapt the callers rather than faking the old shape.
  3. Read cancellation provenance from `lastTransition`, the implementer from `slots.implementer`.

### Subtask T031 – `resolve_status_read` and `lane_reader`

- **Steps**: route the read door and `lane_reader` through the seam. There is one ledger per `mission_id` per root, the same from every checkout (C-008), so status-surface selection no longer selects the status source; it only picks where Core's own files (`meta.json`, `tasks/`) are read.

### Subtask T032 – History walks over §4.2

- **Steps**:
  1. Give the walkers (inventory section 1(b) and 4) their rows from `read_client.wp_history`: transition rows where they read transitions, annotation rows where they read annotations (the subtask stream). "Append order" in their docstrings becomes record order, which is the same order in a ledger only the service wrote; correct the wording.
  2. Keep their rules unchanged (S4 owns them); change only the source. Where a walker read a snapshot field Events now serves differently (`reviewResult` kept across a forced exit, no approval lift), the walker's own rule decides; record each such site.
  3. **Review independence (FR-020, revised).** `status.actor_identities_independent` and `review_separation` read the served actor and apply the separation rule (DM 01MASHG67RP3Y482Z5EJ4J2HHD). Tests: same role with a different profile is not independent; a different role with the same tool and profile is not independent; a different role with a different profile is.

### Subtask T034 – Every remaining reader of the work-package log (moved from WP07)

- **Steps**:
  1. Route every other reader that needs state or history through the seam: `status/validate.py`, `runtime/next/board_status.py`, `mission_runtime/claim_commit.py::_last_claim_event_id`, `mission_runtime/resolution.py`, `consolidation/done_bookkeeping.py`, `lanes/incorporate.py`, `lanes/topology_settlement.py::_check_not_started`, the finalize "has started" checks, `task_utils/support.py` activity history, `core/subtask_rows.py`, `status/emit.py::_infer_implementation_evidence`, `cli/commands/agent/workflow*.py` (`git grep -n "read_events\|read_event_stream\|materialize" src`).
  2. `status/validate.py`: Events owns form and continuity (§3.3 refusals, the `discontinuous` anomaly), so delete `validate_event_schema` and `validate_timestamp_continuity`; keep `validate_transition_legality` (against the recorded lifecycle) and `validate_done_evidence`, over served history.
  3. The row-set guards (`status_surface_guard`, the commit door's lost-events check, `event_log_merge`, `bookkeeping_projection`'s union) are WP07's: leave them and the store's text parser they use. They read `status.events.jsonl` files, which no new Mission writes from here on.

### Subtask T042 – Retire the raw-row status migrations (moved from WP08)

- **Steps**:
  1. `migration/wp_status_backfill.py`, `migration/verdict_provenance_backfill.py`, `migration/backfill_runtime_state.py` (and `migration/mission_state.py`'s raw-row readers): registered migrations are superseded through `SUPERSEDED_MIGRATIONS`; commands refuse with a named code pointing at close-and-keep.
  2. Nothing writes a row except through the seam. No migration rewrites or re-logs an old ledger (C-002, C-010).

### Subtask T027 – The row factory and the test repairs

- **Steps**:
  1. Rewrite `tests/_support/status_rows.py` (WP01's) to build generated `TransitionRow` / `AnnotationRow` requests and seed them through WP05's write seam against the harness's real services. It writes no file, names no ledger path and mints no `event_id`; the `_ROW_CARRIES_DEFINITION` switch goes.
  2. Repair the tests that built Events 12 rows or asserted the reducer (`tests/status`, `tests/specify_cli/coordination`, `tests/consolidation`, `tests/review`, `tests/lanes`, `tests/next`, `tests/integration`). A test that asserted an Events 12 fold rule (force exemption, approval lift, claim sidecar, verdict clear on a forced exit) was testing Events: delete it with the reason, or point it at Core's own guarantee (research R-3).
  3. Tests of the row-set guards WP07 retires keep their own inline file rows until WP07.
- **Notes**: the largest test diff in the Mission. Each repair is behaviour-preserving; record any that is not.

### Subtask T028 – Write-path tests

- **Steps**: in `tests/status/test_events13_write.py`, against the real services:
  - a `move-task` writes a transition through the seam, `kind: transition`, `definition` matching the recorded definition, no `mission_slug`, `lane_head` stamped;
  - a Work Package's first row has `from_lane: null`;
  - a claim writes the annotation in the same unit, `shell_pid` an integer, `implementer` set; a release clears the triple with `null`;
  - a stale `from_lane` is refused `STATUS_STATE_MOVED`, and an `at` before the last transition `STATUS_AT_REGRESSED`, with nothing written;
  - with the service unavailable, the move is refused by name and nothing is written anywhere.

### Subtask T033 – Read-path tests

- **Steps**: in `tests/status/test_read_service_reads.py`, against the real services:
  - the snapshot matches the rows written (state, slots, implementer, review result, counts);
  - a Mission the service does not know raises the seam's typed not-found on every accessor (`mission_overview`, `wp_history`, and `materialize_snapshot` / `resolve_status_read` / `lane_reader` on top); none returns an empty overview, zero Work Packages or an empty history, and the test fails if the mapping is changed to return one;
  - a `discontinuous` anomaly gives `STATUS_LOG_DISCONTINUOUS`; another reason is reported by its name;
  - a history longer than one page is read whole, in record order;
  - the review-independence cases of T032;
  - one read per operation (count client calls in `next`); record `next`'s latency before and after on a fixture Mission.

## Test Strategy

- `python -m pytest tests/status tests/specify_cli/coordination tests/consolidation tests/review tests/lanes tests/next tests/runtime tests/decisions -q` (the touched writers, readers and walkers), the migration tests, plus `make test-fast`.

## Risks & Mitigations

- **Blast radius.** About 116 fold call sites and about 90 test files (Events plan risk 6). Keep the public snapshot contract where its meaning is unchanged; change callers only where Events 13's facts differ.
- **Walkers that leaned on Events 12 fold rules.** Each is listed in the inventory; keep the guarantee in Core or record why it no longer applies.
- **Latency.** Read the Mission once per operation.

## Review Guidance

- No writer appends to a status log; every row goes through the seam in the Events 13 form.
- No status door, snapshot or walker folds rows in-process; `status/reducer.py`'s fold is gone.
- Walker rules are unchanged, only their source; the independence rule is DM 01MASHG67's.
- No Events 12 check or `doing` alias remains; no owned module imports `spec_kitty_events`.
- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP06 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
