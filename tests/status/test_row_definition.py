"""The ``definition`` Core puts on Events 13 rows (Mission research R-2), checked against the real pinned services.

The reference is built from a Mission's recorded definition, the copy ``agent mission create`` freezes,
and must be accepted by the write service and served back unchanged by the read service. A definition
that cannot name what a row needs is refused by name before anything is sent.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from runtime.next.mission_definition import frozen_definition
from specify_cli.status.row_definition import (
    DefinitionMarkerKind,
    RowDefinitionRefused,
    mission_row_definition,
    revision_of,
    work_package_row_definition,
)
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
    transition_unit,
)
from tests._support.mission_definition import record_mission_type


@pytest.fixture
def recorded(tmp_path: Path) -> Any:
    feature_dir = tmp_path / "kitty-specs" / "demo"
    feature_dir.mkdir(parents=True)
    record_mission_type(feature_dir, "software-dev")
    definition = frozen_definition(feature_dir)
    assert definition is not None
    return definition


@pytest.fixture
def services(events_services: EventsServices) -> Iterator[EventsServices]:  # noqa: F811 -- the imported fixture, requested by name
    yield events_services


def test_a_work_package_row_names_the_type_its_lifecycle_and_the_verified_fingerprint(recorded: Any) -> None:
    reference = work_package_row_definition(recorded)

    assert reference.definition_ref == recorded.id == "software-dev"
    assert reference.lifecycle_id == recorded.lifecycle.id
    assert reference.revision == f"sha256:{recorded.digest}"
    assert reference.revision == f"sha256:{recorded.provenance['sha256']}", "the revision is the fingerprint frozen_definition verified"


def test_a_definition_without_a_lifecycle_has_no_work_package_rows(recorded: Any) -> None:
    with pytest.raises(RowDefinitionRefused) as excinfo:
        work_package_row_definition(dataclasses.replace(recorded, lifecycle=None))
    assert excinfo.value.error_code == RowDefinitionRefused.NO_LIFECYCLE


def test_a_definition_without_a_fingerprint_names_no_revision(recorded: Any) -> None:
    with pytest.raises(RowDefinitionRefused) as excinfo:
        revision_of(dataclasses.replace(recorded, digest=""))
    assert excinfo.value.error_code == RowDefinitionRefused.NO_FINGERPRINT


def test_a_mission_row_is_referenced_when_recorded_and_marked_only_when_told_which_marker(recorded: Any) -> None:
    referenced = mission_row_definition(recorded).actual_instance
    assert (referenced.definition_ref, referenced.lifecycle_id, referenced.revision) == ("software-dev", recorded.lifecycle.id, revision_of(recorded))
    without_lifecycle = mission_row_definition(dataclasses.replace(recorded, lifecycle=None)).actual_instance
    assert without_lifecycle.lifecycle_id is None

    assert mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED).actual_instance.marker == "ungoverned"
    with pytest.raises(ValueError, match="explicit marker"):
        mission_row_definition(None)
    with pytest.raises(ValueError, match="referenced, not marked"):
        mission_row_definition(recorded, marker=DefinitionMarkerKind.USER_DEFINED)


@pytest.mark.integration
def test_the_reference_is_accepted_and_served_back_unchanged(services: EventsServices, recorded: Any) -> None:
    mission = new_mission_id()
    unit = transition_unit(mission, "WP01", None, recorded.lifecycle.initial)
    unit.transition.definition = work_package_row_definition(recorded)

    services.write_seam().record_transition_unit(mission, unit, idempotency_key=f"{mission}:1")

    served = services.read_seam().wp_history(mission).rows[0].row.actual_instance.definition
    assert (served.definition_ref, served.lifecycle_id, served.revision) == ("software-dev", recorded.lifecycle.id, revision_of(recorded))


@pytest.mark.integration
def test_history_is_served_in_receipt_order_not_by_the_writers_clock(services: EventsServices, recorded: Any) -> None:
    """Events 13 orders a ledger by ``event_id`` (receipt), where Events 12 sorted by the writer's ``at``.

    Two moves of different work packages whose ``at`` runs backwards are served in the order they were
    received; Core reads that order as given and re-sorts nothing.
    """
    mission = new_mission_id()
    seam = services.write_seam()
    initial = recorded.lifecycle.initial
    later = transition_unit(mission, "WP01", None, initial, at="2026-12-28T08:00:00+00:00")
    earlier = transition_unit(mission, "WP02", None, initial, at="2026-12-28T07:00:00+00:00")
    for unit in (later, earlier):
        unit.transition.definition = work_package_row_definition(recorded)

    first = seam.record_transition_unit(mission, later, idempotency_key=f"{mission}:1")
    second = seam.record_transition_unit(mission, earlier, idempotency_key=f"{mission}:2")

    history = services.read_seam().wp_history(mission)
    assert [row.event_id for row in history.rows] == [*first, *second]
    assert [row.row.actual_instance.wp_id for row in history.rows] == ["WP01", "WP02"]
