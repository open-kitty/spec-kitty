# Forward Bearings follow-up: the six candidate defects, assessed one by one

**Unit of work.** A governed research Op, `01MA9CKZ9B9G45TCQ1YCH0REPD` (profile `debugger-debbie`), on branch `ops/forward-bearings-core`. It answers the dispatcher's follow-up commission and applies the Operator/Architect disposition of 20 Dec, §3:

> "A confirmed defect that silently loses user work or authored intellectual material in a supported 4.0.0 consumer journey is a consequential release defect."

It builds on Op `01MA96TG` (`../01MA96TGHGQ11Q5DGT9D61MCE0/forward-bearings-core.md`, R4). It is research only: no issues, labels, milestones or PRs were touched.

**Instrument.** The released `spec-kitty-cli 4.0.0rc9` installed in this container. Each reproduction ran in its own scratch git repository with an isolated `HOME`/XDG. I wrote every fixture and command myself. Auto mode refused to run the reproduction script embedded in #4963's body, which is untrusted content, so I rebuilt that reproduction from scratch. Raw outputs are in `evidence/`.

**What "retired vs survives" was judged against.**
- Mission `core-consumes-only-01MA3P9W`: its planning branch (spec, plan, data-model, tasks) and lane `-lane-a` at `e2443af9`, re-checked by the blind classifier at `859c1d69`.
- Result: every defect's code site is present on lane-a, essentially unchanged. None of the six issues is named anywhere in the Mission's artifacts.
- **None of the six is retired by Saving Grace.**

## Summary

| Issue | Class | Supported 4.0.0 journey? | Loses user work / authored material? | Evidence | Recommended handling |
|---|---|---|---|---|---|
| #4963 | Survives the retirement (outside the supported upgrade journey) | **No.** Only the standalone `migrate backfill-runtime-state`, a recovery tool, on a pre-2.0 Mission with no event log. Current `upgrade` carries no 2.0-era status migration (no `m_2_0_0`/`m_zz` module or `order_manifest.txt` entry on `main`), and 3.2.7 Missions already have event logs | **Not lost: falsified.** The canonical lanes of done and in-review work become `claimed`, with `verify_ok: true` and exit 0. The frontmatter keeps the true lanes, so a manual recovery exists | **R** | **Later**. A cheap guard (refuse on a log-less Mission) whenever the command is next touched. An advisory line ("run `normalize-lifecycle` first") is optional |
| #5905 | Survives the retirement | **Yes** (`implement`) | **No.** The operator's in-progress edits are *committed*, not lost, and the command announces it ("Planning artifacts not committed: … Auto-committing …") | **R** | **Later**. An authorship and consent defect, not a loss |
| #7830 | Survives the retirement | **Yes** (`agent mission create --start-branch`, when a hook rejects the scaffold commit) | **No.** The deleted branch was created by the same run and holds no user commits. The scaffold is a template. Damage: a misleading `found` resume state for a scaffold whose target branch no longer exists | **R** | **Later** |
| #8238 | Unreproduced / insufficiently substantiated. Survives the retirement | Only for a Mission with no recorded `target_branch` (pre-persistence Missions or a hand edit) | **Unknown, not shown.** On rc9 the landing cannot be reached: `accept` crashes (uncaught `ValueError`) before consolidate. The dry run already names the checked-out branch as the landing target | **R** (partial) / **C** | **Later**: investigate. The `accept` traceback is a separate small defect worth a line in the same issue |
| #3926 | Survives the retirement. The core defect is already delivered (#4378); the residue is ergonomic | Yes (`consolidate`, coordination topology) | **No.** The P0 part (silent stranding with a success line) was fixed by #4378. What remains is a display-only `mission_number`, `doctor` detection of a stranded coordination worktree, and the 2026-10-01 report that `--resume` could not finish a stranded teardown | **C** (code ordering verified); residue **U** | **Later**: re-verify against current cleanup/`cleanup_started` resume and close or narrow. At most an **advisory** for Missions stranded before #4378 (`git worktree remove` + `git branch -D`) |
| #7121 | Survives the retirement | Yes in principle (`consolidate` on a coordination topology), in a narrow corner: a first run whose coordination placement did not resolve and that integrated nothing | **Yes, in that corner.** A coordination commit made by another writer during the run is deleted with the branch at exit 0. The code says so itself (`phase_teardown.py` ~l.593: "The loss is REAL and still reachable in that corner") | **C** (not reproduced: it needs a concurrent writer inside a narrow window) | **Later**, after the decision it asks for (refuse at the record, or anchor on the snapshot). Not a 4.0.0 fix unless the Architect judges the corner a supported journey |

**Bottom line.** None of the six meets the §3 bar as established today, so none is recommended as a fix before 4.0.0.

| Issue | Why it falls short of the bar |
|---|---|
| #7121 | The only confirmed silent-loss mechanism. Its reachable corner is narrow, its evidence is code only, and what it loses is coordination-branch content (status, notes, trace: bookkeeping), not established user code. |
| #4963 | Falsifies status, does not delete it, and is outside the supported upgrade journey. |
| #5905, #7830, #3926 | Lose nothing. |
| #8238 | Unproven. |

**Before deciding #7121, one decision is the Architect's:** whether coordination-branch notes count as "authored intellectual material".

## Per issue

### #4963: `migrate backfill-runtime-state` before `normalize-lifecycle` on a log-less Mission

**Reproduced on rc9 (R).** The fixture was hand-built:
- `meta.json` without `mission_id` or `topology`;
- three WPs with `lane: done | for_review | planned` in their frontmatter;
- no event log.

| Run | Result |
|---|---|
| Bug order: `backfill-runtime-state` first | Exit 0, `flipped: 1`, `seeded: 6`, `verify_ok: true`, `mismatches: []`. Lanes became `{'WP01': 'claimed', 'WP02': 'claimed', 'WP03': 'claimed'}`. `status_phase: "1"` was written |
| Then `normalize-lifecycle` | Exit 0; the lanes stay `claimed` |
| Control: `normalize-lifecycle` first | `{'WP01': 'done', 'WP02': 'for_review', 'WP03': 'genesis'}` |
| Then `backfill-runtime-state` | Done and for_review kept; WP03 shows `claimed` (the same claim-carrier root, milder) |

Evidence: `evidence/r4963_*.json`.

**Survives the cut (C).** `src/specify_cli/migration/backfill_runtime_state.py` and the `migrate backfill-runtime-state` command are on lane-a.

**Recovery.** The WP frontmatter still holds the true lanes, so a manual recovery exists: drop the event log and `status_phase`, then run `normalize-lifecycle`.

**Judgement.** Falsified canonical status with a passing self-check is serious in kind. But:
- the issue says `upgrade` orders the two migrations correctly, but current `main` carries neither migration in `upgrade` (no `m_2_0_0`/`m_zz` module or `order_manifest.txt` entry), so the supported upgrade journey never reaches this code;
- 3.2.7 Missions already carry event logs, so only pre-2.0 layouts are exposed. This correction came from the blind classifier and was verified.

Not a 4.0.0 fix. A refusal on log-less Missions is the cheap fix whenever the command is next touched. If Saving Grace's open decision D-7/R-4 (one consolidated 3.2.7 → current migration) retires the standalone command, the defect goes with it.

### #5905: `implement` commits the operator's in-progress edits

**Reproduced on rc9 (R)** with the default topology (`single_branch`, topic branch):
1. Create, setup-plan, tasks and a finalized WP01.
2. Append `OPERATOR DRAFT NOTE` to `tasks.md`.
3. Run `spec-kitty implement WP01 --auto-commit`.

Result:
- Exit 0.
- Commit `chore: planning artifacts for hello-01MA9CSV` contains `M tasks.md`.
- The draft note is now on `kitty/mission-hello-…`, and the working tree is clean.
- The command printed `Planning artifacts not committed: kitty-specs/…/tasks.md` and `Auto-committing planning artifacts…`.

Evidence: `evidence/r5905_*`.

**Survives the cut (C).** `implement_planning_commit.py` and `implement_cores.py` are unchanged on lane-a.

**Judgement.** Nothing is lost. The edit is recorded without the operator's consent and is announced. A real authorship and consent defect in a supported journey. Not a §3 release defect. Later.

### #7830: a rejected scaffold commit with `--start-branch`

**Reproduced on rc9 (R).**
1. The repository has a `pre-commit` hook that exits 1. The resume probe before the create returns `not_found`.
2. `agent mission create crash-loop … --start-branch fix/crash-loop` exits 1, with `meta.json commit failed … pre-commit: rejected by test hook`.

Afterwards:
- HEAD is `main`.
- Neither `fix/crash-loop` nor the Mission branch exists.
- `kitty-specs/` is untracked on `main`.
- The resume probe returns `resume_state: "found"` with `target_branch: "fix/crash-loop"`.

Evidence: `evidence/r7830_create.json`.

**Survives the cut (C).** `mission_creation_rollback.py` (`_coord_rollback_orphans_scaffold`) and `_resume_meta_problems` remain on lane-a. The create and prerequisite modules changed slightly there, but not on these paths.

**Judgement.** No user work is lost: the deleted branch was this run's own, and the scaffold holds templates only. The resume state is misleading, and an agent following the runbook would reuse a scaffold whose target is gone. Later.

### #8238: landing target when `meta.json` records no `target_branch`

**Partly reproduced on rc9 (R/C).**
1. A `single_branch` Mission driven to `approved` normally.
2. `target_branch` deleted from `meta.json` by hand and committed. `lanes.json` still says `main`.
3. `consolidate --dry-run` refuses `ACCEPTANCE_NOT_RECORDED`, naming the landing target as **`kitty/mission-hello-…`**: the checked-out Mission branch, not `main`. This confirms the issue's fallback (`core/paths.py` `resolve_merge_target_branch` → `resolve_primary_branch`, unchanged on lane-a).
4. `accept --lenient` then **crashes** with an uncaught `ValueError: Invalid meta.json … Missing or empty required …` (from `validate_meta`) after it has already committed "Finalize acceptance artifacts".
5. In the control copy, the same Mission with `target_branch` intact accepts cleanly.

So on rc9 this state cannot reach a real consolidation through `accept`, and whether it would land on the wrong branch remains unknown. The `orchestrator-api` and `origin/HEAD` legs were not tried.

Evidence: `evidence/r8238_*`.

**Judgement.** Unsubstantiated as a loss. Reaching the state takes a hand edit or a pre-persistence Mission. The crash is a fail-closed path with poor presentation. Later: investigate. Not a 4.0.0 fix.

### #3926: coordination teardown order

**Code (C).** On `main`, `phase_teardown._teardown_coordination_triple` tears down worktree → branch → flatten, and a failing leg raises `CoordinationTeardownError` (#4378, docstring cites #3926). `mission_number/bake.py` now carries `_bake_mission_number_onto_target_tree`, which suggests remedy 3 was later delivered. I did not verify this.

**Still open (U):**
- `doctor coordination` detection of a stranded coordination worktree;
- the post-merge retrospective subprocess;
- the 2026-10-01 report that `--resume` refused to finish a stranded teardown. Since then lane cleanup moved to `consolidation/lane_cleanup.py` with a `cleanup_started` resume marker, which may have addressed it. Not reproduced.

**Judgement.** Nothing is lost: the landing completes, and what strands is the coordination worktree and branch plus a display-only number. Later: re-verify and close or narrow the issue. Optional advisory for repositories stranded before #4378.

### #7121: anchorless first run deletes a late coordination commit

**Code (C).**
- `phase_teardown._land_late_coordination_commits` returns early when `_late_window_base` is `None` (~l.593 on `main` and lane-a), with an in-code comment that the loss is real.
- `_late_window_base` documents when that happens: a coordination placement that did not resolve, on a first run that "integrated nothing".

**Not reproduced.** It needs a concurrent writer committing to the coordination branch inside the teardown window, on a run in that degenerate state. I did not attempt it.

**Judgement.** The only one of the six with a confirmed silent-loss mechanism. But:
- what it loses is coordination-branch content (status events, notes, trace);
- it needs a concurrent writer;
- it needs a run that resolved no coordination placement.

The issue already lays out the options. Each changes behaviour and needs a ruling. Later, after the decision. If the Architect counts coordination-branch notes as authored material and the degenerate run as a supported journey, it becomes the one candidate for a 4.0.0 fix, owned by `consolidation/phase_teardown.py`.

## What this does not establish

- **#7121 and the #3926 residue** were not exercised. **#8238's landing leg** could not be reached on rc9.
- **Topology.** All reproductions used the default `single_branch`. #5905 was originally reported on a lanes topology; the shape is the same here.
- **Pre-2.0 data.** The #4963 fixture is hand-built and disclosed. I did not check how many real 3.2.7 projects still hold pre-2.0 Missions.
- **Saving Grace was read, not run.** Lane-a was not tested. "Survives" means the code is present on the lane, not that its behaviour there was checked.

## How independent the review was (disposition §9)

| Role | Relationship to work, framing, evidence and conclusions |
|---|---|
| This session (author) | Framed the question from the dispatcher's brief, chose and wrote every fixture, ran every reproduction, and reached the classifications above. Its earlier Op (`01MA96TG`) proposed these six as candidates, so it is assessing its own shortlist |
| Blind classifier (subagent) | Same model and the same session. Given the disposition rule, the issue numbers and the *raw* reproduction outputs, with no classifications or conclusions. It did not choose the fixtures, so its evidence is this author's evidence, but its conclusions were formed without seeing these. Its result and the reconciliation follow below. It wrote nothing and re-ran nothing; it read the scratch outputs |
| The dispatcher / Cloud Kitty Op `01MA95B0` | Not involved in this assessment. Their candidate list and survivor claims framed the earlier Op |
| Issue authors | Supplied the original reports and causal analyses, which I used as leads. Every reproduction here is my own re-derivation on rc9 |

No reviewer independent of this session's framing and evidence took part. Agreement with the blind classifier shows the conclusions follow from the evidence. It does not show the evidence is complete.

## Reconciliation with the blind classifier

The classifier reached **the same overall verdict independently**: none of the six meets the bar for a fix before 4.0.0, none is retired by Saving Grace, and #7121 is the only real silent-loss mechanism, with its reach unproven.

**Changed here on its evidence (verified):**
- **#4963 is outside the supported upgrade journey.** Current `upgrade` has no 2.0-era status migration, so the issue's "upgrade orders them correctly" control no longer describes `main`. Its class moved from "affects a supported migration/upgrade journey" to "survives the retirement", and its journey column to "No".

**Kept differences (minor):**
- **#3926.** The classifier treats the 2026-10-01 report (`--resume` cannot finish a stranded teardown) as a live surviving defect that warrants a manual-recovery advisory. I keep it as unverified (U), because the later lane-cleanup and `cleanup_started` resume work may have closed it. Both readings agree on "later" and on "fails loudly, loses nothing".
- **#7121.** The classifier adds a useful precondition: before escalating, establish whether any supported journey can produce an anchorless coordination run. Adopted.
- **#8238.** The classifier recommends nothing for 4.0.0 and, later, a named refusal in place of the `accept` traceback. Same as here.
