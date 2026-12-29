"""FR-008 / SC-002: the transactional doors announce a transition only after it is recorded."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from specify_cli.coordination import status_transition as st
from specify_cli.coordination.transaction import BookkeepingTransaction
from specify_cli.status.store import read_events
from specify_cli.status.models import Lane, TransitionRequest, WPInnerStateDelta
from tests.specify_cli.coordination.test_status_transition import (
    COORD_BRANCH,
    MID8,
    MISSION_DIRNAME,
    MISSION_ID,
    MISSION_SLUG,
    _git,
    _request,
    _seed_planned,
)
from tests._support.mission_definition import ensure_recorded_lifecycle

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

_FAN_OUT_BOUNDARIES = (
    "specify_cli.status.adapters.fire_status_fanout",
    "specify_cli.status.fire_status_fanout",
    "specify_cli.status.emit.fire_status_fanout",
)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """The sibling module's coord-topology mission repo (same meta, same coord branch)."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    _git(repo_root, "init", "-q", "-b", "main")
    _git(repo_root, "config", "user.email", "t@example.invalid")
    _git(repo_root, "config", "user.name", "Test")
    _git(repo_root, "config", "commit.gpgsign", "false")
    feature_dir = repo_root / "kitty-specs" / MISSION_DIRNAME
    feature_dir.mkdir(parents=True)
    meta = {"mission_slug": MISSION_SLUG, "mission_id": MISSION_ID, "mid8": MID8, "coordination_branch": COORD_BRANCH}
    (feature_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    ensure_recorded_lifecycle(feature_dir)
    _git(repo_root, "add", "kitty-specs")
    _git(repo_root, "commit", "-q", "-m", "seed mission")
    _git(repo_root, "branch", COORD_BRANCH)
    return repo_root


@pytest.fixture
def order(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Record the relative order of recorded moves and status fan-outs.

    Patches the same three ``fire_status_fanout`` boundaries as
    ``tests.conftest_fanout_sink.mock_fanout_sink`` so every fan-out path (flat
    shell and deferred outbound) lands in one ordered log.
    """
    recorded: list[str] = []

    def _fan_out(*_args: Any, **_kwargs: Any) -> None:
        recorded.append("fan_out")

    for boundary in _FAN_OUT_BOUNDARIES:
        monkeypatch.setattr(boundary, _fan_out)
    yield recorded


def _force_fallback_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take the ``_transaction_topology_available`` False arm (FR-004 row 7)."""
    monkeypatch.setattr(st, "_transaction_topology_available", lambda *_args, **_kwargs: False)


def _batch(repo_root: Path) -> list[TransitionRequest]:
    claim = _request(repo_root)
    start = _request(repo_root)
    start.to_lane = "in_progress"
    # The forced fallback arm reaches the plain batch door, which fails closed
    # on an omitted workspace context for claimed -> in_progress (#946);
    # production callers (work_package_lifecycle) always supply one.
    start.workspace_context = "worktree:/nonexistent/wp01"
    start.annotation_delta = WPInnerStateDelta(note="batch binding")
    return [claim, start]


def _emit_single(repo_root: Path) -> None:
    st.emit_status_transition_transactional(_request(repo_root))


def _emit_batch(repo_root: Path) -> None:
    st.emit_status_transition_batch_transactional(_batch(repo_root))


# ---------------------------------------------------------------------------
# Ordering equivalence: fan-out follows the durable write on every coord arm.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("emit", "expected"),
    [
        pytest.param(_emit_single, ["record", "fan_out"], id="single"),
        pytest.param(_emit_batch, ["record", "fan_out", "fan_out"], id="batch"),
    ],
)
def test_transactional_door_fans_out_only_after_the_move_is_recorded(
    repo: Path,
    order: list[str],
    monkeypatch: pytest.MonkeyPatch,
    emit: Any,
    expected: list[str],
) -> None:
    """The transactional doors defer fan-out behind the write service's answer."""
    _seed_planned(repo)
    real_append = BookkeepingTransaction.append_events

    def _recording_append(self: BookkeepingTransaction, *args: Any, **kwargs: Any) -> Any:
        recorded = real_append(self, *args, **kwargs)
        order.append("record")
        return recorded

    monkeypatch.setattr(BookkeepingTransaction, "append_events", _recording_append)

    emit(repo)

    assert order == expected


@pytest.mark.parametrize("emit", [_emit_single, _emit_batch], ids=["single", "batch"])
@pytest.mark.parametrize("fallback", [False, True], ids=["transaction", "fallback"])
def test_coord_claim_reads_dependencies_from_primary(repo: Path, monkeypatch: pytest.MonkeyPatch, emit: Any, fallback: bool) -> None:
    """Coord status is current, but PRIMARY owns the WP's declared dependencies."""
    from specify_cli.status.emit import TransitionError

    _seed_planned(repo)
    primary_tasks = repo / "kitty-specs" / MISSION_DIRNAME / "tasks"
    primary_tasks.mkdir()
    (primary_tasks / "WP01-test.md").write_text("---\nwork_package_id: WP01\ntitle: Test\ndependencies: [WP02]\n---\n", encoding="utf-8")
    if fallback:
        _force_fallback_path(monkeypatch)
    with pytest.raises(TransitionError, match="unsatisfied dependencies"):
        emit(repo)
    assert [event.to_lane for event in read_events(repo / "kitty-specs" / MISSION_DIRNAME)] == [Lane.PLANNED]
