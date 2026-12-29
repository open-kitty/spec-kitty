"""A landed Mission with no work packages ends only if its definition iterates none (#8454, #8500 landing).

``archive`` (``resolve_terminal_state``) and ``agent status lifecycle`` treat a Mission
whose recorded definition iterates no work packages as ended once it landed. A Mission
of a type that does iterate them (``software-dev``) but has none, or one that recorded
no definition, keeps the work-package reading it had: not ended by a merge marker alone.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kernel.clock import UTC, datetime
from specify_cli.missions._archive import resolve_terminal_state
from specify_cli.status.lifecycle import derive_mission_lifecycle
from tests._support.mission_definition import record_mission_type
from tests._support.served_rows import state_mission_ledger

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def _landed(tmp_path: Path, mission_type: str | None) -> Path:
    feature_dir = tmp_path / "kitty-specs" / "landed-01ABCDEF"
    feature_dir.mkdir(parents=True)
    meta = {
        "mission_id": "01ABCDEF" + "0" * 18,
        "mission_slug": feature_dir.name,
        "mission_type": mission_type or "software-dev",
        "created_at": "2026-12-23T12:00:00+00:00",
        "merged_at": "2026-12-24T11:00:00+00:00",
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    state_mission_ledger(feature_dir)
    if mission_type is not None:
        record_mission_type(feature_dir, mission_type)
    return feature_dir


def test_a_landed_mission_of_a_type_without_work_packages_has_ended(tmp_path: Path) -> None:
    feature_dir = _landed(tmp_path, "research")
    assert resolve_terminal_state(feature_dir) == "merged"
    assert derive_mission_lifecycle(feature_dir, now=_NOW).state == "recently_completed"


@pytest.mark.parametrize("mission_type", ["software-dev", None], ids=["work-package-type", "no-recorded-definition"])
def test_a_merge_marker_alone_does_not_end_a_mission_that_may_iterate_work_packages(tmp_path: Path, mission_type: str | None) -> None:
    feature_dir = _landed(tmp_path, mission_type)
    assert resolve_terminal_state(feature_dir) is None
    assert derive_mission_lifecycle(feature_dir, now=_NOW).state != "recently_completed"
