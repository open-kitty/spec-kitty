---
title: 'Recovery: --start-branch Coordination Divergence'
description: 'Recovery when agent mission create <mission_slug> --start-branch plus coord topology diverges the coordination branch from the primary planning commit, blocking every lane claim.'
doc_status: active
kind: How-To
updated: '2026-08-15T00:00:00Z'
related:
- operations/recovery-index
- operations/coord-off-main-addadd
external_references:
- url: https://github.com/open-kitty/spec-kitty/blob/e1ff192fa07e67ff972a08590b149716cbac3e97/docs/archive/plans/engineering-notes/coord-splitbrain-rootcause.md
  title: 'Coord-branch bookkeeping: read/write split-brain root-cause'
---

# Recovery: --start-branch Coordination Divergence

Every `spec-kitty agent action implement WP##` claim fails with an add/add
conflict on `lanes.json`, even after re-finalizing tasks.

## Why this happens

`spec-kitty agent mission create <mission_slug> --start-branch <start-branch>` (pr-bound) plus
coord topology produces a coordination branch (`kitty/mission-<slug>`) that
does **not** contain the primary planning commit: coord branches from the
old base and gets its own planning snapshot, while spec/plan/tasks and
`lanes.json` land on `<start-branch>`. Lanes seed from coord and merge the
primary `planning_commit_sha` — an add/add conflict on `lanes.json` (it
embeds the SHA) on every claim. Re-finalizing does not converge: the
allocator regenerates coord's snapshot on each claim, and re-finalize
re-captures `planning_commit_sha` against the tip *before* its own commit —
a self-inconsistent loop. Root cause: [Coord-branch bookkeeping split-brain
root-cause](https://github.com/open-kitty/spec-kitty/blob/e1ff192fa07e67ff972a08590b149716cbac3e97/docs/archive/plans/engineering-notes/coord-splitbrain-rootcause.md).

## No shipped `--fix` for this case

There is no `doctor` subcommand for coord/primary divergence of this shape.
`spec-kitty doctor coordination --fix` only removes stale
`coordination_branch` keys and fast-forwards simple Gap-1 staleness — it does
not reconcile two branches that both hold independent planning commits.

## Manual fix (operator-approved)

Reconcile coord FROM the start branch — merge the start branch into the
coord branch, not the other way round. (`spec-kitty doctor coordination`
prints the exact `.worktrees/<slug>-<mid8>-coord` path for your mission —
use that instead of hand-constructing it.)

```bash
git -C .worktrees/<slug>-<mid8>-coord merge <start-branch>
```

Spec Kitty's merge drivers auto-reconcile `issue-matrix.json` and
`meta.json`; `lanes.json` auto-merges, or resolve
with `git checkout --theirs -- lanes.json` if it doesn't. Coord now CONTAINS
the planning commit, so the next lane seed is a no-op merge and allocation
succeeds.

## Related

- [Coordination branch created off main (add/add)](coord-off-main-addadd.md)
- [Coord-branch bookkeeping root-cause](https://github.com/open-kitty/spec-kitty/blob/e1ff192fa07e67ff972a08590b149716cbac3e97/docs/archive/plans/engineering-notes/coord-splitbrain-rootcause.md)
- [Recovery & Troubleshooting (agent-facing)](../guides/how-to/recovery/README.md) — implementation-crash and merge recovery
