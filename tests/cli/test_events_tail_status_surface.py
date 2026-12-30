"""``events tail`` follows the Mission's ledger through the Events read service (``--log status``, the default).

The rows are the same from every checkout, in record order; a resume names the last ``event_id`` consumed; a read
the services refuse is named on stderr. Every invocation is ``--once`` or ``--max-events N``, so no test blocks.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner, Result
from ulid import ULID

from specify_cli.cli.commands import events as events_cli
from specify_cli.status import StatusEvent, read_events, served_status
from tests._factories.coord_mission import COORD_TOPOLOGIES, CoordMission, make_coord_mission
from tests._support.status_seed import seed_status_event, start_ledger

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()

# Production mounts ``events.app`` under a named group; a bare single-command
# Typer app would collapse ``tail`` (see test_events_tail.py's docstring).
_root_app = typer.Typer()
_root_app.add_typer(events_cli.app, name="events")


def _tail(repo_root: Path, mission: str, *extra: str) -> Result:
    return runner.invoke(_root_app, ["events", "tail", "--mission", mission, *extra], env={"SPECIFY_REPO_ROOT": str(repo_root)})


def _planned(wp_id: str) -> StatusEvent:
    return StatusEvent.from_dict(
        {
            "actor": "claude",
            "at": "2026-10-27T12:00:00+00:00",
            "event_id": str(ULID()),
            "execution_mode": "worktree",
            "force": False,
            "from_lane": "genesis",
            "mission_slug": "m",
            "to_lane": "planned",
            "wp_id": wp_id,
        }
    )


def _rows(result: Result) -> list[dict[str, object]]:
    assert result.exit_code == 0, result.output
    return [json.loads(line) for line in result.stdout.splitlines()]


@pytest.fixture(params=COORD_TOPOLOGIES)
def coord(request: pytest.FixtureRequest, tmp_path: Path) -> CoordMission:
    mission = make_coord_mission(tmp_path, request.param, materialized=True)
    for wp_id in ("WP01", "WP02"):
        seed_status_event(mission.root_mission_dir, _planned(wp_id))
    return mission


def test_once_prints_the_ledger_in_record_order(coord: CoordMission) -> None:
    rows = _rows(_tail(coord.repo_root, coord.mission_dir_name, "--json", "--once"))

    transitions = [row for row in rows if row["kind"] == "transition"]
    assert [row["event_id"] for row in transitions] == [event.event_id for event in read_events(coord.root_mission_dir)]
    assert transitions
    assert [row["event_id"] for row in rows] == sorted(str(row["event_id"]) for row in rows)


def test_resume_prints_only_the_rows_after_the_named_event(coord: CoordMission) -> None:
    everything = _rows(_tail(coord.repo_root, coord.mission_dir_name, "--json", "--once"))
    first = str(everything[0]["event_id"])

    assert _rows(_tail(coord.repo_root, coord.mission_dir_name, "--json", "--once", "--from-event", first)) == everything[1:]


@pytest.mark.timeout(60)
def test_the_stream_prints_a_row_recorded_after_it_started(coord: CoordMission, monkeypatch: pytest.MonkeyPatch) -> None:
    everything = _rows(_tail(coord.repo_root, coord.mission_dir_name, "--json", "--once"))

    def _record_one(_seconds: float) -> None:
        seed_status_event(coord.root_mission_dir, _planned("WP77"))

    follow = served_status.follow_served_rows

    def _following(feature_dir: Path, kind: str, *, after: str | None = None) -> Iterator[dict[str, object]]:
        return follow(feature_dir, kind, after=after, sleep_fn=_record_one)

    monkeypatch.setattr(events_cli, "follow_served_rows", _following)

    rows = _rows(_tail(coord.repo_root, coord.mission_dir_name, "--json", "--max-events", str(len(everything) + 1)))

    assert rows[:-1] == everything
    assert rows[-1]["wp_id"] == "WP77"


def test_the_mission_kind_prints_the_missions_own_rows(coord: CoordMission) -> None:
    start_ledger(coord.root_mission_dir)

    rows = _rows(_tail(coord.repo_root, coord.mission_dir_name, "--log", "mission", "--json", "--once"))

    assert rows[0]["event_type"] == "MissionCreated"
    assert all("event_id" in row and "wp_id" not in row for row in rows)
    assert _rows(_tail(coord.repo_root, coord.mission_dir_name, "--log", "mission", "--json", "--once", "--from-event", str(rows[0]["event_id"]))) == rows[1:]


def test_the_default_output_is_one_readable_line_per_row(coord: CoordMission) -> None:
    result = _tail(coord.repo_root, coord.mission_dir_name, "--once")

    assert result.exit_code == 0, result.output
    assert all(line.split(" ")[1] in {"transition", "annotation"} for line in result.stdout.splitlines())


def test_a_mission_without_a_ledger_is_refused_by_name(tmp_path: Path) -> None:
    mission_dir = tmp_path / "kitty-specs" / "no-ledger"
    mission_dir.mkdir(parents=True)
    (tmp_path / ".kittify").mkdir()
    (mission_dir / "meta.json").write_text(json.dumps({"mission_slug": "no-ledger", "mission_id": "01KVNQWDGERZ0000000000000A"}), encoding="utf-8")

    result = _tail(tmp_path, "no-ledger", "--once")

    assert result.exit_code == 1
    assert result.stdout == ""
    assert json.loads(result.stderr)["error"] == "MISSION_LEDGER_NOT_FOUND"


@pytest.mark.parametrize(
    "extra",
    [("--from-offset", "0"), ("--log", "ops", "--from-event", "01KVNQWDGERZ0000000000000A")],
    ids=["byte offset on the ledger", "event id on a file"],
)
def test_a_cursor_of_the_other_sort_is_a_usage_error(tmp_path: Path, extra: tuple[str, ...]) -> None:
    result = _tail(tmp_path, "any", "--once", *extra)

    assert result.exit_code == 2
    assert json.loads(result.stderr)["error"] == "usage_error"
