---
work_package_id: WP18
title: Events 12 vocabulary prep, ahead of the pin bump
dependencies:
- WP17
requirement_refs:
- FR-003
- FR-009
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: a26e29ff9be736b19ce90d8907b70e4c45ae1ee3
created_at: '2026-12-26T15:56:33.506814+00:00'
subtasks:
- T038
- T041
- T086
phase: Phase 2 - Events 13
history:
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: Prompt generated for the 26 Dec Events 13 readiness amendment (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D); T038 and T041 moved from WP08, the zeitgeist bound from WP15 T071
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status_lanes.py
create_intent:
- tests/decisions/test_reopen_pair_in_core.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/status_lanes.py
- src/specify_cli/decisions/index_fold.py
- tests/decisions/test_reopen_pair_in_core.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP18 – Events 12 vocabulary prep, ahead of the pin bump

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP18 --note "..."`.

---

> **No external gate.** This WP lands on Events 12 (`spec-kitty-events>=12.0.0,<13`, unchanged) and must be behaviour-preserving there. WP05's pin bump depends on it. It depends on WP17 only because WP17's lane carries every approved lane; it can start now.

## Why this WP exists

The Events 13.0.0 readiness audit (26 Dec 2026) installed the #428 package and checked every `spec_kitty_events` import in Core. On 13 these are gone, and Core imports them, some at module level, so Core would not import at all after WP05's pin bump:
- `spec_kitty_events.status.Lane` (`src/specify_cli/status_lanes.py:17`, module level);
- `DECISION_POINT_TERMINAL_REOPEN` (`src/specify_cli/decisions/index_fold.py:52`, module level);
- `spec_kitty_events.zeitgeist_attrs` (`src/specify_cli/status/lifecycle_events.py:620`, function level, outside a `try`; #8581 item 1).

The Operator ruled "Prep WP now + fold into WP05" (26 Dec 2026, first-hand; Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D). The parts that are behaviour-preserving on Events 12 land here, first. The parts that are Events 12's own rules (`validate_transition` and the Events 12 recordability, T039; the `doing` alias, T040) and the Events 13 payload builders go with the pin bump, in WP05.

## Objectives & Success Criteria

- `status_lanes.py` imports nothing from `spec_kitty_events`; its constants are Core's, with the same values and order as today.
- The decision-point reopen pair `(deferred, resolved)` is defined once in Core (FR-009), and `decisions/service.py` and the merge driver read it from there. A forced move without an actor or a reason is refused, and a test says so.
- Core no longer imports `spec_kitty_events.zeitgeist_attrs`; the actor-email byte bound and its degrade to `"cli"` are retired.
- Every existing test that covers these behaviours passes unchanged, except tests that asserted the Events import itself.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md` (IC-13, IC-03), `research.md`, `data-model.md` and `contracts/` before you start. The Operator's rulings are in `decisions/`.

- **Constants that stay.** Consolidation and acceptance still compare `approved`, `done` and `canceled` until S4 (spec C-005). Core keeps them as named constants in one place.
- **No bulk rename.** About 545 `Lane.X` uses read Core's own `status.models.Lane` (a `StrEnum` Core defines). Do not touch them. Change only the import source in `status_lanes.py`.
- **Behaviour-preserving.** This WP runs on Events 12. Nothing it changes may alter a move, a fold or a refusal there.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- Before moving this WP to `for_review`, run `python -m tests._support.specimen_matrix --json`, and record its table and first refusal with `add-history` (spec FR-011).
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/specify_cli/status/lifecycle_events.py`: retire the zeitgeist bound (T086); WP15 owns the file
- `src/specify_cli/decisions/service.py`, `src/specify_cli/consolidation/drivers.py`: read the local reopen pair, if either still names the Events constant (T041); WP07 owns `drivers.py`
- `tests/status/test_status_lanes_derivation.py`, `tests/status/test_lifecycle_events.py`: tests that asserted the Events import or the bound (T038, T086)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP18 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T038 – Core-local state constants (moved from WP08)

- **Steps**:
  1. Replace `status_lanes.py`'s `from spec_kitty_events.status import Lane` with Core-local constants: `PACKAGE_LANES` as a literal tuple in today's order, `NON_AUTHORABLE_LANES = {"genesis"}`, and `NEVER_STARTED_LANES` from literals. Keep every exported name and value.
  2. The module docstring says the events package is the lane authority (#6448). That stops being true: say Core keeps these names until S4 and S1b-β retire them.
  3. `tests/status/test_status_lanes_derivation.py` checks the derivation from the package. Keep its literal ratchet (it is the guarantee), and drop only the comparison with the package enum.
  4. Keep `PACKAGE_LANES` / `CANONICAL_LANES` while anything reads them; WP09 deletes what the incumbent lifecycle leaves unused.
- **Notes**: `lifecycle_definition.py:73` (`diary.Lane`) feeds only the Events 12 recordability, which WP05 deletes with the pin bump (T039). Leave it.

### Subtask T041 – The reopen pair in Core (moved from WP08)

- **Steps**:
  1. Define `TERMINAL_REOPEN = frozenset({("deferred", "resolved")})` once in `decisions/index_fold.py`, replacing the `DECISION_POINT_TERMINAL_REOPEN` import, and derive the status pairs from it as today.
  2. `decisions/service._is_allowed_terminal_reopen` and the merge driver (`consolidation/drivers.py:105, 1508-1510`) already delegate to `index_fold.is_allowed_terminal_reopen`. Check that nothing else names the Events constant.
  3. Add `tests/decisions/test_reopen_pair_in_core.py`: deferred → resolved is allowed, canceled stays final, and a forced move without an actor or a reason is refused (FR-009).
- **Parallel?**: yes.

### Subtask T086 – Retire the zeitgeist bound (moved from WP15 T071; #8581 item 1)

- **Steps**:
  1. In `_resolve_local_actor` (`status/lifecycle_events.py`), drop the `ZEITGEIST_ATTRS_MAX_BYTES` import and the email-length degrade. Its only purpose (#74) was to keep a moment from being dropped at Zeitgeist broadcast, a hosted surface removed from open-core in #6164 (Operation Ghost Town, Operator, 26 Dec). Don't relocate the constant or add an alias.
  2. The resolved email, or `"cli"` when none resolves, is the actor, as before.
  3. Rewrite the test that asserted the degrade: a long email is now kept.
- **Notes**: if the `mission.created` v2 shape constrains `actor`, Events owns that validation, and WP15 surfaces its refusal by name.

## Test Strategy

- `python -m pytest tests/status/test_status_lanes_derivation.py tests/status/test_lifecycle_events.py tests/decisions tests/status tests/consolidation/test_stale_fold_conflict.py -q`, plus `make test-fast`.
- Show the change is behaviour-preserving: the same tests pass before and after, save the ones named above.

## Risks & Mitigations

- **Silent drift from the package.** After this WP Core no longer follows the package's lane list. That is intended: Events 13 has none. The literal ratchet keeps Core's list deliberate.

## Review Guidance

- `status_lanes.py` and `index_fold.py` import nothing from `spec_kitty_events`; `zeitgeist_attrs` is imported nowhere.
- The reopen pair has one home, and the force rule has a test.
- No `Lane.X` use was renamed.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP18 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
