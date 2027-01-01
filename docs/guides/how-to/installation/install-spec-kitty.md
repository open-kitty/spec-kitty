---
title: Install Spec Kitty — macOS, Linux, and Windows Installation Guide
description: Step-by-step guide to install Spec Kitty on macOS, Linux, and Windows. Set up the CLI, initialize your project, and configure AI coding agents.
doc_status: active
kind: How-To
updated: '2026-12-31T00:00:00Z'
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
related:
- api/slash-commands
- guides/how-to/installation/install-and-upgrade
- guides/how-to/collaboration/manage-agents
- guides/how-to/installation/install-linux
- guides/how-to/installation/install-macos
- guides/how-to/installation/install-windows
- guides/how-to/installation/non-interactive-init
---
# Installation Guide

> Spec Kitty is inspired by GitHub's [Spec Kit](https://github.com/github/spec-kit). Installation commands below target the spec-kitty distribution while crediting the original project.

> **📖 Looking for the complete workflow?** The [Getting Started](../../tutorials/getting-started.md) and [Your First Mission](../../tutorials/your-first-mission.md) tutorials go from installing the CLI to a consolidated Mission.

![Install Spec Kitty — Mission Kitty as a detective with a toolbox and gears](../../../assets/images/install-spec-kitty-mission-kitty.png)

_Stylized splash — decorative only. Platform install paths and CLI steps are in the text below._

> [!TIP]
> Platform-specific notes: [Linux](install-linux.md) · [macOS](install-macos.md) · [Windows](install-windows.md)

## Prerequisites

- Linux, macOS or Windows
- AI coding agent: [Claude Code](https://www.anthropic.com/claude-code), [GitHub Copilot](https://code.visualstudio.com/), or [Gemini CLI](https://github.com/google-gemini/gemini-cli)
- [Python 3.11+](https://www.python.org/downloads/)
- [Git](https://git-scm.com/downloads)
- [pipx](https://pipx.pypa.io/stable/installation/) for the recommended CLI install path
- Optional: [uv](https://docs.astral.sh/uv/) if your team standardizes on uv-managed tools
- Java 25 or later, in two cases: for the Events services on macOS and on any other platform than Linux (x64, arm64) and Windows (x64); and on every platform for a command that needs the custody service, today `spec-kitty doctor coordination` in a repository that has Mission branches, and `setup-plan` and `spec-commit` when you set `SPEC_KITTY_CUSTODY_WRITES=1`. It is found through `JAVA_HOME` or your `PATH`.

Governing a project with a Charter service is optional and is set up separately; you install and run that service yourself.

### The Events services

Spec Kitty keeps part of each Mission's history (its planning phases, decisions and retrospective outcomes) through two small local programs, the Events write and read services. You do not install or start them: the first command that needs one downloads it from the [spec-kitty-events releases](https://github.com/open-kitty/spec-kitty-events/releases), checks it, keeps it in your user cache and starts it for that repository.

- **Commands that start them:** those that create, plan, work on, review, accept, land or report on a Mission, for example `spec-kitty agent mission create`, `spec-kitty next`, `spec-kitty accept`, `spec-kitty consolidate` and `spec-kitty agent tasks status`. `spec-kitty upgrade` can start the read service. `spec-kitty init`, `spec-kitty mission-type add`, `spec-kitty mission list` and `spec-kitty dispatch` do not.
- **Download ahead of time:** `spec-kitty service fetch --all` (just under 100 MB for each Events service on Linux x64, and about 25 MB for the custody service).
- **Without network access:** download the files your platform needs on another machine, put them in one directory and set `SPEC_KITTY_SERVICE_ASSET_DIR` to it. `spec-kitty service status --service write-service` and `--service read-service` list the file names: `linux-x64`, `linux-arm64`, `windows-x64`, or `jvm` (the `.jar`) for every other platform. Add the `jvm` file of `--service custody-service` if you use `spec-kitty doctor coordination`; without it `spec-kitty service fetch --all` fetches the others, names it and exits 1.
- **Where the history is kept.** On a branch of its own, `kitty/ledgers`, in a worktree inside your git directory. Spec Kitty commits it for you and leaves your branches and checkouts alone. It pushes that branch only when `ledger.publish_to` in `.kittify/config.yaml` names a remote. **Without that setting the history exists only in this clone: delete the clone and it is gone.** See [the ledger branch](../../../architecture/git-workflow.md#the-ledger-branch).
- **In another clone.** A new clone continues from the published `kitty/ledgers`. In a clone that already ran Spec Kitty, run `git fetch` and stop the services, and the next command takes it up. Without that branch, planning the Mission, recording its decisions and reopening it are refused with `MISSION_LEDGER_NOT_FOUND`.

## Installation

### Install Spec Kitty CLI

#### From the release index (Recommended)

> **Where Spec Kitty is published.** Spec Kitty is released on [GitHub Releases](https://github.com/open-kitty/spec-kitty/releases) and installed through the release index `https://open-kitty.github.io/spec-kitty/simple/`, not PyPI: versions after 4.0.0rc8 are not published to PyPI. Every install command passes that index (`--index` for uv, `--extra-index-url` for pip and pipx); the index also serves the Events clients the CLI depends on, which are released on GitHub only, and the CLI's other dependencies still come from PyPI. With pip and pipx, keep `--extra-index-url`: a plain `--index-url` would hide PyPI. uv is the stricter route: its `--index` takes `spec-kitty-cli` and the Events clients from the release index only. pip's `--extra-index-url` merges the release index with PyPI, so pip would install a higher version of any of them if one ever appeared on PyPI.

> **4.0 is not on PyPI.** pip or pipx without the release index installs 3.2.7 from PyPI, which has no `consolidate` command. Keep the index option in the install commands on this page. Pin the version, as the commands do. Do not add `--pre`: it also admits pre-releases of dependencies, such as an `httpx` development build without the `socks` extra Spec Kitty declares.

**Using pipx (preferred):**
```bash
pipx install --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"
```

`pipx` installs Spec Kitty as an application in an isolated virtual environment
and places the `spec-kitty` command on your PATH. This is the safest default on
modern Python installations because many Linux distributions now block direct
system-wide `pip install` commands with PEP 668
`externally-managed-environment` errors.

If this is your first `pipx` install, make sure its binary directory is on your
PATH:

```bash
pipx ensurepath
```

Then open a new shell and verify:

```bash
spec-kitty --version
```

**Using uv:**
```bash
uv tool install --index https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0"
```

**Using pip in an activated virtual environment or managed CI Python image:**
```bash
python -m pip install --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0"
```

Use `pip` when you are already inside a project-specific virtual environment,
CI image, or other Python environment you intentionally manage. Avoid direct
system-wide `pip install spec-kitty-cli` on distro-managed Python installs.

#### From GitHub (Latest Development)

Use the GitHub install path when you need the latest unreleased code from
`main`. These commands also pass the release index, which serves the Events clients the CLI depends on.

**Using pipx (preferred):**
```bash
pipx install --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" git+https://github.com/open-kitty/spec-kitty.git
```

**Using uv:**
```bash
uv tool install --index https://open-kitty.github.io/spec-kitty/simple/ spec-kitty-cli --from git+https://github.com/open-kitty/spec-kitty.git
```

**Using pip in an activated virtual environment or managed CI Python image:**
```bash
python -m pip install --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ git+https://github.com/open-kitty/spec-kitty.git
```

### Initialize a New Project

After installation, initialize a new project:

**If installed with pipx, uv, or an active virtual environment:**
```bash
spec-kitty init <PROJECT_NAME> --ai claude
```

`init` creates the directory and its files. It never runs `git init` and supplies no Mission Type, and it
ends by naming both as required next steps. Before you create a Mission:

```bash
cd <PROJECT_NAME>
git clone --branch v0.8.1 https://github.com/open-kitty/open-packs ~/open-packs
spec-kitty mission-type add ~/open-packs/packs/foundation --mission-type software-dev
git init -b main && git add -A && git commit -m "Initial commit"
```

Without `--ai`, `init` asks which agents to set up.

**One-time usage (without installing):**

**Using pipx:**
```bash
pipx run --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" --spec "spec-kitty-cli==4.0.0" spec-kitty init <PROJECT_NAME>
```

**Using uvx:**
```bash
uvx --index https://open-kitty.github.io/spec-kitty/simple/ --from "spec-kitty-cli==4.0.0" spec-kitty init <PROJECT_NAME>
```

`uvx` runs the executable named after the *distribution*, and this distribution
ships `spec-kitty`, so the short form `uvx spec-kitty-cli …` fails with `An
executable named 'spec-kitty-cli' is not provided by package 'spec-kitty-cli'`.
Keep the version pin.

### Add to an Existing Project

To add Spec Kitty to an existing repository, run `init` from that repository root:

```bash
cd /path/to/existing-project
spec-kitty init . --ai claude
```

What this does:
- Creates the `.kittify/` scaffold in the current directory
- Installs the selected agent's files. For Claude Code these are `.claude/skills/`, `.claude/CLAUDE.md` and
  `.claude/settings.json` in the project, and the `/spec-kitty.*` commands and a copy of the skills in your
  user-level Claude Code configuration (`~/.claude/`, or `$CLAUDE_CONFIG_DIR`), which every project shares. `spec-kitty agent config status` shows where each agent's
  commands are.
- Writes or updates `.gitignore`, `.gitattributes` and `.claudeignore`
- Commits the files it wrote when the folder is already a git repository (`--no-commit` skips that); it never
  runs `git init`. The generated skills are ignored by git and are not part of the commit.

**Best practices for existing projects:**
1. Commit or stash your current work before adding Spec Kitty.
2. Review `.gitignore` after init: Spec Kitty ignores only the files it generates in agent folders (the `# >>> Spec Kitty agent files` block), so team files such as `.claude/settings.json` stay committable.
3. Run `spec-kitty verify-setup` for a post-install check; it includes the skills Spec Kitty installed. `spec-kitty doctor skills --json` goes deeper for the Agent Skills agents (Codex, Vibe, Pi, Letta, Antigravity and Devin); for the other agents it checks only that their slash commands are present.
4. Supply a Mission Type; Spec Kitty bundles none. Commit what this adds:

   ```bash
   git clone --branch v0.8.1 https://github.com/open-kitty/open-packs ~/open-packs
   spec-kitty mission-type add ~/open-packs/packs/foundation --mission-type software-dev
   ```

5. Start the workflow with `/spec-kitty.specify`; mission selection happens there, not during `init`.

### Choose AI Agent

You can proactively specify your AI agent during initialization:

```bash
spec-kitty init <project_name> --ai claude
spec-kitty init <project_name> --ai gemini
spec-kitty init <project_name> --ai codex
spec-kitty init <project_name> --ai claude,codex
```

### Managing Agents After Initialization

After running `spec-kitty init`, you can add or remove agents at any time using the `spec-kitty agent config` command family.

To manage agents post-init:
- **Add agents**: `spec-kitty agent config add <agents>`
- **Remove agents**: `spec-kitty agent config remove <agents>`
- **Check status**: `spec-kitty agent config status`

See [Managing AI Agents](../collaboration/manage-agents.md) for complete documentation on agent management workflows.

### Non-Interactive Setup

For CI or scripts, use the non-interactive mode documented by `spec-kitty init --help`:

```bash
spec-kitty init <project_name> --ai claude --non-interactive
```

## Verification

After initialization, you should see the following commands available in your AI agent:
- `/spec-kitty.specify` - Create specifications
- `/spec-kitty.plan` - Generate implementation plans  
- `/spec-kitty.research` - Record discovery findings in `research.md` (research-type missions can also scaffold their research templates after planning)
- `/spec-kitty.tasks` - Break down into actionable tasks

Those four cover the start of a mission. For everything your agent can now run —
including `/spec-kitty.implement`, `/spec-kitty.review`, `/spec-kitty.accept`, and
`/spec-kitty.consolidate` — with syntax and prerequisites for each, see the
[slash command reference](../../../api/slash-commands.md).

Run `spec-kitty agent tasks status` at any time to see where each work package stands.

## Troubleshooting

### `pip install` fails with `externally-managed-environment`

On Ubuntu 24.04, Debian 12, Fedora, and other modern distributions, Python may
refuse direct system-wide `pip install spec-kitty-cli` commands because the OS
owns the system Python environment. Install the CLI with `pipx` instead:

```bash
pipx install --pip-args="--extra-index-url https://open-kitty.github.io/spec-kitty/simple/" "spec-kitty-cli==4.0.0"
pipx ensurepath
```

If you must use `pip`, create and activate a virtual environment first:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ "spec-kitty-cli==4.0.0"
```

### Git Credential Manager on Linux

If you're having issues with Git authentication on Linux, you can install Git Credential Manager:

```bash
#!/usr/bin/env bash
set -e
echo "Downloading Git Credential Manager v2.6.1..."
wget https://github.com/git-ecosystem/git-credential-manager/releases/download/v2.6.1/gcm-linux_amd64.2.6.1.deb
echo "Installing Git Credential Manager..."
sudo dpkg -i gcm-linux_amd64.2.6.1.deb
echo "Configuring Git to use GCM..."
git config --global credential.helper manager
echo "Cleaning up..."
rm gcm-linux_amd64.2.6.1.deb
```

## Command Reference

- [`spec-kitty init`](../../../api/cli-commands.md#spec-kitty-init)
- [`spec-kitty upgrade`](../../../api/cli-commands.md#spec-kitty-upgrade)
- [`spec-kitty doctor skills`](../../../api/cli-commands.md)

## See Also

- [Non-Interactive Init](non-interactive-init.md)
- [Install and Upgrade](install-and-upgrade.md)

## Background

- [Spec-Driven Development](../../../architecture/spec-driven-development.md)
- [Mission System](../../../architecture/mission-system.md)
