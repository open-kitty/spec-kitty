---
affected_files: []
cycle_number: 3
mission_slug: mission-work-leaves-root-checkout-01MBANT1
reproduction_command:
reviewed_at: '2027-01-02T08:19:18Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP01
---

# WP01 review: changes requested

1. A failed large finalize restored a whole-folder snapshot in the Mission's only checkout: a file another writer added was deleted and an edit lost. Restore only this run's writes there.
2. With the worktree gone, finalize-tasks did not name the command that restores it (FR-017); the remedy was only reachable through planning_lane_target. Refuse early in finalize; drive the test through the command.
3. Two settlement remedies did not run as printed: `git worktree remove` on a plain folder, `git worktree move` without the parent folder.
