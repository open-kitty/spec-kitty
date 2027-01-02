---
title: The Runtime Loop Explained
description: "How spec-kitty next inverts control so the runtime picks the next action: query versus advancing mode and the three decisions, step, blocked, and terminal."
doc_status: active
kind: Explanation
updated: '2026-11-12T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Written for the Lead Developer reader.
related:
- architecture/kanban-workflow
- architecture/mission-system
- architecture/multi-agent-orchestration
---
# The Runtime Loop Explained

Spec Kitty offers two ways to advance work through a mission: slash commands and the runtime loop. This document explains the runtime loop -- what it is, when to use it, and how to interpret what it tells you.

**Terminology note**
- Canonical 2.x model: `Mission Type -> Mission -> Mission Run`
- `spec-kitty next` uses `--mission` as the canonical tracked-mission selector

## What Is `spec-kitty next`?

In a typical workflow, a human decides what to do next. They look at the kanban board, pick a work package, and run the appropriate slash command (`/spec-kitty.implement`, `/spec-kitty.review`, and so on). The human is the decision-maker.

`spec-kitty next` inverts that relationship. Instead of the human choosing the next action, the **runtime decides** and tells the agent what to do. The agent calls `spec-kitty next`, receives a decision, executes it, reports the result, and asks again. This is the runtime loop.

```
Agent asks: "What should I do next?"
    |
    v
Runtime evaluates mission state, WP status, guards, priorities
    |
    v
Runtime returns a decision: "Implement WP03 -- here is the prompt file"
    |
    v
Agent executes the work, reports the result
    |
    v
Agent asks again: "What should I do next?"
```

The runtime considers several factors when making its decision:

- **Mission phase** -- Which step in the mission workflow is active (specify, plan, tasks, implement, review, accept)
- **work package status** -- Which WPs are planned, in progress, done, or blocked
- **Guard conditions** -- Whether required artifacts exist, whether prerequisites are met
- **Priority ordering** -- Reviews before new implementations, dependency-free WPs before dependent ones

## When to Use the Runtime Loop

**Use `spec-kitty next` when:**

- You are running multi-agent orchestration (multiple agents working on the same mission in parallel)
- You want autonomous mission execution where agents run in a loop without human intervention
- You want the runtime to determine ordering and priority rather than choosing manually

**Use slash commands directly when:**

- You are working manually on a single mission
- You are a single developer working through one work package at a time
- You want explicit control over which action to take next

The two approaches are complementary. Slash commands give you direct control. The runtime loop gives you automation.

### Concurrent advances are serialised

When several agents advance the same mission run in parallel (or one agent retries a slow call), advancing a run is **serialised**: at most one `next` mutates a given run's cursor at a time, and an advance that was evaluated against a step the run has since moved past is **refused** with a `blocked` decision and a named reason — never silently completed or re-planned as `success`. A per-run-directory lock guards the cursor's read-modify-write and a caller-evaluated-step compare-and-swap detects a run that moved between the caller's read and the commit. See ADR [2026-10-08-1](../adr/4.x/2026-10-08-1-serialise-run-dir-advance.md). A refused advance returns the ordinary `blocked` shape (reason + exit 1); a retrying loop should treat `blocked` as "re-query, do not hammer".

## Query Mode vs Advancing Mode

`spec-kitty next` has two distinct modes:

- **Query mode** is the read-only form: `spec-kitty next --mission <slug> --json`
- **Advancing mode** is the runtime loop form: `spec-kitty next --agent <name> --mission <slug> ...`

Use query mode when you want to inspect the current run state without changing it. On a fresh run, the canonical query JSON returns `mission_state: "not_started"` and a non-null `preview_step` telling you which step would be issued first. `unknown` is a legacy transitional value and is no longer the primary contract to teach or consume.

### What a query envelope tells you

Every query envelope keeps `kind: "query"`, and `mission_state` keeps its values. Two fields tell you how to proceed:

- **`next_command`** names the command to run next. It is additive: it appears only when set. A query sets it on every envelope except a landed Mission, which has nothing left to run.

  | What the query sees | `next_command` |
  |---|---|
  | A fresh Mission (`not_started`), an in-flight or blocked run, an unreadable WP task file | `spec-kitty next --agent <agent> --mission <slug> --result success` |
  | A run that completed (`mission_state: "done"`), not accepted, or accepted before the latest WP transition | `spec-kitty accept --mission <slug>` |
  | A run that completed, or an accepted Mission whose run never advanced, accepted after the latest WP transition | `spec-kitty consolidate --mission <slug>` |

  A query without `--agent` never invents an identity: the command carries the literal placeholder `<agent>`.
- **`preview_step`** names, at a step that hands out work packages, or that waits on a reopened one, the step whose work the advance would hand out, with `wp_id` for a claimable package. `mission_state` stays the step the run stands at.

**The start handshake.** A fresh Mission has no run yet. Its query previews the first step (`mission_state: "not_started"`, `preview_step`) and names the advance command. Run the advance command (`--result success`) to start the run and issue that step.

**Retired in 4.0.0: declared decision inputs.** Earlier releases let a Mission Type declare steps that paused the run for an answer (`requires_inputs`, audit steps), returned them as `decision_required`, and took the answer through `next --answer` or the since-withdrawn `orchestrator-api answer-decision`. Operator ruling (c), 20 December 2026, retired that mechanism without a replacement: a run no longer pauses for declared inputs. A definition that still declares `requires_inputs`, `audit_steps` or `raci` is refused with `MISSION_DEFINITION_UNSUPPORTED_FIELD`, naming the key: remove the key to run it. Decisions recorded through `spec-kitty agent decision` are unaffected.

Use advancing mode when an agent is actively executing the loop. In this mode, `--result` reports the outcome of the previous issued step and the runtime may advance mission state.

Planning-artifact work packages follow the same runtime loop, but they execute outside the lane graph. Their workspace is the checkout that holds the Mission's planning branch: the Mission's own worktree for a Mission created without `--topology`, otherwise the repository root checkout.

## What the Runtime Consumes: a Single Resolved Mission Type

The runtime is a finite-state machine that consumes a mission type it does not
itself define. Per-mission-type behaviour is resolved **once**, upstream, into a
single `ResolvedMissionType` bundle, and the FSM reads that bundle rather than
reaching into any mission-type catalogue directly.

The bundle is keyed off the canonical `mission_type` field in `meta.json` that
the FSM already uses to read a mission's action sequence. The legacy `mission`
field remains readable for metadata compatibility; issue #2660 separately owns
removal of the meta-less software-development template fallback.
Governance rides alongside the action sequence as a **sibling field of the same
resolved bundle — not a property of any individual state or transition**. When
"states & transitions as config" fully lands, the state loader and the governance
slot both read the same `ResolvedMissionType`, but they stay distinct fields so the
two configuration axes remain separable.

This also closes the **software-dev-default leak**. Previously the action-scoped
context path inferred a mission's type from `template_set`, defaulting to
`software-dev` when it was unset — so a documentation, research, or plan mission
that never set `template_set` silently loaded software-dev's test-first,
implementation, and code-review doctrine. The runtime now keys governance off the
real `mission_type` from `meta.json`; a missing or unknown type is a hard error,
never a software-dev fallback. Governance, templates, expected artifacts, and
step contracts are current consumers of this bundle. Template readers select a
semantic artefact kind from the immutable doctrine-backed `template_set`, then
apply the existing project/user/package path precedence to its configured
filename. See
[ADR 2026-07-14-2](../adr/3.x/2026-07-14-2-doctrine-to-core-mission-type-resolution-unification.md).

## The Four Advancing Decisions

In advancing mode, every call to `spec-kitty next` returns exactly one of four decision kinds. Each tells the agent something different about what to do.

### `step` -- An action is available

The runtime has identified work to do. The decision includes an `action` (such as "implement" or "review"), a `wp_id` (which work package), and a `prompt_file` containing the full instructions.

**What to do:** Read the prompt file and execute the work described in it.

**Example output:**

```json
{
  "kind": "step",
  "agent": "claude",
  "mission_slug": "042-test-feature",
  "mission": "software-dev",
  "action": "implement",
  "wp_id": "WP02",
  "workspace_path": ".worktrees/042-test-feature-lane-b",
  "prompt_file": "/tmp/spec-kitty-next-claude-042-test-feature-implement-WP02.md",
  "reason": null,
  "guard_failures": [],
  "progress": {
    "total_wps": 5,
    "done_wps": 1,
    "in_progress_wps": 1,
    "planned_wps": 3,
    "for_review_wps": 0
  },
  "step_id": "implement"
}
```

### `blocked` -- Cannot proceed

Something is preventing the mission from advancing. The `reason` field explains the high-level problem, and `guard_failures` lists the specific conditions that are not met.

**What to do:** Read the reason and guard failures. Common blockers include:

| Blocker | Typical Resolution |
|---|---|
| Missing artifacts (spec.md, plan.md) | Run the planning workflow first |
| Upstream WP not done | Implement or review the upstream WP |
| Review feedback not addressed | Re-implement, address feedback, move back to for_review |
| Stale agent (WP stuck in `in_progress`) | Move WP to planned with `--force`, then re-dispatch |
| Circular dependencies | Edit WP frontmatter to break the cycle, re-run finalize-tasks |

### `terminal` -- Mission complete

There are no more steps to execute. One of these is true:

- **The run reached the end of its definition.** Nothing has checked acceptance.
- **The Mission is accepted and its run never advanced**, with an acceptance newer than the latest
  work-package transition. No run is started for it.
- **The Mission has landed.**

**What to do:** If the Mission is not accepted yet, run `spec-kitty accept --mission <slug>`. Then,
if it has not landed, run `spec-kitty consolidate --mission <slug>`. `consolidate` does not check
acceptance itself, so do not skip `accept`. Then run `/spec-kitty-mission-review` and the
retrospective workflow. A read-only query (`spec-kitty next --mission <slug> --json`) names the
command to run next in `next_command` (`accept`, then `consolidate` once accepted). Treat that field
as the authoritative hint.

## The Run Holds the Position, the Board Holds the Work

A Mission's position is the step its run stands at. `next` reads it from the run, which it rebuilds
from the Mission's committed [progression record](../api/missions.md#the-progression-record), and
moves it only by completing that step. The lanes of the work packages never set it: a finished,
busy or blocked board moves the run neither forward nor back.

The board says which work to hand out while the run stands at a step that moves work packages.

- **The work may belong to another step.** A run at `review` hands out `implement` for a rejected
  work package, and a run at `implement` hands out `review` when the only claimable work waits for
  it. `action` and `wp_id` name the work; `mission_state` and `step_id` stay the run's step.
- **Work already in progress** returns `kind: "blocked"` with
  `error_code: "BOARD_STEP_NOT_DISPATCHABLE"` and a `next_command` that resumes the work package:
  `spec-kitty agent action <implement|review> <WP> --agent <agent> --mission <slug>`.
- **A missing `lanes.json`** returns `kind: "blocked"` with `error_code: "LANES_MANIFEST_MISSING"`.
  The `reason` is the error's own message. `next_command` is
  `spec-kitty agent mission finalize-tasks --mission <slug>` while every work package is still
  `planned`, and `spec-kitty doctor mission-state --fix --mission <slug>` once any work package has
  left `planned` (finalize-tasks refuses then; the doctor rebuilds `lanes.json` from the recorded status).
- **A corrupt `lanes.json`** returns `kind: "blocked"`. The `reason` says to restore the file from git
  history, and `next_command` lists its versions.
- **Any other work package that cannot be dispatched** (such as an unreadable task file) returns
  `kind: "blocked"` with a `next_command` that inspects the board. In each of these cases the run
  stays where it is.
- **Nothing left to hand out.** When every work package is finished and completes the step, `next`
  issues the step without a `wp_id`, and its prompt asks only to confirm it with `--result success`.
- **Work reopened after the run passed `review`** is handed out where the run stands: at a later step
  whose `completes_when` no longer holds, such as `accept`, or at the run's end (`mission_state:
  "done"`). The run does not move back; it goes on once the work package completes the step again.

**A Mission planned outside `next`.** Creating a Mission records its definition, and the Mission then
stands at that definition's first step. Only a reported completion moves it on. A Mission whose plan
was written without advancing its run therefore starts at the first step, whatever files or work
packages it holds.

**A step that is already done** is confirmed, not performed again. When `next` issues a step this run
never completed, and the Mission already holds the work for it, the decision lists the files in
`existing_work` and the prompt starts by asking the performer to check them and confirm the step with
`--result success`. The files count when:

- the step's guards pass, and
- every output the step declares as blocking is filled in: it has content of its own and none of its
  template's placeholder lines. For `analyze`, the analysis report must be current.

A step that declares no blocking output, such as `discovery`, is asked about when a later step's
output is filled in. This is advice to the performer: the files never move the run, and a step that
is entered again through a declared transition is performed again.

**An accepted Mission** whose run never advanced is `terminal`, and no run is started for it. The
acceptance is the one recorded in `meta.json` (`accepted_at`), and it counts only while it is newer
than the latest work-package transition. A run that has advanced ends through its own steps instead.

## The Agent Loop Pattern

At a conceptual level, an agent running the runtime loop follows this pattern:

1. Call `spec-kitty next --agent <name> --mission <slug> --json`
2. Read the decision kind
3. If **step**: read the prompt file, do the work, report the result
4. If **blocked**: diagnose the blocker, attempt to resolve it
5. If **terminal**: run `accept` if the Mission is not accepted, then `consolidate` if it has not landed, and exit
6. Report the result of the previous step with `--result success` (or `failed` or `blocked`)
7. Go back to step 1

The loop continues until the runtime returns `terminal` or the agent hits a blocker it cannot resolve.

### WP iteration within a single step

During the implementation phase, multiple calls to `spec-kitty next` will return different `wp_id` values but the **same `step_id`** ("implement"). The runtime stays on the "implement" step while cycling through work packages. It only advances to the next mission step (such as "review") when every WP stands in a state the step's `completes_when` names, or needs no more work: an operator canceled it with a reason, or discontinued it. A cancellation with no operator's reason still blocks advancement (#3780).

This means that in a mission with WP01 through WP09, successive calls might return:

- `step_id: "implement"`, `wp_id: "WP01"`
- `step_id: "implement"`, `wp_id: "WP02"`
- `step_id: "implement"`, `wp_id: "WP03"`
- ...and so on until all WPs are accepted-ready

The same behavior applies to the review step.

### Reporting results

After completing a step, tell the runtime what happened:

```bash
# After successful work
spec-kitty next --agent <name> --mission <slug> --result success --json

# After a failure
spec-kitty next --agent <name> --mission <slug> --result failed --json

# After hitting a blocker
spec-kitty next --agent <name> --mission <slug> --result blocked --json
```

A step reported `failed` or `blocked` stays the run's step. When its work is done, report `--result success`: once the step's own checks pass, the block is cleared and the run goes on. The failure stays in the recorded history.

If `--result` is omitted, the command stays in read-only query mode. Query mode may still accept `--agent` as a compatibility form, but it does not advance mission state.

## Things to Be Aware Of

### Merged missions are recognized as terminal (#2947, was #335)

**Fixed (#2947).** `spec-kitty next` now resolves mission state from the
**committed status authority** before it selects a coordination workspace. When a
Mission has landed — its PRIMARY `meta.json` records `merged_at`, which
`mission_has_landed` (`src/mission_runtime/landing.py`) reads — the loop recognizes it
from that committed record instead of a stale coordination worktree checkout:
advancing mode (`--result success`) returns `kind: "terminal"` and creates **no**
runtime run; read-only query mode returns `kind: "query"` with
`mission_state: "done"` (query mode is structurally `kind: query`). If the
committed record has landed but its status is not all-accepted
(a merge/status conflict), or an actionable step needs a coordination workspace
whose checkout is missing the mission's artifacts, the loop fails closed with a
structured `kind: "blocked"` — never a fabricated "unstarted" step. A landed
Mission's query envelope carries no `next_command`. The former
`progress`-field workaround is no longer required.

Historically this class was tracked as #335; the committed-authority resolution
in mission `next-committed-state-authority` closes it via #2947.

### Some steps may return a null prompt file (#336)

Certain mission steps (such as `discovery`) do not have command templates. When the runtime reaches one of these steps, it returns a `step` decision with `prompt_file: null`. An agent that tries to read a null prompt file will fail.

**Workaround:** Always check that `prompt_file` is not null before attempting to read it. If it is null, treat the decision as blocked -- do not attempt to execute without a prompt.

## See Also

- [Multi-Agent Orchestration](multi-agent-orchestration.md) -- The coordination model for running multiple agents
- [Mission System](mission-system.md) -- How missions define the workflow that the runtime follows
- [Kanban Workflow](kanban-workflow.md) -- The lane-based status model that the runtime reads

---

*This document explains the concepts behind the runtime loop. For step-by-step instructions on running agents, see the how-to guides. For the full decision output schema, see the reference documentation.*
