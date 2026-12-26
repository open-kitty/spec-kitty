---
work_package_id: WP07
title: Remaining readers and the closed-Mission refusal
dependencies:
- WP06
- WP15
requirement_refs:
- C-007
- FR-004
- NFR-001
- SC-002
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T034
- T035
- T036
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
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
- src/specify_cli/status/ledger_guard.py
- tests/status/test_closed_mission_refusal.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status/validate.py
- src/specify_cli/status/event_log_merge.py
- src/specify_cli/status/doctor.py
- src/runtime/next/board_status.py
- src/mission_runtime/claim_commit.py
- src/specify_cli/consolidation/bookkeeping_projection.py
- src/specify_cli/coordination/status_surface_guard.py
- src/specify_cli/consolidation/drivers.py
- .gitattributes
- src/specify_cli/status/ledger_guard.py
- tests/status/test_closed_mission_refusal.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP07 – Remaining readers and the closed-Mission refusal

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

> **External gate.** The joint Events 13.0.0 release: spec-kitty-events 13.0.0 tagged and on core's release index, the write and read service clients (#405) published, the launcher contract (#404) and the read fields (#411) included, and every maintained reader on 13 (spec C-001). Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- No status reader outside WP06's seam remains.
- One refusal, one code (FR-004; Operator ruling "Adopt one-code design", 26 Dec 2026, Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70, which supersedes the `meta.json` marker ruling 01MASGBXV8RNGBYRT2MYCZR486). Before any status read or write, every status door reads the Mission through WP06's seam. When the service holds no ledger for the `mission_id` (the seam's typed not-found, from `404`), or answers `EVENTS_12_LOG` / `ledger: events_12`, the door refuses `MISSION_LEDGER_NOT_FOUND` and writes nothing. The message names both routes: "made by an earlier Core: finish or close it on a 12.x release (or re-log it as Events' guidance describes); made on this Core: its ledger storage (`kitty-events/`) is not in this checkout." Old logs' bytes are unchanged (SC-002).
- Core does not tell the two causes apart: no marker, no discriminator, no file stat as a gate and no legacy-file hint. A Mission re-logged by hand has a ledger and simply reads.
- Only `agent mission create` starts a ledger (WP15's `MissionCreated` write). The write service creates a ledger on its first write (spec-kitty-events `contracts/mission-write/LAUNCHER.md:67`), so this read-before-write guard is what stops any other write from forking a ledger for an unknown Mission.
- No compatibility reader is built (C-007; direction §3.7).

**Land together.** This WP depends on WP15: the refusal must not land before create writes the first row, or every new Mission would be refused. Keep WP15's test that a freshly created Mission reads.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Raw readers today** (research, Events lens): `read_events_lenient` (`store.py:843`), `event_log_merge.py`, `status/validate.py`, the doctor, `runtime/next/board_status.py:39`, `mission_runtime/claim_commit.py`, `consolidation/bookkeeping_projection.py` and `coordination/status_surface_guard.py`.
- **Git-object readers.** `status_surface_guard` compares the committed log at HEAD with the worktree file. It reads git objects, not the live ledger. If moving it to the read service would lose its guarantee (lost committed events), keep it reading bytes with no fold, which is not parsing the ledger for state. If that is impossible without a parser, stop and escalate with AskUserQuestion. Do not reimplement a fold.
- **Merge driver.** `consolidation/drivers.py` merges `status.events.jsonl` across branches. Events 13 folds by continuity, and a union that breaks continuity surfaces as anomalies (research R-3).

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- Before moving this WP to `for_review`, run `python -m tests._support.specimen_matrix --json` (once WP01 has landed), and record its table and first refusal with `add-history` (spec FR-011).
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/specify_cli/status/store.py`: delete read_events_lenient (T034)
- `CLI command modules for the doors in T035`: call the guard first and render its refusal
- the write-client seam (WP05's `status/emit.py` / write client, WP15's Mission-row writer): the read-before-write guard (T035 step 1)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP07 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T034 – Move the remaining readers; retire Core's git handling of status

- **Steps**:
  1. Route every reader above that needs state or history through the WP06 seam.
  2. Events owns persistence (spec C-008), so retire what exists only because Core kept the log in git:
     - `status_surface_guard`'s committed-log check and the commit door's lost-events check for `status.events.jsonl`;
     - the coordination projection of the status log in `bookkeeping_projection`.
     Keep their checks for other files.
  3. Delete `read_events_lenient`.
  4. The guards' knowledge of the new storage (`kitty-events/` in the dirty, evidence and sparse guards and the consolidation preflights) is WP05's (T089). Retire here only what was kept for `kitty-specs/<slug>/status.events.jsonl` in git.

### Subtask T035 – The single `MISSION_LEDGER_NOT_FOUND` refusal at every status door

- **Steps**:
  0. Implement the refusal once, in one helper (`status/ledger_guard.py`) over WP06's seam: read the Mission through the seam; the typed not-found, `EVENTS_12_LOG` or `ledger: events_12` → raise `MISSION_LEDGER_NOT_FOUND`, rendered with both routes (the code and message are in `contracts/cli.md`). Every door calls it first; nothing writes before it answers.
  1. Put the read-before-write guard where every non-create write passes (the write-client seam WP05 and WP15 call), so a path that forgets the entry-point check still cannot write to a Mission with no ledger. `agent mission create`'s `MissionCreated` write is the only write that skips it.
  2. The doors, each refusing identically before any write:
     - `agent tasks status` and the board (`board_status`);
     - `move-task` and `agent status emit` (WP rows);
     - annotations: `agent tasks add-history`, `mark-status`, notes and every `emit_inner_state_changed` path;
     - `next`, including the first `NextStepIssued` with a null `from_step` (it must not start a ledger);
     - `agent action implement` and `review`;
     - `finalize-tasks`: Work Package seeding (WP10) and `WPCreated` / `TasksCompleted`;
     - the specify, plan and tasks lifecycle rows (`SpecifyStarted/Completed`, `PlanStarted/Completed`, `TasksStarted/Completed`), `MissionReopened`, `FollowUpRecorded`, `ReviewerSelfApproval`;
     - `agent decision open`, `resolve`, `defer`, `cancel` (Decision Moment rows);
     - `accept`, `orchestrator-api` accept and consolidate;
     - `consolidate`, through the same path, before its claim;
     - `doctor`, which reports the Mission as `MISSION_LEDGER_NOT_FOUND` with the routes, not as a failure of the repository.
     Any later writer (operational facts, S4) goes through the same seam and inherits the guard.
  3. `consolidate --abort` is not a door: it restores refs, clears the consolidation record and tears down coordination (`_dispatch_abort`, `_teardown_coordination_for_abort` with `persist=False`) and reads or writes no status, so it runs on such a Mission without the read. Confirm that still holds once T034 lands; if it has come to need status, it refuses through the helper like the others and its route is the 12.x release.
  4. Don't catch it and continue anywhere.

### Subtask T036 – Retire the status-log merge driver

- **Steps**:
  1. Remove the `status.events.jsonl` merge driver and its registration (Core no longer keeps the log in git, spec C-008). `.gitattributes:13-14` also registers `decisions.events.jsonl` on `spec-kitty-event-log` (this WP owns `.gitattributes`): once WP15 moves Decision Moment rows to the Mission-level route, no new Mission writes that file, so retire its registration here too unless a reader still needs it; record which. The `mission-events.jsonl` union that `progression_record.py:212` cites is WP15's.
  2. Retire it through the migration rules for projects that installed it (CLAUDE.md, migration ledger; supersede, never edit, a shipped migration).
  3. Keep the other drivers.

### Subtask T037 – Refusal and byte-preservation tests

- **Steps**: in `tests/status/test_closed_mission_refusal.py`:
  - copy a real Events 12 Mission (its `meta.json`, and its `kitty-specs/<m>/status.events.jsonl` and `mission-events.jsonl`);
  - run each door from T035; assert `MISSION_LEDGER_NOT_FOUND`, both routes in the message, that each old log's sha256 is unchanged, and that the service still holds no ledger for the `mission_id` afterwards (no door forked one; `next` and `finalize-tasks` included);
  - the same code for a Mission created on this Core whose `kitty-events/` storage is then removed from the checkout, and for one whose storage holds a hand-planted definition-less row (`EVENTS_12_LOG`; through Core a ledger never mixes rows, since the write service refuses a definition-less row);
  - a freshly created Mission is not refused (WP15's test stays; do not duplicate it).

## Test Strategy

- `python -m pytest tests/status tests/consolidation tests/doctor tests/next -q` (the touched readers' tests), plus `make test-fast`.

## Risks & Mitigations

- **This repository's own `kitty-specs/`** are all Events 12. Tests that read real repository Missions will now refuse. Move them to fixtures. Don't skip them.

## Review Guidance

- Every entry point refuses identically.
- The bytes are unchanged.
- No reader folds a status log in-process.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP07 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
