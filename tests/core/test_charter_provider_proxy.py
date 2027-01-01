"""Which requests of Core's Charter client may go through the environment's HTTP proxy.

The generated client takes its proxy from the environment and exempts nothing by itself. A service on
this machine is not reachable through a proxy, which would only receive the bearer token; a remote one
may be reachable no other way. The real client is used, and the proxy is a recording server.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from specify_cli.core import charter_provider as cp
from specify_cli.core import governance_provider as gp

pytestmark = pytest.mark.unit

_TOKEN = "s3cret"


@pytest.fixture
def proxied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, str | None]]]:
    """The environment names an HTTP proxy; yields the ``(URL, Authorization)`` of each request it received."""
    received: list[tuple[str, str | None]] = []

    class _Proxy(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 -- the stdlib's name
            received.append((self.path, self.headers.get("Authorization")))
            self.send_error(502)

        def log_message(self, *_args: object) -> None:
            """Keep the test output quiet."""

    server = HTTPServer(("127.0.0.1", 0), _Proxy)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    token = tmp_path / "token"
    token.write_text(_TOKEN, encoding="utf-8")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv(cp.CREDENTIAL_PATH_ENV, str(token))
    try:
        yield received
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def _read() -> object:
    pointer = gp.Pointer(activation_id="proj", revision="r")
    return cp.read_authority_source(gp.Established(pointer=pointer))


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "localhost", "[::1]"])
def test_a_service_on_this_machine_is_not_asked_through_the_proxy(proxied: list[tuple[str, str | None]], monkeypatch: pytest.MonkeyPatch, host: str) -> None:
    monkeypatch.setenv(cp.URL_ENV, f"http://{host}:9")  # nothing listens there

    assert isinstance(_read(), gp.Unavailable)
    assert proxied == []


def test_a_remote_service_is_asked_through_the_proxy(proxied: list[tuple[str, str | None]], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cp.URL_ENV, "http://charter.example.test:8080")

    assert isinstance(_read(), gp.Unavailable)
    assert proxied == [("http://charter.example.test:8080/api/v1/activations/proj", f"Bearer {_TOKEN}")]
