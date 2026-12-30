"""The one ledger harness for tests that reach Core's ledger seams (design agreed with S1b-α, 28 Dec 2026).

Three routes, by what the test's guarantee is:

* :func:`project_services` -- the guarantee *is* the write or read through the Events services. The real
  pinned services run, started by Core's own launcher for the test's own project root: one service pair
  per root (each binary serves exactly one ``--root``), production addressing, no test-only key. One
  launcher per xdist worker starts them; the test's roots are stopped at its teardown, and every root
  the worker started is stopped by a session finalizer, after a failure too.
* :func:`predetermined_ledger` -- the Mission is only setup. The seams are replaced at
  :func:`specify_cli.status.ledger_services.bound_seams` by stand-ins that answer every write with a
  contract-conformant acknowledgement (the request is the generated client's model, so it was validated
  when built; minted ULIDs come back, one per row) and every read with a served shape the test supplies.
  The stand-in folds nothing and derives no read from the writes: a read the test did not supply is
  refused ``MISSION_LEDGER_NOT_FOUND``. A test that needs to read back what it wrote belongs with
  :func:`project_services`.

* :func:`real_services_by_address` -- a test that seeds a status (:mod:`tests._support.status_seed`): a real pair of its
  own over an empty root, reached by the production address variables, so its project need not be a repository.

:func:`service_processes` names the service processes still running for a root (the leak check).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psutil
import pytest
from ulid import ULID

from specify_cli.services.addressed import ADDRESS_ENV
from specify_cli.services.launch_protocol import API_PREFIX, ServiceEndpoint
from specify_cli.services.ledger_worktree import ensure_ledger_worktree
from specify_cli.services.launcher import ServiceLauncher
from specify_cli.status import ledger_services
from specify_cli.status.read_client import CoreReadCode, History, StatusReadRefused
from tests._support.events_services import _require_runnable, _resolve
from tests._support.events_stub import EventsStub

__all__ = [
    "AddressedServices",
    "PredeterminedLedger",
    "ProjectServices",
    "bound_predetermined_ledger",
    "bound_project_services",
    "real_services_by_address",
    "service_processes",
    "start_worker_launcher",
]

#: A service the worker started outlives an idle test by this much at most if a finalizer never ran. A spare pair
#: waits idle while a whole test runs, so this covers the longest per-test budget (``timeout(1200)``).
_IDLE_TIMEOUT_S = 1200
_START_TIMEOUT_S = 60.0
_SERVICES = ("read-service", "write-service")


class _TrackingLauncher(ServiceLauncher):
    """Core's launcher, remembering every root it started a service for, so the harness can stop them all."""

    def __init__(self) -> None:
        super().__init__(resolve=_resolve, start_timeout=_START_TIMEOUT_S, idle_timeout=_IDLE_TIMEOUT_S)
        self.roots: set[Path] = set()

    def ensure(self, service: str, repo_root: Path) -> ServiceEndpoint:
        self.roots.add(Path(repo_root).resolve())
        return super().ensure(service, repo_root)

    def stop_roots(self, roots: set[Path]) -> None:
        for root in roots:
            for service in _SERVICES:
                self.stop(service, root)
        self.roots -= roots


def service_processes(root: Path) -> list[psutil.Process]:
    """The running service processes serving *root* (matched on their ``--root`` argument)."""
    wanted = str(Path(root).resolve())
    found: list[psutil.Process] = []
    for process in psutil.process_iter(["cmdline"]):
        cmdline = process.info.get("cmdline") or []
        if "serve" in cmdline and "--root" in cmdline and wanted in cmdline:
            found.append(process)
    return found


def start_worker_launcher(request: pytest.FixtureRequest) -> _TrackingLauncher:
    """One launcher per xdist worker; its finalizer stops every root it started, whatever the outcome."""
    _require_runnable()
    launcher = _TrackingLauncher()
    request.addfinalizer(lambda: launcher.stop_roots(set(launcher.roots)))
    return launcher


def _stop_and_prove_stopped(launcher: _TrackingLauncher, roots: set[Path]) -> None:
    """Stop the services the test started, then fail the test's teardown if any of them is still running (the leak check)."""
    launcher.stop_roots(roots)
    survivors = {root: service_processes(root) for root in roots}
    leaked = {root: [p.pid for p in processes] for root, processes in survivors.items() if processes}
    assert not leaked, f"service processes outlived the test that started them: {leaked}"


class AddressedServices:
    """The real pinned services for one test after another, each pair over its own empty repository, reached by address.

    A test's Missions are addressed by ids that other tests reuse, so no two tests share a ledger. The next pair
    is started in the background while a test runs, so a test that needs one seldom waits for it.
    """

    def __init__(self, launcher: _TrackingLauncher, directory: Path) -> None:
        self._launcher = launcher
        self._directory = directory
        self._count = 0
        self._starter = ThreadPoolExecutor(max_workers=1)
        self._next = self._submit()

    def _submit(self) -> Future[tuple[Path, dict[str, str]]]:
        """Prepare a repository here and start its services in the background, where a git call would reach a running test's spy."""
        self._count += 1
        root = self._directory / f"ledger-{self._count}"
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        ensure_ledger_worktree(root, root.resolve() / ".git")
        return self._starter.submit(self._start, root)

    def _start(self, root: Path) -> tuple[Path, dict[str, str]]:
        environment: dict[str, str] = {}
        for service, (url_variable, token_variable) in ADDRESS_ENV.items():
            endpoint = self._launcher.ensure(service, root)
            token_file = self._directory / f"{root.name}-{service}.token"
            token_file.write_text(endpoint.token, encoding="utf-8")
            environment |= {url_variable: endpoint.base_url.removesuffix(API_PREFIX), token_variable: str(token_file)}
        return root, environment

    def take(self) -> tuple[Path, dict[str, str]]:
        """A pair nobody used, as ``(root, environment)``; :meth:`give_back` stops it.

        A test that patches ``subprocess`` reaches the start running behind it, so a start that failed is made again
        here, and a failure is the taking test's alone: the next test gets a start of its own.
        """
        if self._next.exception() is not None:
            self._next = self._submit()
        try:
            return self._next.result()
        finally:
            self._next = self._submit()

    def give_back(self, root: Path) -> None:
        _stop_and_prove_stopped(self._launcher, {root.resolve()})

    def close(self) -> None:
        self._starter.shutdown(wait=True)
        if self._next.exception() is None:
            _stop_and_prove_stopped(self._launcher, {self._next.result()[0].resolve()})


@contextmanager
def real_services_by_address(services: AddressedServices, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point the test, in process and in its CLI children, at a real pair of its own; stopped, and proven stopped, after."""
    root, environment = services.take()
    for variable, value in environment.items():
        monkeypatch.setenv(variable, value)
    stand_in, ledger_services._seams = ledger_services._seams, None
    try:
        yield
    finally:
        ledger_services._seams = stand_in
        services.give_back(root)


@dataclass(frozen=True)
class ProjectServices:
    """The bound launcher of one test; ``root`` is a fresh git repository the test may use as its project."""

    root: Path
    launcher: _TrackingLauncher


@contextmanager
def bound_project_services(worker_launcher: _TrackingLauncher, tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[ProjectServices]:
    """Bind the worker's launcher for this test; the roots the test started are stopped at teardown (a finalizer)."""
    root = tmp_path / "project"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    before = set(worker_launcher.roots)
    request.addfinalizer(lambda: _stop_and_prove_stopped(worker_launcher, set(worker_launcher.roots) - before))
    with ledger_services.bound_launcher(worker_launcher):
        yield ProjectServices(root=root.resolve(), launcher=worker_launcher)


# -- predetermined, contract-conformant responses for setup-only Missions --------------------------


@dataclass
class PredeterminedLedger:
    """What the stand-in seams were sent, and the served shapes the test supplies (keyed by accessor and ids).

    *shared* is the read stub a CLI child of the same test reaches: a Mission that has a ledger on one side has it on both.
    """

    writes: list[tuple[str, str, Any, str | None]] = field(default_factory=list)
    served: dict[tuple[str, ...], Any] = field(default_factory=dict)
    shared: EventsStub | None = None

    def serve(self, accessor: str, mission_id: str, value: Any, *, wp_id: str | None = None) -> None:
        """Supply what *accessor* (``mission_overview``, ``work_package``, ``wp_history``, ``mission_history``) answers."""
        self.served[(accessor, mission_id, *(() if wp_id is None else (wp_id,)))] = value

    def started(self, mission_id: str) -> None:
        """Say the Mission's ledger exists and holds no work packages, as it does once MissionCreated was recorded."""
        self.serve("mission_overview", mission_id, _overview_without_work_packages(mission_id))
        self.serve("wp_history", mission_id, History(rows=(), anomalies=()))
        if self.shared is not None and not self.shared.has_ledger(mission_id):
            self.shared.serve_ledger(mission_id)

    def write_seam(self, _repo_root: Path) -> _StandInWrite:
        return _StandInWrite(self)

    def read_seam(self, _repo_root: Path) -> _StandInRead:
        return _StandInRead(self)


def _overview_without_work_packages(mission_id: str) -> Any:
    from openkitty_events_mission_status_client import MissionOverview

    return MissionOverview.from_dict(
        {
            "missionId": mission_id,
            "mid8": mission_id[:8],
            "ledger": "read",
            "missionLedger": "read",
            "conflicts": [],
            "lastTransition": None,
            "missionLedgerUnparseableLines": None,
            "missionPosition": None,
            "missionPositionConflicts": [],
            "stateCounts": {},
            "streamCursor": "0" * 26,
            "transitionCount": 0,
            "unparseableLines": None,
            "workPackages": [],
            "wpTotal": 0,
        }
    )


def _ids(count: int) -> tuple[str, ...]:
    return tuple(str(ULID()) for _ in range(count))


class _StandInWrite:
    """Acknowledges each write as the contract does (one minted id per row); records the request, folds nothing.

    It keeps one fact, as the HTTP stub does: a Mission whose ``MissionCreated`` it acknowledged has a ledger.
    """

    def __init__(self, ledger: PredeterminedLedger) -> None:
        self._ledger = ledger

    def _ack(self, what: str, mission_id: str, request: Any, key: str | None, rows: int) -> tuple[str, ...]:
        self._ledger.writes.append((what, mission_id, request, key))
        return _ids(rows)

    def record_transition_unit(self, mission_id: str, unit: Any, *, idempotency_key: str) -> tuple[str, ...]:
        return self._ack("transition_unit", mission_id, unit, idempotency_key, 1 + (unit.annotation is not None))

    def record_transition_batch(self, mission_id: str, batch: Any, *, idempotency_key: str) -> tuple[tuple[str, ...], ...]:
        self._ledger.writes.append(("transition_batch", mission_id, batch, idempotency_key))
        return tuple(_ids(1 + (unit.annotation is not None)) for unit in batch.units)

    def record_annotation(self, mission_id: str, row: Any, *, idempotency_key: str) -> tuple[str, ...]:
        return self._ack("annotation", mission_id, row, idempotency_key, 1)

    def record_operational_fact(self, mission_id: str, row: Any, *, idempotency_key: str) -> tuple[str, ...]:
        return self._ack("operational_fact", mission_id, row, idempotency_key, 1)

    def record_mission_rows(self, mission_id: str, request: Any, *, idempotency_key: str) -> tuple[str, ...]:
        first = request.rows[0].actual_instance
        if first.event_type == "MissionCreated" and ("mission_overview", mission_id) not in self._ledger.served:
            self._ledger.started(mission_id)
        return self._ack("mission_rows", mission_id, request, idempotency_key, len(request.rows))


class _StandInRead:
    """Answers only what the test supplied; anything else is the service's answer for a Mission with no ledger."""

    def __init__(self, ledger: PredeterminedLedger) -> None:
        self._ledger = ledger

    def _served(self, accessor: str, mission_id: str, *ids: str) -> Any:
        try:
            return self._ledger.served[(accessor, mission_id, *ids)]
        except KeyError:
            raise StatusReadRefused(CoreReadCode.LEDGER_NOT_FOUND, f"no ledger for Mission {mission_id} (nothing predetermined for {accessor})") from None

    def mission_overview(self, mission_id: str) -> Any:
        shared = self._ledger.shared
        if ("mission_overview", mission_id) not in self._ledger.served and shared is not None and shared.has_ledger(mission_id):
            self._ledger.started(mission_id)
        return self._served("mission_overview", mission_id)

    def mission_ids(self) -> tuple[str, ...]:
        """Every Mission this test stated or supplied something for."""
        return tuple(dict.fromkeys(key[1] for key in self._ledger.served))

    def forget(self, mission_id: str) -> None:
        """Nothing is cached."""

    def work_package(self, mission_id: str, wp_id: str) -> Any:
        return self._served("work_package", mission_id, wp_id)

    def wp_history(self, mission_id: str, wp_id: str | None = None) -> History:
        served: History = self._served("wp_history", mission_id, *(() if wp_id is None else (wp_id,)))
        return served

    def mission_history(self, mission_id: str, event_types: Any = (), order: str = "asc", limit: int | None = None) -> History:
        served: History = self._served("mission_history", mission_id)
        return served


@contextmanager
def bound_predetermined_ledger() -> Iterator[PredeterminedLedger]:
    """Bind stand-in seams answering with predetermined, contract-conformant responses (setup-only Missions)."""
    ledger = PredeterminedLedger()
    with ledger_services.bound_seams(ledger.write_seam, ledger.read_seam):
        yield ledger
