---
title: Multi-Agent Orchestration
description: Coordination model for multi-agent delivery, where the spec-kitty CLI owns workflow state and every agent drives it through the same ordinary commands.
doc_status: active
kind: Explanation
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Written for the Lead Developer reader.
related:
- architecture/kanban-workflow
---
# Multi-Agent Orchestration

Spec Kitty supports multi-agent delivery with one owner of workflow state:

- `spec-kitty` owns workflow state, lane validation, and git-safe mutations.
- every agent, and any tool that automates a run, drives that state through the same
  ordinary commands an operator uses (`next`, `agent action implement`,
  `agent action review`, `agent tasks move-task`, `accept`, `consolidate`).

The core CLI does not provide `spec-kitty orchestrate`, and it has no separate external
orchestration interface: the `spec-kitty orchestrator-api` command group was withdrawn in
4.0.0 ([ADR `2026-12-25-1`](../adr/4.x/2026-12-25-1-the-orchestrator-api-interface-is-withdrawn.md),
#8569), and the external `spec-kitty-orchestrator` provider that used it is archived.

## Why this model exists

1. Security boundary: core ships no autonomous runtime; whether an agent runs unattended is
   the operator's decision.
2. One door: every capability has one entry point, so each safety rule (the claim gate, the
   rollback door, review independence) is enforced once, on the path everyone uses.
3. Operational clarity: one state model for transitions and lifecycle events.
4. Review independence: one agent can implement while a different agent reviews
   without either agent owning the mission state machine.

## Core Principles

1. Planning on the Mission's branch, implementation in the resolved workspace.
2. One execution workspace per lane (or the write checkout on `single_branch`).
3. Lane transitions validated by the host state model.
4. Agents change state through commands, not direct file edits.
5. Activity logs and run state are audit artifacts, not the source of truth.

## Driving a run

An operator or an agent follows the loop `next` prints:

```bash
spec-kitty next --agent <agent> --mission <slug>
# Your agent calls: spec-kitty agent action implement WP01 --agent <name>
spec-kitty agent tasks move-task WP01 --to for_review
spec-kitty agent action review WP01 --agent <reviewer>
```

To run implementation and review with different agents, dispatch the implementer and the
reviewer as separate sessions, each with its own identity. The host, not either agent,
decides which lane transitions are legal, and the recorded lifecycle's `review-independent` guard
refuses an approval whose reviewer is not recorded as separated from the implementer.

A tool that needs machine-readable output uses `--json` on the ordinary commands, for example
`spec-kitty agent tasks status --json` and `spec-kitty next --json`. The Mission Status Read
API ([ADR `2026-10-01-2`](../adr/4.x/2026-10-01-2-mission-status-read-api-and-dashboard-extraction.md))
is the intended read interface; Core pins it for CI conformance only, and the CLI does not
launch it.

## Review flow

The host review flow is:

```text
in_progress -> for_review -> in_review -> approved -> done
```

A rejected review moves back to implementation:

```text
in_review -> in_progress -> for_review   (or in_review -> planned, to be claimed again)
```

Reviews should leave a review reference for both approval and rejection so
humans can trace why a WP moved.

## Worktrees and Protected Branches

The model assumes protected branches stay clean:

- Mission planning artifacts live on the Mission's branch until it lands
- implementation runs in the resolved execution workspace
- status events are appended by the host commands

A command that mutates state from protected `main` can hit branch-protection refusals.
`spec-kitty implement` creates or reuses the workspace before work starts; agents consume the
resolved workspace path rather than reconstructing it.

## What this means for teams

- Teams that want unattended runs can let an agent follow `spec-kitty next`.
- Teams with strict security constraints can keep coordination manual.
- Every team gets the same guards, whichever agent or tool drives the run.

## See Also

- [Run an Autonomous Mission](../guides/how-to/collaboration/run-an-autonomous-mission.md)
- [How to Develop in Parallel with Multiple Agents](../guides/how-to/collaboration/parallel-development.md)
- [Kanban Workflow](kanban-workflow.md)
