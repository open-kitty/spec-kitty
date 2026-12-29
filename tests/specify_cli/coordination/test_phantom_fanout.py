"""FR-008 / SC-002: the transactional doors announce a transition only after it is recorded and committed."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from specify_cli.coordination import status_transition as st
from tests._support.status_seed import seed_status_events
from specify_cli.coordination.transaction import BookkeepingTransaction
from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.status.models import Lane, StatusEvent, TransitionRequest, WPInnerStateDelta
from tests.specify_cli.coordination.test_status_transition import (
    COORD_BRANCH,
    MID8,
    MISSION_DIRNAME,
    MISSION_ID,
    MISSION_SLUG,
    _git,
    _request,
    _seed_planned_on_coord,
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
    """Record the relative order of durable commits and status fan-outs.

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


def _coord_events_path(repo_root: Path) -> Path:
    coord_worktree = CoordinationWorkspace.worktree_path(repo_root, MISSION_SLUG, MID8)
    return coord_worktree / "kitty-specs" / MISSION_DIRNAME / "status.events.jsonl"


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
        pytest.param(_emit_single, ["commit", "fan_out"], id="single"),
        pytest.param(_emit_batch, ["commit", "fan_out", "fan_out"], id="batch"),
    ],
)
def test_transactional_door_fans_out_only_after_commit(
    repo: Path,
    order: list[str],
    monkeypatch: pytest.MonkeyPatch,
    emit: Any,
    expected: list[str],
) -> None:
    """The transactional doors defer fan-out behind ``BookkeepingTransaction.commit``."""
    _seed_planned_on_coord(repo)
    real_commit = BookkeepingTransaction.commit

    def _recording_commit(self: BookkeepingTransaction, *args: Any, **kwargs: Any) -> Any:
        order.append("commit")
        return real_commit(self, *args, **kwargs)

    monkeypatch.setattr(BookkeepingTransaction, "commit", _recording_commit)

    emit(repo)

    assert order == expected


def _seed_in_progress_on_coord(repo_root: Path) -> None:
    """Seed WP01 to ``in_progress`` on the coordination branch (committed)."""
    seeds = []
    for index, (from_lane, to_lane) in enumerate(((Lane.GENESIS, Lane.PLANNED), (Lane.PLANNED, Lane.CLAIMED), (Lane.CLAIMED, Lane.IN_PROGRESS))):
        seeds.append(
            StatusEvent(
                event_id=f"01SEEDINPROGRESS00000000{index:02d}",
                mission_slug=MISSION_SLUG,
                mission_id=MISSION_ID,
                wp_id="WP01",
                from_lane=from_lane,
                to_lane=to_lane,
                at=f"2026-05-31T00:00:0{index}+00:00",
                actor="seed",
                force=False,
                reason="seed",
                execution_mode="worktree",
            )
        )
    worktree = repo_root / ".worktrees" / "seed-in-progress"
    _git(repo_root, "worktree", "add", "-q", str(worktree), COORD_BRANCH)
    coord_feature_dir = worktree / "kitty-specs" / MISSION_DIRNAME
    for seed in seeds:
        seed_status_events(coord_feature_dir, [seed])
    _git(worktree, "add", "kitty-specs")
    _git(worktree, "commit", "-q", "-m", "seed genesis->in_progress")
    _git(repo_root, "worktree", "remove", "-f", str(worktree))


@pytest.mark.parametrize("emit", [_emit_single, _emit_batch], ids=["single", "batch"])
@pytest.mark.parametrize("fallback", [False, True], ids=["transaction", "fallback"])
def test_coord_claim_reads_dependencies_from_primary(repo: Path, monkeypatch: pytest.MonkeyPatch, emit: Any, fallback: bool) -> None:
    """Coord status is current, but PRIMARY owns the WP's declared dependencies."""
    from specify_cli.status.emit import TransitionError

    _seed_planned_on_coord(repo)
    primary_tasks = repo / "kitty-specs" / MISSION_DIRNAME / "tasks"
    primary_tasks.mkdir()
    (primary_tasks / "WP01-test.md").write_text("---\nwork_package_id: WP01\ntitle: Test\ndependencies: [WP02]\n---\n", encoding="utf-8")
    if fallback:
        _force_fallback_path(monkeypatch)
    with pytest.raises(TransitionError, match="unsatisfied dependencies"):
        emit(repo)
    assert '"to_lane": "claimed"' not in _coord_events_path(repo).read_text(encoding="utf-8")
