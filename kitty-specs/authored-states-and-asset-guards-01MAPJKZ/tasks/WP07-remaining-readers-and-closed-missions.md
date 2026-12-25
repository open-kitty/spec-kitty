---
work_package_id: WP07
title: Remaining readers and the closed-Mission refusal
dependencies:
- WP06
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
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/
create_intent:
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
- A Mission whose log holds any row without `definition` (an Events 12 log) is refused by name at every CLI entry point, with the 12.x route, and its log's bytes are unchanged (FR-004, SC-002).
- No compatibility reader is built (C-007; direction §3.7).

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
- `CLI command modules for the entry points in T035`: refusal rendering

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

### Subtask T035 – Closed-Mission refusal at every entry point

- **Steps**:
  1. Make every CLI entry point that touches a Mission's status refuse `MISSION_CLOSED_EVENTS_12` with the route: `agent tasks status`, `move-task`, `next`, `agent action implement` and `review`, `accept`, `consolidate`, `doctor`, `finalize-tasks`.
  2. Use one rendering helper.
  3. Don't catch it and continue anywhere.
- **Notes**: `doctor` reports a closed Mission as closed, not as a failure of the repository.

### Subtask T036 – Retire the status-log merge driver

- **Steps**:
  1. Remove the `status.events.jsonl` merge driver and its registration (Core no longer keeps the log in git, spec C-008).
  2. Retire it through the migration rules for projects that installed it (CLAUDE.md, migration ledger; supersede, never edit, a shipped migration).
  3. Keep the other drivers.

### Subtask T037 – Refusal and byte-preservation tests

- **Steps**: in `tests/status/test_closed_mission_refusal.py`:
  - copy a real Events 12 Mission log fixture;
  - run each entry point from T035; assert the code and route, and that the log's sha256 is unchanged;
  - a mixed log (Events 12 and 13 rows) is refused the same way.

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
