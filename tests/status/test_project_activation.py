"""A ledger row names its project by the Charter activation, or is not written (spec-kitty-events#461).

The id cannot be added to a row later. So Core sends it on every write of a connected project, sends none
for a project without Charter, and refuses a write whose pointer it cannot read (Operator ruling 2026-12-29).
The writes run through Core's real client against the recording stub; the last test reads the id back
from the real services.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import openkitty_events_mission_write_client as wire
import pytest

from specify_cli.status import ledger_services
from specify_cli.status.write_client import CoreWriteCode, EventsWriteClient, StatusWriteRefused
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
    transition_batch,
    transition_unit,
)
from tests._support.events_stub import StubbedEvents

_ACTIVATION = "01M5Z4Q2R8T6V9W3X5Y7Z1A2B4"
_AT = "2026-12-29T12:00:00+00:00"


def _connect(root: Path, body: str | None = None) -> None:
    pointer = root / ".kittify" / "charter" / "charter-service.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(body if body is not None else json.dumps({"activation_id": _ACTIVATION, "revision": "adopted"}), encoding="utf-8")


def _row(kind: str, mission: str, **members: Any) -> dict[str, Any]:
    return {"kind": kind, "mission_id": mission, "wp_id": "WP01", "at": _AT, "actor": "claude", **members}


def _annotation(seam: EventsWriteClient, mission: str) -> None:
    seam.record_annotation(mission, wire.AnnotationRow.from_dict(_row("annotation", mission, delta={"note": "Superseded."})), idempotency_key="k")


def _fact(seam: EventsWriteClient, mission: str) -> None:
    payload = {
        "fact_type": "emission",
        "attempt_id": new_mission_id(),
        "event": {"namespace": "com.acme", "type": "review.requested.v1"},
        "transition": {"from": "for_review", "to": "in_review", "event": "start_review"},
        "action_index": 0,
        "definition": {"lifecycle_id": "work-package", "definition_ref": "kitty-specs/demo/mission-type/", "revision": "sha256:1f0c6e0d"},
    }
    seam.record_operational_fact(mission, wire.OperationalFactRow.from_dict(_row("operational_fact", mission, payload=payload)), idempotency_key="k")


def _mission_rows(seam: EventsWriteClient, mission: str) -> None:
    row = {
        "event_type": "SpecifyStarted",
        "mission_id": mission,
        "at": _AT,
        "definition": {"marker": "ungoverned"},
        "payload": {"actor": "claude", "mission_slug": "demo"},
    }
    seam.record_mission_rows(mission, wire.MissionRowsRequest.from_dict({"context": {"actor": "claude"}, "rows": [row]}), idempotency_key="k")


def _transition(seam: EventsWriteClient, mission: str) -> None:
    seam.record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key="k")


def _batch(seam: EventsWriteClient, mission: str) -> None:
    seam.record_transition_batch(mission, transition_batch(mission, [("WP01", None, "planned"), ("WP02", None, "planned")]), idempotency_key="k")


@pytest.mark.parametrize("write", [_transition, _batch, _annotation, _fact, _mission_rows])
def test_every_write_of_a_connected_project_names_its_activation(
    tmp_path: Path, stubbed_events: StubbedEvents, write: Callable[[EventsWriteClient, str], None]
) -> None:
    _connect(tmp_path)

    write(ledger_services.write_seam(tmp_path), new_mission_id())

    assert [sent.headers.get("Activation-Id") for sent in stubbed_events.write.writes()] == [_ACTIVATION]


def test_a_project_without_charter_names_none(tmp_path: Path, stubbed_events: StubbedEvents) -> None:
    _transition(ledger_services.write_seam(tmp_path), new_mission_id())

    (sent,) = stubbed_events.write.writes()
    assert "Activation-Id" not in sent.headers


@pytest.mark.parametrize(
    "body",
    [
        "{not json",
        json.dumps({"revision": "adopted"}),
        json.dumps({"activation_id": "my project", "revision": "adopted"}),
        json.dumps({"activation_id": "a" * 129, "revision": "adopted"}),
    ],
    ids=["not-json", "no-activation", "a-space", "too-long"],
)
def test_a_pointer_that_names_no_usable_activation_refuses_the_write(tmp_path: Path, stubbed_events: StubbedEvents, body: str) -> None:
    _connect(tmp_path, body)

    with pytest.raises(StatusWriteRefused) as refused:
        _transition(ledger_services.write_seam(tmp_path), new_mission_id())

    assert refused.value.code is CoreWriteCode.POINTER_UNREADABLE
    assert refused.value.error_code == "CHARTER_POINTER_UNREADABLE"
    assert stubbed_events.write.writes() == []


def test_a_repair_names_no_activation_and_runs_on_an_unreadable_pointer(tmp_path: Path, stubbed_events: StubbedEvents) -> None:
    """A repair appends no row, so there is nothing to identify; the stub, given no answer, says so by name."""
    _connect(tmp_path, "{not json")

    with pytest.raises(StatusWriteRefused) as refused:
        ledger_services.write_seam(tmp_path).repair_status_log(new_mission_id(), wire.StatusLogRepairRequest.from_dict({"context": {"actor": "claude"}}))

    assert refused.value.code is CoreWriteCode.LEDGER_NOT_FOUND
    (sent,) = stubbed_events.write.writes()
    assert "Activation-Id" not in sent.headers


@pytest.mark.git_repo
def test_a_linked_worktree_reads_the_main_checkouts_pointer(tmp_path: Path) -> None:
    """The ledgers are the main checkout's, and a branch cut before the project was connected has no pointer."""
    root = tmp_path / "repo"
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "root"], check=True)
    subprocess.run([*git, "worktree", "add", "-q", "--detach", str(tmp_path / "linked")], check=True)
    _connect(root)
    mission_dir = tmp_path / "linked" / "kitty-specs" / "demo"
    mission_dir.mkdir(parents=True)

    assert ledger_services.project_activation(mission_dir) == _ACTIVATION


@pytest.mark.integration
def test_the_services_store_and_serve_the_activation(events_services: EventsServices, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811 -- the fixture
    monkeypatch.setattr(ledger_services, "project_activation", lambda _root: _ACTIVATION)
    mission = new_mission_id()
    with ledger_services.bound_launcher(events_services.launcher):
        _transition(ledger_services.write_seam(events_services.root), mission)

    (stored,) = events_services.read_seam().wp_history(mission).rows
    assert stored.activation_id == _ACTIVATION
