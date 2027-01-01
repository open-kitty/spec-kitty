---
title: Upgrade an existing Spec Kitty project
description: Bring an existing project to the installed Spec Kitty release with one command, and review what it changed.
doc_status: active
kind: How-To
updated: '2027-01-01T00:00:00Z'
related:
- guides/how-to/installation/install-and-upgrade
- guides/how-to/installation/uninstall
- guides/how-to/installation/upgrade-cli
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
---
# Upgrade an existing Spec Kitty project

After you upgrade the CLI, bring each existing project to that release with one command. This page says what the command changes, what it commits, and what it refuses.

> For upgrading the `spec-kitty` binary itself, see [Upgrade the CLI](upgrade-cli.md).
> For a project coming from Spec Kitty 3.2.7, read [Upgrade a project to Spec Kitty 4.0](upgrade-to-4-0.md) first.

## When do I need this?

Run a project upgrade when:

- You just upgraded the CLI (`pipx install --force --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"` or equivalent).
- A command that changes the project exits with code **4** and says `This project must be brought to this Spec Kitty release`. This happens when the project schema recorded in `.kittify/metadata.yaml` (`spec_kitty.schema_version`) is missing, is not a whole number, or is older than the one this release uses. A 3.2.7 project records the schema this release uses (3), so no command stops it this way: upgrade it all the same, as [Upgrade a project to Spec Kitty 4.0](upgrade-to-4-0.md) describes.
- You opened an older project on a newer CLI for the first time.

## The upgrade flow

From the repository root checkout, on your primary branch:

```bash
cd /path/to/your/project
spec-kitty upgrade
```

The command asks nothing. To see what it would change without writing anything:

```bash
spec-kitty upgrade --dry-run
```

For machine-readable output (see [JSON output](#json-output)):

```bash
spec-kitty upgrade --json
```

`--yes`, `--force` and `--verbose` are accepted so that existing scripts keep working; they change nothing.

## What `spec-kitty upgrade` does

`spec-kitty upgrade` runs the same step as `spec-kitty init` in an existing project, and then commits what the step changed. There is no list of migrations: the step looks at the project's files, changes what differs from this release, and keeps no record of having run. A second run finds nothing to change and makes no commit.

The step:

1. Reads `.kittify/config.yaml` to learn which agents you have configured. Agents you removed stay removed.
2. Brings `.gitignore` and `.gitattributes` to what a new project gets. Whole-folder ignore lines an earlier Spec Kitty wrote (`.claude/`, `.agents/skills/`, ...) are replaced by lines for Spec Kitty's generated files only; every line Spec Kitty cannot recognize as its own is kept. The command lists files that git now shows.
3. Removes files earlier releases generated and this one does not (agent profile copies, the `charter` command skill), where a manifest proves Spec Kitty wrote the bytes on disk. Generated `spec-kitty.*` command files inside the project are moved to `.kittify/backups/project-command-files/`.
4. Refreshes the generated skills and agent files (`AGENTS.md`, `.claude/CLAUDE.md`) of the configured agents, in the project and in your home agent folders.
   It also removes values about one person's computer that an earlier release put in shared files: `node_id` and `build_id` in `.kittify/config.yaml`, and the Python version and platform in `.kittify/metadata.yaml`. The project's `uuid` in `.kittify/config.yaml` is never changed.
5. Records the release (and, where it is missing, the project schema) in `.kittify/metadata.yaml`. This is the last write: a run that could not finish does not record the release.
6. Installs this clone's merge-driver settings.
7. On the run that brings the project across from an earlier release, says once how many Missions that release created: this release keeps them as an archive, and any still open must be finished with 3.2.7 or started again. It names none of them. It also names files this release no longer reads. Nothing is changed in either.

It leaves your data alone: `kitty-specs/`, `architecture/` and any other content you authored are not touched, and no worktree under `.worktrees/` is visited.

A file you edited is kept and named, and the command still exits 0. To take this release's version of such a file, delete it and run the command again. The one exception is a command skill (`.agents/skills/spec-kitty-<command>/SKILL.md`): it is always regenerated, and one that differed is named.

Per clone: the skills, the home-folder files and the git settings are not committed, so run `spec-kitty upgrade` (or `spec-kitty init`) once in every clone. Do it in order: upgrade one clone and push its commit; in every other clone pull that commit first, then run the command, which then commits nothing. Two clones that each upgrade from the same earlier commit make two commits that conflict in `.kittify/metadata.yaml` and `.kittify/command-skills-manifest.json` (see "The steps for a project coming from 3.2.7" in [Upgrade a project to Spec Kitty 4.0](upgrade-to-4-0.md)).

## What it commits

`spec-kitty upgrade` makes one commit on the checked-out branch, holding exactly the files the step changed that git shows. It never commits:

- a file that already had uncommitted changes before the run. If the run changed such a file too, the command names it and leaves it in your working tree;
- a file git ignores, or ignored before the run (for example your own files under `.claude/` that the old ignore lines hid);
- anything outside the project.

Nothing is committed, and the command says why, when `auto_commit` is disabled in `.kittify/config.yaml`. Nothing is committed outside a git repository. `spec-kitty init` in an existing project never commits: review and commit what it changed yourself.

Review a commit with `git show --stat HEAD`. Files under `kitty-specs/` hold your Mission history and are never part of it.

## JSON output

`spec-kitty upgrade --json` prints one object, for a finished run and for a refusal alike:

| Key | Meaning |
|---|---|
| `success` | `false` for a refusal or a step that could not finish. |
| `dry_run` | Whether this was a `--dry-run`. |
| `version_before`, `version_after` | The Spec Kitty release the project recorded before and after the run. |
| `changed` | One line per change made (with `--dry-run`: per change a real run would make). |
| `kept` | One line per file kept because you edited it. |
| `warnings` | Everything else to read, including why nothing was committed. |
| `earlier_release_missions` | How many Missions an earlier release created, on the run that brings the project across; `0` on every other run. |
| `commit`, `committed_paths` | The SHA of the commit this run made (`null` when it made none) and its files. |
| `error_code`, `errors` | The code and text of a refusal; `null` and empty otherwise. |

`spec-kitty upgrade --cli --json` is different: it prints the compatibility planner's contract and touches no project.

## Where it refuses

Each refusal changes nothing.

| Situation | Code | What to do |
|---|---|---|
| The checkout is a worktree under `.worktrees/` | `UPGRADE_IN_WORKTREE` | Run it in the repository root checkout; the message prints the `cd`. |
| The checked-out branch is a Mission, lane or coordination branch | `UPGRADE_ON_MISSION_BRANCH` | Run the printed commands: upgrade on the primary branch, then merge it into the Mission branch. |
| HEAD is detached | `UPGRADE_ON_DETACHED_HEAD` | Switch to a branch. `--dry-run` still runs. |
| The project records no Spec Kitty version | `UPGRADE_FLOOR_REFUSED` | Restore `.kittify/metadata.yaml` from the project's history, or set `spec_kitty.version` in it to the release that last upgraded the project; see [the upgrade floor](../../../migrations/upgrade-floor.md). |
| The project is below 3.2.7 | `UPGRADE_FLOOR_REFUSED` | Upgrade through 3.2.7 first; see [the upgrade floor](../../../migrations/upgrade-floor.md). |
| The project records a later release than this CLI | none | Upgrade the CLI. |

## Common follow-ups

After a successful project upgrade:

```bash
spec-kitty agent config sync   # Reconcile filesystem with config.yaml
spec-kitty doctor              # Health check
```

### If a Mission's `meta.json` is missing

Each Mission's `kitty-specs/<slug>/meta.json` carries its immutable `mission_id`. `spec-kitty upgrade` does not look at Missions. If git tracks that file but it is missing from your working tree, restore it with `git checkout -- kitty-specs/<slug>/meta.json`; for a Mission that never had a `mission_id`, run `spec-kitty migrate backfill-identity`, which rebuilds a missing file from the copy git holds and names a Mission whose tracked copy it cannot read.

## Exit codes

| Code | Meaning | What to do |
|------|---------|------------|
| 0    | Done, nothing to do, or a completed `--dry-run` | Continue working. |
| 1    | Refused (see [Where it refuses](#where-it-refuses)), or a step could not finish (`UPGRADE_INCOMPLETE`: the release is not recorded and nothing is committed) | Read the message, fix the cause, run it again. |
| 2    | Usage error (for example `--cli` with `--project`, or an option the command does not have) | Fix the command line. |
| 4    | (other commands that change the project) The project schema recorded in `.kittify/metadata.yaml` is missing, not a whole number, or older than this release uses. A 3.2.7 project does not get this code. | Run `spec-kitty upgrade`. |
| 5    | Project too new for the CLI | Upgrade the CLI first (`pipx install --force --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"`). |
| 6    | Project metadata unreadable (`.kittify/metadata.yaml` is not valid YAML, not UTF-8 text, larger than 256 KiB, or not a mapping) | Restore the file from the project's history: `git log -- .kittify/metadata.yaml` shows its earlier versions. Until then `upgrade` and commands that change the project are refused; read-only reports still run, except those that need a readable project (among them `charter context`, `mission-type list`, `agent config list`, `agent config status`, `verify-setup` and `service status`). |

## Options that are gone

`--target`, `--plan-json`, `--no-worktrees`, `--include-worktree`, `--all-worktrees` and `--in-flight` belonged to the migration chain `upgrade` ran before 4.0.0 and are removed; using one is a usage error (exit 2).

## Troubleshooting

**`spec-kitty upgrade` stopped with `UPGRADE_INCOMPLETE`** — The message names the file and the cause (for example a damaged manifest, or a `.gitattributes` that is a link). What the run had already changed is in your working tree, uncommitted; the release is not recorded. Fix the cause and run it again: the step picks up from the files as they are.

**A project that ran a 4.0 release candidate** — Release candidates were development builds. The repairs that only a release candidate needed are gone: the project goes through the same step as a 3.2.7 project, with no guarantee beyond that. The files `.kittify/migration-ledger.jsonl` and `.kittify/migrations/clone-local.jsonl` were written by release candidates. This release does not read, change or delete them; you can delete them. `spec-kitty migrate ledger` no longer exists.

**`spec-kitty upgrade` or `spec-kitty init` refuses with `UPGRADE_FLOOR_REFUSED`, or a command says it cannot run on a project older than 3.2.7** — See [Upgrading a project older than 3.2.7](../../../migrations/upgrade-floor.md).

**`spec-kitty upgrade` says my project schema is too new** — The installed CLI is older than the schema in `.kittify/metadata.yaml`. Upgrade the CLI: `pipx install --force --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"`.

## Rollback

The commit `spec-kitty upgrade` made can be reverted with git:

```bash
git revert HEAD
```

Generated files that git ignores (skills, home-folder files) are brought back to an earlier release by that release's own `spec-kitty init`. Reinstall the previous CLI version first: see [Rollback from a failed upgrade](uninstall.md#rollback-from-a-failed-upgrade).

## Next steps

- [Upgrade the CLI](upgrade-cli.md)
- [Upgrade lifecycle reference](../../../api/upgrade-lifecycle.md)
- [Init lifecycle reference](../../../api/init-lifecycle.md)
- [Install and upgrade overview](install-and-upgrade.md)
