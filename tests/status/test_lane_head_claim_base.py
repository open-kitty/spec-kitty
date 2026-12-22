"""#8392: a recorded pre-resolution base opens the claiming work package's review window.

When ``implement``'s dependency self-heal refuses and asks the operator to merge, resolve and
commit by hand, it records the lane's pre-merge head as that work package's claim base
(``claim_base_ref``). The claim re-run afterwards opens the work package's window there, so its
review covers the resolution (Operator ruling on #8392, 21 Dec 2026). ``lane_head`` stays the
real lane head. A record for another work package, or one the lane no longer reaches, changes
nothing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.consolidation.wp_attribution import first_governed_open_stamp
from specify_cli.lanes.branch_naming import lane_branch_name
from specify_cli.status import LANE_HEAD_KEY, WP_WINDOW_KEY, TransitionRequest, claim_base_ref
from specify_cli.status.emit import emit_status_transition, emit_status_transition_batch
from specify_cli.status.lane_head import LaneHeadReading, read_lane_head
from tests.integration.coord_topology_fixture import FlatTopologyContext, _git, build_flat_topology_mission
from tests.status.conftest import seed_wp_to_planned

pytestmark = [pytest.mark.fast, pytest.mark.git_repo]

_WP = "WP01"


@pytest.fixture
def flat_mission(tmp_path: Path) -> FlatTopologyContext:
    ctx = build_flat_topology_mission(tmp_path, topology="lanes")
    _git(ctx.repo, "rm", "-q", "--", str(ctx.status_events_path.relative_to(ctx.repo)))
    _git(ctx.repo, "commit", "-qm", "test: start WP01 with no status log")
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
        actor="claim-base-tester",
        repo_root=ctx.repo,
        workspace_context=workspace_context,
    )


def test_the_claim_opens_the_window_at_the_recorded_base_and_stamps_the_real_head(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    worktree, branch, base = lane
    head = _git(worktree, "rev-parse", "HEAD")
    _git(flat_mission.repo, "update-ref", claim_base_ref(branch, _WP), base)
    seed_wp_to_planned(flat_mission.primary_feature_dir, _WP, slug=flat_mission.slug)

    single = emit_status_transition(_request(flat_mission, "claimed"))
    batch = emit_status_transition_batch([_request(flat_mission, "in_progress", workspace_context="worktree:/x")])

    for event in (single, *batch):
        assert event.policy_metadata is not None
        assert event.policy_metadata[LANE_HEAD_KEY] == head
        assert event.policy_metadata[WP_WINDOW_KEY]["open_sha"] == base
    # The lane's own base (the authorship and closed-world anchor) follows the recorded window open.
    assert first_governed_open_stamp([single, *batch], frozenset({_WP})) == base


def test_without_a_record_the_window_opens_at_the_lane_head(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    worktree, _branch, _base = lane
    head = _git(worktree, "rev-parse", "HEAD")
    seed_wp_to_planned(flat_mission.primary_feature_dir, _WP, slug=flat_mission.slug)

    event = emit_status_transition(_request(flat_mission, "claimed"))

    assert event.policy_metadata is not None
    assert event.policy_metadata[WP_WINDOW_KEY]["open_sha"] == head
    assert first_governed_open_stamp([event], frozenset({_WP})) == head


def test_a_record_for_another_work_package_is_ignored(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str]) -> None:
    _worktree, branch, base = lane
    _git(flat_mission.repo, "update-ref", claim_base_ref(branch, "WP02"), base)

    assert _reading(flat_mission).claim_base_sha is None


def test_a_record_the_lane_does_not_reach_or_at_the_head_is_ignored(flat_mission: FlatTopologyContext, lane: tuple[Path, str, str], tmp_path: Path) -> None:
    worktree, branch, _base = lane
    side = tmp_path / "side"
    _git(flat_mission.repo, "worktree", "add", "-q", "-b", "side", str(side), "main")
    off_lane = _commit(side, "other.md", "not on the lane")
    _git(flat_mission.repo, "update-ref", claim_base_ref(branch, _WP), off_lane)
    assert _reading(flat_mission).claim_base_sha is None

    _git(flat_mission.repo, "update-ref", claim_base_ref(branch, _WP), _git(worktree, "rev-parse", "HEAD"))
    assert _reading(flat_mission).claim_base_sha is None


@pytest.mark.parametrize(("sha", "claim_base"), [(None, "a" * 40), ("a" * 40, "a" * 40), ("a" * 40, "")])
def test_the_claim_base_is_valid_only_beside_a_distinct_sha(sha: str | None, claim_base: str) -> None:
    applicable = sha is not None
    with pytest.raises(ValueError, match="claim_base_sha"):
        LaneHeadReading(sha=sha, applicable=applicable, cause=None, claim_base_sha=claim_base)
