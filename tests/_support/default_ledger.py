"""The default ledger every test runs with unless it asks for its own (WP15; S1b-α's watch-point).

* **In process**, the ledger seams are bound to a :class:`~tests._support.ledger_harness.PredeterminedLedger`
  (:func:`specify_cli.status.ledger_services.bound_seams`): every write is acknowledged, every read the
  test did not supply is ``MISSION_LEDGER_NOT_FOUND``. A Mission that is only setup needs nothing more.
* **In a CLI child process**, which those seams do not reach, the production address variables point at a
  dead loopback address with a real token file. A child that writes or reads a ledger therefore refuses
  ``EVENTS_SERVICE_ADDRESS_UNREACHABLE`` by name: it never launches the real services and never passes
  silently. A child-process test that needs the services uses ``stubbed_events``.

A test that requests ``stubbed_events``, ``predetermined_ledger``, ``project_services``, ``events_services``
or ``worker_launcher`` gets no default: neither the bound seams nor the address variables (they are cleared
for its scope, so the real services or the stub are what it reaches). So does a test marked
``own_events_ledger``.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

__all__ = ["DEAD_EVENTS_URL", "default_events_ledger"]

#: Port 9 (discard) on loopback: nothing answers there, so the handshake fails by name.
DEAD_EVENTS_URL = "http://127.0.0.1:9"

_OWN_LEDGER_FIXTURES = frozenset({"stubbed_events", "predetermined_ledger", "project_services", "events_services", "worker_launcher"})
_OWN_LEDGER_MARKER = "own_events_ledger"
#: Suites below the application layer: binding the seams would import ``specify_cli`` for them.
_SUITES_WITHOUT_APPLICATION = ("kernel",)


def _address_variables() -> list[str]:
    from specify_cli.services.addressed import ADDRESS_ENV

    return [variable for pair in ADDRESS_ENV.values() for variable in pair]


def _below_application(request: pytest.FixtureRequest, tests_root: Path) -> bool:
    try:
        relative = Path(str(request.node.path)).resolve().relative_to(tests_root)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0] in _SUITES_WITHOUT_APPLICATION


def default_events_ledger(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, token_dir: Path, tests_root: Path) -> Iterator[None]:
    """The body of the root conftest's autouse fixture (see the module docstring)."""
    if _below_application(request, tests_root):
        yield
        return
    if _OWN_LEDGER_FIXTURES & set(request.fixturenames) or request.node.get_closest_marker(_OWN_LEDGER_MARKER):
        for variable in _address_variables():
            monkeypatch.delenv(variable, raising=False)
        yield
        return
    from specify_cli.services.addressed import ADDRESS_ENV
    from specify_cli.status import ledger_services
    from tests._support.ledger_harness import PredeterminedLedger

    token_file = token_dir / "dead-events.token"
    if not token_file.exists():
        token_file.write_text("default-ledger-token\n", encoding="utf-8")
    for url_variable, token_variable in ADDRESS_ENV.values():
        monkeypatch.setenv(url_variable, DEAD_EVENTS_URL)
        monkeypatch.setenv(token_variable, str(token_file))
    ledger = PredeterminedLedger()
    with ledger_services.bound_seams(ledger.write_seam, ledger.read_seam):
        yield
