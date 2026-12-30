"""Notices for what a Mission Type definition declares and Core records but does not act on (FR-008).

A supplied definition can declare semantics this Core carries in its recorded copy
without acting on them. Supply reports each one, so it is not silently ignored:

* ``EDGE_EVENT_NOT_SELECTING``: a Work Package edge's ``event``. A move names its
  target state; the event is recorded, not used to choose the edge.
* ``TERMINAL_OUTCOME_RECORDED``: a terminal state's ``outcome``, recorded until S4.
* ``STATE_INCORPORATION_RECORDED``: a state's ``incorporation: excluded``, recorded; consolidation
  does not read it yet (#8702).
* ``TRANSITION_ACTION_NOT_EXECUTABLE``: a Work Package edge whose actions this Core cannot
  perform as authored, one notice per edge: an ``emit`` whose event is written as one joined
  identifier, an action listed before the edge's ``land``, or a ``land`` with a ``config``,
  which this Core's landing does not honour. The definition is legal and
  recorded; a move along that edge is refused with the same code (Operator ruling, 28 Dec
  2026, "Refuse execution, not definition supply"). Every other action is executed
  (``specify_cli.status.transition_action_executor``) and gets no notice.
* ``GUARD_NETWORK_LIMIT_NOT_ENFORCED``: a guard's ``limits.network``, recorded, not
  enforced.
* ``GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED``: an asset guard runs with the user's file
  access; Core does not restrict it to reading the repository.

:func:`notices_for` is pure: it reads only the definition model it is given, and its
result is ordered by code, then subject. If Core starts acting on one of these
semantics, its notice is removed in the same change.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import GuardDefinition, RecordedLifecycle
    from runtime.next.mission_definition import MissionDefinition

_EDGE_EVENT_NOT_SELECTING = "EDGE_EVENT_NOT_SELECTING"
_TERMINAL_OUTCOME_RECORDED = "TERMINAL_OUTCOME_RECORDED"
_STATE_INCORPORATION_RECORDED = "STATE_INCORPORATION_RECORDED"
_TRANSITION_ACTION_NOT_EXECUTABLE = "TRANSITION_ACTION_NOT_EXECUTABLE"
_GUARD_NETWORK_LIMIT_NOT_ENFORCED = "GUARD_NETWORK_LIMIT_NOT_ENFORCED"
_GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED = "GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED"

__all__ = [
    "notice_lines",
    "notices_for",
]


@dataclass(frozen=True, order=True)
class _Notice:
    """One semantic recorded but not acted on: its code, what it is about, and what Core does with it."""

    code: str
    subject: str
    message: str


def notices_for(definition: MissionDefinition) -> tuple[dict[str, str], ...]:
    """The notices ``definition`` calls for, as ``contracts/cli.md`` rows ``{code, subject, message}``.

    Sorted by code, then subject; empty when the definition declares none of these semantics.
    """
    notices: list[_Notice] = []
    if definition.lifecycle is not None:
        notices.extend(_edge_event_notices(definition.lifecycle))
        notices.extend(_terminal_outcome_notices(definition.lifecycle))
        notices.extend(_state_incorporation_notices(definition.lifecycle))
        notices.extend(_transition_action_notices(definition.lifecycle))
    for guard in definition.guards.values():
        notices.extend(_guard_notices(guard))
    return tuple({"code": notice.code, "subject": notice.subject, "message": notice.message} for notice in sorted(notices))


def notice_lines(definition: MissionDefinition) -> tuple[str, ...]:
    """The human lines supply prints after a definition's "Supplied Mission Type" line, one per notice."""
    return tuple(f"  Notice {notice['code']} ({notice['subject']}): {notice['message']}" for notice in notices_for(definition))


def _edge_event_notices(lifecycle: RecordedLifecycle) -> list[_Notice]:
    """One notice per distinct event a Work Package edge declares, naming its edges."""
    edges_by_event: dict[str, list[str]] = {}
    for (source, target), edge in lifecycle.edges.items():
        if edge.event is not None:
            edges_by_event.setdefault(edge.event, []).append(f"{source} -> {target}")
    return [
        _Notice(
            code=_EDGE_EVENT_NOT_SELECTING,
            subject=event,
            message=(
                f"Work Package event {event!r} of lifecycle {lifecycle.id!r} ({', '.join(sorted(edges))}) is recorded, "
                "not used to choose the edge: a move names its target state."
            ),
        )
        for event, edges in edges_by_event.items()
    ]


def _terminal_outcome_notices(lifecycle: RecordedLifecycle) -> list[_Notice]:
    return [
        _Notice(
            code=_TERMINAL_OUTCOME_RECORDED,
            subject=state.id,
            message=(
                f"Terminal state {state.id!r} of lifecycle {lifecycle.id!r} declares outcome {state.outcome!r}: recorded until S4; Core does not act on it yet."
            ),
        )
        for state in lifecycle.states
        if state.terminal and state.outcome is not None
    ]


def _state_incorporation_notices(lifecycle: RecordedLifecycle) -> list[_Notice]:
    return [
        _Notice(
            code=_STATE_INCORPORATION_RECORDED,
            subject=state.id,
            message=(
                f"State {state.id!r} of lifecycle {lifecycle.id!r} excludes its work from incorporation: recorded; consolidation does not read the declaration yet."
            ),
        )
        for state in lifecycle.states
        if state.excludes_incorporation
    ]


def _transition_action_notices(lifecycle: RecordedLifecycle) -> list[_Notice]:
    """One notice per edge with an ``emit`` of a joined identifier, an action before its ``land``, or a ``land`` with a ``config``."""
    notices: list[_Notice] = []
    for (source, target), edge in lifecycle.edges.items():
        events = [action.operand for action in edge.actions if action.kind == "emit" and action.event is None]
        if events:
            notices.append(
                _Notice(
                    code=_TRANSITION_ACTION_NOT_EXECUTABLE,
                    subject=f"{source} -> {target}",
                    message=(
                        f"Edge {source} -> {target} of lifecycle {lifecycle.id!r} emits {', '.join(events)}: "
                        "recorded; the joined identifier does not say where the namespace ends, so a move along this edge is refused. "
                        "Write the event as {namespace, type}."
                    ),
                )
            )
        elif any(action.lands for action in edge.actions[1:]):
            notices.append(
                _Notice(
                    code=_TRANSITION_ACTION_NOT_EXECUTABLE,
                    subject=f"{source} -> {target}",
                    message=(
                        f"Edge {source} -> {target} of lifecycle {lifecycle.id!r} lists another action before its land: "
                        "recorded; the content has landed before the edge is taken, so a move along this edge is refused. List land first."
                    ),
                )
            )
        elif any(action.lands and action.config for action in edge.actions):
            notices.append(
                _Notice(
                    code=_TRANSITION_ACTION_NOT_EXECUTABLE,
                    subject=f"{source} -> {target}",
                    message=(
                        f"Edge {source} -> {target} of lifecycle {lifecycle.id!r} gives its land a config: "
                        "recorded; this Core's landing does not honour one, so a move along this edge is refused."
                    ),
                )
            )
    return notices


def _guard_notices(guard: GuardDefinition) -> list[_Notice]:
    notices: list[_Notice] = []
    if "network" in guard.limits:
        declared = "true" if guard.limits["network"] else "false"
        notices.append(
            _Notice(
                code=_GUARD_NETWORK_LIMIT_NOT_ENFORCED,
                subject=guard.id,
                message=(
                    f"Guard {guard.id!r} declares limits.network: {declared}: recorded, not enforced; "
                    "the guard has the network access of the user who runs spec-kitty."
                ),
            )
        )
    if guard.asset is not None:
        notices.append(
            _Notice(
                code=_GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED,
                subject=guard.id,
                message=(f"Asset guard {guard.id!r} runs with the user's file access: Core does not restrict it to reading the repository."),
            )
        )
    return notices
