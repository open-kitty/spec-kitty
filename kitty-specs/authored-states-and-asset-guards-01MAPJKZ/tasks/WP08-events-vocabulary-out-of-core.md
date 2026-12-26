---
work_package_id: WP08
title: Events vocabulary out of Core
dependencies:
- WP07
- WP04
requirement_refs:
- FR-003
- SC-004
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T042
- T043
phase: Phase 3 - Core owns its rules
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment (Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D): T038 and T041 moved to WP18; T039 and T040 moved to WP05; T042 path corrected'
agent_profile: python-pedro
authoritative_surface: tests/architectural/test_no_events_state_vocabulary.py
create_intent:
- tests/architectural/test_no_events_state_vocabulary.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/migration/wp_status_backfill.py
- src/specify_cli/migration/verdict_provenance_backfill.py
- src/specify_cli/migration/backfill_runtime_state.py
- tests/architectural/test_no_events_state_vocabulary.py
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

- Core imports no Events state vocabulary or transition rule: no `Lane`, `validate_transition` or `_ALLOWED_TRANSITIONS`, from either `spec_kitty_events.status` or `.diary` (FR-003, SC-004). An architectural gate enforces this and fails when an import is planted. WP18 and WP05 remove the imports; this WP proves none is left and keeps it so.
- Status migrations that write raw rows are retired.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Imports already removed before this WP** (readiness audit B1): `status_lanes.py:17` and `decisions/index_fold.py:52` by WP18; `tasks_transition_core.py:283-284, 900-902`, `lifecycle_definition.py:73, 152` and `status/transitions.py` `ALLOWED_TRANSITIONS` by WP05 with the pin bump. If the gate finds one left, remove it here and record the rationale.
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
- `src/specify_cli/upgrade/supersession.py`: supersede the raw-row migrations, if they are registered migrations (T042)
- Any `src/` module where the gate finds an Events vocabulary import left behind (T043)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP08 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Moved out of this WP (26 Dec 2026, Decision Moment 01MASGBG66E2PQ8TDJQJJKMH5D)

Events 13 removes names Core imports at module level, so WP05's pin bump could not import Core while these fixes waited here (readiness audit B1). The Operator ruled "Prep WP now + fold into WP05":
- **T038** (Core-local state constants) and **T041** (the reopen pair in Core, with its force-rule test) moved to **WP18**, which lands on Events 12 ahead of WP05.
- **T039** (Events transition rules and the Events 12 checks) and **T040** (the `doing` alias) moved to **WP05**: they are Events 12's own rules, not behaviour-preserving there, so they go with the pin bump.

What remains here is the retirement of the raw-row migrations and the gate that keeps the vocabulary out.

### Subtask T042 – Retire raw-row status migrations

- **Steps**:
  1. For `migration/wp_status_backfill.py`, `migration/verdict_provenance_backfill.py` and `migration/backfill_runtime_state.py` (the step text said `services/`; corrected 26 Dec): if they are registered migrations, supersede them (`SUPERSEDED_MIGRATIONS`, CLAUDE.md).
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
- No migration writes a row without `definition`.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP08 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
