"""Mission-state repair never touches a stored ``status.events.jsonl`` (#2376, #4897).

The file is an archive of an earlier release: it can hold lane transitions, canonical lifecycle
events (``MissionCreated``, ...), Decision-Moment rows, ``retrospective.*`` rows and annotations,
for which it is the only record. The repair once quarantined such rows and emptied the log. It now
leaves the file's bytes alone, whatever they hold, while it still repairs ``meta.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.migration.mission_state import _repair_mission

pytestmark = pytest.mark.integration

_MISSION_ID = "01KWN9D0MJ79NK1T90RWYY2Y7R"
_AT = "2026-07-04T00:45:35+00:00"

_ROWS: dict[str, dict[str, object]] = {
    "lane transition": {"wp_id": "WP01", "from_lane": "planned", "to_lane": "claimed", "actor": "claude", "force": False, "execution_mode": "worktree"},
    "lifecycle event": {"event_type": "MissionCreated", "aggregate_id": _MISSION_ID, "payload": {"mission_slug": "m"}},
    "decision moment": {"event_type": "DecisionPointOpened", "payload": {"mission_id": _MISSION_ID, "input_key": "merge-strategy"}},
    "retrospective": {"event_name": "retrospective.completed", "payload": {"record_path": "kitty-specs/m/retrospective/record.md"}},
    "annotation": {"kind": "annotation", "wp_id": "WP01", "actor": "claude", "delta": {"subtasks": {"T001": "done"}}},
}


@pytest.mark.parametrize("rows", [*([name] for name in _ROWS), list(_ROWS)], ids=[*_ROWS, "all"])
def test_repair_leaves_the_stored_log_byte_identical(tmp_path: Path, rows: list[str]) -> None:
    mission_dir = tmp_path / "kitty-specs" / "m"
    mission_dir.mkdir(parents=True)
    meta_path = mission_dir / "meta.json"
    meta_path.write_text(
        json.dumps(
            {
                "mission_slug": "m",
                "mission_id": _MISSION_ID,
                "mission_type": "software-dev",
                "target_branch": "main",
                "created_at": "2026-07-04T00:45:00+00:00",
                "change_mode": "regular",
            }
        ),
        encoding="utf-8",
    )
    log = mission_dir / "status.events.jsonl"
    log.write_text(
        "".join(json.dumps({"event_id": f"01KWN9D0MJ79NK1T90RWYY2Y7{index}", "at": _AT, **_ROWS[name]}) + "\n" for index, name in enumerate(rows)),
        encoding="utf-8",
    )
    before = log.read_bytes()

    results = [_repair_mission(tmp_path, mission_dir) for _ in range(2)]

    assert [result.status for result in results] == ["updated", "unchanged"], [result.validation_errors for result in results]
    assert "change_mode" not in json.loads(meta_path.read_text(encoding="utf-8"))
    assert log.read_bytes() == before
    assert sorted(path.name for path in mission_dir.iterdir()) == ["meta.json", "status.events.jsonl"]
