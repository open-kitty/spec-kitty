"""``agent status doctor --fix`` repairs a torn ledger through the real pinned Events services (T098)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent import status as status_command
from specify_cli.status import ledger_services
from specify_cli.status.models import Lane
from specify_cli.status.served_status import served_snapshot
from specify_cli.status.write_client import StatusWriteRefused
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
)
from tests.status.test_served_status import _Mission

pytestmark = pytest.mark.integration


@dataclass
class _Case:
    mission: _Mission
    storage: Path
    root: Path

    def ledger(self, name: str = "status.events.jsonl") -> Path:
        return self.storage / self.mission.mission_id / name

    def doctor(self, monkeypatch: pytest.MonkeyPatch, *options: str) -> tuple[int, dict[str, object]]:
        monkeypatch.setattr(status_command, "_status_dir_for_command", lambda *_a, **_k: (self.mission.dir, self.mission.dir.name, self.root))
        result = CliRunner().invoke(status_command.app, ["doctor", "--json", *options])
        return result.exit_code, json.loads(result.stdout)


@pytest.fixture
def case(events_services: EventsServices) -> Iterator[_Case]:  # noqa: F811
    with ledger_services.bound_launcher(events_services.launcher):
        mission = _Mission(events_services.root)
        mission.start()
        mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
        yield _Case(mission, events_services.storage_dir, events_services.root)


def _errors(report: dict[str, object]) -> list[str]:
    findings = report["findings"]
    assert isinstance(findings, list)
    return [finding["message"] for finding in findings if finding["category"] == "event_log_error"]


def test_a_torn_last_row_refuses_writes_until_fix_moves_it_aside(case: _Case, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = case.ledger().read_bytes()
    case.ledger().write_bytes(whole + b'{"kind":"transition","wp_id":"WP')

    with pytest.raises(StatusWriteRefused) as refused:
        case.mission.move("WP01", Lane.PLANNED, Lane.CLAIMED)
    assert "agent status doctor" in str(refused.value) and "--fix" in str(refused.value)
    _, report = case.doctor(monkeypatch, "--fix")

    repairs = report["repairs"]
    assert isinstance(repairs, list)
    assert [(repair["ledger"], repair["action"]) for repair in repairs] == [("status", "quarantined"), ("mission", "none")]
    assert case.ledger().read_bytes() == whole
    assert case.ledger(repairs[0]["quarantined_file"]).exists()
    case.mission.move("WP01", Lane.PLANNED, Lane.CLAIMED)
    assert served_snapshot(case.mission.dir).work_packages["WP01"]["lane"] == Lane.CLAIMED.value


def test_a_complete_unreadable_line_is_reported_and_left_alone(case: _Case, monkeypatch: pytest.MonkeyPatch) -> None:
    broken = case.ledger().read_bytes() + b"not a row\n"
    case.ledger().write_bytes(broken)

    exit_code, report = case.doctor(monkeypatch, "--fix")

    assert exit_code == 1
    assert "1 unparseable line(s); repair them by hand" in _errors(report)[0]
    assert "STATUS_LEDGER_UNPARSEABLE" in _errors(report)[0]
    repairs = report["repairs"]
    assert isinstance(repairs, list) and repairs[0]["action"] == "none" and repairs[0]["readable"] is False
    assert case.ledger().read_bytes() == broken


def test_a_mission_without_a_ledger_is_named_and_gets_none(events_services: EventsServices, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    with ledger_services.bound_launcher(events_services.launcher):
        case = _Case(_Mission(events_services.root), events_services.storage_dir, events_services.root)
        fixed, refusal = case.doctor(monkeypatch, "--fix")

    assert fixed == 1 and "MISSION_LEDGER_NOT_FOUND" in str(refusal)
    assert not case.ledger().parent.exists()
