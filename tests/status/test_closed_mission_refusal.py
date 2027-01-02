"""A Mission the Events services hold no ledger for is refused at every status door (T037, FR-004).

The Mission is what an earlier release leaves behind: its directory, its work packages and its
stored status logs, but no ledger. Every command that reads or writes status refuses it by one
code, names both ways on, changes none of the stored logs and starts no ledger.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._support.mission_layout import mission_dir_of
from tests._support.default_mission_journey import Journey, git, start_default_mission
from tests._support.events_services import new_mission_id

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_CODE = "MISSION_LEDGER_NOT_FOUND"
_STORED_LOGS = ("status.events.jsonl", "mission-events.jsonl")
_STORED_ROW = b'{"event_id": "01JAAAA0000000000000000001", "wp_id": "WP01", "from_lane": "genesis", "to_lane": "planned"}\n'

#: Every command that reads or writes a Mission's status; ``{m}`` is the Mission slug.
_DOORS = {
    "tasks status": "agent tasks status --mission {m}",
    "move-task": "agent tasks move-task WP01 --to claimed --agent claude --mission {m}",
    "mark-status": "agent tasks mark-status T1 --status done --mission {m}",
    "status emit": "agent status emit WP01 --to claimed --actor claude --mission {m}",
    "status validate": "agent status validate --mission {m}",
    "next": "next --agent claude --mission {m}",
    "implement": "agent action implement WP01 --agent claude --mission {m}",
    "review": "agent action review WP01 --agent claude --mission {m}",
    "finalize-tasks": "agent mission finalize-tasks --mission {m}",
    "decision open": "agent decision open --flow plan --slot-key plan.x --input-key x --question Which? --mission {m}",
    "retrospect create": "retrospect create --mission {m}",
    "accept": "accept --mission {m} --no-commit",
    "consolidate": "consolidate --mission {m}",
    "status doctor": "agent status doctor --json --mission {m}",
}


@pytest.fixture(scope="module")
def closed(module_real_events: None, tmp_path_factory: pytest.TempPathFactory) -> Journey:
    """A finalized Mission under an id the services have never seen, with an earlier release's logs beside it."""
    journey = start_default_mission(tmp_path_factory.mktemp("closed"), {"WP01": "src/a/**", "WP02": "src/b/**"})
    mission = _mission(journey)
    meta = json.loads((mission / "meta.json").read_text(encoding="utf-8"))
    meta |= {"mission_id": new_mission_id(), "accepted_at": "2026-05-01T10:00:00+00:00"}
    (mission / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    for name in _STORED_LOGS:
        (mission / name).write_bytes(_STORED_ROW)
    git(mission, "add", "-A")
    git(mission, "commit", "-qm", "an earlier release's Mission")
    return journey


def _mission(journey: Journey) -> Path:
    return mission_dir_of(journey.repo, journey.slug)


@pytest.mark.parametrize("door", _DOORS)
def test_every_status_door_refuses_and_changes_nothing(closed: Journey, door: str) -> None:
    head = git(closed.repo, "rev-parse", "HEAD")

    refused = closed.sk(*_DOORS[door].format(m=closed.slug).split())

    said = refused.stdout + refused.stderr
    assert refused.returncode != 0, said
    assert _CODE in said
    assert "3.2.7" in said and "agent mission create" in said, "both ways on are named"
    assert [(_mission(closed) / name).read_bytes() for name in _STORED_LOGS] == [_STORED_ROW, _STORED_ROW]
    assert git(closed.repo, "rev-parse", "HEAD") == head
    assert _CODE in closed.sk("agent", "tasks", "status", "--mission", closed.slug).stdout, "no door started a ledger"
