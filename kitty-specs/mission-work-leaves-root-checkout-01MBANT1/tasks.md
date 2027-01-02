# Work Packages: Mission work leaves the root checkout alone

The readers change first (WP01 to WP03); create changes only after them, so no intermediate state can lose work. MVP: WP01 to WP04 together; no smaller part is safe to release.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Add a test helper that puts a default Mission's branch in its worktree and the root checkout on the user's branch | WP01 | no |
| T002 | Make the status read door and the legacy check find a default Mission's directory in the checkout that holds its branch | WP01 | no |
| T003 | Settle with lanes from the worktree | WP01 | no |
| T004 | Undo without touching a checkout | WP01 | no |
| T005 | Name the restoring command when no checkout holds the branch | WP01 | no |
| T006 | Resolve a one-branch Mission's work packages to the checkout that holds its branch | WP02 | no |
| T007 | Count writers in that checkout | WP02 | no |
| T008 | Take the target branch from the Mission's record | WP02 | no |
| T009 | Check uncommitted Mission files where they are | WP02 | no |
| T010 | Say the right place in prompts and messages | WP02 | no |
| T011 | Accept reads uncommitted work in the holder | WP03 | no |
| T012 | Consolidate refuses uncommitted work in the holder before any branch moves | WP03 | no |
| T013 | Record the landing on the target's copy | WP03 | no |
| T014 | Remove the worktree, then the branch | WP03 | no |
| T015 | Discard without switching the root checkout | WP03 | no |
| T016 | Mint the branch and its worktree before the scaffold | WP04 | no |
| T017 | Undo a failed create completely | WP04 | no |
| T018 | Report the places and judge the verdict by the holder | WP04 | no |
| T019 | Notice a live Mission with the same slug in a worktree | WP04 | no |
| T020 | Keep explicit `single_branch` as it is | WP04 | no |
| T021 | Move the shared test builders to the folder create reports | WP04 | no |
| T022 | Drive a small and a large Mission from create to landing | WP04 | no |
| T023 | Amend ADR 2026-11-06-3 | WP05 | no |
| T024 | Correct the guides, references and context pages | WP05 | no |
| T025 | Correct Core's skills and agent instructions | WP05 | no |
| T026 | Write the changelog fragment and regenerate the command reference through its generator | WP05 | no |

## WP01 - Find and finalize a Mission that its worktree holds

**Prompt**: `tasks/WP01-find-and-finalize-a-mission-held-by-its-worktree.md`
**Requirements**: FR-007, FR-008, FR-009, FR-017, FR-019, NFR-001
**Dependencies**: None

T001 Add a test helper that puts a default Mission's branch in its worktree and the root checkout on the user's branch (WP01)
T002 Make the status read door and the legacy check find a default Mission's directory in the checkout that holds its branch (WP01)
T003 Settle with lanes from the worktree (WP01)
T004 Undo without touching a checkout (WP01)
T005 Name the restoring command when no checkout holds the branch (WP01)

## WP02 - Work packages run in the Mission's checkout

**Prompt**: `tasks/WP02-work-packages-run-in-the-mission-checkout.md`
**Requirements**: FR-010, FR-011, FR-012, FR-019, NFR-002
**Dependencies**: WP01

T006 Resolve a one-branch Mission's work packages to the checkout that holds its branch (WP02)
T007 Count writers in that checkout (WP02)
T008 Take the target branch from the Mission's record (WP02)
T009 Check uncommitted Mission files where they are (WP02)
T010 Say the right place in prompts and messages (WP02)

## WP03 - Accept, land, clean up and discard from the worktree

**Prompt**: `tasks/WP03-accept-land-clean-up-and-discard-from-the-worktree.md`
**Requirements**: FR-013, FR-014, FR-015, FR-016, FR-019, NFR-001
**Dependencies**: WP01

T011 Accept reads uncommitted work in the holder (WP03)
T012 Consolidate refuses uncommitted work in the holder before any branch moves (WP03)
T013 Record the landing on the target's copy (WP03)
T014 Remove the worktree, then the branch (WP03)
T015 Discard without switching the root checkout (WP03)

## WP04 - Create leaves the root checkout alone

**Prompt**: `tasks/WP04-create-leaves-the-root-checkout-alone.md`
**Requirements**: FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-018, NFR-001, NFR-002
**Dependencies**: WP02, WP03

T016 Mint the branch and its worktree before the scaffold (WP04)
T017 Undo a failed create completely (WP04)
T018 Report the places and judge the verdict by the holder (WP04)
T019 Notice a live Mission with the same slug in a worktree (WP04)
T020 Keep explicit `single_branch` as it is (WP04)
T021 Move the shared test builders to the folder create reports (WP04)
T022 Drive a small and a large Mission from create to landing (WP04)

## WP05 - Record the decision and correct the guidance

**Prompt**: `tasks/WP05-record-the-decision-and-the-guidance.md`
**Requirements**: FR-020
**Dependencies**: WP04

T023 Amend ADR 2026-11-06-3 (WP05)
T024 Correct the guides, references and context pages (WP05)
T025 Correct Core's skills and agent instructions (WP05)
T026 Write the changelog fragment and regenerate the command reference through its generator (WP05)
