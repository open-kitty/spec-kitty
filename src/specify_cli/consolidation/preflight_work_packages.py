"""Consolidate's question whether the Mission has Work Packages to land (FR-005, absence means none).

Consolidation records each landed Work Package ``done``, a move only the Mission's recorded
lifecycle can decide. Without this check the question was first asked after the lanes had
landed. One verdict, read by the entry preflight and the ``--dry-run`` forecast, before any
attestation is recorded or any branch moves.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from specify_cli.coordination.types import Refused


def work_package_lifecycle_refusal(main_repo: Path, mission_slug: str, *, target_branch: str | None = None) -> Refused | None:
    """Why the Mission's Work Packages cannot be consolidated, by the code its record gives, or ``None``.

    ``MISSION_HAS_NO_WORK_PACKAGES`` when the recorded definition declares no lifecycle;
    ``MISSION_DEFINITION_NOT_FOUND``, ``MISSION_DEFINITION_ALTERED`` and the other definition codes
    when there is no readable record. A Mission that lands without Work Packages never reaches this
    (``undertaking_landing.lands_without_work_packages``).

    ``None`` also when the Mission's placement cannot be resolved or its ``meta.json`` is not in this
    checkout: the executor asks again once it has restored a missing coordination worktree, and the
    placement seam refuses the rest with its own code. An interrupted run is not exempt:
    its remaining moves need the same lifecycle, and ``--abort`` does not come through here.
    Read-only.
    """
    from mission_runtime import ActionContextError, StatusReadPathNotFound
    from runtime.next.lifecycle_definition import MissionHasNoWorkPackagesError, recorded_work_package_lifecycle
    from runtime.next.mission_definition import MissionDefinitionError
    from specify_cli.acceptance import accept_record_dir
    from specify_cli.coordination.types import Refused

    try:
        mission_dir = accept_record_dir(main_repo, mission_slug)
    except (ActionContextError, StatusReadPathNotFound):
        return None
    if not (mission_dir / "meta.json").is_file():
        return None
    try:
        recorded_work_package_lifecycle(mission_dir)
    except MissionHasNoWorkPackagesError as exc:
        message = str(MissionHasNoWorkPackagesError(exc.mission, "consolidating them"))
        code = exc.error_code
        next_step = (
            f"The Mission has Work Package files or a lanes.json although its definition gives it no Work Packages. A recorded definition "
            f"is never replaced, so land this Mission's branch through a pull request, or remove kitty-specs/{mission_slug}/tasks/WP*.md "
            "and lanes.json when they were written by mistake; it then lands on its own step transitions."
        )
    except MissionDefinitionError as exc:
        code = exc.error_code
        message = str(exc).removeprefix(f"{code}: ")
        next_step = "Restore a readable record of the Mission's definition as the message says, then re-run consolidate."
    else:
        return None
    return Refused(error_code=code, message=message, destination_ref=target_branch or "", next_step=next_step)
