# Implementation Plan: Mission work leaves the root checkout alone

**Branch**: `kitty/mission-mission-work-leaves-root-checkout-01MBANT1` | **Date**: 2027-01-02 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/mission-work-leaves-root-checkout-01MBANT1/spec.md`

## Summary

`mission create` mints the Mission branch and checks it out in the worktree that a Mission settled with lanes already uses, instead of in the root checkout. First every reader that assumes "one-branch Mission means root checkout" learns to ask which checkout holds the Mission branch; only then does create change. No stored key is added: git answers.

```mermaid
flowchart LR
  A[create] -->|branch and worktree| W[".worktrees/SLUG-coord"]
  W --> F{first finalize}
  F -->|small| S[work packages run in W]
  F -->|lanes| L[W is the coordination worktree]
  S --> T[land on target, remove W]
  L --> T
  R[root checkout] -.->|unchanged until the landing| T
```

## Technical Context

**Language/Version**: Python 3.11+
**Primary Dependencies**: none added, upgraded or removed
**Storage**: `meta.json` (no new key); Events services unchanged
**Testing**: pytest on real git repositories; the Events services are the only stubbed collaborator, as in the existing suites
**Target Platform**: Linux, macOS, Windows
**Project Type**: single
**Performance Goals**: one `git worktree add` more at create; none at finalize
**Constraints**: complexity at most 15 per function; no suppressions
**Scale/Scope**: about 20 source modules, two shared test builders

## Charter Check

- Single canonical authority: the holder lookup (`non_lane_checkout_holding_branch`) and the write-branch rule are reused; no second rule (C-001).
- Escalation classes of `semi-auto-delivery` (architecture, shared seam): the Operator ruled the direction (21 December) and approved this Mission (2 January). The ADR amendment records it.
- Purpose before proxy: tests drive commands and observe git state. Tests that pinned the old create are changed because the ruling changes the contract, and are named in the pull request.
- Test-first where it gives feedback: each work package starts from a test on a Mission whose branch a worktree holds.

## Project Structure

### Documentation (this mission)

```
kitty-specs/mission-work-leaves-root-checkout-01MBANT1/
|-- spec.md
|-- research.md
|-- plan.md
`-- tasks.md
```

No interfaces: the change alters values in existing JSON answers and adds one field (`mission_checkout`); no `contracts/` is created.

### Source Code (repository root)

```
src/specify_cli/
|-- core/            # create, mint, rollback, duplicates
|-- status/          # the holder lookup, Mission location
|-- lanes/           # settlement, occupancy, implement checks
|-- workspace/       # work-package workspace
|-- acceptance/  consolidation/
`-- cli/commands/    # agent mission, workflow, tasks, accept, discard
tests/_support/      # Mission held by a worktree; Mission held by root
docs/adr/4.x/2026-11-06-3-...
```

**Structure Decision**: changes stay in the modules that own each step; one test helper builds each layout.

## Design decisions

- **D-1 Layout from git.** The checkout that holds the Mission branch decides. Root holds it: today's path, including settlement's move of the root checkout (FR-019). Nothing holds it: `create_return_branch` present means the root layout, absent means the worktree layout, which selects the remedy text (FR-017).
- **D-2 Create order.** Refusals first; then branch at the target's tip; then the rollback record; then the worktree; then the scaffold and commit in the worktree. Nothing is written in the root checkout, so its uncommitted work is no reason to refuse. The ledger root stays the repository root.
- **D-3 Settlement.** A second step list for the worktree layout: commit in the worktree, re-stamp `meta.json`, write `lanes.json`. Undo restores those three and never touches a checkout.
- **D-4 Work packages.** `planning_mission_branch_target` answers for a one-branch Mission when the holder is not the root checkout. The implement checks, the claim lock and the occupancy scan take the resolved checkout.
- **D-5 Accept and consolidate.** Both read uncommitted work in the holder. After the landing, the Mission's record is read from the target's copy. Cleanup removes the worktree through the guard, then deletes the branch under its recorded tip; keeping either keeps both.
- **D-6 Verdict.** `matches_target` compares the branch of the holding checkout; `current_branch` stays the caller's real branch. `mission_checkout` names the folder.
- **D-7 Explicit `single_branch`** keeps create's switch (R-3 in research.md).

## Implementation Concern Map

### IC-01 - Find and finalize a Mission that a worktree holds

- **Purpose**: status identity, both settlements and their undo work from the holder.
- **Relevant requirements**: FR-007, FR-008, FR-009, FR-017, FR-019
- **Affected surfaces**: `status/read_surface.py`, `lanes/topology_settlement.py`, `coordination/legacy_resolution.py`, `mission_runtime/resolution.py`, finalize modules
- **Sequencing/depends-on**: none
- **Risks**: the undo must never remove the worktree

### IC-02 - Work packages run in the holder

- **Relevant requirements**: FR-010, FR-011, FR-012, FR-019
- **Affected surfaces**: `workspace/context.py`, `lanes/checkout_occupancy.py`, `lanes/implement_support.py`, `cli/commands/agent/workflow*.py`, `tasks_*`, prompt text
- **Sequencing/depends-on**: IC-01
- **Risks**: the resolver and the occupancy scan must change together, or two writers share a checkout

### IC-03 - Accept, land, clean up, discard

- **Relevant requirements**: FR-013, FR-014, FR-015, FR-016
- **Affected surfaces**: `acceptance/`, `consolidation/`, `lanes/single_branch_landing.py`, `cli/commands/mission_type.py`, `cli/commands/accept.py`
- **Sequencing/depends-on**: IC-01
- **Risks**: an incomplete landing reported as success; loss of uncommitted files

### IC-04 - Create

- **Relevant requirements**: FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-018
- **Affected surfaces**: `core/mission_creation*.py`, `cli/commands/agent/mission_create.py`, `mission_branch_context.py`, shared test builders
- **Sequencing/depends-on**: IC-02, IC-03
- **Risks**: many tests build a default Mission and then write in the root checkout

### IC-05 - Record and guidance

- **Relevant requirements**: FR-020
- **Affected surfaces**: the ADR, `docs/`, `src/specify_cli/assets/skills/`, `AGENTS.md`, changelog fragment
- **Sequencing/depends-on**: IC-04
- **Risks**: generated pages are regenerated only through their generators
