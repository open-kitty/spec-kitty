"""A lifecycle transition's ``on_transition`` actions, as Core records them (FR-016).

A work-package lifecycle transition may list what taking it entails (Charter ADR-0096;
packs contract ``lifecycle.schema.json`` ``Transition.on_transition``): an ordered,
non-empty list whose every entry is exactly one of

* ``executor_action: <id>``, an action the executor performs with its own code, named
  from the contract's closed list (today ``land``), with an optional open
  ``config`` mapping;
* ``run: {asset, config?}``, a pack code asset run to the action/1 interface
  (``asset:<id>`` or ``<pack>::asset:<id>``);
* ``emit: <event>``, an event type, written ``{namespace, type}`` or as the joined
  identifier.

Core records the actions with the edge, in authored order, and executes them when a move
takes the edge (``specify_cli.status.transition_action_executor``; Operator rulings, 28 Dec
2026, superseding "Record, don't execute"): ``run`` to action/1 under the Mission's
execution grant, ``land`` inside consolidation, and ``emit`` as an emission fact on the Mission's
ledger. An event written as the joined identifier does not say where its namespace ends, and the
fact names the two apart, so such an ``emit`` is recorded, named at supply
(``definition_notices``) and refused at execution.

:func:`read_transition_actions` reads one authored list and refuses a malformed entry by
name (``MISSION_DEFINITION_MALFORMED``): no kind, two kinds, a member outside the
contract, an executor action outside the closed list, or an operand of the wrong shape.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from runtime.next.mission_definition import MissionDefinitionMalformedError

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import DefinitionReader

__all__ = [
    "ON_TRANSITION",
    "TransitionAction",
    "action_problem",
    "read_transition_actions",
]

#: The transition key that lists the actions.
ON_TRANSITION = "on_transition"

_ActionKind = Literal["executor_action", "run", "emit"]
#: The kinds an action may be, in the contract's order; an entry carries exactly one of them as its key.
_ACTION_KINDS: tuple[_ActionKind, ...] = ("executor_action", "run", "emit")
_LAND = "land"
#: The executor actions the contract names (``lifecycle.schema.json`` ``Action.executor_action``).
_EXECUTOR_ACTIONS: frozenset[str] = frozenset({_LAND})

_CONFIG = "config"
_RUN_FIELDS: frozenset[str] = frozenset({"asset", _CONFIG})
_EVENT_FIELDS: frozenset[str] = frozenset({"namespace", "type"})
#: The contract's patterns (``RunAction.asset``, ``EventReference``).
_ASSET = re.compile(r"(?:[a-z0-9]+(?:-[a-z0-9]+)*::)?asset:[A-Za-z0-9_/.-]+")
_NAMESPACE = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
_EVENT_TYPE = re.compile(r"[a-z][a-z0-9_-]*(?:\.[a-z0-9][a-z0-9_-]*)*")
_JOINED_EVENT = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+\.[a-z][a-z0-9_-]*(?:\.[a-z0-9][a-z0-9_-]*)*")
_NAMESPACE_MAX, _EVENT_TYPE_MAX, _JOINED_EVENT_MAX = 128, 128, 257


@dataclass(frozen=True)
class TransitionAction:
    """One recorded action: its kind and its operand, as authored.

    ``operand`` is the executor action's id, the ``run`` asset reference, or the ``emit``
    event's identifier (``namespace.type`` for the tuple form, which is how the contract
    joins it). ``event`` is that event as ``(namespace, type)``, ``None`` for any other kind and
    for an ``emit`` authored as the joined identifier, whose two parts cannot be told apart.
    ``config`` is the action's configuration, empty when it states none.
    """

    kind: _ActionKind
    operand: str
    config: Mapping[str, Any] = field(default_factory=dict)
    event: tuple[str, str] | None = None

    @property
    def lands(self) -> bool:
        """Whether this is ``executor_action: land``, the action consolidation performs."""
        return self.kind == "executor_action" and self.operand == _LAND


def read_transition_actions(reader: DefinitionReader, value: object, where: str) -> tuple[TransitionAction, ...]:
    """A transition's ``on_transition`` list, in authored order; refuses a malformed entry by name."""
    if not isinstance(value, list) or not value:
        raise reader.fail(where, f"'{ON_TRANSITION}' must be a non-empty list of actions")
    return tuple(_action(reader, item, f"{where}, {ON_TRANSITION}[{index}]") for index, item in enumerate(value))


def action_problem(entry: object) -> str | None:
    """Why the reader would refuse the authored action ``entry``; ``None`` when it would record it.

    For a writer that produces the authored form (the Charter-served path), so a fault is
    named where it arises instead of as a malformed definition.
    """
    try:
        _action(_StandaloneReader(), entry, "action")
    except MissionDefinitionMalformedError as exc:
        return str(exc)
    return None


class _StandaloneReader:
    """The two reader checks an action needs, outside a definition file."""

    def fail(self, where: str, problem: str) -> MissionDefinitionMalformedError:
        return MissionDefinitionMalformedError(f"{where}: {problem}")

    def mapping(self, value: object, where: str) -> Mapping[str, Any]:
        if not isinstance(value, Mapping):
            raise self.fail(where, "must be a mapping")
        return value


def _action(reader: DefinitionReader | _StandaloneReader, item: object, at: str) -> TransitionAction:
    data = reader.mapping(item, at)
    unknown = sorted(str(key) for key in data if key not in (*_ACTION_KINDS, _CONFIG))
    if unknown:
        raise reader.fail(at, f"{', '.join(repr(key) for key in unknown)} is not a member of an action; an action is exactly one of {', '.join(_ACTION_KINDS)}")
    kinds = [kind for kind in _ACTION_KINDS if kind in data]
    if len(kinds) != 1:
        found = "none" if not kinds else " and ".join(kinds)
        raise reader.fail(at, f"an action is exactly one of {', '.join(_ACTION_KINDS)}; this one has {found}")
    kind = kinds[0]
    if kind == "executor_action":
        return _executor_action(reader, data, at)
    if _CONFIG in data:
        raise reader.fail(at, f"'config' belongs to an executor_action; a {kind} action carries its configuration inside its operand, if at all")
    if kind == "run":
        return _run(reader, data["run"], f"{at}, run")
    return _emit(reader, data["emit"], f"{at}, emit")


def _executor_action(reader: DefinitionReader | _StandaloneReader, data: Mapping[str, Any], at: str) -> TransitionAction:
    action = data["executor_action"]
    if not isinstance(action, str) or action not in _EXECUTOR_ACTIONS:
        raise reader.fail(at, f"'executor_action' {action!r} is not an executor action the contract names ({', '.join(sorted(_EXECUTOR_ACTIONS))})")
    config = reader.mapping(data.get(_CONFIG, {}), f"{at}, config")
    return TransitionAction(kind="executor_action", operand=action, config=dict(config))


def _run(reader: DefinitionReader | _StandaloneReader, value: object, at: str) -> TransitionAction:
    run = reader.mapping(value, at)
    unknown = sorted(str(key) for key in run if key not in _RUN_FIELDS)
    if unknown:
        raise reader.fail(at, f"{', '.join(repr(key) for key in unknown)} is not a member of a run action; it takes {', '.join(sorted(_RUN_FIELDS))}")
    asset = run.get("asset")
    if not isinstance(asset, str) or not _ASSET.fullmatch(asset):
        raise reader.fail(at, f"'asset' {asset!r} is not an asset reference (asset:<id> or <pack>::asset:<id>)")
    config = reader.mapping(run.get(_CONFIG, {}), f"{at}, config")
    return TransitionAction(kind="run", operand=asset, config=dict(config))


def _emit(reader: DefinitionReader | _StandaloneReader, value: object, at: str) -> TransitionAction:
    if isinstance(value, str):
        if len(value) > _JOINED_EVENT_MAX or not _JOINED_EVENT.fullmatch(value):
            raise reader.fail(at, f"{value!r} is not an event identifier (<namespace>.<type>, for example com.acme.review.requested.v1)")
        return TransitionAction(kind="emit", operand=value)
    event = reader.mapping(value, at)
    if set(event) != _EVENT_FIELDS:
        raise reader.fail(at, f"an event reference is {{namespace, type}} or the joined identifier; got the members {', '.join(sorted(map(str, event))) or 'none'}")
    namespace, event_type = event["namespace"], event["type"]
    if not isinstance(namespace, str) or len(namespace) > _NAMESPACE_MAX or not _NAMESPACE.fullmatch(namespace):
        raise reader.fail(at, f"'namespace' {namespace!r} is not a registry namespace (for example com.acme)")
    if not isinstance(event_type, str) or len(event_type) > _EVENT_TYPE_MAX or not _EVENT_TYPE.fullmatch(event_type):
        raise reader.fail(at, f"'type' {event_type!r} is not an event type (for example review.requested.v1)")
    return TransitionAction(kind="emit", operand=f"{namespace}.{event_type}", event=(namespace, event_type))
