"""An operator's recorded review override: its reason category, and the override read off a served row."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.review.arbiter import ArbiterCategory, parse_category_from_note
from specify_cli.status import ReviewOverride, WPInnerStateDelta, emit_inner_state_changed
from specify_cli.status.models import Lane, StatusEvent
from tests._support.arbiter_overrides import get_arbiter_overrides_for_wp
from tests._support.status_seed import seed_status_event, start_ledger
from tests._support.mission_definition import foundation_lifecycle

pytestmark = pytest.mark.fast


def _make_event(
    *,
    wp_id: str = "WP01",
    from_lane: Lane,
    to_lane: Lane,
    review_ref: str | None = None,
    force: bool = False,
    mission_slug: str = "066-test",
) -> StatusEvent:
    return StatusEvent(
        event_id="01TESTARBITER000000000000",
        mission_slug=mission_slug,
        wp_id=wp_id,
        from_lane=from_lane,
        to_lane=to_lane,
        at="2026-04-06T12:00:00+00:00",
        actor="test",
        force=force,
        execution_mode="worktree",
        review_ref=review_ref,
    )


def _mission(tmp_path: Path) -> Path:
    """A Mission directory whose ledger is started: it has no work package yet."""
    feature_dir = tmp_path / "kitty-specs" / "066-test"
    feature_dir.mkdir(parents=True)
    start_ledger(feature_dir)
    return feature_dir


def _write_event(feature_dir: Path, event: StatusEvent) -> None:
    seed_status_event(feature_dir, event)


def test_arbiter_category_enum_values() -> None:
    """All 5 categories have correct string values."""
    assert ArbiterCategory.PRE_EXISTING_FAILURE == "pre_existing_failure"
    assert ArbiterCategory.WRONG_CONTEXT == "wrong_context"
    assert ArbiterCategory.CROSS_SCOPE == "cross_scope"
    assert ArbiterCategory.INFRA_ENVIRONMENTAL == "infra_environmental"
    assert ArbiterCategory.CUSTOM == "custom"


def test_parse_category_from_note() -> None:
    """``"[pre_existing_failure] explanation"`` parsed correctly."""
    cat, expl = parse_category_from_note("[pre_existing_failure] Test was already failing")
    assert cat == ArbiterCategory.PRE_EXISTING_FAILURE
    assert expl == "Test was already failing"


def test_parse_category_from_note_wrong_context() -> None:
    """``"[wrong_context]"`` parsed correctly."""
    cat, expl = parse_category_from_note("[wrong_context] Reviewer confused WP06 with WP07")
    assert cat == ArbiterCategory.WRONG_CONTEXT
    assert "confused" in expl


def test_parse_category_from_note_freeform() -> None:
    """Freeform note without bracket → CUSTOM category."""
    cat, expl = parse_category_from_note("No bracket here at all")
    assert cat == ArbiterCategory.CUSTOM
    assert expl == "No bracket here at all"


def test_parse_category_from_note_none() -> None:
    """None note → CUSTOM with generic explanation."""
    cat, expl = parse_category_from_note(None)
    assert cat == ArbiterCategory.CUSTOM
    assert expl  # must be non-empty


def test_parse_category_from_note_unknown_bracket() -> None:
    """Unknown category in brackets → CUSTOM, full note as explanation."""
    cat, expl = parse_category_from_note("[unknown_category] some explanation")
    assert cat == ArbiterCategory.CUSTOM


def test_get_arbiter_overrides_empty_when_the_wp_was_never_recorded(tmp_path: Path) -> None:
    """Returns empty list when the Mission's ledger holds no work package."""
    feature_dir = _mission(tmp_path)
    result = get_arbiter_overrides_for_wp(feature_dir, "WP01")
    assert result == []


def test_get_arbiter_overrides_empty_when_no_override_recorded(tmp_path: Path) -> None:
    """Returns empty list when the WP has ordinary lifecycle events but no
    arbiter override was ever recorded against it."""
    feature_dir = _mission(tmp_path)
    _write_event(feature_dir, _make_event(from_lane=Lane.PLANNED, to_lane=Lane.CLAIMED))
    result = get_arbiter_overrides_for_wp(feature_dir, "WP01")
    assert result == []


def test_get_arbiter_overrides_reads_the_event_sourced_override(tmp_path: Path) -> None:
    """The durable override recorded on the ``review`` slot reads back with its category and reason."""
    feature_dir = _mission(tmp_path)
    _write_event(feature_dir, _make_event(from_lane=Lane.GENESIS, to_lane=Lane.PLANNED))
    override = ReviewOverride(at="2026-04-06T14:00:00+00:00", actor="robert", wp_id="WP01", reason="[pre_existing_failure] Already broken on main")
    emit_inner_state_changed(feature_dir=feature_dir, wp_id="WP01", actor="robert", mission_slug=feature_dir.name, delta=WPInnerStateDelta(review=override))

    assert get_arbiter_overrides_for_wp(feature_dir, "WP01") == [
        {"arbiter": "robert", "category": "pre_existing_failure", "explanation": "Already broken on main", "decided_at": "2026-04-06T14:00:00+00:00"}
    ]


def test_parse_category_from_note_bracket_no_explanation() -> None:
    """'[pre_existing_failure]' with no trailing explanation uses category default."""
    cat, expl = parse_category_from_note("[pre_existing_failure]")
    assert cat == ArbiterCategory.PRE_EXISTING_FAILURE
    assert expl  # must be non-empty (filled from _CATEGORY_DEFAULTS)
    assert "pre" in expl.lower() or "base" in expl.lower()


def test_get_arbiter_overrides_skips_an_incomplete_override(tmp_path: Path) -> None:
    """An incomplete ``ReviewOverride`` (an empty ``reason``) is silently
    skipped, never surfaced as a usable override entry."""
    feature_dir = _mission(tmp_path)
    _write_event(feature_dir, _make_event(from_lane=Lane.GENESIS, to_lane=Lane.PLANNED))
    incomplete = ReviewOverride(at="2026-04-06T14:00:00+00:00", actor="operator", wp_id="WP01", reason="")
    emit_inner_state_changed(
        feature_dir,
        "WP01",
        WPInnerStateDelta(review=incomplete),
        actor="operator",
        mission_slug="066-test",
        repo_root=tmp_path,
    )

    result = get_arbiter_overrides_for_wp(feature_dir, "WP01")
    assert result == []
