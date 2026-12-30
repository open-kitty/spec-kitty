"""The WP-advance guard of the runtime bridge (#2560).

``_should_advance_wp_step`` (with ``_wp_blocks_step``) judges a step's declared
``completes_when`` (plan D4); the bridge's CLI guards, its dependency gate and the
composition seam's composed-action guard consult it. ``_check_cli_guards`` stays in the
bridge: it composes this verdict with io's artifact-presence fact port.

Import rule (pinned by ``tests/runtime/test_runtime_bridge_query_seam_layout.py``):
this module imports ``runtime_bridge_decision_mapping`` and never the bridge, io,
composition or the engine adapter, so io and composition import it at their top level.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from runtime.next.board_status import discontinued_wps
from mission_runtime import OwnedCheckout
from runtime.next import runtime_bridge_decision_mapping as _mapping
from runtime.next.decision import mission_work_at, mission_work_for
from specify_cli.status import Lane, get_wp_lane

if TYPE_CHECKING:
    from runtime.next.board_status import BoardStatus
    from runtime.next.lifecycle_definition import MissionWork, StepWork


def _should_advance_wp_step(
    step_id: str,
    feature_dir: Path,
    *,
    repo_root: Path | None = None,
    mission_slug: str | None = None,
    owned: OwnedCheckout | None = None,
    iterates_work_packages: bool = False,
    work: MissionWork | None = None,
    board: BoardStatus | None = None,
) -> bool:
    """Whether every work package stands in a state ``step_id``'s ``completes_when`` names (plan D4).

    The step comes from ``work`` (the Mission's :class:`MissionWork`; read from its
    recorded definition when not given). A step that declares no ``completes_when``
    gets no rule from Core (D4): it advances. A step's guarded transition is judged
    separately, by the engine when the transition is chosen (WP05).

    ``iterates_work_packages``: the Mission's recorded definition declares the
    work-package steps. A step that moves work packages with none to iterate is never
    advanced (#8454 A4): its issue handed out no action, so a success would record a
    step completed that no performer was given. A step that moves none passes.

    Without ``board`` each WP's state is read from ``feature_dir``: a genuinely-absent
    committed status log raises ``CanonicalStatusNotFoundError`` here, never a silent
    ``False``.

    ``board`` is the advancing decision's one status read (#7539): the lanes come from it, so a
    coordination Mission whose worktree lacks the log is judged by the committed branch
    (#7507). A board without a log keeps the fail-loud path read.

    FR-009 (#3884): when the caller opts in by supplying ``repo_root`` (no
    separate flag, mirroring the #3704 precedent), the ``tasks/`` directory
    this function reads is anchored via ``mission_runtime.placement_seam``'s
    PRIMARY-partition resolution for ``MissionArtifactKind.WORK_PACKAGE_TASK``
    instead of the raw ``feature_dir`` -- a coord-topology mission's
    coordination-worktree ``feature_dir`` never receives ``tasks/WP*.md``
    (a PRIMARY-partition artifact). Any coord-less topology sees no behavior
    change: the anchor resolves to the same directory for both. May raise
    ``MissionSelectorAmbiguous`` for a genuinely ambiguous ``mission_slug``
    handle -- caught at this function's one real call site
    (``_dn_dependency_gate``, FR-010).
    """
    anchor_dir = feature_dir
    if repo_root is not None:
        from mission_runtime import MissionArtifactKind, placement_seam

        # Fail closed on a missing handle rather than silently falling back to
        # ``feature_dir.name`` (#3981): a caller that anchors (``repo_root=``)
        # must name the mission explicitly (C-009).
        if mission_slug is None:
            raise ValueError("_should_advance_wp_step: mission_slug is required when repo_root is supplied (anchoring); feature_dir.name is not a mission handle.")
        anchor_dir = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
    if work is None and repo_root is not None and mission_slug is not None:
        work = mission_work_for(repo_root, mission_slug, anchor_dir, owned=owned)
    elif work is None:
        work = mission_work_at(anchor_dir)
    step = work.step(step_id)
    if step is None or step.completes_when is None:
        return True  # D4: Core adds no completion rule of its own
    moves = step.moves_work_packages

    tasks_dir = anchor_dir / "tasks"
    # A file-based WP count cannot distinguish an empty pre-finalize board
    # from finalized lane state whose canonical task file disappeared. Keep
    # the run in its WP step so the board selector can emit the canonical
    # task-read error instead of advancing through composition.
    anchored = moves and repo_root is not None and mission_slug is not None
    if anchored and _mapping._wp_task_surface_error(anchor_dir, feature_dir, str(mission_slug), board=board, work=work) is not None:
        return False

    wp_files = sorted(tasks_dir.glob(_mapping.TASKS_GLOB)) if tasks_dir.is_dir() else []
    if not wp_files:
        return not (moves and iterates_work_packages)  # no WPs to iterate over

    discontinued = discontinued_wps(feature_dir, board)
    for wp_file in wp_files:
        wp_match = re.match(r"(WP\d+)", wp_file.stem)
        wp_id = wp_match.group(1) if wp_match else wp_file.stem
        if wp_id in discontinued:
            continue
        lane = get_wp_lane(feature_dir, wp_id) if board is None else board.lanes.get(wp_id, Lane.UNINITIALIZED)
        if _wp_blocks_step(step, lane):
            return False

    return True


def _wp_blocks_step(step: StepWork, state: object) -> bool:
    """Whether a WP standing in ``state`` keeps ``step`` from being left (plan D4).

    It does unless the state is one the step's ``completes_when`` names
    (:meth:`StepWork.holds`). An unknown lane, ``uninitialized`` and ``genesis`` are
    never named, so a WP never lifecycled past creation is pending work (FR-004, #3884).
    ``state`` is a lane or a WP state object carrying one (``.lane``). A step that
    declares no ``completes_when`` is blocked by nothing.
    """
    lane = getattr(state, "lane", state)
    return not step.holds(str(lane))


def waits_on_reopened_work(work: MissionWork, step_ids: Iterable[str], task_board_dir: Path, board: BoardStatus) -> bool:
    """Whether a work package was reopened after the run passed the steps that move it.

    True when one of ``step_ids`` moves no work package itself but declares ``completes_when``,
    and that condition does not hold on ``board``. The advance and the query both decide by it.
    """
    waiting = (step for step in map(work.step, step_ids) if step is not None and not step.moves_work_packages and step.completes_when is not None)
    return any(not _should_advance_wp_step(step.id, task_board_dir, work=work, board=board) for step in waiting)
