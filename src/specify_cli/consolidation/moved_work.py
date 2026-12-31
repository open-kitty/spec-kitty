"""A resume never finishes a verified landing that Mission work moved past (#8746).

The reconciliation PASS proves the target against the claim read before that run's first
mutation: the work branches as they were then. A resume that finds the PASS still standing
skips lane merging and the content check and only finishes what follows the landing
(recording the work packages as landed, the cleanup). A work branch that gained commits
since holds work that landing never saw, so finishing it would record that work as landed
and could remove the branch that holds it.

This check runs once the Mission is known to be ready (every work package accepted or already
landed) and before anything is recorded or removed, and refuses with
``WORK_MOVED_AFTER_VERIFIED_LANDING``. It reads the record alone for the verified tips, so
a record an earlier release wrote is covered. The landing itself is kept (ADR
``2026-09-19-1``: a verified landing is never rolled back) and Spec Kitty does not land the
later commits: the refusal prints the manual route.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.markup import escape

from specify_cli.cli.console import console
from specify_cli.consolidation import rollback
from specify_cli.consolidation.bookkeeping_projection import _resolve_ref_sha
from specify_cli.consolidation.done_bookkeeping import current_wp_rows
from specify_cli.consolidation.lane_cleanup import cleanup_expected_tips
from specify_cli.consolidation.run_state import _is_coord_topology_mission, _MergeRunState, landing_verified_for_resume
from specify_cli.consolidation.state import ConsolidationState
from specify_cli.git.destructive_guard import shell_command
from specify_cli.git.ref_advance import RefAdvanceError, worktrees_with_branch_checked_out
from specify_cli.lanes.compute import lane_created_branch
from specify_cli.lanes.lane_tip import LANE_TIP_REF_PREFIX
from specify_cli.status import StoreError, has_ended

if TYPE_CHECKING:
    from specify_cli.lanes.models import LanesManifest

__all__ = ["WORK_MOVED_AFTER_VERIFIED_LANDING", "MovedWork", "refuse_work_moved_after_verified_landing", "work_moved_since_verified_landing"]

WORK_MOVED_AFTER_VERIFIED_LANDING = "WORK_MOVED_AFTER_VERIFIED_LANDING"

_MISSION_BRANCH_PREFIX = "kitty/mission-"


@dataclass(frozen=True)
class MovedWork:
    """A Mission work branch that is no longer where the verified landing read it.

    For a branch that is ``gone``, ``live_tip`` is its recorded work tip (``refs/spec-kitty/lane-tip/<branch>``)
    when that names a commit other than the verified tip, and empty when nothing says what the branch last held.
    """

    branch: str
    verified_tip: str
    live_tip: str
    gone: bool = False


def work_moved_since_verified_landing(
    main_repo: Path,
    state: ConsolidationState,
    lanes_manifest: LanesManifest,
    undelivered_wp_ids: frozenset[str],
    *,
    has_coordination_branch: bool,
) -> tuple[MovedWork, ...]:
    """The work branches of work packages not yet recorded as ended whose tip is not the one the verified landing read.

    The verified tips come from the record: a lane branch's snapshot tip, advanced over the run's own
    auto-rebase (the tip the lane cleanup already compares against), and, on a Mission without a
    coordination branch, the Mission branch's recorded tip (the tip its delete compares against). A lane
    whose work packages have all ended is not read: its landing is recorded, and a later commit on it is
    new work the cleanup keeps. A branch that no longer exists counts as moved until the cleanup has started:
    what it held beyond the verified tip is unknown. The tool removes a lane branch only after the cleanup
    started, and the Mission branch only after every work package was recorded (so nothing is undelivered
    and this function is not reached); a branch missing here was removed or renamed by hand.
    """
    if not undelivered_wp_ids:
        return ()
    lane_tips = cleanup_expected_tips(state.pre_mutation_refs, state.lane_rebase_moves)
    verified: dict[str, str] = {}
    for lane in lanes_manifest.lanes:
        branch = lane_created_branch(lanes_manifest, lane.lane_id)
        if branch in state.snapshot_lane_branches and branch in lane_tips and undelivered_wp_ids.intersection(lane.wp_ids):
            verified[branch] = lane_tips[branch]
    mission_branch = lanes_manifest.mission_branch
    if not has_coordination_branch and mission_branch != state.target_branch and mission_branch in state.pre_mutation_refs:
        verified[mission_branch] = rollback.expected_tips(state).get(mission_branch, state.pre_mutation_refs[mission_branch])
    moved = []
    for branch, tip in verified.items():
        live = _resolve_ref_sha(main_repo, f"refs/heads/{branch}")
        if not live and not state.cleanup_started:
            recorded = _resolve_ref_sha(main_repo, f"{LANE_TIP_REF_PREFIX}{branch}")
            moved.append(MovedWork(branch, tip, recorded if recorded != tip else "", gone=True))
        elif live and live != tip:
            moved.append(MovedWork(branch, tip, live))
    return tuple(moved)


def refuse_work_moved_after_verified_landing(run: _MergeRunState) -> None:
    """Refuse (exit 1) a resume whose verified landing does not hold the work its branches hold now.

    Runs after the readiness check (so the advice to get every work package accepted comes first) and
    before the claim, the recording of any work package and every delete. A run that is not a resume, or
    one whose landing is not verified for the target as it stands, has nothing to check: it takes the full
    phase list, which judges the branches as they are.
    """
    state = run.state
    if not run.is_resume or not state.pre_mutation_refs or not landing_verified_for_resume(run.main_repo, state):
        return
    target = state.target_branch
    try:
        rows = current_wp_rows(run.main_repo, run.mission_slug)
    except StoreError as exc:
        console.print(
            f"\n[red]Error:[/red] Consolidation refused: the landing on {escape(target)} is verified, but the status of its work packages "
            "could not be read, so it cannot be established which of them that landing still has to record. Nothing was recorded or removed.",
            soft_wrap=True,
        )
        console.print(str(exc), markup=False, soft_wrap=True)
        console.print(
            f"Run this again once the status can be read: {shell_command('spec-kitty', 'consolidate', '--resume', '--mission', run.mission_slug)}",
            markup=False,
            soft_wrap=True,
        )
        raise typer.Exit(1) from exc
    undelivered = frozenset(wp_id for wp_id in run.all_wp_ids if not has_ended(rows.get(wp_id)))
    moved = work_moved_since_verified_landing(run.main_repo, state, run.lanes_manifest, undelivered, has_coordination_branch=_is_coord_topology_mission(run))
    if not moved:
        return
    console.print(
        f"\n[red]Error:[/red] Consolidation refused: a work branch is not where the landing on {escape(target)} read it when it was verified, "
        "so that landing may not hold what the branch holds now.",
        soft_wrap=True,
    )
    for line in _refusal_lines(run.main_repo, run.mission_slug, target, moved):
        console.print(line, markup=False, soft_wrap=True)
    raise typer.Exit(1)


def _recovery_branch(item: MovedWork) -> str:
    """A branch name for the moved tip; the tip is part of it, so a later refusal for a newer tip never collides with it."""
    return f"recovered-{item.branch.removeprefix(_MISSION_BRANCH_PREFIX).replace('/', '-')}-{item.live_tip[:8]}"


def _reset_commands(main_repo: Path, target: str, item: MovedWork) -> list[str]:
    """The commands that put the branch back at its verified tip, by where it is checked out.

    In a lane or other linked checkout: a reset there. In the repository root checkout (a Mission that
    works on its own branch there): switch that checkout to the target first, where the landing is and
    where the resume finishes cleanly, then move the ref; when another checkout already holds the target,
    git refuses both, so the reset is done in place. Checked out nowhere: move the ref. Gone: create it again.
    """
    if item.gone:
        recreate: str = shell_command("git", "branch", item.branch, item.verified_tip)
        return [recreate]
    try:
        checkouts = worktrees_with_branch_checked_out(main_repo, item.branch)
    except RefAdvanceError:
        checkouts = []
    move_ref: str = shell_command("git", "branch", "-f", item.branch, item.verified_tip)
    if not checkouts:
        return [move_ref]
    if checkouts[0].resolve() == main_repo.resolve():
        if _checked_out_elsewhere(main_repo, target):
            in_place: str = shell_command("git", "reset", "--keep", item.verified_tip)
            return [in_place]
        switch: str = shell_command("git", "switch", target)
        return [switch, move_ref]
    reset: str = shell_command("git", "-C", str(checkouts[0]), "reset", "--keep", item.verified_tip)
    return [reset]


def _checked_out_elsewhere(main_repo: Path, branch: str) -> bool:
    """Whether a checkout other than the repository root holds ``branch`` (unreadable: no, the stock route is printed)."""
    try:
        checkouts = worktrees_with_branch_checked_out(main_repo, branch)
    except RefAdvanceError:
        return False
    return any(checkout.resolve() != main_repo.resolve() for checkout in checkouts)


def _moved_line(item: MovedWork) -> str:
    if not item.gone:
        return f"  {item.branch}: verified at {item.verified_tip[:12]}, now at {item.live_tip[:12]}"
    last = f" (its last recorded tip is {item.live_tip[:12]})" if item.live_tip else ""
    return f"  {item.branch}: verified at {item.verified_tip[:12]}, the branch no longer exists{last}"


def _keep_line(item: MovedWork) -> str:
    """Step 1 for one branch: a branch on the moved tip, or, when nothing records the tip of a branch that is gone, a warning."""
    if not item.live_tip:
        return (
            f"       ({item.branch} no longer exists and Spec Kitty holds no record of its last tip. If it was renamed, the renamed branch "
            "holds its commits. If it was deleted, find its last tip yourself (git reflog, git fsck --lost-found) and put a branch on it "
            "before you go on: step 3 does not keep it.)"
        )
    return f"       {shell_command('git', 'branch', _recovery_branch(item), item.live_tip)}"


def _refusal_lines(main_repo: Path, mission_slug: str, target: str, moved: Sequence[MovedWork]) -> list[str]:
    """The refusal below its headline: what moved, what was left alone, and the manual route (each command runs as printed)."""
    lines = [_moved_line(item) for item in moved]
    lines += [
        "This run recorded no work package as landed and removed no branch or worktree.",
        "",
        f"The verified landing stays on {target}: Spec Kitty never rolls a verified landing back, and it cannot add later commits to one.",
        "It does not land the later commits for you. The route is manual git, run from the repository root:",
        "  1. Keep the later commits on a branch of their own (if this fails for any reason other than that branch already existing "
        "from an earlier attempt, stop: step 2 would leave them on no branch):",
    ]
    lines += [_keep_line(item) for item in moved]
    lines.append("  2. Put each work branch back at its verified tip (git keeps an uncommitted edit, or stops rather than overwrite it):")
    lines += [f"       {command}" for item in moved for command in _reset_commands(main_repo, target, item)]
    lines += [
        "  3. Finish the verified landing. It records the work packages as landed for the content that landed, not for the later commits:",
        f"       {shell_command('spec-kitty', 'consolidate', '--resume', '--mission', mission_slug)}",
        "     If its cleanup reports a lane as Kept, remove that lane's worktree and branch yourself afterwards.",
        f"  4. Land the later commits as a new change on {target}, through your normal review route. "
        "The non-merge commits made on each branch (a merge you made yourself is not listed):",
    ]
    for item in moved:
        if not item.live_tip:
            lines.append(f"       (no listing for {item.branch}: list from the branch you put on its last tip)")
            continue
        commits = f"{item.verified_tip[:12]}..{_recovery_branch(item)}"
        lines.append(f"       {shell_command('git', 'log', '--oneline', '--first-parent', '--no-merges', commits)}")
    lines += [
        "     Cherry-pick the ones that change your work onto a branch from the target; a merge of the old work branch conflicts with a squash landing.",
        f"Error code: {WORK_MOVED_AFTER_VERIFIED_LANDING}.",
    ]
    return lines
