"""Tests for DecisionGitLog.

Covers delegation of every emit method to the inner emitter, the decisions-file
path the wrap resolves, and the mission-slug traversal guard. The decision-event
writes and commits it used to make were retired with the runtime decision-input
mechanism (ruling (c), 20 December 2026).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from spec_kitty_events.mission_next import (
    MissionRunCompletedPayload,
    MissionRunStartedPayload,
    NextStepAutoCompletedPayload,
    NextStepIssuedPayload,
)
import pytest

from specify_cli.events.decision_log import DecisionGitLog
from runtime.next._internal_runtime.events import NullEmitter

pytestmark = [pytest.mark.unit, pytest.mark.fast]
# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_log(
    tmp_path: Path,
    *,
    inner: Any | None = None,
    mission_slug: str = "my-mission",
    destination_ref: str = "kitty/mission-my-mission",
) -> DecisionGitLog:
    return DecisionGitLog(
        repo_root=tmp_path,
        worktree_root=tmp_path,
        destination_ref=destination_ref,
        mission_slug=mission_slug,
        mission_dir=tmp_path / "kitty-specs" / mission_slug,
        inner=inner or NullEmitter(),
    )


# ---------------------------------------------------------------------------
# T011-G: Delegation — other events reach inner emitter
# ---------------------------------------------------------------------------


class TestDelegation:
    def _make_tracking_inner(self) -> MagicMock:
        inner = MagicMock(spec=NullEmitter)
        return inner

    def test_mission_run_started_delegated(self, tmp_path: Path) -> None:
        inner = self._make_tracking_inner()
        log = _make_log(tmp_path, inner=inner)
        payload = MagicMock(spec=MissionRunStartedPayload)
        log.emit_mission_run_started(payload)
        inner.emit_mission_run_started.assert_called_once_with(payload)

    def test_next_step_issued_delegated(self, tmp_path: Path) -> None:
        inner = self._make_tracking_inner()
        log = _make_log(tmp_path, inner=inner)
        payload = MagicMock(spec=NextStepIssuedPayload)
        log.emit_next_step_issued(payload)
        inner.emit_next_step_issued.assert_called_once_with(payload)

    def test_next_step_auto_completed_delegated(self, tmp_path: Path) -> None:
        inner = self._make_tracking_inner()
        log = _make_log(tmp_path, inner=inner)
        payload = MagicMock(spec=NextStepAutoCompletedPayload)
        log.emit_next_step_auto_completed(payload)
        inner.emit_next_step_auto_completed.assert_called_once_with(payload)

    def test_mission_run_completed_delegated(self, tmp_path: Path) -> None:
        inner = self._make_tracking_inner()
        log = _make_log(tmp_path, inner=inner)
        payload = MagicMock(spec=MissionRunCompletedPayload)
        log.emit_mission_run_completed(payload)
        inner.emit_mission_run_completed.assert_called_once_with(payload)

    def test_seed_from_snapshot_delegates_to_inner(self, tmp_path: Path) -> None:
        """F6 (dead-port-disposition-01M1VRA2): the composition advancement
        helper seeds whichever emitter it is handed; the wrap forwards that
        seed to an inner seam that supports it."""
        inner = MagicMock(spec=NullEmitter)
        inner.seed_from_snapshot = MagicMock()
        log = _make_log(tmp_path, inner=inner)
        snapshot = object()
        log.seed_from_snapshot(snapshot)
        inner.seed_from_snapshot.assert_called_once_with(snapshot)

    def test_seed_from_snapshot_tolerates_inner_without_seed(self, tmp_path: Path) -> None:
        """F6: an inner sink without ``seed_from_snapshot`` is a no-op, never an error."""
        inner = MagicMock(spec=["emit_next_step_issued"])
        log = _make_log(tmp_path, inner=inner)
        log.seed_from_snapshot(object())
        assert not hasattr(inner, "seed_from_snapshot")


# ---------------------------------------------------------------------------
# T011-H: decisions_file path is correct
# ---------------------------------------------------------------------------


class TestDecisionsFilePath:
    def test_decisions_file_under_kitty_specs(self, tmp_path: Path) -> None:
        log = _make_log(tmp_path, mission_slug="some-mission-01KT11")
        expected = tmp_path / "kitty-specs" / "some-mission-01KT11" / "decisions.events.jsonl"
        assert log._decisions_file == expected


# ---------------------------------------------------------------------------
# FR-001 traversal guard — unsafe mission_slug rejected at construction (WP03)
# ---------------------------------------------------------------------------


class TestMissionSlugTraversalGuard:
    """Negative tests: untrusted traversal slugs must not reach the filesystem.

    Each test asserts that constructing a DecisionGitLog with an unsafe
    mission_slug raises ValueError (fail-closed) rather than silently writing
    to an escaped path.  Mutation check: neutralising the guard in
    decision_log.py (removing the assert_safe_path_segment call) would cause
    these tests to fail because no ValueError would be raised.
    """

    @pytest.mark.parametrize(
        "bad_slug",
        [
            "../escaped",
            "../../etc/passwd",
            "foo/bar",
            "foo\\bar",
            ".hidden",
            "a..b",
            "",
            "   ",
        ],
    )
    def test_traversal_slug_rejected_at_construction(self, tmp_path: Path, bad_slug: str) -> None:
        """A traversal mission_slug must raise ValueError, no file created."""
        with pytest.raises(ValueError):
            DecisionGitLog(
                repo_root=tmp_path,
                worktree_root=tmp_path,
                destination_ref="kitty/mission-safe",
                mission_slug=bad_slug,
                # Not slug-derived on purpose: FR-001 validates ``mission_slug``
                # BEFORE this value is ever consulted, so an arbitrary valid
                # directory proves the guard fires on the slug itself.
                mission_dir=tmp_path / "kitty-specs" / "safe",
                inner=NullEmitter(),
            )
        # No escaped path may have been created anywhere under tmp_path
        assert not any(tmp_path.rglob("decisions.events.jsonl"))
