---
title: 'Upgrading a Project Older Than 3.2.7'
description: 'Spec Kitty upgrades projects from 3.2.7 or later. Upgrade an older project through 3.2.7 first, then to the current release.'
doc_status: active
kind: How-To
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
updated: '2026-12-22T00:00:00Z'
related:
- guides/how-to/installation/upgrade-project
- changelog/CHANGELOG
---

# Upgrading a project older than 3.2.7

Use this page when `spec-kitty upgrade` or `spec-kitty init` refuses with `UPGRADE_FLOOR_REFUSED`,
or when another command says the project was last upgraded by a release older than 3.2.7 and
cannot run.

## What changed

The current release upgrades a project only if Spec Kitty 3.2.7 or later last upgraded it.
The upgrade steps (migrations) for older projects were removed from the current release.
They are still in the releases that shipped them, so you upgrade an older project in two
hops. The version that last upgraded a project is recorded as `spec_kitty.version` in
`.kittify/metadata.yaml`.

## Upgrade in two hops

Before you start, commit everything (or copy `.kittify/` and any customized agent files somewhere safe).
The 3.2.7 upgrade in the first hop predates the protections later releases added: on an older project it can
delete customised template files without a backup. See
[Check material that earlier releases may have damaged](../guides/how-to/installation/upgrade-to-4-0.md#4-check-material-that-earlier-releases-may-have-damaged).

1. Install Spec Kitty 3.2.7, the latest 3.x release:

   ```bash
   pipx install --force spec-kitty-cli==3.2.7
   ```

2. In your project, upgrade to 3.2.7 and commit the result:

   ```bash
   spec-kitty upgrade
   git status
   git add -A && git commit -m "chore: upgrade Spec Kitty project to 3.2.7"
   ```

3. Reinstall the current release and upgrade again:

   ```bash
   pipx install --force --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0rc10"
   spec-kitty upgrade
   ```

If you use `pip` or `uv` instead of `pipx`, install `spec-kitty-cli==3.2.7` the same way you
installed Spec Kitty, then the current release
([Upgrade the CLI](../guides/how-to/installation/upgrade-cli.md) has each command). With `uv` and the release index,
3.2.7 needs the flag the [rollback steps](../guides/how-to/installation/uninstall.md#1-reinstall-the-previous-cli-version) give.

## What still works before you upgrade

On a project below 3.2.7, the current release runs only commands that it knows leave your
tracked project files and event logs alone:

- `spec-kitty doctor` checks without a repair flag (`--fix`, `--apply`, `--prune`, `--repair`,
  `--close-stale`);
- the `--dry-run` form of the `spec-kitty migrate` commands;
- `spec-kitty migrate repin-hooks`, which rewrites only this clone's `.git/hooks`. Use it if
  commits fail after you reinstalled Spec Kitty;
- `spec-kitty agent tasks status`, `spec-kitty agent config list`,
  `spec-kitty agent config status`, `spec-kitty verify-setup` and `spec-kitty service status`;
- help and version.

Every other command refuses until the project is upgraded through 3.2.7. A command that
changes the project would work on files that no supported upgrade produced. A command runs
here only once it is known to write nothing, so a few commands that write only local files
are refused as well.

`spec-kitty init` refuses too. Running it on an existing project below 3.2.7 used to record the
current release's version without upgrading anything, after which `spec-kitty upgrade` skipped
every step the project still needed. To start over instead of upgrading, back up `.kittify/`,
remove it, and run `spec-kitty init` again; the new configuration does not carry over your old
charter or settings.

A project whose `.kittify/metadata.yaml` records no version (its `spec_kitty.version` is
absent, empty or null) is refused too (see below). `spec-kitty upgrade`,
`spec-kitty init`, `spec-kitty migrate` and every command that changes the project apply that one
rule, so `spec-kitty init` no longer records the current release's version on such a project.

## What the refusal does not cover

A `.kittify/` with no `metadata.yaml` at all is not refused by `spec-kitty init` or by the
commands that change the project: it is the not-initialized state, and `spec-kitty init` on it
backs up existing content and proceeds. `spec-kitty upgrade` refuses it, because it records no
version (see below).

## After the two hops: the charter's languages (releases before 4.0.0)

The 3.2.7 upgrade can record `catalog.languages: []` in `.kittify/charter/charter.yaml` for a
project whose older charter files named no languages (#5335). That mattered while Spec Kitty read
`charter.yaml`; from 4.0.0 it reads no local governance file, and `charter generate` and
`charter interview` are removed. If your project continues to 4.0.0, re-author the governance you
want in force as pack material for the Charter service instead: see
[Upgrade a project to Spec Kitty 4.0](../guides/how-to/installation/upgrade-to-4-0.md).

## Projects from very old releases

Some early releases (for example 0.2.0 and the 2.0.x line) were never published on PyPI.
Spec Kitty 3.2.7 still contains every migration from those releases, so step 2 also upgrades a
project that one of them created. You do not need any intermediate release.

## If the refusal names a version you did not expect

The refusal reads the version from `.kittify/metadata.yaml`. If that file is out of date (for
example, it was restored from an old commit), restore the current file from your project's
history instead of reinstalling 3.2.7.

## If the refusal says the recorded version is not a valid version

A `spec_kitty.version` that is not a version (for example `abc`, or `3.2.6` with text after it)
does not show that the project is at 3.2.7 or later. `spec-kitty upgrade`, `spec-kitty init`
and every command that changes the project refuse it; the commands listed above still run.
Correct the value in `.kittify/metadata.yaml` to the release that last upgraded the project:
`git log -- .kittify/metadata.yaml` shows the file's earlier versions. If that release is older
than 3.2.7, follow the two hops above.

## If the refusal says the project records no version

When `.kittify/metadata.yaml` names no version, `spec-kitty upgrade`, `spec-kitty init` and
every command that changes the project refuse the project; when the file is missing,
`spec-kitty upgrade` does. Nothing else in a project shows which release last upgraded it, and
bringing it to this release anyway would hide the steps of every release it may have skipped.
(Release candidates of 4.0.0 accepted a migration ledger, `.kittify/migration-ledger.jsonl`, as
evidence instead. This release does not read that file, and no release writes it any more.)

Restore the file from your project's history, then run `spec-kitty upgrade` again:

```bash
git log -- .kittify/metadata.yaml                  # lists its earlier versions
git checkout <commit> -- .kittify/metadata.yaml    # restores one
spec-kitty upgrade
```

If the history holds no usable copy, set `spec_kitty.version` in the file to the Spec Kitty release
that last upgraded the project, commit, and run `spec-kitty upgrade`. If that release is older than
3.2.7, or the project has never been upgraded by 3.2.7 or later, follow the steps above.

## Records of removed migrations

A project that ran a 4.0.0 release candidate holds a migration ledger
(`.kittify/migration-ledger.jsonl`, and `.kittify/migrations/clone-local.jsonl` in each clone). This
release has no migrations and reads neither file. They are history, not errors, and you can delete them.

One record in such a ledger may not describe a run: `migrate_lifecycle_envelope`. On a project that was at
3.2.7 or later, the ledger recorded it as successful when the project adopted the
ledger (or at `spec-kitty init`), but the migration never ran there. It was removed in #8095.
On such a project the lifecycle logs keep the format the current release writes, and nothing is
missing.

The migration did run if a 4.0.0 pre-release upgraded the project from a version below
3.2.6rc2, before the upgrade floor existed. We know of no project in that state. You can tell
by the files it left: a `status.events.jsonl.pre-migration.bak` beside a Mission's
`status.events.jsonl`, or a `canonical-events.jsonl.pre-migration.bak` in `.kittify/`. On such
a project some lifecycle rows carry an older envelope (`"schema_version": "3.0.0"`, no
`aggregate_type`). The current release reads those rows as they are and does not rewrite them.
Nothing reads the `.pre-migration.bak` files any more; they are copies of the logs from before
the rewrite, and you may delete them once the project works as you expect. While they are
untracked, `spec-kitty doctor mission-state --fix` refuses to run, because it wants those
directories clean; delete or commit them first.
