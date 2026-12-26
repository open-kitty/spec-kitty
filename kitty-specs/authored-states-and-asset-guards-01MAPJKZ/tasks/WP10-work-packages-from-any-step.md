---
work_package_id: WP10
title: Work Packages from any authored step
dependencies:
- WP06
- WP09
- WP15
requirement_refs:
- FR-015
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T049
- T050
- T051
- T052
- T053
phase: Phase 4 - Work Packages anywhere
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: owns mission_finalize_bootstrap.py; its WPCreated and TasksCompleted leg goes through the Mission-level route, so WP10 depends on WP15'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Events 13 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): depends on WP06 (the work-package write seam) instead of WP05; T050 seeds the first row as a TransitionRow (kind transition, from_lane null) through WP06''s path and writes WPCreated and TasksCompleted as Mission-row variants through WP15''s writer (one envelope, no aggregate_id)'
agent_profile: python-pedro
authoritative_surface: src/specify_cli/cli/commands/agent/
create_intent:
- tests/specify_cli/cli/commands/agent/test_finalize_any_step.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/cli/commands/agent/tasks_finalize.py
- src/specify_cli/cli/commands/agent/tasks_finalize_validation.py
- src/specify_cli/cli/commands/agent/mission_finalize.py
- src/specify_cli/cli/commands/agent/mission_finalize_lanes.py
- src/specify_cli/cli/commands/agent/mission_finalize_validation.py
- src/specify_cli/cli/commands/agent/mission_finalize_bootstrap.py
- tests/specify_cli/cli/commands/agent/test_finalize_any_step.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP10 – Work Packages from any authored step

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP10 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release (spec C-001), inherited through this WP's dependencies. Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- Core's Work Package files (`tasks/WP##.md`) and `spec-kitty agent mission finalize-tasks` work from any step of a Mission whose recorded definition authors a `work_package_lifecycle` (FR-015; Decision Moment 01MAQ8GQ5DNTMH7QM6CN9CBEGG). No step id gates it.
- Each new Work Package starts in the lifecycle's initial state, with a first row `from_lane: null` written through the service.
- A Mission without Work Packages refuses `MISSION_HAS_NO_WORK_PACKAGES`.
- In a research-inquiry Mission at `frame-question`, `finalize-tasks` creates the lines of inquiry in `proposed`, and `next` then hands out `investigate`.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **The finalize modules** are `mission_finalize*.py` and `tasks_finalize*.py`. Find every check that assumes the `tasks` step, a `tasks.md` from the software-dev template, the `planned` lane or software-dev ownership rules. Use `grep -n "tasks\b\|planned\|step" src/specify_cli/cli/commands/agent/*finalize*.py`.
- **Topology settlement** (`lanes/topology_settlement.py`): at most two WPs or one code lane stays `single_branch`; otherwise `lanes_with_coord`. A research line owns no code, so it belongs on a planning lane.
- **`next`.** A moving step with zero Work Packages is held (#8454). After finalization the hold lifts through the authored `completes_when`, with no step-name rule.
- **The pack side.** The research-inquiry step guidance must name this route; the Lab owns that under #507. The tests here use a minimal pack fixture whose `frame-question`-like step is followed by `finalize-tasks`.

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
- `src/specify_cli/lanes/topology_settlement.py`: planning-lane classification for non-code WPs, if needed (T051)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP10 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T049 – Remove step-name gates from finalization

- **Also (found by the SaaS-residue Op):** `tasks_finalize.py:616` calls the non-existent `_tasks.emit_error_logged` inside `contextlib.suppress(Exception)`, so it is a silent no-op. Remove the dead call: there is no `ErrorLogged` emitter to restore. Let the original exception's handling stand, and add a test that a finalize failure is reported, not swallowed, if none exists.


- **Steps**:
  1. Remove or re-key every check that requires the Mission to be at, or past, a `tasks` step.
  2. The only precondition is a recorded `work_package_lifecycle`, plus today's integrity checks (ownership, dependencies, requirement refs where the spec has them).
  3. Requirement mapping must not demand software-dev `FR-` refs when the Mission has no `spec.md`. Make it apply only where the Mission's artifacts carry requirements.

### Subtask T050 – Seed Work Packages in the initial state

- **Steps**:
  1. Seed each WP's first row at the recorded lifecycle's `initial` (not `planned`), through WP06's write path (a `TransitionRow`, `kind: transition`, `from_lane: null`, `to_lane` the lifecycle's `initial`, `definition` set).
  2. A re-run of finalize seeds only new WPs.
  3. The finalize leg also writes `WPCreated` and `TasksCompleted` (`mission_finalize_bootstrap.py:955-1027`). On Events 13 they are Mission-level `.v2` rows: write them with WP15's Mission-row builders and writer (Events 13's one envelope `{event_type, at, payload}`, no `aggregate_*`; the payload carries `mission_id` and `definition`; read the `WPCreated` payload from the released `contracts/mission-write` bundle, not from memory).
  4. The first WP row is `from_lane: null` at the lifecycle's `initial`, written through WP06's write path; the service accepts a first move from `null` for a WP that holds no state (continuity, proposal §3.3).

### Subtask T051 – Lanes for Work Packages that own no code

- **Steps**:
  1. A WP whose `owned_files` is empty, or confined to the Mission directory or `docs/`, is a planning-lane WP.
  2. Make sure finalize does not require `owned_files` globs to match code, and that `lanes.json` is written.
  3. Check `resolve_workspace_for_wp` resolves such a WP without `MissingLanesError`.

### Subtask T052 – `next` after finalization from a non-`tasks` step

- **Steps**: in a fixture Mission, `next` at the step that creates WPs, then `finalize-tasks`, then `next` again: it advances by the authored transition and hands out the first moving step's work. No change should be needed beyond the deleted legacy reading; if one is, make it generic and record it.

### Subtask T053 – Tests

- **Steps**: in `tests/specify_cli/cli/commands/agent/test_finalize_any_step.py`:
  - a minimal pack with a non-software lifecycle (`proposed -> working -> settled`) and a first step that opens WPs;
  - finalize from that step creates WPs in `proposed`;
  - a Mission without Work Packages refuses;
  - software-dev's finalize at `tasks` still behaves as before.

## Test Strategy

- `python -m pytest tests/specify_cli/cli/commands/agent tests/lanes tests/next -q` (the finalize test files: `grep -rl finalize tests/ | head`), plus `make test-fast`.

## Risks & Mitigations

- **Finalize assumptions are spread across many modules.** Change rules, not names. Software-dev's journey must not change (NFR-003).

## Review Guidance

- No step-name check remains in finalize.
- WPs start in the authored initial state.
- Software-dev behaves as before.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP10 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
