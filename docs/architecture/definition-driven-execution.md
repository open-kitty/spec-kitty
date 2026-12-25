---
title: Definition-Driven Execution
description: "How Core runs a Mission Type's work-package lifecycle: which step a work package belongs to, when a step is left, which built-in guards exist, and what this release refuses."
doc_status: active
kind: Explanation
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Written for pack authors and the Lead Developer reader.
related:
- architecture/runtime-loop
- architecture/status-model
- architecture/mission-gates
- architecture/mission-type-resolution
---
# Definition-Driven Execution

This page is for pack authors. It explains how Core runs a Mission Type definition that declares a
work-package lifecycle: the moves a work package may make, the step each work package belongs to,
and when a step is left. It describes Core from Mission `lifecycle-consumption-and-legality-01MAMSVZ`
(slice S1 of `definition-driven-work-package-execution-01MAMCBB`, tracked in #8538).

## What a definition declares

A definition says three things about work packages:

- **The lifecycle** (`work_package_lifecycle`): its states, its initial state, its edges, and the
  guards on each edge. Core records it with the Mission and decides every work-package move from
  that copy (`move-task`, `agent status emit`, `orchestrator-api`).
- **Each step's moves** (`work_package_moves`): the lifecycle edges the step performs.
- **Each step's completion** (`completes_when.work_packages_in`): the states every work package must
  stand in before the step is left.

Core chooses behaviour from these declarations. No step id selects behaviour: a definition that
renames `implement` and `review` to `build` and `inspect` and declares the same moves runs the same
way. The test fixture `renamed-dev` checks this (`tests/next/test_definition_driven_steps.py`).

## Which step a work package belongs to

A work package's **activity** is the first step, in declaration order, that meets two conditions:

1. it declares a move out of the work package's current state;
2. its `completes_when`, if it declares one, does not already name that state.

Condition 2 means a step whose `completes_when` already names a state is not the activity of a work
package in it. Without it, every `approved` work package would belong to `review`, which declares
rework moves out of `approved`, and the board would never reach acceptance.

Three rules qualify this:

- A work package in the lifecycle's initial state counts only when it can be claimed, that is, when
  its dependencies are ready. A dependency-walled work package never holds the board (#5669).
- An entry state that the step's CLI verb does not start from holds no board (see "Handing out a
  work package" below). For the foundation that is `blocked`.
- Guards are not evaluated here. They are evaluated when the move is made. So a work package in
  progress keeps its activity although its only move (to review) is guarded until the work is done.

The **board's step** is the first step that is some eligible work package's activity. For the
foundation `software-dev` that gives:

| Work package state | Step |
|---|---|
| `planned` (claimable), `claimed`, `in_progress` | `implement` |
| `for_review`, `in_review` | `review` |
| `blocked` | none: `agent action implement` does not start a blocked work package |
| `approved` | none: `review`'s `completes_when` names it |
| `done`, `canceled` | none |

When no work package has an activity, Core reports one of these:

- `blocked:<step>_in_progress`: a work package stands where a step's own move took it, the step
  declares no move out of that state, and the step's `completes_when` does not name it. The work
  package is in its performer's hands.
- `accept`, or `done` when every work package is done: every work package has reached an acceptable
  ending.
- `blocked:no_actionable_wp`: anything else.

### Handing out a work package

`next` hands out a work package from one of the step's **entry states**. An entry state is a state the
step moves work packages out of but none of its own moves leads into. For the foundation
`software-dev`, implement's entry states are `planned` and `blocked`, and review's is `for_review`.

`next` hands out only from the entry states the step's CLI verb starts from. The step that claims
work packages, the one whose moves leave the initial state, is performed through
`agent action implement`, which starts a work package only from the initial state. So a `blocked`
work package is not handed out: unblock it with `move-task`. Any other step is performed through
`agent action review` and hands out from all its entry states. These two CLI verbs are entry points,
not step ids.

A work package in another state of the step was taken there by the step's own move, such as a claim
or a start of review. It is held there and is not handed out again. In this release a work package is
held by its state only, whoever holds it (Operator ruling, 25 December 2026). The claiming step's own
performer resumes it by running the claim again. When the step being performed has only held work
packages, `next` answers `No actionable work package (<step> in progress)`, as it did for a review
in progress.

## When a step is left

A step is left only when both of these hold:

- every work package stands in a state its `completes_when` names;
- the guards on the chosen step transition pass (see below).

Rules for authors:

- A step that declares moves but no `completes_when` gets no completion rule from Core.
- A step that declares work-package moves is not left while the Mission has no work packages: no
  performer was given any work (the #8454 rule, kept by Operator ruling on 25 December 2026). A step
  that declares no moves has nothing to wait for, so a Mission Type without work packages, such as a
  literary one, still advances through its steps.
- A step that declares `completes_when` but no moves, such as `accept`, is held by it too.
- A step whose `completes_when` names a state is not the activity of a work package in that state
  (see "Which step a work package belongs to").

When the step is not left, `next` re-issues it. The failure names the step and its states, for
example: `Not every work package stands in a state that completes step 'implement' (for_review,
in_review, approved, done, canceled)`. A Mission recorded without a lifecycle keeps the incumbent
words, such as `Not all work packages have required status (for_review, approved, or done)`.

The authored meaning wins (spec C-004). With the foundation `software-dev` that gives these
differences from the incumbent behaviour:

- implement can be left while work packages are `in_review`;
- review counts any cancellation, not only one an operator made;
- a board whose only work package is `in_review` names `review`, with the package's resume command,
  where the incumbent said `blocked: review in progress`. Once the review step is being performed,
  `next` answers `No actionable work package (review in progress)` as before.

## Prompts

A work-package prompt is the step's authored prompt plus Core's generic lines:

- the work package and its workspace;
- the state it stands in;
- one command for each move the step declares from that state.

A move out of one of the step's entry states, such as a claim or a start of review, is printed as the
step's CLI verb (`agent action implement` or `agent action review`). The verb records what Core's
own routes record there: the claim base the review window starts from, the review claim, the
origin-freshness check and the review range. Every other move is a `move-task`. A move that Core's
integrity checks require review feedback on, a rework or a reset, carries
`--review-feedback-file <feedback-file>`, so each command runs as printed. An owned checkout's
commands stay `move-task` lines with `--owned-checkout`.

A review-verb step's prompt carries the review range (`render_review_context`) for every Mission, and
an owned `single_branch` review whose range cannot be proven refuses with
`OWNED_REVIEW_BASE_UNAVAILABLE`. These are facts Core computes. Core adds no other review-specific
text, such as the incumbent's approve and reject commands or its anti-pattern checklist: the
definition's review prompt carries it.

## Built-in guards

Guards are referenced by id from `guards/<id>.guard.yaml`, each implemented by one built-in. A guard
records nothing and reads no role (FR-004, C-007).

| Built-in | Checks |
|---|---|
| `dependency-ready` | every declared dependency is approved or done; no verdict supplied passes |
| `implementation-ready` | subtasks are complete and implementation evidence is present |
| `review-approved` | a recorded approval verdict (reviewer, approved verdict, reference); independence stays at consolidation (C-007) |
| `review-ref` | a review reference is present |
| `transition-context-complete` | the actor, and the workspace and reason the move needs |
| `spec-kitty-pre-review` | the pre-review gate's verdict on the move; no verdict is indeterminate |

Only `transition-context-complete` and `review-ref` may guard a step transition. A step transition
supplies only its edge, the actor `next` names, and the step. Among the step transitions on one
event, the one whose guards pass is taken. When more than one passes, or none does, the step is not
left, and the refusal says why.

## What this release refuses

Core refuses these at create, by name, and creates nothing:

| Code | What |
|---|---|
| `LIFECYCLE_NOT_RECORDABLE` | at supply: states outside the nine the status log records, or an initial state other than `planned` (C-005, until S5); for example, the Crossroads `research-inquiry` lifecycle. At the move: a lifecycle edge the status log cannot record unforced is accepted at supply, and `move-task` refuses that move by name with nothing written |
| `GUARD_ASSET_UNSUPPORTED` | every `asset:` guard (C-006, until S5) |
| `GUARD_BUILTIN_UNKNOWN` | a `builtin:` outside the six above |
| `GUARD_NOT_APPLICABLE_TO_STEP` | a step transition guarded by a built-in other than `transition-context-complete` or `review-ref` |
| `GUARD_CONFIG_INVALID` | a guard `config` its schema rejects |
| `MISSION_DEFINITION_UNSUPPORTED_FIELD` | any field outside the contract |

These limits exist because this release's status log (Events 12) records only the nine incumbent
states. A lifecycle it cannot record would be decided by Core and then lost.

## Accepted but not acted on in this release

Core accepts these four authored semantics and records them, but does not act on them. S1b turns
each into a refusal or a "recorded, not executed" notice.

- **Guard `limits`.** A guard's `limits` (`timeout_seconds`, `network`) are recorded with the guard
  definition. No built-in reads them.
- **Events on work-package edges.** An edge's `event` is recorded and passed to its guards; only
  `transition-context-complete` reads it (`start` and `reset`). It does not choose the edge, because a
  move names its target state. Two transitions that give the same pair of states are refused at
  supply with `LIFECYCLE_EDGE_AMBIGUOUS`. Events on step transitions are interpreted: they choose
  which transition leaves the step.
- **A terminal state's `outcome`.** It is recorded in the Mission's copy of the definition. Nothing
  reads it.
- **Guards on rollbacks `move-task` forces automatically.** When `move-task` forces a backward move
  itself, the edge's guards are not evaluated, as before this change. The edge must still be one the
  lifecycle declares.

## Missions recorded without a lifecycle

A Mission recorded before this change, or with a definition that declares no lifecycle, runs as it
always did. One confined reading in `runtime/next/lifecycle_definition.py` handles it:
`legacy_interpretation` for its moves, and `legacy_step_work` for its `implement` and `review` steps
and their completion. It is the only place a step id selects behaviour. S4's migration (umbrella
C-013) records the foundation lifecycle into such Missions and deletes it.

## Upgrade notes

- **A rollback the lifecycle does not declare needs `--force`.** A Mission with a recorded lifecycle
  makes no move along an edge the lifecycle does not declare. Such a move needs an explicit `--force`
  with an actor and a reason.
- **The workspace-context and rollback-reason checks need `transition-context-complete`.** A Mission
  whose lifecycle does not name this guard loses the incumbent's workspace-context check on a start
  and its reason check on a rollback. The foundation lifecycle does not name it.

## Still to come

- **Landing.** Consolidation and acceptance keep their incumbent rules. Landing waits on Charter
  transition actions (umbrella C-010) and S4.
- **Planning steps.** `analyze`, `tasks` and `accept` are still keyed by step id (`STEP_GUARDS`,
  `_ACCEPT_STEP_ID`, the finished board's `accept`/`done`). This is a named residual, #8447.
- **Guard outcomes.** Guard outcomes on step transitions are not recorded yet. They wait on a carrier
  in Events (spec-kitty-events #393).
- **The CLI verbs.** `agent action implement` and `agent action review` still pick a work package by
  fixed states when none is named (implement: `planned`, then `in_progress`; review: `for_review`) and
  print the incumbent approve and reject commands (`mission_runtime/resolution.py`). They do not yet
  resolve through the activity rule, because `mission_runtime` may not import `runtime`. `next` names
  the work package itself and hands out only what the verbs accept. Tracked in #8538.
- **Asset guards.** `asset:` guards are refused in this release (`GUARD_ASSET_UNSUPPORTED`, C-006).
  The Operator has ruled that S1b runs them from trusted packs.
- **Holds by actor.** A held work package is held by its state, not by the actor who holds it
  (umbrella D-9d). The per-actor rule is a follow-up on #8538.
