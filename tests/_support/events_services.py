"""The real pinned Events services for tests that need a projection (T091).

:func:`events_services` starts the write and the read service Core pins (``pins/*.source.yaml``,
fetched and digest-verified by ``make sync-services`` or the CI action ``.github/actions/sync-services``)
over a temporary repository root, through Core's own launcher, and yields the two seams bound to them.
No test double folds rows or computes a projection: a test that needs state writes it through the
write service and reads it back through the read service.

It fails closed. A pinned build that was never fetched fails the test with ``SERVICE_BINARY_MISSING``
and the remedy ``make sync-services``; it never skips for that. It skips, with the refusal's code and
message as the reason, only where the host cannot run the pinned build at all
(``SERVICE_UNSUPPORTED_PLATFORM``: no native build for the host and no Java 25 for the jar).

The builders below make the generated request models of the write client for tests; they are test
data, not Core's row builders (those live with the writers, WP06 and WP15).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from ulid import ULID

from specify_cli.services.errors import ServiceRefusal, ServiceRefusalCode
from specify_cli.services.launch_protocol import ServiceEndpoint
from specify_cli.services.launcher import ServiceLauncher, read_endpoint_for, write_endpoint_for
from specify_cli.services.resolution import ResolvedBinary, resolve_binary
from specify_cli.status.read_client import EventsReadClient
from specify_cli.status.write_client import EventsWriteClient
from tests.pinned_service_assets import service_cache_root

__all__ = ["EventsServices", "events_services", "new_mission_id", "transition_batch", "transition_unit"]

#: Long enough for a whole test session; the fixture stops both services at its end.
_IDLE_TIMEOUT_S = 600
#: A first start of the native builds (or the JVM) on a cold CI runner.
_START_TIMEOUT_S = 60.0
#: Read once: a test may move ``XDG_CACHE_HOME`` while the next pair of services starts in the background.
_CACHE_ROOT = service_cache_root()
_DEFINITION = {"lifecycle_id": "software-dev", "definition_ref": "kitty-specs/demo/mission-type/", "revision": "sha256:5b1e2c4a"}
_ACTOR = {"role": "implementer", "profile": None, "tool": "claude", "model": None}


@dataclass(frozen=True)
class EventsServices:
    """The two running services of one temporary repository and the seams bound to them."""

    root: Path
    write_endpoint: ServiceEndpoint
    read_endpoint: ServiceEndpoint
    launcher: ServiceLauncher

    @property
    def storage_dir(self) -> Path:
        return Path(self.write_endpoint.storage_dir)

    def write_seam(self) -> EventsWriteClient:
        return EventsWriteClient(lambda: write_endpoint_for(self.root, launcher=self.launcher), activation=lambda: None)

    def read_seam(self) -> EventsReadClient:
        """A fresh read seam (one per CLI invocation in Core): it caches nothing from another test."""
        return EventsReadClient(lambda: read_endpoint_for(self.root, launcher=self.launcher))


def _resolve(service: str) -> ResolvedBinary:
    """The pinned build from the real service cache (the test HOME is per worker; the cache is not), never downloaded."""
    return resolve_binary(service, offline=True, cache_root=_CACHE_ROOT)


def _require_runnable() -> None:
    for service in ("write-service", "read-service"):
        try:
            _resolve(service)
        except ServiceRefusal as refusal:
            if refusal.code is ServiceRefusalCode.UNSUPPORTED_PLATFORM:
                pytest.skip(f"{refusal.code}: {refusal.message}")
            pytest.fail(f"{refusal.error_code}: {refusal.message} (pinned {service}; run `make sync-services`)", pytrace=False)


@pytest.fixture(scope="session")
def events_services(tmp_path_factory: pytest.TempPathFactory) -> Iterator[EventsServices]:
    """Both pinned services, started by Core's launcher over one temporary repository root."""
    _require_runnable()
    root = tmp_path_factory.mktemp("events-root")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    launcher = ServiceLauncher(resolve=_resolve, start_timeout=_START_TIMEOUT_S, idle_timeout=_IDLE_TIMEOUT_S)
    try:
        yield EventsServices(
            root=root.resolve(),
            write_endpoint=write_endpoint_for(root, launcher=launcher),
            read_endpoint=read_endpoint_for(root, launcher=launcher),
            launcher=launcher,
        )
    finally:
        launcher.stop("read-service", root)
        launcher.stop("write-service", root)


def new_mission_id() -> str:
    """A fresh Mission id: Core takes ids as given and mints none in the ledger, but a Mission's own id is Core's."""
    return str(ULID())


def _transition(mission_id: str, wp_id: str, from_lane: str | None, to_lane: str, at: str) -> dict[str, Any]:
    return {
        "kind": "transition",
        "mission_id": mission_id,
        "wp_id": wp_id,
        "from_lane": from_lane,
        "to_lane": to_lane,
        "at": at,
        "actor": dict(_ACTOR),
        "force": False,
        "reason": None,
        "reason_source": None,
        "execution_mode": "direct_repo",
        "definition": dict(_DEFINITION),
        "policy_metadata": {},
    }


def transition_unit(mission_id: str, wp_id: str, from_lane: str | None, to_lane: str, *, at: str = "2026-12-28T07:00:00+00:00") -> Any:
    """A generated ``TransitionUnitRequest`` (no annotation)."""
    import openkitty_events_mission_write_client as client

    return client.TransitionUnitRequest.from_dict({"transition": _transition(mission_id, wp_id, from_lane, to_lane, at)})


def transition_batch(mission_id: str, moves: list[tuple[str, str | None, str]], *, at: str = "2026-12-28T07:00:00+00:00") -> Any:
    """A generated ``TransitionBatch`` of one unit per ``(wp_id, from_lane, to_lane)``."""
    import openkitty_events_mission_write_client as client

    return client.TransitionBatch.from_dict({"units": [{"transition": _transition(mission_id, wp, src, dst, at)} for wp, src, dst in moves]})
