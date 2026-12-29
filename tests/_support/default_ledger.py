"""The default ledger every test runs with unless it asks for its own (WP15; S1b-α's watch-point).

* **In process**, the ledger seams are bound to a :class:`~tests._support.ledger_harness.PredeterminedLedger`
  (:func:`specify_cli.status.ledger_services.bound_seams`): every write is acknowledged, every read the
  test did not supply is ``MISSION_LEDGER_NOT_FOUND``. A Mission that is only setup needs nothing more.
* **In a CLI child process, and in a module- or session-scoped fixture**, which those seams do not reach, the
  production address variables point at one recording stub per worker (:mod:`tests._support.events_stub`): the
  correct command goes through the real client and is acknowledged, and nothing is folded (Operator ruling,
  28 Dec 2026). The real services are never launched by default.

Both sides share the one fact they keep, that a Mission has a ledger: one created in a child process has a ledger
in process, and the other way round. A Mission nobody created has none on either side, so a child that writes to
it is refused ``MISSION_LEDGER_NOT_FOUND`` by name.

A test that requests ``stubbed_events``, ``predetermined_ledger``, ``project_services``, ``events_services``
or ``worker_launcher`` gets no default: neither the bound seams nor the address variables (they are cleared
for its scope, so the real services or its own stub are what it reaches). So does a test marked
``own_events_ledger``.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests._support.events_stub import StubbedEvents

__all__ = ["events_address_variables", "default_events_ledger", "default_events_stub"]

_OWN_LEDGER_FIXTURES = frozenset({"stubbed_events", "predetermined_ledger", "project_services", "events_services", "worker_launcher"})
_OWN_LEDGER_MARKER = "own_events_ledger"
#: Suites below the application layer: binding the seams would import ``specify_cli`` for them.
_SUITES_WITHOUT_APPLICATION = ("kernel",)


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
    from tests._support.events_stub import running_stubs

    with running_stubs() as stubs, pytest.MonkeyPatch.context() as environment:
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
    from tests._support.ledger_harness import PredeterminedLedger

    ledger = PredeterminedLedger(shared=stubs.read)
    with ledger_services.bound_seams(ledger.write_seam, ledger.read_seam):
        yield
