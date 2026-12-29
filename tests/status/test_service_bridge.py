"""Work-package transitions as Events 13 rows through the write service (#6195), checked against the real pinned services.

The adapter is not bound by default; these tests bind it for their scope only.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from ulid import ULID

from runtime.next.event_bridge import WorkPackageTransition, _reset_work_package_transition_port, bound_work_package_transition_port
from runtime.next.mission_definition import frozen_definition
from specify_cli.events.service_bridge import (
    INTERIM_POLICY_METADATA,
    ServiceEventBridge,
    TransitionNotExpressible,
    bind_service_event_bridge,
    transition_row,
    transition_unit,
)
from specify_cli.status import ledger_services
from specify_cli.status.claim_release import planned_claim_release_fields
from specify_cli.status.mission_rows import MissionRowRefused, MissionRowType, mission_row, record_mission_rows
from specify_cli.status.models import InnerStateChanged, Lane, StatusEvent, WPInnerStateDelta
from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition, work_package_row_definition
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
)
from tests._support.events_stub import StubbedEvents, stubbed_events  # noqa: F401 -- pytest fixture re-export
from tests._support.mission_definition import record_mission_type

_ACTOR = {"role": "implementer", "profile": "python-pedro", "tool": "claude", "model": "opus"}


def _event(mission_id: str | None, *, from_lane: Lane = Lane.GENESIS, to_lane: Lane = Lane.PLANNED, **extra: Any) -> StatusEvent:
    fields: dict[str, Any] = {
        "event_id": str(ULID()),
        "mission_slug": "demo",
        "wp_id": "WP01",
        "from_lane": from_lane,
        "to_lane": to_lane,
        "at": "2026-12-28T10:00:00+00:00",
        "actor": dict(_ACTOR),
        "force": False,
        "execution_mode": "worktree",
        "mission_id": mission_id,
    }
    fields.update(extra)
    return StatusEvent(**fields)


def _created(mission_id: str) -> Any:
    payload = {
        "friendly_name": "Demo",
        "mission_number": None,
        "mission_slug": "demo",
        "mission_type": "software-dev",
        "purpose_context": "A demo Mission.",
        "purpose_tldr": "Demo.",
        "target_branch": "main",
        "wp_count": 1,
    }
    definition = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED)
    return mission_row(MissionRowType.MISSION_CREATED, mission_id=mission_id, at="2026-12-28T10:00:00+00:00", definition=definition, payload=payload)


def _annotation(**delta: Any) -> InnerStateChanged:
    return InnerStateChanged(event_id=str(ULID()), wp_id="WP01", at="2026-12-28T10:00:00+00:00", actor=dict(_ACTOR), delta=WPInnerStateDelta(**delta))


@pytest.fixture
def mission_dir(tmp_path: Path) -> Path:
    feature_dir = tmp_path / "kitty-specs" / "demo"
    feature_dir.mkdir(parents=True)
    record_mission_type(feature_dir, "software-dev")
    return feature_dir


@pytest.fixture
def definition(mission_dir: Path) -> Any:
    recorded = frozen_definition(mission_dir)
    assert recorded is not None
    return work_package_row_definition(recorded)


@pytest.fixture
def unbound() -> Iterator[None]:
    _reset_work_package_transition_port()
    yield
    _reset_work_package_transition_port()


def test_a_row_carries_the_kept_facts_and_only_the_interim_metadata(definition: Any) -> None:
    mission = new_mission_id()
    event = _event(mission, reason="ready", reason_source="operator", policy_metadata={"lane_head": "abc", "wp_window": {"schema_version": 1}, "claim_base": "x"})

    row = transition_row(event, definition=definition).to_dict()

    assert (row["kind"], row["mission_id"], row["wp_id"], row["from_lane"], row["to_lane"]) == ("transition", mission, "WP01", None, "planned")
    assert row["actor"] == _ACTOR, "the structured actor is kept whole"
    assert (row["force"], row["reason"], row["reason_source"], row["execution_mode"]) == (False, "ready", "operator", "worktree")
    assert row["policy_metadata"] == {"lane_head": "abc", "wp_window": {"schema_version": 1}}, "a key no kept guarantee reads is not sent"
    assert set(row["policy_metadata"]) <= set(INTERIM_POLICY_METADATA)
    assert "event_id" not in row and "mission_slug" not in row, "the service mints ids; the slug is not a ledger fact"
    assert row["definition"] == definition.to_dict()


def test_a_transition_without_a_mission_id_is_not_expressible(definition: Any) -> None:
    with pytest.raises(TransitionNotExpressible, match="mission_id"):
        transition_row(_event(None), definition=definition)


def test_a_unit_is_one_transition_and_at_most_one_annotation_of_the_same_work_package(mission_dir: Path, definition: Any) -> None:
    mission = new_mission_id()
    event = _event(mission)
    mission_id, unit, key = transition_unit(WorkPackageTransition(mission_dir, (event, _annotation(agent="claude", role="implementer"))), definition=definition)
    assert (mission_id, key) == (mission, f"{mission}:{event.event_id}")
    assert unit.annotation.to_dict() == {"agent": "claude", "role": "implementer"}

    for rows in ((event, _annotation(agent="a"), _annotation(agent="b")), (_annotation(agent="a"),)):
        with pytest.raises(TransitionNotExpressible):
            transition_unit(WorkPackageTransition(mission_dir, rows), definition=definition)
    with pytest.raises(TransitionNotExpressible, match="tracker_refs"):
        transition_unit(WorkPackageTransition(mission_dir, (event, _annotation(tracker_refs=["T-1"]))), definition=definition)


def _sent_annotation(mission_dir: Path, definition: Any, event: StatusEvent, **delta: Any) -> Any:
    _, unit, _ = transition_unit(WorkPackageTransition(mission_dir, (event, _annotation(**delta))), definition=definition)
    return unit.to_dict().get("annotation")


def test_a_work_package_sent_back_to_planned_releases_its_claim_and_review_slots(mission_dir: Path, definition: Any) -> None:
    """A release dropped on the way would leave the work package held by the agent that gave it up."""
    back = _event(new_mission_id(), from_lane=Lane.CLAIMED, to_lane=Lane.PLANNED)

    assert _sent_annotation(mission_dir, definition, back, **planned_claim_release_fields()) == {
        "agent": None,
        "shell_pid": None,
        "shell_pid_created_at": None,
        "review": None,
    }


def test_a_hand_back_names_its_next_holder_and_drops_the_old_shell(mission_dir: Path, definition: Any) -> None:
    back = _event(new_mission_id(), from_lane=Lane.IN_REVIEW, to_lane=Lane.IN_PROGRESS)

    sent = _sent_annotation(mission_dir, definition, back, agent="claude", role="implementer", release_runtime_claim=True)

    assert sent == {"agent": "claude", "role": "implementer", "shell_pid": None, "shell_pid_created_at": None}


def test_an_empty_text_changes_nothing(mission_dir: Path, definition: Any) -> None:
    event = _event(new_mission_id())
    assert _sent_annotation(mission_dir, definition, event, agent="", note="Done.") == {"note": "Done."}
    assert _sent_annotation(mission_dir, definition, event, agent="") is None


def test_a_claims_facts_ride_its_annotation_and_a_disagreement_is_refused(mission_dir: Path, definition: Any) -> None:
    claim = _event(
        new_mission_id(), from_lane=Lane.PLANNED, to_lane=Lane.CLAIMED, policy_metadata={"agent": "claude", "shell_pid": 42, "pre_review_gate": {"outcome": "x"}}
    )

    _, unit, _ = transition_unit(WorkPackageTransition(mission_dir, (claim,)), definition=definition)
    assert unit.annotation.to_dict() == {"agent": "claude", "shell_pid": 42}
    assert unit.transition.policy_metadata is None, "claim facts and request-only keys are not row metadata"

    with pytest.raises(TransitionNotExpressible, match="disagree on agent"):
        transition_unit(WorkPackageTransition(mission_dir, (claim, _annotation(agent="codex"))), definition=definition)


def test_binding_is_the_one_call_that_makes_the_service_the_writer(unbound: None) -> None:
    assert bound_work_package_transition_port() is None, "not bound by default"
    bridge = bind_service_event_bridge()
    assert bound_work_package_transition_port() is bridge


def test_a_transition_does_not_start_a_ledger(mission_dir: Path, definition: Any, stubbed_events: StubbedEvents) -> None:  # noqa: F811
    """Only ``MissionCreated`` starts one (FR-004); the service itself would accept the transition."""
    mission = new_mission_id()
    unit = WorkPackageTransition(mission_dir, (_event(mission),))

    with pytest.raises(MissionRowRefused) as refused:
        ServiceEventBridge().record_work_package_transition(unit)
    assert refused.value.error_code == "MISSION_LEDGER_NOT_FOUND"
    assert stubbed_events.write.writes() == []

    stubbed_events.read.serve_ledger(mission)
    ServiceEventBridge().record_work_package_transition(unit)
    assert len(stubbed_events.write.writes()) == 1


@pytest.mark.integration
def test_a_unit_is_recorded_by_the_write_service_and_served_back(events_services: EventsServices, tmp_path: Path) -> None:  # noqa: F811
    feature_dir = events_services.root / "kitty-specs" / f"demo-{ULID()}"
    feature_dir.mkdir(parents=True)
    record_mission_type(feature_dir, "software-dev")
    recorded = frozen_definition(feature_dir)
    assert recorded is not None and recorded.lifecycle is not None
    mission = new_mission_id()
    claimed = _event(mission, to_lane=Lane(recorded.lifecycle.initial), policy_metadata={"lane_head": "abc"})

    with ledger_services.bound_launcher(events_services.launcher):
        record_mission_rows(events_services.root, mission, [_created(mission)], actor="claude", idempotency_key=f"{mission}:create")
        ServiceEventBridge().record_work_package_transition(WorkPackageTransition(feature_dir, (claimed, _annotation(agent="claude"))))
        # The same logical write again (same Core row): answered with the first ids, stored once.
        ServiceEventBridge().record_work_package_transition(WorkPackageTransition(feature_dir, (claimed, _annotation(agent="claude"))))

    read = events_services.read_seam()
    assert read.work_package(mission, "WP01").state == recorded.lifecycle.initial
    history = read.wp_history(mission)
    transitions = [item.row.actual_instance for item in history.rows if item.row.actual_instance.kind == "transition"]
    assert len(transitions) == 1
    assert transitions[0].definition.revision == f"sha256:{recorded.digest}"
    assert transitions[0].policy_metadata == {"lane_head": "abc"}


@pytest.mark.integration
def test_the_service_frees_the_claim_of_a_work_package_sent_back(events_services: EventsServices) -> None:  # noqa: F811
    feature_dir = events_services.root / "kitty-specs" / f"demo-{ULID()}"
    feature_dir.mkdir(parents=True)
    record_mission_type(feature_dir, "software-dev")
    mission = new_mission_id()
    bridge = ServiceEventBridge()
    claim = _event(mission, from_lane=Lane.PLANNED, to_lane=Lane.CLAIMED, policy_metadata={"agent": "claude", "shell_pid": 42})
    back = _event(mission, from_lane=Lane.CLAIMED, to_lane=Lane.PLANNED)

    with ledger_services.bound_launcher(events_services.launcher):
        record_mission_rows(events_services.root, mission, [_created(mission)], actor="claude", idempotency_key=f"{mission}:create")
        bridge.record_work_package_transition(WorkPackageTransition(feature_dir, (_event(mission),)))
        bridge.record_work_package_transition(WorkPackageTransition(feature_dir, (claim,)))
        held = events_services.read_seam().work_package(mission, "WP01")
        bridge.record_work_package_transition(WorkPackageTransition(feature_dir, (back, _annotation(**planned_claim_release_fields()))))
        freed = events_services.read_seam().work_package(mission, "WP01")

    assert (held.slots.agent, held.slots.shell_pid) == ("claude", 42)
    assert (freed.state, freed.slots.agent, freed.slots.shell_pid) == ("planned", None, None)
