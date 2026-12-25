"""#8520: the dependency self-heal never runs over an operator's merge in progress.

``implement``'s refusal (``DEPENDENCY_LANE_MERGE_CONFLICT``) asks the operator to merge the
dependency lane by hand, resolve, commit and re-run. An operator who has staged the resolution
but not yet committed re-runs ``implement``: the self-heal used to start its own merge, read
git's "you have not concluded your merge" as a conflict, and abort the operator's merge, losing
the staged resolution. It now refuses before running anything in that checkout.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.lanes.worktree_allocator import (
    LaneCheckoutOperationInProgressError,
    adopt_lane_ancestry,
    allocate_lane_worktree,
)
from tests.lanes.test_issue_1684_cross_lane_base import _git, _make_git_repo, _make_manifest

pytestmark = pytest.mark.git_repo

_SLUG = "010-feat"


def _lanes_in_conflict(tmp_path: Path) -> tuple[Path, Path, object]:
    """lane-b (depends on lane-a) and lane-a each commit their own ``shared.py``."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _make_git_repo(repo)
    manifest = _make_manifest(_SLUG)
    wt_a, _ = allocate_lane_worktree(repo, _SLUG, "WP01", manifest)
    wt_b, _ = allocate_lane_worktree(repo, _SLUG, "WP02", manifest)
    for worktree, value in ((wt_a, "from-lane-a"), (wt_b, "from-lane-b")):
        (worktree / "shared.py").write_text(f"VALUE = {value!r}\n")
        _git(worktree, "add", ".")
        _git(worktree, "commit", "-m", f"shared {value}")
    return repo, wt_b, manifest


def test_a_staged_resolution_of_the_operators_merge_survives_the_self_heal(tmp_path: Path) -> None:
    repo, wt_b, manifest = _lanes_in_conflict(tmp_path)
    lane_b = next(lane for lane in manifest.lanes if lane.lane_id == "lane-b")
    lane_a_branch = next(lane for lane in manifest.lanes if lane.lane_id == "lane-a")
    dep_branch = _git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/kitty/").stdout.split()
    dep = next(name for name in dep_branch if name.endswith(lane_a_branch.lane_id))
    # The operator merges by hand, resolves, stages, and has not committed yet.
    assert _git(wt_b, "merge", "--no-ff", dep, check=False).returncode != 0
    _git(wt_b, "checkout", "--theirs", "shared.py")
    _git(wt_b, "add", "shared.py")
    staged = _git(wt_b, "diff", "--cached").stdout
    assert staged

    with pytest.raises(LaneCheckoutOperationInProgressError) as refused:
        adopt_lane_ancestry(repo, wt_b, _SLUG, lane_b, manifest, clean_worktree_policy="allow-dirty", wp_id="WP02")

    assert refused.value.error_code == "LANE_CHECKOUT_OPERATION_IN_PROGRESS"
    assert "MERGE_HEAD" in str(refused.value) and str(wt_b) in str(refused.value)
    # Nothing was run over the operator's merge: it is still in progress, its resolution still staged.
    assert _git(wt_b, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode == 0
    assert _git(wt_b, "diff", "--cached").stdout == staged

    # Committing it, as the refusal says, lets the self-heal pass: the dependency tip is then an ancestor.
    _git(wt_b, "commit", "--no-edit")
    adopt_lane_ancestry(repo, wt_b, _SLUG, lane_b, manifest, clean_worktree_policy="allow-dirty", wp_id="WP02")
    assert (wt_b / "shared.py").read_text() == "VALUE = 'from-lane-a'\n"


def test_a_rebase_in_progress_is_refused_the_same_way(tmp_path: Path) -> None:
    repo, wt_b, manifest = _lanes_in_conflict(tmp_path)
    lane_b = next(lane for lane in manifest.lanes if lane.lane_id == "lane-b")
    dep = next(name for name in _git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/kitty/").stdout.split() if name.endswith("lane-a"))
    assert _git(wt_b, "rebase", dep, check=False).returncode != 0

    with pytest.raises(LaneCheckoutOperationInProgressError, match="rebase"):
        adopt_lane_ancestry(repo, wt_b, _SLUG, lane_b, manifest, clean_worktree_policy="allow-dirty", wp_id="WP02")

    _git(wt_b, "rebase", "--abort")
