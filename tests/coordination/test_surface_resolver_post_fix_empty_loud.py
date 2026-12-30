"""A coordination worktree emptied after use reads the coordination branch, never the root checkout.

The Mission directory was opened in the coordination worktree through the real write seam, then lost from it
(a stray ``rm -r``). The status read door names the coordination branch and the path projection names the
coordination Mission directory. An empty worktree that was never opened reads the same way:
``test_surface_resolver_coord_empty_warning.py``.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import pytest

from mission_runtime import MissionArtifactKind, MissionTopology, placement_seam
from specify_cli.coordination.surface_resolver import resolve_status_surface_with_anchor
from specify_cli.status.read_surface import StatusReadSource, resolve_status_read
from tests._factories.coord_mission import CoordMission, make_prefix_coord_mission

pytestmark = [pytest.mark.fast]

_LOGGER_NAME = "specify_cli.coordination.surface_resolver"
_COORD_TOPOLOGIES = (MissionTopology.COORD, MissionTopology.LANES_WITH_COORD)


def _warning_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == _LOGGER_NAME and r.levelno == logging.WARNING]


def _open_then_empty_again(coord: CoordMission) -> None:
    """Open the coordination surface through the real write-side accessor, then lose its Mission dir."""
    location = placement_seam(coord.repo_root, coord.mission_dir_name).write_dir(MissionArtifactKind.STATUS_STATE)
    assert location.path == coord.coord_mission_dir
    assert coord.coord_mission_dir.exists()
    shutil.rmtree(coord.coord_mission_dir)
    assert not coord.coord_mission_dir.exists()


@pytest.mark.parametrize("topology", _COORD_TOPOLOGIES)
def test_post_fix_empty_reads_the_coordination_branch(tmp_path: Path, topology: MissionTopology, caplog: pytest.LogCaptureFixture) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="empty")
    _open_then_empty_again(coord)

    surface = resolve_status_read(coord.repo_root, coord.mission_dir_name)
    with caplog.at_level(logging.WARNING, logger=_LOGGER_NAME):
        resolved = resolve_status_surface_with_anchor(coord.repo_root, coord.mission_dir_name)

    assert surface.source is StatusReadSource.COORD_BRANCH_REF
    assert surface.path is None
    # The legacy projection never names the repository root checkout's stale copy.
    assert resolved.read_dir.resolve() == coord.coord_mission_dir.resolve()
    assert resolved.primary_anchor.resolve() == coord.root_mission_dir.resolve()
    assert not _warning_records(caplog)
