---
title: How to Create a Feature Specification
description: 'How to create a feature specification with Spec Kitty 3.2: Use this guide to capture a new feature specification with /spec-kitty.specify.'
doc_status: active
kind: How-To
updated: '2026-06-03T00:00:00Z'
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
related:
- guides/how-to/missions/create-plan
- guides/how-to/missions/keep-main-clean
- guides/how-to/missions/switch-missions
---
# How to Create a Feature Specification

Use this guide to capture a new feature specification with `/spec-kitty.specify`.

## When to Use

Run this when you are starting a brand-new feature and need a spec before planning or implementation.

## The Command

In your agent:

```text
/spec-kitty.specify <description>
```

Run it from the repository root checkout. The Mission gets a branch and a worktree of its own, `.worktrees/<slug>-<id>-coord`, and its planning files are created in `kitty-specs/` there. Your checkout stays on its branch, with its uncommitted changes. The Mission lands on the current branch, unless you pass `--target-branch`.

When you run the direct CLI form (`spec-kitty specify --mission-type <id> <description>`, where `<id>` is one of the Mission Types the project supplies, listed by `spec-kitty mission-type list`; Spec Kitty chooses none for you), it creates the mission scaffold and marks the result as scaffold-only. Fill `spec.md` with the complete specification before running `spec-kitty plan --mission <mission>`.

## The Discovery Interview

After the command, the CLI interviews you for missing details. You must answer each question before the spec is generated. Expect the agent to respond with `WAITING_FOR_DISCOVERY_INPUT` until the interview is complete.

## What Gets Created

In the Mission's worktree:

- `kitty-specs/<mission>/spec.md`
- `kitty-specs/<mission>/meta.json`
- `kitty-specs/<mission>/checklists/requirements.md`

## Example

```text
/spec-kitty.specify Build a photo organizer that groups albums by date and supports drag-and-drop reordering.
```

During discovery, answer follow-up questions (roles, constraints, success criteria). Once complete, write the specification content to `kitty-specs/<mission>/spec.md` in the Mission's worktree.

## Troubleshooting

- **Stuck on discovery**: Answer the remaining interview questions. The spec will not be created until the interview is complete.
- **Wrong directory**: Run from the repository root checkout, not from a worktree. To keep a Mission in a linked worktree you made yourself, create it with `spec-kitty agent mission create --owned-checkout <path>`.
- **Wrong landing branch**: Check `spec-kitty agent mission branch-context --json` before creating the mission, or pass `--target-branch <branch>` explicitly.
- **Need to revise the spec**: Re-run `/spec-kitty.specify` with the updated description and follow the interview again.

---

## Command Reference

- [Slash Commands](../../../api/slash-commands.md) - All `/spec-kitty.*` commands
- [CLI Commands](../../../api/cli-commands.md) - Full CLI reference

## See Also

- [Create a Plan](create-plan.md) - Next step after specification
- [Keep Main Clean](keep-main-clean.md) - Choose a target branch without changing planning location
- [Switch Missions](switch-missions.md) - Choose different mission types

## Background

- [Spec-Driven Development](../../../architecture/spec-driven-development.md) - Why specs come first
- [Mission System](../../../architecture/mission-system.md) - How missions affect specifications

## Getting Started

- [Getting Started Tutorial](../../tutorials/getting-started.md) - Hands-on introduction
- [Your First Mission](../../tutorials/your-first-mission.md) - Complete workflow walkthrough
