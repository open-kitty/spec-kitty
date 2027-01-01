"""A recording stub of the undertaking custody service, for tests whose subject is what Core asks of it (#8841).

The service (``execution-service/``) owns how refs are read; its own tests assure that. Core's tests
assure its client, the requests it sends and how it handles each answer (Open Packs ``DIRECTIVE_054``,
mock only at the responsibility boundary). So the stub:

* answers the launch routes (``/handshake``, ``/health``) for the repository root it was given, the API
  root, the paged undertakings list, an undertaking with its holders, a holder's artefact listing and
  the content of ``meta.json``, each built from the contract's own example of that answer
  (``execution-service/contracts/undertaking-custody/examples``), so the bodies keep the contract's
  form; ``tests/specify_cli/services/test_custody.py`` checks each against the contract's schema;
* holds only what the test told it (:meth:`CustodyStub.hold`, :attr:`CustodyStub.incomplete_refs`): it
  reads no repository and decides nothing about refs;
* refuses a request without its bearer token as the contract does (``401 token_invalid``) and anything
  it was not told about with ``404``;
* answers a path the test preset (:meth:`CustodyStub.answer`) with exactly that status and body;
* records every request path, query included, in the order received;
* told ``writes = True``, says so at the root, links ``record-revision`` on a branch's listing (not for a
  ref in :attr:`CustodyStub.protected_refs`), keeps each posted body in :attr:`CustodyStub.recorded` and
  answers with the receipt example, or with what :meth:`CustodyStub.answer_record` set. It moves no branch.

:func:`addressed_custody_stub` starts one and points Core at it through the production address variables.
"""

from __future__ import annotations

import copy
import json
import secrets
import threading
import zlib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from specify_cli.services.custody import CUSTODY_ADDRESS_ENV
from specify_cli.services.launch_protocol import API_PREFIX, repository_id

__all__ = ["CONTRACT_DIR", "CustodyStub", "addressed_custody_stub", "contract_example"]

CONTRACT_DIR = Path(__file__).resolve().parents[2] / "execution-service" / "contracts" / "undertaking-custody"
_UNDERTAKINGS = f"{API_PREFIX}/undertakings"
_JSON = "application/json"
_PROBLEM = "application/problem+json"


@cache
def _example(name: str) -> Any:
    return yaml.safe_load((CONTRACT_DIR / "examples" / f"{name}.yaml").read_text(encoding="utf-8"))["value"]


def contract_example(name: str) -> Any:
    """A fresh copy of the contract's example *name* (``Problem.token-invalid``, ``UndertakingPage.first``, ...)."""
    return copy.deepcopy(_example(name))


@dataclass
class _Held:
    mission_id: str
    handle: str
    #: ``ref -> the bytes of meta.json as that ref holds it``, in the order told.
    holders: dict[str, bytes] = field(default_factory=dict)
    #: Refs that hold the identity in two directories: listed as holders, without an ``artefacts`` link.
    twice: set[str] = field(default_factory=set)
    resolution: str = "resolved"


@dataclass
class CustodyStub:
    """One stubbed custody service on loopback, for the repository at *root*."""

    root: Path
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    instance_id: str = "01MB3BV7PYZ59XQNMA401XY3XJ"
    page_size: int = 50
    health: str = "ready"
    incomplete_refs: list[str] = field(default_factory=list)
    requests: list[str] = field(default_factory=list)
    writes: bool = False
    protected_refs: set[str] = field(default_factory=set)
    #: Every body posted to ``record-revision``, decoded, in the order received.
    recorded: list[dict[str, Any]] = field(default_factory=list)
    _record_answer: tuple[int, bytes, str] | None = None
    _drop_record: Callable[[], None] | None = None
    _held: dict[str, _Held] = field(default_factory=dict)
    _preset: dict[str, tuple[int, bytes, str]] = field(default_factory=dict)
    _server: ThreadingHTTPServer | None = None

    # -- what the test tells it ------------------------------------------------

    def hold(self, mission_id: str, handle: str, ref: str, meta: Mapping[str, Any] | bytes, *, twice: bool = False, resolution: str = "resolved") -> None:
        """*ref* holds the undertaking *mission_id* with this ``meta.json``; call again for another holder."""
        held = self._held.setdefault(mission_id, _Held(mission_id, handle))
        held.holders[ref] = meta if isinstance(meta, bytes) else json.dumps(dict(meta)).encode("utf-8")
        held.resolution = resolution
        if twice:
            held.twice.add(ref)

    def answer(self, path: str, status: int, body: Any, *, content_type: str | None = None) -> None:
        """Answer every request for exactly *path* (query included) with *status* and *body* (bytes, or JSON to encode)."""
        payload = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self._preset[path] = (status, payload, content_type or (_PROBLEM if status >= 400 else _JSON))

    def answer_record(self, status: int, body: Any) -> None:
        """Answer every ``record-revision`` request with *status* and *body*."""
        self._record_answer = (status, json.dumps(body).encode("utf-8"), _PROBLEM if status >= 400 else _JSON)

    def drop_record(self, first: Callable[[], None] = lambda: None) -> None:
        """Take a ``record-revision`` request, do *first*, and close the connection without an answer."""
        self._drop_record = first

    # -- the answers -----------------------------------------------------------

    @staticmethod
    def revision_of(ref: str) -> str:
        """A stand-in commit id for the tip of *ref*: 40 hexadecimal digits, the same for the same ref."""
        return format(zlib.crc32(ref.encode("utf-8")), "08x") * 5

    def _source(self, ref: str, selection: str) -> dict[str, Any]:
        source: dict[str, Any] = contract_example("UndertakingDetail.resolved")["source"]
        source.update(revision=self.revision_of(ref), ref=ref, selection=selection)
        return source

    def _summary(self, held: _Held) -> dict[str, Any]:
        summary: dict[str, Any] = contract_example("UndertakingPage.first")["items"][0]
        own = f"{_UNDERTAKINGS}/{held.mission_id}"
        resolved = held.resolution == "resolved"
        summary.update(
            undertakingId=held.mission_id,
            handle=held.handle,
            title=held.handle,
            resolution=held.resolution,
            source=self._source(next(iter(held.holders)), "only") if resolved else None,
        )
        summary["_links"] = {"self": {"href": own}, **({"artefacts": {"href": f"{own}/artefacts"}} if resolved else {})}
        return summary

    def _page(self, query: Mapping[str, list[str]]) -> dict[str, Any]:
        ids = sorted(self._held, reverse=True)  # newest identity first
        cursor = query.get("pageCursor", [None])[0]
        rest = [i for i in ids if cursor is None or i < cursor]
        shown, more = rest[: self.page_size], rest[self.page_size :]
        own = f"{_UNDERTAKINGS}?pageSize={self.page_size}"
        page: dict[str, Any] = contract_example("UndertakingPage.first")
        page.update(
            items=[self._summary(self._held[i]) for i in shown],
            incompleteRefs=list(self.incomplete_refs),
            next=shown[-1] if more else None,
        )
        page["_links"] = {"self": {"href": own if cursor is None else f"{own}&pageCursor={cursor}"}}
        if more:
            page["_links"]["next"] = {"href": f"{own}&pageCursor={shown[-1]}"}
        return page

    def _detail(self, held: _Held) -> dict[str, Any]:
        detail = self._summary(held)
        own = f"{_UNDERTAKINGS}/{held.mission_id}"
        detail["holders"] = [
            {
                "ref": ref,
                "revision": self.revision_of(ref),
                "current": held.resolution == "resolved" and ref == next(iter(held.holders)),
                "_links": {} if ref in held.twice else {"artefacts": {"href": f"{own}/artefacts?ref={ref}"}},
            }
            for ref in held.holders
        ]
        return detail

    def _listing(self, held: _Held, ref: str) -> dict[str, Any]:
        listing: dict[str, Any] = contract_example("ArtefactListing.committed")
        own = f"{_UNDERTAKINGS}/{held.mission_id}"
        pinned = f"artefact=meta.json&revision={self.revision_of(ref)}"
        meta = listing["artefacts"][0]
        meta.update(size=len(held.holders[ref]))
        meta["_links"] = {"content": {"href": f"{own}/artefacts/content?{pinned}"}, "revisions": {"href": f"{own}/artefacts/revisions?{pinned}"}}
        listing.update(undertakingId=held.mission_id, source=self._source(ref, "requested"), artefacts=[meta])
        listing["_links"] = {"self": {"href": f"{own}/artefacts?revision={self.revision_of(ref)}"}, "undertaking": {"href": own}}
        if self.writes and ref not in self.protected_refs:
            listing["_links"]["record-revision"] = {"href": f"{own}/revisions"}
        return listing

    def record(self, path: str, body: bytes) -> tuple[int, bytes, str] | None:
        """Keep a posted revision and answer it; ``None`` closes the connection unanswered."""
        mission_id = path.removeprefix(f"{_UNDERTAKINGS}/").removesuffix("/revisions")
        if not self.writes or mission_id not in self._held:
            return self._not_found()
        request: dict[str, Any] = json.loads(body)
        self.recorded.append(request)
        if self._drop_record is not None:
            self._drop_record()
            return None
        if self._record_answer is not None:
            return self._record_answer
        receipt: dict[str, Any] = contract_example("RevisionReceipt.recorded")
        receipt.update(undertakingId=mission_id, ref=request["ref"], previousRevision=request["expectedRevision"])
        return 201, json.dumps(receipt).encode("utf-8"), _JSON

    def _not_found(self) -> tuple[int, bytes, str]:
        return 404, json.dumps(contract_example("Problem.undertaking-not-found")).encode("utf-8"), _PROBLEM

    def _undertaking_route(self, rest: str, query: Mapping[str, list[str]]) -> tuple[int, bytes, str]:
        mission_id, _, tail = rest.partition("/")
        held = self._held.get(mission_id)
        if held is None:
            return self._not_found()
        if not tail:
            return 200, json.dumps(self._detail(held)).encode("utf-8"), _JSON
        ref = query.get("ref", [None])[0]
        if tail == "artefacts" and ref in held.holders and ref not in held.twice:
            return 200, json.dumps(self._listing(held, ref)).encode("utf-8"), _JSON
        revision = query.get("revision", [None])[0]
        if tail == "artefacts/content" and query.get("artefact") == ["meta.json"]:
            for holder, meta in held.holders.items():
                if self.revision_of(holder) == revision:
                    return 200, meta, _JSON
        return self._not_found()

    def respond(self, path: str) -> tuple[int, bytes, str]:
        """The status, body and media type of a GET of *path* with the token (what the handler sends)."""
        if path in self._preset:
            return self._preset[path]
        parts = urlsplit(path)
        query = parse_qs(parts.query)
        if parts.path == f"{API_PREFIX}/handshake":
            handshake = contract_example("Handshake.handshake")
            handshake.update(instanceId=self.instance_id, repositoryId=repository_id(self.root))
            return 200, json.dumps(handshake).encode("utf-8"), _JSON
        if parts.path == f"{API_PREFIX}/health":
            return 200, json.dumps({"status": self.health, "instanceId": self.instance_id}).encode("utf-8"), _JSON
        if parts.path == API_PREFIX:
            root = contract_example("ApiRoot.root")
            root["capabilities"]["writes"] = self.writes
            return 200, json.dumps(root).encode("utf-8"), _JSON
        if parts.path == _UNDERTAKINGS:
            return 200, json.dumps(self._page(query)).encode("utf-8"), _JSON
        if parts.path.startswith(f"{_UNDERTAKINGS}/"):
            return self._undertaking_route(parts.path.removeprefix(f"{_UNDERTAKINGS}/"), query)
        return self._not_found()

    # -- the server ------------------------------------------------------------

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

    def data_requests(self) -> list[str]:
        """The recorded requests after the launch routes (handshake and health)."""
        launch = (f"{API_PREFIX}/handshake", f"{API_PREFIX}/health")
        return [path for path in self.requests if path not in launch]


def _handler(stub: CustodyStub) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 -- the stdlib's signature
            """Quiet."""

        def _reply(self, answer: tuple[int, bytes, str] | None) -> None:
            if answer is None:
                self.close_connection = True
                return
            status, payload, media = answer
            self.send_response(status)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _admitted(self) -> bool:
            if self.headers.get("Authorization") == f"Bearer {stub.token}":
                stub.requests.append(self.path)
                return True
            self._reply((401, json.dumps(contract_example("Problem.token-invalid")).encode("utf-8"), _PROBLEM))
            return False

        def do_GET(self) -> None:  # noqa: N802 -- the stdlib's name
            if self._admitted():
                self._reply(stub.respond(self.path))

        def do_POST(self) -> None:  # noqa: N802 -- the stdlib's name
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            if self._admitted():
                self._reply(stub.record(self.path, body))

    return Handler


@contextmanager
def addressed_custody_stub(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[CustodyStub]:
    """Start a custody stub for the repository at *root* and point Core at it (os.environ, so a CLI child inherits it)."""
    stub = CustodyStub(root=root)
    stub.start()
    try:
        url_variable, token_variable = CUSTODY_ADDRESS_ENV
        token_file = tmp_path / ".custody-service.token"
        token_file.write_text(stub.token, encoding="utf-8")
        monkeypatch.setenv(url_variable, stub.url)
        monkeypatch.setenv(token_variable, str(token_file))
        yield stub
    finally:
        stub.stop()
