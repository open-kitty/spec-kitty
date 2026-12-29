"""Status moves across coordination-surface states, through the real CLI (C-005, ADR 2026-07-17-1).

A move is recorded in the Mission's ledger whatever state the coordination surface is in. The
command still opens that surface, which its committed records (review cycles, notes) use, and
still refuses when it cannot. No status log appears on either surface.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from typing import Literal

import pytest
import ulid as _ulid_mod
from typer.testing import CliRunner

from kernel.clock import now_utc_iso
from mission_runtime import MissionTopology
from specify_cli.cli.commands.agent.tasks import app
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.persistence import write_lanes_json
from specify_cli.status.models import Lane, StatusEvent
from specify_cli.status.reducer import materialize_snapshot
from specify_cli.status.store import read_events
from tests._factories.coord_mission import (
    CoordMission,
    make_prefix_coord_mission,
)
from tests._support.status_seed import seed_status_event

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.usefixtures("real_events")]

runner = CliRunner()

_STATUS_LOG = "status.events.jsonl"
_COORD_TOPOLOGIES = (MissionTopology.COORD, MissionTopology.LANES_WITH_COORD)


def _git_in(checkout: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(checkout), *args], check=True, capture_output=True, text=True)


def _repo_root_coord_dir_porcelain(coord: CoordMission) -> str:
    relpath = f"kitty-specs/{coord.mission_dir_name}"
    return subprocess.run(
        ["git", "-C", str(coord.repo_root), "status", "--porcelain", "--", relpath],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _write_wp01_task_file(coord: CoordMission) -> None:
    """Register WP01 as ``finalize-tasks`` would: a task file and lanes.json on the target, its ``planned`` move in the ledger."""
    tasks_dir = coord.root_mission_dir / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    (tasks_dir / "WP01-fixture.md").write_text(
        "---\nwork_package_id: WP01\ntitle: Fixture WP01\nexecution_mode: code_change\nagent: testbot\nsubtasks: []\n---\n\n# WP01\n\n## Activity Log\n",
        encoding="utf-8",
    )
    write_lanes_json(
        coord.root_mission_dir,
        LanesManifest(
            version=1,
            mission_slug=coord.mission_dir_name,
            mission_id=None,
            mission_branch=f"kitty/mission-{coord.mission_dir_name}",
            target_branch=coord.target_branch,
            lanes=[
                ExecutionLane(
                    lane_id="lane-a",
                    wp_ids=("WP01",),
                    write_scope=("src/wp01/**",),
                    predicted_surfaces=(),
                    depends_on_lanes=(),
                    parallel_group=0,
                )
            ],
            computed_at="2026-01-01T00:00:00+00:00",
            computed_from="dependency_graph+ownership",
            planning_commit_sha="a" * 40,
        ),
    )
    seed_status_event(
        coord.root_mission_dir,
        StatusEvent(
            event_id=str(_ulid_mod.ULID()),
            mission_slug=coord.mission_dir_name,
            wp_id="WP01",
            from_lane=Lane.GENESIS,
            to_lane=Lane.PLANNED,
            at=now_utc_iso(),
            actor="fixture",
            force=False,
            execution_mode="worktree",
        ),
    )
    subprocess.run(
        ["git", "-C", str(coord.repo_root), "add", "kitty-specs"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(coord.repo_root), "commit", "-q", "-m", "add WP01"],
        check=True,
        capture_output=True,
    )


def _move_task(coord: CoordMission, to_lane: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int, str, dict[str, object] | None]:
    """Drive the real move-task CLI entry point -- never ``--force`` (B2: the
    common pre-fix/post-fix shapes do not need it once WP01 has a genuine
    ``planned`` row on the read authority surface)."""
    monkeypatch.chdir(coord.repo_root)
    result = runner.invoke(
        app,
        [
            "move-task",
            "WP01",
            "--to",
            to_lane,
            "--mission",
            coord.mission_dir_name,
            "--agent",
            "testbot",
            "--json",
        ],
        catch_exceptions=False,
    )
    stdout = result.stdout or ""
    payload: dict[str, object] | None = None
    if stdout.strip().startswith("{"):
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = None
    return result.exit_code, stdout, payload


def _recorded_ids(coord: CoordMission) -> list[str]:
    return [str(event.event_id) for event in read_events(coord.root_mission_dir)]


def _assert_no_status_log(coord: CoordMission) -> None:
    assert not list(coord.repo_root.rglob(_STATUS_LOG))


# ---------------------------------------------------------------------------
# A coordination worktree that is absent, or present without the Mission directory: the
# move is recorded and the surface is opened, never the repository root checkout (US2.3-2.5).
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("worktree", ["absent", "empty"])
@pytest.mark.parametrize("topology", _COORD_TOPOLOGIES)
def test_move_task_opens_the_coordination_surface_and_records_once(
    tmp_path: Path, topology: MissionTopology, worktree: Literal["absent", "empty"], monkeypatch: pytest.MonkeyPatch
) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree=worktree)
    _write_wp01_task_file(coord)
    before = _recorded_ids(coord)
    assert coord.coord_worktree_path.exists() is (worktree == "empty")
    root_status_before = _repo_root_coord_dir_porcelain(coord)

    exit_code, stdout, payload = _move_task(coord, "claimed", monkeypatch)

    assert exit_code == 0, stdout
    assert payload is not None
    assert coord.coord_mission_dir.is_dir()
    assert _recorded_ids(coord) == [*before, payload["event_id"]]
    _assert_no_status_log(coord)
    assert _repo_root_coord_dir_porcelain(coord) == root_status_before


def test_move_task_restores_a_mission_dir_missing_from_the_coordination_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The coordination branch carries the Mission's records, but its worktree lost the directory."""
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="empty")
    _write_wp01_task_file(coord)
    coord.coord_mission_dir.mkdir(parents=True)
    (coord.coord_mission_dir / "issue-matrix.md").write_text("# Issue matrix\n", encoding="utf-8")
    _git_in(coord.coord_worktree_path, "add", "kitty-specs")
    _git_in(coord.coord_worktree_path, "commit", "-q", "-m", "coordination record")
    shutil.rmtree(coord.coord_mission_dir)
    root_status_before = _repo_root_coord_dir_porcelain(coord)

    exit_code, stdout, payload = _move_task(coord, "claimed", monkeypatch)

    assert exit_code == 0, stdout
    assert payload is not None
    assert payload["event_id"] in _recorded_ids(coord)
    assert (coord.coord_mission_dir / "issue-matrix.md").is_file(), "the committed record must be restored"
    assert _repo_root_coord_dir_porcelain(coord) == root_status_before


# ---------------------------------------------------------------------------
# Remote-only branch: refused before anything is written (#4970 parity).
# ---------------------------------------------------------------------------


def test_move_task_remote_only_branch_refuses_before_any_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, remote_only=True)
    _write_wp01_task_file(coord)
    root_status_before = _repo_root_coord_dir_porcelain(coord)

    exit_code, stdout, _payload = _move_task(coord, "claimed", monkeypatch)

    assert exit_code != 0
    assert "is unmaterialized" in stdout
    assert _repo_root_coord_dir_porcelain(coord) == root_status_before
    assert not coord.coord_worktree_path.exists()


# ---------------------------------------------------------------------------
# DELETED branch: refused loudly with a recovery hint (US2.8).
# ---------------------------------------------------------------------------


def test_move_task_deleted_branch_refuses_with_recovery_hint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, branch_deleted=True)
    _write_wp01_task_file(coord)
    root_status_before = _repo_root_coord_dir_porcelain(coord)

    exit_code, stdout, _payload = _move_task(coord, "claimed", monkeypatch)

    assert exit_code != 0
    assert "declared in meta.json but deleted from git" in stdout
    assert _repo_root_coord_dir_porcelain(coord) == root_status_before


# ---------------------------------------------------------------------------
# mark-status (T043/T045)
# ---------------------------------------------------------------------------


def _write_wp01_task_file_with_subtask(coord: CoordMission) -> None:
    """Like :func:`_write_wp01_task_file`, but WP01 carries one subtask
    (``T001``) for ``mark-status`` to resolve and transition."""
    tasks_dir = coord.root_mission_dir / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    (tasks_dir / "WP01-fixture.md").write_text(
        "---\nwork_package_id: WP01\ntitle: Fixture WP01\nexecution_mode: code_change\nagent: testbot\nsubtasks:\n  - T001\n---\n\n# WP01\n\n## Activity Log\n",
        encoding="utf-8",
    )
    (coord.root_mission_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(coord.repo_root), "add", "kitty-specs"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(coord.repo_root), "commit", "-q", "-m", "add WP01 task file with T001"], check=True, capture_output=True)


def _mark_status(coord: CoordMission, task_id: str, status: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int, str, dict[str, object] | None]:
    """Drive the real ``mark-status`` CLI entry point."""
    monkeypatch.chdir(coord.repo_root)
    result = runner.invoke(
        app,
        ["mark-status", task_id, "--status", status, "--mission", coord.mission_dir_name, "--json"],
        catch_exceptions=False,
    )
    stdout = result.stdout or ""
    payload: dict[str, object] | None = None
    if stdout.strip().startswith("{"):
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = None
    return result.exit_code, stdout, payload


@pytest.mark.parametrize("topology", _COORD_TOPOLOGIES)
def test_mark_status_records_the_subtask_and_leaves_the_root_checkout_alone(tmp_path: Path, topology: MissionTopology, monkeypatch: pytest.MonkeyPatch) -> None:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="empty")
    _write_wp01_task_file_with_subtask(coord)
    root_status_before = _repo_root_coord_dir_porcelain(coord)

    exit_code, stdout, payload = _mark_status(coord, "T001", "done", monkeypatch)

    assert exit_code == 0, stdout
    assert payload is not None
    assert materialize_snapshot(coord.root_mission_dir).work_packages["WP01"]["subtasks"] == {"T001": "done"}
    _assert_no_status_log(coord)
    assert _repo_root_coord_dir_porcelain(coord) == root_status_before


def test_mark_status_remote_only_branch_renders_hint_not_traceback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """T045 edge case: a remote-only coordination branch cannot be
    materialized for a write -- mark-status must refuse with the same
    recovery-hint message move-task renders (``"is unmaterialized"``), never
    an unhandled traceback, and must write nothing to the root checkout
    first."""
    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, remote_only=True)
    _write_wp01_task_file_with_subtask(coord)
    root_status_before = _repo_root_coord_dir_porcelain(coord)

    exit_code, stdout, _payload = _mark_status(coord, "T001", "done", monkeypatch)

    assert exit_code != 0
    assert "is unmaterialized" in stdout, stdout
    assert "Traceback" not in stdout, stdout
    assert _repo_root_coord_dir_porcelain(coord) == root_status_before


# ---------------------------------------------------------------------------
# Review cycle 1 B3 (diff coverage): the two ``_canonical_coord_mission_slug``
# fallback branches no existing fixture's mission-slug shape ever reaches --
# every ``make_prefix_coord_mission`` mission dir name
# is ALREADY the canonical ``<slug>-<mid8>`` form, so the literal
# ``read_primary_meta`` probe always declares on the first try and neither
# the owned short-circuit nor the degenerate "composing changes nothing"
# fallback is ever exercised through those fixtures. Pinned here directly
# against both sibling copies (``status_transition.py`` and
# ``transaction.py``) with a unit-level construction instead.
# ---------------------------------------------------------------------------


def test_status_transition_canonical_coord_mission_slug_owned_short_circuits(tmp_path: Path) -> None:
    """``identity.owned is not None`` returns ``owned.mission_slug`` with zero
    I/O -- ``seam_repo_root`` is never touched, so a nonexistent path proves
    no filesystem read happened."""
    from specify_cli.coordination.status_transition import _canonical_coord_mission_slug, _TransactionIdentity
    from tests._owned_fixtures import mint_test_fact

    owned = mint_test_fact(
        repository_root=tmp_path / "does-not-exist-repo",
        owned_root=tmp_path / "does-not-exist-owned",
        mission_dir=tmp_path / "does-not-exist-owned" / "kitty-specs" / "demo-01ABCDEF",
        mission_slug="demo-01ABCDEF",
        write_branch="main",
        topology=MissionTopology.COORD,
    )
    identity = _TransactionIdentity(
        repo_root=tmp_path / "does-not-exist-repo",
        feature_dir=tmp_path / "does-not-exist-repo" / "kitty-specs" / "demo-01ABCDEF",
        mission_id=None,
        mid8="01ABCDEF",
        destination_ref="main",
        meta_exists=False,
        coordination_branch=None,
        transaction_meta_exists=False,
        owned=owned,
    )

    assert _canonical_coord_mission_slug(identity, "whatever-caller-passed") == "demo-01ABCDEF"


def test_status_transition_canonical_coord_mission_slug_degenerate_composition(tmp_path: Path) -> None:
    """A literal ``mission_slug`` that already embeds ``mid8`` but whose
    ``meta.json`` does not declare coordination (no meta.json at all here):
    composing is a no-op (``composed == mission_slug``), so the function
    gives up and returns the literal rather than attempting a second,
    identical read."""
    from specify_cli.coordination.status_transition import _canonical_coord_mission_slug, _TransactionIdentity

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    identity = _TransactionIdentity(
        repo_root=repo_root,
        feature_dir=repo_root / "kitty-specs" / "demo-01ABCDEF",
        mission_id=None,
        mid8="01ABCDEF",
        destination_ref="main",
        meta_exists=False,
        coordination_branch=None,
        transaction_meta_exists=False,
        owned=None,
    )

    assert _canonical_coord_mission_slug(identity, "demo-01ABCDEF") == "demo-01ABCDEF"


def test_transaction_canonical_coord_mission_slug_owned_short_circuits(tmp_path: Path) -> None:
    from specify_cli.coordination.transaction import _canonical_coord_mission_slug
    from tests._owned_fixtures import mint_test_fact

    owned = mint_test_fact(
        repository_root=tmp_path / "does-not-exist-repo",
        owned_root=tmp_path / "does-not-exist-owned",
        mission_dir=tmp_path / "does-not-exist-owned" / "kitty-specs" / "demo-01ABCDEF",
        mission_slug="demo-01ABCDEF",
        write_branch="main",
        topology=MissionTopology.COORD,
    )

    result = _canonical_coord_mission_slug(tmp_path / "does-not-exist-repo", "whatever-caller-passed", "01ABCDEF", owned=owned)

    assert result == "demo-01ABCDEF"


def test_transaction_canonical_coord_mission_slug_degenerate_composition(tmp_path: Path) -> None:
    from specify_cli.coordination.transaction import _canonical_coord_mission_slug

    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    result = _canonical_coord_mission_slug(repo_root, "demo-01ABCDEF", "01ABCDEF", owned=None)

    assert result == "demo-01ABCDEF"


def test_transaction_resolve_coord_worktree_root_wraps_unexpected_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A genuinely unexpected ``write_dir`` failure (not one of the four typed
    coordination refusals) becomes :class:`BookkeepingWorktreeMissing`,
    naming the coordination identity and wrapping the original cause --
    never an unclassified exception reaching a caller that only expects this
    module's own error hierarchy."""
    import specify_cli.coordination.transaction as transaction_module
    from specify_cli.coordination.transaction import (
        BookkeepingWorktreeMissing,
        _resolve_coord_worktree_root_for_transaction,
    )

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("placement seam exploded")

    monkeypatch.setattr(transaction_module, "placement_seam", _boom)

    with pytest.raises(BookkeepingWorktreeMissing) as excinfo:
        _resolve_coord_worktree_root_for_transaction(
            repo_root=tmp_path,
            mission_slug="demo-01ABCDEF",
            mid8="01ABCDEF",
            owned=None,
        )
    assert "demo-01ABCDEF" in str(excinfo.value)
    assert "placement seam exploded" in str(excinfo.value)
