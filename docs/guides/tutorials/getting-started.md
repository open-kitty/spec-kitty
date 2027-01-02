---
title: Getting Started with Spec Kitty
description: Install Spec Kitty 4.0, initialize a project, and create your first mission with a guided beginner workflow.
doc_status: active
kind: Tutorial
updated: '2026-12-31T00:00:00Z'
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
related:
- guides/how-to/installation/install-spec-kitty
- guides/tutorials/your-first-mission
---
# Getting Started with Spec Kitty

**Divio type**: Tutorial

In this tutorial, you'll install Spec Kitty and create your first mission specification.

**Time**: ~30 minutes
**Prerequisites**: Python 3.11+, Git, an AI coding agent (Claude Code, Cursor, Gemini CLI, etc.)

![Getting started with Spec Kitty - Mission Kitty hero](../../assets/images/getting-started-mission-kitty.png)

_Stylized splash — the "GET STARTED" lettering is decorative. Install steps and the rest of this tutorial are in the text below; for a dedicated install guide see [Install Spec Kitty](../how-to/installation/install-spec-kitty.md)._

## Step 1: Install Spec Kitty

Install the CLI with `pipx`:

```bash
pipx install --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"
```

`pipx` is preferred for command-line tools because it creates an isolated
virtual environment for Spec Kitty and avoids the
`externally-managed-environment` errors that modern Linux distributions can
raise for direct `pip install` commands.

> **4.0 is not on PyPI.** pip or pipx without the release index installs 3.2.7 from PyPI, which has no `consolidate` command. Keep the index option in the install commands on this page.

Other supported install methods:

```bash
uv tool install --index https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0"
```

```bash
# Inside an activated virtual environment
python -m pip install --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0"
```

Verify the CLI is available:

```bash
spec-kitty --version
```

Expected output (abridged):

```
spec-kitty-cli version 4.0.0
```

Release 4.0.0 switches your project directory to the Mission's branch in Step 3; later releases
keep the Mission in a worktree of its own, as this tutorial describes. On 4.0.0, look for the files
in your project directory instead.

If this step gives you trouble — a platform not covered above, an
`externally-managed-environment` error, or a Git credential prompt on Linux —
the [installation guide](../how-to/installation/install-spec-kitty.md) has the full per-platform
instructions and troubleshooting.

## Step 2: Initialize a Project

Create a new project directory with the agent you plan to use, supply the Mission Type
it will run, then put it under git. Spec Kitty bundles no Mission Type: take one from
[Open Packs](https://github.com/open-kitty/open-packs). This tutorial uses `software-dev`:

```bash
git clone --branch v0.8.1 https://github.com/open-kitty/open-packs ~/open-packs
spec-kitty init my-spec-project --ai claude
cd my-spec-project
spec-kitty mission-type add ~/open-packs/packs/foundation --mission-type software-dev
git init -b main
git add -A && git commit -m "Initial commit"
```

Near the end, `init` prints `Project ready.` and a "Next Steps" box. The box names the two steps you run next:

```
2. Required: run git init here before agent, dispatch, next, and implement commands
3. Required before creating a Mission: supply a Mission Type with spec-kitty mission-type add <path> (none is defined by default)
```

`mission-type add` prints `Supplied Mission Type software-dev` and some `EDGE_EVENT_NOT_SELECTING` notices.
The notices need no action.

>[!IMPORTANT]
>**Complete the git setup before continuing.**
>
>1. `git init -b main`: `spec-kitty init` creates files and never runs
> `git init` (inside an existing repository it commits the files it wrote
> instead). Without a repository, `specify` stops with
> `SPEC_KITTY_REPO_NOT_INITIALIZED`.
>2. `git commit`: Spec Kitty needs a committed HEAD to create and commit
> its mission scaffold. Without it you get "This checkout has no commits
> yet".
>
>Already working in an existing git repository with history? Skip both.

You do not make a working branch. Creating a mission makes a branch for it, named
`kitty/mission-<slug>-<id>`, and checks it out in a worktree of its own under `.worktrees/`. Your
project directory stays on the branch it is on. That branch becomes the mission's target: the
branch its work lands on when you consolidate. Here that is `main`.

>[!TIP]
>Use `spec-kitty init . --ai claude` to initialize the current folder instead of
>creating a new one. The git requirement above applies either way. Supply more
>Mission Types later with `spec-kitty mission-type add <pack> --mission-type <id>`.

## Step 3: Create Your First Specification

Open your AI agent in this repository and run the `specify` command.

In your agent:

```text
/spec-kitty.specify Build a tiny command-line task list app with add, complete, and delete actions.
```

You'll be asked a discovery interview. Answer each question until the command completes.

The agent lists the Mission Types the project supplies (`spec-kitty mission-type list`)
and creates the mission with the one that fits, here `software-dev`, the type you
supplied in Step 2. Spec Kitty chooses no type for you.

From a terminal, `spec-kitty specify task-list --mission-type software-dev` creates the same
mission. Its argument is a short name, which becomes the first part of the directory name, not a description. The
terminal command creates the scaffold only: nobody has written the specification yet.

Expected results:

- A new worktree, `.worktrees/task-list-01M20JM4-coord` in this example. The mission's
  files are there, not in your project directory. The token after the name is the
  mission's own identifier, so yours will differ.
- One new mission directory in that worktree, under `kitty-specs/`, named `<slug>-<id>`
  (here `task-list-01M20JM4`).
- `spec.md` inside it (the mission spec)
- A new branch, `kitty/mission-task-list-01M20JM4` in this example, checked out in that
  worktree. Your project directory is still on `main`. `git branch` also shows
  `kitty/ledgers`, where Spec Kitty keeps the mission's history; leave it alone.
- One commit on that branch with the mission's metadata, a copy of the Mission Type
  definition it runs from (`mission-type/`) and the task scaffold.
  Your agent then writes the substantive specification and commits it with
  `spec-kitty spec-commit`; the initial `spec.md` scaffold alone is not ready
  for planning.

>[!NOTE]
>Run `specify` **once**. Each run creates a separate mission, so running it
>again gives you two, not an edited one. The next tutorial continues the mission
>you just created rather than making another.

## Step 4: Verify Your Work

Confirm the mission's worktree exists:

```bash
ls .worktrees
```

Example output (your identifier will differ):

```
task-list-01M20JM4-coord
```

The mission directory is inside it:

```bash
ls .worktrees/*-coord/kitty-specs
```

Example output:

```
task-list-01M20JM4
```

## Troubleshooting

- **`spec-kitty: command not found`**: Reopen your shell, run `pipx ensurepath` if you installed with `pipx`, or reinstall via `pipx` or `uv`. Then rerun `spec-kitty --version`.
- **`pip install` fails with `externally-managed-environment`**: Use `pipx install --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"`, or create and activate a virtual environment before using `python -m pip install --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0"`.
- **`kitty-specs/` is missing or does not show the mission in your project directory**: expected. Until the mission lands, its files are in its own worktree, `.worktrees/<slug>-<id>-coord`.
- **`SPEC_KITTY_REPO_NOT_INITIALIZED` from `specify`**: the project directory is not a git repository. The message says `.kittify/config.yaml` is missing and suggests `spec-kitty init`; ignore that when you have already run `init`. Run `git init -b main`, then `git add -A && git commit -m "Initial commit"`, and retry. `spec-kitty init` does not create the repository for you.
- **"This checkout has no commits yet"**: the repository exists but has no commit, so Spec Kitty cannot commit its mission scaffold. Run `git add -A && git commit -m "Initial commit"` (or `git commit --allow-empty -m "Initial commit"` if there is nothing to stage) and retry.
- **No `/spec-kitty.specify` command available**: Re-run `spec-kitty init . --ai <your-agent>` from the project root, then verify the setup with `spec-kitty verify-setup --diagnostics`.
- **`WAITING_FOR_DISCOVERY_INPUT`**: The command is paused for your answers; provide the requested details and continue.

## What's Next?

Continue with [Your First Mission](your-first-mission.md) for the complete
workflow from specification to merge. It picks up the mission you just created:
its Step 1 is only about confirming you have that mission, so **start at
[Step 2](your-first-mission.md#step-2-create-the-technical-plan) and do not run
`/spec-kitty.specify` again**.

### Related How-To Guides

- [Install and Upgrade](../how-to/installation/install-and-upgrade.md) - Additional installation options
- [Create a Specification](../how-to/missions/create-specification.md) - Deep dive into `/spec-kitty.specify`
- [Non-Interactive Init](../how-to/installation/non-interactive-init.md) - Scripted project setup

### Reference Documentation

- [CLI Commands](../../api/cli-commands.md) - Full command reference
- [Slash Commands](../../api/slash-commands.md) - AI agent slash commands
- [Supported Agents](../../api/supported-agents.md) - Slash-command agents supported by the CLI

### Learn More

- [Spec-Driven Development](../../architecture/spec-driven-development.md) - Why specs matter
- [Mission System](../../architecture/mission-system.md) - How missions shape workflows
