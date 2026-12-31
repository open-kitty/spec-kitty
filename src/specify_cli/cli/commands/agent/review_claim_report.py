"""What ``agent action review`` says when it records no claim, or when nobody can approve the review (#8770)."""

from __future__ import annotations

import shlex
from pathlib import Path

from specify_cli.core.subtask_recipe import mark_status_recipe
from specify_cli.status import (
    REVIEW_CLAIM_NOT_SEPARATED,
    actor_full_identity,
    actor_identities_independent,
    get_wp_lane,
    implementer_identities,
    independent_of_implementers,
    judge_review,
    latest_review_claimant,
    read_events,
    read_wp_frontmatter,
    resolve_mission_work,
)

_UNKNOWN = "an unnamed reviewer"
_ANOTHER_REVIEWER = "<tool>::<profile>"


def _shown(identity: str | None) -> str | None:
    return identity.rstrip(":") if identity else None


def held_by(feature_dir: Path, wp_id: str) -> str | None:
    """Who claimed the review of *wp_id*, as ``--agent`` spells it; ``None`` when no claim is on record."""
    return _shown(latest_review_claimant(read_events(feature_dir), wp_id, resolve_mission_work(feature_dir)))


def held_by_another(feature_dir: Path, wp_id: str, actor: object) -> str | None:
    """The reviewer who holds the review of *wp_id* when it is provably not *actor*, else ``None`` (a resume)."""
    holder = latest_review_claimant(read_events(feature_dir), wp_id, resolve_mission_work(feature_dir))
    return _shown(holder) if actor_identities_independent(holder, actor_full_identity(actor)) else None


def report_unapprovable_review(*, feature_dir: Path, wp_file: Path, repo_root: Path, mission_slug: str, wp_id: str, actor: object) -> bool:
    """Say when nobody can approve the review under way, with the commands that start it again; whether it said so.

    That is the case once the implementer has claimed the review: the ``review-independent`` guard
    counts every claim since the work last restarted, so no takeover would help.
    """
    work = resolve_mission_work(feature_dir)
    events = [event for event in read_events(feature_dir) if event.wp_id == wp_id]
    standing = judge_review(work, events, str(get_wp_lane(feature_dir, wp_id)), actor)
    if standing.finding is None or standing.anyone:
        return False
    print(f"⚠️  {REVIEW_CLAIM_NOT_SEPARATED}: nobody can approve {wp_id} in this review, held by {held_by(feature_dir, wp_id) or _UNKNOWN}.")
    print(f"  An approval is refused: {standing.finding}.")
    if standing.restart is None:
        print("  This Mission's lifecycle declares no move that starts the review again. Ask the operator how to continue.")
        return True

    from specify_cli.cli.commands.agent.workflow_executor import write_prompt_to_file  # noqa: PLC0415 -- that module imports this one

    reason = f"No change is asked for. The review of {wp_id} starts again, because nobody could approve it as it was recorded.\n"
    reason_file = write_prompt_to_file("restart-review", mission_slug, wp_id, reason, repo_root=repo_root)
    implementers = implementer_identities(events, wp_id, work)
    implementer = _shown(implementers[0] if implementers else None) or "<implementer>"
    asking = actor_full_identity(actor)
    reviewer = (_shown(asking) if independent_of_implementers(implementers, asking) else None) or _ANOTHER_REVIEWER
    subtasks = [str(item) for item in read_wp_frontmatter(wp_file)[0].subtasks]
    move = f"spec-kitty agent tasks move-task {wp_id} --mission {mission_slug} --to"
    commands = [
        f"{move} {standing.restart} --review-feedback-file {shlex.quote(str(reason_file))} --agent {_shown(asking) or reviewer}"
        ' --force --note "Start the review again"',
        f"spec-kitty agent action implement {wp_id} --mission {mission_slug} --agent {implementer}",
        *([mark_status_recipe(subtasks, wp_id=wp_id, mission_slug=mission_slug)] if subtasks else []),
        f'{move} {work.hand_in_target()} --agent {implementer} --note "Ready for review"',
        f"spec-kitty agent action review {wp_id} --mission {mission_slug} --agent {reviewer}",
    ]
    print("  Start the review again. The work is kept; run these in order:")
    for command in commands:
        print(f"    {command}")
    return True
