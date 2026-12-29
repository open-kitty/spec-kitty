"""Resolved-binding vocabulary (FR-013 / INV-8).

* **Latest wins, read from the served status**: a second annotation replaces the resolved slots it sets;
  the slots it leaves unset keep their last value, across a lane move too.
* **Delta round-trip** (``to_dict``/``from_dict``) with the five resolved fields, and the
  absent-leaves-slot-untouched wire contract.
* **``is_empty``** correctness with the new fields (dataclass-fields-driven, so a future field is
  covered automatically).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from specify_cli.status.models import (
    InnerStateChanged,
    Lane,
    ReviewOverride,
    StatusEvent,
    WPInnerStateDelta,
)
from specify_cli.status.reducer import materialize_snapshot
from specify_cli.status.resolved_binding import ResolvedBinding
from tests._support.status_seed import seed_status_events

pytestmark = [pytest.mark.integration]

_MISSION_SLUG = "wp09-resolved-binding"
_RESOLVED_FIELDS = (
    "role",
    "agent_profile",
    "agent_profile_version",
    "model",
    "provider",
)
_FULL_BINDING = WPInnerStateDelta(role="implementer", agent_profile="P1", agent_profile_version="v1", model="M1", provider="prov1")


def _served_wp(tmp_path: Path, *steps: Lane | WPInnerStateDelta) -> dict[str, Any]:
    """WP01's served state after *steps*: a lane is a move into it, a delta an annotation."""
    feature_dir = tmp_path / "kitty-specs" / _MISSION_SLUG
    feature_dir.mkdir(parents=True)
    rows: list[StatusEvent | InnerStateChanged] = []
    lane = Lane.GENESIS
    for number, step in enumerate(steps):
        event_id, at = f"01KX{number:022d}", f"2026-07-20T00:00:{number:02d}+00:00"
        if isinstance(step, Lane):
            rows.append(
                StatusEvent(
                    event_id=event_id,
                    mission_slug=_MISSION_SLUG,
                    wp_id="WP01",
                    from_lane=lane,
                    to_lane=step,
                    at=at,
                    actor="claude",
                    force=False,
                    execution_mode="worktree",
                )
            )
            lane = step
        else:
            rows.append(InnerStateChanged(event_id=event_id, wp_id="WP01", at=at, actor="claude", delta=step))
    seed_status_events(feature_dir, rows)
    return dict(materialize_snapshot(feature_dir).work_packages["WP01"])


# ---------------------------------------------------------------------------
# T035/T036.1 — the latest value of each slot is served (FR-013 / INV-8)
# ---------------------------------------------------------------------------


def test_the_latest_binding_wins_slot_by_slot(tmp_path: Path) -> None:
    """The review claim swaps role, profile and model; the version and provider it leaves unset persist."""
    wp = _served_wp(tmp_path, Lane.PLANNED, _FULL_BINDING, WPInnerStateDelta(role="reviewer", agent_profile="P2", model="M2"))

    assert {name: wp[name] for name in _RESOLVED_FIELDS} == {
        "role": "reviewer",
        "agent_profile": "P2",
        "agent_profile_version": "v1",
        "model": "M2",
        "provider": "prov1",
    }


def test_explicit_absence_clears_prior_profile_version_and_provider(tmp_path: Path) -> None:
    """A later bare pickup must not retain the previous actor's binding slots."""
    wp = _served_wp(tmp_path, Lane.PLANNED, _FULL_BINDING, ResolvedBinding().to_delta(role="reviewer"))

    assert wp["role"] == "reviewer"
    assert wp["agent_profile"] != "P1"
    assert wp["agent_profile_version"] != "v1"
    assert wp["provider"] != "prov1"


def test_only_model_swap_leaves_other_resolved_slots_intact(tmp_path: Path) -> None:
    """A mid-cycle model swap (only ``model`` set) replaces just that slot."""
    wp = _served_wp(tmp_path, Lane.PLANNED, _FULL_BINDING, WPInnerStateDelta(model="M2"))

    assert wp["model"] == "M2"
    assert wp["role"] == "implementer"
    assert wp["agent_profile"] == "P1"


def test_resolved_binding_absent_on_a_never_claimed_wp(tmp_path: Path) -> None:
    """A WP that received no resolved-binding annotation has no resolved slots
    (absence is valid — the fields stay absent, never masqueraded)."""
    wp = _served_wp(tmp_path, Lane.PLANNED)

    assert not set(_RESOLVED_FIELDS) & set(wp)


def test_resolved_slots_carry_forward_across_a_lane_move(tmp_path: Path) -> None:
    wp = _served_wp(tmp_path, Lane.PLANNED, _FULL_BINDING, Lane.CLAIMED)

    assert wp["lane"] == str(Lane.CLAIMED)
    assert {name: wp[name] for name in _RESOLVED_FIELDS} == {name: getattr(_FULL_BINDING, name) for name in _RESOLVED_FIELDS}


# ---------------------------------------------------------------------------
# T036.2 — delta round-trip (to_dict / from_dict)
# ---------------------------------------------------------------------------


def test_resolved_fields_round_trip() -> None:
    """A delta populated with the five resolved fields (plus a mix of existing
    scalar fields) satisfies ``from_dict(to_dict(x)) == x``."""
    delta = WPInnerStateDelta(
        shell_pid=4242,
        agent="claude",
        assignee="alice",
        role="reviewer",
        agent_profile="P2",
        agent_profile_version="v3",
        model="M2",
        provider="anthropic",
    )
    assert WPInnerStateDelta.from_dict(delta.to_dict()) == delta


def test_resolved_fields_absent_omitted_from_wire() -> None:
    """Absent resolved fields are omitted from ``to_dict`` (absent-leaves-slot-
    untouched wire contract) — only ``model`` is present here."""
    delta = WPInnerStateDelta(model="M9")
    wire = delta.to_dict()
    assert wire == {"model": "M9"}
    for field_name in ("role", "agent_profile", "agent_profile_version", "provider"):
        assert field_name not in wire


# ---------------------------------------------------------------------------
# T036.3 — is_empty correctness with the new fields
# ---------------------------------------------------------------------------


def test_is_empty_all_none() -> None:
    assert WPInnerStateDelta().is_empty() is True


@pytest.mark.parametrize("field_name", _RESOLVED_FIELDS)
def test_is_empty_false_for_single_resolved_field(field_name: str) -> None:
    """A delta carrying only one resolved field is not empty (dataclass-fields-
    driven ``is_empty`` covers each new field automatically)."""
    delta = WPInnerStateDelta(**{field_name: "x"})
    assert delta.is_empty() is False


# ---------------------------------------------------------------------------
# T036.4 — the other fields
# ---------------------------------------------------------------------------


def test_parity_is_empty_existing_fields() -> None:
    """T033 collapse is a no-op for the pre-existing fields' ``is_empty``."""
    assert WPInnerStateDelta().is_empty() is True
    assert WPInnerStateDelta(shell_pid=1).is_empty() is False
    assert WPInnerStateDelta(note="x").is_empty() is False
    assert WPInnerStateDelta(agent="claude").is_empty() is False
    assert WPInnerStateDelta(tracker_refs=["#1"]).is_empty() is False


def test_parity_roundtrip_existing_fields() -> None:
    """T033 collapse preserves the round-trip of every pre-existing field,
    including the special decoders (``subtasks``/``review``/``tracker_refs*``)."""
    delta = WPInnerStateDelta(
        shell_pid=9001,
        shell_pid_created_at="1784571018.28",
        subtasks={"T001": Lane.DONE, "T002": Lane.PLANNED},
        note="a note",
        tracker_refs=["#1", "#2"],
        tracker_refs_replace=["#9"],
        agent="claude",
        assignee="alice",
        review=ReviewOverride(at="2026-07-20T00:00:00+00:00", actor="bob", wp_id="WP01", reason="rework"),
    )
    assert WPInnerStateDelta.from_dict(delta.to_dict()) == delta
