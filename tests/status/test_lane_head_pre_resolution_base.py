"""#8392: a recorded pre-resolution base opens the claiming work package's review window.

When ``implement``'s dependency self-heal refuses and asks the operator to merge, resolve and
commit by hand, it records the lane's pre-merge head as that work package's pre-resolution base
(``pre_resolution_base_ref``). The claim re-run afterwards opens the work package's window there, so its
review covers the resolution (Operator ruling on #8392, 21 Dec 2026). ``lane_head`` stays the
real lane head. A record for another work package, or one the lane no longer reaches, changes
nothing.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.consolidation.wp_attribution import first_governed_open_stamp
from specify_cli.lanes.branch_naming import lane_branch_name
from specify_cli.status import LANE_HEAD_KEY, WP_WINDOW_KEY, TransitionRequest, clear_pre_resolution_base, pre_resolution_base_ref
from specify_cli.status.emit import emit_status_transition, emit_status_transition_batch
from specify_cli.status.lane_head import LaneHeadReading, read_lane_head
from tests._support.status_seed import start_ledger
from tests.integration.coord_topology_fixture import FlatTopologyContext, _git, build_flat_topology_mission
from tests.status.conftest import seed_wp_to_planned
from tests._support.standing import foundation_work_states

pytestmark = [pytest.mark.fast, pytest.mark.git_repo]

_WP = "WP01"


@pytest.fixture
def flat_mission(tmp_path: Path) -> FlatTopologyContext:
    ctx = build_flat_topology_mission(tmp_path, topology="lanes")
    _git(ctx.repo, "rm", "-q", "--", str(ctx.status_events_path.relative_to(ctx.repo)))
    _git(ctx.repo, "commit", "-qm", "test: start WP01 with no status log")
    start_ledger(ctx.primary_feature_dir)
    return ctx


@pytest.fixture
def lane(flat_mission: FlatTopologyContext, tmp_path: Path) -> tuple[Path, str, str]:
    """``(lane worktree, lane branch, pre-resolution base)``; the head is one resolution commit past the base."""
    branch = lane_branch_name(flat_mission.slug, "lane-a", target_branch="main")
    worktree = tmp_path / "lane-worktree"
    _git(flat_mission.repo, "worktree", "add", "-q", "-b", branch, str(worktree), "main")
    base = _git(worktree, "rev-parse", "HEAD")
    _commit(worktree, "caps.md", "caps re-measured on the merged dependency tree")
    return worktree, branch, base


def _commit(worktree: Path, name: str, text: str) -> str:
    (worktree / name).write_text(f"{text}\n", encoding="utf-8")
    _git(worktree, "add", "-A")
    _git(worktree, "commit", "-q", "-m", f"commit {name}")
    return _git(worktree, "rev-parse", "HEAD")


def _reading(ctx: FlatTopologyContext, wp_id: str = _WP) -> LaneHeadReading:
    return read_lane_head(repo_root=ctx.repo, mission_slug=ctx.slug, wp_id=wp_id)


def _request(ctx: FlatTopologyContext, to_lane: str, *, workspace_context: str | None = None) -> TransitionRequest:
    return TransitionRequest(
        feature_dir=ctx.primary_feature_dir,
        mission_slug=ctx.slug,
        wp_id=_WP,
        to_lane=to_lane,
        actor="pre-resolution-base-tester",
        repo_root=ctx.repo,
        workspace_context=workspace_context,
    )


def test_the_claim_opens_the_window_at_the_recorded_base_and_stamps_the_real_head(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    worktree, branch, base = lane
    head = _git(worktree, "rev-parse", "HEAD")
    _git(flat_mission.repo, "update-ref", pre_resolution_base_ref(branch, _WP), base)
    seed_wp_to_planned(flat_mission.primary_feature_dir, _WP, slug=flat_mission.slug)

    single = emit_status_transition(_request(flat_mission, "claimed"))
    batch = emit_status_transition_batch([_request(flat_mission, "in_progress", workspace_context="worktree:/x")])

    for event in (single, *batch):
        assert event.policy_metadata is not None
        assert event.policy_metadata[LANE_HEAD_KEY] == head
    # The cycle's opener opens at the recorded base; a later move of the same cycle records the head,
    # and the selector keeps the earliest open of the cycle.
    assert single.policy_metadata is not None and single.policy_metadata[WP_WINDOW_KEY]["open_sha"] == base
    assert batch[0].policy_metadata is not None and batch[0].policy_metadata[WP_WINDOW_KEY]["open_sha"] == head
    # The lane's own base (the authorship and closed-world anchor) follows the recorded window open.
    assert first_governed_open_stamp([single, *batch], frozenset({_WP}), states=foundation_work_states()) == base


def test_without_a_record_the_window_opens_at_the_lane_head(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    worktree, _branch, _base = lane
    head = _git(worktree, "rev-parse", "HEAD")
    seed_wp_to_planned(flat_mission.primary_feature_dir, _WP, slug=flat_mission.slug)

    event = emit_status_transition(_request(flat_mission, "claimed"))

    assert event.policy_metadata is not None
    assert event.policy_metadata[WP_WINDOW_KEY]["open_sha"] == head
    assert first_governed_open_stamp([event], frozenset({_WP}), states=foundation_work_states()) == head


def test_a_record_for_another_work_package_is_ignored(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    _worktree, branch, base = lane
    _git(flat_mission.repo, "update-ref", pre_resolution_base_ref(branch, "WP02"), base)

    assert _reading(flat_mission).pre_resolution_base_sha is None


def test_a_record_the_lane_does_not_reach_or_at_the_head_is_ignored(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str], tmp_path: Path) -> None:
    worktree, branch, _base = lane
    side = tmp_path / "side"
    _git(flat_mission.repo, "worktree", "add", "-q", "-b", "side", str(side), "main")
    off_lane = _commit(side, "other.md", "not on the lane")
    _git(flat_mission.repo, "update-ref", pre_resolution_base_ref(branch, _WP), off_lane)
    assert _reading(flat_mission).pre_resolution_base_sha is None

    _git(flat_mission.repo, "update-ref", pre_resolution_base_ref(branch, _WP), _git(worktree, "rev-parse", "HEAD"))
    assert _reading(flat_mission).pre_resolution_base_sha is None


@pytest.mark.parametrize(("sha", "base"), [(None, "a" * 40), ("a" * 40, "a" * 40), ("a" * 40, "")])
def test_the_pre_resolution_base_is_valid_only_beside_a_distinct_sha(sha: str | None, base: str) -> None:
    applicable = sha is not None
    with pytest.raises(ValueError, match="pre_resolution_base_sha"):
        LaneHeadReading(sha=sha, applicable=applicable, cause=None, pre_resolution_base_sha=base)


def _force_planned(ctx: FlatTopologyContext) -> None:
    emit_status_transition(
        TransitionRequest(
            feature_dir=ctx.primary_feature_dir,
            mission_slug=ctx.slug,
            wp_id=_WP,
            to_lane="planned",
            actor="operator",
            repo_root=ctx.repo,
            force=True,
            reason="rewind to planned (a new window cycle)",
        )
    )


def test_a_later_cycle_opens_at_the_lane_head_not_at_an_old_record(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    """Review of #8438, finding 1: a record belongs to the cycle the self-heal asked for, never to a later one.

    The record stays (the shells alone do not consume it), WP01 is rewound to ``planned`` from a
    non-review lane, which starts a new window cycle, two commits land, and WP01 is claimed again:
    the new opener opens at the lane head, so tier 2 still judges those commits.
    """
    worktree, branch, base = lane
    _git(flat_mission.repo, "update-ref", pre_resolution_base_ref(branch, _WP), base)
    seed_wp_to_planned(flat_mission.primary_feature_dir, _WP, slug=flat_mission.slug)
    first = emit_status_transition_batch([_request(flat_mission, "claimed"), _request(flat_mission, "in_progress", workspace_context="worktree:/x")])
    assert first[0].policy_metadata is not None and first[0].policy_metadata[WP_WINDOW_KEY]["open_sha"] == base

    _force_planned(flat_mission)
    _commit(worktree, "later-1.md", "after the rewind")
    head = _commit(worktree, "later-2.md", "after the rewind, again")
    again = emit_status_transition(_request(flat_mission, "claimed"))

    assert again.policy_metadata is not None
    assert again.policy_metadata[WP_WINDOW_KEY]["open_sha"] == head


def test_a_move_that_opens_no_window_does_not_read_the_record(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    """Review of #8438, finding 4: only a window-opening move asks for the recorded base."""
    _worktree, branch, base = lane
    _git(flat_mission.repo, "update-ref", pre_resolution_base_ref(branch, _WP), base)

    assert read_lane_head(repo_root=flat_mission.repo, mission_slug=flat_mission.slug, wp_id=_WP).pre_resolution_base_sha is None
    assert read_lane_head(repo_root=flat_mission.repo, mission_slug=flat_mission.slug, wp_id=_WP, window_opening=True).pre_resolution_base_sha == base


def test_clearing_removes_the_record(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    """Review of #8438, finding 1: the record is consumed after the claim and cleared at a terminal lane."""
    _worktree, branch, base = lane
    ref = pre_resolution_base_ref(branch, _WP)
    _git(flat_mission.repo, "update-ref", ref, base)

    clear_pre_resolution_base(flat_mission.repo, flat_mission.slug, _WP)

    assert subprocess.run(["git", "-C", str(flat_mission.repo), "rev-parse", "--verify", "--quiet", ref], capture_output=True, check=False).returncode != 0
