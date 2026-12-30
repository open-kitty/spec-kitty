---
title: Definition-Driven Execution
description: "How Core runs a Mission Type's work-package lifecycle: which step a work package belongs to, when a step is left, which built-in guards exist, and what this release refuses."
doc_status: active
kind: Explanation
updated: '2026-12-30T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Written for pack authors and the Lead Developer reader.
related:
- architecture/runtime-loop
- architecture/status-model
- architecture/mission-gates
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
  that copy (`move-task`, `agent status emit`).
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
rework moves out of `approved`, and the run would never leave the review step.

Three rules qualify this:

- A work package in the lifecycle's initial state counts only when it can be claimed, that is, when
  its dependencies are ready. A dependency-walled work package never holds the board (#5669).
- An entry state that the step's CLI verb does not start from holds no board (see "Handing out a
  work package" below). For the foundation that is `blocked`.
- Guards are not evaluated here. They are evaluated when the move is made. So a work package in
  progress keeps its activity although its only move (to review) is guarded until the work is done.

The board chooses work, never the Mission's position: the run holds that (see
[the runtime loop](runtime-loop.md)). The **board's step** is the first step that is some eligible work package's activity. For the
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
in_review, approved, done, canceled)`.

The authored meaning wins (spec C-004). With the foundation `software-dev` that gives these
differences from 4.0.0rc9:

- implement can be left while work packages are `in_review`;
- review counts any cancellation, not only one an operator made;
- a board whose only work package is `in_review` calls for `review`; `next` answers
  `No actionable work package (review in progress)` and names the package's resume command.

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
records nothing. Only `review-independent` reads a role, as its entry's config names it (FR-004).

| Built-in | Checks |
|---|---|
| `dependency-ready` | every declared dependency is in a state the guard's `satisfied_by` names, or in one `satisfied_with_operator_reason` names with an operator's recorded reason; work an operator discontinued satisfies too; with no verdict it refuses |
| `implementation-ready` | subtasks are complete, implementation evidence is present, and the work package's recorded work window holds a change to its `owned_files` (`consolidation.wp_evidence.owned_change_verdict`: from the `wp_window` its opening move recorded to the head of the branch its work is written to; an owned checkout is judged in its own checkout). An authored `owned_files: []` declares that the work package owes no implementation, and passes. A key left out declares nothing, so no change matches it and the guard fails. A window that was not recorded or cannot be read, or ownership that cannot be read, is indeterminate |
| `review-approved` | a recorded approval verdict (reviewer, approved verdict, reference) |
| `review-independent` | every reviewer of the work package is separated from every implementer, over its recorded transitions since the last restarting event, under the separation rule the entry's config states (packs contract 0.1.0-rc.8; its config schema is the contract's). Open Packs v0.6.0 states the Operator's rule: the roles differ, and the profile or the tool differs. A dimension recorded on one side only never separates. No reviewer or no implementer in the window is indeterminate |
| `review-ref` | a review reference is present |
| `transition-context-complete` | the actor, and the workspace and reason the move needs |
| `spec-kitty-pre-review` | what the pre-review gate found on the move, read from the record `move-task` puts on it: new failures fail, whatever the repository's blocking setting (`review.fail_on_pre_review_regression`); a run with no new failures passes; anything else is indeterminate: a move the gate did not judge (`agent status emit`), a skipped gate (the operator's escape hatch included), no coverage, an unverified baseline |

Only `transition-context-complete` and `review-ref` may guard a step transition. A step transition
supplies only its edge, the actor `next` names, and the step. Among the step transitions on one
event, the one whose guards pass is taken. When more than one passes, or none does, the step is not
left, and the refusal says why.

## Checks Core applies whatever the lifecycle says

A Mission with a recorded lifecycle keeps three of Core's own checks on every move (Operator ruling D2,
`wp_state.integrity_refusal`). No lifecycle adds or removes them:

1. `genesis` is never a move's target, forced or not.
2. A forced move names an actor and a reason.
3. Every unforced move made while a reviewer holds the work package carries a structured review result,
   consistent with its evidence and its review reference. A reviewer holds it in a state only a
   reviewing step's start leads to; for the foundation that is `in_review`. A Mission whose review step only approves or sends back has no
   such state: starting that review records who took it, but does not keep a second reviewer or the implementer
   out. A Mission that wants that declares a move into a state of its own for the review.

Whether a move must cite the review it acts on is the lifecycle's to say, with its `review-ref` guard.
A forced move records the review it cites, or none.

Every other check runs only when the lifecycle declares the guard that makes it:

| Check | Guard the lifecycle declares |
|---|---|
| dependency readiness | `dependency-ready` |
| subtasks complete and implementation evidence present | `implementation-ready` |
| a recorded approval verdict | `review-approved` |
| a reviewer separated from every implementer | `review-independent` |
| a review reference | `review-ref` |
| the actor, and the workspace and reason a move needs | `transition-context-complete` |
| what the pre-review gate found | `spec-kitty-pre-review` |

A lifecycle that does not name a guard gives up its check. For example, a Mission whose lifecycle
declares no `dependency-ready` on its claim lets a work package be claimed before its dependencies
are approved.

A force `move-task` or `agent action implement` adds to a move itself never crosses an edge the
recorded lifecycle does not declare. `move-task` adds one to a rollback for the status log's wire contract, and `agent action implement`
adds one when the implementer of record withdraws a `for_review` work package. Both refuse a move
along an undeclared edge, and nothing is written. An operator's explicit `--force`, with an actor
and a reason (`--force --note` on `agent action implement`), bridges the guards of a declared edge and
never crosses an undeclared one. Open Packs v0.6.0's
foundation lifecycle declares `for_review -> in_progress` (event `withdraw`, `authority: operator`,
guarded by `review-ref`), so a withdrawal walks that edge on operator authority.

Core's interim checks `REVIEW_NOT_INDEPENDENT` and `IMPLEMENTATION_MISSING` (FR-025) are retired for
every definition at `move-task`, `accept` and `consolidate` (Operator ruling, 28 Dec 2026): the
recorded lifecycle's `review-independent` and `implementation-ready` guards decide at the move, and a
lifecycle that declares neither is not checked.

## What this release refuses

Core refuses these at create, by name, and creates nothing:

| Code | What |
|---|---|
| `GUARD_ASSET_MISSING` / `GUARD_ASSET_MALFORMED` | an `asset:` guard whose asset the pack does not carry, or that cannot be run as declared |
| `GUARD_BUILTIN_UNKNOWN` | a `builtin:` outside the seven above |
| `GUARD_NOT_APPLICABLE_TO_STEP` | a step transition guarded by a built-in other than `transition-context-complete` or `review-ref` |
| `GUARD_CONFIG_INVALID` | a guard `config` its schema rejects; a `builtin:review-independent` guard that declares a `config_schema`, or an entry of it with no config or naming an event no transition of the lifecycle is taken on |
| `MISSION_DEFINITION_UNSUPPORTED_FIELD` | any field outside the contract |

The state limit is Core's, not the Events services': a ledger records any state and any edge.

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

## Transition actions

A lifecycle edge may list `on_transition` actions (Charter ADR-0096). Core executes them when a move
takes the edge, in the order the Operator ruled on 28 December 2026:

1. The edge's guards are evaluated.
2. Every action on the edge is checked to be executable before any of them runs. A refusal names the
   action, and nothing has run or been written.
3. The actions run in authored order.
4. If one fails, the move is refused with `TRANSITION_ACTION_FAILED`. The refusal lists what already
   ran, because an unchanged state does not mean nothing happened.
5. The move is recorded only when every action succeeded.

| Action | What Core does |
|---|---|
| `executor_action: land` | Performed by consolidation, which is the incorporation boundary. It takes the land-carrying edge from each work package's state, read from the recorded lifecycle and never from the names `approved` or `done`. Every land outcome names the run's one incorporation (`consolidation_id`, the content revision and the target), so one run is one landing. Whether undertakings land whole or in parts is still open (Wayfinder SA-1). Any other move along that edge is refused with `LAND_REQUIRES_INCORPORATION`. A Mission that a pull request landed takes the edge the same way: `accept --mode pr --merge-commit <sha>` records the acceptance, and `consolidate`, run after it, checks that the target holds the approved content and records the landing. `accept` never takes the edge itself, so one check decides every landing. A `land` with a `config` is refused with `TRANSITION_ACTION_NOT_EXECUTABLE`, because this Core's landing honours none. Consolidation takes the edge only after its landing is verified, so `land` must be the edge's first action: an edge that lists another action before it is refused with the same code, because that order could not be kept. Actions listed after `land` run once the content has landed. Before anything moves, consolidation (and `--dry-run`) checks the edge each approved work package will take. It refuses when the lifecycle declares no `land` at all (`LANDING_NOT_DECLARED`), when more than one `land` edge leaves the state, or when the edge's actions cannot be performed. The edge may enter any state. |
| `run: {asset, config?}` | Runs a code asset carried in the Mission's recorded copy to `action/1`, under that copy's execution grant, the same way an asset guard runs. Exit 0 means done and anything else means failed. Core holds the Mission's status lock while it runs (30 seconds at most), so an action must not write status itself. Without a grant, when the asset is not carried, or when it is named by a pack-qualified reference (`<pack>::asset:<id>`), the move is refused with `TRANSITION_ACTION_NOT_EXECUTABLE`. |
| `emit: {namespace, type}` | Records the authored event on the Mission's ledger as an `emission` fact. The fact is the event: its `event_id` is the event's identity. An event written as one joined identifier is refused with `TRANSITION_ACTION_NOT_EXECUTABLE`, because the identifier does not say where the namespace ends. Supply still accepts that definition and names the edge with the same code. |

Consolidation records the landing move only after its reconciliation gate passed, on every topology, and the
`landing` fact names the target tip that gate verified. A landing that fails is rolled back and
leaves no `landing` fact and no move. When recording the move fails after the landing, the landing stays and
`spec-kitty consolidate --resume` finishes the recording.

What an attempt did is on the Mission's ledger as operational facts, beside the status rows and never inside them:

| Fact | When it is written |
|---|---|
| `emission` | When an `emit` runs. It stands whatever follows it. |
| `landing` | When consolidation performs a work package's `land`. Its `consolidation_id` names the run, and a resumed run that records the same landing again adds nothing. |
| `progression_outcome` | When the attempt ends: `taken`, naming the status row, or `refused`, saying what failed and what had already run. |

The facts of one attempt share its `attempt_id`: a new one for each attempted move, or the consolidation's id for the
moves a consolidation makes. Their limits:

- Only a move whose edge declares actions, and whose actions started, records an outcome. A move refused by a guard,
  or because an action cannot be performed, records none.
- Events has no fact for a `run` action. A `taken` outcome means it succeeded; a `refused` one names it.
- If the status row cannot be written after the actions ran, the error names what they did and no outcome is recorded,
  because Core cannot tell whether the ledger holds the row. Taking the move again runs the actions again.
- If only the `taken` outcome cannot be written, the move stands and Core logs a warning.

## What may be incorporated

Consolidation, the lane checks, `accept` and dependency readiness read where a work package stands from
what its recorded lifecycle declares, whatever the states are called (Charter ADR-0099, #8702):

| Standing | What the lifecycle declares | At consolidation |
|---|---|---|
| `accepted` | an `executor_action: land` edge leaves the state | lands |
| `landed` | such an edge enters the state, and the landing is recorded | already landed |
| `excluded`, `on_hold` | the state declares `incorporation: excluded` (terminal, or not) | its work stays out: live work of it on a branch being landed is refused |
| `discontinued` | nothing: an operator recorded `agent tasks discontinue` | its work stays out, in whichever state it is |
| `ended` | the state is terminal and says none of these | a branch that holds its work is refused with `INCORPORATION_UNDECLARED`; without work there it is let through |
| `open` | anything else | the Mission is not ready |

A lifecycle that declares no `land` cannot be consolidated (`LANDING_NOT_DECLARED`). In such a lifecycle a
terminal state is `concluded`: the work is finished, and nothing incorporates it.

No name stands in for a missing declaration. A Mission recorded before Open Packs v0.7.0, whose `canceled`
declares nothing, still lands; it is refused only while a branch holds a canceled work package's work.

An operator can also cancel the whole Mission (`spec-kitty mission cancel`). The decision is recorded in the
Mission's ledger, no work package moves, and every later move, start, acceptance and consolidation is refused
with `MISSION_CANCELLED` until `spec-kitty mission reopen`. For both acts the operator's authority is asserted
until the project's Charter names a source of authority Core can ask: anyone who can run the command and
gives a reason can record one.

## Missions recorded without a lifecycle

Core holds no work-package lifecycle of its own. A definition that declares no
`work_package_lifecycle` has no Work Packages: its Mission runs on its own step transitions under
`spec-kitty next`, whatever its steps are called, and every command that acts on a Work Package
refuses it with `MISSION_HAS_NO_WORK_PACKAGES`, writing nothing. That is a legitimate Mission, not a
broken one. A definition whose steps declare `work_package_moves` or `completes_when` without a
lifecycle is insufficient, and is refused at supply with `WORK_PACKAGE_LIFECYCLE_MISSING`.

## Reading the recorded definition

A Mission that recorded no definition is refused by name (`MISSION_DEFINITION_NOT_FOUND`). A record
that cannot be read, or no longer matches the fingerprint recorded with it, is refused with the
definition error's code (`MISSION_DEFINITION_ALTERED`, `MISSION_DEFINITION_MALFORMED`, and so on).
Neither is read under a lifecycle of Core's. Every work-package move refuses both before anything is
written (`move-task`, `agent status emit`, `agent action implement`), and crash
recovery emits nothing for it and reports the refusal with its code. The readers that still fall back
are listed under "Still to come".

## Upgrade notes

- **A move the lifecycle does not declare is refused, with or without `--force`.** A Mission with a
  recorded lifecycle moves only along the edges its lifecycle declares, rollbacks included. `--force`,
  with an actor and a reason, bridges the guards of a declared edge.
- **The workspace-context and rollback-reason checks need `transition-context-complete`.** A Mission
  whose lifecycle does not name this guard loses 4.0.0rc9's workspace-context check on a start
  and its reason check on a rollback. The foundation lifecycle does not name it.

## States the definition names

A lifecycle may name its states as its authors like and start in any of them. Core holds the names and reads
nothing from them. What it does with a work package comes from the recorded definition:

- **Which step works from a state, and where its work goes**: the steps' `work_package_moves` and
  `completes_when`, read through `MissionWork` (`runtime/next/lifecycle_definition.py`).
- **Whether work is accepted, landed, kept out or ended**: the lifecycle's `land` edges, terminal states and
  `incorporation: excluded`, served on each row as its standing (`status/standing.py`).
- **How far along it is**: `WorkStage`, served on the same row, which the boards, the counts and the weighted
  readiness read. Work in a state no step takes it up from counts as held. Where the steps move no work
  package at all, a started one counts as under way. Neither adds to the readiness.

The boards show the foundation's states in their usual columns and every other state in a column under its own name.

## Still to come

- **Asset guards.** `asset:` guards run from packs the project granted execution (`--trust-assets`,
  `mission-type grant`), in a child process with a minimal environment and a timeout. Network limits
  are recorded, not enforced, and the guard runs with the user's file access (both reported as notices at supply).
  Core warns on stderr each time before it runs pack code, naming the pack, the script and the file that allows it.
- **One reading policy everywhere.** Some readers still read an unreadable or altered record as a
  Mission without Work Packages, rather than refusing it by name. Each answers a question, and a move it
  leads to is refused when it is made:
  - the step `next` goes to after the last work package (`runtime/next/decision.py`,
    `_after_work_packages_step`). The run start refuses such a Mission by name.
  - the completion guard of the step that moves work packages (`runtime/next/runtime_bridge.py`,
    `_declares_wp_iteration`).
  - the banner of `agent action implement` and `agent action review`
    (`cli/commands/agent/workflow_executor.py`, `_verb_step_title`).
- **Holds by actor.** A held work package is held by its state, not by the actor who holds it
  (umbrella D-9d). The per-actor rule is a follow-up on #8538.
