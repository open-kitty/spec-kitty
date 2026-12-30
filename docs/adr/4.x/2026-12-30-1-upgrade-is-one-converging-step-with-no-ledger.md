---
title: 'ADR: bringing a project to this release is one converging step, with no migration ledger and no registered migrations'
description: 'init on an existing project is the one step that brings it to this release; upgrade runs it and commits. The migration chain and its ledger are deleted.'
status: Accepted
doc_status: active
kind: ADR
date: '2026-12-30'
updated: '2026-12-30T00:00:00Z'
---

# Bringing a project to this release is one converging step, with no migration ledger and no registered migrations

**Status:** Accepted (2026-12-30). It records the Operator's rulings of 29 and 30 December 2026
(Operation Shattered Glass III); the wording of this record is reviewed at the landing of the
change that carries it. The Operator confirmed on 30 December 2026 that ADR `2026-11-08-1` is
superseded.

**Date:** 2026-12-30

**Deciders:** Stijn Dejongh (operator).

**Reader:** a maintainer who changes what `spec-kitty init` or `spec-kitty upgrade` does to an
existing project, or who needs to change the shape of a project's files in a later release.

**Supersedes:**
[`2026-10-17-1` the applied-migration ledger](2026-10-17-1-explicit-migration-ledger.md), with
all its amendments, and
[`2026-11-08-1` the upgrade worktree pass](2026-11-08-1-upgrade-worktree-pass-is-plan-then-apply-and-migrations-must-converge.md).

## Context

Until this release, `spec-kitty upgrade` ran a chain of registered migrations under
`src/specify_cli/upgrade/`. A runner selected them by diffing an applied-migration ledger (two
append-only files, one tracked and one per clone) against an order manifest, applied each one,
recorded the result, visited worktrees, and stamped the project's version. ADR `2026-10-17-1`
decided that design. Thirteen amendments followed it in ten weeks. Most of them repaired the
machinery itself: adoption baselines, a lead block, substitutes for superseded migrations, a
structural reselection rule, a ledger lock, retired ids.

Three facts made the chain cost more than it gave:

- **One supported transition.** Release candidates are development artifacts. The only supported
  transition is from stable 3.2.7 to this release. Most registered migrations repaired a state
  that only a 4.0 release candidate could have produced.
- **Two places for one effect.** `spec-kitty init` on an existing project already brought
  `.gitignore`, `.gitattributes`, generated skills and agent files, and the per-clone
  merge-driver settings to the current shape. The chain did the same things again, in its own
  words, and the two drifted (#6416, #7217).
- **A record that could disagree with the files.** A ledger says a step ran. It does not say the
  effect is still there. Each disagreement (a fresh clone, a restored backup, a hand edit) needed
  another rule.

Amendment 2026-12-29 b of ADR `2026-10-17-1` made `upgrade` run the converging step of `init`
and left the chain in the tree, unreachable. This record is the decision that amendment
deferred, and it deletes the chain.

## Decision

1. **One converging step.** `spec-kitty init` on an existing project brings it to this release
   (`cli/commands/init.py::converge_existing_project`). `spec-kitty upgrade` in a project runs
   that step and commits the files it changed. There is no second path.
2. **The step decides from the project's files and keeps no record.** It reads what is there,
   changes what differs, and writes nothing that says it ran. A second run finds nothing to
   change. The release is recorded in `.kittify/metadata.yaml` last, so a run that could not
   finish does not record it.
3. **No ledger.** `.kittify/migration-ledger.jsonl` and `.kittify/migrations/clone-local.jsonl`
   are no longer read or written. A fresh `init` no longer seeds them. `spec-kitty migrate
   ledger` is removed.
4. **No registered migrations.** The registry, the order manifest, the runner, the detector, the
   finalizer, the worktree pass and every `m_*.py` module are deleted.
5. **A project that records no version is refused**, with the fix named. A ledger is not
   evidence of a version.
6. **Not carried**, by ruling: a `merged_at` stamp for Missions that landed under 3.2.7, any
   read of an earlier release's status files, the archive of old Antigravity
   `.agent/workflows/` files, the run-index heal, and the `single_branch` re-stamp (the standing
   command `spec-kitty migrate backfill-topology --restamp-single-branch` remains).

### How a later change to a project's files is carried

A later release that changes the shape of a project's files puts the change into the converging
step, as plain code, under these rules:

- **Idempotent.** It reads the files and acts only where they differ from the target shape. It
  must be safe to run on every `init` and every `upgrade`, in every clone, for ever.
- **Proof before removal.** It removes or replaces a file only where it can prove Spec Kitty
  wrote the bytes on disk (a manifest hash, a package-managed path). Anything else is kept and
  named. It never follows a link out of the project.
- **No record of having run.** If a step seems to need one, the effect is not derivable from the
  files, and the design is wrong for this step.
- **Per-clone effects are derived per clone.** An effect that lives outside version control
  (git config, `.git/info/exclude`, hooks) is checked and restored on each run in each clone, or
  installed at the point of use, as lane allocation does for the lane-tip recorder.
- **Tested at the command**, on a project a released version wrote
  (`tests/upgrade/fixtures/retirement/`), never on one the code under test produced.

This replaces the rule "never edit a shipped migration": there is no shipped migration to keep
frozen, and no content hash to compare.

## Evidence

Before the deletion, the last chain-based `upgrade` (commit `c20bd7fc76`) and the converging
`upgrade` were run on identical copies of one project built with the released 3.2.7 CLI: a
committed Mission, a second Mission with two work packages, one claimed with a lane worktree and
a commit, a `next` run, and a dashboard that had been started. Every migration still registered
was then asked, on the converged copy, whether it had work left. Five had:

| Chain effect the converging step did not have | Disposition |
|---|---|
| `.kittify/.dashboard` and `.kittify/preflight-warning.json` left by the 3.2.7 dashboard, and a dashboard server still running | **Carried** into the converging step (`core/retired_dashboard.py`). 3.2.7 ships the dashboard; this is not a candidate-only state. |
| `.worktrees/` in `.git/info/exclude` | Not needed: `.gitignore` carries `.worktrees/`, written by `init` and by the converging step. |
| `.spec-kitty/` in `.git/info/exclude` | Written at each lane allocation (`lanes/worktree_allocator.py`, `lanes/lane_checkout.py`). |
| `post-commit` and `post-rewrite` lane-tip recorder hooks | Installed at each lane allocation. A Mission from 3.2.7 is an archive and gets no new lane commits under this release. |
| Status-file exclusion in lane worktrees that already exist | Applied to each new lane checkout. For an existing one, `spec-kitty doctor sparse-checkout --fix` remains (`lanes/lane_status_exclusion.py`). A Mission from 3.2.7 is not continued. |

The other differences between the two runs came from the source the two commits do not share
(the Events write flip landed between them), not from the chain.

## Consequences

- **Repairs specific to release candidates are gone.** A project on an intermediate candidate
  goes through the same converging step, with no guarantee beyond what the step does for a
  3.2.7 project.
- **Ledger files in a project are left as they are.** Core does not read, rewrite or delete
  them. The ignore rule for `.kittify/migrations/` stays, so a per-clone file there is not
  committed by accident. A team may delete both files.
- **A `migrations:` block in `.kittify/metadata.yaml`** written by an earlier release is kept
  as it is: `ProjectMetadata.save` preserves every key it does not own.
- **`spec-kitty migrate ledger` is an unknown command.** The other `migrate` commands stay.
- **The lane status exclusion and the retired-dashboard cleanup live outside the chain**
  (`specify_cli/lanes/lane_status_exclusion.py`, `specify_cli/core/retired_dashboard.py`).
- **The reconciliation gate no longer treats `.kittify/migration-ledger.jsonl` as a file the
  tool writes.** A Mission that changes or deletes that file carries the change as content.
- **`pending_migrations` stays in the compat planner's JSON contract**, always empty, because
  the contract's consumers require the key.
- **Tests of the chain are deleted with it.** The rules that live on keep their tests, now
  against the living functions and the commands: `tests/upgrade/`, `tests/init/`,
  `tests/lanes/test_lane_status_exclusion.py`, `tests/core/test_retired_dashboard.py`.

## Not verified by this change

Windows, a governed project (a Charter provider established), agents other than Claude Code and
Codex, and a project on an intermediate release candidate were not exercised by the experiment
above.
