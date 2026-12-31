# Implementation Plan: Consolidation messages say what is true

**Branch**: `kitty/mission-consolidation-messages-say-what-is-true-01MB6P34` | **Date**: 2026-12-31 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/consolidation-messages-say-what-is-true-01MB6P34/spec.md`

## Summary

Two messages `spec-kitty consolidate` prints after a verified landing are corrected (issue #8825, items 1
and 3). The lane cleanup report joins a kept lane's remedy and follow-up command readably for every code,
and gives `WORKTREE_TIP_MOVED` a remedy of its own whose commands run as printed. The
`COORD_MOVED_AFTER_LANDING` text for a Mission without a coordination topology states what the tool knows
and no longer says when the later commit was made. No refusal, exit code or outcome changes.

## Technical Context

**Language/Version**: Python 3.11+ (the repository's floor; no new syntax needed)
**Primary Dependencies**: none added; standard library, `typer`/`rich` as already used by the two modules
**Storage**: N/A
**Testing**: pytest, in `tests/consolidation/` and `tests/terminus/`, against real git repositories in a
temporary directory (the existing fixtures of those directories); `mypy --strict` and `ruff` on the touched
files
**Target Platform**: the CLI's platforms (Linux, macOS, Windows); the printed commands are plain git
**Project Type**: single
**Performance Goals**: none; the texts are composed once per kept lane or refusal
**Constraints**: text only (spec C-001 to C-003); function complexity stays at or under 15
**Scale/Scope**: two source modules, about 30 changed lines, plus their tests and one changelog fragment

## Engineering Alignment

- Planning questions asked of a person: none. The commission fixes the scope and the one scope question is
  recorded in the spec's Clarifications. The remaining unknowns are facts of the code and were read.
- The join is corrected where the line is rendered; the new remedy is composed where lane-specific
  remedies already are; the refusal text is corrected where it is raised. No new module, no new option.

## Charter Check

Governance was read from the step prompt (Charter activation `spec-kitty`, 38 items in force for
`software-dev/plan`) and from the repository's own `AGENTS.md` and `.kittify/charter/charter.md`, which come
first. Items that bear on this plan:

| Item | Standing | How the plan meets it |
|---|---|---|
| DIRECTIVE_056, Purpose before proxy (repository: binding) | binds | Verification follows the guarantee: printed commands are run, not string-matched. No coverage-only test. If the diff-cover gate cannot be met without one, the PR says so. |
| DIRECTIVE_041, Tests as scaffold | binds | Existing tests that pin the changed wording are judged one by one; an assertion is re-pinned only where the wording is the guarantee. |
| DIRECTIVE_044 / `canonical-source-unification` | binds | One owner per text: renderer for the join, `lane_cleanup` for lane remedies, `phase_teardown` for the refusal. |
| DIRECTIVE_024, DIRECTIVE_025, RECONCILE_CHANGE_SCOPE_TENSIONS | lenient | Smallest file set first. No campsite cleaning beyond the functions touched; none is planned. |
| Charter, ATDD-first (C-011) | binds | The acceptance test for each message must fail on the base sources and pass on the final commit; the actual order of writing is reported, not staged. |
| NO_FULL_HEAVY_SUITES_IN_MISSION | binds | Targeted test files and `make test-fast` only. |
| DIRECTIVE_045 / DIRECTIVE_046 | binds | Draft pull request to `main` from a topic branch; the Operator merges. |
| Charter Standing Order 3, mission tracer files | departure | Not seeded. For one work package of text corrections, three tracer files would be compliance artefacts; decisions are in `research.md`, friction goes in the run report and the PR. |
| Charter Standing Order 1, adversarial squad at planning point-cuts | advisory, not used | Two text corrections do not warrant several lenses. One review by a different agent under a reviewer profile at the review step. |

Post-design re-check: no new conflict.

## Project Structure

### Documentation (this mission)

```
kitty-specs/consolidation-messages-say-what-is-true-01MB6P34/
|-- spec.md
|-- research.md          # discovery findings and decisions; extended below in Phase 0
|-- plan.md              # this file
|-- checklists/requirements.md
|-- decisions/           # the one scope decision
`-- tasks.md, tasks/     # created by the tasks step
```

No interfaces: the Mission changes two message texts. No `contracts/`, no `data-model.md` and no
`quickstart.md` are created. The lane cleanup report's JSON keys (`remedy`, `command`) keep their names and
types; for a `WORKTREE_TIP_MOVED` lane `command` becomes `null`, as it already is for other lanes whose
backstop does not apply.

### Source Code (repository root)

```
src/specify_cli/consolidation/
|-- lane_cleanup.py       # _render_outcome (join); remedy for WORKTREE_TIP_MOVED
`-- phase_teardown.py     # _tip_moved_teardown_error, the non-coordination text
tests/consolidation/      # lane cleanup report and remover tests
tests/terminus/           # COORD_MOVED_AFTER_LANDING tests
docs/changelog/unreleased/ # one fragment
docs/guides/how-to/recovery/recover-from-interrupted-merge.md  # only if it quotes a changed text
```

**Structure Decision**: existing modules and test directories only.

## Phase 0: Research

Recorded in [research.md](research.md) (discovery). Added while planning, by reading:

- **Q2, tests that quote the texts.** `tests/consolidation/test_lane_remover_proof_unavailable_7325.py`
  compares the remedy line of a lane whose remedy is a sentence fragment with `", then run: "`; that case is
  unchanged by the plan (the join changes only after a remedy that ends a sentence).
  `tests/consolidation/test_lane_cleanup_auto_rebase_6736.py` reads the detail text ("moved after its tip
  was validated"), which is not changed. `tests/terminus/test_coord_moved_after_landing_exit_code.py`,
  `tests/terminus/test_coord_teardown_cas_branch_delete.py` and
  `tests/consolidation/test_resume_refuses_moved_work_8746.py` cover `COORD_MOVED_AFTER_LANDING`; they
  assert `NOT deleted`, which stays.
- **Q3, guides.** No page under `docs/guides`, `docs/api`, `docs/architecture` or `docs/development` quotes
  "landed during teardown", the garbled join or the `WORKTREE_TIP_MOVED` remedy text. The recovery guide is
  re-read at implementation for a statement about what to do with a kept lane.
- **What `WORKTREE_TIP_MOVED` means in the guard.** The worktree's `HEAD` is not the proven tip, or it is no
  longer on the lane's branch (another branch, or detached). The remedy therefore says where the worktree
  is and lists what it holds beyond the proven tip from the worktree itself; it does not assert that there
  are later commits when there may be none.
- **Q1, exact commands**: stays open by design; settled at implementation by running them.

## Phase 1: Design

### Kept line join (FR-001)

`_render_outcome` prints the follow-up command after the remedy. When the remedy already ends a sentence
(`.`, `!` or `?`), the command follows as its own sentence, `Then run: <command>`. Otherwise today's
`, then run: <command>` stays. A remedy with no command prints alone, as today.

### `WORKTREE_TIP_MOVED` remedy (FR-002, FR-003)

Where a guard refusal becomes a kept lane (two sites in `lane_cleanup.py`, one per remover), a refusal with
code `WORKTREE_TIP_MOVED` gets a remedy composed for the lane instead of the guard's statement:

1. what is known: the worktree is not at the tip that was proven landed (the detail line already names
   where it is now);
2. a command that lists what the worktree holds beyond that tip;
3. what to do with it: land what belongs on the target as a new change;
4. the commands that remove the lane's worktree and branch afterwards, without a forcing flag on the
   worktree removal.

No follow-up command (`command` is `None`): the prune backstop cannot act on such a lane. The exact wording
and commands are settled by running them against a reproduced lane (research Q1).

### `COORD_MOVED_AFTER_LANDING`, no coordination topology (FR-004)

The text says the Mission branch is at `<now>`, not at `<recorded>`, the tip recorded for the landing, that
it holds commits made after that tip, and that it was not deleted. The listing command, the advice and the
error-code suffix stay. The coordination text is untouched.

### Verification design (NFR-001, NFR-002, FR-005)

- **Kept lane**: one test at the remover and report level on a real git repository: a lane worktree moved
  past its proven tip is kept; the rendered remedy line's commands are extracted and run as printed; the
  listing shows the later commit and afterwards neither worktree nor branch exists. The same rendered block
  is checked for the join. This fails on the base sources (the base line prints no such commands and the
  garbled join).
- **Join for a guard sentence**: covered by the rendered block above (a guard refusal other than
  `WORKTREE_TIP_MOVED` on the same fixture if the fixture offers one cheaply; otherwise the renderer is
  exercised with one kept result whose remedy ends a sentence).
- **Mission branch text**: in the existing test of the non-coordination refusal, the assertion that names
  the guarantee: the message does not claim a commit landed during teardown, and the printed listing
  command runs and lists the later commit where the test has a real repository.
- **Unchanged behaviour (FR-005)**: the existing tests of exit code 75, the kept branch and the kept lane's
  code stay green unchanged; they are the positive controls on the same situations.
- **By hand, once**: both situations reproduced in a scratch project with the changed sources, and every
  printed command run. Recorded in the PR as what was and was not verified.

## Complexity Tracking

No violation to justify.

## Implementation Concern Map

### IC-01 - Kept lane line

- **Purpose**: A kept lane's remedy reads as text and, for a lane that moved after its landing, names
  commands that work.
- **Relevant requirements**: FR-001, FR-002, FR-003, FR-005, NFR-001, NFR-002
- **Affected surfaces**: `src/specify_cli/consolidation/lane_cleanup.py`, `tests/consolidation/`
- **Sequencing/depends-on**: none
- **Risks**: `WORKTREE_TIP_MOVED` also covers a worktree switched to another branch or detached; the remedy
  must stay true there.

### IC-02 - Mission branch kept after the landing

- **Purpose**: The refusal for a Mission without a coordination topology says what the tool knows.
- **Relevant requirements**: FR-004, FR-005, NFR-001, NFR-002
- **Affected surfaces**: `src/specify_cli/consolidation/phase_teardown.py`, `tests/terminus/` (or
  `tests/consolidation/test_resume_refuses_moved_work_8746.py`, whichever holds the non-coordination case)
- **Sequencing/depends-on**: none
- **Risks**: none beyond wording.

### IC-03 - Record of the change

- **Purpose**: Users learn of the corrected messages; docs do not contradict them.
- **Relevant requirements**: FR-002, FR-004
- **Affected surfaces**: `docs/changelog/unreleased/`, the recovery guide only if it contradicts the new
  remedy
- **Sequencing/depends-on**: IC-01, IC-02
- **Risks**: none.
