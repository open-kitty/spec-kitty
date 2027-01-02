# Mission Specification: Mission work leaves the root checkout alone

**Mission Branch**: `kitty/mission-mission-work-leaves-root-checkout-01MBANT1`
**Created**: 2027-01-02
**Status**: Draft
**Input**: Operator ruling of 21 December 2026 on #7909, #7919 and #7974, and the Operator's go-ahead of 2 January 2027 for "a Mission that makes `mission create` put each default Mission in its own worktree, with an explicit option to use the root checkout instead".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Starting a Mission does not move me (Priority: P1)

A developer has a repository open on their own branch, perhaps with uncommitted changes. They (or their agent) create a Mission. The folder they have open stays on their branch, with their changes untouched. The answer says where the Mission's files are.

**Why this priority**: it is the reported defect (#7909) and the ruling's core.

**Independent Test**: create a default Mission from a branch with uncommitted work; compare the root checkout's branch, tip and `git status` before and after.

**Acceptance Scenarios**:

1. **Given** the root checkout on `feat/x` with an uncommitted edit, **When** a Mission is created without `--topology`, **Then** the root checkout is still on `feat/x` at the same commit with only that edit, and the Mission branch is checked out in the Mission's own worktree, which holds the Mission's files.
2. **Given** the same start, **When** the create fails part-way, **Then** no Mission branch, worktree or folder remains, and the same create can be run again.
3. **Given** a user who wants to work in the folder they have open, **When** they create the Mission with `--topology single_branch`, **Then** create behaves as it did before this change.

---

### User Story 2 - A small Mission runs to its landing from its own worktree (Priority: P1)

An agent takes a Mission with one or two work packages from specification to landing. Every command, started from the root checkout, finds the Mission, and every prompt names the worktree as the place to work.

**Why this priority**: without it, story 1 creates Missions that cannot be finished.

**Independent Test**: drive create, plan, finalize, implement, review, accept and consolidate for a small Mission with the root checkout on the user's branch throughout.

**Acceptance Scenarios**:

1. **Given** a small default Mission, **When** it is finalized, implemented, reviewed, accepted and consolidated, **Then** its changes are on the target branch, the worktree and Mission branch are gone, and the root checkout changed branch in no step before the landing.
2. **Given** uncommitted code in the Mission's worktree, **When** the Mission is accepted or consolidated, **Then** the command refuses and names the files.
3. **Given** one work package in progress in the worktree, **When** a second one is started there, **Then** it is refused as occupied.

---

### User Story 3 - Finalizing a large Mission does not move me (Priority: P1)

**Why this priority**: it is #7919.

**Independent Test**: finalize a Mission with four work packages in separate lanes, with the root checkout on the user's branch and a local edit in it.

**Acceptance Scenarios**:

1. **Given** a default Mission in its own worktree, **When** `finalize-tasks` settles it with lanes, **Then** the root checkout is untouched and the same worktree becomes the coordination worktree.
2. **Given** the same Mission, **When** a later step of that finalize fails, **Then** the Mission is back in its unsettled state with its worktree, its branch tip and its files intact.

---

### User Story 4 - Missions already under way keep working (Priority: P1)

**Independent Test**: a default Mission whose branch the root checkout holds (the shape the 4.0.0 release writes) is finalized, implemented and landed.

**Acceptance Scenarios**:

1. **Given** such a Mission, **When** any later command runs, **Then** it behaves as before this change, including the move of the root checkout when it settles with lanes.

### Edge Cases

- The Mission branch already exists: create refuses, as today, before it writes anything.
- The worktree path exists already: create refuses and names it.
- The worktree folder was deleted by hand: commands refuse and name the command that restores it. They do not advise switching the root checkout.
- A second Mission with the slug of one that lives in a worktree: reported as a duplicate, as today.
- The user's root checkout is on the target branch at the landing: the landing updates it, as today.
- The user discards the Mission while its worktree has uncommitted files: refused or announced, never silently deleted.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Create leaves the root checkout alone | When a Mission is created without `--topology`, the system shall leave the root checkout's branch, commit, index and files as they were, uncommitted changes included. | High | Open | [build] | no |
| FR-002 | The Mission has its own checkout from create | When such a Mission is created, the system shall check its branch out in a worktree of its own and write and commit the Mission's files there only. | High | Open | [build] | no |
| FR-003 | Failed create leaves nothing | If a create fails after it made the branch or the worktree, the system shall remove both, so that the same create can be repeated. | High | Open | [build] | no |
| FR-004 | Explicit root checkout | Where the user passes `--topology single_branch`, the system shall create the Mission as before this change. | High | Open | [ratchet] | yes - paired with FR-001 on the same fixture |
| FR-005 | The answer names the places | When create succeeds, the system shall report the root checkout's branch, the Mission branch and the folder that holds the Mission's files, each as it is after the command. | High | Open | [build] | no |
| FR-006 | The branch verdict answers for the Mission's checkout | When the create, plan-setup or prerequisites command reports whether the branch matches, the system shall judge the checkout that holds the Mission branch. | High | Open | [build] | no |
| FR-007 | Finalize a small Mission in place | When a Mission that lives in its own worktree settles on one branch, the system shall finalize it there. | High | Open | [build] | no |
| FR-008 | Finalize a large Mission without moving the root checkout | When such a Mission settles with lanes, the system shall use its existing worktree as the coordination worktree and leave the root checkout unchanged. | High | Open | [build] | no |
| FR-009 | Undo keeps the Mission's checkout | If a finalize that settled such a Mission fails afterwards, the system shall restore the unsettled state without removing the worktree or losing its files. | High | Open | [build] | no |
| FR-010 | Work packages run in the Mission's checkout | When a work package of a one-branch Mission is implemented or reviewed, the system shall resolve, check, lock and describe the checkout that holds the Mission branch. | High | Open | [build] | no |
| FR-011 | One writer per checkout | If a work package is already in progress in that checkout, the system shall refuse to start another there. | High | Open | [build] | no |
| FR-012 | Branch facts come from the Mission's record | When a work package moves, the system shall take the target branch from the Mission's record, not from the branch the root checkout is on. | High | Open | [build] | no |
| FR-013 | Accept sees uncommitted work | If the Mission's checkout has uncommitted changes, the system shall refuse acceptance and name them; changes in an unrelated root checkout shall not block it. | High | Open | [build] | no |
| FR-014 | Consolidate sees uncommitted work | If the Mission's checkout has uncommitted changes, the system shall refuse to consolidate before any branch moves. | High | Open | [build] | no |
| FR-015 | Landing completes and cleans up | When such a Mission lands, the system shall record the landing on the target branch and remove the worktree and the Mission branch, or keep both when the user asked to keep either. | High | Open | [build] | no |
| FR-016 | Discard | When such a Mission is discarded, the system shall remove its worktree and branch without switching the root checkout, and shall not delete uncommitted files without naming them first. | Medium | Open | [build] | no |
| FR-017 | Missing worktree | If no checkout holds the Mission branch of such a Mission, the system shall refuse and name the command that restores the worktree. | Medium | Open | [build] | no |
| FR-018 | Duplicate slugs | When a Mission is created with the slug of a live Mission that lives in its own worktree, the system shall answer as it does for one in the root checkout. | Medium | Open | [build] | no |
| FR-019 | Missions under way | While the root checkout holds a Mission's branch, the system shall behave as before this change. | High | Open | [ratchet] | yes - paired with FR-007, FR-008 and FR-010 |
| FR-020 | Record and guidance | The topology ADR shall carry the amendment, and Core's own guidance (help, skills, docs, agent instructions) shall describe where a Mission's files are. | High | Open | [evidenced-by-run] docs gates and review | n-a |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | No loss of work | In 100% of the fault-injected create and finalize failures, every file and commit that existed before the command still exists after it. | Reliability | High | Open |
| NFR-002 | No write on the user's branch | Across the whole small-Mission and large-Mission journeys, the root checkout's branch gets 0 commits before the landing. | Reliability | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | One way to find the checkout | Which checkout holds a Mission is read through the existing holder lookup; no second rule and no new stored key. | Technical | High | Open |
| C-002 | Settled decisions stand | The size rule, the one-time settlement, the landing rules and the explicit-topology rules (ADR 2026-11-06-3 and its amendments) are unchanged. | Technical | High | Open |
| C-003 | Recorded prompts | `branch_matches_target` keeps its meaning since #7594 (on the Mission's planning branch); recorded step prompts that stop on `false` must keep working. | Technical | High | Open |
| C-004 | No change to the Events services or to Charter | The change stays inside Core. | Technical | High | Open |

### Key Entities

- **Root checkout**: the folder the user has open; the repository's main working tree.
- **Mission branch**: `kitty/mission-<slug>-<mid8>`, on which a default Mission's files and, for a small Mission, its code are written until it lands.
- **Mission worktree**: the linked worktree that holds the Mission branch from create on. When the Mission settles with lanes it is the coordination worktree.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A small and a large default Mission each go from create to landing with the root checkout on the user's branch, unswitched, until the landing - [build] | no-op passable: no
- **SC-002**: A Mission created by the 4.0.0 layout (root checkout on the Mission branch) goes from finalize to landing unchanged - [ratchet] | no-op passable: yes, paired with SC-001
- **SC-003**: Uncommitted work in the Mission worktree is named, and never lost, by accept, consolidate, discard and a failed finalize - [build] | no-op passable: no

## Clarifications

- 2026-12-21 Q: who owns the root checkout? / A: "Core mints the topic branch without switching the human's checkout", for create, settlement and #7974's shared-checkout case (Operator, on #7909).
- 2027-01-02 Q: go ahead with a worktree per default Mission and an explicit option for the root checkout, knowing that small Missions are then written and built under `.worktrees/`? / A: "yes, proceed" (Operator).

## Out of Scope / Non-Goals

- `--start-branch` and explicit topologies that switch to a target the user named: that is the explicit authorisation (rulings of 2026-12-03 and 2026-12-10).
- The step prompts in Open Packs: changed there, as a follow-up.
- The name of the worktree folder: it keeps the `-coord` suffix.
- Installing project dependencies in the new worktree: as with lane worktrees, the user's tooling does this.

## Provenance

- #7909, #7919, #7974 with the Operator rulings recorded on them (2026-12-10 and 2026-12-21).
- ADR `docs/adr/4.x/2026-11-06-3-topology-is-settled-once-at-first-finalize.md`.

## Sizing

- **Expected work packages**: 5
- **Expected pull requests**: 1
