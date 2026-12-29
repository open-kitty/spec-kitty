"""Partition-authority residuals (#2960 follow-up, WP10 regression) —
``WPInnerStateDelta.release_runtime_claim`` is the explicit claim-release
signal, DISTINCT from a bare ``agent=""`` corruption no-op.

Regression context: #2960 (FR-014) taught ``WPInnerStateDelta.__post_init__``
to normalize an empty-string scalar (e.g. ``agent=""``) to ``None`` at the
write boundary, and taught the reducer's replace-slot fold to no-op on a
blank that slips through anyway — both exist so a corrupted/blanking delta
can never clobber real recorded attribution. That protection is correctly
indiscriminate: it also silently swallowed the *legitimate* claim release
that ``move-task --to planned`` emits on rollback (a rolled-back WP kept a
stale ``agent``/``shell_pid`` claim — the reduced snapshot never went
falsy). ``release_runtime_claim`` (a dedicated ``bool`` field, not a per-field
string sentinel — the claim group is mixed-type, ``shell_pid`` is
``int | None``) is the fix: an explicit, first-class part of the delta
vocabulary that the reducer honors as a real *clear* of the claim triple
(``agent``/``shell_pid``/``shell_pid_created_at``) regardless of which
transition (or none) accompanies the annotation, while a bare ``agent=""``
with the marker absent/``False`` remains the #2960 no-op.

This module proves the discriminating pair in isolation (no CLI/coordination
fixture) — see
``tests/specify_cli/cli/commands/agent/test_move_task_rollback_clears_claim.py``
for the end-to-end ``move-task`` drive of the same fix.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from specify_cli.status.models import InnerStateChanged, WPInnerStateDelta
from specify_cli.status.reducer import wp_snapshot_state
from tests._support.status_seed import seed_status_events

pytestmark = [pytest.mark.fast]


def _annotation(event_id: str, at: str, delta: WPInnerStateDelta) -> InnerStateChanged:
    return InnerStateChanged(event_id=event_id, wp_id="WP01", at=at, actor="claude", delta=delta)


def _ulid(suffix: str) -> str:
    return ("01M03" + suffix).ljust(26, "0")[:26]


# ---------------------------------------------------------------------------
# The discriminating pair: release marker clears; bare "" stays a no-op.
# ---------------------------------------------------------------------------


def _state_after(tmp_path: Path, *deltas: WPInnerStateDelta) -> dict[str, Any]:
    """WP01's served state after *deltas* are recorded in turn over a live claim."""
    feature_dir = tmp_path / "kitty-specs" / "release-marker"
    feature_dir.mkdir(parents=True)
    claim = WPInnerStateDelta(agent="claude-code", shell_pid=41417, shell_pid_created_at="123.45", assignee="alice", role="implementer", model="m1")
    seed_status_events(feature_dir, [_annotation(_ulid(f"A{n}"), f"2026-08-15T00:00:0{n}+00:00", delta) for n, delta in enumerate((claim, *deltas))])
    state = wp_snapshot_state(feature_dir, "WP01")
    assert state is not None
    return dict(state)


def test_release_marker_clears_only_the_claim(tmp_path: Path) -> None:
    """A release clears a live claim; ``assignee`` and the resolved binding are not part of it and survive."""
    state = _state_after(tmp_path, WPInnerStateDelta(release_runtime_claim=True))

    assert not state.get("agent")
    assert not state.get("shell_pid")
    assert not state.get("shell_pid_created_at")
    assert (state["assignee"], state["role"], state["model"]) == ("alice", "implementer", "m1")


def test_a_blank_agent_without_the_marker_leaves_the_live_claim(tmp_path: Path) -> None:
    """The discriminating control: a bare ``agent=""`` beside another change records no agent (#2960)."""
    state = _state_after(tmp_path, WPInnerStateDelta(agent="", note="still working"))

    assert state["agent"] == "claude-code"
    assert state["shell_pid"] == 41417


def test_same_delta_concrete_override_wins_over_release(tmp_path: Path) -> None:
    """``move-task --to planned --agent fresh-claimer`` releases the old claim and plants the new agent."""
    state = _state_after(tmp_path, WPInnerStateDelta(release_runtime_claim=True, agent="fresh-claimer"))

    assert state["agent"] == "fresh-claimer"
    assert not state.get("shell_pid")


# ---------------------------------------------------------------------------
# Delta-contract mechanics: is_empty / to_dict / from_dict round-trip.
# ---------------------------------------------------------------------------


def test_release_marker_alone_makes_delta_non_empty() -> None:
    """A delta carrying ONLY the release marker is non-empty (must actually
    be emitted, never dropped as a vacuous no-op)."""
    delta = WPInnerStateDelta(release_runtime_claim=True)
    assert delta.is_empty() is False


def test_default_delta_without_marker_is_still_empty() -> None:
    """Non-vacuity guard: the marker's default (``False``) never manufactures
    a non-empty delta on its own."""
    assert WPInnerStateDelta().is_empty() is True


def test_release_marker_round_trips_through_to_dict_from_dict() -> None:
    """The marker survives the wire encode/decode (append-only event-log
    persistence): ``to_dict`` emits it only when ``True``; ``from_dict``
    defaults a missing key to ``False``."""
    delta = WPInnerStateDelta(release_runtime_claim=True)
    wire = delta.to_dict()
    assert wire == {"release_runtime_claim": True}

    restored = WPInnerStateDelta.from_dict(wire)
    assert restored.release_runtime_claim is True

    # A legacy/unmarked wire dict decodes to the safe default.
    assert WPInnerStateDelta.from_dict({}).release_runtime_claim is False


def test_release_marker_false_is_omitted_from_wire() -> None:
    """The default ``False`` is not serialized (keeps old logs/readers that
    predate this field byte-compatible with a no-release delta)."""
    delta = WPInnerStateDelta(agent="claude")
    assert "release_runtime_claim" not in delta.to_dict()
