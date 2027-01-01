"""The launch shapes of the services Core starts: what the launcher and its stdlib client read (T092).

Both Events services, the write service (``command-cli``, contract ``mission-write``) and the read
service (``mission-status-api``, contract ``mission-status``), share one launch contract:
spec-kitty-events ``contracts/service-launch`` (``openapi.yaml`` for ``/handshake``, ``/health`` and
``/shutdown``, ``schemas/EndpointFile.yaml`` and the prose ``LAUNCHER.md``), released in the
``contract-bundles`` asset Core pins. This module is Core's typed view of it:

* the routes, under the contract's server prefix ``/api/v1``;
* :class:`ServiceKind`, one per service: its state directory under the git common dir (siblings,
  ``spec-kitty-write-service`` and ``spec-kitty-read-service``), the ledger contract it serves,
  the protocol majors Core speaks with it (write major 2 since Events 13, read major 1) and
  whether ``/shutdown`` carries the write-protocol header;
* :class:`Handshake` and :class:`Health`, the answers of the two read-only routes;
* :func:`read_endpoint_file` and :class:`ServiceEndpoint`, the ``endpoint.json`` a service publishes
  in its state directory, with every key of ``EndpointFile`` (``contract`` and ``storage_dir`` included);
* :func:`repository_id`, the identity a service reports for the root it serves.

The undertaking custody service (``execution-service/``, contract ``undertaking-custody``) mirrors that
launch contract (``execution-service/contracts/undertaking-custody/LAUNCH.md``) with one difference the
launcher sees: the repository is its store, so it has no storage directory
(:attr:`ServiceKind.ledger` is false).

Core keeps this hand-written stdlib shape instead of the generated service-launch client
(Core-owner decision on the interface proposal's item 16, 26 Dec 2026). It is tested against the
pinned ``contracts/service-launch`` and against the real pinned services. The ledger routes are not
here: Core reaches them only through the generated clients, behind ``status/write_client.py`` and
``status/read_client.py``.

Standard library only, and nothing from ``specify_cli.status`` (the status package's seams import
this module, never the other way round).
"""

from __future__ import annotations

import enum
import errno
import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

from kernel.paths import is_windows
from specify_cli.core.errors import StructuredError

__all__ = [
    "API_PREFIX",
    "CUSTODY_SERVICE",
    "HANDSHAKE_PATH",
    "HEALTH_PATH",
    "READ_SERVICE",
    "SERVICE_KINDS",
    "SHUTDOWN_PATH",
    "STORAGE_DIRECTORY",
    "WRITE_PROTOCOL_HEADER",
    "WRITE_SERVICE",
    "EndpointFileError",
    "EndpointRefusalCode",
    "Handshake",
    "Health",
    "LaunchShapeError",
    "ServiceEndpoint",
    "ServiceKind",
    "endpoint_file_path",
    "kind_for",
    "negotiate_protocol_version",
    "read_endpoint_file",
    "repository_id",
]

#: The contract's server prefix (``servers: [{url: /api/v1}]``); every route is served under it (#6910).
API_PREFIX = "/api/v1"
HANDSHAKE_PATH = f"{API_PREFIX}/handshake"
HEALTH_PATH = f"{API_PREFIX}/health"
SHUTDOWN_PATH = f"{API_PREFIX}/shutdown"
WRITE_PROTOCOL_HEADER = "Spec-Kitty-Write-Protocol"

#: The storage directory both services serve, in the ledger worktree (LAUNCHER.md requires ``--storage-dir``
#: and leaves the place to Core: :mod:`specify_cli.services.ledger_worktree`).
STORAGE_DIRECTORY = "kitty-events"
ENDPOINT_FILE = "endpoint.json"
ENDPOINT_SCHEMA_VERSION = 1
ENDPOINT_HOST = "127.0.0.1"
ENDPOINT_MAX_BYTES = 64 * 1024
TOKEN_LENGTH = 43  # 32 random bytes, URL-safe base64 without padding
_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")
_PRIVATE_MODE_MASK = 0o077
HEALTH_STATUSES = frozenset({"ready", "draining"})


class LaunchShapeError(ValueError):
    """A launch-route answer does not have the shape ``contracts/service-launch`` defines."""


@dataclass(frozen=True)
class ServiceKind:
    """One service as the launcher knows it."""

    service: str
    state_directory: str
    contract: str
    protocol_versions: tuple[int, ...]
    #: ``POST /shutdown`` carries ``Spec-Kitty-Write-Protocol`` (the write service only).
    shutdown_carries_protocol: bool
    #: An Events service: it works on the shared ledger storage directory (``--storage-dir``), and its
    #: contract moves in lockstep with the release the pin names, so a running one must serve exactly that.
    #: False for the custody service: it has no storage, and any build that speaks the protocol major is used.
    ledger: bool = True


#: The write service speaks major 2 (Events 13, #436); a request with major 1 is refused.
WRITE_SERVICE = ServiceKind("write-service", "spec-kitty-write-service", "mission-write", (2,), shutdown_carries_protocol=True)
#: The read service speaks major 1 and takes no protocol header.
READ_SERVICE = ServiceKind("read-service", "spec-kitty-read-service", "mission-status", (1,), shutdown_carries_protocol=False)
#: The custody service speaks major 1 and takes no protocol header.
CUSTODY_SERVICE = ServiceKind("custody-service", "spec-kitty-custody-service", "undertaking-custody", (1,), shutdown_carries_protocol=False, ledger=False)
SERVICE_KINDS: Mapping[str, ServiceKind] = MappingProxyType({kind.service: kind for kind in (WRITE_SERVICE, READ_SERVICE, CUSTODY_SERVICE)})


def kind_for(service: str) -> ServiceKind:
    """The :class:`ServiceKind` of *service*; an unknown name is a ``ValueError`` (a programming error)."""
    try:
        return SERVICE_KINDS[service]
    except KeyError:
        raise ValueError(f"no service named {service!r}; known: {sorted(SERVICE_KINDS)}") from None


def _mapping(wire: Any) -> Mapping[str, Any]:
    if not isinstance(wire, Mapping):
        raise LaunchShapeError("the answer is not a JSON object")
    return wire


def _field(wire: Mapping[str, Any], name: str, kind: type) -> Any:
    value = _mapping(wire).get(name)
    if not isinstance(value, kind) or isinstance(value, bool) is not (kind is bool):
        raise LaunchShapeError(f"field {name!r} is missing or not of the contract's type")
    return value


def _versions(values: Sequence[Any], name: str) -> tuple[int, ...]:
    """A non-empty, strictly ascending list of positive protocol majors (``uniqueItems``; ascending is Core's own read)."""
    if not values or any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in values):
        raise LaunchShapeError(f"field {name!r} must be a non-empty list of positive integers")
    if any(earlier >= later for earlier, later in zip(values, values[1:], strict=False)):
        raise LaunchShapeError(f"field {name!r} must be strictly ascending")
    return tuple(values)


@dataclass(frozen=True)
class Handshake:
    """``GET /handshake``: which instance answers, for which root, and the protocol majors it speaks."""

    protocol_versions: tuple[int, ...]
    service_version: str
    instance_id: str
    repository_id: str

    @classmethod
    def from_wire(cls, wire: Mapping[str, Any]) -> Handshake:
        return cls(
            protocol_versions=_versions(_field(wire, "protocolVersions", list), "protocolVersions"),
            service_version=_field(wire, "serviceVersion", str),
            instance_id=_field(wire, "instanceId", str),
            repository_id=_field(wire, "repositoryId", str),
        )


@dataclass(frozen=True)
class Health:
    """``GET /health``: ``ready`` or ``draining``, for one instance."""

    status: str
    instance_id: str

    @classmethod
    def from_wire(cls, wire: Mapping[str, Any]) -> Health:
        status = _field(wire, "status", str)
        if status not in HEALTH_STATUSES:
            raise LaunchShapeError(f"unknown health status {status!r}")
        return cls(status=status, instance_id=_field(wire, "instanceId", str))


def negotiate_protocol_version(server_versions: Sequence[int], supported: Sequence[int]) -> int:
    """The highest protocol major both sides speak, or :class:`LaunchShapeError`."""
    common = set(server_versions) & set(supported)
    if not common:
        raise LaunchShapeError(f"no common protocol version: the service speaks {sorted(server_versions)}, the CLI {list(supported)}")
    return max(common)


def repository_id(root: Path) -> str:
    """The identity a service reports for the root it serves: SHA-256 of the root's real path, forward slashes, UTF-8 (#404)."""
    return hashlib.sha256(Path(root).resolve().as_posix().encode("utf-8")).hexdigest()  # noqa: TID251 -- protocol identity of a served root, not a charter hash


# -- endpoint file ------------------------------------------------------------


class EndpointRefusalCode(enum.StrEnum):
    """Why an endpoint file cannot be trusted; the caller then refuses (fail closed)."""

    MISSING = "SERVICE_ENDPOINT_MISSING"
    MALFORMED = "SERVICE_ENDPOINT_MALFORMED"
    EXPOSED = "SERVICE_ENDPOINT_EXPOSED"
    NOT_LOOPBACK = "SERVICE_ENDPOINT_NOT_LOOPBACK"


class EndpointFileError(StructuredError):
    """The endpoint file is missing, malformed, readable by others, or names a non-loopback host.

    The message never carries the token or a field value from the file.
    """

    def __init__(self, code: EndpointRefusalCode, message: str) -> None:
        super().__init__(message)
        self.error_code = code.value


@dataclass(frozen=True)
class ServiceEndpoint:
    """A running service as its ``endpoint.json`` names it (``EndpointFile``, every key)."""

    host: str
    port: int
    token: str = field(repr=False)
    instance_id: str
    pid: int
    protocol_versions: tuple[int, ...]
    started_at: str
    contract_name: str
    contract_version: str
    storage_dir: str

    @property
    def base_url(self) -> str:
        """The loopback URL of the contract's server prefix (plain HTTP on purpose: loopback only, the bearer token is the credential)."""
        return f"http://{self.host}:{self.port}{API_PREFIX}"


def endpoint_file_path(state_dir: Path) -> Path:
    """Where a service started on *state_dir* publishes its endpoint file."""
    return Path(state_dir) / ENDPOINT_FILE


def _refuse_exposed(file_stat: os.stat_result, directory_stat: os.stat_result) -> None:
    """Refuse a handle that is not a private regular file of this user in a private directory."""
    if not stat.S_ISREG(file_stat.st_mode):
        raise EndpointFileError(EndpointRefusalCode.EXPOSED, "the endpoint file is not a regular file")
    if is_windows():  # an owner-only ACL is the service's duty; Windows exposes no mode bits or uid to check
        return
    if file_stat.st_mode & _PRIVATE_MODE_MASK or directory_stat.st_mode & _PRIVATE_MODE_MASK:
        raise EndpointFileError(EndpointRefusalCode.EXPOSED, "the endpoint file or its directory is readable by other users")
    if file_stat.st_uid != os.getuid():
        raise EndpointFileError(EndpointRefusalCode.EXPOSED, "the endpoint file belongs to another user")


def _open_private(path: Path) -> int:
    """Open the endpoint file once, never following a final symbolic link, or refuse by name."""
    try:
        # Judged on lstat before any open: a FIFO or a device would block the open itself.
        if not stat.S_ISREG(path.lstat().st_mode):
            raise EndpointFileError(EndpointRefusalCode.EXPOSED, "the endpoint file is a symbolic link or not a regular file")
        # O_NONBLOCK: a FIFO swapped in after the lstat opens without blocking and is refused on fstat.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        return os.open(path, flags)
    except FileNotFoundError:
        raise EndpointFileError(EndpointRefusalCode.MISSING, "no endpoint file; the service is not running") from None
    except OSError as exc:
        # ELOOP is O_NOFOLLOW meeting a link swapped in after the lstat.
        code = EndpointRefusalCode.EXPOSED if exc.errno == errno.ELOOP else EndpointRefusalCode.MALFORMED
        raise EndpointFileError(code, f"the endpoint file cannot be opened ({exc.strerror or type(exc).__name__})") from None


_UNDECODABLE = object()


def _decode(raw: bytes) -> Any:
    """Parse the endpoint file, refusing outside the handler: a decode error carries the file text, token included."""
    try:
        document: Any = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        document = _UNDECODABLE
    if document is _UNDECODABLE:
        raise EndpointFileError(EndpointRefusalCode.MALFORMED, "the endpoint file is not JSON")
    return document


def _load(path: Path) -> dict[str, Any]:
    descriptor = _open_private(path)
    try:
        _refuse_exposed(os.fstat(descriptor), path.parent.lstat())
        with os.fdopen(descriptor, "rb") as handle:
            descriptor = -1
            raw = handle.read(ENDPOINT_MAX_BYTES + 1)
    except OSError as exc:
        raise EndpointFileError(EndpointRefusalCode.MALFORMED, f"the endpoint file cannot be read ({exc.strerror or type(exc).__name__})") from None
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if len(raw) > ENDPOINT_MAX_BYTES:
        raise EndpointFileError(EndpointRefusalCode.MALFORMED, "the endpoint file is too large")
    document = _decode(raw)
    if not isinstance(document, dict):
        raise EndpointFileError(EndpointRefusalCode.MALFORMED, "the endpoint file is not a JSON object")
    return document


def _malformed(name: str) -> EndpointFileError:
    return EndpointFileError(EndpointRefusalCode.MALFORMED, f"the endpoint file's {name!r} is missing or invalid")


def _int(document: Mapping[str, Any], name: str, low: int, high: int | None = None) -> int:
    value = document.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or value < low or (high is not None and value > high):
        raise _malformed(name)
    return value


def _text(document: Mapping[str, Any], name: str) -> str:
    value = document.get(name)
    if not isinstance(value, str) or not value:
        raise _malformed(name)
    return value


def _contract(document: Mapping[str, Any]) -> tuple[str, str]:
    contract = document.get("contract")
    if not isinstance(contract, dict) or set(contract) != {"name", "version"}:
        raise _malformed("contract")
    name, version = contract["name"], contract["version"]
    if not isinstance(name, str) or not isinstance(version, str) or not name or not version:
        raise _malformed("contract")
    return name, version


def _endpoint_from(document: Mapping[str, Any], *, stores: bool = True) -> ServiceEndpoint:
    if type(document.get("schema_version")) is not int or document["schema_version"] != ENDPOINT_SCHEMA_VERSION:
        raise _malformed("schema_version")
    host = document.get("host")
    if not isinstance(host, str):
        raise _malformed("host")
    if host != ENDPOINT_HOST:
        raise EndpointFileError(EndpointRefusalCode.NOT_LOOPBACK, f"the endpoint file must name {ENDPOINT_HOST}")
    token = document.get("token")
    if not isinstance(token, str) or not _TOKEN_RE.fullmatch(token):
        raise _malformed("token")
    versions = document.get("protocol_versions")
    try:
        protocol_versions = _versions(versions if isinstance(versions, list) else [], "protocol_versions")
    except LaunchShapeError:
        raise _malformed("protocol_versions") from None
    contract_name, contract_version = _contract(document)
    return ServiceEndpoint(
        host=host,
        port=_int(document, "port", 1, 65535),
        token=token,
        instance_id=_text(document, "instance_id"),
        pid=_int(document, "pid", 1),
        protocol_versions=protocol_versions,
        started_at=_text(document, "started_at"),
        contract_name=contract_name,
        contract_version=contract_version,
        storage_dir=_text(document, "storage_dir") if stores else "",
    )


def read_endpoint_file(path: Path, *, stores: bool = True) -> ServiceEndpoint:
    """Read an endpoint file, refusing anything that could send a request to the wrong process.

    Every refusal is an :class:`EndpointFileError` with a code; no OS error escapes and no
    refusal chains an exception that could hold the file text.

    ``stores=False`` reads the file of a service that has no storage directory (the custody service:
    the repository is its store, so its launch contract has no ``storage_dir`` key); the endpoint's
    ``storage_dir`` is then empty. Every other key is required as for the Events services.
    """
    return _endpoint_from(_load(Path(path)), stores=stores)
