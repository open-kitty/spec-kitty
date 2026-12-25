"""NFR-007: the lane window check costs O(work packages) history queries, independent of the commit count (WP19).

Measured through the claim ``consolidate`` runs (``build_approved_wp_set``) over a passing one-lane Mission
built through the real status pipeline, by counting the ``git rev-list`` / ``git merge-base`` calls that reach
``specify_cli.consolidation.git_probes.run_command`` (``rev-parse`` does not count) while the claim's
approved-bound check (``_approved_bound_verdict``, the lane window check) runs.

How the budget was re-derived for the claim path (orchestrator-api retirement, WP01): the count used to be
taken on the bound's public door for ``orchestrator-api consolidate-mission``, which called the same
``_approved_bound_verdict`` with the same inputs. Through the claim the whole call is not O(work packages):
the authorship collectors that run after the bound walk the lane's commits, so the claim's total grows with
the commit count (measured 2026-12-25: 40 -> 148 queries for 3 work packages at 2 -> 20 commits each,
70 -> 286 for 6). NFR-007 is a property of the window check, so the count is scoped to the bound's span
inside the claim. Measured there it is 19 queries for 3 work packages and 34 for 6, at 2 and at 20 commits
each, exactly what the retired door measured; that is 5 per added work package, within ``_PER_WP_BUDGET``,
whose derivation is unchanged because the window check's code is unchanged.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from specify_cli.consolidation import approved_bound, git_probes, reconciliation_claim, write_branch_bound
from specify_cli.consolidation.reconciliation import build_approved_wp_set
from specify_cli.lanes.persistence import read_lanes_json
from specify_cli.lanes.worktree_allocator import allocate_lane_worktree
from tests.consolidation import characterization_support as cs
from tests.consolidation.reconciliation_family import setattr_reconciliation_family
from tests.consolidation.resume_frozen_anchors_support import fixture_phase, require
from tests.terminus.canceled_dependency_support import ACTOR, _approve, _commit_in
from tests.terminus.mixed_lane_support import transition

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

#: History queries one more approved work package may add to a passing lane's check (NFR-007):
#: 1 ``on_lane`` merge-base for its chosen open SHA, at most k^2 = 4 topology merge-bases among
#: its cycle's k = 2 recorded openers (claimed, in_progress), 2 window rev-lists (approval stamp
#: and open SHA), and 1 tier-1 stamp merge-base (``_resolve_stamps``).
_PER_WP_BUDGET = 8
_COUNTED = frozenset({"rev-list", "merge-base"})


def one_lane_mission(tmp_path: Path, *, wps: int, commits_per_wp: int) -> cs.ShapeMission:
    """One code lane; *wps* work packages built one after the other: claim, *commits_per_wp* commits, review, approve."""
    wp_ids = tuple(f"WP{index + 1:02d}" for index in range(wps))
    mission, manifest = cs._bootstrap_one_lane_coord(tmp_path, mid8=f"01M6Y9Q{wps % 10}", wps=wp_ids)
    for wp_id in wp_ids:
        tree, branch = allocate_lane_worktree(mission.repo, mission.slug, wp_id, manifest)
        for lane in ("planned", "claimed", "in_progress"):
            transition(mission, wp_id, lane, actor=ACTOR)
        for step in range(commits_per_wp):
            _commit_in(tree, f"src/pkg/{wp_id.lower()}_{step}.py", f"STEP = {step}\n", f"feat({mission.slug}): {wp_id} step {step}")
        _approve(mission, wp_id, reference=f"review-{wp_id}")
        mission.lane_branches[wp_id] = branch
    return cs._from_coord(mission, "coord", subject_wp=wp_ids[-1], window_wps=wp_ids)


def _status_dir(mission: cs.ShapeMission) -> Path:
    logs = [log for log in cs._event_logs(mission.repo) if log.parent != mission.feature_dir]
    return logs[0].parent if logs else mission.feature_dir


def _claim_refusal(mission: cs.ShapeMission) -> str | None:
    """The claim ``consolidate`` builds, with the target's tip as claim base and window base; its refusal text."""
    manifest = read_lanes_json(mission.feature_dir)
    if manifest is None:
        raise RuntimeError("the mission must have a lanes manifest")
    base = cs._git(mission.repo, "rev-parse", mission.target_branch)
    with cs.mission_environment(mission):
        claim = build_approved_wp_set(mission.repo, _status_dir(mission), manifest, coord_base_ref=base, excluded_window_base=base)
    refusal: str | None = claim.refusal
    return refusal


@pytest.fixture
def counter(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """History queries issued while the claim's approved-bound check runs (see the module docstring)."""
    calls: list[str] = []
    in_bound = [False]
    real_run = git_probes.run_command
    real_verdict = reconciliation_claim._approved_bound_verdict

    def _counting(cmd: list[str], *args: Any, **kwargs: Any) -> Any:
        if in_bound[0] and len(cmd) > 1 and cmd[1] in _COUNTED:
            calls.append(cmd[1])
        return real_run(cmd, *args, **kwargs)

    def _verdict(*args: Any, **kwargs: Any) -> Any:
        in_bound[0] = True
        try:
            return real_verdict(*args, **kwargs)
        finally:
            in_bound[0] = False

    monkeypatch.setattr(git_probes, "run_command", _counting)
    setattr_reconciliation_family(monkeypatch, "_approved_bound_verdict", _verdict)
    yield calls


def _cost(mission: cs.ShapeMission, calls: list[str]) -> int:
    calls.clear()
    refusal = _claim_refusal(mission)
    require(refusal is None, f"the measured lane must pass:\n{refusal}")
    require(bool(calls), "non-vacuity: the claim must run the approved-bound check")
    return len(calls)


def _built(tmp_path: Path, *, wps: int, commits_per_wp: int) -> cs.ShapeMission:
    with fixture_phase():
        mission = one_lane_mission(tmp_path / f"w{wps}c{commits_per_wp}", wps=wps, commits_per_wp=commits_per_wp)
    for wp_id in mission.window_wps:
        openers = [event for event in cs._events(mission) if cs._is_opening(event, wp_id)]
        require(all((event.get("policy_metadata") or {}).get("wp_window", {}).get("open_sha") for event in openers), f"{wp_id} must record its window")
    return mission


@pytest.mark.parametrize("wps", [3, 6])
def test_window_check_cost_is_independent_of_commit_count(tmp_path: Path, counter: list[str], wps: int) -> None:
    few = _built(tmp_path, wps=wps, commits_per_wp=2)
    many = _built(tmp_path, wps=wps, commits_per_wp=20)

    assert _cost(few, counter) == _cost(many, counter)


def test_window_check_cost_grows_linearly_with_wps(tmp_path: Path, counter: list[str]) -> None:
    three = _cost(_built(tmp_path, wps=3, commits_per_wp=2), counter)
    six = _cost(_built(tmp_path, wps=6, commits_per_wp=2), counter)

    assert six - three <= 3 * _PER_WP_BUDGET, (three, six)


def test_exempt_set_computed_once_per_lane(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """WW-1: the exempt set of a window lane is computed once and shared by both tiers (``check_lane`` gets it)."""
    mission = _built(tmp_path, wps=3, commits_per_wp=2)
    calls: dict[str, int] = {"window": 0, "tier_one_own": 0}
    real = write_branch_bound.lane_exempt_commits

    def _window(*args: Any, **kwargs: Any) -> frozenset[str]:
        calls["window"] += 1
        result: frozenset[str] = real(*args, **kwargs)
        return result

    def _tier_one(*args: Any, **kwargs: Any) -> frozenset[str]:
        calls["tier_one_own"] += 1
        result: frozenset[str] = real(*args, **kwargs)
        return result

    monkeypatch.setattr(write_branch_bound, "lane_exempt_commits", _window)
    monkeypatch.setattr(approved_bound, "lane_exempt_commits", _tier_one)

    assert _claim_refusal(mission) is None
    assert calls == {"window": 1, "tier_one_own": 0}
