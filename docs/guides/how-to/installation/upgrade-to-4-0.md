---
title: Upgrade a project to Spec Kitty 4.0
description: Supply the Mission Types a project runs, upgrade a project that has unfinished Missions, and re-author governance and template overrides that Spec Kitty 4.0 no longer reads.
doc_status: active
kind: How-To
updated: '2026-12-24T00:00:00Z'
related:
- guides/how-to/installation/upgrade-project
- guides/how-to/installation/install-and-upgrade
- guides/how-to/governance/connect-to-a-charter-service
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
---
# Upgrade a project to Spec Kitty 4.0

Spec Kitty 4.0 runs Missions and consumes governance. It no longer authors, resolves or stores governance
itself, and it no longer bundles Mission Types. This guide covers the four things that change for an
existing project:

1. [Supply the Mission Types the project runs](#1-supply-the-mission-types-the-project-runs).
2. [Upgrade a project that has unfinished Missions](#2-upgrade-a-project-that-has-unfinished-missions).
3. [Re-author governance and template overrides](#3-re-author-governance-and-template-overrides).
4. [Check material that earlier releases may have damaged](#4-check-material-that-earlier-releases-may-have-damaged).

The full list of removed commands and ended capabilities is in the release notes
([changelog](../../../changelog/CHANGELOG.md)).

Three words are used precisely here:

- **Charter** (capitalized) is the governance service, `spec-kitty-charter`, which holds and establishes a
  project's governance.
- **`.kittify/charter/`** is a directory in your project. Spec Kitty 4.0 reads only one file there:
  `charter-service.json`, the pointer that connects the project to Charter.
- **`spec-kitty charter`** is a command group. In 4.0 it has one command, `spec-kitty charter context`.

---

## What changes in 4.0

- **A Mission runs only from the Mission Type definition recorded in it.** `agent mission create` copies the
  definition into `kitty-specs/<mission>/mission-type/`, and every later step reads that copy. Editing or
  deleting the supplied definition afterwards does not change a Mission already created. Editing the recorded
  copy does not change it either: the copy carries its `sha256`, and a step that would run from a copy that no
  longer matches refuses with `MISSION_DEFINITION_ALTERED` until the recorded files are restored.
- **Spec Kitty bundles no Mission Type.** A definition comes from the project (you supply it) or, in a project
  connected to Charter, from Charter. Spec Kitty fetches nothing.
- **Governance comes only from Charter.** A project whose `.kittify/charter/charter-service.json` names a
  Charter activation is governed through Charter: see
  [How to connect a project to a Charter service](../governance/connect-to-a-charter-service.md).
  A project without that file is ungoverned, which is an ordinary, supported arrangement: Missions run, and
  `spec-kitty charter context` says that no provider is established.
- **This release reads Charter `v0.2.0`** (contract `0.2.0`; the governed journey is not yet qualified, see #8410), with
  the client `openkitty-charter-client` 0.2.0 that the `charter` extra installs (no release on the release index has that
  extra yet; install by the pre-release route in the
  [connect guide](../governance/connect-to-a-charter-service.md#1-install-spec-kitty-with-the-charter-client)). It reads
  every final `0.2.x` release of the contract; a release candidate, and `0.3` or later, is refused with
  `CHARTER_CONTRACT_MISMATCH`. A project running a release candidate upgrades it to `v0.2.0`. Charter refuses a stored pack
  whose `pack.yaml` predates `schema_version` `"2.0"` (`pack_unreadable`), which includes every pack of Open Packs v0.3.0:
  register its packs again from Open Packs v0.4.0 or later.
- **Files the earlier governance machinery wrote are no longer read.** They stay on disk unchanged.
- **Two diagnostics lost options and keys.** `spec-kitty verify-setup` no longer has `--check-files`, and its
  output no longer has the `file_integrity` key; the `spec-kitty agent status doctor` JSON no longer has `global_runtime`.

---

## 1. Supply the Mission Types the project runs

Mission Type definitions are published in Open Packs
([open-kitty/open-packs](https://github.com/open-kitty/open-packs)), for example:

| Mission Type | Location in Open Packs |
|---|---|
| `software-dev`, `research`, `plan` | `packs/foundation/missions/<id>/` |
| `documentation` | `packs/writing/missions/documentation/` |
| `qa` | `packs/qa/missions/qa/` |

Get a copy at a revision you choose (a clone or a downloaded archive). Spec Kitty does not download it for you.

### In a new project

Name each definition when you initialize the project. `--mission-type` takes a mission-type directory, or a
`.tar.gz` or `.zip` archive of mission-type directories, and can be repeated:

```bash
spec-kitty init my-project --ai claude \
  --mission-type ~/open-packs/packs/foundation/missions/software-dev
```

### In an existing project

```bash
spec-kitty mission-type add ~/open-packs/packs/foundation/missions/software-dev
spec-kitty mission-type list
```

Both commands validate every definition before anything is placed, and copy it to
`.kittify/mission-types/<id>/`. The project's copy is what `agent mission create` records.

### A Mission Type whose lifecycle lives in its pack

A definition may reference a work-package lifecycle (`work_package_lifecycle`). Its lifecycle and guards are
files of the pack, beside `missions/`: `lifecycles/<id>.lifecycle.yaml` and `guards/<id>.guard.yaml`. Open Packs
foundation 4.1.0's `software-dev` is one. Name the pack root and the type, and the copy placed in the project
carries the lifecycle and guards the type references:

```bash
spec-kitty mission-type add ~/open-packs/packs/foundation --mission-type software-dev
```

The type's directory supplied on its own is refused with `LIFECYCLE_REFERENCE_UNRESOLVED`, unless it carries
its own `lifecycles/` and `guards/`. `spec-kitty init --mission-type` takes only a directory or an archive: for
such a type, initialize without it and run the command above.

### When supplying refuses

Nothing is copied when supplying refuses.

| Code | What happened |
|---|---|
| `MISSION_DEFINITION_DUPLICATE` | A definition with that id is already supplied. It is left as it is. |
| `MISSION_DEFINITION_ID_MISMATCH` | The definition's id does not match its directory name. |
| `MISSION_DEFINITION_SUPPLY_UNSAFE` | The archive or directory holds an absolute path, a `..` path, a link, a device or a pipe, or a link that leaves the supplied directory. |
| `MISSION_DEFINITION_UNSUPPORTED_FIELD` | The definition, its lifecycle or one of its guards declares a field Spec Kitty does not execute, for example a retired `requires_inputs`. The message names the field. |
| `LIFECYCLE_NOT_RECORDABLE` | The lifecycle has a state or an initial state Spec Kitty cannot hold yet (see the limitations below). The message names it. |
| `LIFECYCLE_REFERENCE_UNRESOLVED` | A lifecycle or guard the definition references has no file in it, or one id is named from two packs. |
| `WORK_PACKAGE_LIFECYCLE_MISSING` | A step declares `work_package_moves` or `completes_when` and the definition declares no `work_package_lifecycle`. The message names the steps. |
| `LIFECYCLE_INITIAL_NOT_A_STATE`, `LIFECYCLE_STATE_UNKNOWN`, `LIFECYCLE_EDGE_UNKNOWN`, `LIFECYCLE_EDGE_AMBIGUOUS`, `LIFECYCLE_TERMINAL_HAS_EXIT` | The lifecycle, or a step's moves or completion condition, contradicts itself: an initial state, state or edge that is not declared, two transitions on one edge, or a transition out of a terminal state. The message names the state or edge. |
| `GUARD_BUILTIN_UNKNOWN` | A guard is implemented by a `builtin:` Spec Kitty does not have. |
| `GUARD_ASSET_MISSING` | A guard names an `asset:` the pack does not carry. |
| `GUARD_ASSET_MALFORMED` | A guard's `asset:` cannot be run as declared. |
| `GUARD_NOT_APPLICABLE_TO_STEP` | A step transition names a guard other than `transition-context-complete` or `review-ref`. |
| `GUARD_CONFIG_INVALID` | A guard entry's `config` does not match its guard's `config_schema`, or that schema is not one Spec Kitty can check. |

Creating a Mission of a type the project has not supplied refuses with `MISSION_DEFINITION_NOT_FOUND`, and the
message names the supply command.

### Limitations of supplied Mission Types

- **Work-package lifecycles are limited to nine states** (#8538). A definition's lifecycle may
  use only the states Spec Kitty holds (`planned`, `claimed`, `in_progress`, `for_review`,
  `in_review`, `approved`, `done`, `blocked`, `canceled`), and must start in `planned`. It may declare any
  moves between them. Anything else is refused with `LIFECYCLE_NOT_RECORDABLE`,
  so a lifecycle such as a research inquiry's (`proposed`, `investigating`, `challenged`, ...) cannot be run yet.
  A guard implemented by an `asset:` runs only with an execution grant (`--trust-assets` at supply, or
  `mission-type grant <pack> --revision <rev>`); without one, a move it guards is refused with `GUARD_UNAUTHORISED`.
  The grant is a file in the repository, so anyone who checks it out has it too. Spec Kitty prints a warning before
  each run, naming the pack, the script and that file.
- **Open Packs foundation 4.1.0's `software-dev` needs Spec Kitty 4.0.0rc10 or later.** It references the
  `work-package` lifecycle, which Spec Kitty 4.0.0rc9 and earlier refuse with `MISSION_DEFINITION_UNSUPPORTED_FIELD`
  naming `work_package_lifecycle`. With those releases, supply `software-dev` from an earlier Open Packs release.
- **Decision inputs are withdrawn.** A definition that declares `requires_inputs`, `audit_steps` or a per-step
  `raci` key is refused with `MISSION_DEFINITION_UNSUPPORTED_FIELD`, naming the key. `next --answer` and `next --decision-id` are gone. The need is
  being investigated in Open Packs (open-kitty/open-packs#433); there is no replacement in 4.0.
- **The `spec-kitty orchestrator-api` interface is withdrawn** (#8569,
  [ADR 2026-12-25-1](../../../adr/4.x/2026-12-25-1-the-orchestrator-api-interface-is-withdrawn.md)), with no
  replacement and no compatibility layer. Scripts that drove it use the ordinary commands, with `--json` where they
  need machine-readable output (`spec-kitty agent tasks status --json`, `spec-kitty next --json`). The skills
  `spec-kitty-orchestrator-api-operator` and `spk-integrate-orchestrator-api` are retired: `spec-kitty upgrade`
  removes the project copies, and the first ordinary command after it removes the global copies; an edited copy is
  kept, with a warning. Receipts left under `<git-common-dir>/spec-kitty-design/` are no longer read and may be
  deleted.
- **Requirement IDs come from the Mission Type's declared requirement kinds.** A Mission's requirement-ID
  prefixes are the `requirement_kinds` its recorded definition declares (Charter ADR-0092), and nothing else:
  `FR-001` is a requirement ID only in a Mission whose type declares `FR`. Each kind declares its coverage.
  `gated` IDs must each be mapped to a work package before `finalize-tasks` passes, a work package must cite at
  least one requirement only when the type gates a kind, and a substantive spec needs one populated row of each
  gated kind. `reported` IDs are counted and shown with the work packages that cite them (the
  `success_criteria_coverage` key of `finalize-tasks --json`), and never block. `untracked` IDs can be cited by
  a work package, with no coverage expectation. A work package that cites a well-formed ID of a kind its type
  does not declare is refused with the reason `undeclared_kind`. A Mission Type that declares no kinds has no
  requirement IDs, and `finalize-tasks` and `map-requirements` say so: "This Mission Type declares no
  requirement kinds". A Mission that recorded no definition says "This Mission recorded no Mission Type
  definition" instead.
- **`setup-plan` refuses a Mission whose spec cannot be judged** (`REQUIREMENT_KINDS_NOT_RECORDED`). That is a
  Mission that records no Mission Type definition, or one whose recorded definition requires a substantive spec
  but gates no requirement kind. A Mission recorded from a definition older than Open Packs v0.3.0 (Charter rc.7)
  is in the second group: its definition carries no `requirement_kinds`. No released Spec Kitty recorded such a
  definition (v4.0.0rc9 records none), so this concerns only Missions created from such a definition on a later
  build. The refusal says what to do:

  ```bash
  # The Mission records no definition: record one (salvage).
  spec-kitty mission-type record <mission> <path-to-definition>
  ```

  In a project connected to Charter, omit `<path-to-definition>`: the definition comes from Charter, and a path
  is refused (`MISSION_DEFINITION_GOVERNED`; [Connect to a Charter service](../governance/connect-to-a-charter-service.md)).

  A recorded definition is never changed. A Mission whose recorded definition predates requirement kinds is
  created again from a definition that declares them, and its spec carried over. After recording a definition,
  commit `kitty-specs/<mission>/mission-type/` and re-run `setup-plan`. A Mission an earlier release made is refused
  even then: see [section 2](#2-upgrade-a-project-that-has-unfinished-missions). A type whose current definition requires a substantive spec but gates no kind is refused the
  same way, and the type's pack must declare a gated kind. `finalize-tasks` is unchanged:
  for a Mission with no requirement kinds it prints the notice above, applies no coverage gate, and refuses a work
  package that cites a requirement ID such as `FR-001` with `undeclared_kind`.
- **Research templates.** `spec-kitty research` scaffolds only the templates the recorded definition supplies,
  and says which it could not. Open Packs' `research` type does not yet link its templates
  (open-kitty/open-packs#427).
- **How `plan.md` is judged filled in.** When the recorded definition declares `plan.md` a blocking output of a
  step, `setup-plan` commits the plan once it exists, keeps none of the placeholder lines of the template the
  definition names, and carries content of its own. A definition that declares no such output sets no
  requirement on the plan.
- **Transitional, type-specific behavior (4.0).** A definition cannot yet declare these, so they still follow
  the Mission Type id or project configuration:
  - `agent mission create` seeds a `documentation_state` in `meta.json` for a `documentation` Mission;
  - `setup-plan` runs documentation gap analysis and generator detection for a `documentation` Mission;
  - the spec gate at `setup-plan` asks a `research` spec for a populated `Research Question & Scope` section,
    beside the populated row of each gated requirement kind every type's spec needs;
  - a `research` Mission gets the default deliverables path `docs/research/<slug>/`, shown by `implement` and
    used by the path check at acceptance;
  - the commit message `move-task` suggests for uncommitted planning artifacts starts `research(...)` for a
    `research` Mission and `docs(...)` otherwise;
  - `.kittify/config.yaml` `project.path_conventions`, including a per-type section, takes precedence over the
    path conventions the Mission's recorded definition declares at acceptance.
- **A Mission Type without work packages is finished with Spec Kitty commands** (#8454). Open Packs' `research`,
  `plan` and `documentation`, and project-defined types like them, run under `next` to their definition's `end`;
  `spec-kitty accept` accepts a Mission that reached its `end` (no step named `review` is needed); `consolidate`
  lands it once accepted, refusing content changed after the acceptance; then `mission close` and `archive` end it
  (see the [Mission Types reference](../../../api/missions.md#accepting-and-landing-without-work-packages)). A step
  named `implement` in such a type still turns on work packages; with none to iterate, `next` stays `blocked` at it
  ("No action mapped for WP step 'implement'") and never records it as completed.
- **Step transitions are executed.** A step's declared `transitions` (to a step or
  `end`, on an event) are followed, back-edges included, and `next --result success --event <event>` reports
  the event (see the [Mission Types reference](../../../api/missions.md#step-transitions)). For JSON consumers,
  `next --json` adds an `events` key to the decision of a step completed on declared events: a list of
  `{"event": ..., "to": ...}` in authored order. The key is additive: it is absent for any other decision, so
  those envelopes are unchanged. A transition may name the `transition-context-complete` and `review-ref` guards,
  which choose between transitions on one event; any other guard is refused at supply and create
  (`GUARD_NOT_APPLICABLE_TO_STEP`), and so are two unguarded transitions on one event. The run's
  journal rows are appended before its `state.json` is written, so a crash between the two leaves the run where
  it was: the retried `next` records a second `DecisionInputAnswered` and leaves the `DecisionInputRequested`
  the crashed call recorded unanswered.
- **A step is held only by what its definition declares.** `next` keeps a step until each blocking output its
  recorded definition declares exists (a declared glob such as `docs/**/*.md` until one file matches it). This
  fails open: a step whose definition declares no blocking output advances on any successful result. No check
  applies because of a step's name, except the work-package steps' own (`analyze`, `tasks` and its parts,
  `implement`, `review`), which Core still fixes in code. Earlier 4.0 candidates held steps named `specify`,
  `plan`, `gathering`, `output`, `generate` and others for fixed files, and `gathering` and `output` for
  `source_documented` rows and a `gate_passed` row named `publication_approved` in `mission-events.jsonl`, which
  no command wrote. Two consequences:
  - **Withdrawn research gates.** A `research` Mission's `gathering` step no longer needs at least three
    `source_documented` sources, and its `output` step no longer needs a recorded `publication_approved` gate.
    Both gates are withdrawn, not moved into the definition (#4221, rescoped). The research prompts still ask
    for these rows ([open-kitty/open-packs#495](https://github.com/open-kitty/open-packs/issues/495)).
  - **Documentation's `generate` is unheld with packs before Open Packs v0.4.0.** Open Packs v0.2.0, v0.2.1 and v0.3.0
    declare documentation's `docs/**/*.md` output without `blocking`, so with them a documentation Mission's `generate`
    step advances with no docs at all. Open Packs v0.4.0 marks it blocking (d3eeb02,
    [open-kitty/open-packs#482](https://github.com/open-kitty/open-packs/pull/482)); a documentation Mission recorded
    from an earlier release keeps its recorded definition.

---

## 2. Upgrade a project that has unfinished Missions

**Finish open Missions with Spec Kitty 3.2.7 before you upgrade, or start them again afterwards.** 4.0 keeps a
Mission's status and history in its [Events services](install-spec-kitty.md#the-events-services), and a Mission an
earlier release made has none there. So 4.0 refuses to read such a Mission's status, plan it, record its decisions
or reopen it (`MISSION_LEDGER_NOT_FOUND`). `next` and `accept` also refuse a Mission that records no Mission Type definition
(`MISSION_DEFINITION_NOT_FOUND`), and no Mission from an earlier release records one.

4.0 keeps every Mission an earlier release made as an archive: its files stay in `kitty-specs/` and in git,
and nothing is changed in them. It continues none of them, and it does not work out which of them were
delivered: it does not read the status files of an earlier release. A command that reads or advances a
Mission can refuse an old one, whether it was delivered or not.

When `spec-kitty upgrade` brings the project to this release, it says once how many Missions come from an
earlier release. It names none of them, changes nothing in them, does not stop for them and exits 0.
`spec-kitty init` in an existing project does the same. A later run does not repeat the notice. With
`--json`, the number is in `earlier_release_missions`. Choose one of two options for each Mission that is
still open.

### Option A: finish the work first

Before you upgrade the project, finish its open Missions with Spec Kitty 3.2.7. If the CLI is already on 4.0,
reinstall 3.2.7 first (`pipx install --force spec-kitty-cli==3.2.7`). Use that release to see which Missions
are open (`spec-kitty agent tasks status` there): 4.0 does not list them.

### Option B: upgrade, then start the Missions again

```bash
spec-kitty upgrade
spec-kitty agent mission create <name> --mission-type <id>
```

Create a new Mission for each open one and carry over its `spec.md`, `plan.md` and other documents from
`kitty-specs/<mission>/`. The old Mission stays as it is.

### The steps for a project coming from 3.2.7

1. Finish the project's open Missions with 3.2.7, or decide to start them again (the two options above).
2. Install 4.0, then run one command in the repository root checkout, on your primary branch:

   ```bash
   spec-kitty upgrade --dry-run   # says what would change, writes nothing
   spec-kitty upgrade             # changes it and commits the files it changed
   ```

   `spec-kitty init` in the project runs the same step and commits nothing: review and commit its changes
   yourself. Run one of the two in every clone, because skills and git settings are per clone.
3. Supply the Mission Types the project runs ([section 1](#1-supply-the-mission-types-the-project-runs)):
   `spec-kitty mission-type add <path>`.

What the step changes:

- `.gitignore` and `.gitattributes` are brought to what a new project gets. The whole-folder ignore lines 3.2.7
  wrote (`.claude/`, `.agents/skills/`, ...) are replaced by lines for Spec Kitty's generated files only, so git
  now shows files in those folders that it hid before. The command lists them: review them before you run
  `git add -A`. They are never part of the upgrade's own commit.
- The agent profile copies 3.2.7 generated (`.claude/agents/`, `.codex/agents/`) and other files this release
  no longer generates are removed where a manifest proves them unchanged. An edited copy is kept and named.
- Generated skills and agent files (`AGENTS.md`, `.claude/CLAUDE.md`) are refreshed. Command skills for Codex and
  the other Agent Skills harnesses are renamed from `spec-kitty.<command>` to `spec-kitty-<command>`.
- If you ran the dashboard of 3.2.7, a dashboard server that is still running is stopped, and the
  two files it left (`.kittify/.dashboard`, `.kittify/preflight-warning.json`) are removed. This release has no
  dashboard.
- `.kittify/metadata.yaml` records the release.

There is no list of migrations and no record of the run: a second run finds nothing to change. The options
`--target`, `--plan-json`, `--no-worktrees`, `--include-worktree`, `--all-worktrees` and `--in-flight` are
removed, and so is the command `spec-kitty migrate ledger`.

The supported upgrade is from 3.2.7. Release candidates of 4.0 were development builds, and the repairs that
only a release candidate needed are gone. A project on a release candidate goes through the same step, with no
guarantee: it gets what a 3.2.7 project gets and nothing more. The files `.kittify/migration-ledger.jsonl` and
`.kittify/migrations/clone-local.jsonl` that those candidates wrote are not read, changed or deleted. You can
delete them.

#### Record a definition into an old Mission

Recording a definition does not give an old Mission a ledger, so the refusals above stay: 4.0 still cannot read its
status or continue it. Record one only when you want the Mission's definition kept beside its documents.

```bash
spec-kitty mission-type add ~/open-packs/packs/foundation --mission-type software-dev
spec-kitty mission-type record <mission> .kittify/mission-types/software-dev
```

`mission-type record` records the definition you supply into the Mission, marked
`recorded_after_creation: true`. In a project connected to Charter it records the
definition Charter supplies instead (`spec-kitty mission-type record <mission>`, no path; add
`--mission-type <id>` for a Mission whose `meta.json` names no type). It refuses, and writes nothing, when:

| Code | What happened |
|---|---|
| `MISSION_ALREADY_RECORDED` | The Mission records a definition already. |
| `SALVAGE_STEP_NOT_IN_DEFINITION` | The Mission's run is at a step the definition does not declare. That Mission cannot be continued with this definition: see [A Mission at a step the definition does not declare](#a-mission-at-a-step-the-definition-does-not-declare). |
| `MISSION_DEFINITION_ID_MISMATCH` | The definition's id is not the Mission's type. |
| `MISSION_NOT_FOUND` | No Mission with that handle exists, or it lives only on its Mission branch. In the second case the message names the branch: run `git switch <branch>`, then record it there. |

#### A Mission with work packages but no recorded position

A Mission's position is the step its recorded run stands at. A Mission planned on an earlier release may have finalized
work packages and no recorded position. Moving such a Mission to 4.0 is not supported: Core does not work out its position
and does not convert it. Finish it on the release that planned it.

If you run `next` on it anyway, it starts at the first step of its definition. Its files stay as they are.

#### A Mission at a step the definition does not declare

`SALVAGE_STEP_NOT_IN_DEFINITION` names the step the Mission's run is at. Core does not move a Mission to another
step on your behalf, so choose one of these:

- **Record a definition that declares that step.** Usually this is the Mission Type as it was when the Mission was
  started, for example the Open Packs release of that time:
  `spec-kitty mission-type record <mission> <path-to-that-definition>`. In a project connected to Charter, the
  definition comes from Charter: have the activation supply one that declares the step, then run
  `spec-kitty mission-type record <mission>`.
- **Start again from the current definition.** Create a new Mission (`spec-kitty agent mission create`) and carry
  this Mission's artifacts (its `spec.md`, `plan.md` and other documents under `kitty-specs/<mission>/`) into it.
  The old Mission stays as it is, unrecorded; `next` does not run it.

### A Mission advanced directly on a protected `main`

`next` now records each advance in the Mission's committed `kitty-specs/<mission>/mission-events.jsonl`
(see [The progression record](../../../api/missions.md#the-progression-record)), and it refuses an advance whose
record could not be committed where it is written. An earlier release let a Mission be advanced on a protected
`main` without `--commit-to-target`; such a Mission is now refused with `PROGRESSION_RECORD_UNCOMMITTABLE`, and
nothing is written or advanced. The protected-branch policy is not bypassed. Continue it in one of two ways:

- work on a Mission branch: a Mission created by `spec-kitty agent mission create` works on its own topic
  branch; or
- if the Mission is meant to be recorded on its target, make it a `single_branch` Mission whose own writes may
  reach that target, as `agent mission create --commit-to-target` creates it.

The upgrade also installs a merge driver for `mission-events.jsonl` (`spec-kitty-mission-events`). When only
one side of a merge advanced the Mission's run, both sides' rows are kept, instead of a conflict. When both sides
advanced the same run, the merge is refused and left conflicted: concurrent advancing of one run is not supported. Only merges the driver resolves are checked: a conflict resolved by hand, a plain `merge=union`, or a rebase can still interleave one run's advances without error, so let one clone advance a Mission at a time and resolve a conflict in `mission-events.jsonl` by keeping one side's log.

### What else the upgrade reports

The upgrade prints what it found but does not change, and `--json` carries the same lines in `kept` and
`warnings`:

- the files this release no longer reads: see the next section;
- copies of commands or agent-profile files Spec Kitty no longer generates that it could not prove unchanged
  (an edited copy, or one no manifest records). Only copies proven unchanged are removed; the others are kept;
- for an upgrade that crosses into 4.0.0, the withdrawn decision-input mechanism and the withdrawn
  `orchestrator-api` interface.

Edited copies of retired skills or dropped diagramming guides are kept and reported; the upgrade
still exits 0.

The upgrade does not touch a project's `.agent/workflows/` folder. Antigravity stopped reading it and
Spec Kitty no longer writes to it, so the `spec-kitty.<command>.md` files there are unused: delete them by
hand when you no longer want them.

---

## 3. Re-author governance and template overrides

### What the upgrade reports

The upgrade lists, by existence only, the files the earlier governance machinery wrote or read:

- `.kittify/charter/charter.md`, `charter.yaml`, `graph.yml`, `interview/`, `provenance/`,
  `synthesis-manifest.yaml` and `activation.yaml`
- `.kittify/charter-packs/`
- `.kittify/glossaries/`
- the project doctrine layer directory under `.kittify/` that releases 3.2.7 to 4.0.0rc5 wrote
  (`charter new`, `charter synthesize`); the notice prints its path

and every file under `.kittify/overrides/` except `workflows/` (which `spec-kitty workflow` still reads).

Spec Kitty does not read, compare or change any of them, does not stop, and records no acknowledgment: the next
upgrade lists the same files again. An org pack named in `.kittify/config.yaml` is not listed, but it is not read
either.

**Keep the files.** They are the record of what your team decided, and git keeps their history. Nothing in
4.0 needs them removed.

### What happens until you re-author

Without a Charter pointer the project runs ungoverned: Missions run from their recorded definitions, and no
command refuses or warns because these files exist. Agent guidance that tells an agent to read
`.kittify/charter/charter.md` keeps working as plain prose, because the agent reads the file itself.

### Re-author what still applies

Governance now reaches a project through Charter, which establishes it from packs. Re-author each piece of
material by where it belongs:

| Material | Where to put it |
|---|---|
| Reusable: directives, tactics, styleguides, toolguides, glossary terms or Mission Types other teams could use | Contribute it to Open Packs. |
| Specific to this project: its own rules, terms, template text and overrides | Author a project-local pack (`pack_level: project`) in the packs-contract layout. |

Charter registers and establishes both kinds of pack; registering a pack does not by itself establish
governance. See the Charter documentation in
[open-kitty/spec-kitty-charter](https://github.com/open-kitty/spec-kitty-charter), then connect the project with
[How to connect a project to a Charter service](../governance/connect-to-a-charter-service.md).

Re-authoring means writing native pack material. The earlier project layout (no `pack.yaml`, singular folder
names, a different graph format) is not a pack Charter accepts as it is.

The same route applies to template overrides under `.kittify/overrides/`. Spec Kitty 4.0 has no override tier:
a Mission's templates come only from its recorded definition.

### How agents get governance

Three routes complement each other; none is the only one:

- **Spec Kitty's step-scoped delivery.** In a governed project, `next`, `agent action implement` and
  `agent action review` ask Charter for the step and put its answer in the performer's prompt.
- **Direct Charter consultation.** An agent or a person can ask Charter directly, with no Mission and no
  Spec Kitty command. `spec-kitty charter context --action <action>` and `spec-kitty agent profile show <id>`
  return Charter's answer, or say that no provider is established (`CHARTER_PROVIDER_NOT_ESTABLISHED`).
  They never show anything local.
- **The harness's native guidance**, such as an `AGENTS.md` or `CLAUDE.md` file, which may itself point to
  Charter.

### Limitations in other domains

These are known gaps outside Spec Kitty, each tracked where it belongs:

- Charter's adoption flow cannot yet carry a team's own material as it stands; re-authoring as native pack
  material is the route.
- Open Packs' `software-dev` `analyze` step prompt tells the agent to read `.kittify/charter/charter.md` itself.
  Spec Kitty's analyze step states "No provider established: no governance alignment checked." when no provider
  is established. The prompt's wording is Open Packs' to change.
- Open Packs' `qa` Mission Type loads, but its instructions that run `spec-kitty charter pack asset path` cannot
  run: that command is removed.
- Open Packs does not yet declare the `contracts/` output some steps expect (open-kitty/open-packs#436).

---

## 4. Check material that earlier releases may have damaged

Some commands and upgrade steps of earlier releases could delete or overwrite material a team had authored,
usually without a backup. Spec Kitty 4.0 no longer has these mechanisms or guards them, but that does not
repair damage done before you upgraded, and 4.0 does not look for it. If your project ran one of the releases
below, check the material listed and recover what you need (see [Recover the content](#recover-the-content)).
The list is what has been traced so far (tracked under #4915); it is not exhaustive. A release range names
the repository tags that carry the code.

**Before you upgrade through 3.2.7.** A project older than 3.2.7 is upgraded in two hops, through 3.2.7
([the upgrade floor](../../../migrations/upgrade-floor.md)). That first hop runs 3.2.7's own upgrade, which
still carries the template sweep and the constitution rename below, with no backup. Commit everything, or copy
`.kittify/` and any customized agent files somewhere safe, before you start (#8461).

### Files under `.kittify/`

- **Customized templates, missions, scripts and command templates were deleted** as "superseded" by the
  template sweep (`spec-kitty migrate`, and the 2.0.6 upgrade step), with no backup: releases 2.0.7 to
  4.0.0rc4 (#4961). Check `.kittify/templates/`, `.kittify/missions/`, `.kittify/scripts/` and
  `.kittify/command-templates/`.
- **An override was replaced.** The same sweep moved a legacy copy onto an existing file under
  `.kittify/overrides/` and reported it as kept: releases 2.0.0 to 4.0.0rc7 (#5450).
- **Not every override is yours.** The sweep also moved shipped files into `.kittify/overrides/` (#6548). A
  file the 4.0 upgrade lists under `overrides_no_longer_read` may be such a stale shipped copy rather than
  something your team wrote.
- **Constitution files were deleted.** The 3.1.1 charter rename deleted `.kittify/constitution/` files it had
  reported as "Skipped": releases 3.1.0a2 to 4.0.0rc4 (#4862).
- **Directories were deleted by `init`.** `spec-kitty init` on a project without `.kittify/config.yaml`
  deleted `.kittify/missions/`, `memory/`, `command-templates/` and `templates/`: before 4.0.0rc5 (#4759,
  #4861, #4931).
- **Scripts were deleted by name.** Retirement migrations removed files by name, for example
  `.kittify/scripts/bash/*.sh`, whoever wrote them: before 4.0.0rc5 (#4859).

### Governance files the earlier machinery wrote

These matter in 4.0 only as input to re-authoring (section 3).

- **Interview answers were replaced** when the charter interview was re-run (`answers.yaml`, #4909).
- **An artifact made with `charter new` was overwritten** by `charter synthesize` when the names matched, with
  no conflict reported (#5452, #7292).
- **Curated labels in `graph.yaml` were lost** (#7828, #7911).
- **A cp1252-encoded `charter.md` was rewritten with the wrong code page** by
  `spec-kitty migrate charter-encoding --yes`: before 4.0.0rc5 (#4962).
- **Choices were reverted rather than files damaged:** an explicit empty selection was expanded to the
  defaults (until 3.1.3); a deactivation did not persist (until the 4.0.0rc8 ledger; #8243); and the
  4.0.0rc6 pack cutover reset an explicit `activated_<kind>: []`, with only a warning.

### Agent files and material outside the project

- **Agent commands and skills were deleted:** `agent config remove` and `sync` deleted `.claude/commands/**`
  (before 4.0.0rc5; #4907, #2691); a retirement migration deleted a user's
  `.claude/skills/spec-kitty.advise/` (#4859); and the 3.2.5 `.gitignore` backfill untracked a team's
  `.agents/skills/**`, whose deletion 4.0.0rc6 then committed (fixed in 4.0.0rc7, #5964).
- **An edited `.claude/agents/<profile>.md` was overwritten** by `spec-kitty doctor tool-surfaces --fix`
  (reported on 4.0.0rc5, #5677).
- **An organization pack clone outside the project was deleted or hard-reset** by `charter fetch`: before
  4.0.0rc5 (#4960, #4989). Recover it from its own remote.

### Recover the content

1. Find the commits that changed a file, show its earlier content, and restore the version you want:

   ```bash
   git log --follow --oneline -- <path>
   git show <commit>:<path>
   git restore --source=<commit> -- <path>
   ```

2. From 4.0.0rc5, a guarded removal archived the files it removed to `.kittify/.backup-<UTC timestamp>/`; look
   there if such a directory exists. `.kittify/backups/` holds copies from one 4.0.0rc8 retirement step only.
3. If you copied `.kittify/` (or other files) before an upgrade, restore from that copy.
4. Before 4.0.0rc5, none of these steps made a backup. A file that was never committed or copied cannot be
   recovered from Spec Kitty.

Recovered governance content is input to re-authoring (section 3); Spec Kitty 4.0 does not read it.

---

## See also

- [Upgrade an existing Spec Kitty project](upgrade-project.md)
- [How to connect a project to a Charter service](../governance/connect-to-a-charter-service.md)
- [CLI command reference](../../../api/cli-commands.md)
