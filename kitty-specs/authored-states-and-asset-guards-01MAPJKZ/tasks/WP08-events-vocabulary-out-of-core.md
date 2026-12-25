---
work_package_id: WP08
title: Events vocabulary out of Core
dependencies:
- WP07
- WP04
requirement_refs:
- FR-002
- FR-003
- FR-009
- SC-004
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T038
- T039
- T040
- T041
- T042
- T043
phase: Phase 3 - Core owns its rules
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status_lanes.py
create_intent:
- tests/architectural/test_no_events_state_vocabulary.py
- tests/decisions/test_reopen_pair_in_core.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status_lanes.py
- src/specify_cli/cli/commands/agent/tasks_transition_core.py
- src/specify_cli/decisions/index_fold.py
- src/specify_cli/migration/wp_status_backfill.py
- src/specify_cli/migration/verdict_provenance_backfill.py
- src/specify_cli/migration/backfill_runtime_state.py
- tests/architectural/test_no_events_state_vocabulary.py
- tests/decisions/test_reopen_pair_in_core.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP08 – Events vocabulary out of Core

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP08 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release: spec-kitty-events 13.0.0 tagged and on core's release index, the write and read service clients (#405) published, the launcher contract (#404) and the read fields (#411) included, and every maintained reader on 13 (spec C-001). Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- Core imports no Events state vocabulary or transition rule: no `Lane`, `validate_transition` or `_ALLOWED_TRANSITIONS`, from either `spec_kitty_events.status` or `.diary` (FR-003, SC-004). An architectural gate enforces this and fails when an import is planted.
- S1's Events 12 limits are gone (FR-002):
  - the supply-time recordability check (`_RECORDABLE_*`, `LifecycleNotRecordableError`);
  - `move-task`'s `_events_records_unforced` and `_wire_contract_allows_force_free`.
- The decision-point reopen pair `(deferred, resolved)` is defined once in Core. Force requires an actor and a reason, which a test covers (FR-009).
- Status migrations that write raw rows are retired.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Imports to remove** (Events lens):
  - `status_lanes.py:17` (`status.Lane`);
  - `tasks_transition_core.py:283-284, 883-885` (`validate_transition`, `Lane`, `StatusTransitionPayload`);
  - `lifecycle_definition.py:62` (`diary.Lane`), `:121-148` (`_events_accepts_first_move`, `_RECORDABLE_*`, `LifecycleNotRecordableError`);
  - `decisions/index_fold.py:52` (`DECISION_POINT_TERMINAL_REOPEN`, removed in 13);
  - `status/transitions.py:51-68` `ALLOWED_TRANSITIONS`.
- **Constants that stay.** Consolidation and acceptance still compare `approved`, `done` and `canceled` until S4 (spec C-005). Make them Core-local named constants in one place, not Events imports.
- **`doing` alias.** `resolve_lane_alias` runs at about 10 input boundaries and would rewrite an authored state named `doing`.
- **Migration rules.** CLAUDE.md "Migration Ledger Model": never edit a shipped migration. Supersede it through `SUPERSEDED_MIGRATIONS`, or retire a non-migration command with a named refusal.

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
- `src/runtime/next/lifecycle_definition.py`: remove Events 12 recordability (T039)
- `src/specify_cli/status/transitions.py`: remove ALLOWED_TRANSITIONS (T039)
- `src/specify_cli/decisions/service.py, src/specify_cli/consolidation/drivers.py`: point at the local reopen pair (T041)
- `input-boundary modules calling resolve_lane_alias`: drop the alias (T040)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP08 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T038 – Core-local state constants

- **Steps**:
  1. Replace `status_lanes.py`'s Events `Lane` import with Core-local constants for the names Core still compares: the consolidation and acceptance predicates, until S4.
  2. Keep `PACKAGE_LANES` / `CANONICAL_LANES` only if still used after WP09. Otherwise mark them for WP09's deletion.

### Subtask T039 – Remove Events transition rules and the Events 12 checks

- **Steps**:
  1. Delete `_events_records_unforced`, `_wire_contract_allows_force_free` and their call sites in `tasks_transition_core.py`.
  2. Delete `_RECORDABLE_*`, `_events_accepts_first_move` and `LifecycleNotRecordableError` in `lifecycle_definition.py` (an out-of-map edit; WP09 owns the file). Remove the refusal `LIFECYCLE_NOT_RECORDABLE`.
  3. Delete `status/transitions.py` `ALLOWED_TRANSITIONS` and its users (an out-of-map edit; WP04 owns the file).
  4. Legality comes only from the recorded lifecycle and Core's integrity checks.
- **Notes**: S1's test `tests/status/test_recorded_lifecycle_legality.py::test_an_edge_events_12_cannot_record_is_refused_at_the_move_and_writes_nothing` asserted the Events 12 limit. Replace it with one asserting that a non-incumbent edge is admitted.

### Subtask T040 – Remove the `doing` alias

- **Steps**: stop resolving `doing` to `in_progress` at every input boundary. A Mission with a recorded lifecycle (all of them, after WP09) takes state names as authored. A `doing` typed against a lifecycle without that state is refused as an unknown state.

### Subtask T041 – The reopen pair in Core

- **Steps**:
  1. Define `TERMINAL_REOPEN = {("deferred", "resolved")}` once in `decisions/index_fold.py`.
  2. Point `decisions/service._is_allowed_terminal_reopen` and the merge driver (`consolidation/drivers.py:105, 1508-1510`) at it.
  3. Add `tests/decisions/test_reopen_pair_in_core.py`, plus a test that a forced move without an actor or a reason is refused.
- **Parallel?**: yes.

### Subtask T042 – Retire raw-row status migrations

- **Steps**:
  1. For `migration/wp_status_backfill.py`, `migration/verdict_provenance_backfill.py` and `services/backfill_runtime_state.py`: if they are registered migrations, supersede them (`SUPERSEDED_MIGRATIONS`, CLAUDE.md).
  2. If they are commands, make them refuse with a named code pointing at close-and-keep.
  3. Never let them write a row without `definition`.

### Subtask T043 – Architectural gate

- **Steps**: `tests/architectural/test_no_events_state_vocabulary.py` scans `src/` imports with an AST, and fails on any import of `Lane`, `validate_transition`, `_ALLOWED_TRANSITIONS`, `SyncLane`, `LANE_ALIASES` or `DECISION_POINT_TERMINAL_REOPEN` from `spec_kitty_events`. Prove it fails with a planted import in a temp file, as the negative control.

## Test Strategy

- `python -m pytest tests/architectural/test_no_events_state_vocabulary.py tests/decisions tests/status tests/next -q`, the touched migration tests, plus `make test-fast`.

## Risks & Mitigations

- **About 545 `Lane.X` uses.** Most stay as Core-local constants until S4 and S1b-β. Do not rename them wholesale (a bulk edit); change only the import source.

## Review Guidance

- The gate exists and has a negative control.
- No Events 12 check remains.
- The reopen pair has one home.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP08 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
