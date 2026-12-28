"""A recording stub of the Events services, for tests whose guarantee is the command the CLI sends (Operator ruling, 28 Dec 2026).

"The CLI test would simply be: the correct command sent to the service API through the client, with the
service stubbed out. The service is responsible for working correctly." So the stub:

* serves ``GET /api/v1/handshake`` for its service kind (the protocol major Core speaks with it);
* checks every write against the pinned contract's *request* form: the generated client's request model
  for the route, the bearer token, ``Spec-Kitty-Write-Protocol: 2``, ``Sent-At`` and, where the contract
  requires it, ``Idempotency-Key``. A write outside the form is answered as the contract answers it
  (``400 REQUEST_MALFORMED``, ``400 PROTOCOL_VERSION_UNSUPPORTED``, ``401 WRITE_TOKEN_INVALID``; the read
  service's ``401 token_invalid`` and ``404 not_found``). Every answer is checked against the pinned bundles
  in ``tests/status/test_events_stub_fidelity.py``;
* records each request (method, path, the headers above, the decoded body) and acknowledges a write with
  one minted ULID per row (``DurabilityAck`` / ``BatchDurabilityAck``);
* answers a read only with the wire body the test supplied for that path; any other read is the contract's
  ``404 not_found``. It computes no projection and folds nothing: a write is never read back.

:func:`stubbed_events` starts one write and one read stub for the test and points the CLI at them through
the production address variables (:mod:`specify_cli.services.addressed`), so a CLI child process reaches
them too. Tests assert the recorded commands, never the service's behaviour.
"""

from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from ulid import ULID

from specify_cli.services.addressed import ADDRESS_ENV
from specify_cli.status import ledger_services
from specify_cli.services.launch_protocol import API_PREFIX, READ_SERVICE, WRITE_SERVICE, WRITE_PROTOCOL_HEADER, ServiceKind

__all__ = ["EventsStub", "Recorded", "StubbedEvents", "stubbed_events"]

_RECORDED_HEADERS = ("Idempotency-Key", "Sent-At", WRITE_PROTOCOL_HEADER)


def _write_routes() -> dict[str, tuple[str, bool]]:
    """``route suffix -> (request model name, Idempotency-Key required)`` of the write contract."""
    return {
        "work-package-transitions": ("TransitionUnitRequest", True),
        "work-package-transitions/batch": ("TransitionBatch", True),
        "inner-state-annotations": ("AnnotationRow", True),
        "operational-facts": ("OperationalFactRow", True),
        "mission-rows": ("MissionRowsRequest", True),
        "status-log-repairs": ("StatusLogRepairRequest", False),
    }


@dataclass(frozen=True)
class Recorded:
    """One request the stub received."""

    method: str
    path: str
    headers: Mapping[str, str]
    body: Any

    @property
    def route(self) -> str:
        """The path after ``/api/v1/missions/<missionId>/`` (``mission-rows``, ``work-package-transitions``, ...)."""
        return self.path.split("/", 5)[-1] if self.path.startswith(f"{API_PREFIX}/missions/") else self.path


@dataclass
class EventsStub:
    """One stubbed service of *kind*, on loopback."""

    kind: ServiceKind
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    requests: list[Recorded] = field(default_factory=list)
    served: dict[str, Any] = field(default_factory=dict)
    refusals: dict[str, tuple[int, dict[str, Any]]] = field(default_factory=dict)
    _server: ThreadingHTTPServer | None = None

    def serve(self, path: str, wire_body: Any) -> None:
        """Supply what a read of *path* (under ``/api/v1``, query included as sent) answers, as the contract's wire JSON."""
        self.served[path if path.startswith(API_PREFIX) else f"{API_PREFIX}{path}"] = wire_body

    def serve_ledger(self, mission_id: str) -> None:
        """Serve the overview of a Mission whose ledger exists, in the shape the pinned read service gives a fresh one."""
        self.serve(
            f"/missions/{mission_id}",
            {
                "conflicts": [],
                "lastTransition": None,
                "ledger": "read",
                "mid8": mission_id[:8],
                "missionId": mission_id,
                "missionLedger": "read",
                "missionLedgerUnparseableLines": None,
                "missionPosition": None,
                "missionPositionConflicts": [],
                "stateCounts": {},
                "streamCursor": "0" * 26,
                "transitionCount": 0,
                "unparseableLines": None,
                "workPackages": [],
                "wpTotal": 0,
            },
        )

    def refuse(self, route: str, status: int, code: str, *, reason: str | None = None) -> None:
        """Answer every write to *route* with the contract's refusal *code* (preset by the test; checked by the fidelity test)."""
        _, body = _problem(status, code, f"preset refusal of {route}")
        if reason is not None:
            body["reason"] = reason
        self.refusals[route] = (status, body)

    @property
    def url(self) -> str:
        assert self._server is not None
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> None:
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()

    def writes(self, route: str | None = None) -> list[Recorded]:
        """The recorded writes, optionally of one route."""
        return [r for r in self.requests if r.method == "POST" and (route is None or r.route == route)]


def _problem(status: int, code: str, detail: str) -> tuple[int, dict[str, Any]]:
    return status, {"type": "about:blank", "title": code, "status": status, "code": code, "detail": detail}


def _write_answer(stub: EventsStub, route: str, headers: Mapping[str, str], body: Any) -> tuple[int, Any]:
    import openkitty_events_mission_write_client as client

    known = _write_routes().get(route)
    if known is None:
        return _problem(404, "MISSION_NOT_FOUND", f"no write route {route!r}")
    model_name, needs_key = known
    if route in stub.refusals:
        return stub.refusals[route]
    if headers.get(WRITE_PROTOCOL_HEADER) != str(WRITE_SERVICE.protocol_versions[-1]):
        return _problem(400, "PROTOCOL_VERSION_UNSUPPORTED", f"{WRITE_PROTOCOL_HEADER} must be {WRITE_SERVICE.protocol_versions[-1]}")
    if (needs_key and not headers.get("Idempotency-Key")) or (route != "status-log-repairs" and not headers.get("Sent-At")):
        return _problem(400, "REQUEST_MALFORMED", "Idempotency-Key and Sent-At are required on this write")
    try:
        request = getattr(client, model_name).from_dict(body)
    except Exception as exc:  # noqa: BLE001 -- any validation failure is the contract's REQUEST_MALFORMED
        return _problem(400, "REQUEST_MALFORMED", f"{model_name}: {exc}")
    if route == "status-log-repairs":
        served = stub.served.get(f"POST {route}")
        return (200, served) if served is not None else _problem(404, "MISSION_NOT_FOUND", "no repair answer was supplied")
    if route == "work-package-transitions/batch":
        return 201, {"units": [{"eventIds": [str(ULID()) for _ in range(1 + (unit.annotation is not None))]} for unit in request.units]}
    rows = len(request.rows) if route == "mission-rows" else 1 + (getattr(request, "annotation", None) is not None)
    return 201, {"eventIds": [str(ULID()) for _ in range(rows)]}


def _handler(stub: EventsStub) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 -- the stdlib's signature
            """Quiet."""

        def _answer(self, status: int, body: Any) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/problem+json" if status >= 400 else "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _authorized(self) -> bool:
            if self.headers.get("Authorization") == f"Bearer {stub.token}":
                return True
            code = "WRITE_TOKEN_INVALID" if stub.kind is WRITE_SERVICE else "token_invalid"
            self._answer(*_problem(401, code, "the bearer token is not this service's"))
            return False

        def do_GET(self) -> None:  # noqa: N802 -- the stdlib's name
            if not self._authorized():
                return
            if self.path == f"{API_PREFIX}/handshake":
                versions = list(stub.kind.protocol_versions)
                self._answer(200, {"protocolVersions": versions, "serviceVersion": "stub", "instanceId": f"stub-{id(stub)}", "repositoryId": "stub"})
                return
            stub.requests.append(Recorded("GET", self.path, {}, None))
            if self.path in stub.served:
                self._answer(200, stub.served[self.path])
            else:
                self._answer(*_problem(404, "not_found", f"nothing was supplied for {self.path}"))

        def do_POST(self) -> None:  # noqa: N802 -- the stdlib's name
            if not self._authorized():
                return
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw) if raw else None
            except ValueError:
                self._answer(*_problem(400, "REQUEST_MALFORMED", "the body is not JSON"))
                return
            headers = {name: self.headers[name] for name in _RECORDED_HEADERS if self.headers.get(name) is not None}
            recorded = Recorded("POST", self.path, headers, body)
            stub.requests.append(recorded)
            if stub.kind is not WRITE_SERVICE:
                self._answer(*_problem(404, "not_found", "the read service takes no writes"))
                return
            self._answer(*_write_answer(stub, recorded.route, headers, body))

    return Handler


@dataclass(frozen=True)
class StubbedEvents:
    """The two stubs of one test; the CLI (and its children) address them through the production variables."""

    write: EventsStub
    read: EventsStub


@pytest.fixture
def stubbed_events(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[StubbedEvents]:
    """Start a write and a read stub and point the CLI at them (os.environ, so a CLI child inherits the address)."""
    stubs = StubbedEvents(write=EventsStub(WRITE_SERVICE), read=EventsStub(READ_SERVICE))
    # The stub is reached through the production address, so any stand-in seams bound for the test (the root
    # ``predetermined_ledger`` default) must step aside, or in-process CLI calls would never reach the stub. Saved and
    # restored here, not with monkeypatch: an autouse fixture may create monkeypatch first, and its late undo would
    # put the stand-ins back after their own fixture has unbound them, leaking them into later tests.
    stepped_aside = ledger_services._seams
    ledger_services._seams = None
    stops: list[Callable[[], None]] = []
    try:
        for stub in (stubs.write, stubs.read):
            stub.start()
            stops.append(stub.stop)
            url_variable, token_variable = ADDRESS_ENV[stub.kind.service]
            token_file = tmp_path / f".{stub.kind.service}.token"
            token_file.write_text(stub.token, encoding="utf-8")
            monkeypatch.setenv(url_variable, stub.url)
            monkeypatch.setenv(token_variable, str(token_file))
        yield stubs
    finally:
        for stop in stops:
            stop()
        ledger_services._seams = stepped_aside
