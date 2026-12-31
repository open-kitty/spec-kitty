# Mission Specification: Consolidation messages say what is true

**Mission Branch**: `kitty/mission-consolidation-messages-say-what-is-true-01MB6P34`
**Created**: 2026-12-31
**Status**: Draft
**Input**: Issue #8825, items 1 and 3: two consolidation messages a user sees after a landing are inaccurate.
Correct both so they say what is true and give a remedy that works. Not for 4.0.0 final.

## Intent Summary

- **Actor**: a person (or agent) who runs `spec-kitty consolidate`, usually `consolidate --resume`, after work
  moved on a Mission's branch once its landing was verified.
- **Trigger**: consolidation keeps a lane (`Kept <lane> WORKTREE_TIP_MOVED`), or keeps the Mission branch of a
  Mission without a coordination topology (`COORD_MOVED_AFTER_LANDING`).
- **Outcome**: the message tells them what the tool knows and what they can do next, with commands that run
  as printed.
- **Rule**: a message states only what the tool can know. It does not say when a commit was made if it
  cannot tell, and it does not print a command that does nothing in the situation it is printed in.
- **Source of this intent**: the commission of 31 December 2026 and the issue. The one scope question is
  recorded under Clarifications.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A kept lane tells me what to do (Priority: P1)

After a landing was verified I reworked a lane and ran `consolidate --resume`. The run finishes and its lane
cleanup reports the lane as `Kept` with `WORKTREE_TIP_MOVED`. I read the remedy line to learn what is left
on that lane and how to clear it.

**Why this priority**: today the remedy line repeats the problem, ends in a garbled join (`removed., then
run:`) and names a command that removes nothing. The user is left with a lane and no route.

**Independent Test**: reproduce a kept lane with `WORKTREE_TIP_MOVED` in a project without a remote, read the
remedy line, and run each command it prints.

**Acceptance Scenarios**:

1. **Given** a lane whose branch holds a commit made after its tip was proven landed, **When** lane cleanup
   keeps it, **Then** the remedy says the lane's worktree is no longer on its lane branch at the tip that was proven landed, prints a
   command that lists what it holds beyond that tip, and prints the commands that remove the lane's worktree
   and branch.
2. **Given** that remedy in a project with no remote, **When** I run the printed commands as printed,
   **Then** the listing shows the later commit and the removal commands leave no worktree and no branch for
   that lane.
3. **Given** any lane that lane cleanup keeps, whatever the code, **When** the report prints its remedy and
   a follow-up command, **Then** the two are joined as readable text, without a full stop followed by a
   comma.

---

### User Story 2 - A kept Mission branch is described truthfully (Priority: P2)

On a Mission without a coordination topology I committed to the Mission branch after its landing was
verified, and later ran `consolidate --resume`. The run refuses with `COORD_MOVED_AFTER_LANDING` and keeps
the branch.

**Why this priority**: the refusal itself is right and its remedy works; only its account of what happened
is false. It says a commit landed during teardown, although the commit was made before the resume started.

**Independent Test**: reproduce the refusal with a commit made before the resume and read the message.

**Acceptance Scenarios**:

1. **Given** a Mission branch that holds a commit made after the tip recorded for its landing, **When**
   consolidation refuses to delete it, **Then** the message says the branch moved after its tip was recorded
   for the landing, and does not say that a commit landed during teardown or while the branch was being
   deleted.
2. **Given** that message, **When** I run the printed listing command as printed, **Then** it lists the
   later commit.

---

### Edge Cases

- A kept lane whose remedy has no follow-up command (for example a lane with no worktree left): the remedy
  line stands alone, as today.
- A kept lane whose worktree has uncommitted changes as well as a moved tip: the removal command refuses in
  git; the remedy must not print a forcing flag.
- A lane kept with `WORKTREE_TIP_MOVED` because its worktree was switched to another branch or detached,
  with no later commit: the remedy stays true (it asserts no later commit) and the listing prints nothing.
- A lane's worktree detached or switched away from its branch while still at the proven tip: the remedy
  must not say the worktree is not at that tip (review cycle 1, finding 1).
- A coordination Mission whose coordination branch moved between the teardown gate and the delete: its
  message already describes that window correctly and stays as it is.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Readable join on every kept lane | As a user reading the lane cleanup report, I want a kept lane's remedy and its follow-up command joined as readable text, for every code, so that I can read the line. When a kept lane has a remedy that ends a sentence and a follow-up command, the report shall not print a full stop followed by a comma. | High | Open | [build] | no |
| FR-002 | A remedy for a lane that moved after its landing | As a user with a lane kept for `WORKTREE_TIP_MOVED`, I want the remedy to say that the lane's worktree is no longer on its lane branch at the tip that was proven landed, how to list what it holds beyond that tip and how to remove the lane, so that I can finish the cleanup. When lane cleanup keeps a lane with that code, the remedy shall name the listing command and the removal commands for that lane, shall not assert that later commits exist, and shall not name `spec-kitty doctor workspaces --prune`. | High | Open | [build] | no |
| FR-003 | The printed lane commands run as printed | As a user in a project without a remote, I want every command the `WORKTREE_TIP_MOVED` remedy prints to work when I paste it, so that the remedy is one I can follow. When the commands are run as printed against the reproduced lane, the listing shall show the later commit and the removal shall leave neither the lane's worktree nor its branch. | High | Open | [build] | no |
| FR-004 | A truthful account of a kept Mission branch | As a user refused with `COORD_MOVED_AFTER_LANDING` on a Mission without a coordination topology, I want the message to say what the tool knows, so that I am not told about a race that did not happen. When the Mission branch is not at the tip recorded for the landing, the message shall say that it moved after that tip was recorded, shall not assert that later commits exist (the branch may have been rewound), and shall not say that a commit landed during teardown or while the branch was being deleted. | Medium | Open | [build] | no |
| FR-005 | What the refusals do stays the same | As a user, I want the corrected messages to change nothing else, so that scripts and recovery routes keep working. The kept lane shall still be reported under its code with exit 0 after a verified landing; the kept Mission branch shall still be refused with exit 75, its error-code suffix and its listing command; the branch and lane shall still be kept. | High | Open | [ratchet] | yes - paired with FR-002 and FR-004 on the same reproduced situations |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Printed commands work | 100% of the commands printed by the two corrected messages exit 0 when run as printed in the reproduced situation, in a project with no remote. | Usability | High | Open |
| NFR-002 | Verification in proportion | The change adds no test whose only assertion is a message string, other than an assertion of a guarantee named in FR-001 to FR-004; 0 coverage-only tests. | Maintainability | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Text only | No refusal, exit code, error code, kept or removed outcome, or recovery route changes. | Technical | High | Open |
| C-002 | Coordination text untouched | The `COORD_MOVED_AFTER_LANDING` message for a coordination Mission stays as it is. | Technical | High | Open |
| C-003 | Guard texts and backstop untouched | The destructive guard's own remediation texts and the backstop named on the other kept codes stay as they are. | Technical | Medium | Open |
| C-004 | After the release | The change is delivered as a draft pull request for after 4.0.0; it is not part of 4.0.0 final. | Business | High | Open |

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user who meets either message can take the next step from the message alone: every command it prints runs as printed in a project without a remote (2 of 2 messages). - [build] | no-op passable: no
- **SC-002**: Neither message states something the tool cannot know: 0 statements about when a later commit was made. - [build] | no-op passable: no

## Clarifications

- 2026-12-31 Q: The garbled join comes from the shared `Kept`-line renderer and shows on every guard code
  that keeps a lane. Correct it once for all codes, or only reword the `WORKTREE_TIP_MOVED` line? / A:
  once, for all codes; a new remedy only for `WORKTREE_TIP_MOVED`. Answered by the performing agent from
  the commission ("if an item needs more than a text correction, do the honest minimum and say so"); the
  Operator was not asked live. Decision `01MB6P7J5DH37M752146Y0WHZJ`.

## Out of Scope / Non-Goals

- Items 2 and 4 to 10 of the issue.
- The backstop on the other kept codes, which also removes nothing without a remote - noted in
  `research.md`, not taken up.
- The `coordination teardown incomplete:` prefix printed before `COORD_MOVED_AFTER_LANDING` on a Mission
  that has no coordination branch - noted in `research.md`, not taken up.

## Provenance

- Issue #8825 (items 1 and 3) and its comment - the two defects.
- `research.md` in this Mission - where each text is built and what the tool knows at that point.

## Sizing

- **Expected work packages**: 1
- **Expected pull requests**: 1
