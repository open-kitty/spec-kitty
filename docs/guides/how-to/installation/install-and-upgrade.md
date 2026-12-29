---
title: How to Install and Upgrade Spec Kitty
description: 'How to install and upgrade spec kitty with Spec Kitty 3.2: Spec Kitty has two distinct upgrade concepts:.'
doc_status: active
kind: How-To
updated: '2026-12-24T00:00:00Z'
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
related:
- guides/how-to/installation/non-interactive-init
- adr/3.x/2026-08-16-4-rc-release-channel
---
# How to Install and Upgrade Spec Kitty

> **Formal requirements**: [`kitty-specs/cli-upgrade-nag-lazy-project-migrations-01KQ6YDN/spec.md`](https://github.com/open-kitty/spec-kitty/blob/main/kitty-specs/cli-upgrade-nag-lazy-project-migrations-01KQ6YDN/spec.md)

---

## Two upgrades, not one

Spec Kitty has two distinct upgrade concepts:

- **Upgrading the CLI** — installing a newer `spec-kitty` binary (pipx, pip, Homebrew, etc.).
- **Migrating a project** — updating `.kittify/` schema inside one specific project to match the installed CLI.

Spec Kitty never silently upgrades itself and never touches projects you are not currently inside.

---

## Install the CLI

> **Installing 4.0.0rc9.** The commands on this page install it. Why uv needs a pin and `--index-strategy unsafe-best-match`, and pipx `--backend pip`, for RC9: see the [RC9 route](install-spec-kitty.md#install-the-rc9-release).

For new installations, prefer `pipx`:

```bash
pipx install --backend pip --pip-args="--pre --extra-index-url https://open-kitty.github.io/spec-kitty/simple/" spec-kitty-cli
pipx ensurepath
spec-kitty --version
```

`pipx` keeps the CLI in its own virtual environment while exposing the
`spec-kitty` command on your PATH. This avoids the PEP 668
`externally-managed-environment` failure that direct `pip install` commands can
hit on Ubuntu 24.04, Debian 12, Fedora, and other distro-managed Python
installations.

Other supported install methods:

```bash
uv tool install --prerelease=if-necessary-or-explicit --index https://open-kitty.github.io/spec-kitty/simple/ --index-strategy unsafe-best-match "spec-kitty-cli==4.0.0rc9"
```

```bash
# Inside an activated virtual environment or managed CI Python image
python -m pip install --pre --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ spec-kitty-cli
```

Use `pip` when you are intentionally managing the Python environment yourself.
Do not use `--break-system-packages` as a normal Spec Kitty install path.

---

## Upgrade the CLI

> **Installing 4.0.0rc9?** The uv and pipx commands on this page do not install or upgrade to it today. Use the [verified RC9 route](install-spec-kitty.md#install-the-rc9-release).

Run from anywhere:

```bash
spec-kitty upgrade --cli
```

Spec Kitty detects your install method and prints the right command:

| Install method | Upgrade command |
|---|---|
| pipx (preferred) | `pipx upgrade --pip-args="--pre --extra-index-url https://open-kitty.github.io/spec-kitty/simple/" spec-kitty-cli` |
| pip (user) | `pip install --upgrade --user --pre --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ spec-kitty-cli` |
| pip (venv/system) | `pip install --upgrade --pre --extra-index-url https://open-kitty.github.io/spec-kitty/simple/ spec-kitty-cli` |
| Homebrew | `brew upgrade spec-kitty` |
| System package | use your package manager |

If the install method cannot be detected, Spec Kitty prints manual instructions instead
of a runnable command — rerun `spec-kitty upgrade --cli` after you upgrade to confirm
detection works.

---

## Bring the current project to this release

Run from the repository root checkout, on your primary branch:

```bash
spec-kitty upgrade           # asks nothing
spec-kitty upgrade --project # same thing, explicit (an error outside a project)
```

**Preview first**:

```bash
spec-kitty upgrade --dry-run
# A real run would make these changes:
#   • Would update .gitattributes for Spec Kitty generated artifacts
#   • Would record Spec Kitty 4.0.0 in .kittify/metadata.yaml (was 3.2.7).
# Dry run: nothing was written and nothing was committed.
```

`--yes` and `--force` are accepted so that existing scripts keep working; the command asks no question.

The command runs the step `spec-kitty init` runs in an existing project and then commits the files it changed.
It keeps no record of having run: a second run finds nothing to change. See
[Upgrade an existing Spec Kitty project](upgrade-project.md).

---

## Opt in to the rc (pre-release) channel

By default the CLI only ever advises you toward the latest **stable** release, even when a
newer release candidate (`rcN`) exists on the configured index. Early adopters and internal
team members who want to catfood rc builds can opt in with `SPEC_KITTY_PRERELEASE`:

```bash
export SPEC_KITTY_PRERELEASE=1
spec-kitty upgrade --agent-check
```

Or, once, with no per-shell export — write it into `.kitty.env`:

```bash
# .kittify/.kitty.env (per-repo) or ${SPEC_KITTY_HOME}/.kitty.env (machine-wide)
SPEC_KITTY_PRERELEASE=1
```

With the channel on, the newest pre-release is surfaced and the proposed upgrade command is a
**pinned** install (`pip install spec-kitty-cli==4.0.0rc8`, for example) — never a floating
`--pre` flag, so you always know exactly which candidate you are about to install. Check which
channel is active at any time:

```bash
spec-kitty doctor channel
```

Stable-channel users (the default, and the overwhelming majority) never see an rc advisory —
this is a structural guarantee, not a UX nicety. See [ADR: default-off rc release
channel](../../../adr/3.x/2026-08-16-4-rc-release-channel.md) for the design rationale, and
[Environment Variables Reference § The `.kitty.env`
file](../../../api/environment-variables.md#the-kittyenv-file) for the general
per-repo/machine-wide config mechanism this preference uses.

---

## The throttled nag

When a newer CLI version is available, Spec Kitty prints one line before normal output:

```
Spec Kitty 3.2.1 is available; you have 3.2.0.
Upgrade with: pipx upgrade spec-kitty-cli
```

Throttled to **once per 24 hours** by default. Configure:

```bash
SPEC_KITTY_NAG_THROTTLE_SECONDS=3600 spec-kitty upgrade --cli   # 1-hour window
```

Or in `~/.config/spec-kitty/upgrade.yaml`:

```yaml
nag:
  throttle_seconds: 3600
```

Disable entirely:

```bash
spec-kitty upgrade --cli --no-nag              # this invocation only
SPEC_KITTY_NO_NAG=1 spec-kitty upgrade --cli   # this shell session
```

---

## The lazy gate

When a project's schema is incompatible with the installed CLI, unsafe commands are
blocked.

**Project needs migration — exit code 4**:

```bash
cd /path/to/oldproj
spec-kitty next --agent claude
# This project must be brought to this Spec Kitty release before this command can run.
# Run: spec-kitty upgrade
# Preview first: spec-kitty upgrade --dry-run
echo $?   # 4
```

Remediate: run `spec-kitty upgrade`, then retry.

**Project too new for installed CLI — exit code 5**:

```bash
cd /path/to/futureproj
spec-kitty implement WP01
# This project uses Spec Kitty project schema 7, but this CLI supports up to schema 6.
# Upgrade the CLI: pipx upgrade spec-kitty-cli
echo $?   # 5
```

Remediate: upgrade the CLI. `--yes` and `--force` do **not** bypass this block.

**Commands that always work** regardless of schema:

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

---

## Behavior in CI

When `CI=1` is set (or stdout is not a TTY):

- The nag is **suppressed** and no release-index fetch is made.
- The **project compatibility gate still runs** — incompatible projects exit with
  code 4 or 5 as normal.

```bash
CI=1 spec-kitty next --agent claude
# no nag; still exits 4 if project needs migration
```

---

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Success / safe pass-through |
| `2` | Usage error (e.g. `--cli` and `--project` combined) |
| `4` | Project must be upgraded — run `spec-kitty upgrade` |
| `5` | Project too new for this CLI — upgrade the CLI |
| `6` | Project metadata corrupt or unreadable |

---

## JSON output for tooling

Inside a project, `spec-kitty upgrade --json` (with or without `--dry-run`) prints one result object:

```bash
spec-kitty upgrade --dry-run --json | jq '{version_before, version_after, changed: (.changed | length)}'
# {"version_before": "3.2.7", "version_after": "4.0.0", "changed": 6}

spec-kitty upgrade --json | jq -r '.commit'
# 19257eb69bb7c2d5b88b5948a7adc0eb2419fb4f   (null when nothing was committed)
```

A refusal uses the same object: `success` is `false`, and `error_code` and `errors` say why. A project below
the 3.2.7 upgrade floor, for example:

```bash
spec-kitty upgrade --json | jq '{success, error_code}'
# {"success": false, "error_code": "UPGRADE_FLOOR_REFUSED"}
```

The process exits 1 for it, 5 for a project too new for the CLI and 6 for unreadable metadata, with or
without `--dry-run`. See [the upgrade floor](../../../migrations/upgrade-floor.md) for the route through 3.2.7,
and [Upgrade an existing Spec Kitty project](upgrade-project.md#json-output) for every key.

CLI guidance has its own contract: `spec-kitty upgrade --cli --json` prints the compatibility planner's
document and touches no project.

```bash
spec-kitty upgrade --cli --json | jq -r '.upgrade_hint.command'
# pipx upgrade spec-kitty-cli
```

Schema of that document (stable across patch releases; `schema_version` 2):
[`src/specify_cli/compat/compat-planner.json`](https://github.com/open-kitty/spec-kitty/blob/main/src/specify_cli/compat/compat-planner.json).
Its `pending_migrations` array is always empty.

---

## Troubleshooting

**I get the nag every time.**
The cache lives at `upgrade-nag.json` in the per-user cache directory: `~/.cache/spec-kitty`
on Linux, `~/Library/Caches/spec-kitty` on macOS, `%LOCALAPPDATA%\spec-kitty\Cache` on
Windows (one authority since #6488). If it is being cleared between runs, set
`SPEC_KITTY_NAG_THROTTLE_SECONDS=86400` explicitly or check for a process that deletes the
cache directory.

**The CLI won't upgrade with the printed command.**
Your install method may have changed. Rerun `spec-kitty upgrade --cli` to get a fresh
detection result.

**I'm told my project is corrupt (exit 6).**
`.kittify/metadata.yaml` cannot be read: it is not valid YAML, it is not UTF-8 text, it is
larger than 256 KiB, or the document or its `spec_kitty` value is not a mapping. Commands that change the project are
refused, and so is `spec-kitty upgrade` (the real run and `--dry-run`), and nothing is
written. Read-only reports, such as `spec-kitty agent tasks status`, `spec-kitty doctor`
and `spec-kitty migrate ledger`, still run. Reports that need a readable project are still
refused: `charter status`, `agent config list`, `agent config status`, `verify-setup` and `service status`. Restore the file from the project's history:
`git log -- .kittify/metadata.yaml` shows its earlier versions.

A missing file is not exit 6 (`spec-kitty upgrade` refuses it with `UPGRADE_FLOOR_REFUSED`, exit 1,
because the project records no version), and neither is a `spec_kitty.schema_version` that is not a
whole number of 0 or more (`-5`, `abc`, `true`). For such a value, commands that change the
project exit 4, and `spec-kitty upgrade` replaces it and says so.

**I'm in CI with no nag but commands still block.**
Expected — the nag is suppressed in CI but the compatibility gate is not. Add
`spec-kitty upgrade --yes` to your CI setup step.

---

## See also

- [CLI Commands](../../../api/cli-commands.md)
- [Environment Variables](../../../api/environment-variables.md)
- [Getting Started Tutorial](../../tutorials/getting-started.md)
- [Non-Interactive Init](non-interactive-init.md)
- [Fork packaging hooks](fork-packaging-hooks.md) — renamed / private-index distributors
- [ADR: default-off rc release channel](../../../adr/3.x/2026-08-16-4-rc-release-channel.md)
