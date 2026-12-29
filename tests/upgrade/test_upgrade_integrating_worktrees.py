"""``spec-kitty upgrade`` writes project-global state once, never in an integrating worktree (#5457).

An *integrating worktree* is a linked worktree under ``.worktrees/`` whose
checked-out branch integrates back into the mission's target branch: a mission,
lane or coordination branch (``kitty/mission-...``), or a branch that cannot be
read (detached HEAD, fail safe). Upgrade used to run its worktree migrations,
stamp ``.kittify/metadata.yaml`` and auto-commit in every such worktree, so each
lane and coordination branch carried its own divergent upgrade commit and
``consolidate`` / ``agent action review`` refused afterwards.

Every test here drives the real CLI (``spec-kitty upgrade --yes``) on WP01's
older-version lanes fixture. The non-integrating worktree on
``feature/unrelated`` is the positive control on the same fixture: it still
gets upgraded and committed on its own branch (FR-003, #2385), which proves the
probe can see a worktree upgrade at all.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.integration.target_owned_fixtures import (
    build_older_version_lanes_project,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

NON_INTEGRATING_BRANCH = "feature/unrelated"


def test_integrating_rule_on_one_fixture(tmp_path: Path) -> None:
    """The exact rule (squad fold): lane, coordination and detached are integrating;
    an unrelated branch and a plain directory without ``.git`` are not."""
    from specify_cli.upgrade.worktree_selection import DispositionAction, WorktreeSelection, worktree_dispositions

    project = build_older_version_lanes_project(tmp_path, topology="lanes_with_coord", lanes=1)
    control = project.extra_worktree(branch=NON_INTEGRATING_BRANCH)
    detached = project.extra_worktree(detached=True)
    plain = project.repo / ".worktrees" / "plain-dir"
    (plain / ".kittify").mkdir(parents=True)

    assert project.coord_worktree is not None
    actions = {d.path.name: d.action for d in worktree_dispositions(project.repo / ".worktrees", WorktreeSelection.none())}
    assert actions[project.lane_worktrees["lane-a"].name] is DispositionAction.SKIP_MISSION
    assert actions[project.coord_worktree.name] is DispositionAction.SKIP_MISSION
    assert actions[detached.name] is DispositionAction.SKIP_MISSION
    assert actions[control.name] is DispositionAction.SKIP_NOT_SELECTED
    assert actions[plain.name] is DispositionAction.SKIP_NOT_SELECTED
