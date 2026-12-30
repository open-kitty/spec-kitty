"""Test-only path-read oracle for :class:`runtime.next.board_status.BoardStatus`.

Production builds a board only from a status read door surface
(:func:`runtime.next.board_status.board_status_from_surface`). The tests also need a board read
straight from a Mission directory, to prove the helpers' ``status_dir=`` Path forms and the
``board=`` form agree. That path read lives here, not in ``src``, so production keeps exactly
one way to build a board.
"""

from __future__ import annotations

from pathlib import Path

from mission_runtime import MissionTopology
from runtime.next.board_status import BoardStatus, board_status_from_surface
from specify_cli.status import StatusReadSource, StatusReadSurface

PATH_SOURCE = str(StatusReadSource.WRITE_CHECKOUT)
"""The ``source`` of a board built from a Mission directory."""


def board_status_from_dir(feature_dir: Path) -> BoardStatus:
    """Build the board from a Mission directory's own ledger."""
    return board_status_from_surface(
        StatusReadSurface(
            topology=MissionTopology.SINGLE_BRANCH,
            source=StatusReadSource.WRITE_CHECKOUT,
            mission_dir_name=feature_dir.name,
            path=feature_dir,
            repo_root=feature_dir.parent.parent,
            ref=None,
        )
    )
