"""Pytest fixtures over the shared coordination-Mission factory (WP02, FR-016).

Thin wrappers around ``tests._factories.coord_mission`` -- the importable
module other test directories use directly. These fixtures exist for
ergonomics inside ``tests/coordination/`` test modules that prefer
``pytest.fixture`` injection to calling the factory functions by hand.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import pytest

from mission_runtime import MissionTopology
from tests._factories.coord_mission import (
    COORD_TOPOLOGIES,
    CoordMission,
    ForkFixture,
    make_coord_mission,
    make_fork_fixture,
    make_prefix_coord_mission,
)

__all__ = ["coord_mission", "fork_fixture", "prefix_coord_mission"]


@pytest.fixture(params=COORD_TOPOLOGIES, ids=lambda topology: topology.value)
def coord_mission(tmp_path: Path, request: pytest.FixtureRequest) -> CoordMission:
    """A production-created coordination-routed Mission, over both topologies."""
    topology: MissionTopology = request.param
    return make_coord_mission(tmp_path, topology)


@pytest.fixture
def prefix_coord_mission(tmp_path: Path, request: pytest.FixtureRequest) -> CoordMission:
    """A coordination branch without the Mission dir, defaulting to an EMPTY coordination worktree.

    Indirect-parametrize with a kwargs dict to override any
    ``make_prefix_coord_mission`` argument (including ``topology``)::

        @pytest.mark.parametrize(
            "prefix_coord_mission", [{"worktree": "absent"}], indirect=True
        )
    """
    overrides: dict[str, Any] = dict(getattr(request, "param", {}))
    topology = overrides.pop("topology", MissionTopology.COORD)
    return make_prefix_coord_mission(tmp_path, topology, **overrides)


@pytest.fixture
def fork_fixture(tmp_path: Path, request: pytest.FixtureRequest) -> ForkFixture:
    """A Mission with decision records on its coordination branch; indirect-parametrize with the shape string."""
    shape: Literal["both_committed", "ledger_only_on_coordination"] = request.param
    return make_fork_fixture(tmp_path, shape, MissionTopology.COORD)
