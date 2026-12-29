"""The EventBridge port behind the three work package transition doors (#6603).

ADR 2026-10-14-1 D-2 and open question 6: the transition goes through the
port. With no adapter bound, the write-service client records it. A bound
adapter receives every unit, and nothing else records it.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import specify_cli.status.emit as emit_module
from runtime.next.event_bridge import (
    WorkPackageTransition,
    bind_work_package_transition_port,
    bound_work_package_transition_port,
    _reset_work_package_transition_port,
)
from specify_cli.events.event_bridge import work_package_transition_port
from specify_cli.events.service_bridge import ServiceEventBridge
from specify_cli.coordination.transaction import BookkeepingTransaction
from specify_cli.status.emit import build_status_event, emit_status_transition, emit_status_transition_batch
from specify_cli.status.models import TransitionRequest
from specify_cli.status.store import read_events
from tests.status.conftest import seed_wp_to_planned

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_SLUG = "bridge-mission"
_REPO_ROOT = Path(__file__).resolve().parents[3]

TXN_MID8 = "01J6XW9K"
TXN_MISSION_ID = "01J6XW9K00000000000000000P"
TXN_SLUG = f"txn-mission-{TXN_MID8}"
TXN_COORD_BRANCH = f"kitty/mission-{TXN_SLUG}"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


class _RecordingPort:
    """Notes each unit, then records it with the write-service client."""

    def __init__(self) -> None:
        self.calls: list[WorkPackageTransition] = []

    def record_work_package_transition(self, transition: WorkPackageTransition) -> tuple[Any, ...]:
        self.calls.append(transition)
        return ServiceEventBridge().record_work_package_transition(transition)


@pytest.fixture(autouse=True)
def _unbound() -> Iterator[None]:
    _reset_work_package_transition_port()
    yield
    _reset_work_package_transition_port()


@pytest.fixture(autouse=True)
def _no_fan_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(emit_module, "_status_fan_out", lambda *args, **kwargs: None)
    monkeypatch.setattr(emit_module, "_resolved_binding_fan_out", lambda *args, **kwargs: None)


@pytest.fixture
def txn_repo(tmp_path: Path) -> Path:
    """A repository with a Mission on a coordination branch, whose WP01 is planned."""
    repo = tmp_path / "txn-repo"
    mission_dir = repo / "kitty-specs" / TXN_SLUG
    mission_dir.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    meta = {"mission_id": TXN_MISSION_ID, "mission_slug": TXN_SLUG, "target_branch": "main", "coordination_branch": TXN_COORD_BRANCH}
    (mission_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    _git(repo, "config", "commit.gpgsign", "false")
    seed_wp_to_planned(mission_dir, "WP01", slug=TXN_SLUG)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed mission")
    _git(repo, "branch", TXN_COORD_BRANCH)
    return repo


@pytest.fixture
def recorder() -> _RecordingPort:
    port = _RecordingPort()
    bind_work_package_transition_port(port)
    return port


@pytest.fixture
def feature_dir(tmp_path: Path) -> Path:
    fd = tmp_path / "kitty-specs" / _SLUG
    (fd / "tasks").mkdir(parents=True)
    (fd / "tasks" / "WP01-slug.md").write_text("---\nwork_package_id: WP01\ntitle: WP01\ndependencies: []\nsubtasks: []\n---\n\n# WP01\n", encoding="utf-8")
    seed_wp_to_planned(fd, "WP01", slug=_SLUG)
    return fd


def _request(feature_dir: Path, to_lane: str, **overrides: Any) -> TransitionRequest:
    fields: dict[str, Any] = {"feature_dir": feature_dir, "mission_slug": _SLUG, "wp_id": "WP01", "to_lane": to_lane, "actor": "agent-1"}
    fields.update(overrides)
    return TransitionRequest(**fields)


# ---------------------------------------------------------------------------
# The three doors
# ---------------------------------------------------------------------------


def test_flat_shell_goes_through_the_port(feature_dir: Path, recorder: _RecordingPort) -> None:
    event = emit_status_transition(_request(feature_dir, "claimed"))
    assert len(recorder.calls) == 1
    unit = recorder.calls[0]
    assert unit.write_location == feature_dir
    assert (unit.rows[0].wp_id, str(unit.rows[0].to_lane)) == ("WP01", "claimed")
    assert read_events(feature_dir)[-1].event_id == event.event_id


def test_batch_door_hands_one_unit_to_the_port(feature_dir: Path, recorder: _RecordingPort) -> None:
    events = emit_status_transition_batch(
        [_request(feature_dir, "claimed"), _request(feature_dir, "in_progress", workspace_context="worktree:/x")],
    )
    assert len(recorder.calls) == 1
    assert [str(row.to_lane) for row in recorder.calls[0].rows][: len(events)] == ["claimed", "in_progress"]
    assert [row.event_id for row in read_events(feature_dir)][-len(events) :] == [event.event_id for event in events], "the ledger's ids are returned"


def test_coordination_transaction_goes_through_the_port(txn_repo: Path, recorder: _RecordingPort) -> None:
    txn = BookkeepingTransaction.acquire(
        repo_root=txn_repo,
        mission_id=TXN_MISSION_ID,
        mission_slug=TXN_SLUG,
        mid8=TXN_MID8,
        destination_ref=TXN_COORD_BRANCH,
        operation="through-the-port",
    )
    with txn:
        txn.append_event(
            build_status_event(mission_slug=TXN_SLUG, mission_id=TXN_MISSION_ID, wp_id="WP01", from_lane="planned", to_lane="claimed", actor="implementer-ivan")
        )
        txn.commit("status: through the port")
    assert len(recorder.calls) == 1
    unit = recorder.calls[0]
    assert unit.write_location.name == TXN_SLUG


def test_unbound_flat_shell_records_with_the_write_service(feature_dir: Path) -> None:
    assert bound_work_package_transition_port() is None
    event = emit_status_transition(_request(feature_dir, "claimed"))
    assert read_events(feature_dir)[-1].event_id == event.event_id


def test_a_transition_needs_a_row(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least one row"):
        WorkPackageTransition(write_location=tmp_path, rows=())


# ---------------------------------------------------------------------------
# Binding
# ---------------------------------------------------------------------------


def test_binding_rejects_a_different_adapter() -> None:
    bind_work_package_transition_port(_RecordingPort())
    bind_work_package_transition_port(_RecordingPort())  # same class: rebinds
    with pytest.raises(RuntimeError, match="already bound"):
        bind_work_package_transition_port(ServiceEventBridge())


def test_bound_port_is_returned(recorder: _RecordingPort) -> None:
    assert work_package_transition_port() is recorder


def test_the_port_leaf_imports_cleanly_into_the_status_shell() -> None:
    """Review finding 1: importing the port must not pull ``_internal_runtime`` (a cycle back into ``status.emit``)."""
    code = "import sys; import specify_cli.status.emit; import runtime.next.event_bridge; print('_internal_runtime.engine' in ' '.join(sys.modules))"
    result = subprocess.run([sys.executable, "-c", code], cwd=_REPO_ROOT, env={"PYTHONPATH": str(_REPO_ROOT / "src")}, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"
