"""The one door check of the commands that act on a Work Package (FR-005, absence means none).

Core holds no work-package lifecycle of its own, so a command that acts on a Work Package
first asks for the Mission's recorded one, before a Work Package is looked up and before
anything is written.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from mission_runtime import ActionContextError

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import RecordedLifecycle


def require_work_package_lifecycle(mission_dir: Path, command: str) -> RecordedLifecycle:
    """The lifecycle recorded in ``mission_dir`` (the Mission's PRIMARY directory), or a refusal of ``command`` by name.

    Raises ``ActionContextError`` carrying the code its message leads with:
    ``MISSION_HAS_NO_WORK_PACKAGES`` for a Mission whose definition declares no lifecycle;
    ``MISSION_DEFINITION_NOT_FOUND`` for one that recorded no definition; the definition
    error's own code for a record that cannot be read or no longer matches its fingerprint;
    ``MISSION_CANCELLED`` for a Mission an operator cancelled. The status write asks that again
    under the Mission's lock, so a cancellation recorded meanwhile still stops the move.
    """
    from runtime.next.lifecycle_definition import MissionHasNoWorkPackagesError, recorded_work_package_lifecycle
    from runtime.next.mission_definition import MissionDefinitionError
    from specify_cli.status import MISSION_CANCELLED_CODE, cancelled_mission_refusal

    try:
        lifecycle = recorded_work_package_lifecycle(mission_dir)
    except MissionHasNoWorkPackagesError as exc:
        raise ActionContextError(exc.error_code, str(MissionHasNoWorkPackagesError(exc.mission, f"`{command}`"))) from exc
    except MissionDefinitionError as exc:
        raise ActionContextError(
            exc.error_code,
            f"[{exc.error_code}] `{command}` refused: the Mission's recorded definition cannot be read. Nothing was written. {exc}",
        ) from exc
    cancelled = cancelled_mission_refusal(mission_dir)
    if cancelled is not None:
        raise ActionContextError(MISSION_CANCELLED_CODE, cancelled)
    return lifecycle
