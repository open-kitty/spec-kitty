"""The composition root of Core's ledger seams: the write and read seams bound to the service launcher (#6195).

Every Core writer and reader of a Mission's ledger asks here for its seam; nothing else constructs an
:class:`~specify_cli.status.write_client.EventsWriteClient` or
:class:`~specify_cli.status.read_client.EventsReadClient` for production use. The seams reach the
services through :class:`~specify_cli.services.launcher.ServiceLauncher`, which starts or reuses the
repository's instance and returns only an endpoint that passed its ready and identity checks; the
launcher resolves the repository's main working tree itself, so any checkout of the repository may
be passed.

One launcher serves the process (a CLI invocation). :func:`bound_launcher` replaces it for a scope:
tests bind the launcher of the real pinned services they started. :func:`bound_seams` replaces the
seams themselves for a scope: a test whose Mission is only setup binds seams that answer with
predetermined, contract-conformant responses. A service an operator addresses
(``SPEC_KITTY_EVENTS_WRITE_URL`` / ``SPEC_KITTY_EVENTS_READ_URL``, :mod:`specify_cli.services.addressed`)
is used instead of launching one; Core then never launches that service. No other route exists. There is
no fallback: an address that cannot be used, or services that cannot be started, are refused by name.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable, Iterator
from pathlib import Path

from specify_cli.core.governance_provider import POINTER_PATH, NotEstablished, provider_state
from specify_cli.core.paths import WorkspaceRootNotFound, resolve_canonical_root
from specify_cli.services.addressed import addressed_endpoint
from specify_cli.services.launch_protocol import READ_SERVICE, WRITE_SERVICE, ServiceEndpoint
from specify_cli.services.ledger_custody import note_recorded
from specify_cli.services.launcher import ServiceLauncher, read_endpoint_for, write_endpoint_for
from specify_cli.status.read_client import EventsReadClient
from specify_cli.status.write_client import CoreWriteCode, EventsWriteClient, StatusWriteRefused

__all__ = ["bound_launcher", "bound_seams", "ledger_launcher", "project_activation", "read_seam", "write_seam"]

#: The form the write contract accepts for an ``Activation-Id`` (its ``ActivationIdText``).
_ACTIVATION_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")

_launcher: ServiceLauncher | None = None
_seams: tuple[Callable[[Path], EventsWriteClient], Callable[[Path], EventsReadClient]] | None = None


def ledger_launcher() -> ServiceLauncher:
    """The process's launcher: the bound one, else one created on first use."""
    global _launcher
    if _launcher is None:
        _launcher = ServiceLauncher()
    return _launcher


@contextlib.contextmanager
def bound_launcher(launcher: ServiceLauncher) -> Iterator[ServiceLauncher]:
    """Bind *launcher* as the process's launcher for the scope, restoring the previous one after."""
    global _launcher
    previous = _launcher
    _launcher = launcher
    try:
        yield launcher
    finally:
        _launcher = previous


@contextlib.contextmanager
def bound_seams(write: Callable[[Path], EventsWriteClient], read: Callable[[Path], EventsReadClient]) -> Iterator[None]:
    """Make *write* and *read* the seam factories for the scope (by repository root), restoring the previous ones after."""
    global _seams
    previous = _seams
    _seams = (write, read)
    try:
        yield
    finally:
        _seams = previous


def write_seam(repo_root: Path) -> EventsWriteClient:
    """The write seam for the repository of *repo_root*; the endpoint is resolved (and the service started) on use."""
    if _seams is not None:
        return _seams[0](repo_root)
    return EventsWriteClient(
        lambda: _write_endpoint(repo_root),
        activation=lambda: project_activation(repo_root),
        recorded=lambda endpoint: note_recorded(repo_root, endpoint.storage_dir),
    )


def project_activation(location: Path) -> str | None:
    """The Charter activation id of the project holding *location*; ``None`` when the project has no Charter pointer.

    *location* may be any directory of any checkout. The pointer is read in the repository's main working
    tree, where the ledgers are, so a worktree whose branch lacks the file changes nothing.

    Raises:
        StatusWriteRefused: ``CHARTER_POINTER_UNREADABLE`` when the pointer exists but names no usable activation.
    """
    try:
        root = resolve_canonical_root(location)
    except WorkspaceRootNotFound:
        root = location
    state = provider_state(root)
    if isinstance(state, NotEstablished):
        return None
    activation_id: str | None = state.pointer.activation_id if state.pointer is not None else None
    if activation_id is None:
        fault = state.fault or f"{POINTER_PATH.as_posix()} cannot be read"
    elif not _ACTIVATION_ID.fullmatch(activation_id):
        fault = f"{POINTER_PATH.as_posix()} names the activation {activation_id!r}, which a ledger row cannot carry (1 to 128 of A-Z a-z 0-9 . _ : -)"
    else:
        return activation_id
    raise StatusWriteRefused(
        CoreWriteCode.POINTER_UNREADABLE,
        f"{fault}. No ledger row was written: each names the project by its Charter activation, which cannot be added later. "
        "Fix the file and run the command again; delete it only to disconnect the project from Charter",
    )


def read_seam(repo_root: Path) -> EventsReadClient:
    """A read seam for the repository of *repo_root*: one per invocation, so its overview cache never outlives a write."""
    if _seams is not None:
        return _seams[1](repo_root)
    return EventsReadClient(lambda: _read_endpoint(repo_root))


def _write_endpoint(repo_root: Path) -> ServiceEndpoint:
    return addressed_endpoint(WRITE_SERVICE) or write_endpoint_for(repo_root, launcher=ledger_launcher())


def _read_endpoint(repo_root: Path) -> ServiceEndpoint:
    return addressed_endpoint(READ_SERVICE) or read_endpoint_for(repo_root, launcher=ledger_launcher())
