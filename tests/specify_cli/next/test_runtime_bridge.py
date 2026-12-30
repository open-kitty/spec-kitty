"""Tests for runtime_bridge_guards._should_advance_wp_step(): when a step that works on work packages is over.

Test quality requirement: Tests call _should_advance_wp_step() directly.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.status.models import Lane, StatusEvent
from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import seed_status_events, start_ledger

pytestmark = pytest.mark.fast


# ---------------------------------------------------------------------------
# Integration tests for _should_advance_wp_step() directly
# ---------------------------------------------------------------------------


def _write_status_events(
    feature_dir: Path,
    wp_lanes: dict[str, Lane],
    *,
    provenance: dict[str, str] | None = None,
) -> None:
    """Record each WP at the given lane in the Mission's ledger.

    ``provenance`` (T007, #3780) optionally maps a WP id whose ``final_lane``
    is ``CANCELED`` to a ``reason_source`` value — ``"operator"`` marks an
    operator-authored cancellation (a real, non-empty note). A WP omitted
    from ``provenance`` (the default) records a cancellation without a reason
    or a source, the fail-closed case
    ``MissionWork.finished`` reads as synthetic.
    """
    provenance = provenance or {}
    events: list[StatusEvent] = []
    for wp_id, final_lane in wp_lanes.items():
        source = provenance.get(wp_id) if final_lane == Lane.CANCELED else None
        planned = final_lane == Lane.PLANNED
        events.append(
            StatusEvent(
                event_id=f"01TEST{wp_id}",
                mission_slug="test-feature",
                wp_id=wp_id,
                from_lane=Lane.GENESIS if planned else Lane.PLANNED,
                to_lane=final_lane,
                at="2026-04-09T00:01:00+00:00",
                actor="test",
                force=not planned,
                execution_mode="worktree",
                reason="Operator-authored cancellation for test" if source else None,
                reason_source=source,
            )
        )
    start_ledger(feature_dir)
    seed_status_events(feature_dir, events)


def _write_wp_file(tasks_dir: Path, wp_id: str) -> None:
    """Write a minimal WP task file."""
    wp_file = tasks_dir / f"{wp_id}-test-task.md"
    wp_file.write_text(
        f"---\nwork_package_id: {wp_id}\ntitle: Test WP\ndependencies: []\n---\nContent.\n",
        encoding="utf-8",
    )


@pytest.fixture()
def feature_dir(tmp_path: Path) -> Path:
    """Create a feature directory with tasks/ subdirectory."""
    fd = tmp_path / "kitty-specs" / "test-feature"
    fd.mkdir(parents=True)
    # The steps' completion conditions are the recorded definition's (the pinned software-dev, FR-005).
    record_mission_type(fd)
    tasks = fd / "tasks"
    tasks.mkdir()
    return fd


def test_should_advance_implement_all_for_review(feature_dir: Path) -> None:
    """implement step advances when all WPs are at for_review."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.FOR_REVIEW})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


def test_should_advance_implement_all_approved(feature_dir: Path) -> None:
    """implement step advances when all WPs are at approved."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.APPROVED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


def test_should_advance_implement_all_done(feature_dir: Path) -> None:
    """implement step advances when all WPs are done."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.DONE, "WP02": Lane.DONE})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


def test_should_not_advance_implement_one_in_progress(feature_dir: Path) -> None:
    """implement step does NOT advance when a WP is still in_progress."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.IN_PROGRESS})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is False


def test_should_not_advance_implement_one_planned(feature_dir: Path) -> None:
    """implement step does NOT advance when a WP is planned (not started)."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.PLANNED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is False


def test_should_not_advance_implement_one_claimed(feature_dir: Path) -> None:
    """implement step does NOT advance when a WP is claimed (not yet in progress)."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.CLAIMED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is False


def test_should_advance_implement_one_in_review(feature_dir: Path) -> None:
    """The recorded implement step's ``completes_when`` names in_review: a WP in review no longer holds it."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.IN_REVIEW})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


def test_should_not_advance_implement_one_blocked(feature_dir: Path) -> None:
    """implement step does NOT advance when a WP is blocked."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.BLOCKED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is False


def test_should_advance_implement_one_synthetic_canceled(feature_dir: Path) -> None:
    """implement advances for canceled WPs; provenance gates review only."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.FOR_REVIEW, "WP02": Lane.CANCELED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


def test_should_advance_review_all_approved(feature_dir: Path) -> None:
    """review step advances when all WPs are approved."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.APPROVED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("review", feature_dir) is True


def test_should_advance_review_all_done(feature_dir: Path) -> None:
    """review step advances when all WPs are done."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.DONE})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("review", feature_dir) is True


def test_should_not_advance_review_one_for_review(feature_dir: Path) -> None:
    """review step does NOT advance when a WP is still at for_review."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.FOR_REVIEW})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("review", feature_dir) is False


def test_should_not_advance_review_one_in_review(feature_dir: Path) -> None:
    """review step does NOT advance when a WP is in_review."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_wp_file(tasks, "WP02")
    _write_status_events(feature_dir, {"WP01": Lane.APPROVED, "WP02": Lane.IN_REVIEW})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("review", feature_dir) is False


@pytest.mark.regression
def test_should_advance_review_canceled_with_operator_provenance(feature_dir: Path) -> None:
    """#3780: a canceled WP carrying operator-authored provenance advances
    review (``MissionWork.finished`` with an operator's reason)."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(
        feature_dir,
        {"WP01": Lane.CANCELED},
        provenance={"WP01": "operator"},
    )

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("review", feature_dir) is True


@pytest.mark.regression
def test_should_advance_implement_canceled_with_operator_provenance(feature_dir: Path) -> None:
    """#3780: operator-provenance cancellation also advances implement (a
    canceled WP is not run-affecting regardless of provenance, but this
    pins the truth table's implement row explicitly)."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(
        feature_dir,
        {"WP01": Lane.CANCELED},
        provenance={"WP01": "operator"},
    )

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


@pytest.mark.regression
def test_should_advance_implement_synthetic_cancellation(feature_dir: Path) -> None:
    """#3780: a synthetic cancellation still does NOT block implement — a
    canceled WP is never run-affecting there, independent of provenance."""
    tasks = feature_dir / "tasks"
    _write_wp_file(tasks, "WP01")
    _write_status_events(feature_dir, {"WP01": Lane.CANCELED})

    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True


def test_should_advance_no_wps(feature_dir: Path) -> None:
    """Both steps advance when there are no WP files (no work to iterate)."""
    from runtime.next.runtime_bridge_guards import _should_advance_wp_step

    assert _should_advance_wp_step("implement", feature_dir) is True
    assert _should_advance_wp_step("review", feature_dir) is True
