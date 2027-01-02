---
title: How to Keep Main Clean
description: 'Keep Mission work off main: where a Mission writes its files, which branch it lands on, and how to choose another one.'
doc_status: active
kind: How-To
updated: '2027-01-02T00:00:00Z'
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
related:
- guides/how-to/missions/create-plan
- guides/how-to/missions/create-specification
- guides/how-to/missions/generate-tasks
- guides/how-to/missions/merge-mission
---
# How to Keep Main Clean

A Mission does its work on a branch and in a worktree of its own, so creating one never commits to the branch you are on. Use this guide to choose where the finished work lands when that must not be `main`.

## Know the Three Moving Parts

- repository root checkout: where you run the commands. It stays on your branch, and your uncommitted changes stay untouched
- target branch: the branch the finished Mission lands on with `spec-kitty consolidate`
- the Mission's worktree, `.worktrees/<slug>-<id>-coord`: where the Mission's files are written and committed, on the Mission's own branch `kitty/mission-<slug>-<id>`. A Mission with several lanes adds one worktree per lane

Where you run the commands and where the Mission lands are separate choices. Running from the repository root checkout does not force `main`.

## Start on an Existing Branch and Keep It as the Target

If you are already on the branch that should receive the work, verify the branch contract first:

```bash
spec-kitty agent mission branch-context --json
```

If the JSON shows the current branch, `planning_base_branch`, and `merge_target_branch` all pointing at the branch you want, run `/spec-kitty.specify` normally from the repository root checkout.

This is the simplest way: be on your release or integration branch when you create the Mission.

## Pick an Explicit target branch

To land somewhere other than the current branch, name that branch. Your checkout is not switched to it:

```bash
spec-kitty agent mission branch-context --json --target-branch develop
spec-kitty agent mission create "new-dashboard" --mission-type software-dev --target-branch develop --json
```

The packaged `/spec-kitty.specify` prompt now tells the agent to restate:

- the current branch
- `planning_base_branch`
- `merge_target_branch`
- whether the current checkout matches the intended target

If those values do not match the branch you want, the agent should stop and confirm before it creates artifacts.

## Use `main` Only When You Mean `main`

If the Mission should actually land on `main`, either:

- start from `main` and let the default current-branch behavior apply, or
- pass `--target-branch main` explicitly

Do not treat `main` as a synonym for "the repository root checkout."

## Run from the Root, Work in the Mission's Worktree

The normal flow is:

1. Run `/spec-kitty.specify`, `/spec-kitty.plan`, and `/spec-kitty.tasks` from the repository root checkout.
2. Those commands write and commit the planning files in the Mission's worktree. Each one names the folder.
3. Start implementation with `spec-kitty next --agent <agent> --mission <handle>`.
4. A small Mission is implemented in the same worktree, one work package at a time. A larger one gets one more worktree per lane.
5. `spec-kitty consolidate` lands the Mission on its target branch and removes its worktrees and branches.

`consolidate` names the ignored files in a worktree, such as a `.venv` or a `.env`, before it deletes them. Pass `--keep-worktree` to keep the worktree.

## Work in the repository root checkout instead

Pass `--topology single_branch` to keep the Mission out of a worktree:

```bash
spec-kitty agent mission create "new-dashboard" --mission-type software-dev --topology single_branch
```

- On a protected target, such as `main`, this makes the Mission branch and switches the repository root checkout to it. The checkout must have no uncommitted changes.
- On any other target, the Mission's commits go straight to the target branch.

If you need to inspect the recorded branch contract later, use:

```bash
spec-kitty agent mission branch-context --json --target-branch <branch>
```

## Override the Merge Target Only Intentionally

By default, `spec-kitty consolidate` lands in the mission's recorded target branch.

Use this only when you intentionally need a different destination:

```bash
spec-kitty consolidate --target main
```

If you are reaching for `--target`, confirm first that the mission was not simply created against the wrong target branch.

## Troubleshooting

### I’m in the repository root checkout but I do not want `main`

Stay in the repository root checkout. Change the branch intent, not the location:

- pass `--target-branch <branch>` when you create the Mission, or
- check out the branch you want before `/spec-kitty.specify`

### Why am I being told to switch branches?

A Mission with a worktree of its own never needs this. The message concerns a Mission whose files are in your own checkout (made with `--topology single_branch`, or by release 4.0.0), and that checkout is on another branch.

The planning prompts now use `branch-context --json` and should restate that mismatch. If the restated `planning_base_branch` is wrong, stop and pick the right target before creating more artifacts.

### Where are the Mission's files?

In its worktree until it lands. `spec-kitty agent mission check-prerequisites --json --mission <handle>` names the folder (`mission_checkout`), and `spec-kitty agent tasks status --mission <handle>` shows its progress. Both work from the repository root checkout.

## See Also

- [Create a Specification](create-specification.md)
- [Create a Plan](create-plan.md)
- [Generate Tasks](generate-tasks.md)
- [Merge a Feature](merge-mission.md)
