"""An operator's acts about a work package, read back from the Mission's annotations.

An act is an ``InnerStateChanged`` annotation written by :mod:`specify_cli.coordination.operator_act`:
``delta.note`` holds the reason, ``policy_metadata`` the act's marker, ``authority`` who made it. An
annotation that records no operator authority is not one, whatever its marker says. Pure: no I/O.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Final

from specify_cli.status.lane_head import LANE_HEAD_KEY
from specify_cli.status.models import InnerStateChanged, StatusEvent
from specify_cli.status.wp_window_selector import is_migration_event

__all__ = ["DISCONTINUED_KEY", "OPERATOR", "act_head", "discontinuations", "standing_acts"]

#: The kind of authority an operator's act is made under.
OPERATOR: Final = "operator"
#: ``policy_metadata`` key of a discontinuation: ``True`` stops the work package's work, ``False`` takes it up again.
DISCONTINUED_KEY: Final = "discontinued"


def _acts(annotations: Iterable[InnerStateChanged], key: str) -> Iterable[tuple[InnerStateChanged, object]]:
    """Each operator's act that carries *key*, with its value, in the order given."""
    for annotation in annotations:
        marker = annotation.policy_metadata or {}
        if key in marker and (annotation.authority or {}).get("kind") == OPERATOR:
            yield annotation, marker[key]


def standing_acts(events: Sequence[StatusEvent], annotations: Sequence[InnerStateChanged], key: str, value: object) -> dict[str, InnerStateChanged]:
    """Each work package's newest act marked ``policy_metadata[key] == value`` that nothing later ended.

    A later move ends it, and so does an operator who takes discontinued work up again: work the act
    could not have covered may follow. A migration-written row is no move of the work package (FR-011).
    """
    moves = [(event.wp_id, event.event_id) for event in events if not is_migration_event(event)]
    resumed = [(act.wp_id, act.event_id) for act, marked in _acts(annotations, DISCONTINUED_KEY) if marked is False]
    moved: dict[str, str] = {}
    for wp_id, event_id in (*moves, *resumed):
        moved[wp_id] = max(event_id, moved.get(wp_id, ""))
    return {act.wp_id: act for act, marked in _acts(annotations, key) if marked == value and act.event_id > moved.get(act.wp_id, "")}


def discontinuations(annotations: Sequence[InnerStateChanged]) -> dict[str, InnerStateChanged]:
    """The act that discontinued each discontinued work package: its newest one, unless that one resumed it.

    No move ends a discontinuation. The status doors refuse to move such a work package, so only the
    operator's opposite act does.
    """
    newest = {act.wp_id: (act, marked) for act, marked in _acts(annotations, DISCONTINUED_KEY)}
    return {wp_id: act for wp_id, (act, marked) in newest.items() if marked is True}


def act_head(act: InnerStateChanged) -> str | None:
    """The head of the work package's branch when *act* was recorded; ``None`` when none could be read."""
    head = (act.policy_metadata or {}).get(LANE_HEAD_KEY)
    return head if isinstance(head, str) and head else None
