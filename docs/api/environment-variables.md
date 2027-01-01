---
title: Environment Variables Reference
description: Environment variable reference for Spec Kitty 3.2 runtime, CI, tracker, and test configuration.
doc_status: active
kind: Reference
updated: '2027-01-01T00:00:00Z'
related:
- api/cli-commands
- api/configuration
- adr/3.x/2026-08-16-5-operator-config-env-expansion-seam
---
# Environment Variables Reference

This page lists the user-facing environment variables that are active in the current `3.2` CLI surface.

Most of the variables below can now be set **once**, in a `.kitty.env` file, instead of
per-shell `export`. See [The `.kitty.env` file](#the-kittyenv-file) below and the
[operator config env-expansion seam ADR](../adr/3.x/2026-08-16-5-operator-config-env-expansion-seam.md)
for the mechanism.

---

## Runtime and Installation

### SPEC_KITTY_HOME

Override the runtime home directory used for shared Spec Kitty state.

**Purpose**: Change where the CLI stores shared state such as runtime files and
upgrade-managed assets. This is also the **locator** for the home-tier `.kitty.env` file
(`${SPEC_KITTY_HOME}/.kitty.env`) — see [The `.kitty.env` file](#the-kittyenv-file). Because
it locates that file, `SPEC_KITTY_HOME` itself cannot be set *inside* `.kitty.env`; a line
defining it there is dropped with a warning (locator-recursion guard).

**Example**:
```bash
export SPEC_KITTY_HOME="$HOME/.spec-kitty-dev"
spec-kitty verify-setup
```

### SPEC_KITTY_OPERATOR

The name Spec Kitty records for you, the person running the commands.

**Purpose**: Say who did something where a record is kept: who created a Mission, answered an
interview question, accepted or landed a Mission, or supplied a Mission Type. Any name will do:
your own, a role or a handle. It is not taken from git, the computer or your user account, so if
you do not set it you are recorded as `operator`.

Set it in a [`.kitty.env` file](#the-kittyenv-file) that is your own. The home file covers all
your projects. Create its folder if it is not there (`mkdir -p ~/.spec-kitty`):

```bash
# ${SPEC_KITTY_HOME}/.kitty.env (by default ~/.spec-kitty/.kitty.env)
SPEC_KITTY_OPERATOR="Robin"
```

- An option or variable that names the actor for one command, such as `accept --actor`,
  `move-task --agent` or `SPEC_KITTY_AGENT` for a landing, goes before it.
- Where Spec Kitty recognizes the agent it runs in (Claude Code, Codex), `dispatch`, the
  `mission` commands that cancel or reopen a Mission, `agent decision`, `agent tasks discontinue`
  and the commands that supply a Mission Type record that agent.
- It is what you say about yourself, not a proof of identity, and it gives no extra rights. It
  does not replace `--agent`: a review still has to name its reviewer, and a move without `--agent`
  is still recorded as made by `user`.
- A name that holds a `:` or an unprintable character is not used, and `operator` is recorded.
  `spec-kitty doctor env-file` tells you when that is so.
- A Mission's records are permanent and may be shared, so the name stays in them. Changing the
  setting changes only what is recorded from then on.

### SPEC_KITTY_PACKS_ROOT

**Retired in 4.0.0.** It overrode where the CLI resolved the built-in Charter Pack. Core 4.0.0
pins, fetches and resolves no pack, so the variable has no effect on governance or Mission
Types. Mission Type definitions are supplied explicitly (`spec-kitty mission-type add <path>`)
or come from the project's Charter provider.

### SPEC_KITTY_TEMPLATE_ROOT

Point Spec Kitty at a local checkout for bundled templates and mission assets.

**Purpose**: Useful when developing Spec Kitty itself, testing template changes from source, or running in an environment where packaged resources are unavailable.

**Example**:
```bash
export SPEC_KITTY_TEMPLATE_ROOT=/path/to/spec-kitty
spec-kitty init my-project --ai claude
```

### SPEC_KITTY_PACK_HOME

**Retired in 4.0.0.** It was the conventional variable in org-pack `local_path` examples
(`charter_packs.org.packs[].local_path` in `.kittify/config.yaml`). Core 4.0.0 loads no org
pack, so nothing expands it; org and project packs are registered and established by the
Charter service.

### SPECIFY_TEMPLATE_REPO

Override the remote template repository slug (`owner/name`).

**Purpose**: Use a custom remote template source when you explicitly want to bootstrap or repair from a different repository.

**Example**:
```bash
export SPECIFY_TEMPLATE_REPO=my-org/custom-spec-kitty
spec-kitty upgrade
```

### SPEC_KITTY_NON_INTERACTIVE

Force non-interactive mode for commands that normally prompt.

**Purpose**: Equivalent to passing `--non-interactive` / `--yes` on commands such as `spec-kitty init`.

**Example**:
```bash
export SPEC_KITTY_NON_INTERACTIVE=1
spec-kitty init my-project --ai codex --non-interactive
```

### SPEC_KITTY_WORKTREE_REMOVAL_DELAY

Adjust the delay before completed worktrees are removed.

**Purpose**: Useful when debugging merge/worktree cleanup behavior.

**Example**:
```bash
export SPEC_KITTY_WORKTREE_REMOVAL_DELAY=10
spec-kitty consolidate
```

---

### SPEC_KITTY_CUSTODY_WRITES

Record a Mission's documents through the undertaking custody service instead of with `git commit`.

**Purpose**: Opt in with exactly `1`; any other value leaves it off, which is the default. It
covers two commands: `spec-kitty spec-commit`, for any document of a Mission of any Mission Type,
and `spec-kitty agent mission setup-plan`, for `plan.md`. Spec Kitty uses the custody service you
address or the one running for the repository, and otherwise starts one that may write (Java 25 or
later). Your protected branches stay protected.

`meta.json`, `lanes.json` and the recorded `mission-type/` folder are Spec Kitty's own records, not
documents, and the service does not write them. When you give `spec-commit` one of them, or a file
outside the Mission's directory, it commits the whole batch with git and says so. The software-dev
specify step does this: it commits `spec.md` together with `meta.json`. `tasks.md` and the work package
files are still committed with git too, by `finalize-tasks`.

For a batch of documents nothing falls back to git. If the service refuses, the command fails, says
why, and the branch and your files stay as they were. One `spec-commit` can write to two branches when
the Mission has a separate coordination branch. Each is recorded or refused on its own, and the output
lists both. The service cannot write to such a coordination branch yet, because the Mission's
`meta.json` is not on it. If the service dies before it answers, the command
reports `CUSTODY_OUTCOME_UNKNOWN` and says what the branch shows and what to do before you commit.

It also refuses what the service would not record as git does: in a repository that signs commits or
has its own `pre-commit`, `prepare-commit-msg` or `commit-msg` hook, a file that git converts, that is
executable or that is not UTF-8 text (an image or a PDF), files of two Missions in one batch, a commit
message of more than one line or 200 characters, and a Mission that may write to a protected branch by exception. Other hooks, such as
`post-commit` and `reference-transaction`, do not run and are not refused. The committer is the
author, whatever `GIT_COMMITTER_*` says. On Windows the service cannot write to a branch that is checked out, so every use is
refused there.

A service that already runs without writing is not restarted for you. Stop it with
`spec-kitty service stop --service custody-service` and run the command again. Any command that
starts the service while this is set starts one that may write, and unsetting it does not change a
service that runs.

**While the service runs, do not remove `index.lock` or a branch's `.lock` file**: at the wrong
moment that can cost the branch's ref file or the whole index
([#8848](https://github.com/open-kitty/spec-kitty/issues/8848)). Stop the service first. The commits
themselves stay in the reflog. Tested on Linux only.

**Example**:
```bash
export SPEC_KITTY_CUSTODY_WRITES=1
spec-kitty spec-commit kitty-specs/my-mission/findings.md --mission my-mission -m "Record the findings"
```

---

## Review Gate

### SPEC_KITTY_SKIP_PRE_REVIEW_GATE

Skip the pre-review regression gate that `agent tasks move-task --to
for_review` runs synchronously (#3980) — the gate's own process-wide opt-out;
it no longer reads the sync-disable vocabulary. The per-invocation form is
`--skip-pre-review-gate`.

```bash
export SPEC_KITTY_SKIP_PRE_REVIEW_GATE=1
```

---

## Release Channel

### SPEC_KITTY_PRERELEASE

Opt in to the pre-release (rc) consumer channel.

**Purpose**: Default-off. Unset (the default), every "latest version" surface —
`spec-kitty upgrade --agent-check`, the throttled startup nag — reports the newest
**stable** release only, even when a newer release candidate exists on the configured
index. Set to a truthy value and the newest PEP 440 pre-release is surfaced instead, with
the proposed upgrade command a **pinned** `spec-kitty-cli==<rc>` install — never a floating
`--pre` flag. See [ADR: default-off rc release channel](../adr/3.x/2026-08-16-4-rc-release-channel.md).

**Example**:
```bash
export SPEC_KITTY_PRERELEASE=1
spec-kitty upgrade --agent-check
```

Or, once, in `.kitty.env` — no per-shell export needed:
```bash
# .kittify/.kitty.env or ${SPEC_KITTY_HOME}/.kitty.env
SPEC_KITTY_PRERELEASE=1
```

**Check the active channel**:
```bash
spec-kitty doctor channel
```

**See also**: [ADR: default-off rc release channel](../adr/3.x/2026-08-16-4-rc-release-channel.md).

---

## The `.kitty.env` file

Most `SPEC_KITTY_*` variables above can be set **once** in `.kitty.env` instead of a
per-shell `export`. This is not a new mechanism per variable — it is a single, generic
loader that seeds `os.environ` when the `spec-kitty` command starts, before any command runs,
so every existing reader sees the value with no code change. Importing the `specify_cli`
package from your own Python code does not read the file; call
`specify_cli.bootstrap.load_operator_env_file()` if you want it.

The exception is `TYPER_USE_RICH`: `typer` reads it while it is imported, before the file is
loaded, so a value in `.kitty.env` has no effect. Set it in the shell environment.

**Two tiers**, later overriding earlier:

| Tier | Location | Scope |
|---|---|---|
| Home | `${SPEC_KITTY_HOME}/.kitty.env` | Machine-wide default (all projects) |
| Repo | `<repo>/.kittify/.kitty.env` | This repository only — overrides the home tier |

Precedence is **real shell env > per-repo tier > home tier**: an already-exported shell
variable always wins over anything in either file. `.kittify/config.yaml` can
hold a single pointer, `env_file:`, for a home file that is somewhere else; there is no separate `CONFIG_HOME`-style variable.

**Format** is plain `KEY=VALUE`, one per line; `#` comments and blank lines are ignored; an
optional leading `export ` is stripped so the file stays shell-sourceable; one layer of
surrounding quotes is stripped from the value:

```bash
# .kittify/.kitty.env
SPEC_KITTY_NO_NAG=1
```

**Fail policy**: an absent file is normal (the default state for almost every project) and
is silently skipped; a *present but unreadable* file fails loud, naming the path — because it
gates authentication. A malformed line is skipped with a debug log, never aborts startup.
`SPEC_KITTY_HOME` — the variable that *locates* the home-tier file — cannot be set from
inside the file it locates; a line defining it there is dropped with a warning.

**The repo tier is checkout-controlled — treat it like a shell export from that repo, not
like a scoped secret.** A committed `<repo>/.kittify/.kitty.env` is read and seeded into
`os.environ` for anyone who clones the repo and runs `spec-kitty` inside it, on the same
trust footing as a variable they exported themselves. Check `.kittify/.kitty.env` in a
freshly cloned, unreviewed repository before running `spec-kitty` there (`spec-kitty doctor
env-file` shows what each tier supplies). Tracked as #289.

**Keeping it out of the repository**: `spec-kitty init` and `spec-kitty upgrade` add
`.kittify/.kitty.env` to `.gitignore`, so several people can work in one repository with their
own settings. You write the file yourself: no command creates it, and none adds the `env_file`
pointer, which is only needed when the home file is somewhere else than in the table above. If
`.kittify/.kitty.env` was committed before, the ignore rule does not remove it: run
`git rm --cached .kittify/.kitty.env`. If your project already had a `.claudeignore`, add the line
`.kittify/.kitty.env` to it yourself; `spec-kitty doctor env-file` reports it until you do.

**Linked worktrees**: git does not copy an ignored file to a linked worktree, and Spec Kitty
reads the repo tier of the checkout you run it in. Put a setting that must hold in every
worktree, such as `SPEC_KITTY_OPERATOR`, in the home file.

**Check health**:
```bash
spec-kitty doctor env-file
```
Reports presence, resolved tier, and ignore-rule coverage per file; a governed var's value
is only ever printed when it is on the fail-closed printable-var allowlist — everything else
shows presence and tier only.

**See also**: [ADR: operator config env-expansion seam](../adr/3.x/2026-08-16-5-operator-config-env-expansion-seam.md),
[Configuration Reference § env_file Pointer](configuration.md#env_file-pointer).

---

## Output and UX

### SPEC_KITTY_NO_NAG

Disable CLI upgrade check notices.

**Purpose**: Suppress human upgrade notices for the current shell. This also
keeps JSON, quiet, help, version, CI, and non-TTY output clean.

**Example**:
```bash
export SPEC_KITTY_NO_NAG=1
spec-kitty next --agent claude --mission my-mission --json
```

### SPEC_KITTY_NAG_THROTTLE_SECONDS

Override the minimum interval between upgrade checks.

**Purpose**: Tune local upgrade-check cadence. Values outside the supported
range fall back to the default silently.

**Example**:
```bash
export SPEC_KITTY_NAG_THROTTLE_SECONDS=86400
spec-kitty upgrade --cli
```

### SPEC_KITTY_UPGRADE_DISABLED

Disable the launch-readiness upgrade UX.

**Purpose**: Hard kill switch for the interactive readiness prompt and
auto-upgrade path. It is evaluated per invocation and is not persisted.

**Example**:
```bash
export SPEC_KITTY_UPGRADE_DISABLED=1
spec-kitty upgrade --cli
```

### SPEC_KITTY_UPGRADE_AUTO

Attempt safe auto-upgrade without prompting when an upgrade is available.

**Purpose**: Per-invocation override equivalent to choosing "Always keep me up
to date". Auto-upgrade still only runs for known-safe install methods such as
`pipx`, `uv tool`, Homebrew, and pip installs. Unknown or source installs print
manual guidance instead of mutating anything.

**Example**:
```bash
export SPEC_KITTY_UPGRADE_AUTO=1
spec-kitty upgrade --cli
```

### SPEC_KITTY_UPGRADE_NEVER_ASK

Suppress the launch-readiness upgrade prompt.

**Purpose**: Per-invocation override equivalent to choosing "Never ask again".
It does not rewrite the persisted cache unless the user chooses that option at
the interactive prompt.

**Example**:
```bash
export SPEC_KITTY_UPGRADE_NEVER_ASK=1
spec-kitty upgrade --cli
```

### SPEC_KITTY_SIMPLE_HELP

Request a simpler help presentation.

**Purpose**: Reduce the formatted help surface for terminals or wrappers that prefer plainer output.

**Example**:
```bash
export SPEC_KITTY_SIMPLE_HELP=1
spec-kitty --help
```

### SPEC_KITTY_NO_BANNER

Suppress the startup banner.

**Purpose**: Useful for scripts, screenshots, or wrappers that want less decorative output.

**Example**:
```bash
export SPEC_KITTY_NO_BANNER=1
spec-kitty init my-project --ai claude
```

---

## Status Fan-out

### SPEC_KITTY_STATUS_FANOUT_TIMEOUT

Seconds each status fan-out handler may run before the CLI stops
waiting for it (#6607). Handlers are registered by a transport owner through
`register_status_fanout_handler`; open-core
registers none, so the variable only matters once one is registered.

- **Default**: `10` seconds.
- **Zero or negative**: the handler runs inline, with no bound.
- **Non-finite or unparseable** (`nan`, `inf`, text): falls back to the default.

**Renamed in 4.0.0rc8 (#6607)**: this replaces `SPEC_KITTY_SAAS_FANOUT_TIMEOUT`. The
old name is ignored and there is no alias.

```bash
SPEC_KITTY_STATUS_FANOUT_TIMEOUT=30 spec-kitty agent tasks status
```

---

## Selector / Compatibility Toggles

### SPECIFY_REPO_ROOT

Override repository-root discovery for certain internal path-resolution flows.

**Purpose**: Primarily useful for advanced development or unusual wrapper setups.

**Example**:
```bash
export SPECIFY_REPO_ROOT=/path/to/repo
spec-kitty verify-setup
```

### SPEC_KITTY_SUPPRESS_FEATURE_DEPRECATION

This variable is now inert. The `--feature` alias has been hard-removed from all
user-facing commands as of this release. No deprecation warnings are emitted;
this variable has no effect. Operators who have this set in their environment may
safely unset it.

**Previously**: Suppressed warnings for the deprecated `--feature` alias.

### SPEC_KITTY_SUPPRESS_MISSION_TYPE_DEPRECATION

Suppress warnings for the deprecated mission-type alias surfaces.

**Purpose**: Only for transitional automation or compatibility harnesses.

---

## External Tool Convention

### CODEX_HOME (legacy only)

Legacy Codex prompt-home override.

This is a **Codex CLI convention**, not a Spec Kitty variable. Current Spec
Kitty Codex support uses project-local agent skills under
`.agents/skills/spec-kitty-<command>/SKILL.md`; do not set `CODEX_HOME` for
current Spec Kitty command-skill installs.

**Legacy-only example**:
```bash
export CODEX_HOME="/path/to/legacy/codex-home"
```

---

## Test-Only Variables

The codebase also contains test and harness overrides such as `SPEC_KITTY_TEST_MODE`, `SPEC_KITTY_CLI_VERSION`, and `SPEC_KITTY_AUTORETRY`. Those are intentionally omitted from day-to-day operator guidance because they exist for tests, CI fixtures, or internal retry harnesses rather than normal end-user workflows.

---

## Summary Table

| Variable | Purpose | Example Value |
|----------|---------|---------------|
| `SPEC_KITTY_HOME` | Override shared runtime home; locates the home-tier `.kitty.env` | `$HOME/.spec-kitty-dev` |
| `SPEC_KITTY_OPERATOR` | Your name in the records Spec Kitty keeps (default `operator`) | `Robin` |
| `SPEC_KITTY_PACKS_ROOT` | Override built-in pack root resolution (never seeded by the `.kitty.env` scaffold) | `/opt/spec-kitty-packs` |
| `SPEC_KITTY_TEMPLATE_ROOT` | Use a local template checkout | `/path/to/spec-kitty` |
| `SPECIFY_TEMPLATE_REPO` | Use a custom remote template repo | `org/templates` |
| `SPEC_KITTY_NON_INTERACTIVE` | Disable prompts | `1` |
| `SPEC_KITTY_WORKTREE_REMOVAL_DELAY` | Delay worktree cleanup | `10` |
| `SPEC_KITTY_CUSTODY_WRITES` | Record a Mission's documents through the custody service | `1` to opt in |
| `SPEC_KITTY_SKIP_PRE_REVIEW_GATE` | Skip the pre-review regression gate | `1` |
| `SPEC_KITTY_PRERELEASE` | Opt in to the pre-release (rc) consumer channel | `1` |
| `SPEC_KITTY_NO_NAG` | Disable upgrade notices | `1` |
| `SPEC_KITTY_NAG_THROTTLE_SECONDS` | Override upgrade-check cadence | `86400` |
| `SPEC_KITTY_UPGRADE_DISABLED` | Disable upgrade readiness UX | `1` |
| `SPEC_KITTY_UPGRADE_AUTO` | Enable safe auto-upgrade override | `1` |
| `SPEC_KITTY_UPGRADE_NEVER_ASK` | Suppress upgrade prompt override | `1` |
| `SPEC_KITTY_STATUS_FANOUT_TIMEOUT` | Per-handler bound for the status fan-out seam (seconds; default 10; `<= 0` runs inline) | `30` |
| `SPEC_KITTY_SIMPLE_HELP` | Use simpler help output | `1` |
| `SPEC_KITTY_NO_BANNER` | Suppress startup banner | `1` |
| `SPECIFY_REPO_ROOT` | Override repo-root discovery | `/path/to/repo` |
| `SPEC_KITTY_SUPPRESS_FEATURE_DEPRECATION` | **Inert** — `--feature` alias removed; no warnings emitted | N/A |
| `SPEC_KITTY_SUPPRESS_MISSION_TYPE_DEPRECATION` | Silence deprecated mission-type warnings | `1` |
| `CODEX_HOME` | Legacy Codex CLI prompt-home override | Legacy only; current Codex skills live under `.agents/skills/` |

---

## See Also

- [Configuration](configuration.md) — Configuration file reference, including the `env_file` pointer
- [CLI Commands](cli-commands.md) — Command line reference
- [Non-Interactive Init](../guides/how-to/installation/non-interactive-init.md) — Common automation patterns
- [ADR: operator config env-expansion seam](../adr/3.x/2026-08-16-5-operator-config-env-expansion-seam.md) — the `.kitty.env` / provenance-token mechanism
- [ADR: default-off rc release channel](../adr/3.x/2026-08-16-4-rc-release-channel.md) — `SPEC_KITTY_PRERELEASE`

## Getting Started

- [Claude Code Workflow](../guides/tutorials/claude-code-workflow.md)

## Practical Usage

- [Non-Interactive Init](../guides/how-to/installation/non-interactive-init.md)
- [Install Spec Kitty](../guides/how-to/installation/install-spec-kitty.md)
