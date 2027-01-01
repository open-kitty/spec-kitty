"""The default ledger every test runs with unless it asks for its own (WP15; S1b-α's watch-point).

* **In process**, the ledger seams are bound to a :class:`~tests._support.ledger_harness.PredeterminedLedger`
  (:func:`specify_cli.status.ledger_services.bound_seams`): every write is acknowledged, every read the
  test did not supply is ``MISSION_LEDGER_NOT_FOUND``. A Mission that is only setup needs nothing more.
* **In a CLI child process, and in a module- or session-scoped fixture**, which those seams do not reach, the
  production address variables point at one recording stub per worker (:mod:`tests._support.events_stub`): the
  correct command goes through the real client and is acknowledged, and nothing is folded (Operator ruling,
  28 Dec 2026). The real services are never launched by default.
* **The custody service** is never downloaded or started by default, in process or in a child: its address is
  set without a token file, which Core refuses before it contacts anything. A test that is about custody clears or
  sets ``CUSTODY_ADDRESS_ENV`` itself.

Both sides share the one fact they keep, that a Mission has a ledger: one created in a child process has a ledger
in process, and the other way round. A Mission nobody created has none on either side, so a child that writes to
it is refused ``MISSION_LEDGER_NOT_FOUND`` by name.

A test that requests ``stubbed_events``, ``predetermined_ledger``, ``project_services``, ``events_services``
or ``worker_launcher`` gets no default: neither the bound seams nor the address variables (they are cleared
for its scope, so the real services or its own stub are what it reaches). So does a test marked
``own_events_ledger``.

A test whose CLI children or whose own code read back what they wrote asks for the real services:
``@pytest.mark.usefixtures("real_events")`` for a pair of its own, or ``module_real_events`` as the first
parameter of a module-scoped fixture that builds a Mission, for one pair the whole module shares.

A test that seeds a status (:mod:`tests._support.status_seed`) reads it back, so its first seed replaces the
default with the real services for the rest of the test (:func:`use_real_services`).
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests._support.events_stub import StubbedEvents

__all__ = ["events_address_variables", "default_events_ledger", "default_events_stub", "use_empty_services", "use_real_services"]

_OWN_LEDGER_FIXTURES = frozenset({"stubbed_events", "predetermined_ledger", "project_services", "events_services", "worker_launcher"})
_REAL_FIXTURE = "real_events"
_MODULE_REAL_FIXTURE = "module_real_events"
_OWN_LEDGER_MARKER = "own_events_ledger"
#: Suites below the application layer: binding the seams would import ``specify_cli`` for them.
_SUITES_WITHOUT_APPLICATION = ("kernel",)


#: Replaces the running test's default ledger with the real services; ``None`` when the test has no default.
_switch: Callable[[], None] | None = None
#: Gives the running test another, empty pair of real services; ``None`` when the test has no default.
_renew: Callable[[], None] | None = None


def use_real_services() -> None:
    """Give the running test the real pinned services instead of the default ledger; does nothing when it has its own."""
    if _switch is not None:
        _switch()


def use_empty_services() -> None:
    """Give the running test a pair of real services that hold nothing, in place of the ones it wrote to."""
    assert _renew is not None, "a test with its own ledger cannot start it over"
    _renew()


@contextlib.contextmanager
def renewable_services(request: pytest.FixtureRequest, environment: pytest.MonkeyPatch) -> Iterator[None]:
    """Within this scope :func:`use_empty_services` addresses another pair; the scope's end restores the one before."""
    from tests._support.ledger_harness import real_services_by_address

    global _renew
    outer = _renew
    with contextlib.ExitStack() as bound:

        def renew() -> None:
            bound.enter_context(real_services_by_address(request.getfixturevalue("addressed_services"), environment))

        _renew = renew
        try:
            yield
        finally:
            _renew = outer


def events_address_variables() -> list[str]:
    """The environment variables that name where the Events services answer."""
    from specify_cli.services.addressed import ADDRESS_ENV

    return [variable for pair in ADDRESS_ENV.values() for variable in pair]


def _below_application(path: Path, tests_root: Path) -> bool:
    try:
        relative = Path(str(path)).resolve().relative_to(tests_root)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0] in _SUITES_WITHOUT_APPLICATION


def default_events_stub(items: Sequence[pytest.Item], token_dir: Path, tests_root: Path) -> Iterator[StubbedEvents | None]:
    """The body of the root conftest's session fixture: one stub pair per worker, addressed for the whole session."""
    if all(_below_application(item.path, tests_root) for item in items):
        yield None
        return
    from specify_cli.services.addressed import ADDRESS_ENV
    from specify_cli.services.custody import CUSTODY_ADDRESS_ENV
    from tests._support.events_stub import running_stubs

    with running_stubs() as stubs, pytest.MonkeyPatch.context() as environment:
        custody_url, custody_token_file = CUSTODY_ADDRESS_ENV
        environment.setenv(custody_url, "http://127.0.0.1:1")
        environment.delenv(custody_token_file, raising=False)
        for stub in (stubs.write, stubs.read):
            url_variable, token_variable = ADDRESS_ENV[stub.kind.service]
            token_file = token_dir / f"{stub.kind.service}.token"
            token_file.write_text(stub.token, encoding="utf-8")
            environment.setenv(url_variable, stub.url)
            environment.setenv(token_variable, str(token_file))
        yield stubs


def default_events_ledger(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, stubs: StubbedEvents | None, tests_root: Path) -> Iterator[None]:
    """The body of the root conftest's autouse fixture (see the module docstring)."""
    if stubs is None or _below_application(request.node.path, tests_root):
        yield
        return
    if _OWN_LEDGER_FIXTURES & set(request.fixturenames) or request.node.get_closest_marker(_OWN_LEDGER_MARKER):
        for variable in events_address_variables():
            monkeypatch.delenv(variable, raising=False)
        yield
        return
    from specify_cli.status import ledger_services
    from tests._support.ledger_harness import PredeterminedLedger, real_services_by_address

    if _MODULE_REAL_FIXTURE in request.fixturenames:
        # The module's own pair is already addressed, in process and for its CLI children.
        with renewable_services(request, monkeypatch):
            yield
        return
    global _switch, _renew
    ledger = PredeterminedLedger(shared=stubs.read)
    with contextlib.ExitStack() as bound:
        bound.enter_context(ledger_services.bound_seams(ledger.write_seam, ledger.read_seam))

        def switch() -> None:
            global _switch
            _switch = None
            bound.enter_context(real_services_by_address(request.getfixturevalue("addressed_services"), monkeypatch))

        _switch, _renew = switch, switch
        if _REAL_FIXTURE in request.fixturenames:
            switch()
        # The stub pair outlives the test: what this test supplies must not answer the next one, whatever the order.
        served = [dict(stub.served) for stub in (stubs.write, stubs.read)]
        refusals = [dict(stub.refusals) for stub in (stubs.write, stubs.read)]
        try:
            yield
        finally:
            _switch = _renew = None
            for stub, before, refused in zip((stubs.write, stubs.read), served, refusals, strict=True):
                stub.served, stub.refusals = before, refused
