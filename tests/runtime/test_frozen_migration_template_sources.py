"""A project Mission keeps its own ``templates/`` directory (``specify_cli.mission.Mission``).

This module used to guard the frozen, migration-only template forks under
``specify_cli/missions/*/templates/`` (#5280). Their last consumer, the fork
fingerprint of the retired ``4.0.0rc8_retire_stale_mission_template_forks``
migration, was retired under the Operator's ruling (b) of 20 December 2026, and
WP10 of Mission ``core-consumes-only-01MA3P9W`` deleted the trees with the two
tests that pinned them (recorded in ``tests/architectural/data/removed_tests.json``).
"""

from __future__ import annotations

from pathlib import Path

import pytest

import specify_cli
from specify_cli.mission import Mission

pytestmark = [pytest.mark.fast]

_PACKAGED_MISSIONS = Path(specify_cli.__file__).resolve().parent / "missions"


def test_project_mission_keeps_its_own_templates_dir(tmp_path: Path) -> None:
    project_mission = tmp_path / ".kittify" / "missions" / "research"
    project_mission.mkdir(parents=True)
    (project_mission / "mission.yaml").write_bytes((_PACKAGED_MISSIONS / "research" / "mission.yaml").read_bytes())

    assert Mission(project_mission).templates_dir == project_mission / "templates"
