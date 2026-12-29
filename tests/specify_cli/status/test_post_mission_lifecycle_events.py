"""Post-mission lifecycle rows (WP01, FR-001/FR-002), on the Events services.

* ``MissionReopened`` and ``FollowUpRecorded`` are registered, and written through the write seam
  (the predetermined ledger records the command; the service is not under test).
* ``FollowUpRecorded`` is idempotent on its reference, judged from the served history;
  ``MissionReopened`` is one write per call.
* On a merged Mission, a served ``MissionReopened`` postdating the last merge marker makes
  ``derive_mission_lifecycle`` report ``reopened`` (the FR-002 crux). The served history is
  supplied by hand: the stand-in derives no read from the writes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from kernel.clock import UTC, datetime
from specify_cli.status import lifecycle_events as le
from specify_cli.status.lifecycle import derive_mission_lifecycle
from specify_cli.status.lifecycle_events import (
    FOLLOW_UP_RECORDED,
    LIFECYCLE_EVENT_TYPES,
    MISSION_REOPENED,
    MissionNotCompletedError,
    emit_follow_up_recorded,
    emit_mission_reopened,
)
from specify_cli.status.models import Lane, StatusEvent
from specify_cli.status.views import format_post_mission_events
from tests._support.ledger_harness import PredeterminedLedger
from tests._support.mission_definition import record_mission_type
from tests._support.served_rows import served_history
from tests._support.status_seed import seed_status_event

pytestmark = pytest.mark.fast

MISSION_ID = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
_SHA = "c" * 40


def _write_meta(
    feature_dir: Path,
    *,
    created_at: str = "2026-04-01T10:00:00+00:00",
    merged_at: str | None = None,
) -> None:
    feature_dir.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {
        "created_at": created_at,
        "friendly_name": feature_dir.name,
        "mission_id": MISSION_ID,
        "mission_number": int(feature_dir.name.split("-", 1)[0]),
        "mission_slug": feature_dir.name,
        "mission_type": "software-dev",
        "slug": feature_dir.name,
        "target_branch": "main",
    }
    if merged_at is not None:
        meta["merged_at"] = merged_at
        meta["merged_by"] = "merger"
        meta["merged_into"] = "main"
    (feature_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _append_status_event(
    feature_dir: Path,
    *,
    wp_id: str,
    to_lane: str,
    at: str,
    event_id: str,
    from_lane: str = "planned",
) -> None:
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id=event_id,
            mission_slug=feature_dir.name,
            wp_id=wp_id,
            from_lane=Lane(from_lane),
            to_lane=Lane(to_lane),
            at=at,
            actor="test-agent",
            force=False,
            execution_mode="worktree",
            mission_id=MISSION_ID,
        ),
    )


def _merged_mission(tmp_path: Path, *, merged_at: str) -> Path:
    """A mission whose single WP reached a terminal (done) lane, then merged."""
    feature_dir = tmp_path / "kitty-specs" / "070-merged"
    _write_meta(feature_dir, merged_at=merged_at)
    _append_status_event(
        feature_dir,
        wp_id="WP01",
        to_lane="done",
        at="2026-04-02T10:00:00+00:00",
        event_id="01TESTDONE000000000000001",
        from_lane="approved",
    )
    return feature_dir


def _reopened(at: str, *, reason: str = "critical regression", by: str = "operator") -> tuple[str, str, dict[str, Any]]:
    return (MISSION_REOPENED, at, {"mission_slug": "070-merged", "reason": reason, "reopened_by": by, "reopened_at": at})


def _followed_up(at: str, *, sha: str | None = _SHA, pr: int | None = None, by: str = "claude") -> tuple[str, str, dict[str, Any]]:
    ref: dict[str, Any] = {"follow_up_type": "commit", "commit_sha": sha} if pr is None else {"follow_up_type": "pr", "pr_number": pr}
    return (FOLLOW_UP_RECORDED, at, {"mission_slug": "070-merged", "recorded_by": by, **ref})


def _recorded(ledger: PredeterminedLedger) -> list[Any]:
    return [row.actual_instance for _what, _mission, request, _key in ledger.writes for row in request.rows]


@pytest.fixture()
def merged(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> Path:
    predetermined_ledger.started(MISSION_ID)
    feature_dir = tmp_path / "kitty-specs" / "070-merged"
    _write_meta(feature_dir, merged_at="2026-04-03T10:00:00+00:00")
    record_mission_type(feature_dir)
    return feature_dir


# ---------------------------------------------------------------------------
# Registration and the writes
# ---------------------------------------------------------------------------


def test_new_event_types_are_registered() -> None:
    assert MISSION_REOPENED in LIFECYCLE_EVENT_TYPES
    assert FOLLOW_UP_RECORDED in LIFECYCLE_EVENT_TYPES
    assert {"MISSION_REOPENED", "FOLLOW_UP_RECORDED", "emit_mission_reopened", "emit_follow_up_recorded"} <= set(le.__all__)


def test_mission_reopened_is_one_write_per_call(merged: Path, predetermined_ledger: PredeterminedLedger) -> None:
    for reason in ("first", "second"):
        emit_mission_reopened(merged, merged.parents[1], mission_slug=merged.name, reason=reason, reopened_by="claude", cleared_merge={"merged_at": "x"})

    first, second = _recorded(predetermined_ledger)
    assert (first.payload.reason, second.payload.reason) == ("first", "second")
    assert first.payload.cleared_merge == {"merged_at": "x"}
    assert first.mission_id == MISSION_ID


def test_a_follow_up_already_in_the_history_is_not_written_again(merged: Path, predetermined_ledger: PredeterminedLedger) -> None:
    predetermined_ledger.serve("mission_history", MISSION_ID, served_history(MISSION_ID, [_followed_up("2026-04-06T10:00:00+00:00")]))

    assert emit_follow_up_recorded(merged, merged.parents[1], mission_slug=merged.name, follow_up_type="commit", commit_sha=_SHA, recorded_by="claude") is None
    assert predetermined_ledger.writes == []

    event_id = emit_follow_up_recorded(merged, merged.parents[1], mission_slug=merged.name, follow_up_type="pr", pr_number=42, recorded_by="claude")
    assert event_id
    (row,) = _recorded(predetermined_ledger)
    assert (row.payload.actual_instance.follow_up_type, row.payload.actual_instance.pr_number) == ("pr", 42), "a PR is a fact distinct from a commit"


def test_post_mission_facts_on_an_unfinished_mission_are_refused_before_any_write(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    feature_dir = tmp_path / "kitty-specs" / "071-open"
    _write_meta(feature_dir)
    record_mission_type(feature_dir)
    with pytest.raises(MissionNotCompletedError):
        emit_mission_reopened(feature_dir, tmp_path, mission_slug=feature_dir.name, reason="r", reopened_by="claude")
    with pytest.raises(MissionNotCompletedError):
        emit_follow_up_recorded(feature_dir, tmp_path, mission_slug=feature_dir.name, follow_up_type="commit", commit_sha=_SHA, recorded_by="claude")
    assert predetermined_ledger.writes == []


# ---------------------------------------------------------------------------
# Re-open-aware classification (the FR-002 crux), from the served history
# ---------------------------------------------------------------------------


def test_merged_mission_is_archived_without_reopen(tmp_path: Path) -> None:
    merged = _merged_mission(tmp_path, merged_at="2026-04-03T10:00:00+00:00")

    result = derive_mission_lifecycle(merged, now=datetime(2026, 5, 20, 12, 0, tzinfo=UTC))

    assert (result.state, result.surface_state, result.post_mission_events, result.last_follow_up_at) == ("archived", None, (), None)


def test_a_served_reopen_makes_a_merged_mission_actionable(merged: Path, predetermined_ledger: PredeterminedLedger) -> None:
    _write_meta(merged, merged_at=None)  # the re-open command clears the marker (IC-02)
    predetermined_ledger.serve("mission_history", MISSION_ID, served_history(MISSION_ID, [_reopened("2026-04-10T10:00:00+00:00")]))

    result = derive_mission_lifecycle(merged, now=datetime(2026, 5, 20, 12, 0, tzinfo=UTC))

    assert (result.state, result.surface_state) == ("reopened", "reopened")
    assert [event["event_type"] for event in result.post_mission_events] == [MISSION_REOPENED]


def test_remerge_after_reopen_drops_reopened_state(tmp_path: Path) -> None:
    merged = _merged_mission(tmp_path, merged_at="2026-04-03T10:00:00+00:00")
    record_mission_type(merged)
    emit_mission_reopened(merged, tmp_path, mission_slug=merged.name, reason="critical regression", reopened_by="operator")
    _write_meta(merged, merged_at="2099-04-15T10:00:00+00:00")  # merged again, after the re-open recorded just now

    result = derive_mission_lifecycle(merged, now=datetime(2099, 5, 20, 12, 0, tzinfo=UTC))

    assert (result.state, result.surface_state) == ("archived", None)
    assert len(result.post_mission_events) == 1, "the re-open stays in the history"


def test_post_mission_events_keep_record_order_and_the_last_follow_up(merged: Path, predetermined_ledger: PredeterminedLedger) -> None:
    served = [_reopened("2026-04-05T10:00:00+00:00"), _followed_up("2026-04-06T10:00:00+00:00")]
    predetermined_ledger.serve("mission_history", MISSION_ID, served_history(MISSION_ID, served))

    result = derive_mission_lifecycle(merged, now=datetime(2026, 5, 20, 12, 0, tzinfo=UTC))

    assert [event["event_type"] for event in result.post_mission_events] == [MISSION_REOPENED, FOLLOW_UP_RECORDED]
    assert result.last_follow_up_at is not None and result.last_follow_up_at.isoformat() == "2026-04-06T10:00:00+00:00"


def test_a_mission_with_no_ledger_has_no_post_mission_rows(merged: Path) -> None:
    """``MISSION_LEDGER_NOT_FOUND`` (a Mission from before its rows moved to the services) reads as none."""
    from specify_cli.status.lifecycle import post_mission_rows

    assert post_mission_rows(merged) == ()


# ---------------------------------------------------------------------------
# The renderer (views.py) over served rows
# ---------------------------------------------------------------------------


def _canonical_post_mission_events(tmp_path: Path, ledger: PredeterminedLedger) -> list[dict[str, Any]]:
    ledger.started(MISSION_ID)
    feature_dir = tmp_path / "kitty-specs" / "070-merged"
    _write_meta(feature_dir, merged_at="2026-04-03T10:00:00+00:00")
    served = [_reopened("2026-05-01T10:00:00+00:00"), _followed_up("2026-05-02T10:00:00+00:00", sha="e" * 40)]
    ledger.serve("mission_history", MISSION_ID, served_history(MISSION_ID, served))
    return list(derive_mission_lifecycle(feature_dir).post_mission_events)


def test_renderer_renders_follow_up_pr_line() -> None:
    _, at, payload = _followed_up("2026-05-03T10:00:00+00:00", pr=99, by="renata")
    assert format_post_mission_events([{"event_type": FOLLOW_UP_RECORDED, "at": at, "payload": payload}]) == [
        "follow-up PR #99 by renata (2026-05-03T10:00:00+00:00)"
    ]


def test_renderer_reopen_without_reason_omits_suffix() -> None:
    """A re-open row with an empty reason (rows from before #6438) renders without the separator."""
    lines = format_post_mission_events(
        [{"event_type": MISSION_REOPENED, "payload": {"reason": "", "reopened_by": "operator", "reopened_at": "2026-05-04T10:00:00+00:00"}}]
    )
    assert lines == ["re-opened by operator (2026-05-04T10:00:00+00:00)"]


def test_renderer_empty_list_returns_empty() -> None:
    assert format_post_mission_events([]) == []
    assert format_post_mission_events(()) == []


def test_renderer_renders_reopen_line(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    events = _canonical_post_mission_events(tmp_path, predetermined_ledger)
    reopen_events = [e for e in events if e["event_type"] == MISSION_REOPENED]
    lines = format_post_mission_events(reopen_events)
    assert len(lines) == 1
    line = lines[0]
    # actor + reason + when are all surfaced.
    assert line.startswith("re-opened by operator")
    assert "critical regression" in line
    assert "2026-05-01T10:00:00+00:00" in line


def test_renderer_renders_follow_up_commit_line(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    events = _canonical_post_mission_events(tmp_path, predetermined_ledger)
    follow_events = [e for e in events if e["event_type"] == FOLLOW_UP_RECORDED]
    lines = format_post_mission_events(follow_events)
    assert len(lines) == 1
    line = lines[0]
    assert line.startswith("follow-up commit " + "e" * 40)
    assert "by claude" in line
    assert "2026-05-02T10:00:00+00:00" in line


def test_renderer_renders_reopen_and_follow_up_together(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
    events = _canonical_post_mission_events(tmp_path, predetermined_ledger)
    lines = format_post_mission_events(events)
    assert len(lines) == 2
    assert any(line.startswith("re-opened by operator") for line in lines)
    assert any(line.startswith("follow-up commit") for line in lines)


def test_renderer_skips_non_dict_and_non_dict_payload_entries() -> None:
    # Defensive branches (views.py): a non-dict entry is skipped entirely; a
    # dict entry whose payload is not a dict is treated as an empty payload
    # (actor → "unknown"), never raising.
    # Built as list[Any]: the renderer's runtime guards (isinstance checks)
    # are the unit under test, so we deliberately feed off-contract shapes.
    malformed: list[Any] = [
        "not-a-dict",
        # canonical-event-exempt(exception-flow): off-contract shape feeds views.py isinstance guards; no *Payload model can represent a non-dict-payload entry
        {"event_type": "UnrelatedEvent", "payload": {}},
        # canonical-event-exempt(exception-flow): payload=None is a malformed shape the canonical emit path never produces; exercises the views.py coerce guard
        {
            "event_type": MISSION_REOPENED,
            "at": "2026-05-05T10:00:00+00:00",
            "payload": None,  # non-dict payload → coerced to {}
        },
    ]
    rendered = format_post_mission_events(malformed)
    assert rendered == ["re-opened by unknown (2026-05-05T10:00:00+00:00)"]


# ---------------------------------------------------------------------------
# Emit-helper branch coverage (lifecycle_events.py / lifecycle.py / emit.py)
# ---------------------------------------------------------------------------


def test_follow_up_commit_without_sha_raises(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "093-bad-commit"
    feature_dir.mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError, match="commit_sha is required"):
        emit_follow_up_recorded(
            feature_dir,
            tmp_path,
            mission_slug=feature_dir.name,
            follow_up_type="commit",
            commit_sha=None,
            recorded_by="claude",
        )


def test_follow_up_pr_without_number_raises(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "094-bad-pr"
    feature_dir.mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError, match="pr_number is required"):
        emit_follow_up_recorded(
            feature_dir,
            tmp_path,
            mission_slug=feature_dir.name,
            follow_up_type="pr",
            pr_number=None,
            recorded_by="claude",
        )


def test_follow_up_unknown_type_raises(tmp_path: Path) -> None:
    feature_dir = tmp_path / "kitty-specs" / "095-bad-type"
    feature_dir.mkdir(parents=True, exist_ok=True)
    with pytest.raises(ValueError, match="follow_up_type must be 'commit' or 'pr'"):
        emit_follow_up_recorded(
            feature_dir,
            tmp_path,
            mission_slug=feature_dir.name,
            follow_up_type="tag",
            recorded_by="claude",
        )


def test_derive_from_lane_returns_genesis_when_wp_state_lacks_lane(tmp_path: Path) -> None:
    """A served work package that never moved carries no ``lane``: it derives GENESIS, never an error."""
    from specify_cli.status import emit as emit_mod
    from specify_cli.status.models import StatusSnapshot

    without_lane = StatusSnapshot(
        mission_slug="070-merged",
        materialized_at="2026-05-08T10:00:00+00:00",
        event_count=1,
        last_event_id="01TESTNOLANE0000000000001",
        work_packages={"WP01": {"actor": "claude"}},
        summary={},
    )

    assert emit_mod._derive_from_lane(tmp_path, "WP01", snapshot=without_lane) == str(Lane.GENESIS)
