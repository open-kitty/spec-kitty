"""An Events service the CLI is pointed at by address, instead of one it launches (Operator ruling, 28 Dec 2026).

Like Charter (``SPEC_KITTY_CHARTER_URL`` / ``SPEC_KITTY_CHARTER_TOKEN_FILE``), each Events service may be
reached at an address an operator gives:

* ``SPEC_KITTY_EVENTS_WRITE_URL`` and ``SPEC_KITTY_EVENTS_WRITE_TOKEN_FILE`` for the write service;
* ``SPEC_KITTY_EVENTS_READ_URL`` and ``SPEC_KITTY_EVENTS_READ_TOKEN_FILE`` for the read service.

When a service's URL is set, Core uses that service and never launches it. The URL is the service's
root (``http://127.0.0.1:<port>``); the token file holds the bearer token. Before the endpoint is used,
``GET /api/v1/handshake`` must name a protocol major Core speaks with that service. Unlike a launched
service, an addressed one is not bound to this checkout, so no repository identity is checked.

**Loopback only.** The launch contract is plain HTTP on loopback with a bearer token; a remote or
shared service is spec-kitty-events #417's open design. Any other host, scheme, or a path, user or
query in the URL is refused by name. No refusal repeats the token, or a URL that was not accepted: either may hold a secret.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from specify_cli.core.errors import StructuredError
from specify_cli.services.client import ServiceClient, ServiceUnreachable
from specify_cli.services.launch_protocol import READ_SERVICE, WRITE_SERVICE, LaunchShapeError, ServiceEndpoint, ServiceKind, negotiate_protocol_version

__all__ = ["ADDRESS_ENV", "AddressedServiceRefused", "addressed_endpoint"]

#: ``service -> (URL variable, token-file variable)``.
ADDRESS_ENV: Mapping[str, tuple[str, str]] = {
    WRITE_SERVICE.service: ("SPEC_KITTY_EVENTS_WRITE_URL", "SPEC_KITTY_EVENTS_WRITE_TOKEN_FILE"),
    READ_SERVICE.service: ("SPEC_KITTY_EVENTS_READ_URL", "SPEC_KITTY_EVENTS_READ_TOKEN_FILE"),
}
_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
_NOT_A_ROOT = "the URL is not a service root of the form http://127.0.0.1:<port>"


class AddressedServiceRefused(StructuredError):
    """An Events service address that cannot be used; nothing was sent to it."""

    #: The URL or its token file is malformed, missing, or names a host other than loopback.
    INVALID = "EVENTS_SERVICE_ADDRESS_INVALID"
    #: The addressed service did not answer its handshake, or speaks no protocol major Core speaks.
    UNREACHABLE = "EVENTS_SERVICE_ADDRESS_UNREACHABLE"

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = code

    def __str__(self) -> str:
        return f"{self.args[0]}\nError code: {self.error_code}."


def _invalid(variable: str, why: str) -> AddressedServiceRefused:
    return AddressedServiceRefused(AddressedServiceRefused.INVALID, f"{variable}: {why}")


def _host_port(url: str, variable: str) -> tuple[str, int]:
    try:
        parts = urlsplit(url)
    except ValueError:
        raise _invalid(variable, _NOT_A_ROOT) from None
    if parts.scheme != "http" or parts.path not in ("", "/") or parts.query or parts.fragment or parts.username or parts.password:
        raise _invalid(variable, _NOT_A_ROOT)
    if parts.hostname not in _LOOPBACK:
        raise _invalid(variable, f"{parts.hostname!r} is not a loopback host; a remote service is not supported (spec-kitty-events #417)")
    try:
        port = parts.port
    except ValueError:
        port = None
    if port is None:
        raise _invalid(variable, "the URL names no valid port")
    return parts.hostname, port


def _token(path: str, variable: str) -> str:
    try:
        token = Path(path).read_text(encoding="utf-8").strip()
    except (OSError, ValueError) as exc:  # ValueError: not UTF-8 text, or a path the OS cannot take
        raise _invalid(variable, f"the token file {path!r} cannot be read ({type(exc).__name__})") from None
    if not token:
        raise _invalid(variable, f"the token file {path!r} is empty")
    if not all("!" <= character <= "~" for character in token):
        raise _invalid(variable, f"the token file {path!r} does not hold one token of printable ASCII characters without spaces")
    return token


def addressed_endpoint(kind: ServiceKind, env: Mapping[str, str] | None = None, *, variables: tuple[str, str] | None = None) -> ServiceEndpoint | None:
    """The endpoint of the addressed *kind* service, checked by handshake; ``None`` when no address is set.

    *variables* names the URL and token-file variables of a service that is not an Events service
    (:mod:`specify_cli.services.custody`); by default they are the :data:`ADDRESS_ENV` pair of *kind*.
    """
    environment = os.environ if env is None else env
    url_variable, token_variable = variables or ADDRESS_ENV[kind.service]
    url = environment.get(url_variable)
    if not url:
        return None
    token_file = environment.get(token_variable)
    if not token_file:
        raise _invalid(token_variable, f"is required with {url_variable}")
    host, port = _host_port(url, url_variable)
    probe = ServiceEndpoint(
        host=host,
        port=port,
        token=_token(token_file, token_variable),
        instance_id="",
        pid=0,
        protocol_versions=kind.protocol_versions,
        started_at="",
        contract_name=kind.contract,
        contract_version="",
        storage_dir="",
    )
    try:
        handshake = ServiceClient(probe, kind).handshake()
        negotiate_protocol_version(handshake.protocol_versions, kind.protocol_versions)
    except (ServiceUnreachable, LaunchShapeError) as exc:
        raise AddressedServiceRefused(AddressedServiceRefused.UNREACHABLE, f"the {kind.service} at {url} cannot be used: {exc}") from None
    return ServiceEndpoint(
        host=host,
        port=port,
        token=probe.token,
        instance_id=handshake.instance_id,
        pid=0,
        protocol_versions=handshake.protocol_versions,
        started_at="",
        contract_name=kind.contract,
        contract_version="",
        storage_dir="",
    )
