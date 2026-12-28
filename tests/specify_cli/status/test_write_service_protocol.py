"""Client-side shapes of the CLI to write-service protocol (#6675, ADR 2026-10-27-1).

The shapes carry no transport. These tests pin the wire names and the refusal
vocabulary (the launch shapes and the endpoint-file reader moved to
``tests/specify_cli/services/test_launch_protocol.py``); the
contract tests (``tests/contract/test_mission_write_contract.py``) validate the
same shapes against the pinned, bundled ``mission-write`` contract of spec-kitty-events.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

from runtime.next.event_bridge import WorkPackageTransition
from specify_cli.coordination.status_service import EventLogWriteContract
from specify_cli.status import write_service_protocol as wsp

pytestmark = [pytest.mark.unit, pytest.mark.fast]

POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
TOKEN = "q" * 43
INSTANCE_ID = "01M5Z6N54A59R5FVKJRAGZNTVK"
EVENT_ID = "01M5Z7A1B2C3D4E5F6G7H8J9KM"


@dataclass(frozen=True)
class _Row:
    event_id: str
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"event_id": self.event_id, **self.payload}


def _context() -> wsp.RequestContext:
    return wsp.RequestContext(
        actor="claude",
        checkout=".",
        mission_directory="kitty-specs/demo-01M5Z6N5",
        write_surface=wsp.WriteSurface.CHECKOUT_APPEND,
        destination_ref=None,
    )


def _unit() -> wsp.TransitionUnit:
    return wsp.TransitionUnit(wp_id="WP01", rows=({"event_id": EVENT_ID, "wp_id": "WP01"},), context=_context())


# -- vocabulary -------------------------------------------------------------


def test_every_refusal_code_has_a_status_and_every_reason_a_code() -> None:
    assert set(wsp.REFUSAL_STATUS) == set(wsp.WriteRefusalCode)
    assert all(400 <= status <= 599 for status in wsp.REFUSAL_STATUS.values())
    assert set(wsp.REASON_CODE) == set(wsp.WriteRefusalReason)
    assert set(wsp.WriteRefusalCode) > wsp.PROTOCOL_ONLY_CODES


def test_reason_urns_share_one_prefix_and_name_the_reason() -> None:
    for reason in wsp.WriteRefusalReason:
        assert reason.urn == f"urn:spec-kitty:write-refusal:{reason.value}"


def test_guard_reasons_map_to_the_cli_edge_codes() -> None:
    assert wsp.REASON_CODE[wsp.WriteRefusalReason.DEPENDENCIES_UNSATISFIED] is wsp.WriteRefusalCode.DEPENDENCIES_NOT_SATISFIED
    assert wsp.REASON_CODE[wsp.WriteRefusalReason.CLAIM_HELD_BY_OTHER_ACTOR] is wsp.WriteRefusalCode.WP_ALREADY_CLAIMED
    assert wsp.REASON_CODE[wsp.WriteRefusalReason.ILLEGAL_TRANSITION] is wsp.WriteRefusalCode.TRANSITION_REJECTED


# -- requests ---------------------------------------------------------------


def test_transition_unit_wire_shape_keeps_rows_in_order() -> None:
    rows = ({"event_id": "a"}, {"event_id": "b"})
    wire = wsp.TransitionUnit(wp_id="WP02", rows=rows, context=_context()).to_wire()

    assert wire == {
        "wpId": "WP02",
        "rows": [{"event_id": "a"}, {"event_id": "b"}],
        "context": {
            "actor": "claude",
            "checkout": ".",
            "missionDirectory": "kitty-specs/demo-01M5Z6N5",
            "writeSurface": "checkout_append",
            "destinationRef": None,
        },
    }


def test_transition_unit_refuses_an_empty_unit() -> None:
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.TransitionUnit(wp_id="WP01", rows=(), context=_context())


@pytest.mark.parametrize("count", [0, wsp.MAX_BATCH_UNITS + 1])
def test_transition_batch_refuses_an_empty_or_oversized_batch(count: int) -> None:
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.TransitionBatch(units=tuple(_unit() for _ in range(count)))


def test_transition_batch_and_annotation_wire_shapes() -> None:
    assert wsp.TransitionBatch(units=(_unit(), _unit())).to_wire()["units"] == [_unit().to_wire(), _unit().to_wire()]
    annotation = wsp.AnnotationRequest(wp_id="WP01", row={"event_id": EVENT_ID}, context=_context()).to_wire()
    assert annotation == {"wpId": "WP01", "row": {"event_id": EVENT_ID}, "context": _context().to_wire()}


COORDINATION_BRANCH = "kitty/mission-demo-01M5Z6N5"


def _coordination_transition(tmp_path: Path, meta: Any = None) -> WorkPackageTransition:
    mission_dir = tmp_path / "repo" / ".worktrees" / "demo-coord" / "kitty-specs" / "demo-01M5Z6N5"
    mission_dir.mkdir(parents=True)
    if meta is not None:
        (mission_dir / "meta.json").write_text(meta if isinstance(meta, str) else json.dumps(meta), encoding="utf-8")
    return WorkPackageTransition(
        write_location=mission_dir,
        rows=(_Row(EVENT_ID, {"wp_id": "WP03", "actor": "claude"}),),
        write_contract=EventLogWriteContract.coordination_transaction_append(mission_dir),
    )


def test_transition_unit_from_a_coordination_write_is_a_ref_commit_onto_its_branch(tmp_path: Path) -> None:
    transition = _coordination_transition(tmp_path, {"coordination_branch": COORDINATION_BRANCH})
    repository_root = tmp_path / "repo"

    unit = wsp.transition_unit_from(transition, checkout=repository_root / ".worktrees" / "demo-lane-a", repository_root=repository_root)

    assert unit.wp_id == "WP03"
    assert unit.rows == ({"event_id": EVENT_ID, "wp_id": "WP03", "actor": "claude"},)
    assert unit.context == wsp.RequestContext(
        actor="claude",
        checkout=".worktrees/demo-lane-a",
        mission_directory="kitty-specs/demo-01M5Z6N5",
        write_surface=wsp.WriteSurface.COORDINATION_REF_COMMIT,
        destination_ref=COORDINATION_BRANCH,
    )
    assert unit.context.to_wire()["writeSurface"] == "coordination_ref_commit"


@pytest.mark.parametrize(
    "meta",
    [None, "{not json", {"coordination_branch": ""}, {"coordination_branch": 7}, {}],
    ids=["missing", "malformed", "empty-branch", "non-string-branch", "no-branch"],
)
def test_transition_unit_from_a_coordination_write_refuses_without_its_coordination_branch(tmp_path: Path, meta: Any) -> None:
    transition = _coordination_transition(tmp_path, meta)
    repository_root = tmp_path / "repo"

    with pytest.raises(wsp.ProtocolShapeError):
        wsp.transition_unit_from(transition, checkout=repository_root, repository_root=repository_root)


@pytest.mark.parametrize(
    ("checkout", "destination_ref"),
    [(".worktrees/demo-lane-a", None), (".", "kitty/mission-demo")],
    ids=["lane-checkout", "destination-ref"],
)
def test_a_checkout_append_from_another_checkout_or_with_a_ref_is_refused(checkout: str, destination_ref: str | None) -> None:
    # mission-write 1.0.1: the service answers WRITE_LOCATION_UNVERIFIED to either.
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.RequestContext(
            actor="claude", checkout=checkout, mission_directory="kitty-specs/demo", write_surface=wsp.WriteSurface.CHECKOUT_APPEND, destination_ref=destination_ref
        )


@pytest.mark.parametrize(
    "change",
    [{"mission_directory": "kitty-specs/other"}, {"write_surface": wsp.WriteSurface.COORDINATION_REF_COMMIT, "destination_ref": COORDINATION_BRANCH}],
    ids=["mission-directory", "surface-and-ref"],
)
def test_a_batch_of_units_landing_in_different_places_is_refused(change: dict[str, Any]) -> None:
    other = wsp.TransitionUnit(wp_id="WP02", rows=({"event_id": EVENT_ID, "wp_id": "WP02"},), context=replace(_context(), **change))

    with pytest.raises(wsp.ProtocolShapeError):
        wsp.TransitionBatch(units=(_unit(), other))


def _ref_commit_unit(destination_ref: str) -> wsp.TransitionUnit:
    context = replace(_context(), write_surface=wsp.WriteSurface.COORDINATION_REF_COMMIT, destination_ref=destination_ref)
    return wsp.TransitionUnit(wp_id="WP01", rows=({"event_id": EVENT_ID, "wp_id": "WP01"},), context=context)


def test_a_batch_of_ref_commits_onto_different_branches_is_refused() -> None:
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.TransitionBatch(units=(_ref_commit_unit("kitty/mission-demo"), _ref_commit_unit("kitty/mission-other")))


def test_transition_unit_from_a_flat_shell_append_is_a_primary_append_at_the_root(tmp_path: Path) -> None:
    mission_dir = tmp_path / "kitty-specs" / "demo"
    mission_dir.mkdir(parents=True)
    transition = WorkPackageTransition(write_location=mission_dir, rows=(_Row(EVENT_ID, {"wp_id": "WP01", "actor": "a"}),))

    unit = wsp.transition_unit_from(transition, checkout=tmp_path, repository_root=tmp_path)

    assert unit.context.checkout == "."
    assert unit.context.write_surface is wsp.WriteSurface.CHECKOUT_APPEND


def test_transition_unit_from_refuses_a_location_outside_the_checkout(tmp_path: Path) -> None:
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "checkout").mkdir()
    transition = WorkPackageTransition(write_location=tmp_path / "elsewhere", rows=(_Row(EVENT_ID, {"wp_id": "WP01", "actor": "a"}),))

    with pytest.raises(wsp.ProtocolShapeError):
        wsp.transition_unit_from(transition, checkout=tmp_path / "checkout", repository_root=tmp_path)


# -- responses --------------------------------------------------------------


def test_durability_acks_read_the_wire_shapes() -> None:
    ack_wire = {"eventIds": [EVENT_ID], "appendedLines": 1, "fsynced": True, "statusCommit": None, "replayed": False}

    ack = wsp.DurabilityAck.from_wire(ack_wire)
    batch = wsp.BatchDurabilityAck.from_wire({"units": [ack_wire, ack_wire], "fsyncs": 1})

    assert ack == wsp.DurabilityAck(event_ids=(EVENT_ID,), appended_lines=1, fsynced=True, status_commit=None, replayed=False)
    assert batch.units == (ack, ack)
    assert batch.fsyncs == 1


def test_write_refusal_reads_code_status_and_reason() -> None:
    refusal = wsp.WriteRefusal.from_wire(
        {
            "type": wsp.WriteRefusalReason.ILLEGAL_TRANSITION.urn,
            "title": "Transition rejected",
            "status": 409,
            "code": "TRANSITION_REJECTED",
            "detail": "Illegal transition: planned -> done",
        }
    )

    assert refusal.code is wsp.WriteRefusalCode.TRANSITION_REJECTED
    assert refusal.reason is wsp.WriteRefusalReason.ILLEGAL_TRANSITION
    assert refusal.status == 409


@pytest.mark.parametrize(
    ("shape", "wire"),
    [
        (wsp.DurabilityAck, {"eventIds": [EVENT_ID], "appendedLines": "1", "fsynced": True, "statusCommit": None, "replayed": False}),
        (wsp.DurabilityAck, {"eventIds": [EVENT_ID], "appendedLines": 1, "fsynced": False, "statusCommit": None, "replayed": False}),
        (wsp.WriteRefusal, {"title": "t", "status": 409, "code": "NOT_A_CODE"}),
        (wsp.WriteRefusal, {"title": "t", "status": 500, "code": "TRANSITION_REJECTED"}),
    ],
)
def test_response_shapes_refuse_a_wrong_field(shape: Any, wire: dict[str, Any]) -> None:
    with pytest.raises(wsp.ProtocolShapeError):
        shape.from_wire(wire)


# -- review cycle 1 (WP02) ----------------------------------------------------


@pytest.mark.parametrize(
    ("shape", "wire"),
    [
        (wsp.DurabilityAck, []),
        (wsp.BatchDurabilityAck, {"units": ["x"], "fsyncs": 1}),
        (wsp.BatchDurabilityAck, {"units": [], "fsyncs": 1}),
        (wsp.WriteRefusal, 409),
        (wsp.DurabilityAck, {"eventIds": [EVENT_ID], "appendedLines": -1, "fsynced": True, "statusCommit": None, "replayed": False}),
    ],
)
def test_response_shapes_refuse_a_non_mapping_or_out_of_range_body(shape: Any, wire: Any) -> None:
    with pytest.raises(wsp.ProtocolShapeError):
        shape.from_wire(wire)


@pytest.mark.parametrize("missing", ["actor", "wp_id"])
def test_transition_unit_from_refuses_a_row_without_actor_or_wp_id(tmp_path: Path, missing: str) -> None:
    payload = {"wp_id": "WP01", "actor": "claude"}
    del payload[missing]
    transition = WorkPackageTransition(write_location=tmp_path, rows=(_Row(EVENT_ID, payload),))

    with pytest.raises(wsp.ProtocolShapeError):
        wsp.transition_unit_from(transition, checkout=tmp_path, repository_root=tmp_path)


# -- pre-merge squad folds -------------------------------------------------------


def test_a_unit_whose_rows_name_different_work_packages_is_refused(tmp_path: Path) -> None:
    rows = (_Row(EVENT_ID, {"wp_id": "WP01", "actor": "a"}), _Row("01M5Z7A1B2C3D4E5F6G7H8J9KN", {"wp_id": "WP02", "actor": "a"}))
    transition = WorkPackageTransition(write_location=tmp_path, rows=rows)

    with pytest.raises(wsp.ProtocolShapeError):
        wsp.transition_unit_from(transition, checkout=tmp_path, repository_root=tmp_path)


def _ack(*, replayed: bool) -> dict[str, Any]:
    return {"eventIds": [EVENT_ID], "appendedLines": 0 if replayed else 1, "fsynced": True, "statusCommit": None, "replayed": replayed}


def test_a_batch_acknowledgement_syncs_once_unless_every_unit_was_replayed() -> None:
    assert wsp.BatchDurabilityAck.from_wire({"units": [_ack(replayed=True)] * 2, "fsyncs": 0}).fsyncs == 0
    assert wsp.BatchDurabilityAck.from_wire({"units": [_ack(replayed=True), _ack(replayed=False)], "fsyncs": 1}).fsyncs == 1
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.BatchDurabilityAck.from_wire({"units": [_ack(replayed=False)], "fsyncs": 0})
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.BatchDurabilityAck.from_wire({"units": [_ack(replayed=True)], "fsyncs": 1})


def test_a_draining_service_has_its_own_code() -> None:
    assert wsp.REFUSAL_STATUS[wsp.WriteRefusalCode.SERVICE_DRAINING] == 503
    assert wsp.WriteRefusalCode.SERVICE_DRAINING in wsp.PROTOCOL_ONLY_CODES


@dataclass(frozen=True)
class _UnknownContract:
    target: Any


def test_an_unknown_write_target_is_a_shape_error(tmp_path: Path) -> None:
    @dataclass(frozen=True)
    class _Target:
        value: str

    transition = WorkPackageTransition(
        write_location=tmp_path,
        rows=(_Row(EVENT_ID, {"wp_id": "WP01", "actor": "a"}),),
        write_contract=_UnknownContract(target=_Target("somewhere_else")),
    )

    with pytest.raises(wsp.ProtocolShapeError):
        wsp.transition_unit_from(transition, checkout=tmp_path, repository_root=tmp_path)


# -- status-log repair --------------------------------------------------------

_REPAIR_QUARANTINED = {"repaired": True, "action": "quarantined", "movedBytes": 37, "quarantinedFile": "status.events.jsonl.torn", "readableAfterRepair": True}
_REPAIR_NONE = {"repaired": False, "action": "none", "movedBytes": 0, "quarantinedFile": None, "readableAfterRepair": True}


def test_a_repair_request_carries_only_its_context() -> None:
    assert wsp.StatusLogRepairRequest(context=_context()).to_wire() == {"context": _context().to_wire()}


@pytest.mark.parametrize(
    "wire",
    [
        {**_REPAIR_NONE, "action": "rewritten"},
        {**_REPAIR_QUARANTINED, "movedBytes": -1},
        {**_REPAIR_NONE, "movedBytes": 5},
        {**_REPAIR_NONE, "quarantinedFile": "status.events.jsonl.torn"},
        {**_REPAIR_QUARANTINED, "quarantinedFile": "/srv/checkout/status.events.jsonl.torn"},
        {key: value for key, value in _REPAIR_NONE.items() if key != "quarantinedFile"},
        {**_REPAIR_NONE, "repaired": True},
        {**_REPAIR_QUARANTINED, "repaired": False},
    ],
    ids=[
        "unknown-action",
        "negative-bytes",
        "bytes-without-quarantine",
        "file-without-quarantine",
        "host-path",
        "file-key-missing",
        "repaired-with-none",
        "not-repaired-with-quarantine",
    ],
)
def test_a_repair_acknowledgement_breaking_the_contract_is_refused(wire: dict[str, Any]) -> None:
    with pytest.raises(wsp.ProtocolShapeError):
        wsp.StatusLogRepairAck.from_wire(wire)
