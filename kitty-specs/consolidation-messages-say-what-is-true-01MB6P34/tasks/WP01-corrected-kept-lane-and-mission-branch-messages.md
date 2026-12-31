---
work_package_id: WP01
title: Corrected kept-lane and Mission-branch messages
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- NFR-001
- NFR-002
- C-001
- C-002
- C-003
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
phase: Phase 1 - Correct the two messages
history:
- at: '2026-12-31T18:50:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/consolidation/
create_intent:
- tests/consolidation/test_lane_cleanup_tip_moved_remedy_8825.py
- docs/changelog/unreleased/8825-consolidation-messages.fixed.md
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/consolidation/lane_cleanup.py
- src/specify_cli/consolidation/phase_teardown.py
- tests/consolidation/test_lane_cleanup_tip_moved_remedy_8825.py
- tests/terminus/test_coord_moved_after_landing_exit_code.py
- docs/changelog/unreleased/8825-consolidation-messages.fixed.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 - Corrected kept-lane and Mission-branch messages

## Do This First: Load Agent Profile

Load an agent profile for the role below and behave according to its guidance before parsing the rest of this prompt. With Spec Kitty: `spec-kitty agent profile show python-pedro`, or read the profile from the project's Charter directly (activation `spec-kitty`, kind `agent_profile`).

- **Role**: `implementer`
- **Profile override**: `python-pedro`
- **Agent/tool**: set at claim

---

## IMPORTANT: Review Feedback

**Read this first if you are implementing this task!**

- **Has review feedback?**: Check the WP's status for a review reference (`review_ref` in `spec-kitty agent tasks status`).
- **You must address all feedback** before your work is complete.
- **Report progress**: record what you changed with `spec-kitty agent tasks add-history WP01 --note "..."`.

---

## Review Feedback

*[If this WP was returned from review, the reviewer feedback reference appears in the status event log.]*

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

---

## Objectives & Success Criteria

Two messages of `spec-kitty consolidate` are corrected (issue #8825, items 1 and 3):

1. The lane cleanup report joins a kept lane's remedy and its follow-up command readably, for every code (FR-001).
2. A lane kept with `WORKTREE_TIP_MOVED` gets a remedy that says where the worktree is, how to list what it holds beyond the proven tip, and how to remove the lane; no prune backstop (FR-002). The printed commands run as printed in a project without a remote (FR-003, NFR-001).
3. `COORD_MOVED_AFTER_LANDING` for a Mission without a coordination topology says the branch is not at the tip recorded for the landing and holds later commits; it no longer says a commit landed during teardown (FR-004).
4. Nothing else changes: codes, exit codes, kept outcomes, the coordination text, the guard's own texts (FR-005, C-001 to C-003).

Done when the acceptance tests fail on the base sources and pass on the final commit, both situations were reproduced once with the changed sources and every printed command ran, and the static checks and targeted tests are green.

## Context & Constraints

- Read first: `kitty-specs/consolidation-messages-say-what-is-true-01MB6P34/spec.md`, `plan.md` (Phase 1: Design, Verification design) and `research.md` (where each text is built, what the tool knows there).
- Governance: the repository's `AGENTS.md` and `.kittify/charter/charter.md` come first. From the Charter activation `spec-kitty`, read at least DIRECTIVE_056 (Purpose before proxy), DIRECTIVE_041 (Tests as scaffold), DIRECTIVE_034 and the tactic `function-over-form-testing` before writing tests. The step prompt lists everything in force.
- `WORKTREE_TIP_MOVED` is raised by `git/destructive_guard.py::_assert_worktree_at_tip` when the worktree's `HEAD` is not the proven tip **or** is no longer on the lane's branch. The remedy must be true in both cases.
- The remedy must not print a forcing flag for the worktree removal. A worktree with uncommitted changes is then refused by git, which is right.
- The JSON form of the report keeps its keys; for this code `command` becomes `null`.
- Complexity ceiling 15 (`ruff` C901); a repeated literal used three times becomes a constant.

## Branch Strategy

- **Strategy**: {{branch_strategy}}
- **Planning base branch**: {{planning_base_branch}}
- **Merge target branch**: {{merge_target_branch}}

> These fields are filled at finalization (`spec-kitty agent mission finalize-tasks`). Do NOT change them by hand.

Start this work package through the implement action: `spec-kitty agent action implement WP01 --agent <name> --mission consolidation-messages-say-what-is-true-01MB6P34`.

## Subtasks & Detailed Guidance

### Subtask T001 - Acceptance test for the kept lane

- **Purpose**: pin FR-001 to FR-003 where a user meets them: the rendered report.
- **Steps**: in a new test file, build a real git repository with a lane worktree on a lane branch (reuse the fixtures of `tests/consolidation/test_lane_remover_guard_binding.py` or `test_lane_cleanup_auto_rebase_6736.py`; do not hand-roll a parallel one if a helper fits). Land the lane's tip on the target, add one commit on the lane afterwards, run the lane cleanup through `GuardedLaneRemover` and render the report. From the remedy line take the commands between backticks and run each as printed from the repository root. Assert: the lane is `kept` with `WORKTREE_TIP_MOVED`; the listing prints the later commit; after the removal commands neither the worktree directory nor the branch exists; the rendered block holds no full stop followed by a comma; the prune backstop is not on that lane's lines.
- **Files**: `tests/consolidation/test_lane_cleanup_tip_moved_remedy_8825.py` (new).
- **Parallel?**: no.
- **Validation**: the test fails on the base sources (run it before T002, or with the source change stashed) for the reason it is written for.
- **Notes**: if the fixture cheaply offers another guard refusal (for example a dirty worktree), check the join on it in the same test; otherwise exercise `_render_outcome` through `LaneCleanupReport.render_lines()` with one kept result whose remedy ends a sentence and one whose remedy is a fragment (the fragment keeps `, then run:`).

### Subtask T002 - The join and the `WORKTREE_TIP_MOVED` remedy

- **Purpose**: FR-001, FR-002.
- **Steps**: in `_render_outcome`, when the remedy ends a sentence, print the follow-up command as its own sentence (`Then run: <command>`); otherwise keep `, then run: <command>`. Where a `DestructiveOpRefused` becomes a kept result (both removers), route `WORKTREE_TIP_MOVED` to a remedy composed for the lane, with `command=None`. Use `destructive_guard.shell_command` for the printed commands so paths are quoted for the platform's shell.
- **Files**: `src/specify_cli/consolidation/lane_cleanup.py`.
- **Parallel?**: no.
- **Validation**: T001 passes; `tests/consolidation/test_lane_remover_proof_unavailable_7325.py`, `test_lane_cleanup_auto_rebase_6736.py`, `test_lane_remover_guard_binding.py` and `test_lane_cleanup_kept_report.py` stay green without edits. If one of them needs an edit, say why in the history note.
- **Notes**: the detail line already names where the worktree is now; do not repeat it in the remedy.

### Subtask T003 - The Mission-branch text

- **Purpose**: FR-004.
- **Steps**: in `_tip_moved_teardown_error`, change only the text for `coordination=False`: the branch is at `<now>`, not at `<recorded>`, the tip recorded for the landing; it holds commits made after that tip; it was NOT deleted; then the existing listing command, advice and error-code suffix. In `tests/terminus/test_coord_moved_after_landing_exit_code.py` (or the test that already builds this refusal for a Mission without coordination), assert the guarantee: the message does not say a commit landed during teardown. If a test already reproduces this refusal on a real repository (`tests/consolidation/test_resume_refuses_moved_work_8746.py`), prefer running the printed listing command there over a string check; record an out-of-map edit with a one-line rationale.
- **Files**: `src/specify_cli/consolidation/phase_teardown.py`, `tests/terminus/test_coord_moved_after_landing_exit_code.py`.
- **Parallel?**: no.
- **Validation**: the assertion fails on the base sources; the coordination text is byte-identical to the base.

### Subtask T004 - Reproduce once and run the commands

- **Purpose**: NFR-001, SC-001: evidence from a real run, not only from fixtures.
- **Steps**: in a scratch project outside the repository, with this checkout's own environment (`uv sync --frozen --all-extras`, then its `.venv/bin/spec-kitty`), reproduce (a) a lane kept with `WORKTREE_TIP_MOVED` and (b) a Mission branch kept with `COORD_MOVED_AFTER_LANDING` on a Mission without coordination. Earlier reproduction scripts exist on this machine under `~/.local/share/departure2/evidence/8746/remediation/scripts/`; reuse them if they fit. Run every command the two messages print, as printed. Keep the output for the pull request.
- **Files**: none in the repository.
- **Parallel?**: no.
- **Validation**: every printed command exits 0 and does what the message says.
- **Notes**: if a full reproduction through `consolidate` costs more than the change deserves, say so, reproduce what is cheap and state plainly what was not run.

### Subtask T005 - Record and checks

- **Purpose**: users learn of the change; the gates are met honestly.
- **Steps**: add `docs/changelog/unreleased/8825-consolidation-messages.fixed.md` in the style of `docs/changelog/unreleased/README.md`. Re-read `docs/guides/how-to/recovery/recover-from-interrupted-merge.md` for a statement the new remedy contradicts; change it only then (out-of-map, with a rationale). Run `uv run --frozen ruff check` and `ruff format --check` on the touched files, `mypy --strict` as the repository configures it on the two modules, the touched and neighbouring test files, the terminology guard, and `make test-fast`.
- **Files**: `docs/changelog/unreleased/8825-consolidation-messages.fixed.md`.
- **Parallel?**: no.
- **Validation**: commands and counts recorded for the pull request.

## Test Strategy (required)

- Owed tests: T001 (new file) and the T003 assertion. Both fail on the base sources.
- Positive controls for "nothing else changed": the existing tests named in T002 and T003, unchanged.
- No test for the changelog fragment or for the scratch reproduction.
- Commands (from the repository root, with this checkout's environment):
  - `uv run --frozen pytest tests/consolidation/test_lane_cleanup_tip_moved_remedy_8825.py tests/consolidation/test_lane_remover_proof_unavailable_7325.py tests/consolidation/test_lane_cleanup_auto_rebase_6736.py tests/consolidation/test_lane_remover_guard_binding.py tests/consolidation/test_lane_cleanup_kept_report.py -q`
  - `uv run --frozen pytest tests/terminus/test_coord_moved_after_landing_exit_code.py tests/terminus/test_coord_teardown_cas_branch_delete.py tests/consolidation/test_resume_refuses_moved_work_8746.py -q`
  - `uv run --frozen pytest tests/architectural/test_no_legacy_terminology.py -q`
  - `uv run --frozen mypy --strict src/specify_cli/consolidation/lane_cleanup.py src/specify_cli/consolidation/phase_teardown.py` (or the repository's configured form)
  - `make test-fast`
- Do not run `tests/architectural/` as a directory, `make test-full`, or any whole-repository suite.

## Risks & Mitigations

- A remedy that is true for a lane with later commits but false for a detached or switched worktree -> word it from what the guard knows.
- Diff-cover below 90% without a coverage-only test -> say so in the pull request; do not add one.

## Review Guidance

- Run the new test against the base sources and see it fail for the stated reason.
- Read both corrected texts as a user would, against `research.md`: does each sentence state something the code knows at that point?
- Check that the coordination text and the guard's texts are unchanged, and that no existing test was edited to pass.
- Look for disproportionate testing as well as for a missing guarantee.

## Progress & Status

Progress, history, and status live in the status event log, never in this prompt file.

- **Record a progress note**: `spec-kitty agent tasks add-history WP01 --note "<what you did>"`
- **Change WP status**: `spec-kitty agent tasks move-task WP01 --to <status>`
- **View history and status**: `spec-kitty agent tasks status --mission consolidation-messages-say-what-is-true-01MB6P34`
