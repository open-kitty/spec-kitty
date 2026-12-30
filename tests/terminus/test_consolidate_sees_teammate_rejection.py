"""``consolidate`` consults origin before it lands an approved lane (#5780, ADR 2026-10-06-3).

A teammate pushes to an approved lane; the operator's clone still holds the older tip, so
``spec-kitty consolidate`` would land content that is not the lane's latest. Every arm drives the
REAL CLI over real git with a real bare remote and a second clone that pushes ahead of the
operator's clone (A). A teammate's status move needs no such check: status is read from the
Events services, and no branch carries it.

The check refuses with ``ORIGIN_LANE_STALE`` / ``ORIGIN_UNREACHABLE`` before any branch moves;
``--origin-check warn`` and ``SPEC_KITTY_ORIGIN_CHECK=warn`` downgrade to a warning naming the source.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.coordination.workspace import CoordinationWorkspace
from tests.terminus.conftest import CoordMission, build_coord_mission, git_rev, run_terminus
from tests.terminus.lanes_fixture import build_lanes_mission
from tests._support.two_clone import attach_and_push, clone_from, isolated_git_env, make_bare_remote, unreachable_remote

pytestmark = [pytest.mark.regression, pytest.mark.integration, pytest.mark.git_repo]

_UNRELATED = "src/unrelated.py"
_LATE_FIX = "src/pkg/late_fix.py"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _remote_tip(bare: Path, branch: str) -> str:
    return _git(bare, "rev-parse", f"refs/heads/{branch}")


def _publish(m: CoordMission, tmp_path: Path, *, head: str) -> Path:
    """Push every mission ref of *m* to a new bare remote ``origin`` and return it."""
    bare = make_bare_remote(tmp_path)
    _git(bare, "symbolic-ref", "HEAD", f"refs/heads/{head}")
    refs = list(dict.fromkeys([m.target_branch, m.coord_branch, *m.lane_branches.values()]))
    attach_and_push(m.repo, bare, refs)
    return bare


def _teammate_clone(bare: Path, tmp_path: Path, branch: str) -> Path:
    clone = clone_from(bare, tmp_path / "clone-b")
    _git(clone, "checkout", "-q", "-B", branch, f"origin/{branch}")
    return clone


def _push_commit(bare: Path, tmp_path: Path, branch: str, path: str) -> None:
    """In clone B commit *path* onto *branch* and push."""
    clone = _teammate_clone(bare, tmp_path, branch)
    target = clone / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("VALUE = 1\n", encoding="utf-8")
    _git(clone, "add", path)
    _git(clone, "commit", "-qm", f"teammate: {path}")
    _git(clone, "push", "-q", "origin", f"{branch}:{branch}")


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolated_git_env(monkeypatch, tmp_path)


@pytest.fixture
def coord(tmp_path: Path) -> tuple[CoordMission, Path]:
    m = build_coord_mission(tmp_path, wps=("WP01", "WP02"))
    return m, _publish(m, tmp_path, head=m.target_branch)


@pytest.fixture
def lanes(tmp_path: Path) -> tuple[CoordMission, Path]:
    m = build_lanes_mission(tmp_path, wps=("WP01", "WP02"))
    return m, _publish(m, tmp_path, head=m.target_branch)


def _consolidate(m: CoordMission, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return run_terminus(m, ["consolidate", "--mission", m.slug, *args], env=env)


def _out(result: subprocess.CompletedProcess[str]) -> str:
    """Output with whitespace collapsed: the rich console wraps long lines at 80 columns."""
    return " ".join((result.stdout + result.stderr).split())


def _assert_refused_untouched(m: CoordMission, result: subprocess.CompletedProcess[str], code: str, before: dict[str, str]) -> None:
    out = _out(result)
    assert result.returncode != 0, out
    assert code in out, out
    assert {ref: git_rev(m.repo, ref) for ref in before} == before, "a ref moved on refusal"


def _refs(m: CoordMission) -> dict[str, str]:
    return {ref: git_rev(m.repo, ref) for ref in [m.target_branch, m.coord_branch, *m.lane_branches.values()]}


def test_push_consolidate_refuses_and_pushes_nothing(coord: tuple[CoordMission, Path], tmp_path: Path) -> None:
    m, bare = coord
    _push_commit(bare, tmp_path, m.lane_branches["WP02"], _LATE_FIX)
    before = _refs(m)
    remote_before = _remote_tip(bare, m.target_branch)
    result = _consolidate(m, "--push")
    _assert_refused_untouched(m, result, "ORIGIN_LANE_STALE", before)
    assert _remote_tip(bare, m.target_branch) == remote_before


def test_target_behind_for_unrelated_commits_proceeds(lanes: tuple[CoordMission, Path], tmp_path: Path) -> None:
    """FR-015 positive control: an unrelated commit on the remote target is not a freshness failure."""
    m, bare = lanes
    _push_commit(bare, tmp_path, m.target_branch, _UNRELATED)
    result = _consolidate(m)
    assert "ORIGIN_" not in _out(result), _out(result)


def test_stale_approved_lane_refuses(coord: tuple[CoordMission, Path], tmp_path: Path) -> None:
    m, bare = coord
    lane = m.lane_branches["WP02"]
    _push_commit(bare, tmp_path, lane, _LATE_FIX)
    before = _refs(m)
    result = _consolidate(m)
    _assert_refused_untouched(m, result, "ORIGIN_LANE_STALE", before)
    assert lane in _out(result)


@pytest.mark.parametrize("remote", ["present", "removed"])
def test_up_to_date_lane_is_not_refused(coord: tuple[CoordMission, Path], remote: str) -> None:
    """Nothing stale, or no remote to be stale against (``no_remote``: nothing is contacted): consolidate lands as before."""
    m, _ = coord
    if remote == "removed":
        _git(m.repo, "remote", "remove", "origin")
    result = _consolidate(m)
    assert "ORIGIN_" not in _out(result), _out(result)
    assert result.returncode == 0, _out(result)


def test_unreachable_origin_refuses_and_names_the_opt_out(coord: tuple[CoordMission, Path]) -> None:
    m, _ = coord
    unreachable_remote(m.repo)
    before = _refs(m)
    result = _consolidate(m)
    _assert_refused_untouched(m, result, "ORIGIN_UNREACHABLE", before)
    assert "--origin-check warn" in _out(result)


def test_origin_check_warn_flag_warns_and_continues(coord: tuple[CoordMission, Path], tmp_path: Path) -> None:
    m, bare = coord
    _push_commit(bare, tmp_path, m.lane_branches["WP02"], _LATE_FIX)
    result = _consolidate(m, "--origin-check", "warn")
    out = _out(result)
    assert "ORIGIN_LANE_STALE" in out and "source: flag" in out, out
    assert "Opt out (not recommended)" not in out, out
    assert result.returncode == 0, out


def test_origin_check_warn_environment_warns_and_names_the_environment(coord: tuple[CoordMission, Path], tmp_path: Path) -> None:
    m, bare = coord
    _push_commit(bare, tmp_path, m.lane_branches["WP02"], _LATE_FIX)
    result = _consolidate(m, env={"SPEC_KITTY_ORIGIN_CHECK": "warn"})
    out = _out(result)
    assert "source: environment" in out, out
    assert result.returncode == 0, out


def _remove_coordination_worktree(m: CoordMission) -> Path:
    worktree: Path = CoordinationWorkspace.worktree_path(m.repo, m.slug, m.mid8)
    _git(m.repo, "worktree", "remove", "--force", str(worktree))
    assert not worktree.exists()
    return worktree


def test_the_check_runs_before_the_status_dir_can_materialize_the_coordination_worktree(coord: tuple[CoordMission, Path], tmp_path: Path) -> None:
    """Placement (FR-001): ``_resolve_run_status_dir`` re-materializes a removed worktree; the refusal must come first."""
    m, bare = coord
    _push_commit(bare, tmp_path, m.lane_branches["WP02"], _LATE_FIX)
    worktree = _remove_coordination_worktree(m)
    before = _refs(m)
    result = _consolidate(m)
    _assert_refused_untouched(m, result, "ORIGIN_LANE_STALE", before)
    assert not worktree.exists(), "the coordination worktree was re-materialized before the origin check refused"


def test_coordination_branch_only_on_the_remote_is_materialized_from_origin(coord: tuple[CoordMission, Path]) -> None:
    """A coordination branch the clone has no local head for is not an ``ORIGIN_`` refusal.

    #5936: the write seam creates the local head from the remote-tracking ref (never from
    the primary branch) and consolidation lands. A clone that holds no ref for the branch
    at all still refuses
    (``tests/cli/commands/test_merge_status_commit.py``, the never-fetched control).
    """
    m, _ = coord
    _remove_coordination_worktree(m)
    _git(m.repo, "branch", "-D", m.coord_branch)
    target_before = git_rev(m.repo, m.target_branch)
    result = _consolidate(m)
    out = _out(result)
    assert result.returncode == 0, out
    assert "ORIGIN_" not in out, out
    assert "unmaterialized" not in out.lower(), out
    assert git_rev(m.repo, m.target_branch) != target_before, "the Mission must land on the target branch"
