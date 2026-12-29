"""The ledger harness itself: real services per project root without leaks, and predetermined answers that fold nothing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.status.mission_rows import created_missions, MissionRowType, mission_history, mission_row, record_mission_rows
from specify_cli.status.read_client import CoreReadCode, History, StatusReadRefused
from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition
from tests._support.events_services import new_mission_id
from tests._support.ledger_harness import (
    PredeterminedLedger,
    ProjectServices,
    service_processes,
)


def _started(mission_id: str) -> object:
    definition = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED)
    return mission_row(
        MissionRowType.SPECIFY_STARTED,
        mission_id=mission_id,
        at="2026-12-28T10:00:00+00:00",
        definition=definition,
        payload={"actor": "claude", "mission_slug": "demo"},
    )


def _created(mission_id: str) -> object:
    definition = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED)
    payload = {
        "friendly_name": "Demo",
        "mission_number": None,
        "mission_slug": "demo",
        "mission_type": "software-dev",
        "purpose_context": "A demo Mission.",
        "purpose_tldr": "Demo.",
        "target_branch": "main",
        "wp_count": 0,
    }
    return mission_row(MissionRowType.MISSION_CREATED, mission_id=mission_id, at="2026-12-28T10:00:00+00:00", definition=definition, payload=payload)


@pytest.mark.integration
def test_the_project_root_gets_its_own_services_through_production_addressing(project_services: ProjectServices) -> None:
    mission = new_mission_id()
    ids = record_mission_rows(project_services.root, mission, [_created(mission), _started(mission)], actor="claude", idempotency_key=f"{mission}:1")

    assert [row.event_id for row in mission_history(project_services.root, mission).rows] == list(ids)
    assert service_processes(project_services.root), "the pair serving this root is running during the test"


@pytest.mark.integration
def test_a_mission_is_found_by_the_mid8_its_directory_name_carries(project_services: ProjectServices) -> None:
    """The real listing and history routes answer the lookup of a Mission known only by name."""
    mission, other = new_mission_id(), "01ZZZZZZ" + new_mission_id()[8:]
    for mission_id in (mission, other):
        record_mission_rows(project_services.root, mission_id, [_created(mission_id)], actor="claude", idempotency_key=f"{mission_id}:1")

    (row,) = created_missions(project_services.root, mission[:8])

    assert (row.mission_id, row.payload.mission_slug, row.payload.target_branch) == (mission, "demo", "main")
    assert created_missions(project_services.root, "01YYYYYY") == ()


@pytest.mark.integration
def test_the_teardown_leak_check_stops_and_proves_every_pair_stopped(project_services: ProjectServices) -> None:
    """The check project_services runs at every teardown, exercised here on a pair this test starts and stops itself."""
    from tests._support.ledger_harness import _stop_and_prove_stopped

    extra = project_services.root.parent / "extra"
    extra.mkdir()
    subprocess.run(["git", "init", "-q", str(extra)], check=True)
    mission = new_mission_id()
    record_mission_rows(extra, mission, [_created(mission)], actor="claude", idempotency_key="k")
    assert service_processes(extra), "the pair for the extra root is running"

    _stop_and_prove_stopped(project_services.launcher, {extra.resolve()})

    assert service_processes(extra) == []


def test_predetermined_writes_are_acknowledged_one_id_per_row_and_recorded(predetermined_ledger: PredeterminedLedger, tmp_path: Path) -> None:
    mission = new_mission_id()
    predetermined_ledger.started(mission)
    ids = record_mission_rows(tmp_path, mission, [_started(mission), _started(mission)], actor="claude", idempotency_key="k")

    assert len(ids) == len(set(ids)) == 2
    assert [(what, mission_id, key) for what, mission_id, _, key in predetermined_ledger.writes] == [("mission_rows", mission, "k")]


def test_a_predetermined_read_is_only_what_the_test_supplied(predetermined_ledger: PredeterminedLedger, tmp_path: Path) -> None:
    mission = new_mission_id()
    predetermined_ledger.started(mission)
    record_mission_rows(tmp_path, mission, [_started(mission)], actor="claude", idempotency_key="k")
    with pytest.raises(StatusReadRefused) as excinfo:
        mission_history(tmp_path, mission)
    assert excinfo.value.code is CoreReadCode.LEDGER_NOT_FOUND, "a write is never read back: the stand-in folds nothing"

    supplied = History(rows=(), anomalies=())
    predetermined_ledger.serve("mission_history", mission, supplied)
    assert mission_history(tmp_path, mission) is supplied
