---
work_package_id: WP04
title: Asset guards decide moves
dependencies:
- WP02
- WP03
requirement_refs:
- C-004
- FR-006
- NFR-001
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: 789a5f1a52cb706f91a645a3af4628036591fc3f
created_at: '2026-12-25T21:49:12.913542+00:00'
subtasks:
- T017
- T018
- T019
- T020
- T021
- T022
phase: Phase 1 - Asset guards
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/guards/
create_intent:
- tests/status/guards/test_asset_guard_moves.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status/guards/evaluation.py
- src/specify_cli/status/guards/context.py
- src/specify_cli/status/guards/__init__.py
- src/specify_cli/status/transitions.py
- src/runtime/next/runtime_bridge_engine.py
- tests/status/guards/test_asset_guard_moves.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP04 – Asset guards decide moves

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP04 --note "..."`.

---

## Objectives & Success Criteria

- A Work Package move, or a guarded step transition, whose edge carries an `asset:` guard is decided by running that guard through WP02's runner, only when the Mission's recorded copy carries an execution grant (WP03).
- Outcomes (FR-006; data-model.md):
  - `passed` admits the move;
  - `failed`, `unavailable` and `unauthorised` refuse it, each naming the guard, the edge and the cause.
  - Nothing is written on a refusal.
- `on_indeterminate` applies to `unavailable` only, never to `unauthorised`.
- Guards are evaluated before the status write, outside any lock (research R-5).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Today:**
  - `_check_implementation` (`src/runtime/next/lifecycle_definition.py:583-596`) raises `GUARD_ASSET_UNSUPPORTED` for every `asset:` guard;
  - `evaluation.py:54-79` refuses non-builtins;
  - `status/transitions.py:144-177` (`_guards_verdict`) builds `GuardInputs` but does not pass `wp_id`;
  - `GuardInputs` (`guards/context.py:36-60`) has no repository root or Mission directory;
  - step transitions go through `runtime_bridge_engine.py:106-115`.
- **Parameters.** Use the generic set Core publishes: `repository_root`, `mission_directory` (the Mission's PRIMARY planning directory, the one `frozen_definition` reads), `work_package_id` and `workspace` (the WP's resolved workspace path, when one exists). Omit any value Core lacks. Never add a Mission-Type key (research R-1; Decision Moment 01MAQAGA9YH0R5RM8AV8S597AN).
- **Purity.** The evaluation docstring says it reads no git, files or log. An asset guard breaks that, so update the docstring to say where side effects begin.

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
- `src/runtime/next/lifecycle_definition.py`: asset reference and executable check (T017)
- `src/specify_cli/coordination/status_transition.py, src/specify_cli/status/transition_pipeline.py`: evaluation ordering outside locks (T020)
- `src/specify_cli/cli/commands/agent/tasks_move_task.py`: refusal rendering (T021)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP04 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T017 – Load-time check of asset references and executables

- **Steps**:
  1. In `lifecycle_definition.py`, replace the blanket `GUARD_ASSET_UNSUPPORTED` with a check: `asset:<id>` resolves to a recorded sidecar whose `executable` is well formed (`runtime` known, `min_version` parseable, `entry` inside `assets/`).
  2. Extend `GuardDefinition` with the asset reference and `limits`.
  3. A malformed one refuses supply by name.
  4. Add `on_transition` to the accepted transition fields only if Charter rc.6 requires it to be accepted. If accepted, it is recorded, not executed; WP11's notice names it.
- **Notes**: this is an out-of-map edit to `lifecycle_definition.py`, which WP09 owns. Keep it to these functions.

### Subtask T018 – Generic execution facts in the guard context

- **Steps**:
  1. Add the four facts to `GuardInputs`, plus the Mission's recorded copy (for assets and grant).
  2. Fill them in `_guards_verdict` from the transition: pass the `wp_id`; resolve the Mission directory and the workspace through the existing resolvers. Never reconstruct worktree paths (CLAUDE.md).
- **Files**: `guards/context.py`, `status/transitions.py`.

### Subtask T019 – Dispatch built-in and asset guards

- **Steps**:
  1. In `evaluation.py`, dispatch on the guard's implementation.
  2. For `asset:`:
     - no grant: `unauthorised`, and the runner is not called;
     - otherwise build the `GuardRequest` and call the runner.
  3. Map `passed` to admit, `failed` to refuse, and `unavailable` to refuse unless `on_indeterminate` admits. Check that the authored values exist in `guard.schema.json`; don't invent one.
  4. Keep the built-in path unchanged.

### Subtask T020 – Evaluate before the write, outside any lock

- **Steps**:
  1. Trace where `_guards_verdict` runs relative to `BookkeepingTransaction` and the status lock (`coordination/status_transition.py`, `status/transition_pipeline.py`).
  2. If evaluation happens while a lock is held, move asset-guard evaluation ahead of acquiring it. The status read must still decide on the state held. Re-check that state after acquiring the lock, and refuse if it moved (no blind retry).
  3. Document the ordering in the module docstring.
- **Notes**: those two files are owned by WP05. Make the smallest out-of-map change, and record it.

### Subtask T021 – Name the outcome in every refusal

- **Steps**:
  1. Give `move-task` (human and `--json`), `next` and the step-transition path refusal codes `GUARD_FAILED`, `GUARD_UNAVAILABLE` and `GUARD_UNAUTHORISED`, with guard id, edge (`from -> to`, `event`), cause and findings.
  2. Follow the existing refusal-rendering helpers; no new rendering style.
  3. Make step transitions (`runtime_bridge_engine.py`) use the same evaluation.

### Subtask T022 – Move-level tests

- **Steps**: in `tests/status/guards/test_asset_guard_moves.py`, build a small pack in `tmp_path`: a 3-state lifecycle with one edge guarded by an asset guard that passes when a file exists in `mission_directory`. Then:
  - granted, file present: the move is admitted and the row is written;
  - granted, file absent: `GUARD_FAILED` with the finding, and nothing written;
  - granted, guard exits 2: `GUARD_UNAVAILABLE`;
  - granted, guard sleeps past its limit: `GUARD_UNAVAILABLE` within limit + 2 s;
  - not granted: `GUARD_UNAUTHORISED`, the guard did not run (assert a marker file it would write is absent), and nothing written;
  - a step transition guarded the same way, through `next`.
  Use the public `move-task` entry point.

## Test Strategy

- `python -m pytest tests/status tests/next tests/runtime -q`, plus `make test-fast`.

## Risks & Mitigations

- **Lock ordering (T020)** is the subtle part. A guard evaluated against a state that then changes must not admit a move from the new state.
- **Parameter values** must be absolute or relative paths as the guard/1 parameters allow; keep them strings.

## Review Guidance

- `unauthorised` never runs code.
- Each of the four outcomes is named distinctly.
- No branch names a Mission Type or state.
- Evaluation happens outside locks.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP04 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
