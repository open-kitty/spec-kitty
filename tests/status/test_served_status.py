"""Core's status models read from the Events read service, checked against the real pinned services (FR-001, FR-021)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from ulid import ULID

from runtime.next.event_bridge import WorkPackageTransition
from specify_cli.events.service_bridge import ServiceEventBridge
from specify_cli.status import ledger_services
from specify_cli.status.claim_release import planned_claim_release_fields
from specify_cli.status.emit import claim_policy_metadata
from specify_cli.status.mission_rows import MissionRowRefused, record_mission_rows
from specify_cli.status.models import InnerStateChanged, Lane, ReviewOverride, ReviewResult, StatusEvent, WPInnerStateDelta
from specify_cli.status.read_client import StatusReadRefused
from specify_cli.status.reducer import event_sourced_review_result
from specify_cli.status.served_status import served_snapshot, served_stream
from specify_cli.status.write_client import StatusWriteRefused
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
)
from tests._support.mission_definition import record_mission_type
from tests.status.test_service_bridge import _created

pytestmark = pytest.mark.integration

_IMPLEMENTER = {"role": "implementer", "profile": "python-pedro", "tool": "claude", "model": "opus"}
_REVIEWER = {"role": "reviewer", "profile": "reviewer-renata", "tool": "codex", "model": None}


class _Mission:
    """A Mission with a started ledger; each move is one write through the EventBridge adapter."""

    def __init__(self, root: Path) -> None:
        self.mission_id = new_mission_id()
        self.dir = root / "kitty-specs" / f"demo-{ULID()}"
        self.dir.mkdir(parents=True)
        (self.dir / "meta.json").write_text(json.dumps({"mission_id": self.mission_id, "mission_slug": self.dir.name, "mission_type": "software-dev"}))
        record_mission_type(self.dir, "software-dev")
        self._minute = 0

    def start(self) -> None:
        record_mission_rows(self.dir, self.mission_id, [_created(self.mission_id)], actor="claude", idempotency_key=f"{self.mission_id}:create")

    def event(self, source: Lane, target: Lane, *, at: str) -> StatusEvent:
        """An unsent move of WP01."""
        facts: dict[str, Any] = {"force": False, "execution_mode": "worktree", "mission_slug": self.dir.name, "mission_id": self.mission_id}
        return StatusEvent(event_id=str(ULID()), wp_id="WP01", from_lane=source, to_lane=target, at=at, actor=_IMPLEMENTER, **facts)

    def move(self, wp_id: str, source: Lane, target: Lane, *, delta: dict[str, Any] | None = None, **facts: Any) -> None:
        self._minute += 1
        at = f"2026-12-28T10:{self._minute:02d}:00+00:00"
        actor = facts.pop("actor", _IMPLEMENTER)
        fields: dict[str, Any] = {"force": False, "execution_mode": "worktree", "mission_slug": self.dir.name, "mission_id": self.mission_id, **facts}
        event = StatusEvent(event_id=str(ULID()), wp_id=wp_id, from_lane=source, to_lane=target, at=at, actor=actor, **fields)
        note = [] if delta is None else [InnerStateChanged(event_id=str(ULID()), wp_id=wp_id, at=at, actor=actor, delta=WPInnerStateDelta(**delta))]
        ServiceEventBridge().record_work_package_transition(WorkPackageTransition(self.dir, (event, *note)))


@pytest.fixture
def mission(events_services: EventsServices) -> Iterator[_Mission]:  # noqa: F811
    with ledger_services.bound_launcher(events_services.launcher):
        yield _Mission(events_services.root)


def test_the_snapshot_holds_position_claim_and_counts(mission: _Mission) -> None:
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    mission.move("WP02", Lane.GENESIS, Lane.PLANNED)
    mission.move("WP01", Lane.PLANNED, Lane.CLAIMED, policy_metadata=claim_policy_metadata(None, "claude"), delta={"subtasks": {"T001": Lane.PLANNED}})

    snapshot = served_snapshot(mission.dir)

    claimed = snapshot.work_packages["WP01"]
    assert (claimed["lane"], claimed["agent"], claimed["implementer_of_record"], claimed["subtasks"]) == ("claimed", "claude", "claude", {"T001": "planned"})
    assert claimed["last_transition_at"] == "2026-12-28T10:03:00+00:00"
    assert snapshot.work_packages["WP02"]["lane"] == "planned"
    assert (snapshot.summary["claimed"], snapshot.summary["planned"], snapshot.summary["done"]) == (1, 1, 0)
    assert (snapshot.event_count, snapshot.last_event_id) == (3, claimed["last_event_id"])
    assert (snapshot.mission_slug, snapshot.mission_type) == (mission.dir.name, "software-dev")


def test_a_work_package_sent_back_keeps_its_implementer_and_loses_its_claim(mission: _Mission) -> None:
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    mission.move("WP01", Lane.PLANNED, Lane.CLAIMED, policy_metadata=claim_policy_metadata(None, "claude"))
    mission.move("WP01", Lane.CLAIMED, Lane.PLANNED, delta=planned_claim_release_fields())

    state = served_snapshot(mission.dir).work_packages["WP01"]
    assert (state["lane"], state["implementer_of_record"]) == ("planned", "claude")
    assert "agent" not in state

    release = served_stream(mission.dir).annotations[-1].delta
    assert release.release_runtime_claim
    assert release.review is not None and release.review.is_release_sentinel


def test_a_review_claim_does_not_make_the_reviewer_the_implementer(mission: _Mission) -> None:
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    mission.move("WP01", Lane.PLANNED, Lane.CLAIMED, policy_metadata=claim_policy_metadata(None, "claude"))
    mission.move("WP01", Lane.CLAIMED, Lane.FOR_REVIEW)
    mission.move("WP01", Lane.FOR_REVIEW, Lane.IN_REVIEW, actor=_REVIEWER, policy_metadata=claim_policy_metadata(None, "codex", implements=False))

    state = served_snapshot(mission.dir).work_packages["WP01"]
    assert (state["agent"], state["implementer_of_record"]) == ("codex", "claude")


def test_a_verdict_counts_until_the_work_package_leaves_review_without_one(mission: _Mission) -> None:
    """The service keeps serving the last verdict; after a later review ended with none, it decides nothing."""
    rejected = ReviewResult(reviewer="codex", verdict="changes_requested", reference="feedback://demo/WP01/1")
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    mission.move("WP01", Lane.PLANNED, Lane.CLAIMED)
    mission.move("WP01", Lane.CLAIMED, Lane.IN_PROGRESS)
    mission.move("WP01", Lane.IN_PROGRESS, Lane.FOR_REVIEW)
    mission.move("WP01", Lane.FOR_REVIEW, Lane.IN_REVIEW, actor=_REVIEWER)
    mission.move("WP01", Lane.IN_REVIEW, Lane.PLANNED, actor=_REVIEWER, review_result=rejected)

    assert event_sourced_review_result(mission.dir, "WP01").result == rejected

    mission.move("WP01", Lane.PLANNED, Lane.CLAIMED)
    mission.move("WP01", Lane.CLAIMED, Lane.FOR_REVIEW)
    mission.move("WP01", Lane.FOR_REVIEW, Lane.IN_REVIEW, actor=_REVIEWER)

    assert event_sourced_review_result(mission.dir, "WP01").result == rejected

    mission.move("WP01", Lane.IN_REVIEW, Lane.PLANNED)

    assert event_sourced_review_result(mission.dir, "WP01").result is None


def test_history_is_served_in_the_order_it_was_recorded_with_its_facts(mission: _Mission) -> None:

    override = ReviewOverride(at="2026-12-28T09:00:00+00:00", actor="operator", wp_id="WP01", reason="superseded")
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED, policy_metadata={"lane_head": "abc"}, delta={"review": override})
    mission.move("WP02", Lane.GENESIS, Lane.PLANNED, reason="ready", reason_source="operator")

    stream = served_stream(mission.dir)

    first, second = stream.transitions
    assert (first.wp_id, first.from_lane, first.to_lane, first.policy_metadata) == ("WP01", Lane.GENESIS, Lane.PLANNED, {"lane_head": "abc"})
    assert (first.actor, first.mission_id, first.mission_slug) == (_IMPLEMENTER, mission.mission_id, mission.dir.name)
    assert (second.reason, second.reason_source) == ("ready", "operator")
    assert first.event_id < second.event_id
    assert [annotation.delta.review for annotation in stream.annotations] == [override]


def test_a_mission_without_a_ledger_is_refused_not_empty(mission: _Mission) -> None:
    for read in (served_snapshot, served_stream):
        with pytest.raises(StatusReadRefused) as refused:
            read(mission.dir)
        assert refused.value.error_code == "MISSION_LEDGER_NOT_FOUND"


def test_a_mission_without_an_id_is_refused(tmp_path: Path) -> None:
    (tmp_path / "meta.json").write_text("{}")
    with pytest.raises(MissionRowRefused) as refused:
        served_snapshot(tmp_path)
    assert refused.value.error_code == "MISSION_ROW_NO_MISSION_ID"


def test_a_batch_is_served_as_its_moves_with_each_claim_beside_its_own(mission: _Mission) -> None:
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    claim = mission.event(Lane.PLANNED, Lane.CLAIMED, at="2026-12-28T10:05:00+00:00")
    binding = InnerStateChanged(event_id=str(ULID()), wp_id="WP01", at=claim.at, actor=_IMPLEMENTER, delta=WPInnerStateDelta(agent="claude"))
    start = mission.event(Lane.CLAIMED, Lane.IN_PROGRESS, at="2026-12-28T10:06:00+00:00")

    ServiceEventBridge().record_work_package_transition(WorkPackageTransition(mission.dir, (claim, binding, start)))

    state = served_snapshot(mission.dir).work_packages["WP01"]
    assert (state["lane"], state["agent"]) == ("in_progress", "claude")
    assert [str(event.to_lane) for event in served_stream(mission.dir).transitions] == ["planned", "claimed", "in_progress"]


def test_a_batch_with_a_move_the_record_does_not_allow_records_none_of_it(mission: _Mission) -> None:
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    claim = mission.event(Lane.PLANNED, Lane.CLAIMED, at="2026-12-28T10:05:00+00:00")
    stray = mission.event(Lane.IN_REVIEW, Lane.APPROVED, at="2026-12-28T10:06:00+00:00")

    with pytest.raises(StatusWriteRefused):
        ServiceEventBridge().record_work_package_transition(WorkPackageTransition(mission.dir, (claim, stray)))

    assert served_snapshot(mission.dir).work_packages["WP01"]["lane"] == "planned"


def test_an_annotation_on_its_own_changes_the_slot_and_moves_nothing(mission: _Mission) -> None:
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    note = InnerStateChanged(
        event_id=str(ULID()), wp_id="WP01", at="2026-12-28T11:00:00+00:00", actor=_IMPLEMENTER, delta=WPInnerStateDelta(subtasks={"T001": Lane.DONE})
    )

    ServiceEventBridge().record_work_package_transition(WorkPackageTransition(mission.dir, (note,)))

    snapshot = served_snapshot(mission.dir)
    assert (snapshot.work_packages["WP01"]["lane"], snapshot.work_packages["WP01"]["subtasks"], snapshot.event_count) == ("planned", {"T001": "done"}, 1)


def test_a_damaged_ledger_is_refused_and_never_read_as_a_mission_without_work_packages(mission: _Mission, events_services: EventsServices) -> None:  # noqa: F811
    """A pull that leaves conflict markers in the ledger: the service still answers the overview, with no work packages."""
    mission.start()
    mission.move("WP01", Lane.GENESIS, Lane.PLANNED)
    (ledger,) = events_services.storage_dir.rglob(f"{mission.mission_id}/status.events.jsonl")
    ledger.write_text("<<<<<<< HEAD\n" + ledger.read_text(encoding="utf-8") + "=======\n>>>>>>> origin/main\n", encoding="utf-8")

    with pytest.raises(StatusReadRefused) as refused:
        served_snapshot(mission.dir)

    assert (refused.value.error_code, refused.value.unparseable_lines) == ("STATUS_LEDGER_UNPARSEABLE", 3)
