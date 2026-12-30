"""The shared status-row factory makes rows the ledger serves back as the lanes they name, and names the recorded definition.

``transition_row`` is what tests seed a Mission's status with, so the guarantee is
that the served status shows the lanes the rows say. And
``definition_ref_for`` returns the reference data-model.md's row names: the recorded
lifecycle id, the Mission Type id and the recorded digest; a Mission with no
recorded lifecycle has none to name.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.next.mission_definition import frozen_definition
from specify_cli.status.reducer import materialize_snapshot
from tests._support.mission_definition import record_mission_type, record_without_lifecycle
from tests._support.status_rows import definition_ref_for, transition_row
from tests._support.status_seed import seed_status_rows

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_rows_the_factory_makes_are_served_as_the_lanes_they_name(tmp_path: Path) -> None:
    rows = [
        transition_row("WP01", "planned", "claimed", mission_slug="m"),
        transition_row("WP01", "claimed", "in_progress", mission_slug="m"),
        transition_row("WP02", "planned", "canceled", force=True, reason="out of scope", mission_slug="m"),
    ]

    seed_status_rows(tmp_path, rows)
    snapshot = materialize_snapshot(tmp_path)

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
