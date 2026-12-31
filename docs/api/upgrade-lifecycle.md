---
title: spec-kitty upgrade lifecycle
description: Reference for the spec-kitty upgrade command. What project mode changes and commits, what it refuses, and how the options interact.
doc_status: active
kind: Reference
updated: '2026-12-29T00:00:00Z'
related:
- api/cli-commands
- api/environment-variables
- api/init-lifecycle
audience:
- profile: end-users
  guidance_text: Written for end-users.
---
# `spec-kitty upgrade` lifecycle

Reference description of what `spec-kitty upgrade` modifies, in what order, and how its options interact. For task-oriented walkthroughs see [Upgrade the CLI](../guides/how-to/installation/upgrade-cli.md) and [Upgrade a project](../guides/how-to/installation/upgrade-project.md).

## Two upgrade scopes

Spec Kitty has two distinct upgrade concepts:

| Scope | What it changes | How |
|---|---|---|
| **CLI** | The `spec-kitty-cli` Python package on PATH. | `pipx install --force --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0rc11"`, `uv tool install --force --prerelease=if-necessary-or-explicit --index https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0rc11"`, or `pip install --upgrade --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0rc11"` ([Upgrade the CLI](../guides/how-to/installation/upgrade-cli.md)). |
| **Project** | One project's git files, `.kittify/` and agent surfaces, to match the installed CLI's release. | `spec-kitty upgrade` inside the project root (or `spec-kitty init` there, which runs the same step and commits nothing). |

The CLI never silently upgrades a project. Projects never silently upgrade the CLI.

## Synopsis

```text
spec-kitty upgrade [OPTIONS]
```

| Option | Description |
|---|---|
| `--cli` | Print CLI upgrade guidance only. Does not look for a project. Safe to run anywhere. |
| `--project` | Restrict to the current project. Errors outside a project. |
| `--dry-run` | Say what would change. Writes nothing and commits nothing. |
| `--json` | Print the result as one JSON object. |
| `--no-nag` | Suppress the upgrade-nag banner for this invocation only. |
| `--yes` / `--force` / `--verbose` | Accepted so that existing scripts keep working. The command asks no question and has one level of detail. They never bypass a refusal. |

`--target`, `--plan-json`, `--no-worktrees`, `--include-worktree`, `--all-worktrees` and `--in-flight` are
removed (they belonged to the migration chain project mode ran before 4.0.0); using one is a usage error.

`--cli` and `--project` together exit with code 2 (mutually exclusive).

## What gets modified

Project mode runs the step `spec-kitty init` runs in an existing project, then commits. The step decides
from the project's files alone and keeps no record of having run, so a second run changes nothing. In order:

1. **Refusals, before any write**: a checkout under `.worktrees/` (`UPGRADE_IN_WORKTREE`), a Mission, lane or
   coordination branch (`UPGRADE_ON_MISSION_BRANCH`, with the recovery printed), a detached HEAD on a writing
   run (`UPGRADE_ON_DETACHED_HEAD`), unreadable metadata (exit 6), a project too new for the CLI (exit 5), a
   project below the upgrade floor, one that records no version, or one recorded at a later release than the
   CLI (exit 1).
2. **Home folder**: Spec Kitty's own files in your home agent folders are refreshed, as every other command
   does at startup.
3. **`.kittify/config.yaml`** is read to learn which agents are configured. Only those are touched.
4. **`.gitignore` and `.gitattributes`** are brought to what a new project gets. Only lines Spec Kitty
   provably wrote are removed.
5. **Files earlier releases generated and this one does not** are removed where a manifest proves them
   unchanged; generated project-local command files are moved to `.kittify/backups/project-command-files/`
   (see [Project-local command files stay retired](#project-local-command-files-stay-retired)).
6. **Generated skills and agent files** of the configured agents are refreshed. A file you edited is kept and
   named; the exit code stays 0.
7. **`.kittify/metadata.yaml`** records the release, and the project schema where it is missing or not a
   valid stamp. This is the last write, so a run that could not finish does not record the release.
8. **This clone's merge-driver settings** are installed.
9. **Reports**: on the run that brings the project across from an earlier release, how many Missions that release created (one notice, no Mission named), and files this release no longer reads.
10. **One commit** of the files the step changed (see [What is committed](#what-is-committed)).

It leaves user data alone: `kitty-specs/`, `architecture/`, `docs/`, `src/` and anything else you author is
untouched, and no worktree under `.worktrees/` is visited.

### Generated, git-ignored command skills (`.agents/skills/`)

The shared command-skill projection `.agents/skills/spec-kitty-<command>/SKILL.md` — consumed
by Codex, Mistral Vibe, Pi, Letta, Google Antigravity, and Devin — is **generated, local-only state**. It is declared
`DERIVED` / git-`IGNORED` by the state contract (`shared_skills_projection`), so it is never
committed. Do **not** stage or commit the `.agents/skills/` tree as normal project content;
its ownership record is `.kittify/command-skills-manifest.json`, which a project may commit.

Because the projection is derived, `init`, `upgrade`, and `spec-kitty agent config sync`
regenerate it **idempotently to the canonical render**:

- A projection that already equals the current render is left byte-unchanged.
- A **stale or drifted** projection — for example one written by an older build, or one that
  disagrees with a manifest another checkout rewrote — is **regenerated to the canonical
  render**, not treated as a local edit requiring consent (#702). This keeps `.agents/skills/`
  coherent with the manifest after every reconcile and `spec-kitty doctor skills` green.
- A hand edit to a `spec-kitty.*` command skill is replaced the same way. Put customizations in a
  skill of your own.
- Your own, non-`spec-kitty` skills and files under `.agents/skills/` are never touched.
- Each regenerated projection is named once: `Regenerated a generated command skill that
  differed from the current version: <path>`. `upgrade --json` carries that line among its
  `warnings`, and `spec-kitty agent config sync --json` lists the paths under `regenerated`
  (without the human line). A regenerated skill counts as installed in the
  `N command skills installed` line. The exit code is unchanged (#6155).
- The regenerate only runs while the state contract still declares `shared_skills_projection`
  `DERIVED` and git-`IGNORED`. If it does not, or the surface is missing, a drifted projection is
  kept and reported for consent, like any other managed surface.
- A **retired** command's drifted projection is removed together with its manifest entry. A
  directory at that path is refused, a path the manifest does not own is never touched, and a
  projection another configured agent still owns is left in place.

**Fresh clone:** `.agents/skills/` is absent until it is produced by `init`/`upgrade`, or
restored with `spec-kitty agent config sync --create-missing`. Its absence is expected, not a
defect; the manifest describes what will be regenerated.

### Project-local command files stay retired

Since 3.1.2 the `spec-kitty.*` slash-command files are installed once, globally, in your home
agent directories (`~/.claude/commands/`, `~/.gemini/commands/`, …). A per-project copy an older
release left behind is moved to `.kittify/backups/project-command-files/` when it carries Spec
Kitty's `<!-- spec-kitty-command-version: … -->` marker. The marker shows who created the file, not
that nobody changed it, so the file is moved, never deleted. A file without the marker is yours: it
is never touched and is named. A command folder reached through a link is left alone.

Nothing writes per-project copies, so an upgrade cannot reintroduce them.

## What is committed

One commit on the checked-out branch, holding exactly the files the step changed that git shows. Never in
it: a file that already had uncommitted changes before the run (if the run changed it too, it is named and
left in the working tree), a file git ignores or ignored before the run, anything outside the project.
Nothing is committed when `auto_commit` is disabled (the command says so) or outside a git repository.
`spec-kitty init` in an existing project never commits.

## What does **not** get modified

- Git state beyond the one commit above: no stages left behind, no branches.
- `kitty-specs/`: every mission directory, spec, plan, task file, and status event log is preserved.
- Agent directories that are not in `config.yaml`: if you removed `.gemini/` and never added `gemini` back to config, the upgrade will not recreate it.
- User-authored content under `architecture/`, `docs/`, `src/`, etc.
- Environment variables, PATH, shell config.

## Lazy compatibility gate

When the project schema does not match the installed CLI, commands like `spec-kitty next` and `spec-kitty implement` are blocked until you upgrade. The gate reads the project schema, not the recorded release: a project recorded at an earlier release with the current schema is not blocked.

| Schema state | Exit code | Remediation |
|---|---|---|
| Up to date | 0 | None. |
| Project older than CLI | 4 | `spec-kitty upgrade` |
| Project newer than CLI | 5 | Upgrade the CLI (`pipx install --force --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0rc11"`). `--yes` does **not** bypass this. |
| Metadata corrupt | 6 | Check `.kittify/metadata.yaml` exists and is valid YAML. |

Commands that are always allowed regardless of schema:

```bash
spec-kitty --help
spec-kitty --version
spec-kitty upgrade --dry-run   # always allowed
spec-kitty upgrade --cli       # always allowed
```

After the project schema is compatible, inspect the current Mission's work
packages with:

```bash
spec-kitty agent tasks status --mission <mission>
```

## When is a project upgrade required?

Run `spec-kitty upgrade` after every CLI upgrade: generated skills and agent files change between releases.
It is required (commands are blocked) only when the project schema is behind. Check ahead of time with:

```bash
spec-kitty upgrade --dry-run
```

`Project is already at Spec Kitty <version>; nothing to change.` means nothing would be written.

## Reviewing generated changes

The commit shows what changed in version-controlled files:

```bash
git show --stat HEAD
```

`.agents/skills/` is git-ignored generated state (see above), so it does not appear there;
review it on disk and rely on `spec-kitty doctor skills` for its coherence.

Typical changes: `.gitignore`, `.gitattributes`, `.kittify/metadata.yaml`, the skill manifests under
`.kittify/`, `AGENTS.md`.

When the command reports that its changes were left uncommitted (`auto_commit` disabled, a file that
already had uncommitted changes, or a hook rejected the commit), review them with `git status` and
`git diff`, then stage the listed files by name:

```bash
git add -- .kittify/metadata.yaml <other files git status lists>
git commit -m "chore: upgrade Spec Kitty project to <version>"
```

Or use `spec-kitty safe-commit <those files> -m "chore: upgrade Spec Kitty project to <version>"`.

## Upgrade nag

When a newer CLI is available on PyPI, spec-kitty prints a single banner before normal output:

```
Spec Kitty 3.2.1 is available; you have 3.2.0.
Upgrade with: pipx upgrade spec-kitty-cli
```

Behaviour:

- Throttled to once per 24 hours by default.
- Configurable via `SPEC_KITTY_NAG_THROTTLE_SECONDS=<seconds>` or `~/.config/spec-kitty/upgrade.yaml` → `nag.throttle_seconds`.
- Disable per invocation with `--no-nag`; per session with `SPEC_KITTY_NO_NAG=1`.
- Automatically suppressed in CI (`CI=1`) and when stdout is not a TTY.
- Suppressing the nag never bypasses the compatibility gate — incompatible projects still exit 4 or 5.

## JSON output

Project mode prints one object, for a finished run and for a refusal alike: `success`, `dry_run`,
`version_before`, `version_after`, `changed`, `kept`, `warnings`, `earlier_release_missions`, `commit`,
`committed_paths`, `error_code`, `errors`. See
[Upgrade an existing Spec Kitty project](../guides/how-to/installation/upgrade-project.md#json-output).

```bash
spec-kitty upgrade --dry-run --json | jq '.changed | length'
# 0
```

`--cli --json` prints the compatibility planner's document instead (`case`, `decision`, `cli`, `project`,
`upgrade_hint`, ...), whose `pending_migrations` array is always empty:

```bash
spec-kitty upgrade --cli --json | jq -r '.upgrade_hint.command'
# pipx upgrade spec-kitty-cli
```

## Examples

```bash
# Show CLI upgrade hint, anywhere
spec-kitty upgrade --cli

# Say what a project upgrade would change
spec-kitty upgrade --dry-run

# Bring the project to this release and commit (CI; --yes is accepted, nothing is asked)
spec-kitty upgrade --yes

# Project-only upgrade, JSON result for tooling
spec-kitty upgrade --project --json
```

## See also

- [Upgrade the CLI](../guides/how-to/installation/upgrade-cli.md)
- [Upgrade a project](../guides/how-to/installation/upgrade-project.md)
- [Init lifecycle](init-lifecycle.md)
- [Environment variables](environment-variables.md)
- [CLI commands](cli-commands.md)
