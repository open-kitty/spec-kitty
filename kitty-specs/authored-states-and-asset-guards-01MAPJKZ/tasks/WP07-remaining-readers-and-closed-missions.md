---
work_package_id: WP07
title: The one-code refusal, the row-set guards and status-log repair
dependencies:
- WP06
- WP15
requirement_refs:
- C-007
- C-008
- C-010
- FR-004
- FR-023
- NFR-001
- SC-002
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T035
- T097
- T036
- T098
- T037
phase: Phase 2 - Events 13
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: the closed-Mission discriminator is the meta.json marker (DM 01MASGBXV8RNGBYRT2MYCZR486), MISSION_LEDGER_MISSING added, .gitattributes registration owned here, mixed-log tests split'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70, superseding 01MASGBXV8RNGBYRT2MYCZR486): marker and discriminator removed; one refusal MISSION_LEDGER_NOT_FOUND from one helper, read before any write at every status door (listed); depends on WP15 so the refusal lands with or after the create-time write; consolidate --abort checked (no status)'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): T034 moved to WP06 (validate.py, board_status.py with it); EVENTS_12_LOG gone, 404 -> MISSION_LEDGER_NOT_FOUND, 409 ledger_unparseable -> STATUS_LEDGER_UNPARSEABLE (Core-owner application, pending); T097 added: item 10 row-set guards retired and commit_introducing_status_event re-pointed to the claim''s lane_head (Core-owner decision, confirmed by the Core owner 26 Dec 2026); T036 retires the merge driver with a supersession plus one registration-removal migration; T098 added: status-log-repairs in the doctor (item 15); no seeding'
- at: '2026-12-26T19:30:00Z'
  actor: claude
  action: 'Guarantee review applied (DMs 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCKJV0A08JZZH0FJP28R1): T097 step 2 narrowed: commit_introducing_status_event is deleted, not re-pointed; review range and the interim evidence window read the work window from the execution grant''s stamp, which WP06 T106 re-keys; no planning-window port beyond the interim check'
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- src/specify_cli/status/ledger_guard.py
- tests/status/test_closed_mission_refusal.py
- tests/status/test_status_log_repair_doctor.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status/ledger_guard.py
- src/specify_cli/status/event_log_merge.py
- src/specify_cli/status/doctor.py
- src/mission_runtime/claim_commit.py
- src/specify_cli/consolidation/bookkeeping_projection.py
- src/specify_cli/coordination/status_surface_guard.py
- src/specify_cli/consolidation/drivers.py
- .gitattributes
- tests/status/test_closed_mission_refusal.py
- tests/status/test_status_log_repair_doctor.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP07 – The one-code refusal, the row-set guards and status-log repair

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP07 --note "..."`.

---


> **External gate.** The same Events `v13.0.0-rc.N` as WP05 (spec C-001).

> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). The remaining raw readers moved to WP06 (T034). This WP keeps the one-code refusal, takes the Core-owner decision on the row-set guards (proposal §9 item 10, confirmed by the Core owner 26 Dec 2026) and wires status-log repair into the doctor (item 15).

## Objectives & Success Criteria

- **One refusal, one code (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70).** Before any status read or write, every status door reads the Mission through WP05's read seam. When the service holds no ledger for the `mission_id` (the seam's typed not-found, from `404`), the door refuses `MISSION_LEDGER_NOT_FOUND` and writes nothing. The message names both routes: "made by an earlier Core: finish or close it on a 12.x release (or re-log it as Events' guidance describes); made on this Core: its ledger storage (`kitty-events/`) is not in this checkout." Old logs keep their bytes (SC-002).
- **An unparseable ledger is its own refusal.** Events 13 has no `EVENTS_12_LOG`: a line that is not a valid row (an Events 12 row put in the storage by hand included) is answered `409 LEDGER_UNPARSEABLE` / `ledger_unparseable` on every route (proposal §3.3, F0). Core refuses `STATUS_LEDGER_UNPARSEABLE`, reporting the unparseable-line count and saying it is repaired by hand; it is not "no ledger", so it does not use the 12.x route (Core-owner application of the one-code rule, confirmed by the Core owner 26 Dec 2026; spec FR-004).
- Core does not tell the causes of a `404` apart: no marker, no discriminator, no file stat, no legacy-file hint. A Mission re-logged by hand has a ledger and reads. Core does not seed (proposal §9 item 13 overridden).
- Only `agent mission create` starts a ledger (WP15). The read-before-write guard sits in the write seam, so no other write can fork a ledger for an unknown Mission.
- **The row-set guards (item 10, Core-owner decision, confirmed 26 Dec; plan "Core-owner decisions"):** the status-log-loss guards, the status-log merge driver and the landing union of status logs are retired; `commit_introducing_status_event` is deleted: review range and the interim evidence window already read the work window from the execution grant's stamp (WP06 T106). The store's text parser goes with them.
- **Status-log repair (item 15):** `spec-kitty doctor` reaches `POST /missions/{id}/status-log-repairs` through the write seam under `--fix`, and reports each Mission's ledger state by name.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md` ("Core-owner decisions"), `research.md` (R-11), `data-model.md` and `contracts/`, and the proposal §3.3, §3.7, §4.1 (F0, F2) and §4.2 ("Core's row-set guards"), before you start.

- **Why the guards go.** They protected `kitty-specs/<m>/status.events.jsonl` while Core kept it in git. From WP06 on no Core file holds status: the ledger is Events' storage (ADR-0010; C-008), Core knows no ledger path, and the git hazards of `kitty-events/` are Events' (ADR-0010 D-7's standing rule). Record order by `event_id` survives a merge, pull or reset that reorders lines, and a disagreeing duplicate is served as `duplicate_event_id_disagrees` (F2), which WP05's seam reports by name. Re-pointing the guards at `kitty-events/` would make Core read the ledger's storage, which the cut forbids.
- **Why the commit lookup goes.** `mission_runtime/claim_commit.py::commit_introducing_status_event` finds the git commit that introduced a status row; review range and the planning evidence window (#7860) used it for planning Work Packages that carried no stamp. From WP06 every transition carries `policy_metadata.lane_head`, planning moves included (item 2), and no commit introduces a status row any more. WP06 T106 already reads both from the execution grant's stamp. Under the guarantee review the planning-window re-pointing is not ported beyond what keeps the interim evidence check working (Operator ruling, "Guard upstream; Core keeps until then", Decision Moment 01MASSCKJV0A08JZZH0FJP28R1). Nothing is left to re-point here.
- **Doors** (each refuses identically, before any write): `agent tasks status` and the board; `move-task` and `agent status emit`; annotations (`agent tasks add-history`, `mark-status`, notes, every annotation path); `next`, including the first `NextStepIssued` with a null `from_step`; `agent action implement` and `review`; `finalize-tasks` (Work Package seeding and `WPCreated` / `TasksCompleted`); the specify, plan and tasks lifecycle rows, `MissionReopened`, `FollowUpRecorded`, `ReviewerSelfApproval`; `agent decision open`, `resolve`, `defer`, `cancel`; retrospective rows; `accept`, `orchestrator-api` accept and consolidate; `consolidate`, before its claim; `doctor`, which reports the Mission as `MISSION_LEDGER_NOT_FOUND` with the routes, not as a repository failure.
- **`consolidate --abort`** reads or writes no status: it runs without the read. Confirm that still holds.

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
- `src/specify_cli/status/store.py`: delete the text parser and `read_events_lenient` once the guards are gone (T097)
- `src/specify_cli/git/commit_helpers.py`: retire `_refuse_status_log_loss` (T097)
- `src/specify_cli/review/wp_range.py`, `src/specify_cli/consolidation/wp_evidence.py`, `src/mission_runtime/resolution.py`: drop the last callers of `commit_introducing_status_event` if WP06 left any (T097)
- CLI command modules for the doors in T035: call the guard first and render its refusal
- WP05's write seam: the read-before-write guard (T035 step 1)
- `src/specify_cli/upgrade/supersession.py`, `src/specify_cli/upgrade/migrations/order_manifest.txt` and one new migration module: retire the merge-driver registration (T036)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP07 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T035 – The single `MISSION_LEDGER_NOT_FOUND` refusal at every status door

- **Steps**:
  0. One helper, `status/ledger_guard.py`, over WP05's read seam: the typed not-found → `MISSION_LEDGER_NOT_FOUND`, rendered with both routes (code and message in `contracts/cli.md`); the typed unparseable → `STATUS_LEDGER_UNPARSEABLE`. Every door calls it first; nothing writes before it answers.
  1. Put the read-before-write guard in the write seam, where every non-create write passes; `agent mission create`'s `MissionCreated` write is the only one that skips it.
  2. Call it at each door listed above. Any later writer (operational facts, S4) goes through the seam and inherits it.
  3. Don't catch it and continue anywhere.

### Subtask T097 – Retire the row-set guards; delete the claim-commit lookup (item 10, confirmed; guarantee review)

- **Steps**:
  1. Retire `coordination/status_surface_guard.py`'s status-log checks (`committed_events_missing_from_worktree`, `refuse_status_log_loss`, `COORD_STATUS_SURFACE_DIVERGED`, `COORD_STATUS_SURFACE_UNREADABLE`, `STATUS_LOG_DROPS_COMMITTED_EVENTS`), the commit door's lost-events check (`git/commit_helpers.py::_refuse_status_log_loss`), `finalize-tasks`' early call of the same predicate, and `consolidation/bookkeeping_projection.py`'s union of status logs (`_union_event_logs`, `_status_event_ids_missing_from_target`). Keep their checks for other files.
  2. Delete `commit_introducing_status_event`, its export and `_last_claim_event_id`. Do not re-point them: WP06 T106 already reads review range and the interim evidence window from the execution grant's stamp, and no planning-specific window is kept (Operator ruling, "Guard upstream; Core keeps until then"). If a caller remains, move it to T106's window; do not port the planning-window rule.
  3. Delete `status/event_log_merge.py` and the store's remaining text parsing (`read_events_lenient`, the `_from_text` variants) once nothing calls them.
  4. If the Core owner does not confirm the decision, stop and report before deleting anything.

### Subtask T036 – Retire the status-log merge driver

- **Steps**:
  1. Remove the `spec-kitty-event-log` merge driver for `status.events.jsonl` (`consolidation/drivers.py`) and, since WP15 moved Decision Moment rows to the Mission route, its `decisions.events.jsonl` registration; this repository's `.gitattributes` loses both lines. Keep the other drivers.
  2. Projects that installed it: supersede the installing migration (`SUPERSEDED_MIGRATIONS`, never an edit of a shipped migration), and add one migration that removes Core's own `spec-kitty-event-log` lines from `.gitattributes` and unsets the clone-local driver config (`clone_local_effect` split as the ledger model requires, idempotent). This removes Core's own registration; it rewrites no ledger and no old log (C-002, C-010).
  3. A closed Mission's old log stays in the repository with its bytes; without the driver, git merges it as text. State this in the history for WP12.

### Subtask T098 – Status-log repair in the doctor (item 15)

- **Steps**:
  1. `status/doctor.py`: for each Mission it checks, read the Mission through the seam and report by name: a ledger (with the served anomalies, by name), `MISSION_LEDGER_NOT_FOUND` with the routes, or `STATUS_LEDGER_UNPARSEABLE` with the unparseable-line count and "repair by hand".
  2. Under `--fix`, call `repair_status_log(mission_id)` (WP05's write seam) and report the ack (`none`, `quarantined`, `completed`). A repair only cuts a torn tail into `<ledger>.torn`; it never fixes an unparseable line (proposal §3.7), and the report says so. Core reads no ledger file to decide.
  3. Without `--fix`, a torn tail is invisible to reads (it counts as not yet written); if the released contract offers no non-mutating check, the doctor says that `--fix` is how to reach the repair.

### Subtask T037 – Refusal, byte-preservation, guard and repair tests

- **Steps**: in `tests/status/test_closed_mission_refusal.py`, against the real services:
  - copy a real Events 12 Mission (`meta.json`, `kitty-specs/<m>/status.events.jsonl`, `mission-events.jsonl`); run each door; assert `MISSION_LEDGER_NOT_FOUND`, both routes in the message, each old log's sha256 unchanged, and that the service still holds no ledger for the `mission_id` afterwards (`next` and `finalize-tasks` included);
  - the same code for a Mission created on this Core whose `kitty-events/` storage is then removed from the checkout;
  - a storage line planted by hand that is not a valid row gives `STATUS_LEDGER_UNPARSEABLE` reporting the unparseable-line count, with nothing written;
  - a freshly created Mission is not refused (WP15's test; don't duplicate it);
  - in `tests/status/test_status_log_repair_doctor.py`: `doctor --fix` on a ledger with a torn tail reports `quarantined` or `completed` and the Mission then reads; an unparseable line is reported, not repaired;
  - a planning Work Package's review range and interim evidence window start at its execution grant's `lane_head` stamp, with no git lookup of a status row (WP06 T106's tests cover the rule; add only the planning-lane case if they do not).

## Test Strategy

- `python -m pytest tests/status tests/consolidation tests/doctor tests/next tests/review tests/specify_cli/upgrade/test_requires_git_repository_audit.py tests/architectural/test_migration_order_manifest.py -q` (the touched modules' tests and the migration gates), plus `make test-fast`.

## Risks & Mitigations

- **This repository's own `kitty-specs/`** are all Events 12. Tests that read real repository Missions now refuse: move them to fixtures; don't skip them.
- **The guard decision is pending.** Do not delete a guard before the Core owner confirms item 10.

## Review Guidance

- Every door refuses identically, before any write; a `404` never reads as empty.
- Old logs' bytes are unchanged; no door forks a ledger.
- No Core code reads, merges or unions a status log, and none names the ledger storage beyond the guards' exclusion of `kitty-events/`.
- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP07 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
