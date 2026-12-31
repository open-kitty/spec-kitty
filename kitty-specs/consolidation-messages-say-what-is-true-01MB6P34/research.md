# Discovery: two inaccurate consolidation messages (#8825 items 1 and 3)

Source: issue open-kitty/spec-kitty#8825 and its comment, the code on `main` at `d7279ea20f` (4.0.0rc11),
and logs of earlier runs kept outside the repository (Departure II evidence, 31 December 2026). This work is
not for 4.0.0 final.

## Evidence

### Item 1: the `Kept` lane line

As users saw it (released rc11 build, `lanes_with_coord`, a lane reworked after its landing was verified):

```text
  Kept      lane-a  WORKTREE_TIP_MOVED  <worktree> moved after its tip was validated (now at 65c3bae8559e on refs/heads/<lane branch>).
            Remedy: <worktree> moved after its tip 25bffd86998f was proven landed. Nothing was removed., then run: spec-kitty doctor workspaces --prune
```

Read in the code:

- `consolidation/lane_cleanup.py::_render_outcome` prints `Remedy: {remedy}, then run: {command}`. For a lane
  the destructive guard refused, `remedy` is the guard's `remediation`, and
  `git/destructive_guard.py::_refuse` ends every one of those with the sentence `Nothing was removed.`
  So the garbled join `removed., then run:` appears for **every** guard refusal that keeps a lane, not only
  for `WORKTREE_TIP_MOVED`. The earlier logs show it for `NOT_LANDED_ON_NAMED_REMOTE` too.
- For `WORKTREE_TIP_MOVED` the "remedy" is not a remedy: it repeats the detail (the worktree moved) and
  names no action.
- The command that follows is the backstop `spec-kitty doctor workspaces --prune`
  (`lane_cleanup.BACKSTOP_COMMAND`). `workspace/landed_worktrees.py` proves a worktree landed against
  `<remote>/<primary branch>` (default remote `origin`). In a project with no remote that ref does not exist,
  every worktree is `unproven` and nothing is removed. With a remote, a lane that moved after its landing
  holds commits that are not on the remote primary branch, so it is not removed either, until those commits
  land there. For this code the backstop therefore does nothing at the moment it is printed.

### Item 3: `COORD_MOVED_AFTER_LANDING`

As a user saw it (`single_branch`, a commit made on the Mission branch after the landing was verified and
before `consolidate --resume`):

```text
Error: coordination teardown incomplete: mission branch '<branch>' moved to 7d06c9b0108c while teardown was
deleting it (it was at 5dfb569212d8; a commit landed during teardown); it was NOT deleted. Review the
commit(s) with `git log 5dfb569212d8..<branch>`; if they belong on the target, land them there, then delete
the branch yourself. Error code: COORD_MOVED_AFTER_LANDING.
```

Read in the code (`consolidation/phase_teardown.py`):

- `_tip_moved_teardown_error` has two texts. The one for a Mission **without** a coordination topology is
  raised from `_delete_mission_branch(run, rollback.expected_tips(run.state).get(<mission branch>))`
  (#8746): the compare-and-swap tip is the one the **record** holds for the landing. On a resume that tip
  was recorded by an earlier run, so the later commit can have been made at any time since, hours before the
  resume. "while teardown was deleting it" and "a commit landed during teardown" are then false.
- The text for a **coordination** Mission compares against a tip read in the same teardown phase
  (`approved_tip`, from the gate or read just before the worktree is removed). There "a commit landed during
  teardown" describes what the code can know. Its remedy (`consolidate --resume` projects the late commits)
  is a different route and is not part of the issue item.

## Decisions

1. **Fix the join in the renderer, once.** The garble comes from how `_render_outcome` joins two texts, so
   the correction belongs there and covers every `Kept` code. Rationale: one owner for the line's shape
   (DIRECTIVE_044, single canonical authority); correcting only the `WORKTREE_TIP_MOVED` wording would leave
   the same defect on the other guard codes.
2. **Give `WORKTREE_TIP_MOVED` a remedy of its own** in `lane_cleanup.py`, where the other lane-specific
   remedies are composed (`_proof_unavailable_remedy` is the precedent, "a remedy whose commands run as
   printed", #7325): say that the lane holds commits made after the landing, how to list them, and how to
   remove the lane once they are dealt with. No `doctor workspaces --prune` on this line.
3. **Correct only the non-coordination `COORD_MOVED_AFTER_LANDING` text.** State what the code knows: the
   branch is not at the tip recorded for the landing and holds later commits. Do not say when they were made.
   The coordination text stays.
4. **Leave the guard's `remediation` texts and the backstop constant alone.** `doctor workspaces --prune`
   and `accept` read the same guard texts; changing them is a wider change than these two items.

## Open questions for specify and plan

- Q1. Exact commands of the `WORKTREE_TIP_MOVED` remedy. They must be run as printed in a scratch project
  before the text is settled (a moved lane with a clean worktree: `git log <tip>..<branch>`,
  `git worktree remove <path>`, `git branch -D <branch>`).
- Q2. Which existing tests assert these texts. Known so far:
  `tests/consolidation/test_lane_remover_proof_unavailable_7325.py` compares the whole remedy line with
  `", then run: "`. Tests that pin the old wording are re-pinned only where the wording is the guarantee
  (DIRECTIVE_056, DIRECTIVE_041).
- Q3. Whether any guide quotes the old texts
  (`docs/guides/how-to/recovery/recover-from-interrupted-merge.md` is the likely one).

## Seen and not taken up

- The other guard codes on a `Kept` line (`NOT_LANDED_ON_NAMED_REMOTE` and others) still name the prune
  backstop, which also does nothing without a remote. The issue item names `WORKTREE_TIP_MOVED` only.
- `COORD_MOVED_AFTER_LANDING` on a Mission without a coordination topology is printed after the prefix
  `coordination teardown incomplete:`, although such a Mission has no coordination branch.
- Items 2 and 4 to 10 of #8825 are untouched.
