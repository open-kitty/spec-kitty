---
work_package_id: WP15
title: Mission-level rows through the Events services
dependencies:
- WP05
- WP06
requirement_refs:
- C-008
- C-010
- FR-001
- FR-004
- FR-019
- FR-021
- FR-022
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T087
- T070
- T071
- T072
- T095
- T090
- T073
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
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): one Mission envelope {event_type, at, payload}, 32 typed variants from the generated write client (no Python payload models, no validate_event); T087 moved in from WP05; T095 added (retrospective rows on the Mission route, no lamport, item 5); T072 folds run replay and the decision index over the section 4.3 history in Core (item 12) and moves every Mission-row reader; T090 retires MissionNextInvoked with its display, audit and merge-union readers (Core owner confirmed: no 33rd variant) and ProjectInitialized; authority not carried on Mission rows (DM 01MARNM05 fallback); FollowUpRecorded discriminated oneOf (#432)'
- at: '2026-12-26T19:30:00Z'
  actor: claude
  action: 'Guarantee review applied (DMs 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ): T072 step 3: the ReviewerSelfApproval reader and its doctor check stay as part of the interim independence check (FR-025), retired with it; the hollow-review force-count bucket they shared a function with is retired by WP06 T105, so only the self-approval scan moves to the Mission history'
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
- src/specify_cli/core/mission_payload.py
- src/specify_cli/retrospective/lifecycle_events.py
- src/specify_cli/retrospective/summary.py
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


> **External gate.** The same Events `v13.0.0-rc.N` as WP05 (spec C-001), carrying the one Mission envelope (proposal §3.4, Events WP03b) and Mission history (§4.3).

> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). "The proposal" is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`). The three envelopes of #428 are gone: Events 13 has **one** Mission envelope `{event_type, at, payload}` with 32 typed variants, built from the write client's generated models. There is no Python payload model and no `spec_kitty_events.conformance.validate_event` any more: the generated request model and the service's own validation are the check.

## Objectives & Success Criteria

- A Mission's own rows are written only through WP05's write seam (`record_mission_rows`) and read only through its read seam (`mission_history`, §4.3), addressed by `mission_id` (FR-001):
  - lifecycle: `MissionCreated`, `SpecifyStarted/Completed`, `PlanStarted/Completed`, `TasksStarted/Completed`, `WPCreated`, `ReviewerSelfApproval`, `MissionReopened`, `FollowUpRecorded`;
  - decisions: `DecisionPointOpened`, `DecisionPointResolved`, `DecisionPointDeferred`, `DecisionPointCanceled` (one form each, Decision Moment 01MAS5YB7F51P5FPMCF4NTT22A);
  - `mission_next`: `MissionRunStarted`, `NextStepIssued`, `NextStepAutoCompleted`, `DecisionInputRequested`, `DecisionInputAnswered`, `MissionRunCompleted`;
  - retrospective: `RetrospectiveCaptured`, `RetrospectiveCaptureFailed`, `RetrospectiveSkipped`, moved from the status log to the Mission route, without `lamport` (proposal §9 item 5).
- Every payload carries `mission_id` (the path's) and `definition` (the frozen definition reference and revision, or the `ungoverned` / `user-defined` marker); the envelope carries no `aggregate_*`, `project_*`, `schema_version` or `row_version`, and Core sends no `event_id`.
- `MissionNextInvoked` and `ProjectInitialized` are retired with their writers **and readers** (Decision Moments 01MASGC2E0CR4T75DPBNMESCCK and 01MASGC7MC7G20RYWWD1AMAYW4; the Core owner confirmed `MissionNextInvoked` stays retired, so Events adds no 33rd variant).
- **Core interprets (item 12).** The decision index (`decisions/index_fold.py`) and run replay (`engine.recorded_transition_target`, `recorded_run_rows`) are Core's folds over the ordered rows of §4.3. The latest Retrospective row is a history query (`order=desc&limit=1` over the three types); the snapshot's `retrospective` block is gone (WP06).
- The progression guarantees hold: the advance's rows are recorded before the engine writes its journal and cursor, and an advance whose rows cannot be recorded does not happen (`ProgressionRecordUnwritable`).
- Core keeps no direct history writer or reader: `kitty-specs/<m>/mission-events.jsonl`, the Mission-level rows in `status.events.jsonl`, `decisions.events.jsonl` and `.kittify/canonical-events.jsonl` are neither written nor read. Files already written are left as they are (C-002).
- `agent mission create`'s `MissionCreated` is the only write that starts a ledger (FR-004).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md` (R-11), `data-model.md` and `contracts/`, the proposal §3.4, §3.5 and §4.3, and Core's inventory `research/core-projection-needs.md` section 1(c) and 2 (every Mission-level writer and reader), before you start.

- **The route.** `POST /missions/{id}/mission-rows`, `MissionRowsRequest{rows[1..64], context{actor}, expectedPreviousEventId?}`, all or nothing, an `Idempotency-Key` scoped per ledger. Position checks are unchanged: `stale_from_step` (`MISSION_STEP_MOVED`) and `stale_previous_event` (`MISSION_ROW_MOVED`); re-read and decide again, never retry blindly.
- **Payloads** are today's `.v2` payloads, now written by hand in Events' `contracts/mission-write/schemas/payloads/` and generated into the client. Read the shapes from the released bundle, not from memory. `FollowUpRecorded` is a discriminated `oneOf` on the follow-up kind: the `commit` variant requires `commit_sha`, the `pr` variant `pr_number` (#432). The Retrospective payloads are the `.v1` member sets plus `mission_id` and `definition` (§3.4).
- **Not carried on Mission rows:** an `authority` member (§3.6 puts it on transitions only). A step's `role` authority stays enforced and shown in output, and is not recorded on the Mission row: the DM 01MARNM05GCCZFW2KV7F85Q561 fallback; tell WP12.
- **Eight types Core never writes** (`SignificanceEvaluated`, `DecisionTimeoutExpired`, `DecisionAuthorityDenied`, `MissionStarted`, `MissionClosed`, `MissionCompleted`, `MissionCancelled`, `PhaseEntered`) are kept by Events as enablers; Core writes and reads none of them.
- **Out of scope.** The board's authority over Mission position is S1b-β's. This WP changes where rows go, not how `next` decides.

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
- `src/specify_cli/core/mission_creation.py`, `src/specify_cli/core/mission_creation_events.py`: `MissionCreated` through the seam (T071)
- `src/runtime/next/_internal_runtime/engine.py`, `src/runtime/next/runtime_bridge_io.py`, `src/runtime/next/_internal_runtime/events.py`: replay and row source (T072)
- `src/specify_cli/decisions/index_fold.py`, `decisions/service.py`, `decisions/fork.py`, `cli/commands/_decisions_doctor.py`: the index and its tools fold §4.3 rows (T072); WP18 owns `index_fold.py`
- `src/specify_cli/missions/planning_branch_holder.py`, `cli/commands/agent/mission_check_prerequisites.py`, `cli/commands/agent/mission_setup_plan.py`, `status/lifecycle.py`, `status/landing_evidence.py`, `status/views.py`, `consolidation/preflight.py` (self-approval warnings), `status/doctor.py` (self-approval check), `retrospective/generator.py`: Mission-row readers through §4.3 (T072)
- `src/specify_cli/cli/commands/init.py`, `status/locking.py`, `cli/commands/_events_tail_logs.py`, `kernel/event_log_append.py`, `status/store.py` (docstring): retire `ProjectInitialized` and its file's readers (T090)
- `src/specify_cli/cli/commands/next_cmd.py`, `cli/commands/agent/status.py`, `audit/shape_registry.py`, `audit/classifiers/mission_events.py`, `consolidation/drivers.py` (`_union_mission_event_rows`), `lanes/consolidation.py`, `src/specify_cli/mission_v1/`: retire `MissionNextInvoked` and the `mission-events.jsonl` readers (T090)
- `src/runtime/next/runtime_bridge_retrospective.py`, `cli/commands/retrospect.py`, `cli/commands/mission_type.py`, `post_merge/retrospective_terminus.py`: retrospective writers' callers (T095)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP15 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T087 – Mission rows built as the write client's typed variants (moved from WP05)

- **Steps**:
  1. One builder per row family produces the generated variant (`MissionCreatedRow`, …): `{event_type, at, payload}`, `at` in the Events 13 profile.
  2. `definition` mapping as for transitions (R-2; `lifecycle_id` optional on Mission rows), or the declared marker for a Mission with no executable definition.
  3. Decision rows: `DecisionPointResolved` only for `resolved` (`terminal_outcome` constant); deferral and cancellation are their own rows (`emit_decision_deferred`, `emit_decision_canceled`), wired where `decision defer` / `cancel` reach `emit_decision_resolved` today. The decision-point reopen pair stays Core's (FR-009, WP18).
  4. Delete the Python-package payload classes and `validate_event` calls these builders used.

> **Events full-cut WP08 (Mission rows), draft spec-kitty-events #443 @ 9f1eaab0, 27 Dec.**
> - **Rows:** `MissionRow` is typed, with 32 variants. The envelope carries `mission_id`, `definition` and `at`. Mission lines are stored in the nested form and follow the same retry rule as the WP ledger: one `Idempotency-Key` per logical write.
> - **Refused envelope fields:** `row_version`, `timestamp`, `aggregate_*`, `schema_version` and `project_*`. Build every row from the generated client's typed variant only; never from a dict.
> - **FollowUp:** a commit-kind FollowUp row with `pr_number: null` is refused. Core either sends the PR number or uses a non-commit kind. Check `emit_follow_up_recorded`.
> - **Retrospective:** `record_path` is kept (Operator ruling in the Events session). Core keeps writing it.
> Re-read the shapes from the released rc, not this note.

> **Events cut WP09 details (Operator rulings, 27 Dec; final shapes on #443):**
> - **New Mission row `StepTransitionRefused`:** `{run_id, from_step, event, actor (a RunActor record, as on NextStepIssued, carrying model and tool), guard_outcomes (≥1), authority?}`; it has no `agent`/`model` member (corrected on #443 @ 35b59229). It moves no position. Core writes one when `next` refuses a step transition with `STEP_TRANSITION_NO_GUARD_PASSES`, carrying the evaluated guard outcomes. The row set is now 33 variants.
> - **`agent`/`model`:** optional on the 13 rows whose `actor` is a text handle, `MissionCreated` and `MissionClosed` included.
> - **`guard_outcomes`:** optional on `NextStepIssued` and `MissionRunCompleted`, not on `NextStepAutoCompleted`.
> - **`authority`:** optional on `NextStepIssued`, `NextStepAutoCompleted`, `MissionRunCompleted` and `StepTransitionRefused`.
> - **`StateName`:** at most 64 code points. Names compare by code point, with no normalisation. Core's supply check uses the same rule.
> - **Patterns:** every pattern is anchored at the end, so a trailing newline is refused everywhere. Core strips no values and sends exactly what it authors.

> **Events #429 ruled "Into 13.0.0" (Operator, 27 Dec; lands in Events cut WP09 on #443).**
> - **Step authority:** `NextStepIssued`, `NextStepAutoCompleted` and `MissionRunCompleted` carry the optional `AuthorityRecord` `{kind, basis, source iff verified}`, stored and served as written. Write it from WP17's decision for a step whose definition declares a `role` (FR-019); leave it absent otherwise. This removes the "enforced and shown, not recorded" fallback (DM 01MARNM05).
> - **Lifecycle rows:** the 12 lifecycle rows gain optional `agent` and `model` (#261). Write them when known.
> - **Guard outcomes:** step rows gain a `GuardOutcome` carrier (#393). Record a step's declared guard outcomes there when Core evaluates them.
> - **State names:** `StateName` gains a maxLength, proposed as 64. Core refuses an authored state name longer than the released limit at supply (MISSION_DEFINITION_MALFORMED), not at write.
> Read the exact shapes from the released rc.

### Subtask T070 – Write Mission-level rows through the seam

- **Steps**:
  1. Replace each append (`progression_record.py`, `lifecycle_events.py`, `decisions/emit.py`) with `record_mission_rows`. Keep the record-before-journal ordering and `ProgressionRecordUnwritable` on failure, under every seam outcome (refusal, timeout, unreachable service, `SERVICE_FAULT`).
  2. Map the position refusals to the named outcomes and re-decide.
  3. Delete Core's Mission-row appenders and the decision log's file writer; `kernel/event_log_append.py` goes if nothing else uses it.

### Subtask T071 – Mission creation through the seam

- **Steps**: write `MissionCreated` through the seam at `agent mission create`: the only write that starts a ledger (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). Add the test that a freshly created Mission reads through the service, not refuses. Out-of-map in the creation modules; record it.
- **Land together.** WP07's refusal depends on this WP, so it never lands before create writes the first row.

### Subtask T072 – Reads, replay and the decision index over §4.3

- **Steps**:
  1. `recorded_run_rows`, `engine.recorded_transition_target`, `cache_against_record` and `runtime_bridge_io`'s record checks read `mission_history(event_types=<the six mission_next types>)` and fold by run in Core (item 12).
  2. `decisions/index_fold.py` rebuilds `decisions/index.json` from `mission_history(event_types=<the four DecisionPoint types>)`; `_decisions_doctor`, `fork.py` and `service.py` read the same.
  3. The other Mission-row readers (inventory 1(c)) read §4.3 with an `eventType` filter: the creation snapshot and planning-branch holder (`MissionCreated`), post-mission phase (`MissionReopened`, `FollowUpRecorded`), self-approval warnings (`ReviewerSelfApproval`), and `has_lifecycle_event`'s idempotency checks.
     - **Guarantee review** (Decision Moments 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ): the self-approval warning (`consolidation/preflight.py::_collect_self_approval_warnings`, `status/doctor.py::check_reviewer_self_approval`, `retrospective/generator.py`) is kept only as part of the interim independence check (FR-025). It is the record of a `--self-review-fallback`, and it retires with the check once a definition declares the independence guard (Charter #897, Open Packs #531); say so in its docstring.
     - The hollow-review force-count bucket it shared `_collect_hollow_review_warnings` with is retired by WP06 T105: do not move it; move only the self-approval scan.
     - If WP06 has already removed the force-count half, keep the self-approval scan as its own function.
  4. Delete the file readers.

### Subtask T095 – Retrospective rows on the Mission route (item 5)

- **Steps**:
  1. `retrospective/lifecycle_events.py`: `emit_captured`, `emit_capture_failed`, `emit_skipped` build the Retrospective variants (the `.v1` members plus `mission_id` and `definition`) and send them through `record_mission_rows`; no `lamport`, `wp_id`, `force` or `execution_mode`.
  2. `retrospective/summary.py`: the latest Retrospective row comes from `mission_history(event_types=[RetrospectiveCaptured, RetrospectiveCaptureFailed, RetrospectiveSkipped], order="desc", limit=1)`; the legacy `retrospective.*` `event_name` reading (no 4.0 writer) is deleted.
  3. Tests: `retrospect create` and the close path write the row through the seam; the summary reads it back.

### Subtask T090 – Retire `MissionNextInvoked` and `ProjectInitialized`, with their readers

- **Steps**:
  1. `MissionNextInvoked`: drop the row and its writer (`next_invocation_lifecycle.py`), and its readers: the status display (`cli/commands/agent/status.py::_read_mission_events`), the audit classifier (`audit/classifiers/mission_events.py`, `audit/shape_registry.py`), the merge union (`consolidation/drivers.py::_union_mission_event_rows`), `lanes/consolidation.py`, `next_cmd.py`, `mission_v1/events.py` and `mission_v1/__init__.py` (`git grep -n MissionNextInvoked src`). Keep whatever `next` needs from an invocation that is not that row.
  2. `ProjectInitialized`: drop `emit_project_initialized`, its call in `spec-kitty init`, `PROJECT_INITIALIZED`, `PROJECT_EVENTS_FILENAME` and the project-level lock; retire the readers of `.kittify/canonical-events.jsonl` (the `canonical` kind of `spec-kitty events tail` and its tests).
  3. Tests: `next` writes no `MissionNextInvoked`; `init` writes no `.kittify/canonical-events.jsonl`; `events tail` no longer offers `canonical`, and names that it was retired if asked for it.

### Subtask T073 – Tests

- **Steps**: in `tests/next/test_mission_rows_through_services.py`, against the real services:
  - `next` issues and completes a step; the rows arrive through the seam with `definition` and `mission_id`;
  - an unrecordable advance refuses, and the journal and cursor are not written;
  - a fresh checkout against the same service replays the run (continuity);
  - a decision opened, deferred and resolved rebuilds the index from §4.3; a cancellation is its own row;
  - a freshly created Mission reads through the service and is not refused (T071);
  - no code path writes or reads `mission-events.jsonl`.

## Test Strategy

- `python -m pytest tests/next tests/runtime tests/decisions tests/retrospective tests/status/test_lifecycle_events.py tests/cli/test_events_tail_log_selector.py tests/cli/test_events_tail_logs_unit.py -q`, plus `make test-fast`.

## Risks & Mitigations

- **The ordering guarantee** (record before journal) is the subtle part. Keep it under each seam outcome.
- **32 variants in a generated client.** Events' WP01 spike settles how the client represents the discriminated `oneOf`; build from what the released client offers, and report a generator defect to Events rather than working round it with untyped dicts.

## Review Guidance

- No direct writer or reader of `mission-events.jsonl`, `decisions.events.jsonl` or `.kittify/canonical-events.jsonl` remains; no Mission-level row is written to the status log.
- No `MissionNextInvoked` or `ProjectInitialized` writer or reader remains.
- Rows carry the frozen definition and `mission_id`; Retrospective rows carry no `lamport`.
- The decision index and replay are Core's folds over §4.3; the progression guarantees hold.
- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP15 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
