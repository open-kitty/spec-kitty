"""Core's ledger seams are bound to the service launcher (#6195), checked against the real pinned services.

A writer and a reader that ask :mod:`specify_cli.status.ledger_services` for their seams reach the
repository's running services through the bound launcher, from any checkout of the repository.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from specify_cli.services.launcher import ServiceLauncher
from specify_cli.status import ledger_services
from tests._support.events_services import (  # noqa: F401 -- pytest fixture re-export (events_services)
    EventsServices,
    events_services,
    new_mission_id,
    transition_unit,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def bound(events_services: EventsServices) -> Iterator[EventsServices]:  # noqa: F811 -- the imported fixture, requested by name
    with ledger_services.bound_launcher(events_services.launcher):
        yield events_services


def _linked_checkout(root: Path, tmp_path: Path) -> Path:
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    if subprocess.run([*git, "rev-parse", "--verify", "-q", "HEAD"], capture_output=True).returncode != 0:
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "root"], check=True)
    linked = tmp_path / "linked"
    subprocess.run([*git, "worktree", "add", "-q", "--detach", str(linked)], check=True)
    return linked


def test_a_write_through_the_bound_seam_is_read_back_from_another_checkout(bound: EventsServices, tmp_path: Path) -> None:
    mission = new_mission_id()
    ids = ledger_services.write_seam(bound.root).record_transition_unit(mission, transition_unit(mission, "WP01", None, "planned"), idempotency_key=f"{mission}:1")

    from_linked = ledger_services.read_seam(_linked_checkout(bound.root, tmp_path))

    assert [row.event_id for row in from_linked.wp_history(mission).rows] == list(ids)
    assert from_linked.work_package(mission, "WP01").state == "planned"


def test_binding_is_scoped_and_restores_the_previous_launcher(bound: EventsServices) -> None:
    other = ServiceLauncher()
    with ledger_services.bound_launcher(other):
        assert ledger_services.ledger_launcher() is other
    assert ledger_services.ledger_launcher() is bound.launcher
