---
affected_files: []
cycle_number: 1
mission_slug: mission-work-leaves-root-checkout-01MBANT1
reproduction_command:
reviewed_at: '2027-01-02T10:05:51Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP03
---

**Review of WP03 and the WP02 fixes: changes requested**

1. A commit made in the worktree after the landing was left behind with exit 0; the root checkout layout refuses with COORD_MOVED_AFTER_LANDING. The tool's own advice to commit led there.
2. Files git ignores were deleted with the worktree and never named.
3. Every failed Mission lookup read every branch (1.6 s here).
4. A landing known only from a remote without an owner got two contradicting answers.
5. A locked worktree ended in a traceback.
