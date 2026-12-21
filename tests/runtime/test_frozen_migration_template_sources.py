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

import yaml

from specify_cli.mission import Mission

pytestmark = [pytest.mark.fast]

_MINIMAL_CONFIG = {
    "name": "Research",
    "description": "A project-local mission configuration",
    "version": "1.0.0",
    "domain": "research",
    "workflow": {"phases": [{"name": "gather", "description": "Collect data"}]},
    "artifacts": {"required": ["spec.md"], "optional": []},
}


def test_project_mission_keeps_its_own_templates_dir(tmp_path: Path) -> None:
    project_mission = tmp_path / ".kittify" / "missions" / "research"
    project_mission.mkdir(parents=True)
    (project_mission / "mission.yaml").write_text(yaml.safe_dump(_MINIMAL_CONFIG), encoding="utf-8")

    assert Mission(project_mission).templates_dir == project_mission / "templates"
