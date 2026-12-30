"""#2960 (FR-014, WP10) — an ``agent: ""`` annotation must not silently blank
recorded runtime attribution, and ``status doctor`` must not report Healthy over
a blanked runtime slot.

Three coupled guards, each red-first:

1. **Write-boundary normalization** (``WPInnerStateDelta``): an empty-string
   scalar slot is normalized to ``None`` at construction, so the append-only log
   never records a blanking delta (the durable net).
2. **Reducer no-op** (``_apply_annotation_delta`` replace-slot fold and the
   ``planned -> claimed`` claim-exception arm): an empty string is a no-op for a
   string replace-slot, so prior attribution survives even when a legacy log
   already carries an ``agent: ""`` delta / claim sidecar.
3. **Doctor net** (``check_blanked_runtime_slots``): a non-terminal WP whose
   runtime slot is an empty string is flagged (no false Healthy).

Topology-agnostic (Scope B / NFR-004): pure reducer + doctor unit proofs, no
coord fixture.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import specify_cli.status.doctor as doctor_module
from specify_cli.status.doctor import (
    Category,
    Severity,
    check_blanked_runtime_slots,
    run_doctor,
)
from specify_cli.status.models import (
    Lane,
    StatusSnapshot,
    WPInnerStateDelta,
)
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.fast]

_MISSION_SLUG = "2960-blanked-slot"
_AT = "2026-08-15T00:00:01+00:00"


# ---------------------------------------------------------------------------
# Part 1 — write-boundary normalization (models.py durable net)
# ---------------------------------------------------------------------------


def test_empty_agent_normalized_to_none_at_write_boundary() -> None:
    """``WPInnerStateDelta(agent="")`` records no agent — the log never carries a
    blanking delta (the durable net)."""
    delta = WPInnerStateDelta(agent="")
    assert delta.agent is None
    assert "agent" not in delta.to_dict()
    assert delta.is_empty() is True


def test_empty_string_normalized_for_every_scalar_slot() -> None:
    """Every ``str | None`` scalar runtime slot normalizes ``""`` -> ``None`` so
    no attribution slot can be blanked on the wire."""
    delta = WPInnerStateDelta(
        agent="",
        assignee="",
        role="",
        agent_profile="",
        agent_profile_version="",
        model="",
        provider="",
        shell_pid_created_at="",
    )
    assert delta.is_empty() is True
    assert delta.to_dict() == {}


def test_nonempty_scalar_slots_are_preserved() -> None:
    """Non-vacuity guard: a real value is untouched by the normalization."""
    delta = WPInnerStateDelta(agent="claude", role="reviewer")
    assert delta.agent == "claude"
    assert delta.role == "reviewer"


# ---------------------------------------------------------------------------
# Part 2 — doctor net (no false Healthy over a blanked slot)
# ---------------------------------------------------------------------------


def _serve_snapshot(monkeypatch: pytest.MonkeyPatch, agent: str) -> None:
    """The doctor's read returns WP01 in progress with *agent* in its agent slot; no client can record a blank one."""
    state = {
        "lane": str(Lane.IN_PROGRESS),
        "actor": "claude",
        "last_transition_at": _AT,
        "last_event_id": "01M02E10000000000000000000",
        "force_count": 0,
        "agent": agent,
    }
    snapshot = StatusSnapshot(
        mission_slug=_MISSION_SLUG, materialized_at=_AT, event_count=1, last_event_id="01M02E10000000000000000000", work_packages={"WP01": state}, summary={}
    )
    monkeypatch.setattr(doctor_module, "materialize_snapshot", lambda feature_dir: snapshot)


def test_check_blanked_runtime_slots_flags_empty_agent_on_active_wp() -> None:
    """Unit: the new check flags an empty-string runtime slot on a non-terminal
    WP as an error finding."""
    snapshot = {
        "work_packages": {
            "WP01": {"lane": str(Lane.IN_PROGRESS), "agent": ""},
        }
    }
    findings = check_blanked_runtime_slots(snapshot)
    assert len(findings) == 1
    assert findings[0].category == Category.BLANKED_RUNTIME_SLOT
    assert findings[0].severity == Severity.ERROR
    assert findings[0].wp_id == "WP01"


def test_check_blanked_runtime_slots_ignores_terminal_wp() -> None:
    """A work package whose work has ended (landed or kept out) with a blank slot is not flagged."""
    snapshot = {
        "work_packages": {
            "WP01": {"lane": str(Lane.DONE), "incorporation": "landed", "agent": ""},
            "WP02": {"lane": str(Lane.CANCELED), "incorporation": "excluded", "model": ""},
        }
    }
    assert check_blanked_runtime_slots(snapshot) == []


def test_check_blanked_runtime_slots_clean_when_populated() -> None:
    """A populated attribution slot yields no finding."""
    snapshot = {
        "work_packages": {
            "WP01": {"lane": str(Lane.IN_PROGRESS), "agent": "claude"},
        }
    }
    assert check_blanked_runtime_slots(snapshot) == []


def test_status_doctor_not_healthy_over_blanked_agent_slot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """End-to-end: ``run_doctor`` over a snapshot with a blanked runtime slot on
    an active WP reports non-Healthy (was falsely Healthy before FR-014)."""
    feature_dir = tmp_path / "kitty-specs" / _MISSION_SLUG
    feature_dir.mkdir(parents=True)
    start_ledger(feature_dir)
    _serve_snapshot(monkeypatch, "")

    result = run_doctor(feature_dir=feature_dir, mission_slug=_MISSION_SLUG, repo_root=tmp_path)

    assert result.is_healthy is False
    blanked = result.findings_by_category(Category.BLANKED_RUNTIME_SLOT)
    assert len(blanked) == 1
    assert blanked[0].wp_id == "WP01"


def test_status_doctor_healthy_when_attribution_present(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Control: a populated attribution slot leaves the mission Healthy."""
    feature_dir = tmp_path / "kitty-specs" / _MISSION_SLUG
    feature_dir.mkdir(parents=True)
    start_ledger(feature_dir)
    _serve_snapshot(monkeypatch, "claude")

    result = run_doctor(feature_dir=feature_dir, mission_slug=_MISSION_SLUG, repo_root=tmp_path)

    assert result.findings_by_category(Category.BLANKED_RUNTIME_SLOT) == []
