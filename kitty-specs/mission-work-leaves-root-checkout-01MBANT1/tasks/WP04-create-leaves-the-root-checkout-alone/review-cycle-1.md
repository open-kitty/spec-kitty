---
affected_files: []
cycle_number: 1
mission_slug: mission-work-leaves-root-checkout-01MBANT1
reproduction_command:
reviewed_at: '2027-01-02T12:28:07Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP04
---

# WP04 review, cycle 1: changes needed

- B1 (blocking, FR-013/SC-001): `accept` judges the root checkout for a default Mission settled with lanes. It refuses on the user's branch and edits, and accepts with uncommitted work in the Mission's worktree. Add the large journey with the root on the user's branch.
- S1: after `mission reopen`, a kept worktree's old copy sends writes to the landed branch.
- S2: discarding a large Mission with uncommitted files ends in a traceback that advises `consolidate --resume`; a clean one logs a traceback from the retrospective.
- S3: ignored files in a large Mission's worktree are deleted without being named, by `consolidate` and by a discard.
- S4: `mission current|reopen|follow-up`, `doctor identity|topology` and `retrospect create` do not name the command that restores a missing worktree.
- N1: accept advises `doctor workspaces --prune` for the Mission's own worktree, which the prune never removes.
- N3: a kept branch after a failed create is not named.
- N4: the undo of a failed create sweeps every new Mission branch and restores the root checkout, also over what others did meanwhile.
- N2, N5: optional.
