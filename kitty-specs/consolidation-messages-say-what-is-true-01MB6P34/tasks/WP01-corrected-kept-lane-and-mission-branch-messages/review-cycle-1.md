---
affected_files: []
cycle_number: 1
mission_slug: consolidation-messages-say-what-is-true-01MB6P34
reproduction_command:
reviewed_at: '2026-12-31T19:12:03Z'
reviewer_agent: claude-reviewer::reviewer-renata
wp_id: WP01
---

# Review of WP01, cycle 1: changes requested

Reviewer: `claude-reviewer`, profile `reviewer-renata`. Range `ee00c5476adf..c9536005af0e`.
One defect needs rework (Issue 1). Issue 2 is a reconciliation of the spec, not of the code. The rest
was verified and stands; do not rework it.

## Issue 1 (blocking): the new remedy's first sentence is false for a worktree that left its branch at the proven tip

`src/specify_cli/consolidation/lane_cleanup.py`, `_tip_moved_remedy` (line 810):
`"The worktree is not at {tip[:12]}, the tip that was proven landed."`

`_assert_worktree_at_tip` refuses when `HEAD` is not the proven tip **or** is not on the lane's branch.
In the second case `HEAD` can be exactly the proven tip. Rendered with this branch's sources, a landed
lane after `git checkout --detach` (the fixture of the test's own `a detached worktree` case):

```text
  Kept      lane-a  WORKTREE_TIP_MOVED  <worktree> moved after its tip was validated (now at 315f003a56aa on a detached HEAD).
            Remedy: The worktree is not at 315f003a56aa, the tip that was proven landed. List what it holds ...
```

Two adjacent lines say "now at 315f003a56aa" and "is not at 315f003a56aa". The same happens for a
worktree switched to another branch that points at the tip. The WP names this case ("The remedy must
be true in both cases"; risk: "word it from what the guard knows"), the spec's Edge Cases name it
("the remedy stays true"), and the function's docstring claims the remedy "asserts nothing about it".
A Mission whose purpose is that these messages say what is true cannot add a sentence that is false in
a case it listed.

How to fix: text only. Say what the guard knows: the worktree is no longer on its lane branch at that
tip (for example "The worktree is no longer on `<branch>` at `<tip>`, the tip that was proven
landed."; the wording is yours). Bring the docstring and the first changelog bullet ("says the worktree
is not at the tip that was proven landed") in line. Everything after the first sentence was run in six
situations (later commit, detached at the tip, switched to another branch with a commit, rewound lane
branch, a path with a space, later commit plus an uncommitted change) and is true and works as printed;
leave it.

Do **not** add a test that pins the new sentence. The parametrized test already runs the commands in
the detached case; the sentence is prose and a string assertion on it would be the disproportionate
kind (DIRECTIVE_056, NFR-002). Re-render the detached case once and put the two lines in the history
note.

## Issue 2 (reconcile the spec; the code is right): FR-004 asks for a statement the tool cannot make

`spec.md` FR-004, User Story 2 scenario 1 and the WP's objective 3 require the message to say that the
Mission branch "holds later commits". The implemented text (`phase_teardown.py` lines 231-233) says the
branch "moved to <sha> after its tip <sha> was recorded for the landing ... commits made after that tip
are not part of the landing". I read that as true in every case the compare-and-swap can refuse,
including a rewound branch, where "holds later commits" would be false; it is also what the spec's own
Rule and SC-002 ask. So the departure is the right one, but it must not stay silent: amend FR-004,
the scenario and the WP objective to the wording that is true (as commit `46839bc02e` did for FR-002),
with a `spec-commit`, so that accept and the mission review do not judge the code against a requirement
it rightly does not meet. `spec.md` is outside this WP's `owned_files`; that edit belongs to whoever
holds the Mission's planning artifacts. Say in the history note who made it.

## Verified, no change wanted

- Red on base: with `lane_cleanup.py` and `phase_teardown.py` at `ee00c5476a` in a scratch worktree
  with its own environment, the 3 new tests and the changed `8746` test fail (4 failed, 13 passed), each
  on the assertion it is written for (the prune backstop on the lane's lines; `.,` in the join;
  "during teardown" in the refusal). On the head: 183 passed over the WP's targeted files, 3 passed for
  the two pins in `tests/coordination/test_projection_teardown.py`; ruff, format and `mypy --strict`
  clean on the touched files.
- C-001 to C-003: the coordination text is byte-identical, nothing under `src/specify_cli/git/` changed,
  `BACKSTOP_COMMAND` is untouched, no code, exit code or outcome changed, and the existing test file
  only gained lines.
- `WORKTREE_TIP_MOVED` is raised only by `_assert_worktree_at_tip`, which only `guarded_landed_removal`
  calls; `MainTodayRemover` uses `guarded_worktree_remove` and `guarded_branch_delete` and cannot raise
  it. Routing in `GuardedLaneRemover` alone is right; the WP text ("both removers") was wrong.
- The out-of-map edit to `tests/consolidation/test_resume_refuses_moved_work_8746.py` is what the WP
  asked for (T003: prefer the real reproduction, record the out-of-map edit) and is accepted: the
  negative assertion is the guarantee FR-004 names, and the listing is run as printed.
- Keeping the opening "mission branch '<b>' moved to <sha>" is fine: it is true, and the existing pin
  did not need editing.
- `git branch -D {shell_command(branch)}`: accepted. `test_never_force_pin` guards that the remover
  never forces a removal; a command printed for the operator does not force one, and the printed text is
  the same as `shell_command("git", "branch", "-D", branch)` would give. Optional: one comment line at
  that f-string naming the pin, so the next reader does not "tidy" it into the pin.

## Remarks (optional, not required for approval)

- `test_a_guard_sentence_and_its_follow_up_command_are_joined_as_two_sentences` takes
  `report.render_lines()[2]` by index and asserts `endswith(". Then run: ...")`. The second assertion
  pins the new wording beyond FR-001; I accept it as the positive control that the command is still
  printed. `BACKSTOP_COMMAND in remedy_line` would hold the same guarantee with less coupling.
- `_delete_mission_branch(run, expected_tips(...).get(branch))`: if the record holds no tip for the
  branch, the tip is read at the delete and a refusal would then say "recorded for the landing" about a
  tip read a moment before. I did not find a route where a landed `single_branch` Mission has no
  recorded tip; noted, not chased.
