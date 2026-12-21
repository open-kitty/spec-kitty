"""Runtime event emitter wrap for the decision-log surface.

Until 4.0.0 this wrap appended ``DecisionInputRequested`` and
``DecisionInputAnswered`` events to ``kitty-specs/<mission>/decisions.events.jsonl``
and committed each answered decision. The runtime decision-input mechanism was
retired for 4.0.0 (ruling (c), 20 December 2026), so the runtime emits no
decision event and the wrap only delegates. It is kept because building it
(``runtime_bridge_decision_log._wrap_with_decision_git_log``) still resolves,
materializes or refuses the mission's coordination surface before an advance.

Spec references: FR-001, FR-002, FR-003, FR-004, FR-005
See: spec-kitty #1546
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from specify_cli.core.paths import assert_safe_path_segment

from mission_runtime import CommitTarget
from runtime.next._internal_runtime.events import (
    MissionRunCompletedPayload,
    MissionRunStartedPayload,
    NextStepAutoCompletedPayload,
    NextStepIssuedPayload,
    RuntimeEventEmitter,
    seed_runtime_emitter,
)

__all__ = ["DecisionGitLog"]


class DecisionGitLog:
    """Wraps an inner RuntimeEventEmitter for the mission's decision-log surface.

    Every emit method delegates to ``inner`` unchanged. ``mission_slug`` is
    validated as a safe path segment at construction (fail closed with
    ``ValueError``). The remaining keyword arguments describe the resolved
    decision-log surface the wrap computed; they are kept on the instance so
    the wrap's resolution stays observable.
    """

    def __init__(
        self,
        repo_root: Path,
        worktree_root: Path,
        destination_ref: str,
        mission_slug: str,
        *,
        mission_dir: Path,
        inner: RuntimeEventEmitter,
        mission_id: str | None = None,
        target: CommitTarget | None = None,
    ) -> None:
        self._repo_root = repo_root
        self._worktree_root = worktree_root
        self._destination_ref = destination_ref
        self._mission_slug = mission_slug
        # FR-001: validate mission_slug before joining into a FS path (traversal
        # guard) — validated FIRST, before any placement resolution below, even
        # though the resulting dir no longer composes HERE: an unsafe slug must
        # still fail closed with ValueError at construction, not silently reach
        # the caller-supplied ``mission_dir``.
        assert_safe_path_segment(mission_slug)
        self._target = target
        self._mission_id = mission_id
        self._inner = inner
        self._decisions_file = mission_dir / "decisions.events.jsonl"

    # ------------------------------------------------------------------
    # Delegating methods
    # ------------------------------------------------------------------

    def emit_mission_run_started(self, payload: MissionRunStartedPayload) -> None:
        self._inner.emit_mission_run_started(payload)

    def emit_next_step_issued(self, payload: NextStepIssuedPayload) -> None:
        self._inner.emit_next_step_issued(payload)

    def emit_next_step_auto_completed(
        self, payload: NextStepAutoCompletedPayload
    ) -> None:
        self._inner.emit_next_step_auto_completed(payload)

    def emit_mission_run_completed(
        self, payload: MissionRunCompletedPayload
    ) -> None:
        self._inner.emit_mission_run_completed(payload)

    def seed_from_snapshot(self, snapshot: Any) -> None:
        """Delegate optional seeding; producer failures cannot block mission work."""
        seed_runtime_emitter(self._inner, snapshot)
