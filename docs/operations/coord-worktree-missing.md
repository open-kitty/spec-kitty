---
title: 'Recovery: Coordination Branch Declared but Worktree Missing'
description: "Recovery when a mission's meta.json declares coordination_branch but the -coord worktree was never created, using spec-kitty doctor coordination --fix."
doc_status: active
kind: How-To
updated: '2027-01-01T00:00:00Z'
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

## A Mission only its Mission branch holds

A Mission settled to `lanes_with_coord` keeps its planning documents on its
Mission branch. Once its coordination worktree is gone (for example a removed
worktree, or a fresh clone that has the branch), no checkout holds the Mission's
directory.
`doctor coordination` finds such a Mission through the custody service
(`execution-service/`), which answers which Missions the repository's branches
hold. Core does not read the branches itself.

The command uses, in this order:

1. the service you address: set `SPEC_KITTY_CUSTODY_URL` to its root
   (`http://127.0.0.1:<port>`) and `SPEC_KITTY_CUSTODY_TOKEN_FILE` to a file that
   holds its bearer token. A service of another repository is refused;
2. one that already runs for this repository;
3. one it starts: the released build this spec-kitty pins, downloaded and checked
   on first use (about 25 MB). The service runs on Java 25 or later (`JAVA_HOME`, or `java` on
   `PATH`), also on Linux and Windows, where the Events services need none. It
   stays up for the next command and stops itself after 30 idle minutes;
   `spec-kitty service stop --service custody-service` stops it now.

To start a build of your own instead, with a Java 25 JDK in a checkout of
open-kitty/spec-kitty:

```bash
execution-service/tools/install-local.sh
export SPEC_KITTY_CUSTODY_SERVICE_BINARY=<the path after "installed:">
export SPEC_KITTY_SERVICE_UNPINNED=1   # prints a warning on every start
```

A running service is used whatever its build. After you install a newer one, stop
the old one, so that the next command starts yours. Name the installed jar, not
the one under `build/libs/`: a rebuild replaces that file under a running service.

In a repository without a local `kitty/mission-*` branch there is nothing to look
for: the command starts nothing and needs no Java. With `--mission` and a Mission's
full directory name that a checkout holds, it starts nothing either. An id or its
first eight characters can also name a Mission on a branch, so then it asks the
service.

Without a service, restore one Mission's worktree by hand from the repository
root, where `<slug>` is the Mission's directory name:

```bash
git worktree add .worktrees/<slug>-coord <mission-branch>
```

| Finding | Meaning |
|---|---|
| `COORDINATION_BRANCH_SCAN_NOT_PERFORMED` (warning) | No custody service could be used or started, or it stopped answering; the next step names the cause's remedy. Missions only a Mission branch holds were not looked for: none is reported, and `--fix` restores none. Every other check ran. |
| `COORDINATION_BRANCH_SCAN_NOT_PERFORMED` (error, exit 1) | `--mission` named a Mission no checkout holds, and the branches could not be looked at. The Mission is not reported as not found, and nothing was repaired. |
| `COORDINATION_BRANCH_SCAN_INCOMPLETE` (warning) | The service could not read the named Mission branches in full (a damaged ref, or a `meta.json` it cannot understand). A Mission only such a branch holds is not reported. One unreadable record that every branch inherited can be the cause. |
| `COORDINATION_BRANCH_SCAN_INCOMPLETE` (error, exit 1) | `--mission` named a Mission no checkout holds, and a Mission branch could not be read or its record was unreadable. The warnings of the run name the branches. Nothing was checked or repaired. |
| `COORDINATION_BRANCH_META_UNREADABLE` (warning) | The service lists the Mission on its Mission branch, but its `meta.json` there could not be served or decoded. It is reported, never repaired. |

The service knows a Mission by its `mission_id`. A directory on a Mission
branch whose `meta.json` has no `mission_id` is not a Mission to it, and
`doctor coordination` does not report it; `spec-kitty doctor identity` reports
such a directory once a checkout holds it.

A branch-only Mission counts when a local `kitty/mission-*` branch (not a lane
branch) holds it and the Mission's own `meta.json` names that branch as its
`mission_branch` or `coordination_branch`. `--fix --all-missions` reports it
and leaves its worktree alone; `--fix --mission <handle>` restores it.

`spec-kitty upgrade` reports each husk and names the
`doctor coordination --mission <slug> --fix` command; it does not repair it.
`doctor workspaces --fix` does not repair this case either: it cannot
materialize a worktree, and it keeps a husk that holds files rather than
delete the only copy.

## If you don't want coordination for this mission

> **Not for a Mission created without `--topology`.** Its `-coord` worktree and its
> `kitty/mission-<mission>` branch hold all of its files. Removing them deletes the Mission.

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
