"""Tests for the ``spec-kitty materialize`` command."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from specify_cli.status.models import Lane, StatusEvent
from tests._support.status_seed import seed_status_event

# Marked for mutmut sandbox skip — see ADR 2026-04-20-1.
# Reason: subprocess CLI invocation
pytestmark = [pytest.mark.non_sandbox, pytest.mark.fast]
# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_event(
    mission_slug: str,
    wp_id: str,
    from_lane: str,
    to_lane: str,
    event_id: str,
    at: str = "2026-01-01T12:00:00+00:00",
) -> StatusEvent:
    return StatusEvent(
        event_id=event_id,
        mission_slug=mission_slug,
        wp_id=wp_id,
        from_lane=Lane(from_lane),
        to_lane=Lane(to_lane),
        at=at,
        actor="test-agent",
        force=False,
        execution_mode="worktree",
    )


def _synthetic_mission_id(mission_slug: str) -> str:
    """A deterministic 26-character ULID-shaped id, so a fixture Mission is never residue."""
    digest = hashlib.sha1(mission_slug.encode("utf-8")).hexdigest().upper()[:18]
    return f"01M5Z6N5{digest}"


def _setup_feature(
    tmp_path: Path,
    mission_slug: str,
    wp_lanes: dict[str, str],
) -> Path:
    """Create a Mission directory with event log for the given WP lanes.

    ``meta.json`` carries a ``mission_id`` because ``materialize`` now lists
    Missions only (#6758): a folder with no ``meta.json`` — or an id-less one that
    git does not track — is read-side residue, and these fixtures exist to
    exercise snapshot writing for real Missions.
    """
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    feature_dir.mkdir(parents=True)
    meta = {"mission_slug": mission_slug, "mission_id": _synthetic_mission_id(mission_slug)}
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    for idx, (wp_id, lane) in enumerate(wp_lanes.items()):
        event_id = f"01TEST{idx:020d}"
        event = _make_event(mission_slug, wp_id, "planned", lane, event_id)
        seed_status_event(feature_dir, event)
    # Start every fixture without a snapshot, so a test sees what the command wrote.
    (feature_dir / "status.json").unlink(missing_ok=True)
    return feature_dir


def _snapshot_lanes(status_dir: Path) -> dict[str, str]:
    """``{wp_id: lane}`` from the ``status.json`` snapshot in *status_dir*."""
    snapshot = json.loads((status_dir / "status.json").read_text(encoding="utf-8"))
    return {wp_id: wp["lane"] for wp_id, wp in snapshot["work_packages"].items()}


# ---------------------------------------------------------------------------
# CLI command tests (invoke via function directly with patched locate_project_root)
# ---------------------------------------------------------------------------


def test_materialize_command_no_project(tmp_path):
    """materialize exits with code 1 when not in a spec-kitty project."""
    import typer

    from specify_cli.cli.commands.materialize import materialize

    with patch("specify_cli.cli.commands.materialize.locate_project_root", return_value=None):
        with pytest.raises(typer.Exit) as exc_info:
            materialize()
        assert exc_info.value.exit_code == 1


def test_materialize_command_all_features(tmp_path):
    """materialize processes all features when no --mission given."""
    import typer

    from specify_cli.cli.commands.materialize import materialize

    _setup_feature(tmp_path, "005-alpha", {"WP01": "done"})
    _setup_feature(tmp_path, "005-beta", {"WP01": "planned"})

    with patch("specify_cli.cli.commands.materialize.locate_project_root", return_value=tmp_path):
        with pytest.raises(typer.Exit) as exc_info:
            materialize(mission=None, json_output=False)
        assert exc_info.value.exit_code == 0

    assert _snapshot_lanes(tmp_path / "kitty-specs" / "005-alpha") == {"WP01": "done"}
    assert _snapshot_lanes(tmp_path / "kitty-specs" / "005-beta") == {"WP01": "planned"}
    # The retired derived views are not written (operator decision 2026-12-28).
    assert not (tmp_path / ".kittify" / "derived").exists()


def test_materialize_command_single_feature(tmp_path):
    """materialize --mission processes only the specified mission."""
    import typer

    from specify_cli.cli.commands.materialize import materialize

    _setup_feature(tmp_path, "006-target", {"WP01": "done"})

    with patch("specify_cli.cli.commands.materialize.locate_project_root", return_value=tmp_path):
        with pytest.raises(typer.Exit) as exc_info:
            materialize(mission="006-target", json_output=False)
        assert exc_info.value.exit_code == 0

    assert _snapshot_lanes(tmp_path / "kitty-specs" / "006-target") == {"WP01": "done"}


@pytest.mark.fast
def test_materialize_single_mission_resolves_via_read_path_resolver(
    tmp_path: Path,
) -> None:
    """``--mission <slug>`` routes through the canonical ``_read_path_resolver``.

    01KVGCE8 re-pointed the single-mission branch's function-local import from the
    retired ``missions.feature_dir_resolver`` to the canonical
    ``missions._read_path_resolver.resolve_feature_dir_for_slug``. This test
    EXECUTES that branch (``materialize.py:69`` — the ``if mission_slug:`` arm's
    import + ``resolve_feature_dir_for_slug`` call) for a production-shaped
    ``<slug>-<mid8>`` mission and asserts the snapshot is written ONLY for the
    selected mission, never the sibling.

    Marked ``fast`` so it lands in the ``fast-tests-core-misc`` cli coverage shard
    (``coverage-fast-cli.xml``); the module-level ``non_sandbox`` mark alone left
    the single-mission branch out of every CI coverage run, so the changed import
    line read as uncovered in diff-coverage. The test calls ``materialize()``
    directly (no subprocess) with a patched project root, so it is genuinely a
    fast unit test.
    """
    import typer

    from specify_cli.cli.commands.materialize import materialize

    # Production-shaped identity: a real 26-char ULID, mid8 = first 8 chars.
    mission_id = "01KVGCE8R8QJ3K5ZJ9E5008XYZ"
    mid8 = mission_id[:8]  # "01KVGCE8"
    target_slug = f"single-mission-surface-{mid8}"
    sibling_slug = f"unrelated-mission-{mission_id[:8]}other"[:30]

    _setup_feature(tmp_path, target_slug, {"WP01": "done"})
    _setup_feature(tmp_path, sibling_slug, {"WP01": "planned"})

    with patch(
        "specify_cli.cli.commands.materialize.locate_project_root",
        return_value=tmp_path,
    ):
        with pytest.raises(typer.Exit) as exc_info:
            materialize(mission=f"  {target_slug}  ", json_output=False)
        assert exc_info.value.exit_code == 0

    specs = tmp_path / "kitty-specs"
    # The selected mission's snapshot is materialised...
    assert _snapshot_lanes(specs / target_slug) == {"WP01": "done"}
    # ...and the sibling's is NOT (the resolver scoped to the single slug).
    assert not (specs / sibling_slug / "status.json").exists()


def test_materialize_command_feature_not_found(tmp_path):
    """materialize exits 1 when --mission slug does not exist."""
    import typer

    from specify_cli.cli.commands.materialize import materialize

    (tmp_path / "kitty-specs").mkdir(parents=True)

    with patch("specify_cli.cli.commands.materialize.locate_project_root", return_value=tmp_path):
        with pytest.raises(typer.Exit) as exc_info:
            materialize(mission="999-nonexistent", json_output=False)
        assert exc_info.value.exit_code == 1


def test_materialize_command_json_output(tmp_path):
    """materialize --json outputs a machine-readable summary."""
    import typer

    from specify_cli.cli.commands.materialize import materialize

    _setup_feature(tmp_path, "007-json", {"WP01": "done"})

    with patch("specify_cli.cli.commands.materialize.locate_project_root", return_value=tmp_path):
        with pytest.raises(typer.Exit) as exc_info:
            materialize(mission="007-json", json_output=True)
        assert exc_info.value.exit_code == 0


# ---------------------------------------------------------------------------
# WP18 (coord-artifact-single-home, ruling Q4): coordination Missions are
# materialised from the COORDINATION surface's log (R24, FR-003, C-008)
# ---------------------------------------------------------------------------


def _run_materialize(repo_root: Path, *, mission: str | None, capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    """Invoke ``materialize --json`` against *repo_root*; return ``(exit_code, parsed_summary)``."""
    import typer

    from specify_cli.cli.commands.materialize import materialize

    with (
        patch("specify_cli.cli.commands.materialize.locate_project_root", return_value=repo_root),
        pytest.raises(typer.Exit) as exc_info,
    ):
        materialize(mission=mission, json_output=True)
    out = capsys.readouterr().out
    return exc_info.value.exit_code, json.loads(out[out.index("{") :])


def _append_coordination_transitions(coord: Any, wp_id: str, lanes: tuple[str, ...]) -> None:
    """Append ``planned -> lanes...`` transitions to the COORDINATION log only (the root log stays stale)."""
    previous = "planned"
    for idx, lane in enumerate(lanes):
        seed_status_event(
            coord.coord_mission_dir,
            _make_event(coord.mission_dir_name, wp_id, previous, lane, f"01COORD{idx:020d}"),
        )
        previous = lane


def test_materialize_all_writes_status_json_on_coordination_surface(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R24: ``materialize`` reduces a coordination-routed Mission's COORDINATION log.

    The repository root checkout's copy of ``status.events.jsonl`` is stale (it
    has no WP transitions); the coordination surface carries them. Red before
    the fix: the all-Missions loop iterated the root checkout's
    ``kitty-specs/`` dirs and reduced the stale log.
    """
    from mission_runtime import MissionTopology
    from tests._factories.coord_mission import make_coord_mission

    coord = make_coord_mission(tmp_path, MissionTopology.COORD, materialized=True)
    _append_coordination_transitions(coord, "WP01", ("claimed", "in_progress"))

    exit_code, summary = _run_materialize(coord.repo_root, mission=None, capsys=capsys)

    assert exit_code == 0, summary
    assert [m["mission_slug"] for m in summary["missions"]] == [coord.mission_dir_name]
    assert _snapshot_lanes(coord.coord_mission_dir) == {"WP01": "in_progress"}


def test_materialize_mission_flag_writes_status_json_on_coordination_surface(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R24 control (``--mission`` path, green at base): a MATERIALIZED coordination Mission is reduced from the coordination log."""
    from mission_runtime import MissionTopology
    from tests._factories.coord_mission import make_coord_mission

    coord = make_coord_mission(tmp_path, MissionTopology.COORD, materialized=True)
    _append_coordination_transitions(coord, "WP01", ("claimed",))

    exit_code, _summary = _run_materialize(coord.repo_root, mission=coord.mission_dir_name, capsys=capsys)

    assert exit_code == 0
    assert _snapshot_lanes(coord.coord_mission_dir) == {"WP01": "claimed"}


def test_materialize_lanes_mission_unchanged(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """C-008 control: a ``lanes`` Mission is reduced from the repository root checkout, as before."""
    feature_dir = _setup_feature(tmp_path, "010-lanes-control", {"WP01": "done", "WP02": "planned"})
    (feature_dir / "meta.json").write_text(
        json.dumps({"mission_slug": "010-lanes-control", "topology": "lanes"}) + "\n",
        encoding="utf-8",
    )

    exit_code, summary = _run_materialize(tmp_path, mission=None, capsys=capsys)

    assert exit_code == 0, summary
    assert summary["errors"] == []
    assert [m["mission_slug"] for m in summary["missions"]] == ["010-lanes-control"]
    assert summary["missions"][0]["files_written"] == ["status.json"]
    assert "derived_dir" not in summary
    assert _snapshot_lanes(feature_dir) == {"WP01": "done", "WP02": "planned"}


def test_materialize_all_reports_remote_only_coord_mission_in_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R24: a remote-only coordination branch is an ``errors[]`` entry; the loop keeps going.

    The other Mission in the same repository is still materialised, and the
    remote-only Mission is never reduced from a stale root checkout log.
    """
    from mission_runtime import MissionTopology
    from specify_cli.coordination.surface_resolver import CoordinationWorktreeUnmaterialized
    from tests._factories.coord_mission import make_prefix_coord_mission

    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, remote_only=True)
    _setup_feature(coord.repo_root, "zz-plain-sibling", {"WP01": "done"})

    exit_code, summary = _run_materialize(coord.repo_root, mission=None, capsys=capsys)

    assert exit_code == 1
    assert len(summary["errors"]) == 1
    assert summary["errors"][0].startswith(f"{coord.mission_dir_name}: {CoordinationWorktreeUnmaterialized.error_code}: ")
    assert [m["mission_slug"] for m in summary["missions"]] == ["zz-plain-sibling"]
    assert _snapshot_lanes(coord.repo_root / "kitty-specs" / "zz-plain-sibling") == {"WP01": "done"}


def test_materialize_mission_flag_on_prefix_coord_mission_seeds_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``--mission`` on a pre-fix EMPTY coordination Mission seeds the surface exactly once."""
    import subprocess

    from mission_runtime import MissionTopology
    from specify_cli.coordination.coord_seed import COORD_SEED_TRAILER
    from tests._factories.coord_mission import make_prefix_coord_mission

    coord = make_prefix_coord_mission(tmp_path, MissionTopology.COORD, worktree="empty")

    def _seed_commits() -> list[str]:
        return subprocess.run(
            ["git", "log", "--format=%H", f"--grep={COORD_SEED_TRAILER}", coord.coordination_branch],
            cwd=coord.repo_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.split()

    first_code, _ = _run_materialize(coord.repo_root, mission=coord.mission_dir_name, capsys=capsys)
    after_first = _seed_commits()
    second_code, _ = _run_materialize(coord.repo_root, mission=coord.mission_dir_name, capsys=capsys)

    assert (first_code, second_code) == (0, 0)
    assert len(after_first) == 1
    assert _seed_commits() == after_first
