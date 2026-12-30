"""The two Events client seams: their refusal maps, retries and paging (T029, T091).

Two kinds of test:

* **Canned answers of the generated client** -- each refusal code, each anomaly reason, a ``404``,
  a ``409 ledger_unparseable``, a ``500``, an unknown code -- through the generated client's own
  ``ApiException``, so the mapping is checked on the wire values the contract defines.
* **The real pinned services** (:mod:`tests._support.events_services`) for everything that needs a
  ledger: the lost-response and prefix-append retries, a real rejection, a real ``404``, a real
  ``409``, and the write protocol major the service refuses. Assertions read the served history.

No test double folds rows: the canned answers are single responses, and state comes from the services.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import openkitty_events_mission_status_client as status_client
import openkitty_events_mission_write_client as write_client_pkg
import pytest
import urllib3

from specify_cli.services.launch_protocol import ServiceEndpoint
from specify_cli.status import write_client as write_module
from specify_cli.status.read_client import CoreReadCode, EventsReadClient, StatusReadRefused, anomaly_name
from specify_cli.status.write_client import CoreWriteCode, EventsWriteClient, StatusWriteRefused
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
    transition_batch,
    transition_unit,
)

_ENDPOINT = ServiceEndpoint("127.0.0.1", 1, "t" * 43, "01INSTANCE", 1, (2,), "2026-12-28T00:00:00Z", "mission-write", "13.0.0", "/r/kitty-events")
_MISSION = "01MAXRD2W0TGV25W57THDCXZ1Q"
_KEY = "01MAXRD2W0TGV25W57THDCXZ1Q:WP01:claimed"
_UNIT = transition_unit(_MISSION, "WP01", None, "planned")


def _api_exception(module: Any, status: int, body: dict[str, Any] | str | None, headers: dict[str, str] | None = None) -> Any:
    exc = module.ApiException(status=status, reason="refused", body=body if isinstance(body, str) or body is None else json.dumps(body))
    exc.headers = headers
    return exc


# -- the write seam: canned answers ----------------------------------------------------------------


class _WorkPackages:
    """Stands in for the generated ``WorkPackagesApi``: answers each call from a script, records what was sent."""

    def __init__(self, script: list[Any]) -> None:
        self.script = script
        self.calls: list[dict[str, Any]] = []

    def record_work_package_transition(self, mission_id: str, protocol: int, sent_at: str, unit: Any, **kwargs: Any) -> Any:
        self.calls.append({"mission_id": mission_id, "protocol": protocol, "sent_at": sent_at, "unit": unit, **kwargs})
        answer = self.script.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[Any]], tuple[EventsWriteClient, _WorkPackages, list[float], list[int]]]:
    def factory(script: list[Any]) -> tuple[EventsWriteClient, _WorkPackages, list[float], list[int]]:
        api = _WorkPackages(script)
        endpoint_reads: list[int] = []
        monkeypatch.setattr(write_client_pkg, "WorkPackagesApi", lambda client: api)
        slept: list[float] = []

        def endpoint() -> ServiceEndpoint:
            endpoint_reads.append(1)
            return _ENDPOINT

        return EventsWriteClient(endpoint, activation=lambda: None, sleep=slept.append), api, slept, endpoint_reads

    return factory


def _ack(*ids: str) -> Any:
    return write_client_pkg.DurabilityAck(eventIds=list(ids))


@pytest.mark.fast
@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("stale_from_lane", CoreWriteCode.STATE_MOVED),
        ("stale_from_step", CoreWriteCode.MISSION_STEP_MOVED),
        ("stale_previous_event", CoreWriteCode.MISSION_ROW_MOVED),
        ("a_reason_of_a_later_release", CoreWriteCode.TRANSITION_REJECTED),
    ],
)
def test_a_rejection_routes_on_its_reason_and_is_never_retried(scripted: Any, reason: str, expected: CoreWriteCode) -> None:
    seam, api, _, _ = scripted([_api_exception(write_client_pkg, 409, {"code": "TRANSITION_REJECTED", "reason": reason, "status": 409, "title": "t"})])
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=_KEY)
    assert excinfo.value.code is expected
    assert (excinfo.value.events_code, excinfo.value.reason) == ("TRANSITION_REJECTED", reason)
    assert len(api.calls) == 1


@pytest.mark.fast
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (409, "LEDGER_UNPARSEABLE", CoreWriteCode.LEDGER_UNPARSEABLE),
        (404, "MISSION_NOT_FOUND", CoreWriteCode.LEDGER_NOT_FOUND),
        (409, "STATUS_LOCK_HELD", CoreWriteCode.STATUS_LOCK_HELD),
        (422, "IDEMPOTENCY_KEY_REUSED", CoreWriteCode.IDEMPOTENCY_KEY_REUSED),
        (500, "STATUS_EVENT_PERSISTENCE_VERIFICATION_FAILED", CoreWriteCode.PERSISTENCE_FAILED),
        (400, "REQUEST_MALFORMED", CoreWriteCode.REQUEST_REFUSED),
        (403, "REQUEST_REFUSED", CoreWriteCode.REQUEST_REFUSED),
        (413, "REQUEST_TOO_LARGE", CoreWriteCode.REQUEST_REFUSED),
        (400, "PROTOCOL_VERSION_UNSUPPORTED", CoreWriteCode.REQUEST_REFUSED),
        (500, "SERVICE_FAULT", CoreWriteCode.SERVICE_FAULT),
        (418, "A_CODE_OF_A_LATER_RELEASE", CoreWriteCode.UNKNOWN_REFUSAL),
        (500, None, CoreWriteCode.UNKNOWN_REFUSAL),
    ],
)
def test_every_write_refusal_code_is_a_named_core_outcome_sent_once(scripted: Any, status: int, code: str | None, expected: CoreWriteCode) -> None:
    body = {"code": code, "status": status, "title": "t", "detail": "what the service said"} if code else "<html>not a problem body</html>"
    seam, api, _, _ = scripted([_api_exception(write_client_pkg, status, body)])
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=_KEY)
    assert excinfo.value.code is expected
    assert excinfo.value.events_code == code
    assert len(api.calls) == 1, "a refusal no retry can change is sent once"
    if code == "A_CODE_OF_A_LATER_RELEASE":
        assert code in str(excinfo.value)


@pytest.mark.fast
def test_a_busy_service_is_retried_after_retry_after_under_the_same_key(scripted: Any) -> None:
    busy = _api_exception(write_client_pkg, 503, {"code": "SERVICE_BUSY", "status": 503, "title": "busy"}, {"Retry-After": "2"})
    seam, api, slept, _ = scripted([busy, _ack("01AAAAAAAAAAAAAAAAAAAAAAAA")])
    assert seam.record_transition_unit(_MISSION, object(), idempotency_key=_KEY) == ("01AAAAAAAAAAAAAAAAAAAAAAAA",)  # type: ignore[arg-type]
    assert slept == [2.0]
    assert [call["idempotency_key"] for call in api.calls] == [_KEY, _KEY]


@pytest.mark.fast
@pytest.mark.parametrize("code", ["SERVICE_DRAINING", "WRITE_TOKEN_INVALID"])
def test_draining_or_a_refused_token_reads_the_endpoint_file_again(scripted: Any, code: str) -> None:
    status = 503 if code == "SERVICE_DRAINING" else 401
    seam, api, _, endpoint_reads = scripted(
        [_api_exception(write_client_pkg, status, {"code": code, "status": status, "title": "t"}), _ack("01AAAAAAAAAAAAAAAAAAAAAAAA")]
    )
    seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=_KEY)
    assert len(endpoint_reads) == 2
    assert len(api.calls) == 2


@pytest.mark.fast
def test_a_refused_token_is_answered_by_one_reread_of_the_endpoint_file(scripted: Any) -> None:
    token = _api_exception(write_client_pkg, 401, {"code": "WRITE_TOKEN_INVALID", "status": 401, "title": "t"})
    seam, api, _, endpoint_reads = scripted([token, token, _ack("01AAAAAAAAAAAAAAAAAAAAAAAA")])
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=_KEY)
    assert excinfo.value.code is CoreWriteCode.SERVICE_UNAVAILABLE
    assert "endpoint.json was read again" in str(excinfo.value)
    assert len(api.calls) == 2 and len(endpoint_reads) == 2


@pytest.mark.fast
def test_a_lost_response_is_retried_with_the_same_key_and_a_fresh_sent_at(scripted: Any) -> None:
    seam, api, _, _ = scripted([urllib3.exceptions.ProtocolError("connection reset"), _ack("01AAAAAAAAAAAAAAAAAAAAAAAA")])
    assert seam.record_transition_unit(_MISSION, object(), idempotency_key=_KEY) == ("01AAAAAAAAAAAAAAAAAAAAAAAA",)  # type: ignore[arg-type]
    assert [call["idempotency_key"] for call in api.calls] == [_KEY, _KEY]
    assert api.calls[0]["unit"] is api.calls[1]["unit"], "the same rows go out on the retry"
    assert all(call["protocol"] == 2 for call in api.calls)
    assert all(call["sent_at"].endswith("+00:00") for call in api.calls)


@pytest.mark.fast
def test_an_unreachable_service_is_a_named_failure_after_the_bounded_attempts(scripted: Any) -> None:
    seam, api, _, _ = scripted([urllib3.exceptions.ProtocolError("connection refused")] * write_module.MAX_ATTEMPTS)
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=_KEY)
    assert excinfo.value.code is CoreWriteCode.SERVICE_UNREACHABLE
    assert len(api.calls) == write_module.MAX_ATTEMPTS
    assert excinfo.value.outcome_unknown and "may already be recorded" in str(excinfo.value)


@pytest.mark.fast
def test_a_service_no_connection_reached_was_sent_nothing(scripted: Any) -> None:
    refused = urllib3.exceptions.NewConnectionError(None, "refused")  # type: ignore[arg-type]
    seam, _, _, _ = scripted([refused] * write_module.MAX_ATTEMPTS)
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=_KEY)
    assert not excinfo.value.outcome_unknown
    assert "nothing was sent" in str(excinfo.value)


@pytest.mark.fast
@pytest.mark.parametrize("key", ["", "   "])
def test_a_write_without_an_idempotency_key_is_refused_before_sending(scripted: Any, key: str) -> None:
    seam, api, _, _ = scripted([])
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(_MISSION, _UNIT, idempotency_key=key)
    assert excinfo.value.code is CoreWriteCode.KEY_MISSING
    assert api.calls == []


# -- the read seam: canned answers -----------------------------------------------------------------


class _Missions:
    """Stands in for the generated ``MissionsApi``: one scripted answer per call."""

    def __init__(self, script: dict[str, list[Any]]) -> None:
        self.script = script
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def _answer(self, name: str, **kwargs: Any) -> Any:
        self.calls.append((name, kwargs))
        answer = self.script[name].pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def get_mission(self, mission_id: str, **kwargs: Any) -> Any:
        return self._answer("get_mission", **kwargs)

    def get_work_package(self, mission_id: str, wp_id: str, **kwargs: Any) -> Any:
        return self._answer("get_work_package", **kwargs)

    def get_work_packages_history(self, mission_id: str, **kwargs: Any) -> Any:
        return self._answer("get_work_packages_history", **kwargs)

    def get_work_package_history(self, mission_id: str, wp_id: str, **kwargs: Any) -> Any:
        return self._answer("get_work_package_history", **kwargs)

    def get_mission_history(self, mission_id: str, **kwargs: Any) -> Any:
        return self._answer("get_mission_history", **kwargs)


@pytest.fixture
def read_scripted(monkeypatch: pytest.MonkeyPatch) -> Callable[[dict[str, list[Any]]], tuple[EventsReadClient, _Missions]]:
    def factory(script: dict[str, list[Any]]) -> tuple[EventsReadClient, _Missions]:
        api = _Missions(script)
        monkeypatch.setattr(status_client, "MissionsApi", lambda client: api)
        return EventsReadClient(lambda: _ENDPOINT), api

    return factory


def _overview(**overrides: Any) -> Any:
    document: dict[str, Any] = {
        "conflicts": [],
        "lastTransition": None,
        "ledger": "read",
        "mid8": _MISSION[:8],
        "missionId": _MISSION,
        "missionLedger": "read",
        "missionLedgerUnparseableLines": None,
        "missionPosition": None,
        "missionPositionConflicts": [],
        "stateCounts": {},
        "streamCursor": "00000000000000000000000000",
        "transitionCount": 0,
        "unparseableLines": None,
        "workPackages": [],
        "wpTotal": 0,
    }
    document.update(overrides)
    return status_client.MissionOverview.from_dict(document)


def _page(rows: list[dict[str, Any]], anomalies: list[dict[str, Any]], next_cursor: str | None) -> Any:
    return status_client.WorkPackageHistoryPage.from_dict({"missionId": _MISSION, "rows": rows, "anomalies": anomalies, "next": next_cursor})


def _anomaly(reason: str, **fields: Any) -> dict[str, Any]:
    return {"reason": reason, "eventId": "01AAAAAAAAAAAAAAAAAAAAAAAA", "wpId": "WP01", "stateHeld": None, "path": None, "value": None, **fields}


@pytest.mark.fast
@pytest.mark.parametrize(
    ("accessor", "route"),
    [
        (lambda seam: seam.mission_overview(_MISSION), "get_mission"),
        (lambda seam: seam.work_package(_MISSION, "WP01"), "get_work_package"),
        (lambda seam: seam.wp_history(_MISSION), "get_work_packages_history"),
        (lambda seam: seam.wp_history(_MISSION, "WP01"), "get_work_package_history"),
        (lambda seam: seam.mission_history(_MISSION), "get_mission_history"),
    ],
)
def test_a_404_is_ledger_not_found_on_every_accessor_never_emptiness(read_scripted: Any, accessor: Callable[[EventsReadClient], Any], route: str) -> None:
    """No ledger: every route answers 404, the overview included, so a work-package route's 404 stays the ledger outcome."""
    script = {route: [_not_found()]}
    if route != "get_mission":
        script["get_mission"] = [_not_found()]
    seam, _ = read_scripted(script)
    with pytest.raises(StatusReadRefused) as excinfo:
        accessor(seam)
    assert excinfo.value.code is CoreReadCode.LEDGER_NOT_FOUND
    assert excinfo.value.error_code == "MISSION_LEDGER_NOT_FOUND"


def _not_found() -> Any:
    return _api_exception(status_client, 404, {"code": "not_found", "status": 404, "title": "t"})


@pytest.mark.fast
@pytest.mark.parametrize(
    ("accessor", "route"),
    [
        (lambda seam: seam.work_package(_MISSION, "WP02"), "get_work_package"),
        (lambda seam: seam.wp_history(_MISSION, "WP02"), "get_work_package_history"),
    ],
)
def test_a_work_package_with_no_line_in_an_existing_ledger_is_its_own_outcome(read_scripted: Any, accessor: Callable[[EventsReadClient], Any], route: str) -> None:
    """``WorkPackageNotFound`` is the same 404 as a missing ledger; the overview tells them apart, and it is never emptiness."""
    seam, api = read_scripted({route: [_not_found()], "get_mission": [_overview()]})
    with pytest.raises(StatusReadRefused) as excinfo:
        accessor(seam)
    assert excinfo.value.code is CoreReadCode.WP_NOT_RECORDED
    assert excinfo.value.error_code == "STATUS_WP_NOT_RECORDED"
    assert "work package WP02" in str(excinfo.value) and "no ledger" not in str(excinfo.value)
    assert [name for name, _ in api.calls] == [route, "get_mission"]


@pytest.mark.fast
def test_a_work_package_404_whose_overview_is_refused_otherwise_raises_that_refusal(read_scripted: Any) -> None:
    unreadable = _api_exception(status_client, 500, {"code": "ledger_unreadable", "status": 500, "title": "t"})
    seam, _ = read_scripted({"get_work_package": [_not_found()], "get_mission": [unreadable]})
    with pytest.raises(StatusReadRefused) as excinfo:
        seam.work_package(_MISSION, "WP02")
    assert excinfo.value.code is CoreReadCode.LEDGER_UNREADABLE


@pytest.mark.fast
def test_an_unparseable_overview_is_named_without_a_count_and_never_reads_itself_again(read_scripted: Any) -> None:
    """The count comes from the overview; when the overview itself answers 409 it is unknown, and the seam reads it once."""
    unparseable = _api_exception(status_client, 409, {"code": "ledger_unparseable", "status": 409, "title": "t"})
    seam, api = read_scripted({"get_mission": [unparseable]})
    with pytest.raises(StatusReadRefused) as excinfo:
        seam.mission_overview(_MISSION)
    assert excinfo.value.code is CoreReadCode.LEDGER_UNPARSEABLE
    assert excinfo.value.unparseable_lines is None
    assert len(api.calls) == 1


@pytest.mark.fast
def test_an_unparseable_ledger_is_named_with_the_count_the_overview_reports(read_scripted: Any) -> None:
    unparseable = _api_exception(status_client, 409, {"code": "ledger_unparseable", "status": 409, "title": "t"})
    seam, _ = read_scripted(
        {
            "get_work_package": [unparseable],
            "get_mission": [
                _overview(
                    ledger="unparseable",
                    unparseableLines=2,
                    stateCounts=None,
                    transitionCount=None,
                    wpTotal=None,
                    workPackages=None,
                    conflicts=None,
                    streamCursor=None,
                )
            ],
        }
    )
    with pytest.raises(StatusReadRefused) as excinfo:
        seam.work_package(_MISSION, "WP01")
    assert excinfo.value.code is CoreReadCode.LEDGER_UNPARSEABLE
    assert excinfo.value.unparseable_lines == 2
    assert "2 unparseable line(s)" in str(excinfo.value)


@pytest.mark.fast
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (500, "mission_dir_unreadable", CoreReadCode.MISSION_DIR_UNREADABLE),
        (500, "ledger_unreadable", CoreReadCode.LEDGER_UNREADABLE),
        (500, "internal_error", CoreReadCode.SERVICE_FAULT),
        (400, "invalid_history_cursor", CoreReadCode.REQUEST_REFUSED),
        (418, "a_code_of_a_later_release", CoreReadCode.UNKNOWN_REFUSAL),
    ],
)
def test_every_read_refusal_code_is_a_named_core_outcome(read_scripted: Any, status: int, code: str, expected: CoreReadCode) -> None:
    seam, _ = read_scripted({"get_mission": [_api_exception(status_client, status, {"code": code, "status": status, "title": "t"})]})
    with pytest.raises(StatusReadRefused) as excinfo:
        seam.mission_overview(_MISSION)
    assert excinfo.value.code is expected
    assert excinfo.value.events_code == code


@pytest.mark.fast
def test_a_refused_token_reads_the_endpoint_file_again_once(read_scripted: Any) -> None:
    token = _api_exception(status_client, 401, {"code": "token_invalid", "status": 401, "title": "t"})
    seam, api = read_scripted({"get_mission": [token, token]})
    with pytest.raises(StatusReadRefused) as excinfo:
        seam.mission_overview(_MISSION)
    assert excinfo.value.code is CoreReadCode.SERVICE_UNAVAILABLE
    assert len(api.calls) == 2


@pytest.mark.fast
def test_an_unreachable_read_service_is_a_named_failure(read_scripted: Any) -> None:
    seam, _ = read_scripted({"get_mission": [urllib3.exceptions.ProtocolError("connection refused")]})
    with pytest.raises(StatusReadRefused) as excinfo:
        seam.mission_overview(_MISSION)
    assert excinfo.value.code is CoreReadCode.SERVICE_UNREACHABLE


@pytest.mark.fast
def test_history_pages_through_the_opaque_cursor_and_keeps_every_anomaly(read_scripted: Any) -> None:
    first = _page([], [_anomaly("discontinuous", stateHeld="planned")], "b3BhcXVlLTE")
    second = _page([], [_anomaly("a_reason_of_a_later_release"), _anomaly("duplicate_event_id_disagrees")], None)
    seam, api = read_scripted({"get_work_packages_history": [first, second]})

    history = seam.wp_history(_MISSION)

    assert [kwargs["after"] for _, kwargs in api.calls] == [None, "b3BhcXVlLTE"], "the cursor goes back unchanged"
    assert [a.name for a in history.anomalies] == ["STATUS_LOG_DISCONTINUOUS", "a_reason_of_a_later_release", "duplicate_event_id_disagrees"]
    assert history.anomalies[0].state_held == "planned"


@pytest.mark.fast
@pytest.mark.parametrize(
    "reason",
    [
        "duplicate_event_id_disagrees",
        "lane_event_id_unknown",
        "taken_without_lane_event_id",
        "refused_with_lane_event_id",
        "event_id_shared_with_lane_row",
        "fact_type_unknown",
        "value_unknown",
    ],
)
def test_every_other_anomaly_reason_is_reported_by_its_own_name(reason: str) -> None:
    assert anomaly_name(reason) == reason
    assert anomaly_name("discontinuous") == "STATUS_LOG_DISCONTINUOUS"


@pytest.mark.fast
def test_the_overview_is_read_once_per_seam_until_forgotten(read_scripted: Any) -> None:
    seam, api = read_scripted({"get_mission": [_overview(), _overview()]})
    seam.mission_overview(_MISSION)
    seam.mission_overview(_MISSION)
    assert len(api.calls) == 1
    seam.forget(_MISSION)
    seam.mission_overview(_MISSION)
    assert len(api.calls) == 2


# -- the seams against the real pinned services (T091) ----------------------------------------------


@pytest.fixture
def services(events_services: EventsServices) -> Iterator[EventsServices]:  # noqa: F811 -- the imported fixture, requested by name
    yield events_services


@pytest.mark.integration
def test_a_write_is_read_back_through_the_read_service(services: EventsServices) -> None:
    mission = new_mission_id()
    ids = services.write_seam().record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:1")

    read = services.read_seam()
    assert read.work_package(mission, "WP01").state == "planned"
    history = read.wp_history(mission)
    assert [row.event_id for row in history.rows] == list(ids)
    assert history.rows[0].idempotency_key == f"{mission}:1"


@pytest.mark.integration
def test_a_lost_response_after_the_service_recorded_the_write_is_retried_once_into_the_record(services: EventsServices, monkeypatch: pytest.MonkeyPatch) -> None:
    """The response is lost after the service appended: the retry under the same key gets the first ids, and the row is stored once."""
    mission = new_mission_id()
    real = write_client_pkg.WorkPackagesApi.record_work_package_transition
    answers: list[Any] = []

    def lose_the_first_answer(self: Any, *args: Any, **kwargs: Any) -> Any:
        answer = real(self, *args, **kwargs)
        answers.append(answer)
        if len(answers) == 1:
            raise urllib3.exceptions.ProtocolError("connection reset after the service recorded the write")
        return answer

    monkeypatch.setattr(write_client_pkg.WorkPackagesApi, "record_work_package_transition", lose_the_first_answer)

    ids = services.write_seam().record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:lost")

    assert len(answers) == 2
    assert list(ids) == answers[0].event_ids, "the retry's acknowledgement names the first attempt's ids"
    assert [row.event_id for row in services.read_seam().wp_history(mission).rows] == list(ids), "the row is recorded exactly once"


@pytest.mark.integration
def test_a_write_cut_short_is_completed_by_the_retry_with_only_its_missing_rows(services: EventsServices) -> None:
    """A prefix append: the ledger holds the first unit under the key; the full retry appends only the second, once."""
    mission = new_mission_id()
    key = f"{mission}:batch"
    first_only = transition_batch(mission, [("WP01", None, "planned")])
    full = transition_batch(mission, [("WP01", None, "planned"), ("WP02", None, "planned")])
    cut_short = services.write_seam().record_transition_batch(mission, first_only, idempotency_key=key)

    completed = services.write_seam().record_transition_batch(mission, full, idempotency_key=key)

    assert completed[0] == cut_short[0], "the stored prefix keeps its ids"
    history = services.read_seam().wp_history(mission)
    assert [row.event_id for row in history.rows] == [*completed[0], *completed[1]]
    assert sorted(row.row.actual_instance.wp_id for row in history.rows) == ["WP01", "WP02"]


@pytest.mark.integration
def test_a_real_rejection_is_state_moved(services: EventsServices) -> None:
    mission = new_mission_id()
    seam = services.write_seam()
    seam.record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:1")
    with pytest.raises(StatusWriteRefused) as excinfo:
        seam.record_transition_unit(mission, transition_unit(mission, "WP01", "claimed", "in_progress"), idempotency_key=f"{mission}:2")
    assert excinfo.value.code is CoreWriteCode.STATE_MOVED


@pytest.mark.integration
def test_write_protocol_major_1_is_refused_by_the_real_service(services: EventsServices, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(write_module, "WRITE_PROTOCOL_MAJOR", 1)
    mission = new_mission_id()
    with pytest.raises(StatusWriteRefused) as excinfo:
        services.write_seam().record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:1")
    assert (excinfo.value.code, excinfo.value.events_code) == (CoreWriteCode.REQUEST_REFUSED, "PROTOCOL_VERSION_UNSUPPORTED")


@pytest.mark.integration
def test_a_mission_the_storage_holds_no_ledger_of_is_never_read_as_empty(services: EventsServices) -> None:
    read = services.read_seam()
    absent = new_mission_id()
    accessors: list[Callable[[], Any]] = [
        lambda: read.mission_overview(absent),
        lambda: read.wp_history(absent),
        lambda: read.work_package(absent, "WP01"),
        lambda: read.wp_history(absent, "WP01"),
        lambda: read.mission_history(absent),
    ]
    for accessor in accessors:
        with pytest.raises(StatusReadRefused) as excinfo:
            accessor()
        assert excinfo.value.code is CoreReadCode.LEDGER_NOT_FOUND


@pytest.mark.integration
def test_a_work_package_with_no_line_in_a_real_ledger_is_not_a_missing_ledger(services: EventsServices) -> None:
    """The reviewer's reproduction: write WP01 of a new Mission, then read WP02."""
    mission = new_mission_id()
    services.write_seam().record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:1")
    read = services.read_seam()
    assert [wp.wp_id for wp in read.mission_overview(mission).work_packages or []] == ["WP01"]
    for accessor in (lambda: read.work_package(mission, "WP02"), lambda: read.wp_history(mission, "WP02")):
        with pytest.raises(StatusReadRefused) as excinfo:
            accessor()
        assert excinfo.value.code is CoreReadCode.WP_NOT_RECORDED
        assert "WP02" in str(excinfo.value)


@pytest.mark.integration
def test_an_unparseable_ledger_line_is_named_on_read_and_on_write(services: EventsServices) -> None:
    """A line the fold cannot read (here planted by the test in the service's storage) refuses both seams by name."""
    mission = new_mission_id()
    services.write_seam().record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:1")
    ledger = services.storage_dir / mission / "status.events.jsonl"
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write('{"not": "a stored row"}\n')

    with pytest.raises(StatusReadRefused) as read_refusal:
        services.read_seam().work_package(mission, "WP01")
    with pytest.raises(StatusWriteRefused) as write_refusal:
        services.write_seam().record_transition_unit(mission, transition_unit(mission, "WP01", "planned", "claimed"), idempotency_key=f"{mission}:2")

    assert read_refusal.value.code is CoreReadCode.LEDGER_UNPARSEABLE
    assert read_refusal.value.unparseable_lines == 1
    assert write_refusal.value.code is CoreWriteCode.LEDGER_UNPARSEABLE


@pytest.mark.integration
def test_the_real_services_share_one_storage_outside_every_checkout(services: EventsServices) -> None:
    assert services.write_endpoint.storage_dir == services.read_endpoint.storage_dir == (services.root / ".git" / "spec-kitty-ledgers" / "kitty-events").as_posix()
    assert (services.write_endpoint.contract_name, services.read_endpoint.contract_name) == ("mission-write", "mission-status")
    assert services.write_endpoint.protocol_versions == (2,) and services.read_endpoint.protocol_versions == (1,)
    status = subprocess.run(["git", "-C", str(services.root), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
    assert services.storage_dir.is_dir() and status == "", "no ledger is in the checkout"


# -- the boundary: the seams are the only callers of the ledger clients ----------------------------
#
# A caller is a module that can reach a ledger route: it imports a client's API classes, its transport
# (``ApiClient``, ``Configuration``, ``rest``, the exceptions) or the package as a whole. Importing the
# generated *models* is not calling: the row builders live with the writers (WP06, WP15), and the
# ``definition`` and Mission-row builders build models only.

_SRC = Path(__file__).resolve().parents[2] / "src"
_LEDGER_CLIENTS = ("openkitty_events_mission_write_client", "openkitty_events_mission_status_client")
_SEAMS = {"specify_cli/status/write_client.py", "specify_cli/status/read_client.py"}
_TRANSPORT = frozenset(
    {"ApiClient", "ApiResponse", "Configuration", "ApiException", "OpenApiException", "ApiTypeError", "ApiValueError", "ApiKeyError", "ApiAttributeError"}
)


def _client_submodules() -> frozenset[str]:
    """Every submodule and subpackage of the installed clients except ``models``: importing one by name reaches a route."""
    import importlib
    import pkgutil

    found: set[str] = set()
    for client in _LEDGER_CLIENTS:
        found.update(info.name for info in pkgutil.iter_modules(importlib.import_module(client).__path__))
    return frozenset(found - {"models"})


def _calls_a_client(node: object) -> bool:
    """Whether one import statement reaches a ledger route (an AST scan: dynamic ``importlib`` access is out of its reach)."""
    import ast

    if isinstance(node, ast.Import):
        return any(alias.name.split(".")[0] in _LEDGER_CLIENTS for alias in node.names)
    if not isinstance(node, ast.ImportFrom) or not node.module or node.module.split(".")[0] not in _LEDGER_CLIENTS:
        return False
    if node.module.split(".")[1:2] == ["models"]:
        return False
    if "." in node.module:
        return True  # .api, .api_client, .configuration, .rest, .exceptions
    named = _client_submodules()
    return any(alias.name == "*" or alias.name in _TRANSPORT or alias.name in named or alias.name.endswith("Api") for alias in node.names)


def _importers(source_root: Path) -> set[str]:
    import ast

    found: set[str] = set()
    for path in source_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(_calls_a_client(node) for node in ast.walk(tree)):
            found.add(path.relative_to(source_root).as_posix())
    return found


@pytest.mark.fast
def test_only_the_two_seams_import_the_generated_ledger_clients(tmp_path: Path) -> None:
    assert _importers(_SRC) == _SEAMS
    planted = tmp_path / "specify_cli"
    planted.mkdir()
    callers = {
        "api.py": "from openkitty_events_mission_status_client import MissionsApi\n",
        "transport.py": "from openkitty_events_mission_write_client import ApiClient, Configuration\n",
        "submodule.py": "from openkitty_events_mission_write_client.api.missions_api import MissionsApi\n",
        "whole.py": "import openkitty_events_mission_write_client as client\n",
        "named_submodule.py": "from openkitty_events_mission_write_client import api\n",
        "named_rest.py": "from openkitty_events_mission_status_client import rest, exceptions\n",
    }
    builders = {"models.py": "from openkitty_events_mission_write_client import DefinitionReference, MissionRow\n"}
    for name, text in {**callers, **builders}.items():
        (planted / name).write_text(text, encoding="utf-8")
    assert _importers(tmp_path) == {f"specify_cli/{name}" for name in callers}, "the scan sees every direct caller, and no model builder"
