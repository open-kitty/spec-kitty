"""The recording stub keeps the pinned contract: every answer it gives is one the real services can give (DIRECTIVE_054).

A substitute must preserve the dependency's observable contract, including the states it can and cannot
produce. Each answer the stub sends -- acknowledgements, refusals, reads it was given, the not-found of a read
it was not -- is validated here against the response schema of that route and status in the pinned
``mission-write`` / ``mission-status`` bundles (``v13.0.0-rc.1``, ``bundle/<module>/openapi.yaml``).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator

from tests._support.events_services import new_mission_id
from tests._support.events_stub import EventsStub, StubbedEvents
from tests.pinned_service_assets import contract_bundle_dir

_FORM = {"Spec-Kitty-Write-Protocol": "2", "Sent-At": "2026-12-28T10:00:00+00:00", "Idempotency-Key": "k"}
_ROW = {
    "event_type": "SpecifyStarted",
    "at": "2026-12-28T10:00:00+00:00",
    "definition": {"marker": "ungoverned"},
    "payload": {"actor": "claude", "mission_slug": "demo"},
}


@cache
def _bundle(module: str) -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load((contract_bundle_dir(module) / "openapi.yaml").read_text(encoding="utf-8"))
    return document


def _assert_conforms(module: str, path: str, method: str, status: int, body: Any) -> None:
    """*body* is valid for the *status* answer of *method path* in the pinned bundle (its local ``#/components`` refs included)."""
    document = _bundle(module)
    responses = document["paths"][path][method]["responses"]
    assert str(status) in responses, f"{method.upper()} {path} has no {status} answer in the contract"
    schema = next(iter(responses[str(status)]["content"].values()))["schema"]
    Draft202012Validator({**schema, "components": document.get("components", {})}).validate(body)


def _post(stub: EventsStub, route: str, body: Any, headers: dict[str, str], *, token: str | None = None) -> tuple[int, Any]:
    request = urllib.request.Request(
        f"{stub.url}/api/v1/missions/{new_mission_id()}/{route}",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token or stub.token}", "Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as answer:  # noqa: S310 -- loopback stub
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as refused:
        return refused.code, json.loads(refused.read())


def _get(stub: EventsStub, path: str) -> tuple[int, Any]:
    request = urllib.request.Request(f"{stub.url}/api/v1{path}", headers={"Authorization": f"Bearer {stub.token}"})
    try:
        with urllib.request.urlopen(request) as answer:  # noqa: S310 -- loopback stub
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as refused:
        return refused.code, json.loads(refused.read())


def _mission_rows(rows: list[dict[str, Any]], mission: str) -> dict[str, Any]:
    return {"context": {"actor": "claude"}, "rows": [{**row, "mission_id": mission} for row in rows]}


def test_an_acknowledgement_is_the_contracts_durability_ack(stubbed_events: StubbedEvents) -> None:  # noqa: F811
    mission = new_mission_id()
    request = urllib.request.Request(
        f"{stubbed_events.write.url}/api/v1/missions/{mission}/mission-rows",
        data=json.dumps(_mission_rows([_ROW, _ROW], mission)).encode(),
        headers={"Authorization": f"Bearer {stubbed_events.write.token}", "Content-Type": "application/json", **_FORM},
        method="POST",
    )
    with urllib.request.urlopen(request) as answer:  # noqa: S310 -- loopback stub
        status, body = answer.status, json.loads(answer.read())
    _assert_conforms("mission-write", "/missions/{missionId}/mission-rows", "post", status, body)
    assert len(body["eventIds"]) == 2


@pytest.mark.parametrize(
    ("headers", "body", "why"),
    [
        (_FORM, {"context": {"actor": "claude"}, "rows": []}, "a body outside the request model"),
        ({k: v for k, v in _FORM.items() if k != "Idempotency-Key"}, None, "no Idempotency-Key"),
        ({**_FORM, "Spec-Kitty-Write-Protocol": "1"}, None, "a protocol major the service does not speak"),
    ],
    ids=["malformed", "no-key", "protocol-1"],
)
def test_each_refusal_is_one_the_contract_names(stubbed_events: StubbedEvents, headers: dict[str, str], body: Any, why: str) -> None:  # noqa: F811
    status, answer = _post(stubbed_events.write, "mission-rows", body if body is not None else _mission_rows([_ROW], new_mission_id()), headers)
    assert status >= 400, why
    _assert_conforms("mission-write", "/missions/{missionId}/mission-rows", "post", status, answer)


def test_a_wrong_token_is_the_contracts_token_refusal(stubbed_events: StubbedEvents) -> None:  # noqa: F811
    status, answer = _post(stubbed_events.write, "mission-rows", _mission_rows([_ROW], new_mission_id()), _FORM, token="not-the-token")
    _assert_conforms("mission-write", "/missions/{missionId}/mission-rows", "post", status, answer)


def test_an_unsupplied_read_is_the_contracts_not_found(stubbed_events: StubbedEvents) -> None:  # noqa: F811
    status, answer = _get(stubbed_events.read, f"/missions/{new_mission_id()}")
    assert status == 404
    _assert_conforms("mission-status", "/missions/{missionId}", "get", status, answer)


@pytest.mark.parametrize(
    ("status", "code", "reason"),
    [(409, "TRANSITION_REJECTED", "stale_previous_event"), (503, "SERVICE_BUSY", None), (409, "STATUS_LOCK_HELD", None)],
)
def test_a_preset_write_refusal_is_one_the_contract_names(stubbed_events: StubbedEvents, status: int, code: str, reason: str | None) -> None:  # noqa: F811
    stubbed_events.write.refuse("mission-rows", status, code, reason=reason)
    answered_status, answer = _post(stubbed_events.write, "mission-rows", _mission_rows([_ROW], new_mission_id()), _FORM)
    assert (answered_status, answer["code"]) == (status, code)
    _assert_conforms("mission-write", "/missions/{missionId}/mission-rows", "post", answered_status, answer)


def test_a_preset_refusal_reaches_core_as_its_named_outcome(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    from specify_cli.status.mission_rows import MissionRowType, mission_row, record_mission_rows
    from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition
    from specify_cli.status.write_client import CoreWriteCode, StatusWriteRefused

    stubbed_events.write.refuse("mission-rows", 409, "TRANSITION_REJECTED", reason="stale_previous_event")
    mission = new_mission_id()
    stubbed_events.read.serve_ledger(mission)
    row = mission_row(
        MissionRowType.SPECIFY_STARTED,
        mission_id=mission,
        at="2026-12-28T10:00:00+00:00",
        definition=mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED),
        payload={"actor": "claude", "mission_slug": "demo"},
    )
    with pytest.raises(StatusWriteRefused) as excinfo:
        record_mission_rows(tmp_path, mission, [row], actor="claude", idempotency_key="k")
    assert excinfo.value.code is CoreWriteCode.MISSION_ROW_MOVED


def test_an_acknowledged_mission_created_starts_the_missions_ledger_and_nothing_else_does(stubbed_events: StubbedEvents) -> None:  # noqa: F811
    """The contract's own consequence: after the acknowledged creation the overview is served, never a ``404``."""
    created, other = new_mission_id(), new_mission_id()
    text = dict.fromkeys(("friendly_name", "mission_slug", "mission_type", "purpose_context", "purpose_tldr", "target_branch"), "demo")
    creation = {**_ROW, "event_type": "MissionCreated", "payload": {**text, "mission_number": None, "wp_count": 0}}
    assert _post(stubbed_events.write, "mission-rows", _mission_rows([creation], created), _FORM)[0] == 201
    assert _post(stubbed_events.write, "mission-rows", _mission_rows([_ROW], other), _FORM)[0] == 201

    status, answer = _get(stubbed_events.read, f"/missions/{created}")
    assert (status, answer["missionId"], answer["transitionCount"]) == (200, created, 0)
    _assert_conforms("mission-status", "/missions/{missionId}", "get", status, answer)
    assert _get(stubbed_events.read, f"/missions/{other}")[0] == 404
