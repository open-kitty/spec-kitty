"""The ``definition`` every Events 13 row carries, built from the Mission's recorded definition.

Events 13 requires every row to name the definition it was made under (``contracts/mission-write``;
Mission research R-2, as agreed with the Events session):

* ``definition_ref`` is the Mission Type id (``definition.id``), as Core recorded it at create;
* ``revision`` is ``sha256:<digest>`` of the recorded definition, the fingerprint
  :func:`runtime.next.mission_definition.frozen_definition` verifies;
* ``lifecycle_id`` is the recorded work-package lifecycle's id. A work-package row requires it
  (``DefinitionReference``); a Mission-level row names it only when the definition declares one
  (``MissionDefinitionReference``).

A Mission-level row of a Mission with no executable definition carries a declared marker instead
(``DefinitionMarker``: ``ungoverned`` or ``user-defined``). Which marker applies is the writer's
decision; this module does not guess it.

These are the only builders of the reference: a writer asks here, never assembles one itself. A
definition that cannot name what a row needs is refused by name before anything is sent.
"""

from __future__ import annotations

import enum
from typing import TYPE_CHECKING

from specify_cli.core.errors import StructuredError

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import DefinitionReference, MissionDefinition as RowMissionDefinition

    from runtime.next.mission_definition import MissionDefinition

__all__ = ["DefinitionMarkerKind", "RowDefinitionRefused", "mission_row_definition", "revision_of", "work_package_row_definition"]

#: The prefix of a revision as Core writes it (the contract's ``sha256:<hex>``).
REVISION_PREFIX = "sha256:"


class DefinitionMarkerKind(enum.StrEnum):
    """Why a Mission-level row has no executable definition (the contract's closed ``marker`` enum)."""

    UNGOVERNED = "ungoverned"
    USER_DEFINED = "user-defined"


class RowDefinitionRefused(StructuredError):
    """The recorded definition cannot name what a row must carry; nothing was sent."""

    #: The Mission recorded a definition without the fingerprint that would be the row's revision.
    NO_FINGERPRINT = "ROW_DEFINITION_NO_FINGERPRINT"
    #: A work-package row was asked for under a definition that declares no work-package lifecycle.
    NO_LIFECYCLE = "ROW_DEFINITION_NO_LIFECYCLE"

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.error_code = code

    def __str__(self) -> str:
        return f"{self.args[0]}\nError code: {self.error_code}."


def revision_of(definition: MissionDefinition) -> str:
    """The row ``revision`` of a recorded definition: ``sha256:<digest>`` of what ``frozen_definition`` verified."""
    digest = definition.digest.removeprefix(REVISION_PREFIX)
    if not digest:
        raise RowDefinitionRefused(
            RowDefinitionRefused.NO_FINGERPRINT,
            f"the recorded definition {definition.id!r} carries no fingerprint, so no row can name its revision",
        )
    return f"{REVISION_PREFIX}{digest}"


def work_package_row_definition(definition: MissionDefinition) -> DefinitionReference:
    """The ``definition`` of a work-package row (``TransitionRow``, ``AnnotationRow``): all three members required."""
    from openkitty_events_mission_write_client import DefinitionReference

    if definition.lifecycle is None:
        raise RowDefinitionRefused(
            RowDefinitionRefused.NO_LIFECYCLE,
            f"the recorded definition {definition.id!r} declares no work_package_lifecycle, so it has no work-package rows",
        )
    return DefinitionReference(definition_ref=definition.id, lifecycle_id=definition.lifecycle.id, revision=revision_of(definition))


def mission_row_definition(definition: MissionDefinition | None, *, marker: DefinitionMarkerKind | None = None, label: str | None = None) -> RowMissionDefinition:
    """The ``definition`` of a Mission-level row: the recorded definition's reference, or a declared marker.

    With a recorded definition the reference names its lifecycle when it declares one. Without one the
    caller must say which marker applies; passing both, or neither, is a Core defect and raises
    ``ValueError`` (a writer never sends a row whose definition it has not decided).
    """
    from openkitty_events_mission_write_client import DefinitionMarker, MissionDefinitionReference
    from openkitty_events_mission_write_client import MissionDefinition as RowMissionDefinition

    if definition is not None:
        if marker is not None:
            raise ValueError("a Mission with a recorded definition is referenced, not marked")
        lifecycle_id = definition.lifecycle.id if definition.lifecycle is not None else None
        return RowMissionDefinition(MissionDefinitionReference(definition_ref=definition.id, lifecycle_id=lifecycle_id, revision=revision_of(definition)))
    if marker is None:
        raise ValueError("a Mission-level row without a recorded definition needs an explicit marker")
    return RowMissionDefinition(DefinitionMarker(marker=marker.value, label=label))
