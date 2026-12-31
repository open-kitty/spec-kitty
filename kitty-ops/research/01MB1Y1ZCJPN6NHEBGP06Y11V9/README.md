# Does Core run a Mission it has never seen?

Three experiments with the real CLI against a running Charter service, 29 December 2026, repeated on
30 December as the Core changes landed. The last section has the result on `ef99e35605`, the commit on `main` that
landed #8744. The commits after it, #8763, #8765 and #8766 among them, were not run.

This is a record of runs, with the scripts to repeat them. It is not part of the test suite and CI does
not run it. The transcripts of the last three repetitions were not kept: where a section says a run matches, it was
compared with `transcripts/slice-d-after-8734/`.

## Answer

**Before #8744.** Experiments 2 and 3 describe a development commit of 29 December (see below). 4.0.0rc10
contains #8744 and does not behave this way.

| Experiment | Result before #8744 |
|---|---|
| 1. An unfamiliar Mission without work packages | **Works, start to landing.** Every step, declared guard, loop, refusal and resumption followed the authored definition. |
| 2. An unfamiliar Mission with work packages | **Does not work.** The Mission's position does follow only its own progression, but no work package can be started or submitted through the commands Core itself prints, and `consolidate` cannot land it. |
| 3. Renaming steps to familiar names | **Names alone change behaviour, in both directions.** Naming a step `analyze` or `tasks` adds requirements the definition never made. Naming the hanging step `implement` makes experiment 2's broken commands work. |

The Architect's challenge held: with Mission Type keying gone, keying on step and state names
still decided whether an authored Mission could run.

**With #8744** (`ef99e35605`): experiment 1 still works. In experiment 2 every step runs with the commands Core prints
and the Mission is accepted; `consolidate` refuses with `LANDING_NOT_DECLARED`, because these lifecycles declare no
transition that lands work. In experiment 3 no name changes behaviour any more.

## What was run, and where

- **Core:** commit `2f45e79a9d`, which is #8692 (head `9671951baf`) rebased on main `9537668519`.
  All `path:line` references are to that commit. The CLI called itself 4.0.0rc10, the
  number `main` carried before that release; this is not the released 4.0.0rc10.
- **Charter:** the rc.13 service jar Core pins (digest checked against the pin), really running, with
  its own activation `gallery`. No mocks.
- **Place:** the cloud session's container, **not** the Architect's machine aboard Catlena, which this
  session cannot reach.
- **Projects:** a new disposable git repository per run, with an isolated home directory.
- **Definitions:** `packs/kiln-and-gallery/`, written by `build_packs.py`; the renamings are in
  `build_packs_names.py`.
- **Transcripts:** `transcripts/`, one per definition, failures included. The driver prints a renamed
  step under its original name, so two transcripts can be compared with `diff`.

### Run it again

Use a disposable Charter service of its own, never one that others use: `activate.sh` replaces the pack
`kiln-and-gallery` in the service's configuration root and writes to its activation `gallery`. Set `HOME` to an empty
directory: `walk.py` runs `spec-kitty init`, which can write agent files to the home directory. The project directory
must not exist yet. The recorded runs used Charter's rc.13 service; 4.0.0rc10 reads Charter 0.3.x.

```bash
export HOME=<empty directory>
export CHARTER_API=http://127.0.0.1:<port of the disposable service>/api/v1 CHARTER_TOKEN_FILE=<token file>
python3 build_packs.py packs
./activate.sh <the service's configuration root>
SPEC_KITTY=<spec-kitty command> python3 walk.py glaze glaze-trial <new project directory>
SPEC_KITTY=<spec-kitty command> python3 walk.py show museum-show <new project directory>
```

The `spec-kitty` command needs `SPEC_KITTY_CHARTER_URL` and `SPEC_KITTY_CHARTER_TOKEN_FILE` set.

## Experiment 1: `glaze-trial`, no work packages

A potter mixes a slip, fires a tile, reads it, and seals the recipe:

```
mix-slip -> fire-tile -- cooled [guard: kiln-log-signed] --> read-tile -- holds ----> seal-recipe -> end
   ^            |                                               |  |
   |            +-- shattered --> mix-slip                      |  +-- given_up --> end
   +------------------------------ crazed ----------------------+
```

Observed (`transcripts/glaze-trial.txt`):

- Each step came with its authored prompt and the guidance Charter gave for that step.
- A missing declared output kept the step open and named the file.
- Refusals named their cause: no event given (`NEXT_EVENT_REQUIRED`), an event the step does not
  declare (`NEXT_EVENT_NOT_DECLARED`), a guard that failed, with the guard's own message
  (`GUARD_FAILED`). Before the project granted the pack, the guard was refused as `GUARD_UNAUTHORISED`;
  that was seen in a run by hand and is not in the transcript, because the driver grants first.
- A step reported `failed` stayed open; the next `success` cleared it.
- `crazed` took the Mission back to `mix-slip`. A fresh clone resumed there.
- The authored end was reached; `accept` and `consolidate` landed it.

Defects seen, none stopping the Mission:

- `agent mission create` speaks software development to every Mission: it lists a `spec.md` that it did
  not write, says to run `/spec-kitty.specify`, reports `SPEC_NOT_SUBSTANTIVE_OR_UNCOMMITTED`, and
  scaffolds `tasks/README.md` for a Mission without work packages
  (`src/specify_cli/cli/commands/agent/mission_create.py:720-752`,
  `src/specify_cli/core/mission_creation_decisions.py:430`).
- `next` suggests `--result success` without an event for a step that needs one.

## Experiment 2: `museum-show`, with work packages

A gallery chooses pieces, hangs them, watches them overnight, judges the light and opens. Pieces are
the work packages. Their lifecycle is `planned -> in_progress -> for_review -> approved`, with
`for_review -> in_progress` as the way back, no `claimed`, no `in_review` and no `done`. The move to
`approved` is guarded: the piece must have a label.

```
choose-pieces -> hang-pieces -> night-watch -- dry --> judge-light -> open-doors -> end
                     ^               |
                     +---- damp -----+
```

### As authored, it cannot get past the hanging (`transcripts/museum-show.txt`)

1. `finalize-tasks` refuses without a `spec.md` this Mission never declares. An **empty** file satisfies it.
2. `next` hands out WP01 at `hang-pieces` and prints `spec-kitty agent action implement WP01`.
   That command is refused: `CHARTER_ACTION_NOT_FOUND`, because Core asks Charter about an action
   called `implement` instead of `hang-pieces`.
3. `move-task WP01 --to in_progress`, a declared move, is refused: Core routes it through `claimed`.
   The refusal then recommends the very command it refused.
4. `agent status emit WP01 --to in_progress` does make the move, but records no claim base, so the
   submission is refused for having no commit since the claim, although the commit is there.

### Carried further, to see the rest

Two variants add a `claimed` state. These are observations, not successes of the authored Mission.

- `museum-show-claimed`: commands 2 and 4 fail the same way. The driver passes the submission with
  `--force`, and the transcript marks where.
- `museum-show-claimed-b`: the same definition with `hang-pieces` renamed to `implement` and
  `judge-light` to `review`. **No `--force` needed**: `agent action implement` works.

What they show:

| Question | Observed |
|---|---|
| Does a work package's standing move the Mission? | **No.** With every piece `approved`, the Mission stayed at `hang-pieces` until the step was reported. With WP01 approved and WP02 untouched, `next` handed out WP02. |
| Can the Mission go back while the pieces are finished? | **Yes.** `damp` returned it to `hang-pieces`; no piece changed state. |
| Does the authored guard decide the move? | **Yes.** `for_review -> approved` was refused with "the piece has no label", and accepted once the label was committed. |
| Resumption | **Works.** A fresh clone stood at `hang-pieces`. |
| Is each step's own instruction delivered? | **Not always.** Where every piece already satisfied a step (`hang-pieces` after `damp`, and `judge-light`), Core replaced the authored prompt and Charter's guidance with "nothing left to do, confirm the step". |
| Acceptance | **Works after a placeholder.** `finalize-tasks` writes a criterion reading "TODO: replace with a real acceptance criterion" which blocks `accept` until someone records a verdict on it. |
| Landing | **Fails.** `consolidate` tries `approved -> done`, a state this lifecycle does not have, then rolls back cleanly. |

`move-task WP01 --to approved` from `for_review` is refused as well: it is routed through `in_review`.
Only `agent status emit` makes that declared move.

### Its own state names

`museum-show-own-states` (`crated`, `hanging`, `hung`, `lit`) is refused at create with
`LIFECYCLE_NOT_RECORDABLE`. Events 13 has open state names; Core still installs Events 12 and has a
closed list of states of its own.

## Experiment 3: the same definitions, other step names

| Step renamed to | What changed, with nothing else changed |
|---|---|
| `analyze` | Demands `analysis-report.md` (`ANALYSIS_REPORT_MISSING`); the Mission stops there. With work packages, `agent action implement` demands it too. |
| `tasks` | Demands `tasks.md` and `tasks/WP*.md`. In `museum-show-a`, `tasks.md` alone stops the Mission. |
| `tasks-outline` | Demands `wps.yaml`. |
| `tasks-packages` | Demands `tasks/WP*.md`. |
| `tasks-finalize` | Demands `tasks.md` and `tasks/WP*.md`. |
| `done` | The step is handed out once. If its output is then missing, it cannot be handed out again: "no action mapped for step 'done'". Writing the output still completes it. |
| `implement`, `review` (work-package steps) | `agent action implement` starts to work. |
| `specify`, `plan`, `accept`, `retrospect`; `implement`, `review` without work packages | No difference observed. |

## Surviving incumbent semantics

| # | Where | What it does | Necessary? |
|---|---|---|---|
| 1 | `src/runtime/next/runtime_bridge_cores.py:771` (`STEP_GUARDS`), `:785` (`GUARD_COVERS`); `runtime_bridge_io.py:1396`; `runtime_bridge.py:1737,1745` | Requirements by step name: `analyze`, `tasks`, `tasks-*` | **No.** Open Packs' software-dev `tasks` step already declares `tasks.md` and `tasks/WP*.md` as blocking. The `analyze` step declares nothing, so its check must first move into the definition as an authored guard. |
| 2 | `src/specify_cli/cli/commands/agent/workflow_executor.py:949` | `agent action implement` waits for an analysis report when some step is called `analyze` | **No.** Same remedy as 1. |
| 3 | `src/specify_cli/cli/commands/agent/workflow.py:1824,2711` | Asks Charter about `implement` / `review`, not the step the work package is at | **No, a defect.** The resolved step is already known: the command names `hang-pieces` when it records authority. |
| 4 | `src/specify_cli/cli/commands/agent/tasks_finalize_validation.py:71` (`_lane_targets_for_emit`), used at `tasks_transition_core.py:308` | Walks every move through one fixed order of states | **No.** The lifecycle declares the edges. |
| 5 | `src/specify_cli/status/work_package_lifecycle.py:402-489`; claim base recorded only at `workflow_executor.py:505` and `lanes/implement_support.py:381` | Starting work means `planned -> claimed -> in_progress`, and only that route records the claim base | **The claim base is needed** (review counts commits from it). Tying it to one verb and these names is not. |
| 6 | `src/runtime/next/decision.py:716` | A step called `done` is read as "all work packages finished" | **No.** |
| 7 | `src/runtime/next/decision.py:680` (`_LEGACY_DONE_STEP = "accept"`) | Fallback for a Mission without a recorded definition | **No; not reached.** With the definition removed, `next` refused first with `MISSION_DEFINITION_NOT_FOUND`, both as a query and with a result (`transcripts/definition-removed.txt`). |
| 8 | `src/runtime/next/runtime_bridge_decision_mapping.py:866` and `decision.py:783` | Replaces the authored prompt and guidance with "confirm the step" | **No.** Added in #8692 by this unit. The note that no work package is left is useful; dropping the authored prompt is not. |
| 9 | `src/runtime/next/runtime_bridge_decision_mapping.py:193` | A board counts as finalized only if `tasks.md` exists | **No** as a file-name test; not separately exercised. |
| 10 | `src/specify_cli/cli/commands/agent/mission_finalize_validation.py:98` | `finalize-tasks` requires `spec.md` | **No.** An empty file passes, so it protects nothing here. |
| 11 | `src/specify_cli/consolidation/done_bookkeeping.py:453,473,533` | Landing must move every work package to `done` | **The record of landing is needed; the state name is not.** Slice B's area. |
| 12 | `src/specify_cli/acceptance/__init__.py:958,1481`; `matrix.py:1281` | Acceptance accepts only `approved` or `done` | **No.** Slice B's area. This lifecycle passed only because it reuses the name `approved`. |
| 13 | `src/specify_cli/status/models.py:76` (`Lane`) | A closed list of state names | **No**, once Core takes Events 13. |
| 14 | `src/mission_runtime/resolution.py:1076` | With no work package named, the commands pick one by fixed states | **No.** Read in the code, not exercised. |
| 15 | `src/specify_cli/ownership/validation.py:291` | Warns when a work package owns nothing under `src/` or `tests/` | **No.** A warning only. |

On the Architect's four points:

- **Finalized-board overrides (`runtime_bridge.py`).** On main they set the position (read in the code, not run); with
  #8692 they no longer do. Experiment 2 shows this in both directions.
- **Incumbent acceptance and completion semantics (`runtime_bridge_decision_mapping.py`).** Rows 8, 9, 11, 12.
- **Hardcoded planning guards (`runtime_bridge_cores.py`).** Confirmed: row 1.
- **The legacy `accept` fallback (`decision.py`).** Not reachable through `next` in this test: row 7.

## Not exercised

- Transition actions and operational facts: they wait for #8680 and #8716.
- State names of its own beyond the refusal at create.
- `agent action review`. By reading, it has the same fault as `agent action implement` (row 3).
- Several code lanes, or a coordination branch: both work packages ran on the Mission branch.
- Two performers at once.
- Main without #8692.

## Contract gap

Open Packs' `analyze` step declares no output and no guard. Core therefore cannot stop asking for the
report by name without losing the check for software-dev Missions, until the definition declares it.
Charter's contract already allows that: experiment 1 uses an authored guard on a step transition. The
change belongs in Open Packs, next to the removal in Core.

## What comes next

Rows 1 to 10 and 13 to 15 go into Slice D, one pull request after Slice A (#8716) lands. Rows 11 and 12
belong to Slice B, whose owner is told.

## After Slice D (30 December 2026)

The same Missions, unchanged, run again on Core branch `claude/s1b-beta-slice-d` at `3fa4f2d4aa`, with
the current `walk.py` and a running Charter service. Transcripts: `transcripts/slice-d/`.

| Mission | Then | Now |
|---|---|---|
| `glaze-trial` | Runs, accepted, lands | The same |
| `museum-show` | Stops at `hang-pieces`: `CHARTER_ACTION_NOT_FOUND`, then no route through its own moves | Every step runs with the commands Core prints. Accepted. `consolidate` puts the content on the target, then exits 1: this lifecycle has no `done` to record the landing in (row 11) |
| `museum-show-claimed-b` | As above | As `museum-show` |
| `museum-show-own-states` | Refused at create | Still refused at create (not run again; the check is unchanged) |
| `museum-show-own-states`, with that check lifted in the test only | Not tried | Every step runs through `crated`, `hanging`, `hung` and `lit`. `accept` refuses `lit`, because it asks for `approved` or `done` (row 12) |

Rows 1 to 10 and 13 to 15 are gone. Rows 11 and 12 are
Slice B's, and they are the two refusals left above. `LIFECYCLE_NOT_RECORDABLE` stays until both slices are in.

`software-dev`'s `analyze` declares its report in open-kitty/open-packs#575. Until that is released and
recorded, Core no longer holds that step for `analysis-report.md`.

Still not exercised: several code lanes, a coordination branch, two performers at once.

## After Slice D on top of #8734 (30 December 2026, afternoon)

The same Missions, unchanged, with Slice D rebased locally onto #8734 (head `142b709343`), so that both
slices are in. Transcripts: `transcripts/slice-d-after-8734/`.

| Mission | Result |
|---|---|
| `glaze-trial` and its nine renamed twins | All run, are accepted and land. The transcripts differ only in the names, times and commit ids |
| `museum-show`, `-a`, `-claimed`, `-claimed-b` | Every step runs and the Mission is accepted. `consolidate` refuses with `LANDING_NOT_DECLARED` before any branch moves: their lifecycles declare no transition that lands work, and Core does not guess one |
| `museum-show-own-states` | Runs as authored, with no check lifted. Its transcript matches `museum-show`'s except for the names, times and commit ids. `LIFECYCLE_NOT_RECORDABLE` is gone |

No name changes behaviour in these runs any more. (In `glaze-trial-c` the driver prints the end, `done`, as
`seal-recipe`: that twin names its last step `done`, and the driver prints names back in their original form.)

### A Mission not written for this test

`research-inquiry` from open-kitty/open-packs#578, run with `inquiry.py` and without Charter
(`research-inquiry.txt`, `research-inquiry-all-out-of-scope.txt`). Its work packages are lines of
inquiry: `proposed`, `investigating`, `challenged`, `accepted`, `rejected`, `consolidated`.

- One line accepted, one rejected after its challenge, and one rejected as out of scope with no commit
  of its own: the Mission is accepted and lands, and all three stand at `consolidated`.
- It lands the same way when every line is out of scope.

It exposed faults that the gallery Missions had not, all fixed in Slice D:

- After a review, Core printed the move that sends work back as the "passed" command.
- The printed review commands named `user` instead of the reviewer, and then failed.
- `accept` demanded an implementer for a line settled before anyone worked on it.
- Core wrote a review record, "Approved by ...", for a line nobody had reviewed.
- The status board had no column for a Mission's own states.
- `consolidate` said every work package had review approval when some were never reviewed.

Seen and left alone: after a challenge, Core prints `accepted` as the closing move and not `rejected`,
which also completes the step; the acceptance table lists Core's nine states at zero; `mission create`
still speaks of `spec.md`; the dry run lists a line without commits as "not recorded".

Still not exercised: several code lanes, a coordination branch, two performers at once.

### Again on `main` with #8734 landed (30 December 2026, evening)

Slice D rebased on `372a50276e` (#8734 as landed). All fifteen gallery runs and both research-inquiry
runs were repeated. The gallery transcripts are unchanged except for generated ids. In the inquiry runs:

- The merge gate says "All 3 WPs reached an acceptable end" (#8734's wording).
- `kitty-events/` is no longer part of the landing: `main` now keeps the ledgers in their own worktree (`f633626663`).
- With one line out of scope, that line lands without a review record. The transcript of the afternoon was
  taken before that fix reached this case.

Repeated once more on #8744's head `447f6c813b`, after #8745 landed: all seventeen transcripts match the
evening's except for generated ids, times and process ids.

And on the version that landed (`f3dd6a598d`, squashed to `main` as `ef99e35605`), with #8752 and the lander's
last fixes: all seventeen runs end as before. The fifteen `glaze-trial` and `museum-show` transcripts match. The
two `research-inquiry` ones differ in one thing: `mission-events.jsonl` and its two `.gitattributes` lines are no
longer there, because #8752 retired that file.
