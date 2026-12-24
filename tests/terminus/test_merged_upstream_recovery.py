"""#8521: a merge of the target's upstream into the Mission branch is not blamed on the Mission's work.

The target's upstream moved on (another Mission landed there), the operator merged it into the
Mission branch, and the target was not advanced. ``consolidate`` still refuses
(``OTHER_MISSION_CHANGE_UNAUTHORIZED``: the landing would carry another Mission's files the
Mission's work packages do not declare), but its recovery used to tell the operator to undo those
files or claim them. It now names the merged branch and prints the ``--dependency-ref`` route,
which, run as printed, passes. Driven through the real CLI on a real repository.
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
    cli,
    git,
    output,
    printed_commands,
)
from tests.terminus.mixed_lane_support import collapse
from tests.terminus.test_other_mission_change_scope import OTHER_DIR, OTHER_FILES

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow]

UPSTREAM = "upstream"


def _build(tmp_path: Path) -> RouteMission:
    mission, manifest = _bootstrap(tmp_path, "lanes", "01R8AAAA")
    repo = mission.repo
    # The target's upstream moves on: another Mission lands there. The target stays behind.
    git(repo, "branch", UPSTREAM, mission.target_branch)
    upstream = tmp_path / "upstream"
    git(repo, "worktree", "add", "-q", str(upstream), UPSTREAM)
    for rel, text in OTHER_FILES.items():
        (upstream / rel).parent.mkdir(parents=True, exist_ok=True)
        (upstream / rel).write_text(text, encoding="utf-8")
    git(upstream, "add", OTHER_DIR)
    git(upstream, "commit", "-qm", "another Mission landed upstream")
    # The operator brings the upstream into the Mission branch with a merge commit.
    mission_checkout = tmp_path / "mission"
    git(repo, "worktree", "add", "-q", str(mission_checkout), mission.coord_branch)
    git(mission_checkout, "merge", "--no-ff", "--no-edit", UPSTREAM)
    git(repo, "worktree", "remove", str(mission_checkout))
    checkout_a, branch_a = _implement_and_approve(mission, manifest, "WP01", "src/pkg/one.py", "ONE = 1\n")
    checkout_b, branch_b = _implement_and_approve(mission, manifest, "WP02", "src/pkg/two.py", "TWO = 2\n")
    _record_analysis(mission)
    return RouteMission(
        mission=mission,
        topology="lanes",
        implementer=IMPLEMENTER,
        reviewer="claude::reviewer-renata",
        checkouts={LANE_A: checkout_a, LANE_B: checkout_b},
        lane_branches={LANE_A: branch_a, LANE_B: branch_b},
        wp_of_lane={LANE_A: "WP01", LANE_B: "WP02"},
    )


def test_a_merged_upstream_is_named_and_its_dependency_ref_route_passes(tmp_path: Path) -> None:
    route = _build(tmp_path)

    forecast = cli(route, "consolidate", "--mission", route.slug, "--dry-run")
    assert forecast.returncode != 0 and f"came into it with a merge of {UPSTREAM}" in collapse(output(forecast)), output(forecast)

    refused = cli(route, "consolidate", "--mission", route.slug, "--yes", "--strategy", "squash")
    raw = output(refused)
    text = collapse(raw)
    assert refused.returncode != 0, text
    assert "OTHER_MISSION_CHANGE_UNAUTHORIZED" in text, text
    assert f"came into it with a merge of {UPSTREAM}" in text, text
    # Neither wrong route is offered for these files: no undo of them, no claim of them.
    assert "git restore" not in text and "(a) Undo" not in text and "(b) If the change is intended" not in text, text

    followed = [argv for argv in printed_commands(raw) if "--dependency-ref" in argv]
    assert followed == [["consolidate", "--mission", route.slug, "--dependency-ref", UPSTREAM]], raw
    landed = cli(route, *followed[0], "--yes", "--strategy", "squash")
    assert landed.returncode == 0, collapse(output(landed))
    assert git(route.repo, "rev-parse", f"{route.mission.target_branch}:{OTHER_DIR}"), "the other Mission's files land with the declared history"
