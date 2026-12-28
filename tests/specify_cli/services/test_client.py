"""``specify_cli.services.client``: the loopback launch client of both Events services (#6590, T092).

Runs against ``fake_service.py``, the stand-in written to the launch contract,
started directly as a subprocess (no launcher), and against a refusing socket.
Every spawned process is killed at teardown.
"""

from __future__ import annotations

import http.server
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from specify_cli.services.client import ServiceClient, ServiceUnreachable
from specify_cli.services.launch_protocol import (
    READ_SERVICE,
    WRITE_SERVICE,
    ServiceEndpoint,
    ServiceKind,
    endpoint_file_path,
    read_endpoint_file,
    repository_id,
)

pytestmark = [pytest.mark.integration]

FAKE_SERVICE = Path(__file__).with_name("fake_service.py")
_START_BUDGET_S = 10.0


def _start_fake(git_common_dir: Path, mode: str = "healthy", kind: ServiceKind = WRITE_SERVICE) -> tuple[subprocess.Popen[bytes], ServiceEndpoint]:
    env = {**os.environ, "FAKE_SERVICE_MODE": mode}
    state_dir = git_common_dir / kind.state_directory
    argv = [sys.executable, str(FAKE_SERVICE), "serve", "--root", str(git_common_dir.parent), "--state-dir", str(state_dir), "--idle-timeout", "60"]
    process = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + _START_BUDGET_S
    path = endpoint_file_path(state_dir)
    while time.monotonic() < deadline:
        if path.exists():
            return process, read_endpoint_file(path)
        time.sleep(0.02)
    process.kill()
    process.wait()
    raise AssertionError("the fake service did not publish its endpoint")


def _endpoint(port: int) -> ServiceEndpoint:
    return ServiceEndpoint("127.0.0.1", port, "t" * 43, "01INSTANCE", 1, (2,), "2026-10-30T00:00:00Z", "mission-write", "13.0.0-rc.1", "/r/kitty-events")


@pytest.fixture
def git_common_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "clone.git"
    directory.mkdir()
    return directory.resolve()


@pytest.fixture
def running(git_common_dir: Path) -> Iterator[tuple[subprocess.Popen[bytes], ServiceEndpoint]]:
    process, endpoint = _start_fake(git_common_dir)
    try:
        yield process, endpoint
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)


def test_handshake_reports_the_instance_and_the_clone(running: tuple[subprocess.Popen[bytes], ServiceEndpoint], git_common_dir: Path) -> None:
    _, endpoint = running
    handshake = ServiceClient(endpoint, WRITE_SERVICE).handshake()
    assert handshake.instance_id == endpoint.instance_id
    assert handshake.repository_id == repository_id(git_common_dir.parent)
    assert handshake.protocol_versions == (2,)


def test_health_is_ready(running: tuple[subprocess.Popen[bytes], ServiceEndpoint]) -> None:
    _, endpoint = running
    health = ServiceClient(endpoint, WRITE_SERVICE).health()
    assert (health.status, health.instance_id) == ("ready", endpoint.instance_id)


def test_shutdown_drains_and_the_process_exits(running: tuple[subprocess.Popen[bytes], ServiceEndpoint], git_common_dir: Path) -> None:
    process, endpoint = running
    ServiceClient(endpoint, WRITE_SERVICE).shutdown()
    assert process.wait(timeout=10) == 0
    assert not endpoint_file_path(git_common_dir).exists()


def test_a_wrong_token_is_unreachable_and_the_message_carries_no_token(running: tuple[subprocess.Popen[bytes], ServiceEndpoint]) -> None:
    _, endpoint = running
    wrong = replace(endpoint, token="x" * 43)
    with pytest.raises(ServiceUnreachable) as excinfo:
        ServiceClient(wrong, WRITE_SERVICE).health()
    assert "401" in str(excinfo.value)
    assert wrong.token not in str(excinfo.value)
    assert endpoint.token not in str(excinfo.value)
    assert excinfo.value.__cause__ is None


def test_a_non_2xx_answer_is_unreachable(git_common_dir: Path) -> None:
    process, endpoint = _start_fake(git_common_dir, mode="never_ready")
    try:
        with pytest.raises(ServiceUnreachable, match="503"):
            ServiceClient(endpoint, WRITE_SERVICE).health()
    finally:
        process.kill()
        process.wait(timeout=10)


class _GarbageHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        """Silent."""

    def do_GET(self) -> None:
        body = b"not json" if self.path == "/api/v1/handshake" else b'{"status": "sleeping", "instanceId": "x"}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.mark.parametrize("call", ["handshake", "health"])
def test_a_body_outside_the_contract_is_unreachable(call: str) -> None:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _GarbageHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        endpoint = _endpoint(server.server_address[1])
        with pytest.raises(ServiceUnreachable, match="contract"):
            getattr(ServiceClient(endpoint, WRITE_SERVICE), call)()
    finally:
        server.shutdown()
        server.server_close()


def _closed_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_a_refused_connection_is_unreachable() -> None:
    endpoint = _endpoint(_closed_port())
    with pytest.raises(ServiceUnreachable) as excinfo:
        ServiceClient(endpoint, WRITE_SERVICE, timeout=1.0).handshake()
    assert endpoint.token not in str(excinfo.value)
    assert "/api/v1/handshake" in str(excinfo.value)  # NFR-002: the message names the contract path, never the token
    assert excinfo.value.__cause__ is None


def test_shutdown_negotiates_once_and_sends_the_protocol_header(running: tuple[subprocess.Popen[bytes], ServiceEndpoint]) -> None:
    """The fake write service answers 400 without ``Spec-Kitty-Write-Protocol: 2``; a negotiated client passes."""
    process, endpoint = running
    client = ServiceClient(endpoint, WRITE_SERVICE)
    client.handshake()
    client.shutdown()
    assert process.wait(timeout=10) == 0


@pytest.mark.windows_ci
def test_windows_client_smoke(running: tuple[subprocess.Popen[bytes], ServiceEndpoint], git_common_dir: Path) -> None:
    """The one ``windows_ci`` test of this file (the marker is auto-skipped elsewhere): the three calls, natively."""
    process, endpoint = running
    client = ServiceClient(endpoint, WRITE_SERVICE)
    assert client.handshake().repository_id == repository_id(git_common_dir.parent)
    assert client.health().status == "ready"
    client.shutdown()
    assert process.wait(timeout=10) == 0


def test_the_read_service_shutdown_carries_no_protocol_header(git_common_dir: Path) -> None:
    """One client serves both services: the read service speaks major 1 and its /shutdown takes no protocol header."""
    process, endpoint = _start_fake(git_common_dir, kind=READ_SERVICE)
    try:
        client = ServiceClient(endpoint, READ_SERVICE)
        assert client.handshake().protocol_versions == (1,)
        client.shutdown()
        assert process.wait(timeout=10) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def test_a_write_service_speaking_only_major_1_has_no_common_protocol(running: tuple[subprocess.Popen[bytes], ServiceEndpoint]) -> None:
    """Core speaks only write major 2 (Events 13): against a major-1 client the shutdown cannot negotiate."""
    _, endpoint = running
    major_one = ServiceKind("write-service", WRITE_SERVICE.state_directory, "mission-write", (1,), shutdown_carries_protocol=True)
    with pytest.raises(ServiceUnreachable, match="no common protocol version"):
        ServiceClient(endpoint, major_one).shutdown()
