---
work_package_id: WP01
title: Fixture re-pin and the row factory
dependencies:
- WP16
requirement_refs:
- FR-005
- FR-011
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: 3c2850df1a0eefafc20fc46bb78f94168f645b24
created_at: '2026-12-26T02:50:05.179617+00:00'
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: Phase 0 - Foundations
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: tests/_support/
create_intent:
- tests/_support/status_rows.py
- tests/_support/specimen_matrix.py
- tests/_support/test_specimen_matrix_harness.py
execution_mode: code_change
model: ''
owned_files:
- tests/_support/mission_definition.py
- tests/_support/fixtures/open_packs/**
- tests/_support/status_rows.py
- tests/_support/specimen_matrix.py
- tests/_support/test_specimen_matrix_harness.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 – Fixture re-pin and the row factory

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP01 --note "..."`.

---

> **External gate: holds.** Open Packs v0.5.0 is released (tag object ee07bc34, commit 1db6950a43; checked 26 Dec 2026 02:50 UTC).
>
> **Depends on WP16** (planning amendment, 26 Dec 2026; Decision Moment 01MARNKGS9YAJR4JMPRTN23ZGD). v0.5.0's foundation work-package lifecycle carries `on_transition: [{executor_action: land}]` on `approved -> done`, which this Core refused (`MISSION_DEFINITION_UNSUPPORTED_FIELD`; this WP's history, 26 Dec 02:52). WP16 makes Core record it without executing it. Re-pin only on a base that includes WP16, and vendor the release **unmodified**: no overlay, no dropped key.

## Objectives & Success Criteria

- The test suite runs on Open Packs definitions that author work-package lifecycles. The pinned software-dev references the foundation `work-package` lifecycle and declares `work_package_moves` and `completes_when`.
- The pinned set also includes `packs/analysis-research` (research-inquiry: lifecycle, guards, assets), so later WPs and WP13 can supply it.
- Tests build status rows through one shared factory, `tests/_support/status_rows.py`. WP05 changes the row shape there once, instead of in about 265 files.
- `python -m tests._support.specimen_matrix` runs the research-inquiry matrix in a scratch project and prints each step with the first refusal (spec FR-011, research R-8).
- `make test-fast` and the `tests/next`, `tests/status` and `tests/runtime` directories pass on the new pin.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- The current pin is `tests/_support/mission_definition.py:34`, `OPEN_PACKS_SHA = 138e9173…`, which vendors six Mission Types. None of them declares `work_package_lifecycle`, so software-dev runs under Core's legacy reading today. That is asserted at `tests/next/test_lifecycle_definition.py:343`. WP09 deletes the legacy reading. This WP makes the suite independent of it first.
- CLAUDE.md: "Test fixtures supply a pinned copy of the Open Packs definitions (`tests/_support/mission_definition.py`); that pin is a test fact, not a Core runtime pin."
- Research R-8 lists the matrix steps.
- Rows: data-model.md, "Work-package status row".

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
- `tests/next/test_lifecycle_definition.py and other test files the re-pin breaks`: repaired to the recorded lifecycle (T005)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP01 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T001 – Vendor the released Open Packs 0.5.0 definitions as the test pin

- **Purpose**: the fixtures must author lifecycles, as the released packs do.
- **Steps**:
  1. Clone or fetch `open-kitty/open-packs` and check out the 0.5.0 release commit. Record the tag and the commit SHA.
  2. Under `tests/_support/fixtures/open_packs/<release sha>/`, vendor the files the pinned Mission Types need:
     - `packs/foundation`: the software-dev and plan Mission Types and their step prompts and templates, `lifecycles/work-package.lifecycle.yaml`, and the guards it names;
     - `packs/planning-analysis`: `missions/research/**` (at v0.5.0 `research` is here, not in foundation);
     - `packs/writing`: `missions/documentation/**`;
     - `packs/quality-assurance`: `missions/qa/**`;
     - `packs/cave-kitty`: `missions/cave-dev/**`;
     - `packs/analysis-research`: `missions/research-inquiry/**`, `lifecycles/**`, `guards/**`, `assets/**`.
     Plus whatever each of these references from another pack (lifecycles, guards); check each loads through the public supply route.
     Keep the layout the definition loader expects; read `_stage_pack_mission_type` in `src/runtime/next/mission_definition.py`.
  3. Update `OPEN_PACKS_SHA` and the release note constant, and add `research-inquiry` to `PINNED_MISSION_TYPES` only if shared fixtures should supply it by default. Otherwise expose a separate constant for it.
  4. Delete the old `138e9173…` vendored tree once nothing references it. `ALL_PINNED_MISSION_TYPES` also needs `documentation`, `qa` and `cave-dev`, so they are vendored from v0.5.0 above before the old tree goes.
  5. Retire the `requirement_kinds` overlay (`REQUIREMENT_KINDS_REVISION`): v0.5.0 carries `requirement_kinds` itself, and the pinned files must equal the release.
- **Files**: `tests/_support/mission_definition.py`, `tests/_support/fixtures/open_packs/**`.
- **Notes**: copy exactly; edit no vendored file. If a released definition still fails to load on a base that includes WP16, stop and report the code; do not patch the fixture.

### Subtask T002 – Teach the fixture loader to copy lifecycles, guards and assets

- **Purpose**: a test project supplied from the pin must get the lifecycle, guards and, for research-inquiry, assets, the way `mission-type add <pack root>` would.
- **Steps**: make the helper that installs pinned definitions into a test project supply them through the public route (`mission-type add` or the same staging function), not by copying a partial tree by hand. Assets are copied into the record only once WP03 lands. Until then the helper must not fail when `assets/` is present.
- **Files**: `tests/_support/mission_definition.py`.

### Subtask T003 – One shared status-row factory for tests

- **Purpose**: one place that knows the row shape.
- **Steps**:
  1. Create `tests/_support/status_rows.py` with `transition_row(wp_id, from_lane, to_lane, *, at=None, actor="test", force=False, reason=None, definition=None, **extra) -> dict` and `write_rows(path, rows)`.
  2. Under Events 12 (today), emit today's row shape and ignore `definition` unless the package accepts it. Mark the single switch point with a comment, for WP05 to flip.
  3. Add a helper `definition_ref_for(mission_dir)` that reads the recorded definition and returns `{lifecycle_id, definition_ref, revision}` (data-model.md).
- **Parallel?**: yes, with T004.
- **Notes**: don't migrate the 265 raw-row tests here. Migrate only the tests T005 must touch anyway. WP05 migrates the rest as the switch breaks them.

### Subtask T004 – Specimen matrix harness for research-inquiry

- **Purpose**: FR-011 says the matrix is re-run at each WP and reported.
- **Steps**:
  1. `tests/_support/specimen_matrix.py`: in a temp project, supply research-inquiry from the pin, then run the steps of research R-8 through the public CLI with `CliRunner` or a subprocess.
  2. Stop at the first refusal, and print a table: step, command, result (ok / refused `<code>`).
  3. Make it runnable as `python -m tests._support.specimen_matrix`, with an optional `--json`.
  4. Add `tests/_support/test_specimen_matrix_harness.py`, asserting that the harness reports a refusal code, not a crash, on today's Core.
- **Parallel?**: yes, with T003.
- **Notes**: the harness asserts nothing about Core's state; it reports. Today's expected first refusal is at supply (`LIFECYCLE_NOT_RECORDABLE` or `GUARD_ASSET_UNSUPPORTED`).

### Subtask T005 – Repair tests the re-pin breaks

- **Purpose**: keep each guarantee covered on the new pin.
- **Steps**:
  1. Run `tests/next`, `tests/status`, `tests/runtime`, `tests/specify_cli/coordination` and `tests/integration`, then `make test-fast`.
  2. For each failure, classify it: a test asserting software-dev runs under the legacy reading (rewrite it to assert the recorded lifecycle decides), a fixture path change (update), or a real regression (stop and report).
  3. Record each repaired file and the reason in the WP history (out-of-map edits).
- **Notes**: if a test needs the legacy reading to exist, leave it for WP09, which deletes the reading, and say so in the history.

## Test Strategy

- `python -m pytest tests/_support tests/next tests/status tests/runtime -q`, then `make test-fast`.
- The harness test proves the matrix runs and reports a code.

## Risks & Mitigations

- **Gate not met.** Without #511 the specimen guards read top-level keys; the matrix would then record them as unavailable, which is honest but blocks WP13. Do not vendor an unreleased commit.
- **Fixture size.** Vendor only what the pinned types need.

## Review Guidance

- The pin names a released Open Packs tag and commit.
- No vendored file differs from the release.
- The row factory is the only place in `tests/_support` that writes the row shape.
- The harness runs and reports.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP01 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
