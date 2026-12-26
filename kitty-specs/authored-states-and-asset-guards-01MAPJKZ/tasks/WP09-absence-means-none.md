---
work_package_id: WP09
title: Absence means none
dependencies:
- WP01
- WP03
- WP08
requirement_refs:
- FR-005
- SC-005
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T044
- T045
- T046
- T047
- T048
phase: Phase 3 - Core owns its rules
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Events 13 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): scope unchanged; context notes that WP06 removed the Events 12 recordability and the doing alias and WP08 the Events package'
- at: '2026-12-26T19:30:00Z'
  actor: claude
  action: 'Guarantee review applied (DM 01MASSBTG68SMCEZDNRXAV42TP, 01MASSDEFA844XX33R5JWQA7AR): T047 keeps force needs actor and reason; the forced-rewind review_ref check yields to the authored review-ref guard, which force bridges on a declared edge (WP06 T104, T105)'
agent_profile: python-pedro
authoritative_surface: src/runtime/next/
create_intent:
- tests/next/test_absence_means_none.py
execution_mode: code_change
model: ''
owned_files:
- src/runtime/next/lifecycle_definition.py
- src/runtime/next/decision.py
- src/runtime/next/runtime_bridge_guards.py
- src/runtime/next/runtime_bridge_decision_mapping.py
- src/specify_cli/status/wp_state.py
- src/specify_cli/lanes/recovery.py
- tests/next/test_lifecycle_definition.py
- tests/next/test_definition_driven_steps.py
- tests/next/test_absence_means_none.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP09 – Absence means none

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP09 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release (spec C-001), inherited through this WP's dependencies. Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- Core holds no work-package lifecycle of its own (FR-005, direction §3.2; Operator ruling, 25 Dec 2026). These are deleted:
  - `LegacyLifecycle`
  - `legacy_interpretation`
  - `_incumbent_lifecycle`
  - `legacy_step_work`
  - `INCUMBENT_STEP_IDS`
  - `mission_work(None)`
  - the incumbent machine in `status/wp_state.py`

  No step id selects a lifecycle or a step's moves.
- Four cases are kept apart and named:
  - **No Work Packages (legitimate):** a definition with no `work_package_lifecycle` has no Work Packages. Its Mission runs on its own step transitions, and every Work Package command refuses `MISSION_HAS_NO_WORK_PACKAGES`.
  - **Insufficient definition:** a definition that declares `work_package_moves` without a lifecycle is refused at supply with `WORK_PACKAGE_LIFECYCLE_MISSING`, saying what to author.
  - **Unavailable input:** an unreadable record or provider keeps its existing codes.
  - **Unsupported authored semantics:** keeps the existing named refusals.
- A Mission that recorded no definition at all is refused by name. With FR-004, every such Mission is a pre-S1b Mission anyway.
- The CLI verb split (`implement`/`review`, `MissionWork.verb`, `claims`, `handout_states`) stays. It is S1b-β's.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **After the Events 13 cut** (Option C, Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1): WP06 has already removed `lifecycle_definition.py`'s Events 12 recordability (T039) and the `doing` alias (T040), and WP08 has removed the `spec-kitty-events` package. A Mission without Work Packages writes no work-package row through the write seam; its Mission-level rows still go through WP15's route.
- **Call sites that assume a lifecycle** (steps lens, Q4):
  - `transitions.validate_transition(lifecycle=)`, `emit._resolve_work_package_lifecycle`, `transition_pipeline:352`;
  - `tasks_transition_core._decided_by:835`, `lanes/recovery.py:77`;
  - `_refuse_undeclared_withdrawal` (`status/work_package_lifecycle.py:335`);
  - `mission_work`, `decision_mapping._legacy_work`, `runtime_bridge_guards._no_definition_work`, `_first_wp_in_states`;
  - `decision.mission_work_for:550` and `mission_work_at:576`, which fall back to the incumbent on an unreadable record;
  - `mission_definition.code_producing():340`.
- **Tests asserting the legacy reading:**
  - `tests/next/test_lifecycle_definition.py` (`legacy_interpretation` ×4 at `:22, :343-360`);
  - `tests/next/test_definition_driven_steps.py` (`_incumbent_lifecycle` ×3);
  - 14 files calling `work_package_lifecycle(None)` or `mission_work(None)` (steps lens list).
- **Upstream.** Open Packs `cave-dev` and `qa` have `implement`/`review` steps but no lifecycle and no moves. On this Core they are Missions without Work Packages. That is the honest reading. Do not special-case them.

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
- `src/specify_cli/status/transitions.py, emit.py, transition_pipeline.py, work_package_lifecycle.py`: handle a None lifecycle (T046)
- `src/specify_cli/cli/commands/agent/tasks_transition_core.py, tasks_move_task.py`: refusal at the entry point (T046)
- `src/runtime/next/mission_definition.py`: code_producing() without the legacy reading (T044)
- `tests/** that call work_package_lifecycle(None) or mission_work(None)`: rewrite (T048)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP09 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T044 – Delete the incumbent lifecycle and its readers

- **Steps**:
  1. Delete the symbols listed above.
  2. `work_package_lifecycle(definition)` returns `RecordedLifecycle | None`.
  3. `mission_work` requires a definition. A definition without a lifecycle yields a `MissionWork` with no lifecycle and no moves, or `None`; choose one, and make every caller handle it.
  4. Remove the incumbent fallbacks in `decision.mission_work_for` and `mission_work_at`. An unreadable record refuses with its existing code.

### Subtask T045 – Refuse an insufficient definition

- **Steps**:
  1. At supply (the definition loader), a definition with any step declaring `work_package_moves`, or `completes_when` over Work Packages, but no `work_package_lifecycle` is refused `WORK_PACKAGE_LIFECYCLE_MISSING`.
  2. The message names the steps and says to author a `work_package_lifecycle`. It must not name a pack.

### Subtask T046 – A named refusal wherever a lifecycle was assumed

- **Steps**:
  1. At each call site above, handle `None` by refusing `MISSION_HAS_NO_WORK_PACKAGES` at the public entry point (`move-task`, `implement`, `review`, `next` handing out WP work, `lanes/recovery`), or by skipping WP logic where the Mission legitimately has none (`next` advancing step transitions, `code_producing() == False`).
  2. Use one exception type and one renderer.
- **Notes**: several of these files belong to WP04, WP05 and WP08. Make the minimum change and record it.

### Subtask T047 – Remove the incumbent machine in `wp_state.py`

- **Steps**:
  1. Delete the incumbent machine.
  2. Keep `integrity_refusal`'s checks that are keyed to a guarantee (force needs actor and reason; review-ref and review-result evidence on an unforced move), and leave the name-keyed parts in place for S1b-β to re-key (spec "Moved to S1b-β"). Note each in the history. **Guarantee review** (Operator rulings, 26 Dec 2026): the forced-rewind sentinel is retired (WP06 T105), and force bridges the guards of a declared edge only (WP06 T104). So a forced rewind's `review_ref` demand yields to the authored `review-ref` guard, which force bridges; keep no Core check that re-imposes it on a forced move. Force across an undeclared edge is refused before this check runs.

### Subtask T048 – Tests

- **Steps**:
  1. In `tests/next/test_absence_means_none.py`:
     - a Mission Type with steps and transitions but no Work Packages runs through `next` to its end;
     - `move-task` on it refuses `MISSION_HAS_NO_WORK_PACKAGES`;
     - a definition with `work_package_moves` but no lifecycle is refused at `mission-type add` with `WORK_PACKAGE_LIFECYCLE_MISSING`;
     - no `src/` module references `legacy_interpretation` or `INCUMBENT_STEP_IDS` (assert by import failure, not grep).
  2. Rewrite the legacy-reading tests to the recorded lifecycle, or delete them where the guarantee no longer exists, with the reason.

## Test Strategy

- `python -m pytest tests/next tests/status tests/runtime tests/specify_cli/lanes -q`, the 14 indirect test files, plus `make test-fast`.

## Risks & Mitigations

- **Hidden incumbent assumptions** in `next` (the board override and `_LEGACY_DONE_STEP`) are S1b-β's. Touch them only where they call deleted symbols, and keep their behaviour for Missions with a recorded lifecycle.

## Review Guidance

- No symbol of the incumbent lifecycle remains.
- Each of the four cases has a distinct named outcome.
- No Mission-Type branch is added.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP09 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
