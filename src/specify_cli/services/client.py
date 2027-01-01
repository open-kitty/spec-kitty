"""The launcher's loopback client of the Events services: handshake, health and shutdown (#6590, T092).

One client serves both services: the launch routes are common to both (spec-kitty-events
``contracts/service-launch``, Core-owner decision on the interface proposal's item 16: Core keeps this
hand-written stdlib client rather than the generated service-launch client wheel).

The transport is plain HTTP to ``127.0.0.1``, on purpose: the endpoint file
only ever names the loopback host (``read_endpoint_file`` refuses anything
else) and the bearer token in that owner-only file is the credential, so TLS
would add nothing (ADR 2026-10-27-1; CLAUDE.md, loopback HTTP). The standard
library's ``http.client`` is used instead of httpx so the warm path (NFR-001)
pays no third-party import cost.

Every operation is called under the contract's server prefix, ``/api/v1``: the
paths are the launch protocol module's constants, never literals here (#6910).

The request and response shapes are the launch protocol module's
(``specify_cli.services.launch_protocol``); nothing is redefined here.
``/api/v1/handshake`` and ``/api/v1/health`` carry the bearer token only;
``/api/v1/shutdown`` also carries the negotiated major in
``Spec-Kitty-Write-Protocol`` on the write service, and no header on the read service
(LAUNCHER.md, "Stop").

Every failure -- a refused connection, a timeout, a non-2xx answer, a body
outside the contract -- is a :class:`ServiceUnreachable` whose message names the
operation and the cause but never the token, and which chains no exception.
"""

from __future__ import annotations

import http.client
import json
from collections.abc import Mapping
from typing import Any

from specify_cli.services.launch_protocol import (
    HANDSHAKE_PATH,
    HEALTH_PATH,
    SHUTDOWN_PATH,
    WRITE_PROTOCOL_HEADER,
    Handshake,
    Health,
    LaunchShapeError,
    ServiceEndpoint,
    ServiceKind,
    negotiate_protocol_version,
)

__all__ = ["ServiceClient", "ServiceUnreachable", "exchange"]

DEFAULT_TIMEOUT_S = 2.0
_MAX_BODY_BYTES = 64 * 1024
_GET = "GET"
_POST = "POST"


class ServiceUnreachable(Exception):
    """The service did not answer as the contract says (internal to the launcher; never carries the token)."""


def _decode(body: bytes, what: str) -> Mapping[str, Any]:
    try:
        document: Any = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        document = None
    if not isinstance(document, Mapping):
        raise ServiceUnreachable(f"{what} answered with a body outside the contract (not a JSON object)")
    return document


def exchange(
    endpoint: ServiceEndpoint,
    method: str,
    path: str,
    headers: Mapping[str, str] | None = None,
    *,
    timeout: float,
    max_body_bytes: int,
    body: bytes | None = None,
) -> tuple[int, bytes]:
    """One request (with *body*, when given) to the loopback service *endpoint* names, with its bearer token: the status and the body.

    The one place Core sends to a launched or addressed service outside the generated clients. At most
    ``max_body_bytes + 1`` bytes are read, so the caller can tell a body that is too large. A refused
    connection, a timeout or a broken answer is a :class:`ServiceUnreachable` that names the request and
    the kind of failure, never the token, and chains no exception; a non-2xx status is the caller's to judge.
    """
    what = f"{method} {path}"
    connection = http.client.HTTPConnection(endpoint.host, endpoint.port, timeout=timeout)
    sent = {"Authorization": f"Bearer {endpoint.token}", **(headers or {})}
    failure: str | None = None
    status, answer = 0, b""
    try:
        connection.request(method, path, body=body, headers=sent)
        response = connection.getresponse()
        status, answer = response.status, response.read(max_body_bytes + 1)
    except (OSError, http.client.HTTPException) as exc:
        failure = type(exc).__name__
    finally:
        connection.close()
    # Raised outside the handler, so no exception (and no request state) is chained.
    if failure is not None:
        raise ServiceUnreachable(f"{what} failed ({failure})")
    return status, answer


class ServiceClient:
    """One running service, reached through the endpoint its file names."""

    def __init__(self, endpoint: ServiceEndpoint, kind: ServiceKind, *, timeout: float = DEFAULT_TIMEOUT_S) -> None:
        self._endpoint = endpoint
        self._kind = kind
        self._timeout = timeout
        self._protocol_version: int | None = None

    def _request(self, method: str, path: str, headers: Mapping[str, str] | None = None) -> tuple[int, bytes]:
        what = f"{method} {path}"
        status, body = exchange(self._endpoint, method, path, headers, timeout=self._timeout, max_body_bytes=_MAX_BODY_BYTES)
        if not 200 <= status < 300:
            raise ServiceUnreachable(f"{what} answered {status}")
        if len(body) > _MAX_BODY_BYTES:
            raise ServiceUnreachable(f"{what} answered with a body outside the contract (too large)")
        return status, body

    def _get(self, path: str) -> Mapping[str, Any]:
        _, body = self._request(_GET, path)
        return _decode(body, f"{_GET} {path}")

    def handshake(self) -> Handshake:
        """``GET /api/v1/handshake``; it also remembers the negotiated major when one exists."""
        wire = self._get(HANDSHAKE_PATH)
        try:
            handshake = Handshake.from_wire(wire)
        except LaunchShapeError:
            raise ServiceUnreachable(f"{_GET} {HANDSHAKE_PATH} answered with a body outside the contract") from None
        try:
            self._protocol_version = negotiate_protocol_version(handshake.protocol_versions, self._kind.protocol_versions)
        except LaunchShapeError:
            self._protocol_version = None
        return handshake

    def health(self) -> Health:
        """``GET /api/v1/health``."""
        wire = self._get(HEALTH_PATH)
        try:
            return Health.from_wire(wire)
        except LaunchShapeError:
            raise ServiceUnreachable(f"{_GET} {HEALTH_PATH} answered with a body outside the contract") from None

    def shutdown(self) -> None:
        """``POST /api/v1/shutdown``; on the write service with the negotiated major (a handshake first when none is known yet)."""
        if not self._kind.shutdown_carries_protocol:
            self._request(_POST, SHUTDOWN_PATH)
            return
        if self._protocol_version is None:
            handshake = self.handshake()
            if self._protocol_version is None:
                raise ServiceUnreachable(f"no common protocol version with the service (it speaks {list(handshake.protocol_versions)})")
        self._request(_POST, SHUTDOWN_PATH, {WRITE_PROTOCOL_HEADER: str(self._protocol_version)})
