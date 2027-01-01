#!/usr/bin/env python3
"""A stand-in Events service written to the launch contract (#6590, #434, T092).

spec-kitty-events ``contracts/service-launch/LAUNCHER.md`` is the contract this script
follows, so the real ``command-cli`` or ``mission-status-api`` binary drops in where the
tests run this file. It is a launch double only: it serves no ledger route and folds no row.

* ``serve --root <abs> --state-dir <abs> [--storage-dir <abs>] [--idle-timeout <seconds>]``;
  the state directory's name says which service it plays: ``spec-kitty-write-service`` is
  the write service (protocol major 2, contract ``mission-write``, ``/shutdown`` needs the
  protocol header), ``spec-kitty-custody-service`` the custody service
  (``execution-service/contracts/undertaking-custody/LAUNCH.md``: major 1, contract
  ``undertaking-custody``, no storage: ``--storage-dir`` exits 2 and ``endpoint.json`` has no
  ``storage_dir``), anything else the read service (major 1, ``mission-status``);
* ``binding.json`` in the state directory: a later start with another root, storage
  directory or service exits 3 (``STATE_DIR_ROOT_MISMATCH`` on stderr);
* an exclusive OS lock on ``<state dir>/service.lock`` for the whole life of the process;
  when the lock is held it exits 0 at once;
* ``endpoint.json`` (every ``EndpointFile`` key, ``contract`` and ``storage_dir`` included,
  owner-only) published by writing a temporary file and renaming it into place, and deleted
  at exit only while it still names this process's ``instance_id``;
* ``GET /api/v1/handshake``, ``GET /api/v1/health`` and ``POST /api/v1/shutdown``, each
  behind ``Authorization: Bearer <token>`` (401 otherwise); every other path is a 404.

Standard library only, like a real service binary: it imports nothing from
spec-kitty. Tests run it as ``[sys.executable, fake_service.py, ...]`` so it is
portable to Windows. Behaviour switches for tests come from ``FAKE_SERVICE_MODE``:

``healthy`` (default), ``never_ready`` (health answers 503), ``wrong_repo``,
``wrong_protocol``, ``exit_immediately`` (exit 1 before anything),
``slow_start:<seconds>`` (sleep before publishing), ``contract:<version>`` (publish that
contract version), ``storage:<path>`` (publish that storage directory), ``ignore_shutdown``
(answer 202 to ``/api/v1/shutdown`` and keep serving), ``hang`` (accept connections,
never answer).

Not a test module (no ``test_`` prefix), so pytest never collects it.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import http.server
import json
import os
import secrets
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

WRITE_STATE_DIRECTORY = "spec-kitty-write-service"
CUSTODY_STATE_DIRECTORY = "spec-kitty-custody-service"
CONTRACT_VERSION_ENV = "FAKE_SERVICE_CONTRACT_VERSION"
DEFAULT_CONTRACT_VERSION = "13.0.0"
BINDING_FILE = "binding.json"
_EXIT_STATE_DIR_ROOT_MISMATCH = 3
ENDPOINT_FILE = "endpoint.json"
LOCK_FILE = "service.lock"
MODE_ENV = "FAKE_SERVICE_MODE"
API_PREFIX = "/api/v1"
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_EXIT_IMMEDIATELY_CODE = 1


def _mode() -> tuple[str, str]:
    raw = os.environ.get(MODE_ENV, "healthy")
    name, _, argument = raw.partition(":")
    return name, argument


def _instance_id() -> str:
    """A ULID-shaped id: 26 Crockford base-32 characters."""
    return "".join(secrets.choice(_CROCKFORD) for _ in range(26))


def _repository_id(root: Path) -> str:
    return hashlib.sha256(root.resolve().as_posix().encode("utf-8")).hexdigest()  # noqa: TID251 -- served root identity, not a charter hash


def _take_lock(directory: Path) -> int | None:
    """The locked descriptor of ``service.lock``, or ``None`` when another process holds it."""
    descriptor = os.open(directory / LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        return None
    return descriptor


class _State:
    """Everything the request handler reads."""

    def __init__(self, root: Path, state_dir: Path, mode: str) -> None:
        self.root = root
        self.write = state_dir.name == WRITE_STATE_DIRECTORY
        self.custody = state_dir.name == CUSTODY_STATE_DIRECTORY
        self.mode = mode
        self.token = secrets.token_urlsafe(32)
        self.instance_id = _instance_id()
        self.draining = False
        self.last_request = time.monotonic()
        self.stop = threading.Event()

    def handshake(self) -> dict[str, Any]:
        repository = _repository_id(self.root)
        if self.mode == "wrong_repo":
            repository = _repository_id(self.root / "another-clone")
        versions = [99] if self.mode == "wrong_protocol" else self.versions()
        return {"protocolVersions": versions, "serviceVersion": "fake", "instanceId": self.instance_id, "repositoryId": repository}

    def contract(self) -> str:
        if self.custody:
            return "undertaking-custody"
        return "mission-write" if self.write else "mission-status"

    def versions(self) -> list[int]:
        return [2] if self.write else [1]

    def health(self) -> tuple[int, dict[str, Any]]:
        if self.mode == "never_ready":
            return 503, {"code": "SERVICE_BUSY", "status": 503, "title": "not ready"}
        return 200, {"status": "draining" if self.draining else "ready", "instanceId": self.instance_id}


def _handler(state: _State) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            """Silent: request lines never reach ``service.log``."""

        def _send(self, status: int, body: dict[str, Any] | None = None) -> None:
            payload = b"" if body is None else json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _authorized(self) -> bool:
            state.last_request = time.monotonic()
            if state.mode == "hang":
                state.stop.wait()  # a hung service: the connection is accepted, no answer ever comes
                return False
            supplied = self.headers.get("Authorization", "")
            if hmac.compare_digest(supplied.encode("utf-8"), f"Bearer {state.token}".encode()):
                return True
            self._send(401, {"code": "WRITE_TOKEN_INVALID", "status": 401, "title": "invalid token"})
            return False

        def do_GET(self) -> None:
            if not self._authorized():
                return
            if self.path == f"{API_PREFIX}/handshake":
                self._send(200, state.handshake())
            elif self.path == f"{API_PREFIX}/health":
                self._send(*state.health())
            else:
                self._send(404, {"title": "no such route"})

        def do_POST(self) -> None:
            if not self._authorized():
                return
            if self.path != f"{API_PREFIX}/shutdown":
                self._send(404, {"title": "no such route"})
                return
            if state.write and self.headers.get("Spec-Kitty-Write-Protocol") != "2":
                self._send(400, {"code": "PROTOCOL_VERSION_UNSUPPORTED", "status": 400, "title": "protocol header"})
                return
            self._send(202)
            if state.mode != "ignore_shutdown":
                state.draining = True
                state.stop.set()

    return Handler


def _publish(directory: Path, state: _State, port: int, storage_dir: Path) -> Path:
    endpoint = directory / ENDPOINT_FILE
    temporary = directory / f".endpoint.{os.getpid()}.tmp"
    document = {
        "schema_version": 1,
        "host": "127.0.0.1",
        "port": port,
        "token": state.token,
        "instance_id": state.instance_id,
        "pid": os.getpid(),
        "protocol_versions": state.versions(),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "contract": {"name": state.contract(), "version": _contract_version(state.mode)},
    }
    if not state.custody:
        document["storage_dir"] = _storage_published(state.mode, storage_dir)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(document, handle)
    os.replace(temporary, endpoint)
    return endpoint


def _unpublish(endpoint: Path, instance_id: str) -> None:
    """Delete the endpoint file only while it still names this instance."""
    with contextlib.suppress(OSError, ValueError):
        if json.loads(endpoint.read_text(encoding="utf-8")).get("instance_id") == instance_id:
            endpoint.unlink()


def _wait(state: _State, idle_timeout: float | None) -> None:
    while not state.stop.wait(0.05):
        if idle_timeout is not None and time.monotonic() - state.last_request > idle_timeout:
            return


def _contract_version(mode: str) -> str:
    name, _, argument = mode.partition(":")
    return argument if name == "contract" else os.environ.get(CONTRACT_VERSION_ENV, DEFAULT_CONTRACT_VERSION)


def _storage_published(mode: str, storage_dir: Path) -> str:
    name, _, argument = mode.partition(":")
    return argument if name == "storage" else storage_dir.resolve().as_posix()


def _bind(state_dir: Path, binding: dict[str, str]) -> bool:
    """Record the binding on a first start; ``False`` when the state directory is bound to something else."""
    path = state_dir / BINDING_FILE
    if path.is_file():
        return bool(json.loads(path.read_text(encoding="utf-8")) == binding)
    path.write_text(json.dumps(binding), encoding="utf-8")
    return True


def serve(root: Path, state_dir: Path, storage_dir: Path, idle_timeout: float | None) -> int:
    full_mode = os.environ.get(MODE_ENV, "healthy")
    mode, argument = _mode()
    if mode == "exit_immediately":
        return _EXIT_IMMEDIATELY_CODE
    with contextlib.suppress(FileExistsError):
        state_dir.mkdir(mode=0o700)
    service = {WRITE_STATE_DIRECTORY: "command-cli", CUSTODY_STATE_DIRECTORY: "undertaking-custody-api"}.get(state_dir.name, "mission-status-api")
    if not _bind(state_dir, {"service": service, "root": root.resolve().as_posix(), "storage_dir": storage_dir.resolve().as_posix()}):
        print("STATE_DIR_ROOT_MISMATCH: the state directory is bound to another service, root or storage directory", file=sys.stderr, flush=True)
        return _EXIT_STATE_DIR_ROOT_MISMATCH
    lock = _take_lock(state_dir)
    if lock is None:
        print("fake service: the lock is held; another instance serves this state directory", flush=True)
        return 0
    state = _State(root, state_dir, full_mode if mode in ("contract", "storage") else mode)
    signal.signal(signal.SIGTERM, lambda *_: state.stop.set())
    if mode == "slow_start":
        time.sleep(float(argument or "1"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    endpoint = _publish(state_dir, state, server.server_address[1], storage_dir)
    print(f"fake service {state.instance_id} ready on 127.0.0.1:{server.server_address[1]}", flush=True)
    try:
        _wait(state, idle_timeout)
    finally:
        _unpublish(endpoint, state.instance_id)
        server.shutdown()
        os.close(lock)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fake-events-service")
    commands = parser.add_subparsers(dest="command", required=True)
    serve_parser = commands.add_parser("serve")
    serve_parser.add_argument("--root", required=True, type=Path)
    serve_parser.add_argument("--state-dir", required=True, type=Path)
    serve_parser.add_argument("--storage-dir", type=Path, default=None)
    serve_parser.add_argument("--idle-timeout", type=float, default=None)
    args = parser.parse_args(argv)
    if not args.root.is_absolute() or not args.state_dir.is_absolute() or (args.storage_dir is not None and not args.storage_dir.is_absolute()):
        parser.error("--root, --state-dir and --storage-dir must be absolute")
    if args.state_dir.name == CUSTODY_STATE_DIRECTORY and args.storage_dir is not None:
        parser.error("the custody service has no --storage-dir")
    storage = args.storage_dir if args.storage_dir is not None else args.root / "kitty-events"
    return serve(args.root, args.state_dir, storage, args.idle_timeout)


if __name__ == "__main__":
    sys.exit(main())
