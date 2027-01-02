---
affected_files: []
cycle_number: 1
mission_slug: mission-work-leaves-root-checkout-01MBANT1
reproduction_command:
reviewed_at: '2027-01-02T09:05:16Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP02
---

**Review of WP02: changes requested**

1. `implement` (the older command) and `next` did not name the command that restores a missing Mission worktree; a moved worktree got a command that failed.
2. A copy of the Mission merged into the user's branch hid the work package that holds the worktree, so a second one could start.
3. Printed text was false: the branch line named the Mission branch as the target, a "Planning work package" notice appeared, a "worktree copy ignored" note appeared in the Mission's own worktree, and mark-status named the wrong branch.
4. No test covered the pre-review regression gate in the Mission's worktree.
