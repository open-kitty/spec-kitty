---
title: 'Recovery: Coordination Branch Declared but Worktree Missing'
description: "Recovery when a mission's meta.json declares coordination_branch but the -coord worktree was never created, using spec-kitty doctor coordination --fix."
doc_status: active
kind: How-To
updated: '2026-12-22T00:00:00Z'
related:
- operations/recovery-index
- operations/stale-lane-seed
external_references:
- url: https://github.com/open-kitty/spec-kitty/blob/e1ff192fa07e67ff972a08590b149716cbac3e97/docs/archive/plans/engineering-notes/coord-splitbrain-rootcause.md
  title: 'Coord-branch bookkeeping: read/write split-brain root-cause'
---

# Recovery: Coordination Branch Declared but Worktree Missing

`spec-kitty agent context resolve` / `agent tasks map-requirements` fail with
`StatusReadPathNotFound`, or `spec-kitty doctor coordination` reports a
`COORDINATION_WORKTREE_NEVER_CREATED` or `COORDINATION_WORKTREE_MISSING`
finding.

## Why this happens

The mission's `meta.json` carries a `coordination_branch` key, but the
`.worktrees/<slug>-<mid8>-coord/` worktree was never created — commonly
because all planning happened on a separate feature branch instead of
through the coordination worktree. Read resolvers intentionally fail closed
rather than silently read stale primary status when coord topology is
declared but its authority surface is absent.

## Lead with the shipped fix

Diagnose first:

```bash
spec-kitty doctor coordination
```

This distinguishes two sub-cases:

- **The declared coordination branch was never created (or was deleted).**
  `--fix` handles this automatically — it removes the stale
  `coordination_branch` key from `meta.json` and re-derives topology:

  ```bash
  spec-kitty doctor coordination --fix --mission <mission-handle>
  ```

  `--fix` repairs only the Missions you name. `--fix --all-missions` sweeps
  **every** Mission; without `--mission` or `--all-missions` it refuses with
  `COORDINATION_FIX_SCOPE_REQUIRED` and changes nothing.

- **The branch exists but the worktree was never materialized.** `doctor
  coordination` prints the exact recreate command in its finding:

  ```bash
  git -C <repo-root> worktree add .worktrees/<slug>-<mid8>-coord kitty/mission-<slug>
  ```

## A plain directory where the worktree belongs (a husk)

`doctor coordination` reports `COORDINATION_WORKTREE_HUSK` when the
coordination worktree path holds a plain directory that is not a registered
git worktree. Released 4.0.0rc5's `agent tasks mark-status` left one when the
worktree was not materialized; every status reader then took it as the
coordination surface, so the board read every work package as `genesis`. The
finding names any status events in the husk that the coordination branch does
not hold.

```bash
spec-kitty doctor coordination --fix --mission <mission-handle>
```

`--fix` moves the husk, whole, under the git common directory
(`<git-common-dir>/spec-kitty/coordination-husks/`), printing where it is kept
before anything else runs, and never deletes it. It then re-materializes the
worktree from its branch and checks that a registered worktree is there. On
success it prints where the husk is kept and which events to re-record.
If the worktree is not there afterwards, or the step fails or is interrupted,
the husk is moved back to its path; if something now occupies that path, the
husk stays at the kept path and the output names it. A husk whose coordination
branch no longer exists is left in place, and the finding names the
missing-branch recovery instead. For a Mission only its own branch carries, the
husk is repaired only under `--mission`, as for a missing worktree.

`spec-kitty upgrade` reports each husk and names the
`doctor coordination --mission <slug> --fix` command; it does not repair it.
`doctor workspaces --fix` does not repair this case either: it cannot
materialize a worktree, and it keeps a husk that holds files rather than
delete the only copy.

## If you don't want coordination for this mission

If you never intended to use the coordination worktree (all planning already
lives on a plain feature branch), flatten instead of recreating: remove any
already-materialized coord worktree, then drop the `coordination_branch` key
and re-derive topology.

```bash
git worktree remove --force .worktrees/<slug>-<mid8>-coord   # if it exists
```

Edit `kitty-specs/<mission>/meta.json` to remove `coordination_branch`, then:

```bash
spec-kitty migrate backfill-topology
```

Re-run `spec-kitty agent mission finalize-tasks --mission <handle>` to
re-bootstrap canonical status on the primary checkout.

**Order matters:** removing `coordination_branch` from `meta.json` is not
enough by itself — the read resolver returns the coord worktree whenever it
exists on disk, checked *before* the `meta.json` field is even read. Remove
the worktree first (or in the same pass), or reads keep silently going to the
stale coord copy.

## Related

- [Stale lane seed after re-finalizing tasks](stale-lane-seed.md)
- [Coord-branch bookkeeping root-cause](https://github.com/open-kitty/spec-kitty/blob/e1ff192fa07e67ff972a08590b149716cbac3e97/docs/archive/plans/engineering-notes/coord-splitbrain-rootcause.md)
- [Recovery & Troubleshooting (agent-facing)](../guides/how-to/recovery/README.md) — implementation-crash and merge recovery
