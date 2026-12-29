"""Fast agent-shard coverage for agent_utils status warnings."""

from __future__ import annotations

import json
import textwrap
from kernel.clock import UTC, FrozenClock, datetime, timedelta
from pathlib import Path

import kernel.clock as clock_module
import pytest

from specify_cli.agent_utils.status import show_kanban_status
from specify_cli.status import StatusSnapshot
from tests._support.status_seed import seed_status_rows

pytestmark = pytest.mark.integration


def _write_project_root(project: Path) -> None:
    kittify = project / ".kittify"
    kittify.mkdir()
    (kittify / "config.yaml").write_text("version: 1\n", encoding="utf-8")


def _write_meta(feature_dir: Path, mission_slug: str) -> None:
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps(
            {
                "mission_slug": mission_slug,
                "mission_number": "080",
                "mission_type": "software-dev",
                "phase": 2,
            }
        ),
        encoding="utf-8",
    )


def _write_wp(tasks_dir: Path, wp_id: str, title: str) -> Path:
    tasks_dir.mkdir(parents=True, exist_ok=True)
    wp_file = tasks_dir / f"{wp_id}-stub.md"
    wp_file.write_text(
        textwrap.dedent(
            f"""\
            ---
            work_package_id: {wp_id}
            title: '{title}'
            ---
            # {wp_id}: {title}
            """
        ),
        encoding="utf-8",
    )
    return wp_file


def _seed_events(feature_dir: Path, events: list[dict]) -> None:
    seed_status_rows(feature_dir, events)


def _event(
    mission_slug: str,
    wp_id: str,
    to_lane: str,
    *,
    at: str,
    from_lane: str = "planned",
    review_result: dict[str, object] | None = None,
    event_id: str = "01HXYZ0000000000000000TEST",
) -> dict:
    event: dict[str, object] = {
        "event_id": event_id,
        "at": at,
        "feature_slug": mission_slug,
        "wp_id": wp_id,
        "from_lane": from_lane,
        "to_lane": to_lane,
        "actor": "test",
        "force": True,
        "reason": None,
        "evidence": None,
        "review_ref": None,
        "execution_mode": "worktree",
    }
    if review_result is not None:
        event["review_result"] = review_result
    return event


def _patch_project(monkeypatch: pytest.MonkeyPatch, project: Path) -> None:
    monkeypatch.chdir(project)
    monkeypatch.setattr("specify_cli.agent_utils.status.locate_project_root", lambda cwd: project)
    monkeypatch.setattr("specify_cli.agent_utils.status.get_main_repo_root", lambda repo_root: project)
    # show_kanban_status resolves the mission dir via get_status_read_root(), which
    # walks up from cwd — pin it to the test project so it cannot escape into a
    # stray ancestor marker (e.g. a dev's own home-dir kittify root). Keeps the
    # test hermetic.
    monkeypatch.setattr("specify_cli.agent_utils.status.get_status_read_root", lambda: project)


def test_show_kanban_status_reports_rejected_artifact_under_wp_slug_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approved/done WPs warn on an event-sourced ``changes_requested``
    verdict (WP05, verdict-seam-write-unification-01KZ9Q35: the board now
    resolves the event authority, never ``review-cycle-N.md`` frontmatter --
    the on-disk artifact below is written only as realistic surrounding
    state, never read for its verdict)."""
    mission_slug = "test-stale-verdict"
    _write_project_root(tmp_path)
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    _write_meta(feature_dir, mission_slug)
    wp_file = _write_wp(tasks_dir, "WP01", "Done work")

    wp_artifact_dir = tasks_dir / wp_file.stem
    wp_artifact_dir.mkdir()
    (wp_artifact_dir / "review-cycle-1.md").write_text(
        "---\nverdict: rejected\n---\n# Review\n",
        encoding="utf-8",
    )
    _seed_events(
        feature_dir,
        [
            _event(
                mission_slug,
                "WP01",
                "in_progress",
                from_lane="in_review",
                at="2025-12-31T00:00:00+00:00",
                event_id="01HXYZ0000000000000000REJ1",
                review_result={
                    "reviewer": "reviewer-renata",
                    "verdict": "changes_requested",
                    "reference": f"review-cycle://{mission_slug}/{wp_file.stem}/review-cycle-1.md",
                },
            ),
            _event(
                mission_slug,
                "WP01",
                "done",
                from_lane="in_progress",
                at="2026-01-01T00:00:00+00:00",
            ),
        ],
    )
    _patch_project(monkeypatch, tmp_path)

    result = show_kanban_status(mission_slug)

    assert "error" not in result
    assert result["stale_verdicts"] == [{"wp_id": "WP01", "artifact": "review artifact: verdict=rejected"}]


def test_show_kanban_status_reports_stalled_in_review_wp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In-review WPs older than the configured threshold are flagged as stalled."""
    mission_slug = "test-stalled-review"
    _write_project_root(tmp_path)
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    _write_meta(feature_dir, mission_slug)
    _write_wp(tasks_dir, "WP01", "Review work")

    fake_now = datetime(2026, 4, 30, 12, 0, 0, tzinfo=UTC)
    event_time = fake_now - timedelta(minutes=45)
    _seed_events(
        feature_dir,
        [
            _event(
                mission_slug,
                "WP01",
                "in_review",
                from_lane="for_review",
                at=event_time.isoformat(),
            )
        ],
    )
    _patch_project(monkeypatch, tmp_path)

    monkeypatch.setattr(clock_module, "DEFAULT_CLOCK", FrozenClock(instant=fake_now))

    result = show_kanban_status(mission_slug)

    assert "error" not in result
    assert result["stalled_wps"] == [{"wp_id": "WP01", "age_minutes": 45, "mission_slug": mission_slug}]


def test_show_kanban_status_excludes_every_non_display_lane_wp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression guard (#2675 harden): the kanban grouping / rollup counts
    must route their genesis/uninitialized exclusion through
    :data:`specify_cli.status.NON_DISPLAY_LANES` (the single canonical
    authority), not an inline ``== Lane.GENESIS`` check, so a WP whose
    lane resolves to *any* non-display sentinel — today ``GENESIS`` and
    ``UNINITIALIZED`` — never inflates ``total_wps`` / the bucket counts.

    The served status never puts a WP in ``UNINITIALIZED``, so this test adds
    such an entry to the snapshot to pin the *filter's* behavior rather than
    only today's reachable inputs.
    """
    mission_slug = "test-non-display-exclusion"
    _write_project_root(tmp_path)
    feature_dir = tmp_path / "kitty-specs" / mission_slug
    tasks_dir = feature_dir / "tasks"
    _write_meta(feature_dir, mission_slug)
    _write_wp(tasks_dir, "WP01", "Planned work")
    _write_wp(tasks_dir, "WP02", "Ghost work")

    _seed_events(
        feature_dir,
        [
            _event(
                mission_slug,
                "WP01",
                "planned",
                from_lane="genesis",
                at="2026-01-01T00:00:00+00:00",
            )
        ],
    )
    _patch_project(monkeypatch, tmp_path)

    import specify_cli.status as status_pkg

    served_snapshot = status_pkg.materialize_snapshot

    def _with_a_sentinel_lane(feature_dir: Path) -> StatusSnapshot:
        snapshot = served_snapshot(feature_dir)
        snapshot.work_packages["WP02"] = {"lane": "uninitialized"}
        return snapshot

    monkeypatch.setattr(status_pkg, "materialize_snapshot", _with_a_sentinel_lane)

    result = show_kanban_status(mission_slug)

    assert "error" not in result
    assert result["total_wps"] == 1
    assert result["planned_count"] == 1
    assert result["planned_count"] + result["in_progress_count"] + result["done_count"] == 1
