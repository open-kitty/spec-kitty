"""The work-package frontmatter fields that carry runtime state, not planning content.

Older projects still hold these keys in ``tasks/WP*.md``; the status event log is
their authority. :mod:`specify_cli.analysis_inputs` leaves them out of a prompt's
fingerprint, so runtime churn never makes a recorded analysis stale (#7106).
"""

from __future__ import annotations

# FR-010 members worth naming:
#   - ``shell_pid_created_at``: the PID-reuse baseline written with ``shell_pid``
#     at claim time (now folded into the reduced-snapshot slot).
#   - the ``review_artifact_override_*`` quartet: the exact frontmatter keys the
#     review-override writer emitted, enumerated concretely, never glob-guessed.
#   - ``reviewer_shell_pid``: the reviewer-side claim PID.
#   - ``history`` and ``progress``: retired fields with no reader left (see
#     ``backfill_runtime_state.assert_zero_readers``); old files still carry them.
MUTABLE_FIELDS: frozenset[str] = frozenset(
    {
        "lane",
        "review_status",
        "reviewed_by",
        "review_feedback",
        "progress",
        "shell_pid",
        "assignee",
        "agent",
        "shell_pid_created_at",
        "review_artifact_override_at",
        "review_artifact_override_actor",
        "review_artifact_override_wp_id",
        "review_artifact_override_reason",
        "reviewer_shell_pid",
        "history",
    }
)
