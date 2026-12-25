---
work_package_id: WP11
title: Notices for what Core records but does not act on
dependencies:
- WP03
- WP04
requirement_refs:
- FR-008
- SC-003
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: 391c27c44f0bfe4e6425cf3cbae52633829a3ebf
created_at: '2026-12-25T23:06:17.402248+00:00'
subtasks:
- T054
- T055
- T056
- T057
phase: Phase 1 - Asset guards
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/runtime/next/definition_notices.py
create_intent:
- src/runtime/next/definition_notices.py
- tests/next/test_definition_notices.py
execution_mode: code_change
model: ''
owned_files:
- src/runtime/next/definition_notices.py
- tests/next/test_definition_notices.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP11 – Notices for what Core records but does not act on

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP11 --note "..."`.

---

## Objectives & Success Criteria

- Supply (`mission-type add`, `init --mission-type`) prints a notice, human and JSON (`notices: [{code, subject, message}]`, contracts/cli.md), for each semantic Core records but does not act on (FR-008, US4):
  - `EDGE_EVENT_NOT_SELECTING`: WP-edge `event`, "recorded, not used to choose the edge";
  - `TERMINAL_OUTCOME_RECORDED`: terminal `outcome`, "recorded until S4";
  - `GUARD_NETWORK_LIMIT_NOT_ENFORCED`: `limits.network`, "recorded, not enforced";
  - `GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED`: asset guards run with the user's file access;
  - `TRANSITION_ACTION_RECORDED`: `on_transition` actions, if WP04 accepted them, "recorded, not executed until S4".
- `move-task` names the guards it did not evaluate on a rollback it forces itself.
- Supplying research-inquiry gives no "silently ignored" row in the specimen matrix (SC-003).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Model fields:**
  - edge `event` → `Edge.event`;
  - terminal `outcome` → `LifecycleState.outcome`;
  - guard `limits` → `GuardDefinition.limits` (WP04).
  The served path re-emits `outcome` and `limits` (`charter_provider.py:615-633`).
- **Supply output** is at `mission_type.py:1932-1937`, plus the init supply path.
- **Forced rollbacks.** Find where `move-task` forces its own rollback (`grep -n "force" src/specify_cli/cli/commands/agent/tasks_move_task*.py`). S1 records that a Core-forced rollback skips guard evaluation.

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
- `src/specify_cli/cli/commands/mission_type.py, src/specify_cli/cli/commands/init.py`: print notices (T055)
- `src/specify_cli/cli/commands/agent/tasks_move_task*.py`: name skipped guards (T056)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP11 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T054 – Compute supply notices

- **Steps**: `definition_notices.py`: `notices_for(definition) -> tuple[Notice, ...]`, a pure function over the recorded definition model. Order the notices deterministically: code, then subject.

### Subtask T055 – Print notices from supply

- **Steps**:
  1. Call `notices_for` from `mission-type add` and the init supply path.
  2. Print them after the "Supplied Mission Type" line.
  3. Add `notices` to the JSON row.
  These are out-of-map edits to `mission_type.py` and `init.py` (owned by WP03).

### Subtask T056 – Name the guards a forced rollback skipped

- **Steps**: when `move-task` forces a rollback itself, collect the guards on that edge and print `Guards not evaluated on this rollback: <ids>`, plus a JSON field. This is an out-of-map edit to `tasks_move_task*.py`.

### Subtask T057 – Tests

- **Steps**: in `tests/next/test_definition_notices.py`:
  - `notices_for` on a definition with each semantic;
  - `mission-type add` prints them (human and JSON);
  - a forced rollback lists the skipped guards.

## Test Strategy

- `python -m pytest tests/next/test_definition_notices.py tests/specify_cli/cli/commands -k "mission_type or move_task" -q`, plus `make test-fast`.

## Risks & Mitigations

- **Wording must stay true.** If a later WP starts acting on a semantic, its notice must go in the same change.

## Review Guidance

- Every recorded-not-executed semantic of research-inquiry has a notice.
- Notices are pure and deterministic.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP11 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
