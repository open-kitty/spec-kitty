"""#7310 (Mission ``runtime-status-read-door-01M73HHB``, WP01): the board status value.

:mod:`runtime.next.board_status` reads one status read door surface once into an immutable
:class:`~runtime.next.board_status.BoardStatus`: no ledger, a ledger with no work packages, a refused
read, a genesis work package, a surface no checkout holds, and one read per build (NFR-002).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from ulid import ULID

from mission_runtime import MissionTopology
from runtime.next import board_status as board_status_module
from runtime.next.board_status import board_status_from_surface
from tests._support.status_seed import seed_status_rows, start_ledger
from tests.runtime.next._board_path import board_status_from_dir
from specify_cli.status import (
    CoreReadCode,
    Lane,
    StatusReadRefused,
    StatusReadSource,
    StatusReadSurface,
    compute_weighted_progress,
    get_all_wp_lanes,
    materialize_snapshot,
    materialize_status,
    resolve_status_read,
)

pytestmark = [pytest.mark.unit]

_FIXED_AT = "2026-11-11T05:00:00+00:00"


def _event(wp_id: str, from_lane: str, to_lane: str, n: int) -> dict[str, Any]:
    return {
        "actor": "tester",
        "at": _FIXED_AT,
        "event_id": f"01KBOARDSTATUS{n:012d}",
        "evidence": None,
        "execution_mode": "worktree",
        "feature_slug": "board-status-fixture",
        "force": False,
        "from_lane": from_lane,
        "reason": None,
        "review_ref": None,
        "to_lane": to_lane,
        "wp_id": wp_id,
    }


def _mission_dir(tmp_path: Path, slug: str) -> Path:
    mission_dir = tmp_path / "kitty-specs" / slug
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(json.dumps({"mission_id": str(ULID()), "mission_slug": slug}), encoding="utf-8")
    return mission_dir


def _write_log(mission_dir: Path, events: list[dict[str, Any]]) -> Path:
    mission_dir.mkdir(parents=True, exist_ok=True)
    seed_status_rows(mission_dir, events)
    return mission_dir


def _today_lanes(mission_dir: Path) -> dict[str, Lane]:
    return dict(get_all_wp_lanes(mission_dir))


def _today_weighted(mission_dir: Path) -> float:
    return round(float(compute_weighted_progress(materialize_snapshot(mission_dir)).percentage), 1)


# ---------------------------------------------------------------------------
# Edges
# ---------------------------------------------------------------------------


def test_no_ledger(tmp_path: Path) -> None:
    mission_dir = _mission_dir(tmp_path, "no-ledger")

    board = board_status_from_dir(mission_dir)

    assert board.has_log is False
    assert dict(board.lanes) == {}
    assert dict(board.wp_states) == {}
    assert board.weighted_percentage == 0.0


def test_ledger_without_work_packages(tmp_path: Path) -> None:
    mission_dir = _mission_dir(tmp_path, "no-work-packages")
    start_ledger(mission_dir)

    board = board_status_from_dir(mission_dir)

    assert board.has_log is True
    assert dict(board.lanes) == {}
    assert board.weighted_percentage == _today_weighted(mission_dir)


def test_a_refused_read_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only a ledger that does not exist reads as an empty board; any other refusal is the caller's to report."""

    def _refused(_surface: StatusReadSurface) -> Any:
        raise StatusReadRefused(CoreReadCode.LEDGER_UNREADABLE, "the ledger could not be read")

    monkeypatch.setattr(board_status_module, "materialize_status", _refused)

    with pytest.raises(StatusReadRefused):
        board_status_from_dir(_mission_dir(tmp_path, "refused"))


def test_lanes_and_states_from_a_written_log(tmp_path: Path) -> None:
    mission_dir = _write_log(
        tmp_path / "kitty-specs" / "two-wps",
        [
            _event("WP01", "planned", "claimed", 1),
            _event("WP01", "claimed", "in_progress", 2),
            _event("WP02", "planned", "planned", 3),
        ],
    )

    board = board_status_from_dir(mission_dir)

    assert dict(board.lanes) == {"WP01": Lane.IN_PROGRESS, "WP02": Lane.PLANNED}
    assert board.wp_states["WP01"]["lane"] == "in_progress"
    assert board.lanes == _today_lanes(mission_dir)
    assert board.weighted_percentage == _today_weighted(mission_dir)


def test_genesis_wp_is_kept_as_genesis() -> None:
    """A reduced state with no lane is kept (as GENESIS) so callers can skip unseeded WPs."""
    states = board_status_module._lanes_from_states({"WP01": {"wp_id": "WP01"}, "WP02": {"lane": "planned"}})

    assert dict(states) == {"WP01": Lane.GENESIS, "WP02": Lane.PLANNED}


def test_value_is_read_only(tmp_path: Path) -> None:
    mission_dir = _write_log(tmp_path / "kitty-specs" / "frozen", [_event("WP01", "planned", "claimed", 1)])
    board = board_status_from_dir(mission_dir)

    with pytest.raises(TypeError):
        board.lanes["WP09"] = Lane.DONE  # type: ignore[index]  # proving the mapping is read-only
    with pytest.raises(TypeError):
        board.wp_states["WP01"]["lane"] = "done"  # type: ignore[index]  # proving the state is read-only
    with pytest.raises(AttributeError):
        board.has_log = False  # type: ignore[misc]  # proving the dataclass is frozen


def test_path_surface_builds_the_same_value_as_the_adapter(tmp_path: Path) -> None:
    mission_dir = _write_log(tmp_path / "kitty-specs" / "path-surface", [_event("WP01", "planned", "claimed", 1)])
    surface = StatusReadSurface(
        topology=MissionTopology.SINGLE_BRANCH,
        source=StatusReadSource.WRITE_CHECKOUT,
        mission_dir_name=mission_dir.name,
        path=mission_dir,
        repo_root=tmp_path,
        ref=None,
    )

    from_surface = board_status_from_surface(surface)
    from_dir = board_status_from_dir(mission_dir)

    assert from_surface.source == "write_checkout"
    assert (from_surface.lanes, from_surface.wp_states, from_surface.has_log, from_surface.weighted_percentage) == (
        from_dir.lanes,
        from_dir.wp_states,
        from_dir.has_log,
        from_dir.weighted_percentage,
    )


def test_weighted_failure_degrades_to_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    mission_dir = _write_log(tmp_path / "kitty-specs" / "weighted-fails", [_event("WP01", "planned", "claimed", 1)])

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise ValueError("no weights")

    monkeypatch.setattr(board_status_module, "compute_weighted_progress", _boom)
    with caplog.at_level("WARNING", logger=board_status_module.__name__):
        board = board_status_from_dir(mission_dir)

    assert board.weighted_percentage is None
    assert dict(board.lanes) == {"WP01": Lane.CLAIMED}
    assert "weighted progress unavailable" in caplog.text


def test_one_read_per_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mission_dir = _write_log(tmp_path / "kitty-specs" / "one-read", [_event("WP01", "planned", "claimed", 1)])
    surface = StatusReadSurface(
        topology=MissionTopology.SINGLE_BRANCH,
        source=StatusReadSource.WRITE_CHECKOUT,
        mission_dir_name=mission_dir.name,
        path=mission_dir,
        repo_root=tmp_path,
        ref=None,
    )
    calls: list[StatusReadSurface] = []
    real = materialize_status

    def _counting(arg: StatusReadSurface) -> Any:
        calls.append(arg)
        return real(arg)

    monkeypatch.setattr(board_status_module, "materialize_status", _counting)

    board_status_from_surface(surface)
    assert len(calls) == 1
    board_status_from_surface(surface)
    assert len(calls) == 2


# ---------------------------------------------------------------------------
# A surface no checkout holds: an empty coordination worktree
# ---------------------------------------------------------------------------


@pytest.mark.git_repo
def test_empty_coordination_worktree_reads_the_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.runtime._next_mission_scaffold import scaffold_coord_software_dev

    repo = tmp_path / "repo"
    repo.mkdir()
    feature_dir, coord_mission_dir = scaffold_coord_software_dev(
        repo,
        "board-status-ref",
        MissionTopology.COORD,
        wps={"WP01": "planned", "WP02": "for_review"},
    )
    shutil.rmtree(coord_mission_dir)  # the EMPTY coordination worktree cell

    surface = resolve_status_read(repo, feature_dir.name)
    assert surface.source is StatusReadSource.COORD_BRANCH_REF

    reads: list[StatusReadSurface] = []
    real = materialize_status

    def _counting(arg: StatusReadSurface) -> Any:
        reads.append(arg)
        return real(arg)

    monkeypatch.setattr(board_status_module, "materialize_status", _counting)
    board = board_status_from_surface(surface)

    assert len(reads) == 1
    assert board.source == "coord_branch_ref"
    assert board.has_log is True
    assert board.lanes["WP01"] is Lane.PLANNED
    assert board.lanes["WP02"] is Lane.FOR_REVIEW
    assert board.weighted_percentage == 30.0
