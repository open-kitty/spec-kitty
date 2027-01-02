---
title: Recover after consolidate refuses with WORK_MOVED_AFTER_VERIFIED_LANDING
description: 'How to finish a Mission whose spec-kitty consolidate refused because a work branch moved after the landing was verified, and keep the later commits.'
doc_status: active
kind: How-To
updated: '2026-12-31T00:00:00Z'
audience:
- profile: external/project-owner
  guidance_text: Written for the Project Owner reader.
related:
- guides/how-to/recovery/recover-from-interrupted-merge
- guides/how-to/recovery/troubleshoot-merge
---
# Recover after consolidate refuses with WORK_MOVED_AFTER_VERIFIED_LANDING

Checked against Spec Kitty 4.0.0rc11 on 2026-12-31. The route was run from start to finish for a Mission with lanes. The other cases in step 2, the empty listing in step 4 and the cases in Troubleshooting were checked against the source and the refusal text, not run.

## Goal

This guide shows you how to finish a Mission after `spec-kitty consolidate` refused with `WORK_MOVED_AFTER_VERIFIED_LANDING`, and how to keep the commits that caused the refusal.

**Use this guide when** both of these are true:

- A `consolidate` run stopped after it printed `Reconciliation verified`, for example because you pressed Ctrl-C or the process was killed.
- Your next `spec-kitty consolidate` or `spec-kitty consolidate --resume` exits with code 1 and ends like this:

```text
Error: Consolidation refused: a work branch is not where the landing on develop read it when it was verified, so that landing may not hold what the branch holds now.
  kitty/mission-checkout-flow-01MB6JYN-lane-a: verified at 00448d4de148, now at e6d4abe86c05
This run recorded no work package as landed and removed no branch or worktree.

The verified landing stays on develop: Spec Kitty never rolls a verified landing back, and it cannot add later commits to one.
It does not land the later commits for you. The route is manual git, run from the repository root:
  1. Keep the later commits on a branch of their own (if this fails for any reason other than that branch already existing from an earlier attempt, stop: step 2 would leave them on no branch):
       git branch recovered-kitty-mission-checkout-flow-01MB6JYN-lane-a-e6d4abe8 e6d4abe86c057a8a624ce89a7ef3a715b087da50
  2. Put each work branch back at its verified tip (git keeps an uncommitted edit, or stops rather than overwrite it):
       git -C /path/to/project/.worktrees/checkout-flow-01MB6JYN-lane-a reset --keep 00448d4de148366a8bbd090e8a3cd2d4223bb527
  3. Finish the verified landing. It records the work packages as landed for the content that landed, not for the later commits:
       spec-kitty consolidate --resume --mission checkout-flow-01MB6JYN
     If its cleanup reports a lane as Kept, remove that lane's worktree and branch yourself afterwards.
  4. Land the later commits as a new change on develop, through your normal review route. The non-merge commits made on each branch (a merge you made yourself is not listed):
       git log --oneline --first-parent --no-merges 00448d4de148..recovered-kitty-mission-checkout-flow-01MB6JYN-lane-a-e6d4abe8
     Cherry-pick the ones that change your work onto a branch from the target; a merge of the old work branch conflicts with a squash landing.
Error code: WORK_MOVED_AFTER_VERIFIED_LANDING.
```

This is the output of a real run, with the Mission name and the project path replaced by examples. Your refusal names your own branches, commits and target branch.

**What happened.** The first run landed your Mission on the target branch and checked that landing against the work branches as they were at that moment. Before you resumed, a work branch changed: a work package was sent back, reworked and approved again, or someone committed to a lane. That later commit is not in the landing. Spec Kitty stops instead of recording the work packages as done for content that did not land.

## Before you start

Nothing is lost, and nothing is urgent:

- The refusal recorded no work package and removed no branch and no worktree.
- The landing on your target branch stays. It holds everything up to the verified commit.
- The later commits are still on the work branch.

Two things do not help:

- **Running `consolidate` again.** It refuses in the same way until the work branch is back where the landing read it.
- **`spec-kitty consolidate --abort`.** It refuses for every verified landing. Spec Kitty does not undo one.

You need:

- The refusal text. Scroll back, or run `spec-kitty consolidate --resume --mission <mission>` once more to print it again. Running it again changes nothing.
- A terminal in the repository root, the directory that holds `.kittify/`.
- No uncommitted changes in the work branch's checkout. If you have some, stash them or copy them elsewhere first. Do not commit them on the work branch: that moves the branch again.

## Quick summary

Copy the four commands from your own refusal and run them in order. For a Mission with lanes they have this shape:

```bash
# Step 1: keep the later commits on a branch of their own
git branch recovered-<work-branch>-<tip> <moved-tip>

# Step 2: put the work branch back at its verified tip
git -C <lane-worktree> reset --keep <verified-tip>

# Step 3: finish the landing
spec-kitty consolidate --resume --mission <mission>

# Step 4: list the later commits, then land them as a new change
git log --oneline --first-parent --no-merges <verified-tip>..recovered-<work-branch>-<tip>
```

The words in angle brackets stand for the names and commit ids your refusal prints. If the refusal lists more than one work branch, it prints one command per branch in steps 1, 2 and 4. Run them all.

## Detailed steps

### 1. Keep the later commits

Step 2 moves the work branch back. This step first puts a branch of your own on the moved commit, so the later commits stay reachable.

```bash
git branch recovered-<work-branch>-<tip> <moved-tip>
```

The command prints nothing when it succeeds.

**Important**: if this command fails, stop. Step 2 would leave the later commits on no branch. The one failure you can pass over is `a branch named 'recovered-...' already exists`: the branch is there from an earlier attempt.

**Common variations**:

- **If the refusal prints a warning here in place of a command**, the work branch was deleted and Spec Kitty has no record of its last commit. See [The work branch no longer exists](#issue-the-work-branch-no-longer-exists) before you go on.

### 2. Put the work branch back at its verified tip

The landing was verified for one exact commit of each work branch. The resume in step 3 only runs when each branch is at that commit again.

The refusal prints the right command for the way your branch is checked out. Use the one it prints:

| Your case | What the refusal prints |
|---|---|
| A lane, or a Mission branch, with its own worktree | `git -C <worktree> reset --keep <verified-tip>` |
| A Mission without lanes (`single_branch`), Mission branch checked out in the repository root | `git switch <target>` and then `git branch -f <mission-branch> <verified-tip>` |
| The same, but another worktree already holds the target branch | `git reset --keep <verified-tip>` |
| The work branch is not checked out anywhere | `git branch -f <work-branch> <verified-tip>` |
| The work branch no longer exists | `git branch <work-branch> <verified-tip>` |

`git reset --keep` does not overwrite an uncommitted edit: it keeps the edit, or it stops with an error. If it stops, stash the edit and run the command again.

**Important**: in the third case (`git reset --keep` in the repository root) the repository root stays on the Mission branch. The resume then finishes the landing, but it cannot switch that checkout or delete the Mission branch. After step 3, switch to another branch and delete the Mission branch yourself.

### 3. Finish the landing

```bash
spec-kitty consolidate --resume --mission <mission>
```

The run prints `Reconciliation verified` again, records the work packages as `done`, and runs the cleanup. It exits with code 0.

**Important**: `done` here describes the content that landed. It does not cover the later commits. Those arrive with step 4.

The cleanup can report lanes as `Kept`:

```text
Lane cleanup
  Kept      lane-a  NOT_LANDED_ON_NAMED_REMOTE  /path/to/project/.worktrees/checkout-flow-01MB6JYN-lane-a was not removed.
```

Under each kept lane the tool also prints a `Remedy:` line that ends in `spec-kitty doctor workspaces --prune`. You do not need it on this route: the lanes are removed by hand in [Clean up](#clean-up).

This does not happen on every run. It happened in the run this page was checked with, where a work package went through another review after the landing; both lanes were kept, the reworked one and the other. The landing is finished all the same.

### 4. Land the later commits as a new change

List the commits that were made on the work branch after the landing:

```bash
git log --oneline --first-parent --no-merges <verified-tip>..recovered-<work-branch>-<tip>
```

You should see one line for each later commit, for example:

```text
e6d4abe fix(WP01): rework after review - add exclamation mark
```

Cut a branch from the target, cherry-pick the commits that change your work, and take that branch through your normal review route (a pull request, or a new Mission):

```bash
git switch -c <new-branch> <target>
git cherry-pick <commit>
```

**Important**: do not merge the old work branch into the target. After a squash landing, that merge conflicts in the files that both the landing and the later commits changed.

**Important**: the listing leaves out merge commits and everything that came in through a merge. If you merged another branch into the work branch yourself, the work from that branch is not listed. To see every file in which the recovery branch differs from the target, compare the two:

```bash
git diff --stat <target> recovered-<work-branch>-<tip>
```

The comparison lists every file that differs between the two branches, in either direction. In the run this page was checked with, it showed the reworked source file and files under `kitty-specs/`. Ignore `kitty-specs/`: those are the Mission's own records, and the resume wrote them on the target.

For each file of your own in the comparison, read the difference:

```bash
git diff <target> recovered-<work-branch>-<tip> -- <file>
```

- When the recovery branch holds text you wrote after the landing, that is work to land with the change of this step.
- When the recovery branch holds the older text, the target is ahead: the file belongs to another lane, and its work landed without ever being on this branch. There is nothing to land for that file.

**Common variations**:

- **If the listing is empty**, run the comparison before you decide. When it shows no file of your own, there is nothing to land. This is what to expect when Spec Kitty itself moved the lane: claiming a work package that was sent back merges the Mission branch into its lane, with no new work. When it shows a file of your own, read the difference as described above.

## Verification

To confirm it worked, check the work packages:

```bash
spec-kitty agent tasks status --mission <mission>
```

You should see every work package completed in the summary at the end:

```text
Total WPs:           2
Completed:           2 (100.0%)
```

Check that the consolidation record is cleared:

```bash
spec-kitty consolidate --resume --mission <mission>
```

You should see, with exit code 1:

```text
Error: No interrupted merge to resume.
```

Check that the later commits are safe until step 4 is done. The recovery branch still exists, and it points at the moved commit from your refusal:

```bash
git rev-parse recovered-<work-branch>-<tip>
```

## Clean up

Do this once the change from step 4 is on the target branch. Until then the recovery branch is the only place that holds the later commits.

Remove each lane the cleanup reported as `Kept`. The cleanup line names the worktree path; the branch is the lane's work branch from your refusal, or look it up with `git worktree list`:

```bash
git worktree remove <lane-worktree>
git branch -D <lane-branch>
```

Delete the recovery branch:

```bash
git branch -D recovered-<work-branch>-<tip>
```

Git asks for `-D` here because cherry-picked commits get new ids, so git does not see the branch as merged.

## Troubleshooting

### Issue: consolidate says the Mission is not merge-ready

**Symptoms**: `consolidate` stops before the refusal and says the Mission is not merge-ready.

**Cause**: a work package was sent back and is still in progress.

**Solution**: finish its review and get it approved. Run `consolidate` again. The refusal then follows, and the steps of this guide apply.

### Issue: the work branch no longer exists

**Symptoms**: the refusal says `the branch no longer exists` for a work branch.

**Cause**: a lane branch was deleted before the resume.

**Solution**: when the refusal adds `its last recorded tip is ...`, step 1 prints a `git branch` command for that commit as usual. Run it. Do not skip it: the resume in step 3 clears that record. When Spec Kitty holds no record, step 1 prints a warning in place of a command. Find the last commit yourself and put a branch on it before you go on:

```bash
git reflog
git fsck --lost-found
git branch recovered-<work-branch> <commit-you-found>
```

If the branch was renamed and not deleted, the renamed branch still holds its commits, and you can use its tip.

Step 2 is then `git branch <work-branch> <verified-tip>`, which creates the branch again where the landing read it. For a branch without a recorded tip, step 4 prints `(no listing for <work-branch>: list from the branch you put on its last tip)` in place of a command. Run the step-4 listing with the name of the branch you created.

### Issue: a different error stops the run before this refusal

**Symptoms**: `consolidate` stops with a sparse-checkout preflight error, or with `Missing mission branch`.

**Cause**: a lane was renamed inside its own worktree, or the Mission branch was deleted. Both are caught by earlier checks.

**Solution**: rename the lane back. For a missing Mission branch, run the `git branch` command that error prints. Then run `consolidate` again.

### Issue: the branch was rewound or rewritten, not extended

**Symptoms**: the work branch is now at an older commit or at a rewritten one. The refusal is the same.

**Solution**: follow the same four steps. The listing in step 4 shows the commits the recovery branch holds beyond the verified commit, and the comparison shows where it differs from the target. The listing can be empty.

### Issue: a work package is done, but its last approval names a later commit

**Symptoms**: after the route, a reworked work package is recorded `done`, and its last approval names the rework commit, which is not on the target.

**Cause**: this is the record the route leaves. `done` describes the content that landed.

**Solution**: none needed. The rework arrives with the change of step 4.

## How to avoid it

When a `consolidate` run stops after `Reconciliation verified`, resume it before anything else touches a lane or the Mission branch. Do the rework afterwards, as new work.

## See Also

- [Recover from an Interrupted Consolidation](recover-from-interrupted-merge.md#work-moved-after-the-landing-was-verified) covers the other ways a consolidation can stop, and this refusal in short.
- The [CLI reference](../../../api/cli-commands.md) lists `WORK_MOVED_AFTER_VERIFIED_LANDING` with the other consolidation error codes.
