# Work Packages: Consolidation messages say what is true

**Inputs**: Design documents from `kitty-specs/consolidation-messages-say-what-is-true-01MB6P34/`
**Prerequisites**: plan.md, spec.md, research.md. No data model, contracts or quickstart: the Mission changes two message texts and defines no interface.
**Tests**: each corrected message gets a test shown to fail on the base sources; the printed commands are run, not string-matched (DIRECTIVE_034, DIRECTIVE_056).
**Organization**: one work package. The two texts live in one subsystem, share the reproduction work and are reviewed as one change; two packages would add a review cycle for about thirty lines.
**Prompt Files**: `tasks/WP01-corrected-kept-lane-and-mission-branch-messages.md`.

## Subtask Format: `[Txxx] [P?] Description`

Subtasks are reference rows; completion is recorded in the status event log.

---

## Work Package WP01: Corrected kept-lane and Mission-branch messages (Priority: P1)

**Goal**: The lane cleanup report and the `COORD_MOVED_AFTER_LANDING` refusal for a Mission without a coordination topology say what is true and print commands that work.
**Independent Test**: reproduce a lane kept with `WORKTREE_TIP_MOVED` and a kept Mission branch in a project with no remote; read both messages; run every command they print.
**Prompt**: `tasks/WP01-corrected-kept-lane-and-mission-branch-messages.md`
**Requirement Refs**: FR-001, FR-002, FR-003, FR-004, FR-005, NFR-001, NFR-002, C-001, C-002, C-003

### Included Subtasks

T001 Acceptance test for the kept lane: a lane moved past its proven tip is kept, its rendered remedy's commands run as printed, the join is readable (`tests/consolidation/`)
T002 Correct the join in `_render_outcome` and compose the `WORKTREE_TIP_MOVED` remedy (`src/specify_cli/consolidation/lane_cleanup.py`)
T003 Correct the non-coordination `COORD_MOVED_AFTER_LANDING` text and pin its guarantee in the existing test (`src/specify_cli/consolidation/phase_teardown.py`, `tests/terminus/`)
T004 Reproduce both situations once in a scratch project with the changed sources and run every printed command
T005 Changelog fragment, recovery-guide check, `ruff`, `mypy`, targeted tests and `make test-fast`

### Implementation Notes

- T001 before T002 where it gives feedback: the test must fail on the base sources. Report the order actually followed.
- The exact remedy wording is settled by T004, not before it.

### Parallel Opportunities

- None worth splitting.

### Dependencies

- None.

### Risks & Mitigations

- `WORKTREE_TIP_MOVED` also covers a worktree on another branch or detached -> the remedy states where the worktree is and does not assert later commits.
- A test that pins wording instead of a guarantee -> assert the run commands' effects and the two named guarantees only.

---

## Dependency & Execution Summary

- **Sequence**: WP01 only.
- **MVP Scope**: WP01.

---

## Requirements Coverage Summary

| Requirement ID | Covered By Work Package(s) |
|----------------|----------------------------|
| FR-001 | WP01 |
| FR-002 | WP01 |
| FR-003 | WP01 |
| FR-004 | WP01 |
| FR-005 | WP01 |
| NFR-001 | WP01 |
| NFR-002 | WP01 |
| C-001 | WP01 |
| C-002 | WP01 |
| C-003 | WP01 |
| C-004 | delivery (draft pull request), no work package |

---

## Subtask Index (Reference)

| Subtask | Work Package | Summary |
|---------|--------------|---------|
| T001 | WP01 | Acceptance test, kept lane |
| T002 | WP01 | Join and `WORKTREE_TIP_MOVED` remedy |
| T003 | WP01 | Mission-branch text and its test |
| T004 | WP01 | Scratch reproduction, commands run |
| T005 | WP01 | Changelog, guide check, static checks, tests |
