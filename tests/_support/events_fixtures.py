"""The Events fixtures every test may request, as a root plugin.

Each one imports its harness when it runs, not when the plugin loads: a kernel test run must not import the
application (``tests/_support/test_on_import.py``).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests._support.events_stub import StubbedEvents
    from tests._support.ledger_harness import AddressedServices, PredeterminedLedger, ProjectServices, _TrackingLauncher


@pytest.fixture
def stubbed_events(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[StubbedEvents]:
    """A recording write and read stub of this test alone, reached through the production address."""
    from tests._support.events_stub import addressed_stubs

    with addressed_stubs(tmp_path, monkeypatch) as stubs:
        yield stubs


@pytest.fixture
def predetermined_ledger() -> Iterator[PredeterminedLedger]:
    """Stand-in seams that answer in process with what the test supplies."""
    from tests._support.ledger_harness import bound_predetermined_ledger

    with bound_predetermined_ledger() as ledger:
        yield ledger


@pytest.fixture(scope="session")
def worker_launcher(request: pytest.FixtureRequest) -> _TrackingLauncher:
    """One launcher of the real pinned services per xdist worker."""
    from tests._support.ledger_harness import start_worker_launcher

    return start_worker_launcher(request)


@pytest.fixture(scope="session")
def addressed_services(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[AddressedServices]:
    """Real services for one test after another, each pair its own ledger, reached by address."""
    from tests._support.ledger_harness import AddressedServices, start_worker_launcher

    services = AddressedServices(start_worker_launcher(request), tmp_path_factory.mktemp("addressed-events"))
    yield services
    services.close()


@pytest.fixture
def project_services(worker_launcher: _TrackingLauncher, tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[ProjectServices]:
    """The real pinned services, bound for this test's own project."""
    from tests._support.ledger_harness import bound_project_services

    with bound_project_services(worker_launcher, tmp_path, request) as services:
        yield services


@pytest.fixture
def real_events() -> None:
    """Give the test real services of its own from the start (the default ledger reads this name)."""


@pytest.fixture(scope="module")
def module_real_events(request: pytest.FixtureRequest, addressed_services: AddressedServices) -> Iterator[None]:
    """One pair of real services a module shares, for a module-scoped fixture that builds a Mission."""
    from tests._support.default_ledger import renewable_services
    from tests._support.ledger_harness import real_services_by_address

    with (
        pytest.MonkeyPatch.context() as environment,
        real_services_by_address(addressed_services, environment),
        renewable_services(request, environment),
    ):
        yield
