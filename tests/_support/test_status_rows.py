"""The shared status-row factory writes rows Core's status store reads, and names the recorded definition.

``transition_row`` / ``write_rows`` are what tests build a status log with, so the
guarantee is that Core's own reader folds them to the lanes the rows say. And
``definition_ref_for`` returns the reference data-model.md's row names: the recorded
lifecycle id, the Mission Type id and the recorded digest; a Mission with no
recorded lifecycle has none to name.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.next.mission_definition import frozen_definition
from specify_cli.status.reducer import reduce
from specify_cli.status.store import EVENTS_FILENAME, read_events
from tests._support.mission_definition import record_mission_type, record_without_lifecycle
from tests._support.status_rows import definition_ref_for, transition_row, write_rows

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_rows_the_factory_writes_fold_to_the_lanes_they_name(tmp_path: Path) -> None:
    rows = [
        transition_row("WP01", "planned", "claimed", mission_slug="m"),
        transition_row("WP01", "claimed", "in_progress", mission_slug="m"),
        transition_row("WP02", "planned", "canceled", force=True, reason="out of scope", mission_slug="m"),
    ]

    write_rows(tmp_path / EVENTS_FILENAME, rows)
    snapshot = reduce(read_events(tmp_path))

    assert {wp: state["lane"] for wp, state in snapshot.work_packages.items()} == {"WP01": "in_progress", "WP02": "canceled"}


def test_the_definition_reference_names_the_recorded_lifecycle_type_and_digest(tmp_path: Path) -> None:
    record_mission_type(tmp_path, "software-dev")

    reference = definition_ref_for(tmp_path)

    recorded = frozen_definition(tmp_path)
    assert recorded is not None
    assert reference == {"lifecycle_id": "work-package", "definition_ref": "software-dev", "revision": f"sha256:{recorded.digest}"}


def test_a_mission_without_a_recorded_lifecycle_has_no_definition_reference(tmp_path: Path) -> None:
    record_without_lifecycle(tmp_path)

    with pytest.raises(ValueError, match="declares no work-package lifecycle"):
        definition_ref_for(tmp_path)


def test_a_mission_that_records_no_definition_has_no_definition_reference(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="records no Mission Type definition"):
        definition_ref_for(tmp_path)
