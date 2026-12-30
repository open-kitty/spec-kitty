"""Decision mapping shared by the runtime bridge's advance and read paths (#2560).

Mission ``runtime-bridge-query-seam-01M490EQ`` moved this cluster out of
``runtime_bridge.py`` verbatim. It turns a runtime ``NextDecision`` into the
CLI's ``Decision`` and owns the helpers that mapping needs:

* ``_materialize_decision`` (+ the ``_prompt_exists`` port) — the one wrapper
  over ``runtime_bridge_cores.step_or_blocked``;
* ``_map_runtime_decision`` and its ``_map_wp_step_decision`` /
  ``_map_non_wp_step_decision`` extractions;
* the board-authority WP-iteration selector (``_WpBoardAction`` …
  ``_resolve_wp_board_action``) with ``_wp_iteration_action`` and
  ``_build_wp_iteration_decision``;
* the merged-mission and finalized-board short-circuits
  (``_merged_mission_short_circuit``, ``board_work_step``
  with ``_has_claimable_planned_wp``) and
  ``_wp_task_surface_error``.

Callers: ``runtime_bridge`` (``decide_next_via_runtime`` and its ``_dn_*``
phases), ``runtime_bridge_engine.advance_run_state_after_composition``, and the
query read path. Each calls these names on this module, so a test that
steers one patches it here.

Import rule (pinned by ``tests/runtime/test_runtime_bridge_query_seam_layout.py``):
this module sits below its callers. It imports ``runtime_bridge_cores`` and
``runtime.next.decision`` and never imports ``runtime_bridge``,
``runtime_bridge_engine``, ``runtime_bridge_composition``, the query module or
the decision-log module, so the engine adapter can import it at its own top
level without the deferred back-edge it used before.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from runtime.next.board_status import discontinued_wps
from mission_runtime import OwnedCheckout
from runtime.next import runtime_bridge_cores as _cores
from runtime.next._internal_runtime import MissionRunRef, NextDecision
from runtime.next.decision import (
    _add_confirm_note,
    Decision,
    DecisionKind,
    _build_prompt_or_error,
    _compute_wp_progress,
    _find_first_wp_by_lane,
    _state_to_action,
    mission_work_at,
    mission_work_for,
)
from specify_cli.mission import get_mission_type
from specify_cli.status import NON_DISPLAY_LANES, CanonicalStatusNotFoundError, Lane, get_all_wp_snapshots, is_finished

if TYPE_CHECKING:
    from runtime.next.board_status import BoardStatus
    from runtime.next.lifecycle_definition import MissionWork, StepWork
    from specify_cli.status import StatusReadSurface


TASKS_GLOB = "WP*.md"


#: Fallback label for a decision id, step id or action the runtime did not name.
_UNKNOWN = "unknown"


def _is_wp_iteration_step(step_id: str, work: MissionWork | None = None) -> bool:
    """Whether ``step_id`` declares ``work_package_moves`` in the Mission's recorded definition (D3).

    ``work`` is the Mission's :class:`~runtime.next.lifecycle_definition.MissionWork`
    (:func:`runtime.next.decision.mission_work_for`); a caller holding none has no step
    that moves Work Packages (FR-005: no step id selects a step's moves).
    """
    return work is not None and work.moves_work_packages(step_id)


def _has_claimable_planned_wp(feature_dir: Path, *, status_dir: Path | None = None, board: BoardStatus | None = None) -> bool:
    """True only when a ``planned`` WP is genuinely claimable (#5669).

    Gates the override's ``planned`` arm on the single dependency-aware
    claimability authority (``discovery.preview_claimable_wp``, C-001) instead of
    bare lane presence, so a dependency-walled ``planned`` WP never pins the
    board to ``implement`` while a sibling WP awaits review (#4860 is preserved:
    a walled WP is never dispatched for ``implement``). ``board`` is the preferred form
    (#7310); ``status_dir`` stays for Path callers.
    """
    from runtime.next.discovery import preview_claimable_wp

    return preview_claimable_wp(feature_dir, status_dir=status_dir, board=board).wp_id is not None


def _state_has_eligible_wp(
    state: str,
    work: MissionWork,
    feature_dir: Path,
    *,
    status_dir: Path | None,
    board: BoardStatus | None,
) -> bool:
    """Whether a Work Package stands in ``state`` and may make a move out of it.

    A package in the lifecycle's initial state is eligible only when it can be claimed
    (its dependencies are ready, #5669); a package in any other state always is.
    """
    if state == work.initial:
        return _has_claimable_planned_wp(feature_dir, status_dir=status_dir, board=board)
    return _find_first_wp_by_lane(feature_dir, state, status_dir=status_dir, board=board) is not None


def activity_board(
    feature_dir: Path,
    work: MissionWork,
    *,
    status_dir: Path | None = None,
    board: BoardStatus | None = None,
) -> str | None:
    """The step the board's Work Packages call for, or ``None`` when none calls for one (plan D3).

    A Work Package's activity is the first step, in declaration order, that declares
    a move out of its standing and whose ``completes_when`` does not already hold for
    it (:meth:`MissionWork.activity`). The board's step is the first step that is some
    eligible package's activity. A step's guards are judged when the move is made,
    not here; only a package in the initial state must be claimable to count, so a
    dependency-walled package never holds the board (#5669). An entry state the step's
    verb does not begin from (:meth:`MissionWork.handout_states`; the foundation's
    ``blocked``) holds no board either: nothing in it can be handed out, so a board of
    blocked packages answers ``no actionable wp``, as the incumbent did.
    """
    for step in work.steps:
        entry = step.entry_states()
        handed_out = work.handout_states(step)
        for state in step.sources():
            if state in entry and state not in handed_out:
                continue
            if work.activity(state) is step and _state_has_eligible_wp(state, work, feature_dir, status_dir=status_dir, board=board):
                return step.id
    return None


def _held_step_sentinel(
    feature_dir: Path,
    work: MissionWork,
    *,
    status_dir: Path | None,
    board: BoardStatus | None,
) -> str | None:
    """``blocked:<step>_in_progress`` when a Work Package is held where a step's own move took it.

    A package standing in a state a step's move leads into, out of which that step
    declares no move and which its ``completes_when`` does not name, is in the hands of
    that step's performer (a review in progress): nothing can be handed out for it.
    """
    for step in work.steps:
        for _source, target in step.moves:
            if work.holding_step(target) is not step or (step.completes_when is not None and target in step.completes_when):
                continue
            if work.activity(target) is None and _find_first_wp_by_lane(feature_dir, target, status_dir=status_dir, board=board) is not None:
                return f"blocked:{step.id}_in_progress"
    return None


def board_work_step(
    feature_dir: Path,
    progress: dict[str, int | float] | None,
    *,
    status_dir: Path | None = None,
    board: BoardStatus | None = None,
    work: MissionWork | None = None,
) -> str | None:
    """The step whose work the finalized board has to hand out, or ``None`` when it has none.

    This chooses work, never the Mission's position: the run holds the position (S1b-β,
    direction §3.3). ``None`` before the board is finalized (:func:`_board_is_finalized`)
    and once no work is left on any work package (:meth:`MissionWork.finished`).

    The step is :func:`activity_board`'s, read from the Mission's recorded definition
    (``work``; read from ``feature_dir``, the PRIMARY directory, when not given). With
    no activity, a package held mid-step reports ``blocked:<step>_in_progress`` and any
    other unfinished board ``blocked:no_actionable_wp``.

    Lane state comes from ``board`` when given (the preferred form, #7310 FR-008), else from
    ``status_dir`` (or ``feature_dir``).
    """
    if progress is None:
        return None
    total = int(progress.get("total_wps", 0) or 0)
    if total <= 0:
        return None
    if not _board_is_finalized(feature_dir, status_dir=status_dir, board=board):
        return None

    work = work if work is not None else mission_work_at(feature_dir)
    if not work.recorded:
        return None  # Work Package files give a Mission without a lifecycle no Work Packages, so no board (FR-005)
    step = activity_board(feature_dir, work, status_dir=status_dir, board=board)
    if step is not None:
        return step
    held = _held_step_sentinel(feature_dir, work, status_dir=status_dir, board=board)
    if held is not None:
        return held
    if _count_acceptable_endings(feature_dir, status_dir=status_dir, board=board) == total:
        return None
    return "blocked:no_actionable_wp"


def _board_is_finalized(feature_dir: Path, *, status_dir: Path | None = None, board: BoardStatus | None = None) -> bool:
    """Whether ``finalize-tasks`` has given a work package a recorded state; a planning file's name says nothing about it."""
    if not (feature_dir / "tasks").is_dir():
        return False
    snapshots = _board_or_path_snapshots(status_dir if status_dir is not None else feature_dir, board) or {}
    return any(_reduced_wp_lane(state) not in NON_DISPLAY_LANES for state in snapshots.values())


def _reduced_wp_lane(wp_snapshot: Mapping[str, Any] | None) -> str:
    """Return the canonical lane slot from a reduced WP snapshot."""
    if wp_snapshot is None:
        return str(Lane.UNINITIALIZED)
    return str(wp_snapshot.get("lane", Lane.GENESIS))


def _count_acceptable_endings(
    feature_dir: Path,
    *,
    status_dir: Path | None = None,
    board: BoardStatus | None = None,
) -> int:
    """Count WP files whose work reached an acceptable end, by the recorded lifecycle (:func:`is_finished`).

    The reduced states come from ``board`` when given (a board with no log counts nothing,
    as an absent log does in the Path form), else from ``status_dir`` (or ``feature_dir``).
    """
    tasks_dir = feature_dir / "tasks"
    if not tasks_dir.is_dir():
        return 0

    wp_snapshots = _board_or_path_snapshots(status_dir if status_dir is not None else feature_dir, board)
    if wp_snapshots is None:
        return 0

    acceptable_endings = 0
    for wp_file in sorted(tasks_dir.glob(TASKS_GLOB)):
        wp_match = re.match(r"(WP\d+)", wp_file.stem)
        wp_id = wp_match.group(1) if wp_match else wp_file.stem
        wp_snapshot = wp_snapshots.get(wp_id)
        if is_finished(wp_snapshot):
            acceptable_endings += 1
    return acceptable_endings


def _board_or_path_snapshots(lane_read_dir: Path, board: BoardStatus | None) -> Mapping[str, Mapping[str, Any]] | None:
    """The reduced WP states, or ``None`` when there is no status log (both forms)."""
    if board is not None:
        return board.wp_states
    try:
        snapshots: Mapping[str, Mapping[str, Any]] = get_all_wp_snapshots(lane_read_dir)
    except CanonicalStatusNotFoundError:
        return None
    return snapshots


def _prompt_exists(path: str) -> bool:
    """Production ``prompt_exists`` port for :func:`runtime_bridge_cores.step_or_blocked`.

    Mirrors ``Decision.__post_init__``'s own check (``decision.py:129``)
    exactly (``Path(prompt).is_file()``) — the injected predicate and the
    dataclass invariant agree on what "resolves on disk" means.
    """
    return Path(path).is_file()


def _materialize_decision(
    envelope: _cores.DecisionEnvelope,
    guard_failures: list[str] | None = None,
) -> Decision:
    """Thin residual wrapper around :func:`runtime_bridge_cores.step_or_blocked`
    supplying the production ``prompt_exists`` port (FR-011)."""
    return _cores.step_or_blocked(envelope, guard_failures, prompt_exists=_prompt_exists)


# (action, wp_id, workspace_path, blocked_reason) -- the tuple
# :func:`_wp_iteration_action` returns.
_WpIterationResolution = tuple[str | None, str | None, str | None, str | None]


#: Reused across both #2947 short-circuit branches (S1192 — repeated literal).
_MERGED_MISSION_DONE_REASON = "All work packages are done"


def _merged_mission_short_circuit(
    *,
    repo_root: Path,
    mission_slug: str,
    agent: str | None,
    now: str,
    terminal_kind: str,
    owned: OwnedCheckout | None = None,
) -> Decision | None:
    """Committed-authority pre-check (#2947, D8/D9/D13/F5) shared by BOTH
    ``next`` entry points, called BEFORE either selects a workspace or starts
    a run.

    Consumes WP01's :func:`committed_authority.mission_terminal_verdict` —
    the PRIMARY-surface authority (never the coordination checkout) — so a
    merged mission is recognized from committed truth instead of a stale/
    artifact-missing coordination workspace fabricating an unstarted run
    (D9). ``mission_type`` is resolved off the same PRIMARY surface
    (:func:`runtime_bridge_identity._primary_runtime_feature_dir`) — never via workspace selection.

    ``terminal_kind`` lets the two callers diverge on the ONE dimension D13
    requires: :func:`decide_next_via_runtime` passes ``DecisionKind.terminal``
    (matching issue #2947's ``--result success`` repro, and creating NO run
    since this returns before workspace selection / ``get_or_start_run``);
    :func:`query_current_state` passes ``DecisionKind.query`` (query mode is
    structurally ``kind: query`` only — mirrors the finalized-override
    ``mission_state="done"`` precedent, :func:`_build_finalized_override_
    query_decision`). A ``blocked_conflict`` verdict honors the same mode
    split: advancing mode emits ``kind: blocked`` (an actionable blocked
    decision), while query mode emits ``kind: query`` with
    ``mission_state="blocked"`` — preserving the query-mode ``is_query`` /
    ``kind: query`` invariant and matching the finalized-override ``blocked:``
    precedent (never ``kind: blocked`` from a read-only query).

    A Mission an operator cancelled is answered here too, with the refusal every other
    door gives (``MISSION_CANCELLED``), in the same two modes as ``blocked_conflict``.

    F5 invariant: returns ``None`` for verdict ``"none"`` so the caller's
    existing behavior is BYTE-IDENTICAL to today (protects the many
    in-flight query/decide fixtures) — the only two verdicts this function
    ever materializes a ``Decision`` for are ``"terminal"`` and
    ``"blocked_conflict"``.

    #3829 item 1: the ``"none"`` fall-through also covers the
    handle-form errors ``mission_terminal_verdict`` declines on
    (traversal-unsafe / ambiguous handles) — the raw path-guard
    ``ValueError`` those handles used to raise FROM THIS SHORT-CIRCUIT
    pre-empted the caller's own typed classification
    (``resolve_handle_to_read_path`` → ``MissionNotFoundError`` /
    read-path code); declining restores the pre-#3825 error shapes
    byte-for-byte.
    """
    from runtime.next.committed_authority import cancelled_refusal, mission_terminal_verdict, primary_surface_dir

    cancelled = cancelled_refusal(repo_root, mission_slug, owned)
    verdict = mission_terminal_verdict(repo_root, mission_slug, owned)
    if verdict == "none" and cancelled is None:
        return None

    mission_type = get_mission_type(primary_surface_dir(repo_root, mission_slug, owned))
    blocked_kind = DecisionKind.query if terminal_kind == DecisionKind.query else DecisionKind.blocked
    if cancelled is not None:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=blocked_kind,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state="blocked",
                timestamp=now,
                reason=cancelled,
            )
        )
    if verdict == "terminal":
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=terminal_kind,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state="done",
                timestamp=now,
                reason=_MERGED_MISSION_DONE_REASON,
            )
        )
    # blocked_conflict — honor the mode: query mode keeps the structural
    # ``kind: query`` invariant (``mission_state="blocked"``, mirroring the
    # finalized-override ``blocked:`` precedent), advancing mode emits an
    # actionable ``kind: blocked``. Field set mirrors the inline blocked
    # emissions; no invented payload shape. The reason carries an operator
    # remediation affordance (#3829 item 2): the fail-closed block is
    # correct, but it previously named no recovery command — an operator
    # seeing ``kind: blocked`` indefinitely had no pointer to the board that
    # shows the straggling WP or to the move-task that resolves it.
    return _materialize_decision(
        _cores.DecisionEnvelope(
            kind=blocked_kind,
            agent=agent,
            mission_slug=mission_slug,
            mission=mission_type,
            mission_state="blocked",
            timestamp=now,
            reason=(
                "Merged mission has committed work packages that are not an "
                "acceptable ending (conflict). Inspect the committed board with "
                f"'spec-kitty agent tasks status --mission {mission_slug}' and "
                "resolve the straggling work package(s) with "
                f"'spec-kitty agent tasks move-task <wp> --to <state> --mission {mission_slug}'."
            ),
        )
    )


# advancing-next-board-unification-01M3BGQ0 (#4980, #4975) — the single
# board-authority-backed WP-iteration action selector (NFR-002 / CT-7).
#
# It picks the work to hand out from the same board query mode previews
# (:func:`board_work_step`) and the same per-step work-package resolution
# (``preview_claimable_wp`` for the step that claims; the canonical
# ``_find_first_wp_by_lane`` for any other: C-003). ``_build_wp_iteration_decision``
# and ``_map_wp_step_decision`` both route through it instead of the bare
# ``_state_to_action`` call that #4980/#4975 are two faces of. It never moves the
# Mission's position.
@dataclasses.dataclass(frozen=True)
class _WpBoardAction:
    """Result of the single board-authority WP-iteration action selector.

    Exactly one of three shapes:

    * **dispatch** — ``action``/``wp_id``/``workspace_path`` set,
      ``blocked_reason`` ``None``.
    * **blocked floor** — ``blocked_reason`` set (a CT-4 runnable recovery
      command embedded in backticks), ``action``/``wp_id``/``workspace_path``
      ``None``.
    * **decline** — every field ``None``. The board authority has no
      work to hand out (pre-finalize bootstrap, or every work package has reached
      an acceptable ending: leaving the step is owned by the leave-step boolean,
      not this selector). The caller falls back to :func:`_state_to_action`
      unchanged (FR-006).
    """

    board_step: str | None
    action: str | None
    wp_id: str | None
    workspace_path: str | None
    blocked_reason: str | None


_WP_BOARD_DECLINE = _WpBoardAction(board_step=None, action=None, wp_id=None, workspace_path=None, blocked_reason=None)


@dataclasses.dataclass(frozen=True)
class StatusBoardRead:
    """One status read door answer and its board (#7539, NFR-002 per decision).

    The advancing bootstrap reads the door once, after the decision-log wrap, and carries this
    on ``DecideNextContext`` to every board reader of the same decision. A caller that builds a
    decision without the bootstrap passes nothing and the board selector reads the door itself.
    Package-public: ``runtime_bridge`` and ``runtime_bridge_engine`` carry it too.
    """

    surface: StatusReadSurface
    board: BoardStatus


def _inspect_board_recovery_command(mission_slug: str) -> str:
    """CT-4's runnable recovery command for the generic 'inspect the board'
    blocked arms (``no_actionable_wp`` / ``review_in_progress`` / a
    claimable-WP race)."""
    return f"spec-kitty agent tasks status --mission {mission_slug}"


def _wp_blocked_action(board_step: str | None, reason: str) -> _WpBoardAction:
    return _WpBoardAction(board_step=board_step, action=None, wp_id=None, workspace_path=None, blocked_reason=reason)


def _wp_task_surface_error(
    task_board_dir: Path,
    status_dir: Path | None,
    mission_slug: str,
    *,
    board: BoardStatus | None = None,
    work: MissionWork | None = None,
) -> str | None:
    """Return the canonical task-read error for any WP present in status state.

    Validate done WPs too: progress totals and terminal counts are derived
    from primary task files, so skipping a missing done task could erase it
    from the board and make the remaining tasks appear complete. Canceled WPs
    are skipped: canceling is the recorded way to retire a work package whose
    task file was removed on purpose, and a canceled WP never counts toward
    completion (:meth:`MissionWork.abandoned_states`). Nor does one an operator discontinued.

    Lanes come from ``board`` when given, else from ``status_dir``.
    """
    from runtime.next.prompt_builder import read_wp_task

    wp_lanes = _surface_error_lanes(status_dir, board)
    if wp_lanes is None:
        return None

    tasks_dir = task_board_dir / "tasks"
    abandoned = (work if work is not None else mission_work_at(task_board_dir)).abandoned_states()
    discontinued = discontinued_wps(status_dir if status_dir is not None else task_board_dir, board)
    for wp_id, lane in sorted(wp_lanes.items()):
        if lane in abandoned or wp_id in discontinued:
            continue
        try:
            read_wp_task(tasks_dir, wp_id, mission_slug)
        except (FileNotFoundError, ValueError) as exc:
            return str(exc)
    return None


def _surface_error_lanes(status_dir: Path | None, board: BoardStatus | None) -> Mapping[str, str] | None:
    """The lane map ``_wp_task_surface_error`` checks, or ``None`` when there is no status log."""
    from specify_cli.status import get_all_wp_lanes

    if board is not None:
        return board.lanes
    if status_dir is None:
        raise ValueError("_wp_task_surface_error needs status_dir or board")
    try:
        lanes: Mapping[str, str] = get_all_wp_lanes(status_dir)
    except CanonicalStatusNotFoundError:
        return None
    return lanes


def _wp_dispatch_action(board_step: str, action: str, wp_id: str, workspace_path: str) -> _WpBoardAction:
    return _WpBoardAction(board_step=board_step, action=action, wp_id=wp_id, workspace_path=workspace_path, blocked_reason=None)


def _resolve_wp_board_step_action(
    step: StepWork,
    work: MissionWork,
    mission_slug: str,
    repo_root: Path,
    task_board_dir: Path,
    status_dir: Path | None,
    *,
    owned: OwnedCheckout | None = None,
    board: BoardStatus | None = None,
) -> _WpBoardAction:
    """The board step's Work Package: the first one standing in one of ``step``'s entry states (D3).

    Entry states (:meth:`StepWork.entry_states`) are where a package enters the step, and
    those its verb begins from are handed out (:meth:`MissionWork.handout_states`); a
    package the step's own move took further is held by whoever made it and is never
    handed out again (FR-012a). A package in the lifecycle's initial state is resolved
    through ``preview_claimable_wp``, the dependency-aware authority query mode uses
    (CT-3 / FR-003), and any other through the canonical ``_find_first_wp_by_lane``
    reader (C-003: no further lane reader is minted). With none, the board blocks: FR-005
    forbids a WP-less ``kind=step`` dispatch.
    """
    from runtime.next.discovery import preview_claimable_wp
    from specify_cli.workspace.context import resolve_workspace_for_wp

    claim_reason: str | None = None
    for state in work.handout_states(step):
        if state == work.initial:
            preview = preview_claimable_wp(task_board_dir, status_dir=status_dir, board=board)
            wp_id = preview.wp_id
            if wp_id is None:
                claim_reason = preview.selection_reason or "no claimable work package"
        else:
            wp_id = _find_first_wp_by_lane(task_board_dir, state, status_dir=status_dir, board=board)
        if wp_id is not None:
            workspace_path = str(resolve_workspace_for_wp(repo_root, mission_slug, wp_id, owned=owned).worktree_path)
            return _wp_dispatch_action(step.id, step.id, wp_id, workspace_path)
    if claim_reason is not None:
        return _wp_blocked_action(step.id, f"{claim_reason}. Inspect the board: `{_inspect_board_recovery_command(mission_slug)}`.")
    held = _held_by_step(step, work, mission_slug, task_board_dir, status_dir=status_dir, board=board)
    if held is not None:
        return held
    # A race between the board's own probe and this re-read: never a WP-less dispatch
    # (FR-005); fall to the blocked floor.
    return _wp_blocked_action(
        step.id,
        f"Board reported a work package for step {step.id!r} but none was found on re-read. Inspect the board: `{_inspect_board_recovery_command(mission_slug)}`.",
    )


def _held_by_step(
    step: StepWork,
    work: MissionWork,
    mission_slug: str,
    task_board_dir: Path,
    *,
    status_dir: Path | None,
    board: BoardStatus | None,
) -> _WpBoardAction | None:
    """The step's ``in progress`` answer when its only packages are ones its own moves took further.

    A package standing in a state the step moves out of but did not enter it from (not an
    entry state: a claim, a start, a start of review led there) and that is still this
    step's activity is held by whoever made that move (FR-012a, state-only in S1). The
    step has nothing to hand out, and the board says so in the words the incumbent used
    for a review in progress, ``No actionable work package (<step> in progress)``, never
    the lost-race text.
    """
    entry = set(step.entry_states())
    for state in step.sources():
        if state in entry or work.activity(state) is not step:
            continue
        if _find_first_wp_by_lane(task_board_dir, state, status_dir=status_dir, board=board) is not None:
            return _wp_blocked_action(
                step.id,
                f"No actionable work package ({step.id} in progress). Inspect the board: `{_inspect_board_recovery_command(mission_slug)}`.",
            )
    return None


def _coord_unreadable_block(mission_slug: str, exc: Exception, next_step: str) -> _WpBoardAction:
    """The named block for a coordination surface the board cannot read (CT-5, #5113).

    ``next_step`` is the exception's own remedy (the single remedy authority,
    ``surface_resolver._compose_next_step`` / the flatten guidance), never re-composed here.
    """
    return _wp_blocked_action(None, f"Coordination surface for mission {mission_slug!r} is not readable ({exc}). {next_step}")


def _status_surface_unreadable_block(mission_slug: str, exc: Exception) -> _WpBoardAction:
    """The one named block for a status source the board cannot read (resolve or read time)."""
    return _wp_blocked_action(None, f"Status surface for mission {mission_slug!r} is not readable: {exc}")


def _board_status_or_block(mission_slug: str, surface: StatusReadSurface) -> BoardStatus | _WpBoardAction:
    """Read the board from the door's surface, or the named block when the status read is refused.

    The block is the door's own (:func:`_board_surface`), never a traceback out of ``decide_next``.
    """
    from runtime.next.board_status import board_status_from_surface
    from specify_cli.status import StoreError

    try:
        return board_status_from_surface(surface)
    except StoreError as exc:
        return _status_surface_unreadable_block(mission_slug, exc)


def _read_board_surface(mission_slug: str, repo_root: Path, owned: OwnedCheckout | None) -> StatusReadSurface | _WpBoardAction:
    """The board's own door read (no bootstrap read carried), or the block/decline for its error."""
    from specify_cli.coordination.surface_resolver import CoordinationBranchDeleted, WorktreeRegistryUnavailable
    from mission_runtime import StatusReadPathNotFound
    from specify_cli.status import resolve_status_read

    try:
        return resolve_status_read(repo_root, mission_slug, owned=owned)
    except CoordinationBranchDeleted as exc:
        return _coord_unreadable_block(mission_slug, exc, exc.next_step)
    except WorktreeRegistryUnavailable as exc:
        return _status_surface_unreadable_block(mission_slug, exc)
    except (StatusReadPathNotFound, FileNotFoundError):
        return _WP_BOARD_DECLINE


def _board_surface(
    mission_slug: str,
    repo_root: Path,
    owned: OwnedCheckout | None,
    status_read: StatusBoardRead | None = None,
) -> StatusReadSurface | _WpBoardAction:
    """The board's status surface (#7310 FR-008), or say why the board stops.

    The surface is *status_read*'s when the bootstrap carried one (#7539), else one door read
    of its own (:func:`_read_board_surface`).

    * A deleted coordination branch keeps today's flatten block (its own ``next_step``).
    * A refused status read or an unreadable worktree registry is a named block, never a traceback.
    * A Mission the door cannot find declines, as the old ``ActionContextError`` arm did.
    * An unmaterialized coordination worktree keeps today's "materialize it" block (FR-002),
      decided from the door's own fact, not from a placement-seam raise; an empty worktree
      reads the committed branch and dispatches from its lanes (#7507).
    * An owned checkout whose coordination workspace is not materialized (a ref source) declines: dispatch never runs from a missing owned
      workspace (FR-006); bootstrap owns the typed refusal.
    """
    from specify_cli.status import StatusReadSource

    surface = status_read.surface if status_read is not None else _read_board_surface(mission_slug, repo_root, owned)
    if isinstance(surface, _WpBoardAction):
        return surface
    if owned is not None and surface.source is StatusReadSource.COORD_BRANCH_REF:
        return _WP_BOARD_DECLINE
    refusal = surface.unmaterialized_refusal()
    if refusal is not None:
        return _coord_unreadable_block(mission_slug, refusal, refusal.next_step)
    return surface


def _board_step_action(
    board_step: str | None,
    *,
    mission_slug: str,
    repo_root: Path,
    task_board_dir: Path,
    board: BoardStatus,
    owned: OwnedCheckout | None,
    work: MissionWork | None = None,
) -> _WpBoardAction:
    """Turn the finalized board's step into the selector's action (dispatch, block or decline).

    ``work`` is the Mission's step reading (read from ``task_board_dir`` when not given).
    A board with no work to hand out, and a step that declares no moves, decline.
    """
    if board_step is None:
        return _WP_BOARD_DECLINE
    if board_step.startswith("blocked:"):
        sentinel = board_step.split(":", 1)[1]
        return _wp_blocked_action(
            board_step,
            f"No actionable work package ({sentinel.replace('_', ' ')}). Inspect the board: `{_inspect_board_recovery_command(mission_slug)}`.",
        )
    work = work if work is not None else mission_work_at(task_board_dir)
    step = work.step(board_step)
    if step is None or not step.moves_work_packages:
        return _WP_BOARD_DECLINE  # forward-compat: a step that moves no work package declines rather than guesses
    return _resolve_wp_board_step_action(step, work, mission_slug, repo_root, task_board_dir, None, owned=owned, board=board)


@dataclasses.dataclass(frozen=True)
class _BoardWork:
    """The step whose work the board hands out, plus the board it was read from.

    ``board_step`` is :func:`board_work_step`'s answer. ``task_board_dir`` and ``board`` let a caller turn the step into an
    action (:func:`_board_step_action`) without a second door read.
    """

    board_step: str | None
    task_board_dir: Path
    board: BoardStatus


def _resolve_board_work(
    *,
    mission_slug: str,
    repo_root: Path,
    owned: OwnedCheckout | None = None,
    status_read: StatusBoardRead | None = None,
) -> _BoardWork | _WpBoardAction:
    """The board-step accessor: the shared prefix of :func:`_resolve_wp_board_action`.

    Surface -> mission context -> task board dir -> board -> task-surface error -> progress ->
    :func:`board_work_step`. Returns the step with its board, or the
    selector's own block/decline when the board cannot answer. It never resolves a WP's
    workspace, so a caller that only needs the step pays for no dispatch resolution.
    ``status_read`` is the advancing bootstrap's one door read (#7539).
    """
    from mission_runtime import ActionContextError, MissionArtifactKind, mission_context_for

    surface = _board_surface(mission_slug, repo_root, owned, status_read)
    if isinstance(surface, _WpBoardAction):
        return surface
    try:
        mission_context = mission_context_for(repo_root, mission_slug, owned=owned)
    except ActionContextError:
        # Mission context genuinely cannot be resolved -- decline and let the
        # caller's FR-006 fallback (_state_to_action) produce whatever it
        # would have produced pre-fix; bootstrap already succeeded, so this
        # is not expected on a live advancing call.
        return _WP_BOARD_DECLINE

    task_board_dir = mission_context.artifact(MissionArtifactKind.WORK_PACKAGE_TASK).read_dir
    board = status_read.board if status_read is not None else _board_status_or_block(mission_slug, surface)
    if isinstance(board, _WpBoardAction):
        return board
    work = mission_work_for(repo_root, mission_slug, task_board_dir, owned=owned)
    task_error = _wp_task_surface_error(task_board_dir, None, mission_slug, board=board, work=work)
    if task_error is not None:
        return _wp_blocked_action(None, task_error)

    progress = _compute_wp_progress(task_board_dir, board=board)
    board_step = board_work_step(task_board_dir, progress, board=board, work=work)
    return _BoardWork(board_step=board_step, task_board_dir=task_board_dir, board=board)


def _busy_states(step: StepWork, work: MissionWork) -> tuple[str, ...]:
    """The states whose Work Package a board step that cannot dispatch is waiting on (FR-016).

    The states the step's own moves took a package into (held by their performer), then
    its entry states other than the lifecycle's initial one: never a claimable package.
    """
    entry = step.entry_states()
    held = tuple(state for state in step.sources() if state not in entry)
    return held + tuple(state for state in entry if state != work.initial)


def _board_step_busy_wp(board_step: str, task_board_dir: Path, board: BoardStatus, work: MissionWork | None = None) -> tuple[str, str] | None:
    """The ``(wp_id, lane)`` a board step that cannot dispatch is waiting on, or ``None`` (FR-016).

    Reads the lanes through the canonical ``_find_first_wp_by_lane`` reader (C-003: no new
    lane reader) over the board already read. A step that moves no work package waits on none.
    """
    work = work if work is not None else mission_work_at(task_board_dir)
    step = work.step(board_step)
    if step is None or not step.moves_work_packages:
        return None
    for lane in _busy_states(step, work):
        wp_id = _find_first_wp_by_lane(task_board_dir, lane, board=board)
        if wp_id is not None:
            return wp_id, lane
    return None


def resume_verb(board_step: str, work: MissionWork) -> str:
    """The ``agent action`` verb that resumes a Work Package of ``board_step`` (plan D5).

    The CLI verbs stay ``implement`` and ``review``: ``implement`` for the step that
    claims Work Packages (its moves leave the lifecycle's initial state), ``review`` for
    any other step that moves them.
    """
    return work.verb(board_step)


def _resolve_wp_board_action(
    *,
    mission_slug: str,
    repo_root: Path,
    owned: OwnedCheckout | None = None,
    status_read: StatusBoardRead | None = None,
) -> _WpBoardAction:
    """The single board-authority-backed WP-iteration action selector
    (NFR-002 / CT-7) both ``_build_wp_iteration_decision`` and
    ``_map_wp_step_decision`` consult instead of the bare ``_state_to_action``
    WP-iteration branches.

    Reads the Mission's status once, through the status read door
    (``resolve_status_read``, #7310 FR-008), into one :class:`BoardStatus` that every
    board helper reads; the PRIMARY ``task_board_dir`` comes from
    ``mission_context_for`` exactly as query mode resolves it (never the bare
    ``feature_dir`` the two callers otherwise hold — that is the #4975 mechanism).
    It computes its OWN ``progress`` from that board (never a caller-supplied,
    potentially coord-blind ``progress``).

    NFR-003 (CT-5): an unmaterialized/deleted coordination surface is turned into a
    *named* blocked reason — never allowed to collapse into the generic
    ``no_actionable_wp`` floor (see :func:`_board_surface`). An EMPTY coordination
    worktree is not refused: the door reads the committed coordination branch, so the
    board dispatches from the real lanes (#7507).

    ``status_read`` is the advancing bootstrap's one door read and board (#7539): when given,
    the selector reads neither the door nor the log again.
    """
    resolved = _resolve_board_work(mission_slug=mission_slug, repo_root=repo_root, owned=owned, status_read=status_read)
    if isinstance(resolved, _WpBoardAction):
        return resolved
    return _board_step_action(
        resolved.board_step,
        mission_slug=mission_slug,
        repo_root=repo_root,
        task_board_dir=resolved.task_board_dir,
        board=resolved.board,
        owned=owned,
    )


def _nothing_left_to_hand_out(
    step_id: str,
    mission_slug: str,
    repo_root: Path,
    *,
    owned: OwnedCheckout | None = None,
    status_read: StatusBoardRead | None = None,
) -> bool:
    """Whether the Mission has work packages and each one completes ``step_id``: the step is confirmed, not performed.

    A Mission with no work package at all is never asked to confirm (#8454 A4): its step stays blocked.
    """
    resolved = _resolve_board_work(mission_slug=mission_slug, repo_root=repo_root, owned=owned, status_read=status_read)
    if isinstance(resolved, _WpBoardAction) or resolved.board_step is not None:
        return False
    step = mission_work_at(resolved.task_board_dir).step(step_id)
    lanes = resolved.board.lanes
    discontinued = discontinued_wps(resolved.task_board_dir, resolved.board)
    standing = [str(lane) for wp_id, lane in lanes.items() if wp_id not in discontinued]
    return step is not None and step.completes_when is not None and bool(lanes) and all(map(step.holds, standing))


def _no_action_reason(
    step_id: str,
    mission_slug: str,
    repo_root: Path,
    *,
    owned: OwnedCheckout | None,
    status_read: StatusBoardRead | None,
) -> str:
    """Why a step that moves work packages hands out nothing: none is finalized yet, or none can be taken up now."""
    resolved = _resolve_board_work(mission_slug=mission_slug, repo_root=repo_root, owned=owned, status_read=status_read)
    if isinstance(resolved, _BoardWork) and not _board_is_finalized(resolved.task_board_dir, board=resolved.board):
        command = _cores.FINALIZE_TASKS_COMMAND.format(mission_slug=mission_slug)
        return f"Step '{step_id}' hands out work packages, and this Mission has none finalized. Write them under tasks/ (WP01-<title>.md, ...), then run: {command}"
    return f"Step '{step_id}' has no work package to hand out. Inspect the board: spec-kitty agent tasks status --mission {mission_slug}"


def _wp_step_prompt(
    step_id: str,
    action: str,
    wp_id: str | None,
    *,
    agent: str,
    mission_slug: str,
    mission_type: str,
    feature_dir: Path,
    repo_root: Path,
    owned: OwnedCheckout | None,
    status_read: StatusBoardRead | None,
) -> tuple[str | None, str | None, str | None]:
    """The prompt of a step that moves work packages: the package's own, or, for a step with none left, the step's own headed by the request to confirm it."""
    if wp_id is None and _nothing_left_to_hand_out(step_id, mission_slug, repo_root, owned=owned, status_read=status_read):
        built = _build_prompt_or_error(step_id, feature_dir, mission_slug, None, agent, repo_root, mission_type, owned=owned)
        if built[0] is not None:
            _add_confirm_note(built[0], step_id, mission_slug, agent, mission_type)
        return built
    return _build_prompt_or_error(action, feature_dir, mission_slug, wp_id, agent, repo_root, mission_type, owned=owned)


def _wp_iteration_action(
    step_id: str,
    mission_slug: str,
    feature_dir: Path,
    repo_root: Path,
    *,
    owned: OwnedCheckout | None = None,
    status_read: StatusBoardRead | None = None,
) -> _WpIterationResolution:
    """Resolve ``(action, wp_id, workspace_path, blocked_reason)`` for a WP-iteration step through the single board
    authority (NFR-002 / CT-7), falling back to :func:`_state_to_action`
    only when the board authority has no finalized-board opinion yet
    (FR-006 — bootstrap / pre-finalize behavior preserved byte-for-byte).

    ``blocked_reason`` non-``None`` means the caller MUST emit
    ``kind=blocked`` with this reason instead of a step dispatch (CT-4/CT-5)
    — a board ``blocked:*`` sentinel or a coord-read fail-closed error.

    The position is always ``step_id``, the step the run issued: the board may hand out
    another step's work (a review the next claim depends on, a rejected package to rework),
    which ``action`` names, and never moves the Mission to that step (direction §3.3).
    """
    board = _resolve_wp_board_action(mission_slug=mission_slug, repo_root=repo_root, owned=owned, status_read=status_read)
    if board.blocked_reason is not None:
        return None, None, None, board.blocked_reason
    if board.action is not None:
        return board.action, board.wp_id, board.workspace_path, None
    action, wp_id, workspace_path = _state_to_action(step_id, mission_slug, feature_dir, repo_root, owned=owned)
    if action is None and _nothing_left_to_hand_out(step_id, mission_slug, repo_root, owned=owned, status_read=status_read):
        action = step_id
    return action, wp_id, workspace_path, None


def _build_wp_iteration_decision(
    step_id: str,
    agent: str,
    mission_slug: str,
    mission_type: str,
    feature_dir: Path,
    repo_root: Path,
    timestamp: str,
    progress: dict[str, Any] | None,
    origin: dict[str, Any],
    run_ref: MissionRunRef,
    guard_failures: list[str] | None = None,
    owned: OwnedCheckout | None = None,
    status_read: StatusBoardRead | None = None,
) -> Decision:
    """Build a Decision for WP iteration within a step — routed through the
    single board-authority selector (NFR-002 / CT-7); see
    :func:`_wp_iteration_action`."""
    action, wp_id, workspace_path, blocked_reason = _wp_iteration_action(
        step_id,
        mission_slug,
        feature_dir,
        repo_root,
        owned=owned,
        status_read=status_read,
    )

    if blocked_reason is not None:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=DecisionKind.blocked,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state=step_id,
                timestamp=timestamp,
                reason=blocked_reason,
                progress=progress,
                origin=origin,
                run_id=run_ref.run_id,
                step_id=step_id,
            ),
            guard_failures or [],
        )

    if action is None:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=DecisionKind.blocked,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state=step_id,
                timestamp=timestamp,
                reason=_no_action_reason(step_id, mission_slug, repo_root, owned=owned, status_read=status_read),
                progress=progress,
                origin=origin,
                run_id=run_ref.run_id,
                step_id=step_id,
            ),
            guard_failures or [],
        )

    prompt_file, prompt_error, prompt_error_code = _wp_step_prompt(
        step_id,
        action,
        wp_id,
        agent=agent,
        mission_slug=mission_slug,
        mission_type=mission_type,
        feature_dir=feature_dir,
        repo_root=repo_root,
        owned=owned,
        status_read=status_read,
    )
    # WP06 (FR-006/FR-013) / WP07 (FR-011): step_or_blocked never issues
    # kind=step with an unresolvable prompt_file; see the analogous note in
    # decide_next_via_runtime for why the shared core's hard-coded
    # "prompt_file_not_resolvable" literal is safe for the
    # resolved-but-vanished-by-construction-time race.
    return _materialize_decision(
        _cores.DecisionEnvelope(
            kind=DecisionKind.step,
            agent=agent,
            mission_slug=mission_slug,
            mission=mission_type,
            mission_state=step_id,
            timestamp=timestamp,
            reason=prompt_error or "no_prompt_template",
            action=action,
            wp_id=wp_id,
            workspace_path=workspace_path,
            prompt_file=prompt_file,
            progress=progress,
            origin=origin,
            run_id=run_ref.run_id,
            step_id=step_id,
            error_code=prompt_error_code,
        ),
        guard_failures or [],
    )


def _map_wp_step_decision(
    *,
    step_id: str,
    agent: str,
    mission_slug: str,
    mission_type: str,
    repo_root: Path,
    feature_dir: Path,
    timestamp: str,
    progress: dict[str, Any] | None,
    origin: dict[str, Any],
    run_id: str | None,
    owned: OwnedCheckout | None = None,
    wp_resolution: _WpIterationResolution | None = None,
    status_read: StatusBoardRead | None = None,
) -> Decision:
    """WP-iteration branch of the ``kind="step"`` mapping (#2531 WP07/T026),
    now routed through the single board-authority selector (NFR-002 / CT-7)
    — see :func:`_wp_iteration_action`. Reached from the
    DAG-advance path (``_map_runtime_decision`` / ``_dn_decision_
    materialize``) whenever the engine just issued a fresh WP-iteration
    step (#4975: the coord implement-dispatch face).

    ``wp_resolution`` is the resolution ``_dn_decision_materialize`` already
    computed BEFORE persisting the advance (T061 step 3); when given, the
    workspace is not resolved a second time."""
    action, wp_id, workspace_path, blocked_reason = (
        wp_resolution
        if wp_resolution is not None
        else _wp_iteration_action(
            step_id,
            mission_slug,
            feature_dir,
            repo_root,
            owned=owned,
            status_read=status_read,
        )
    )
    if blocked_reason is not None:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=DecisionKind.blocked,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state=step_id,
                timestamp=timestamp,
                reason=blocked_reason,
                progress=progress,
                origin=origin,
                run_id=run_id,
                step_id=step_id,
            )
        )
    if action is None:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=DecisionKind.blocked,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state=step_id,
                timestamp=timestamp,
                reason=_no_action_reason(step_id, mission_slug, repo_root, owned=owned, status_read=status_read),
                progress=progress,
                origin=origin,
                run_id=run_id,
                step_id=step_id,
            )
        )
    prompt_file, prompt_error, prompt_error_code = _wp_step_prompt(
        step_id,
        action,
        wp_id,
        agent=agent,
        mission_slug=mission_slug,
        mission_type=mission_type,
        feature_dir=feature_dir,
        repo_root=repo_root,
        owned=owned,
        status_read=status_read,
    )
    return _materialize_decision(
        _cores.DecisionEnvelope(
            kind=DecisionKind.step,
            agent=agent,
            mission_slug=mission_slug,
            mission=mission_type,
            mission_state=step_id,
            timestamp=timestamp,
            reason=prompt_error or "prompt_file_not_resolvable",
            action=action,
            wp_id=wp_id,
            workspace_path=workspace_path,
            prompt_file=prompt_file,
            progress=progress,
            origin=origin,
            run_id=run_id,
            step_id=step_id,
            error_code=prompt_error_code,
        )
    )


def _map_non_wp_step_decision(
    *,
    step_id: str | None,
    agent: str,
    mission_slug: str,
    mission_type: str,
    repo_root: Path,
    feature_dir: Path,
    timestamp: str,
    progress: dict[str, Any] | None,
    origin: dict[str, Any],
    run_id: str | None,
    owned: OwnedCheckout | None = None,
) -> Decision:
    """Non-WP branch of the ``kind="step"`` mapping (#2531 WP07/T026).

    Extracted verbatim from ``_map_runtime_decision``'s former non-WP
    triad — template-resolution via ``_state_to_action`` +
    ``_build_prompt_or_error``, collapsed via ``step_or_blocked``."""
    action, wp_id, workspace_path = _state_to_action(
        step_id or _UNKNOWN,
        mission_slug,
        feature_dir,
        repo_root,
        owned=owned,
    )
    prompt_file: str | None = None
    prompt_error: str | None = None
    prompt_error_code: str | None = None
    if action or step_id:
        prompt_file, prompt_error, prompt_error_code = _build_prompt_or_error(
            action or step_id or _UNKNOWN,
            feature_dir,
            mission_slug,
            wp_id,
            agent,
            repo_root,
            mission_type,
            owned=owned,
        )
    else:
        prompt_error = "no action and no step_id; cannot resolve prompt"
    return _materialize_decision(
        _cores.DecisionEnvelope(
            kind=DecisionKind.step,
            agent=agent,
            mission_slug=mission_slug,
            mission=mission_type,
            mission_state=step_id or _UNKNOWN,
            timestamp=timestamp,
            reason=prompt_error or "no_prompt_template",
            action=action or step_id,
            wp_id=wp_id,
            workspace_path=workspace_path,
            prompt_file=prompt_file,
            progress=progress,
            origin=origin,
            run_id=run_id,
            step_id=step_id,
            error_code=prompt_error_code,
        )
    )


def _map_runtime_decision(
    decision: NextDecision,
    agent: str,
    mission_slug: str,
    mission_type: str,
    repo_root: Path,
    feature_dir: Path,
    timestamp: str,
    progress: dict[str, Any] | None,
    origin: dict[str, Any],
    *,
    owned: OwnedCheckout | None = None,
    wp_resolution: _WpIterationResolution | None = None,
    status_read: StatusBoardRead | None = None,
) -> Decision:
    """Convert runtime NextDecision to CLI Decision dataclass.

    Exit-code contract (FR-008):
    - ``kind="terminal"`` → ``DecisionKind.terminal`` → ``next_cmd`` exits 0
    - ``kind="blocked"``  → ``DecisionKind.blocked``  → ``next_cmd`` exits 1
    - ``kind="step"``     → ``DecisionKind.step``     → ``next_cmd`` exits 0

    ``next_cmd.py`` maps the kind to exit code; this function must not change
    the kind semantics. Verified by:
    - ``tests/next/test_next_command_integration.py::TestNextCommandCLI::test_terminal_state_exit_code_zero``
    - ``tests/next/test_next_command_integration.py::TestNextCommandCLI::test_blocked_result_exit_code``

    #2531 WP07/T026: every branch now builds a
    :class:`runtime_bridge_cores.DecisionEnvelope` and materializes it via
    :func:`runtime_bridge_cores.step_or_blocked` (FR-011); the WP-step and
    non-WP-step branches (the former CC-heaviest part of this function) are
    extracted to :func:`_map_wp_step_decision` / :func:`_map_non_wp_step_
    decision` so this dispatcher stays a flat kind-lookup.
    """
    step_id = decision.step_id
    run_id = decision.run_id

    if decision.kind == DecisionKind.terminal:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=DecisionKind.terminal,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state="done",
                timestamp=timestamp,
                reason=decision.reason or "Mission complete",
                progress=progress,
                origin=origin,
                run_id=run_id,
                step_id=step_id,
            )
        )

    if decision.kind == DecisionKind.blocked:
        return _materialize_decision(
            _cores.DecisionEnvelope(
                kind=DecisionKind.blocked,
                agent=agent,
                mission_slug=mission_slug,
                mission=mission_type,
                mission_state=step_id or _UNKNOWN,
                timestamp=timestamp,
                reason=decision.reason,
                progress=progress,
                origin=origin,
                run_id=run_id,
                step_id=step_id,
                error_code=decision.error_code,
            )
        )

    # kind == "step": a step that declares work_package_moves hands out a Work Package (D3).
    if step_id and _is_wp_iteration_step(step_id, mission_work_for(repo_root, mission_slug, feature_dir, owned=owned)):
        return _map_wp_step_decision(
            step_id=step_id,
            agent=agent,
            mission_slug=mission_slug,
            mission_type=mission_type,
            repo_root=repo_root,
            feature_dir=feature_dir,
            timestamp=timestamp,
            progress=progress,
            origin=origin,
            run_id=run_id,
            owned=owned,
            wp_resolution=wp_resolution,
            status_read=status_read,
        )

    return _map_non_wp_step_decision(
        step_id=step_id,
        agent=agent,
        mission_slug=mission_slug,
        mission_type=mission_type,
        repo_root=repo_root,
        feature_dir=feature_dir,
        timestamp=timestamp,
        progress=progress,
        origin=origin,
        run_id=run_id,
        owned=owned,
    )
