"""#8566: declaring the target as a dependency ref, and what ``--abort`` leaves behind.

1. ``consolidate --dependency-ref <target>`` used to pass the claim, land, then refuse itself at
   the gate (``DEPENDENCY_REF_MOVED``: the landing moved the ref it had pinned) and roll back. The
   target's history is the landing's base and needs no declaration, so the declaration is now
   refused up front (``DEPENDENCY_REF_IS_TARGET``), before any branch moves.
2. ``consolidate --abort`` used to tear down the coordination worktree while keeping its branch,
   after which a default Mission (``meta.json`` only on its branch) could not be found by any command
   but the next ``consolidate``. By the Operator's ruling (2026-12-25) the worktree is kept while its
   branch survives.

Driven through the real CLI on a coordination-topology Mission whose branch merged the target.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.terminus.approved_lane_route_support import (
    IMPLEMENTER,
    LANE_A,
    LANE_B,
    RouteMission,
    _bootstrap,
    _implement_and_approve,
    _record_analysis,
    assert_no_branch_moved,
    branch_reflog_lengths,
    cli,
    git,
    output,
)
from tests.terminus.mixed_lane_support import collapse

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow]


def _checkout_of(repo: Path, branch: str) -> Path | None:
    path: str | None = None
    for line in git(repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = line.split(" ", 1)[1]
        elif line == f"branch refs/heads/{branch}" and path is not None:
            return Path(path)
    return None


def _build(tmp_path: Path) -> RouteMission:
    """A coordination Mission, approved, whose Mission branch merged the target (as after merging origin/main)."""
    mission, manifest = _bootstrap(tmp_path, "coord", "01R9CCCC")
    checkout_a, branch_a = _implement_and_approve(mission, manifest, "WP01", "src/pkg/one.py", "ONE = 1\n")
    checkout_b, branch_b = _implement_and_approve(mission, manifest, "WP02", "src/pkg/two.py", "TWO = 2\n")
    _record_analysis(mission)
    coordination = _checkout_of(mission.repo, mission.coord_branch)
    assert coordination is not None, "fixture: the coordination branch is checked out in its worktree"
    git(coordination, "merge", "-q", "--no-ff", "--no-edit", mission.target_branch)
    return RouteMission(
        mission=mission,
        topology="coord",
        implementer=IMPLEMENTER,
        reviewer="claude::reviewer-renata",
        checkouts={LANE_A: checkout_a, LANE_B: checkout_b},
        lane_branches={LANE_A: branch_a, LANE_B: branch_b},
        wp_of_lane={LANE_A: "WP01", LANE_B: "WP02"},
    )


def test_declaring_the_target_is_refused_before_anything_moves_and_abort_keeps_the_coordination_worktree(tmp_path: Path) -> None:
    route = _build(tmp_path)
    target = route.mission.target_branch
    reflogs = branch_reflog_lengths(route)

    refused = cli(route, "consolidate", "--mission", route.slug, "--yes", "--strategy", "squash", "--dependency-ref", target)
    text = collapse(output(refused))

    assert refused.returncode != 0, text
    assert "DEPENDENCY_REF_IS_TARGET" in text and "DEPENDENCY_REF_MOVED" not in text, text
    assert f"Drop --dependency-ref {target}" in text, text
    assert_no_branch_moved(route, reflogs)

    aborted = cli(route, "consolidate", "--mission", route.slug, "--abort")
    assert aborted.returncode == 0, collapse(output(aborted))
    coordination = _checkout_of(route.repo, route.mission.coord_branch)
    assert coordination is not None and coordination.exists(), collapse(output(aborted))

    landed = cli(route, "consolidate", "--mission", route.slug, "--yes", "--strategy", "squash")
    assert landed.returncode == 0, collapse(output(landed))
