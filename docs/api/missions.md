---
title: Mission Types Reference
description: 'Reference for Mission Types in Spec Kitty 4.0: where a definition comes from, how a Mission records it, the definition layout and refusal codes, and project workflows.'
doc_status: active
kind: Reference
updated: '2026-12-21T00:00:00Z'
related:
- api/configuration
---
# Mission Types Reference

A **Mission Type** is the reusable workflow blueprint; a **Mission** is the concrete tracked item
under `kitty-specs/<mission-slug>/`. Since 4.0.0 Spec Kitty bundles no Mission Type: a project
supplies each definition it runs, or takes it from its Charter provider, and every Mission runs
only from the definition recorded in it when it was created.

---

## Where a definition comes from

| Source | How |
|---|---|
| Supplied by the project | `spec-kitty init --mission-type <path>` (repeatable) or `spec-kitty mission-type add <path>` copies a mission-type directory, or a `.tar.gz` / `.zip` archive of them, into `.kittify/mission-types/<id>/` after validating it. Nothing is fetched. |
| Charter provider | In a project whose `.kittify/charter/charter-service.json` names an activation, `agent mission create` takes the definition Charter establishes (see [How to connect a project to a Charter service](../guides/how-to/governance/connect-to-a-charter-service.md)). |

Open Packs ([open-kitty/open-packs](https://github.com/open-kitty/open-packs)) publishes the
common Mission Types: `software-dev`, `research` and `plan` in `packs/foundation/missions/`,
`documentation` in `packs/writing/missions/`, and `qa` in `packs/qa/missions/`. What each one
does is described there.

`spec-kitty mission-type list` lists the supplied types; `spec-kitty mission-type show <id>`
prints one definition.

## How a Mission records its definition

`agent mission create --mission-type <id>` copies the definition into
`kitty-specs/<mission>/mission-type/`, with its digest. `next`, `implement`, `review` and the
other steps read that copy only. Editing or removing the supplied copy afterwards does not
change a Mission already created; the Mission Type cannot be changed after creation.

A Mission created by an earlier release records no definition. `spec-kitty mission-type record
<mission> <path>` records one for an unfinished Mission, marked `recorded_after_creation: true`
(see [Upgrade a project to Spec Kitty 4.0](../guides/how-to/installation/upgrade-to-4-0.md)).

## Definition layout

A definition is one directory in the packs-contract layout:

```
<id>/
  <id>.mission-type.yaml
  steps/<step>.prompt.md
  steps/<step>.guidelines.md
  templates/...
```

The reader is closed-world: a definition may carry only the fields Spec Kitty executes.

- **Top level:** `schema_version`, `id`, `title`, `description`, `content`, `steps`,
  `on_demand_steps`, `requires_substantive_spec`, `path_conventions`,
  `expected_output_artifacts` and `requirement_kinds` (see [Requirement kinds](#requirement-kinds)).
- **Per step:** `id`, `title`, `description`, `prompt_path`, `guidelines_path`, `role`,
  `expected_input_artifacts`, `expected_output_artifacts` and `transitions` (see
  [Step transitions](#step-transitions)).
- **Carried as written:** a step's `substeps`, kept as authored and rendered as prompt text.

Any other key, at the top level or on a step, is refused and named. That includes a declared
work-package lifecycle (`work_package_lifecycle`, `work_package_moves`, `completes_when`), a
transition's `guard`, and the decision-input keys retired in 4.0.0 (`requires_inputs`,
`audit_steps`, `raci`). Files in the
directory that the definition does not name are not read.

What the executor needs from a type comes from what its definition declares, not from its id:
a type that declares a step iterating work packages is code-producing (it gets the
implementation-commit prerequisite and the pre-review gate); `requires_substantive_spec` is read
from the definition. A step is held until each blocking output it declares exists (a glob until
one file matches); no check applies because of a step's name, except those of the work-package steps
(`analyze`, `tasks` and its parts, `implement`, `review`), which Core still fixes in code.

## Step transitions

A step may declare how it is left, as the packs contract's Mission-level transitions (Charter
ADR-0050 decision 8). Each entry has a `to`, a step of `steps` or the reserved `end`, and an
optional `event`, a token of lower-case letters, digits, `_` and `-`:

```yaml
- id: assess
  title: Assess sufficiency
  prompt_path: steps/assess.prompt.md
  transitions:
  - to: write-up
    event: sufficient
  - to: collect        # a back-edge: collect is issued again
    event: gather_more
```

A step that declares no `transitions` goes to the next step in the list, and the last step to
`end`. A Mission's run follows the transitions of its recorded definition:

- `next` names, on the issued step's decision, the `events` that may complete it, each with the
  step it goes to, and the step's prompt says the same.
- `next --result success --event <event>` completes the step on that event and issues the step its
  transition goes to, even a step completed before. A step's blocking outputs must exist first, as
  for any step.
- A success that names no event for a step left only on declared events is refused with
  `NEXT_EVENT_REQUIRED`; an event the step does not declare, or an event with another result, with
  `NEXT_EVENT_NOT_DECLARED`. Nothing is advanced, and the message lists the declared events.
  `--event` without `--result` is refused with `NEXT_EVENT_RESULT_REQUIRED` (in the JSON envelope
  under `--json`).
- A run whose recorded position is not a step of its frozen template is `blocked` with
  `NEXT_POSITION_NOT_A_STEP`.
- A transition to `end` ends the run: `next` answers `terminal`. Reaching `end` is not acceptance.
- The run's progression is recorded in the Mission's committed `mission-events.jsonl` (see
  [The progression record](#the-progression-record)), including each issued step's question
  (`DecisionInputRequested`) and the event it was completed on (`DecisionInputAnswered`).

Refused at load: a transition to an undeclared step, a step named `end`, transitions on an
on-demand step, an empty `transitions` list, and two transitions of one step on the same event (or
on no event). Choosing between two such transitions needs guards, and this Spec Kitty executes no
guard a definition names yet, so a transition's `guard` is refused (`MISSION_DEFINITION_UNSUPPORTED_FIELD`)
rather than taken unguarded.

## The progression record

A Mission's progression is recorded in its `kitty-specs/<mission>/mission-events.jsonl`, and
`next` commits it with each advance. That record, not the run under `.kittify/runtime/` (which
is clone-local and never committed), says where the Mission stands. Each row reuses an Events
`mission_next` payload, in the log's envelope (`type`, `timestamp`, `mission`, `payload`):

| Row | Records |
|---|---|
| `MissionRunStarted` | the run begun, with its `run_id` |
| `NextStepIssued` | a step handed to a performer (`step_id`, `agent_id`, `actor`) |
| `DecisionInputRequested` | the declared events an issued step may be completed on (`options`) |
| `DecisionInputAnswered` | the event it was completed on (`answer`), so the transition taken |
| `NextStepAutoCompleted` | a step completed, with its `result` |
| `MissionRunCompleted` | the run reached its definition's `end` |

Reaching `end` is not acceptance, which is recorded by `spec-kitty accept`. Every row names the
Mission (`mission_id`, `mission_slug`).

- **Committable, or not at all.** Before an advance writes anything, the commit door is asked
  whether the record can be committed where it is written. A record the protected-branch
  policy would refuse (a Mission recorded on a protected branch without `--commit-to-target`)
  refuses the advance with `PROGRESSION_RECORD_UNCOMMITTABLE`, and nothing is written. A
  Mission made by `agent mission create` works on its own topic branch, and `--commit-to-target`
  lets a `single_branch` Mission's own writes reach its target. If the record cannot be
  appended, the refusal is `PROGRESSION_RECORD_UNWRITABLE`. Either way nothing is advanced.
- **Committed, or the advance is not reported as durable.** `next` commits the record with
  the advance. If that commit still fails, `next` prints the decision and fails with
  `PROGRESSION_RECORD_UNCOMMITTED`: the advance is in the record's working copy and the local
  cache, but it is not durable. The next `next` commits those rows before it advances anything,
  or refuses with the same code, so no transition is written twice.
- **A clone continues the record.** A clone that holds the Mission's committed record but has
  never run it (a fresh `git clone`) rebuilds the run from it, with the same `run_id`, issued
  step and open question. A query answers from the record without writing anything. A clone
  whose own cache is behind the record (it pulled another clone's advances) follows the
  record, and rebuilds its cache from it. A cache and record that disagree are refused
  (`PROGRESSION_HISTORY_DIVERGED`), as is a history that does not replay against the recorded
  definition (`PROGRESSION_HISTORY_INVALID`). Nothing is advanced in either case.
- **The record is the authority over the local cache.** The run under `.kittify/runtime/` is
  rebuilt from the record whenever the two disagree in a way the record explains: the record
  holds advances the cache lacks, or the cache's position (`state.json`) is not the one the
  record replays to, for example after a crash between writing the record and the cache, or a
  hand edit. A step the record holds completed is never completed again. A cache holding rows
  the record lacks (its uncommitted rows were discarded, for example by `git checkout` of the
  log after a failed commit) is refused with `PROGRESSION_HISTORY_DIVERGED` rather than
  committing a record with rows missing; the message says how to restore the rows or rebuild
  the cache.
- **Merging two clones' records.** `mission-events.jsonl` has a merge driver
  (`spec-kitty-mission-events`, installed by `init` and `upgrade`). It keeps both sides' rows
  (the log is append-only), and the result does not depend on which side is ours: the common
  ancestor's rows first, then the rows both sides added (kept once), then the rows only one side
  added, interleaved by `timestamp` without reordering either side's own rows. The same holds when a Mission branch's log is merged into its target. A merged record
  that holds more than one `MissionRunStarted` for the Mission (two clones each started it) is
  refused with `PROGRESSION_HISTORY_MULTIPLE_RUNS`: one run is never chosen silently. Keep one
  run's rows, commit the log, and remove `.kittify/runtime`. Because the log is append-only, the
  driver never restores rows one side deleted: a merge in which a side lacks rows of the common
  ancestor (for instance the other run's, removed this way) is left conflicted, for you to keep
  the side that is right. Concurrent advancing of one run is
  refused at the merge: when both sides added progression rows of the same run after their
  common ancestor, the driver leaves the merge conflicted (each side whole between markers)
  and names the run, whatever the clocks say, because an interleaving of two histories of one
  run can replay into steps neither clone took. Keep one side's log, commit the merge, and
  repeat the dropped advances in the other clone after removing its `.kittify/runtime`. A line that is not a JSON object, such as the conflict markers a
  merge without the driver leaves, is refused with `PROGRESSION_RECORD_MALFORMED`; it is never
  skipped.
- **Limit: only merges the driver resolves are checked.** The refusals above are made by
  the merge driver. A conflict resolved by hand, a plain `merge=union` attribute, or a rebase
  that replays one clone's advances onto the other's can still produce an interleaving of one
  run that `next` loads without error, because the record carries no per-row parent hash or
  sequence number. Let one clone advance a Mission at a time, and resolve conflicts in
  `mission-events.jsonl` by keeping one side's log, never by combining lines.
- **Limit: Missions started before the record existed.** Their runs have no recorded
  `MissionRunStarted`. Such a run continues from its local cache, but a fresh clone cannot
  recover it from the record and starts a new, recorded run.

## Accepting and landing without work packages

A Mission whose recorded definition iterates no work packages (no `implement` step, no
`tasks/WP*.md`, no `lanes.json`) is accepted and landed on its own conditions, read from its
record (Architect ruling of 23 December 2026):

1. **Fulfilled.** `next` reached the definition's `end`, which a definition admits only through
   the transitions it declares. A type whose end is an authorised decision (Open Packs'
   decision-based research: `authorize-publication` on `approve`) is fulfilled only once that
   decision is taken. `spec-kitty accept` refuses until then. It requires the blocking outputs of the
   steps the run completed, not of steps a branch skipped, and no step of any particular name.
   `accept` reads the committed record even when the clone has a local run, and refuses a record
   that is malformed (`PROGRESSION_RECORD_MALFORMED`) or holds two runs
   (`PROGRESSION_HISTORY_MULTIPLE_RUNS`), recording nothing. It holds a local run's cache to the
   record by `next`'s rule: a cache with rows the record lacks, rows that differ from it, or
   another run is refused (`PROGRESSION_HISTORY_DIVERGED`); a cache the record has moved ahead of
   (another clone advanced and its record was pulled) is judged by the record, as `next` answers
   a query. A run the record holds no `MissionRunStarted` of (one started before the record
   existed) is judged by its local cache, as `next` continues it.
2. **Accepted.** `spec-kitty accept` records `accepted_at` and the commit it accepted
   (`accept_commit`) in `meta.json`.
3. **Landed as accepted.** `spec-kitty consolidate --mission <slug>` merges the Mission branch
   into its target and stamps `merged_at` / `merged_commit`. The target moves by
   compare-and-swap, and the repository root checkout returns to the target, unless the target is
   checked out in another worktree: then the root checkout stays on the Mission branch, and
   `consolidate` says so. It refuses, changing nothing:

   | Code | When |
   |---|---|
   | `UNDERTAKING_NOT_FULFILLED` | the record committed on the Mission branch does not reach `end` |
   | `PROGRESSION_RECORD_MALFORMED` | a line of the Mission's `mission-events.jsonl`, on the Mission branch or the target, is not a JSON object (a merge left conflict markers) |
   | `PROGRESSION_HISTORY_MULTIPLE_RUNS` | that record holds two runs of the Mission (two clones' records unioned) |
   | `PROGRESSION_HISTORY_DIVERGED` | the target holds a record of the Mission that the Mission branch's does not continue: rows of the same run the branch lacks, or another run; the message names the runs and how to reconcile |
   | `ACCEPTANCE_NOT_RECORDED` | no acceptance is recorded on the Mission branch |
   | `ACCEPTED_CONTENT_CHANGED` | the accepted content is not what would land: `accept_commit` is not on the Mission branch; a commit after it changes anything but the Mission's bookkeeping; or the merge into the target changes the Mission's own files (`kitty-specs/<mission>/`) from their accepted copy, because the target changed them after the acceptance (Operator ruling of 24 December 2026). The bookkeeping is `mission-events.jsonl` and, in `meta.json`, only the keys `accept` writes (`accepted_at`, `accepted_by`, `acceptance_mode`, `accepted_from_commit`, `accept_commit`, `acceptance_history`, `status_phase`). Accept the Mission again |
   | `LANDING_CONFLICT` | the Mission branch does not merge cleanly into the target; the message names the conflicting paths |
   | `ALREADY_LANDED` | the target or the Mission branch records the landing (`merged_at`), or the target already holds the Mission branch |
   | `LANDING_NOTHING_TO_LAND` | the target is the Mission branch itself |
   | `LANDING_CHECKOUT_DIRTY` | the repository root checkout is on the Mission branch with uncommitted changes, also in a dry run |
   | `MISSION_META_UNREADABLE` | the Mission's `meta.json` cannot be read on the Mission branch: it is missing (as when that branch does not exist), empty or malformed |
   | `LANDING_BRANCH_MISSING` | the target has no local branch (it exists only on `origin`, say) |
   | `LANDING_REFUSED` | the target could not be moved (it moved meanwhile, or a checkout of it is dirty) |
   | `LANDING_FAILED` | git could not write the landing's commits |

   If the target moved but a checkout of it could not be brought up to date, `consolidate`
   reports `LANDING_CHECKOUT_NOT_RESYNCED`: the landing is in place, and the message says so.
   `consolidate --dry-run --json` checks every condition and changes nothing, except whether a
   checkout of the target elsewhere is dirty, which only the landing itself finds
   (`LANDING_REFUSED`). The Mission branch is kept.

   `accept_commit` is read from the Mission's own `meta.json`, which the Mission branch carries.
   Someone who can commit to that branch can therefore also rewrite the acceptance it records;
   the landing proves the integrated content equals the content at the recorded commit, not who
   recorded it. Who may accept is not verified either: the definition declares the authority, the
   governance arrangement is to establish who may exercise it, and Core records the actor
   (open-kitty/spec-kitty-charter#864).
4. **Ended.** A landed Mission without work packages is terminal: `next` answers `done` from its
   run's end, `agent status lifecycle` reports it completed, and `mission close` and
   `archive create` accept it. A merge marker ends a Mission with no work packages only when its
   recorded definition iterates none: a Mission of a type that iterates work packages but has
   none, or one that recorded no definition, is not ended by `merged_at` alone.

A Mission with work packages never takes this route; it keeps the work-package pipeline and its
approval bounds.

## Requirement kinds

A Mission's requirement IDs are the kinds its definition declares under `requirement_kinds`
(Charter ADR-0092), and nothing else. Each entry has a `prefix` (1 to 8 capital letters, unique),
the glossary `term` that defines it, and a `coverage`:

| Coverage | What Spec Kitty does with the kind's IDs |
|---|---|
| `gated` | `finalize-tasks` refuses until every declared ID is mapped to a work package, and a work package must cite at least one requirement. A substantive spec needs one populated row of each gated kind. A bare-prose mention of an undeclared ID blocks. |
| `reported` | Counted and shown with the work packages that cite them (`success_criteria_coverage`); never blocks, and a bare-prose mention is not a lost requirement. |
| `untracked` | Recognised and citable by a work package, with no coverage expectation. A bare-prose mention of an undeclared ID blocks, as for `gated`. |

A prefix the type does not declare is not a requirement ID: `FR-001` in a spec of a type that
declares only `DR`, `AR` and `QR` is plain text, and a work package that cites it is refused with the
reason `undeclared_kind` (a malformed token keeps the reason `malformed`). A type that declares no
kinds (an absent list) has no requirement IDs; `finalize-tasks` and `map-requirements` say "This
Mission Type declares no requirement kinds" (or, for a Mission that recorded no definition, "This
Mission recorded no Mission Type definition"). Only a `gated` kind asks a work package to cite a
requirement or a spec to carry a requirement row: a type with no `gated` kind (Open Packs v0.3.0's
`plan` and `documentation`) finalizes with work packages that cite none and needs no requirement row.
`setup-plan` and `check-prerequisites` judge the spec's substance only for a type that declares
`requires_substantive_spec`. `setup-plan` refuses, with `REQUIREMENT_KINDS_NOT_RECORDED`, a Mission
that records no definition, or whose recorded definition requires a substantive spec but gates no kind,
and prints the way forward: `spec-kitty mission-type record <mission> <path>`, or, for a definition
recorded before `requirement_kinds` existed, `spec-kitty mission-type record <mission> <path>
--amend-requirement-kinds` (it adds only the supplied `requirement_kinds` to the record, the one
exception to a recorded definition never changing). `check-prerequisites` reports such a spec as not
ready (`spec_committed_and_substantive: false`). Messages name the declared prefixes. For example, Open Packs v0.3.0
declares `FR` gated, `NFR` and `C` untracked and `SC` reported for `software-dev`.

## Refusal codes

| Code | When |
|---|---|
| `MISSION_DEFINITION_NOT_FOUND` | A Mission is created, or advanced, for a type with no supplied or recorded definition. |
| `MISSION_DEFINITION_MALFORMED` | The definition file cannot be parsed. |
| `MISSION_DEFINITION_SCHEMA_UNSUPPORTED` | The definition's `schema_version` is not one Spec Kitty reads. |
| `MISSION_DEFINITION_UNSUPPORTED_FIELD` | A top-level or step key Spec Kitty does not execute; the message names it. |
| `MISSION_DEFINITION_REFERENCE_INVALID` | A file the definition names is absent or lies outside its directory. |
| `MISSION_DEFINITION_ID_MISMATCH` | The definition's id does not match its directory, or (for `mission-type record`) the Mission's type. |
| `MISSION_DEFINITION_DUPLICATE` | A definition with that id is already supplied; nothing is overwritten. |
| `MISSION_DEFINITION_ALTERED` | The Mission's recorded definition no longer matches the `sha256` recorded with it (a change made after recording, not through an amendment). Operations that run from it refuse; `mission-type current --mission <mission>` and `agent status doctor` report it. Restore the recorded files from the commit that recorded them. A checkout that only converted line endings is not a change. |
| `MISSION_DEFINITION_SUPPLY_UNSAFE` | A supplied archive or directory holds an absolute or `..` path, a link, a device or a pipe. |
| `MISSION_DEFINITION_INVALID` | Any other definition the executor cannot run. |

## Removed in 4.0.0

The four built-in Mission Types, the `.kittify/missions/<key>/mission.yaml` and
`.kittify/overrides/missions/` definitions, the local custom-mission loader with its eight
discovery tiers (`SPEC_KITTY_MISSION_PATHS`, user-global and org roots, mission packs), the
reserved-key rule, `plan-field-declaration.yaml` tier resolution, and the step-to-profile defaults
table are gone. A definition is executed as written or refused.

---

## Authoring Custom Workflows

Workflows are a project-authored execution sequence for a mission, named by `workflow_id` in a mission's `meta.json`. Spec Kitty 4.0.0 ships no workflow (the former `software-dev-default` left with the governance package); `spec-kitty workflow` manages the project's own.

Workflow files live in `.kittify/overrides/workflows/` and may use either `<workflow-id>.workflow.yaml` or `<workflow-id>.yaml`. The file's top-level `workflow_id` MUST match the requested slug. Slugs are lowercase URL-style identifiers matching `[a-z0-9][a-z0-9-]*`; path traversal, spaces, uppercase letters, and special characters are rejected before filesystem lookup.

Minimal valid example:

```yaml
workflow_id: solo-fast
description: Solo workflow that skips review.
version: 1
initial: specify
actions:
  - action_name: specify
    description: Create a mission specification
    next: [plan]
  - action_name: plan
    description: Create an implementation plan
    next: [implement]
  - action_name: implement
    description: Implement directly
    next: [accept]
  - action_name: accept
    description: Accept without review
    terminal: true
```

### Workflow fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `workflow_id` | yes | str | Must match the filename slug requested by `meta.json::workflow_id`. |
| `description` | yes | str | Human-readable summary. |
| `version` | yes | int | Schema version, currently `1`. |
| `initial` | yes | str | First action in the workflow. Must name an action in `actions[]`. |
| `integrations` | no | object | Declarative provider bindings, such as `vcs.provider` or `issue_tracker.provider`. Runtime support is provider-specific. |
| `actions` | yes | list | Ordered action graph. v1 workflows are linear: each action can name at most one successor in `next`. |

Each `actions[]` entry supports:

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `action_name` | yes | str | Unique action identifier. |
| `description` | yes | str | Human-readable step summary. |
| `next` | no | list[str] | Empty or omitted for terminal actions; otherwise one successor action. |
| `terminal` | no | bool | Terminal actions must not declare `next`. |
| `agent_profile` | no | str | Optional profile binding for workflow-aware callers. |
| `human_in_the_loop` | no | str | Optional checkpoint marker for non-agent actions. |
| `integration` | no | str | Optional reference such as `vcs.open_pr`. |
| `outputs` | no | object | Optional output names/templates declared by the action. |

Validation rejects duplicate action names, unresolved `next` references, unreachable actions, cycles, terminal actions with successors, and branching `next` lists. Unknown workflow ids fail closed and list available workflow ids; they do not silently fall back to `software-dev-default`.

Step prompts come from the Mission's recorded definition. Spec Kitty 4.0.0 has no command-template
override tier, so a workflow action's guidance must be a step of that definition.

### Workflow portability commands

Use `spec-kitty workflow list` to see the workflow ids visible from the current project. Use `spec-kitty workflow export <workflow-id> <path>` to copy the workflow YAML to a portable file. Use `spec-kitty workflow import <path>` to validate a workflow file and copy it into `.kittify/overrides/workflows/<workflow-id>.yaml`. Both import and export refuse to overwrite existing files unless `--force` is supplied.

## See Also

- [Configuration](configuration.md) — Mission configuration details
- [Spec-Driven Development](../architecture/spec-driven-development.md) — The philosophy behind missions
- [Mission System](../architecture/mission-system.md) — Why missions exist

## Getting Started

- [Claude Code Workflow](../guides/tutorials/claude-code-workflow.md)

## Practical Usage

- [Non-Interactive Init](../guides/how-to/installation/non-interactive-init.md)

## Background

- [Mission System](../architecture/mission-system.md)
