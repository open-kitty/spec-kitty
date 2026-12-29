"""An addressed Events service (production), and the recording stub tests use to check the commands the CLI sends."""

from __future__ import annotations

import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from specify_cli.services.addressed import AddressedServiceRefused, addressed_endpoint
from specify_cli.services.launch_protocol import READ_SERVICE, WRITE_SERVICE, ServiceKind
from specify_cli.services.launcher import ServiceLauncher
from specify_cli.status import ledger_services
from specify_cli.status.mission_rows import MissionRowType, mission_history, mission_row, record_mission_rows
from specify_cli.status.read_client import CoreReadCode, StatusReadRefused
from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition
from tests._support.events_services import new_mission_id
from tests._support.events_stub import EventsStub, StubbedEvents, stubbed_events  # noqa: F401 -- pytest fixture re-export

_SRC = Path(__file__).resolve().parents[2] / "src"


def _started(mission_id: str) -> object:
    definition = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED)
    payload = {"actor": "claude", "mission_slug": "demo"}
    return mission_row(MissionRowType.SPECIFY_STARTED, mission_id=mission_id, at="2026-12-28T10:00:00+00:00", definition=definition, payload=payload)


class _NeverLaunch(ServiceLauncher):
    def ensure(self, service: str, repo_root: Path) -> object:  # type: ignore[override]
        raise AssertionError(f"Core launched {service} although it is addressed")


def test_an_addressed_service_is_used_and_never_launched(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    mission = new_mission_id()
    stubbed_events.read.serve_ledger(mission)
    with ledger_services.bound_launcher(_NeverLaunch()):
        ids = record_mission_rows(tmp_path, mission, [_started(mission)], actor="claude", idempotency_key=f"{mission}:1")

    (sent,) = stubbed_events.write.writes("mission-rows")
    assert sent.path == f"/api/v1/missions/{mission}/mission-rows"
    assert sent.headers["Idempotency-Key"] == f"{mission}:1"
    assert sent.headers["Spec-Kitty-Write-Protocol"] == "2" and sent.headers["Sent-At"].endswith("+00:00")
    assert sent.body["rows"][0]["event_type"] == "SpecifyStarted" and sent.body["context"] == {"actor": "claude"}
    assert len(ids) == 1


def test_a_read_the_test_did_not_supply_is_the_contracts_not_found(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    mission = new_mission_id()
    with pytest.raises(StatusReadRefused) as excinfo:
        mission_history(tmp_path, mission)
    assert excinfo.value.code is CoreReadCode.LEDGER_NOT_FOUND

    stubbed_events.read.serve(f"/missions/{mission}/history?order=asc&limit=500", {"missionId": mission, "rows": [], "anomalies": [], "next": None})
    assert mission_history(tmp_path, mission).rows == ()


def test_a_write_outside_the_contracts_form_is_refused_by_the_stub(stubbed_events: StubbedEvents) -> None:  # noqa: F811
    """The generated client cannot build an invalid request, so the stub's own check is shown over raw HTTP."""
    import json
    import urllib.error
    import urllib.request

    stub = stubbed_events.write
    mission = new_mission_id()

    def post(body: object, headers: dict[str, str]) -> dict[str, object]:
        request = urllib.request.Request(
            f"{stub.url}/api/v1/missions/{mission}/mission-rows",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {stub.token}", "Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request) as answer:  # noqa: S310 -- loopback stub
                return dict(json.loads(answer.read()))
        except urllib.error.HTTPError as refused:
            return dict(json.loads(refused.read()))

    form = {"Spec-Kitty-Write-Protocol": "2", "Sent-At": "2026-12-28T10:00:00+00:00", "Idempotency-Key": "k"}
    empty = {"context": {"actor": "claude"}, "rows": []}
    assert post(empty, form)["code"] == "REQUEST_MALFORMED", "no rows: outside the request model"
    assert post(empty, {**form, "Spec-Kitty-Write-Protocol": "1"})["code"] == "PROTOCOL_VERSION_UNSUPPORTED"
    assert post(empty, {k: v for k, v in form.items() if k != "Idempotency-Key"})["code"] == "REQUEST_MALFORMED"


def test_a_cli_child_process_reaches_the_stub_through_the_inherited_address(stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    mission = new_mission_id()
    stubbed_events.read.serve_ledger(mission)
    script = (
        "import sys; from pathlib import Path\n"
        "from specify_cli.status.mission_rows import MissionRowType, mission_row, record_mission_rows\n"
        "from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition\n"
        "d = mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED)\n"
        "row = mission_row(MissionRowType.SPECIFY_STARTED, mission_id=sys.argv[1], at='2026-12-28T10:00:00+00:00', definition=d,"
        " payload={'actor': 'claude', 'mission_slug': 'demo'})\n"
        "record_mission_rows(Path(sys.argv[2]), sys.argv[1], [row], actor='claude', idempotency_key='child')\n"
    )
    subprocess.run([sys.executable, "-c", script, mission, str(tmp_path)], check=True, env={**_env(), "PYTHONPATH": str(_SRC)})

    assert [w.headers["Idempotency-Key"] for w in stubbed_events.write.writes("mission-rows")] == ["child"]


def _env() -> dict[str, str]:
    import os

    return dict(os.environ)


@pytest.mark.parametrize(
    ("url", "token", "fragment"),
    [
        ("https://events.example.com:8443", "t", "is not a service root"),
        ("http://10.0.0.5:8080", "t", "not a loopback host"),
        ("http://127.0.0.1", "t", "names no valid port"),
        ("http://127.0.0.1:9/api/v1", "t", "is not a service root"),
        ("http://127.0.0.1:99999", "t", "names no valid port"),
        ("http://[::1:80", "t", "is not a service root"),
        ("http://operator:s3cret@127.0.0.1:9", "t", "is not a service root"),
        ("http://127.0.0.1:9", "", "is empty"),
        ("http://127.0.0.1:9", "s3cret\nsecond-line", "printable ASCII"),
        ("http://127.0.0.1:9", "s3cret-é", "printable ASCII"),
    ],
)
def test_an_address_that_cannot_be_used_is_refused_by_name(tmp_path: Path, url: str, token: str, fragment: str) -> None:
    token_file = tmp_path / "token"
    token_file.write_text(token, encoding="utf-8")
    env = {"SPEC_KITTY_EVENTS_WRITE_URL": url, "SPEC_KITTY_EVENTS_WRITE_TOKEN_FILE": str(token_file)}
    with pytest.raises(AddressedServiceRefused, match=fragment) as excinfo:
        addressed_endpoint(WRITE_SERVICE, env)
    assert excinfo.value.error_code == AddressedServiceRefused.INVALID
    assert "s3cret" not in str(excinfo.value)


def test_a_token_file_that_is_not_text_is_refused_by_name(tmp_path: Path) -> None:
    token_file = tmp_path / "token"
    token_file.write_bytes(b"\xff\xfe\x00")
    env = {"SPEC_KITTY_EVENTS_WRITE_URL": "http://127.0.0.1:9", "SPEC_KITTY_EVENTS_WRITE_TOKEN_FILE": str(token_file)}
    with pytest.raises(AddressedServiceRefused, match="cannot be read") as excinfo:
        addressed_endpoint(WRITE_SERVICE, env)
    assert excinfo.value.error_code == AddressedServiceRefused.INVALID


def test_no_request_or_token_goes_to_the_environments_http_proxy(
    stubbed_events: StubbedEvents,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A service is on loopback; a proxy would receive its bearer token and could not reach it."""
    mission = new_mission_id()
    stubbed_events.read.serve_ledger(mission)
    with socket.create_server(("127.0.0.1", 0)) as proxy:
        proxy.setblocking(False)
        for name in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
        for name in ("http_proxy", "all_proxy"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{proxy.getsockname()[1]}")

        record_mission_rows(tmp_path, mission, [_started(mission)], actor="claude", idempotency_key="k")

        with pytest.raises(BlockingIOError):
            proxy.accept()
    assert len(stubbed_events.write.writes()) == 1


def test_a_url_without_its_token_file_is_refused_and_no_url_means_not_addressed() -> None:
    with pytest.raises(AddressedServiceRefused, match="is required"):
        addressed_endpoint(READ_SERVICE, {"SPEC_KITTY_EVENTS_READ_URL": "http://127.0.0.1:9"})
    assert addressed_endpoint(READ_SERVICE, {}) is None


def test_a_service_speaking_no_protocol_major_core_speaks_is_refused(tmp_path: Path) -> None:
    stub = EventsStub(ServiceKind("write-service", "x", "mission-write", (1,), shutdown_carries_protocol=True))
    stub.start()
    try:
        token_file = tmp_path / "token"
        token_file.write_text(stub.token, encoding="utf-8")
        with pytest.raises(AddressedServiceRefused) as excinfo:
            addressed_endpoint(WRITE_SERVICE, {"SPEC_KITTY_EVENTS_WRITE_URL": stub.url, "SPEC_KITTY_EVENTS_WRITE_TOKEN_FILE": str(token_file)})
        assert excinfo.value.error_code == AddressedServiceRefused.UNREACHABLE
    finally:
        stub.stop()


@pytest.fixture
def prebound(tmp_path: Path) -> Iterator[object]:
    """Stand-in seams bound before the stub, as the root default binds them for every test."""
    from tests._support.ledger_harness import PredeterminedLedger

    ledger = PredeterminedLedger()
    with ledger_services.bound_seams(ledger.write_seam, ledger.read_seam):
        yield ledger


def test_the_stub_takes_precedence_over_stand_in_seams_bound_for_the_test(prebound: Any, stubbed_events: StubbedEvents, tmp_path: Path) -> None:  # noqa: F811
    mission = new_mission_id()
    stubbed_events.read.serve_ledger(mission)
    record_mission_rows(tmp_path, mission, [_started(mission)], actor="claude", idempotency_key="k")
    assert prebound.writes == [], "the stand-ins stepped aside"
    assert [w.headers["Idempotency-Key"] for w in stubbed_events.write.writes("mission-rows")] == ["k"]
