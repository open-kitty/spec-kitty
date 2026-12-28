"""A Mission's own rows through the Events services, checked against the real pinned services."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from specify_cli.status import ledger_services
from specify_cli.status.mission_rows import MissionRowType, mission_history, mission_row, record_mission_rows
from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
)

_AT = "2026-12-28T09:00:00+00:00"
_UNGOVERNED = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED)


def _contract_row_types() -> set[str]:
    """Every ``event_type`` the generated client's Mission-row variants accept (their discriminator enums)."""
    import openkitty_events_mission_write_client.models as models

    found: set[str] = set()
    for path in Path(models.__file__).parent.glob("*_row.py"):
        found.update(re.findall(r"must be one of enum values \('([A-Za-z]+)'\)", path.read_text(encoding="utf-8")))
    return found


def _created(mission_id: str) -> object:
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
    return mission_row(MissionRowType.MISSION_CREATED, mission_id=mission_id, at=_AT, definition=_UNGOVERNED, payload=payload)


def _specify_started(mission_id: str) -> object:
    return mission_row(MissionRowType.SPECIFY_STARTED, mission_id=mission_id, at=_AT, definition=_UNGOVERNED, payload={"actor": "claude", "mission_slug": "demo"})


@pytest.fixture
def bound(events_services: EventsServices) -> Iterator[EventsServices]:  # noqa: F811 -- the imported fixture, requested by name
    with ledger_services.bound_launcher(events_services.launcher):
        yield events_services


def test_every_core_row_type_is_a_type_the_contract_carries() -> None:
    contract = _contract_row_types()
    assert contract, "the scan found the client's discriminators"
    assert {t.value for t in MissionRowType} <= contract


def test_a_malformed_payload_is_refused_before_anything_is_sent() -> None:
    with pytest.raises(ValueError, match="actor"):
        mission_row(MissionRowType.SPECIFY_STARTED, mission_id=new_mission_id(), at=_AT, definition=_UNGOVERNED, payload={"mission_slug": "demo"})


def test_a_write_carries_one_to_sixty_four_rows(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="1 to 64"):
        record_mission_rows(tmp_path, new_mission_id(), [], actor="claude", idempotency_key="k")


@pytest.mark.integration
def test_rows_are_written_as_one_group_and_served_back_by_type_and_newest_first(bound: EventsServices) -> None:
    mission = new_mission_id()
    ids = record_mission_rows(bound.root, mission, [_created(mission), _specify_started(mission)], actor="claude", idempotency_key=f"{mission}:create")

    everything = mission_history(bound.root, mission)
    assert [row.event_id for row in everything.rows] == list(ids)
    created = mission_history(bound.root, mission, [MissionRowType.MISSION_CREATED])
    assert [row.event_id for row in created.rows] == [ids[0]]
    newest = mission_history(bound.root, mission, order="desc", limit=1)
    assert [row.event_id for row in newest.rows] == [ids[1]]


@pytest.mark.integration
def test_an_expected_previous_row_that_moved_refuses_the_write(bound: EventsServices) -> None:
    from specify_cli.status.write_client import CoreWriteCode, StatusWriteRefused

    mission = new_mission_id()
    (first,) = record_mission_rows(bound.root, mission, [_created(mission)], actor="claude", idempotency_key=f"{mission}:1")
    record_mission_rows(bound.root, mission, [_specify_started(mission)], actor="claude", idempotency_key=f"{mission}:2", expected_previous_event_id=first)

    with pytest.raises(StatusWriteRefused) as excinfo:
        record_mission_rows(bound.root, mission, [_specify_started(mission)], actor="claude", idempotency_key=f"{mission}:3", expected_previous_event_id=first)
    assert excinfo.value.code is CoreWriteCode.MISSION_ROW_MOVED


# -- the writers' one door, checked against the recording stub ------------------------------------

from tests._support.events_stub import StubbedEvents, stubbed_events  # noqa: E402,F401 -- pytest fixture re-export
from tests._support.ledger_harness import predetermined_ledger  # noqa: E402,F401 -- pytest fixture re-export


def _mission_dir(tmp_path: Path, *, mission_id: str | None, definition: bool = True) -> Path:
    import json

    from tests._support.mission_definition import record_mission_type

    feature_dir = tmp_path / "kitty-specs" / "demo"
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(json.dumps({"mission_slug": "demo", **({"mission_id": mission_id} if mission_id else {})}), encoding="utf-8")
    if definition:
        record_mission_type(feature_dir, "software-dev")
    return feature_dir


def test_one_event_is_sent_under_the_missions_id_and_recorded_definition(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    from runtime.next.mission_definition import frozen_definition
    from specify_cli.status.mission_rows import record_mission_event
    from specify_cli.status.row_definition import revision_of

    mission = new_mission_id()
    feature_dir = _mission_dir(tmp_path, mission_id=mission)
    stubbed_events.read.serve_ledger(mission)

    record_mission_event(feature_dir, tmp_path, MissionRowType.SPECIFY_STARTED, {"actor": "claude", "mission_slug": "demo"}, actor="claude")

    (sent,) = stubbed_events.write.writes("mission-rows")
    row = sent.body["rows"][0]
    assert (sent.path, row["mission_id"], row["event_type"]) == (f"/api/v1/missions/{mission}/mission-rows", mission, "SpecifyStarted")
    recorded = frozen_definition(feature_dir)
    assert recorded is not None
    assert row["definition"]["definition_ref"] == "software-dev" and row["definition"]["revision"] == revision_of(recorded)
    assert sent.headers["Idempotency-Key"].startswith(f"{mission}:")


def test_a_mission_without_an_id_or_a_definition_sends_nothing(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    from specify_cli.status.mission_rows import MissionRowRefused, record_mission_event

    for kwargs, code in (
        ({"mission_id": None}, MissionRowRefused.NO_MISSION_ID),
        ({"mission_id": new_mission_id(), "definition": False}, MissionRowRefused.NO_DEFINITION),
    ):
        root = tmp_path / code
        with pytest.raises(MissionRowRefused) as excinfo:
            record_mission_event(_mission_dir(root, **kwargs), root, MissionRowType.SPECIFY_STARTED, {"actor": "claude", "mission_slug": "demo"}, actor="claude")
        assert excinfo.value.error_code == code
    assert stubbed_events.write.writes() == []


# -- only MissionCreated starts a ledger (FR-004; Operator ruling 28 Dec 2026) --------------------


def test_a_row_for_a_mission_with_no_ledger_is_refused_and_nothing_is_sent(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    from specify_cli.status.mission_rows import MissionRowRefused

    mission = new_mission_id()
    with pytest.raises(MissionRowRefused) as excinfo:
        record_mission_rows(tmp_path, mission, [_specify_started(mission)], actor="claude", idempotency_key="k")
    assert excinfo.value.error_code == MissionRowRefused.LEDGER_NOT_FOUND
    assert "12.x release" in str(excinfo.value) and "kitty-events/" in str(excinfo.value), "the message names both FR-004 routes"
    assert stubbed_events.write.writes() == []


def test_mission_created_starts_a_ledger_without_asking_whether_one_exists(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    mission = new_mission_id()
    record_mission_rows(tmp_path, mission, [_created(mission), _specify_started(mission)], actor="claude", idempotency_key="k")
    assert len(stubbed_events.write.writes("mission-rows")) == 1
    assert not [r for r in stubbed_events.read.requests if r.path.startswith(f"/api/v1/missions/{mission}")], "no ledger read for a create"


def test_another_read_refusal_is_not_taken_for_a_missing_ledger(predetermined_ledger: Any, tmp_path: Path) -> None:  # noqa: F811
    """Only not_found means 'no ledger': a service fault reading the overview propagates as itself, and nothing is sent."""
    from specify_cli.status.read_client import CoreReadCode, StatusReadRefused

    mission = new_mission_id()
    faulting = predetermined_ledger.read_seam(tmp_path)

    def overview(mission_id: str) -> object:
        raise StatusReadRefused(CoreReadCode.SERVICE_FAULT, "the read service failed")

    faulting.mission_overview = overview
    with ledger_services.bound_seams(predetermined_ledger.write_seam, lambda _root: faulting), pytest.raises(StatusReadRefused) as excinfo:
        record_mission_rows(tmp_path, mission, [_specify_started(mission)], actor="claude", idempotency_key="k")
    assert excinfo.value.code is CoreReadCode.SERVICE_FAULT
    assert predetermined_ledger.writes == []


@pytest.mark.integration
def test_the_real_service_would_take_such_a_row_so_core_refuses_it_first(bound: EventsServices) -> None:
    """The pinned service accepts any first row; Core's door is what refuses a ledger not started by MissionCreated."""
    from specify_cli.status.mission_rows import MissionRowRefused

    mission = new_mission_id()
    with pytest.raises(MissionRowRefused):
        record_mission_rows(bound.root, mission, [_specify_started(mission)], actor="claude", idempotency_key="k")
    record_mission_rows(bound.root, mission, [_created(mission)], actor="claude", idempotency_key="c")
    record_mission_rows(bound.root, mission, [_specify_started(mission)], actor="claude", idempotency_key="s")
    assert [row.row.actual_instance.event_type for row in mission_history(bound.root, mission).rows] == ["MissionCreated", "SpecifyStarted"]
