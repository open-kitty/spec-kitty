"""The board status value: one reduced reading of a Mission's status (#7310, FR-008).

ADR ``docs/adr/4.x/2026-11-06-2-one-status-read-contract.md``. A ``next`` decision or query
reads a Mission's status through the one status read door
(:func:`specify_cli.status.read_surface.resolve_status_read`) and reduces it once into a
:class:`BoardStatus`. Every board and progress helper then reads that one value, so the lane
map, the dependency-readiness states and the weighted progress can no longer come from two
different reads (NFR-002: one read, one reduction per build).

The builder is :func:`board_status_from_surface`: it reads the Mission's current status once from
the read service, which folds the ledger; Core reduces nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from specify_cli.status import (
    CanonicalStatusNotFoundError,
    Lane,
    StatusReadSurface,
    StatusSnapshot,
    compute_weighted_progress,
    get_all_wp_snapshots,
    is_discontinued,
    materialize_status,
)

__all__ = ["BoardStatus", "board_status_from_surface", "discontinued_wps"]

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BoardStatus:
    """One immutable, reduced reading of a Mission's status (data model § BoardStatus).

    Attributes:
        lanes: WP id -> canonical lane. Genesis WPs are kept (as ``Lane.GENESIS``) so callers
            can skip unseeded WPs.
        wp_states: WP id -> reduced state (lane plus provenance such as ``reason_source``), for
            dependency readiness.
        weighted_percentage: weighted progress to one decimal place, or ``None`` when it could
            not be computed (logged).
        source: the door's declared source (a ``StatusReadSource`` value); the tests' path-read
            oracle uses ``"path"``.
    """

    lanes: Mapping[str, Lane]
    wp_states: Mapping[str, Mapping[str, Any]]
    weighted_percentage: float | None
    source: str


def board_status_from_surface(surface: StatusReadSurface) -> BoardStatus:
    """Build the board from a door surface: one read of the Mission's served status (NFR-002).

    Raises:
        StoreError: the status cannot be read; a Mission with no ledger is refused, never an empty board. Only the weighted figure degrades to ``None``.
    """
    snapshot = materialize_status(surface)
    states = {wp_id: MappingProxyType(dict(state)) for wp_id, state in snapshot.work_packages.items()}
    return BoardStatus(
        lanes=MappingProxyType(_lanes_from_states(states)),
        wp_states=MappingProxyType(states),
        weighted_percentage=_weighted_percentage(snapshot, _describe(surface)),
        source=str(surface.source),
    )


def _weighted_percentage(snapshot: StatusSnapshot | None, where: str) -> float | None:
    if snapshot is None:
        return 0.0
    try:
        return float(round(compute_weighted_progress(snapshot).percentage, 1))
    except Exception as exc:  # noqa: BLE001 -- weighted progress degrades, as decision._compute_wp_progress does today
        _logger.warning("weighted progress unavailable for %s: %s", where, exc)
        return None


def _lanes_from_states(states: Mapping[str, Mapping[str, Any]]) -> dict[str, Lane]:
    """WP id -> lane; a state with no lane is kept as GENESIS (mirrors ``discovery._wp_lanes_from_states``)."""
    return {wp_id: Lane(state.get("lane", Lane.GENESIS)) for wp_id, state in states.items()}


def _describe(surface: StatusReadSurface) -> str:
    return str(surface.path) if surface.path is not None else f"{surface.ref} ({surface.mission_dir_name})"


def discontinued_wps(status_dir: Path, board: BoardStatus | None) -> frozenset[str]:
    """The work packages an operator discontinued, which ``next`` neither hands out nor waits for; from ``board`` when given.

    One keeps its state, so its state alone never says it.
    """
    if board is not None:
        rows: Mapping[str, Mapping[str, Any]] = board.wp_states
    else:
        try:
            rows = get_all_wp_snapshots(status_dir)
        except CanonicalStatusNotFoundError:
            return frozenset()
    return frozenset(wp_id for wp_id, row in rows.items() if is_discontinued(row))
