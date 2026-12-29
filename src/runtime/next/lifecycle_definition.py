"""A recorded definition's work-package lifecycle and guards, as Core executes them.

A Mission Type definition may reference a work-package lifecycle
(``work_package_lifecycle: {lifecycle: <ref>, add_guards: [...]}``, Charter
ADR-0089) and its steps may name guards on their Mission-level transitions. The
definition directory, supplied or recorded, carries what those references name,
in the packs contract's layout::

    <id>.mission-type.yaml
    lifecycles/<id>.lifecycle.yaml   (lifecycle.schema.json)
    guards/<id>.guard.yaml           (guard.schema.json)

A reference is a bare id or ``<pack>::lifecycle:<id>`` / ``<pack>::guard:<id>``.
The directory holds one file per bare id, so a qualified reference is accepted
only when that file exists, and two packs naming one bare id are refused: the
directory cannot tell them apart.

This module turns those files into a :class:`RecordedLifecycle` (initial state,
states, expanded edges with their guards) and :class:`GuardDefinition` values, and
refuses by name what this Core cannot execute, creating nothing:

* ``LIFECYCLE_NOT_RECORDABLE`` (spec C-005): a state Events 12 cannot record (one
  outside ``spec_kitty_events.diary.Lane`` less ``genesis`` and ``uninitialized``),
  or an ``initial`` other than the one Events 12 seeds, both read from the installed
  package's public API at run time. An edge Events 12 cannot record unforced is
  refused at the move, by ``move-task`` (Operator ruling, 25 Dec 2026).
* ``GUARD_BUILTIN_UNKNOWN``: a ``builtin:`` outside the seven of ``guard.schema.json``.
* ``GUARD_ASSET_MALFORMED`` (FR-006): an ``asset:`` guard whose asset the definition
  carries but whose ``executable`` this Core cannot run as declared (a runtime it does
  not know, a ``min_version`` that is not a version, an ``entry`` outside ``assets/``,
  ``args`` that are not strings). An asset the definition does not carry is not refused
  here: a supply refuses it (``GUARD_ASSET_MISSING``), and a recorded copy without it
  reports its guard unavailable at the move. Whether the guard may run at all is the
  project's execution grant, decided at the move (``unauthorised``), never at load.
* ``GUARD_NOT_APPLICABLE_TO_STEP``: a step transition guarded by a built-in other than
  ``transition-context-complete`` or ``review-ref``; an asset guard may guard one.
* ``GUARD_CONFIG_INVALID``: an entry's ``config`` that its guard's ``config_schema``
  rejects, a ``config`` for a guard that declares none, or a ``config_schema`` that
  is not a valid, reference-free JSON Schema with RE2-compatible patterns. A guard
  implemented by ``builtin:review-independent`` declares no ``config_schema``: every
  entry naming it states a ``config`` that the packs contract's schema accepts
  (:data:`REVIEW_INDEPENDENT_CONFIG_SCHEMA`) and names only events the lifecycle's
  transitions are taken on (``next`` always allowed).
* ``LIFECYCLE_REFERENCE_UNRESOLVED``: a lifecycle or guard reference with no file,
  one bare id named by two packs, or moves and completion conditions with no
  lifecycle to name.
* The lifecycle's own invariants: ``LIFECYCLE_INITIAL_NOT_A_STATE``,
  ``LIFECYCLE_STATE_UNKNOWN``, ``LIFECYCLE_EDGE_UNKNOWN``,
  ``LIFECYCLE_EDGE_AMBIGUOUS`` (two transitions on one edge once expanded) and
  ``LIFECYCLE_TERMINAL_HAS_EXIT``.

A key outside the contract stays ``MISSION_DEFINITION_UNSUPPORTED_FIELD``. A transition's
``on_transition`` actions are read by ``transition_actions`` and kept on every edge the
transition gives, recorded and never executed (FR-016). Its ``authority`` (a role token,
never ``generic``) is kept on every edge it gives too, and decided at the move by
:mod:`specify_cli.core.authority` (FR-017).

:func:`legacy_interpretation` and its companion :func:`legacy_step_work` are the one
confined reading of a definition recorded without a lifecycle (spec US4, plan "Single
canonical authority"); they are deleted with S4's migration.

:class:`MissionWork` is what ``next`` and the ``agent action`` verbs read to choose a
Work Package's activity and to decide when a step is left (plan D3, D4): each step's
declared ``work_package_moves`` and ``completes_when``, from the recorded definition,
or from :func:`legacy_step_work` for a Mission recorded without a lifecycle.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING, Any, Protocol

from spec_kitty_events.diary import Lane as _EventsLane

from runtime.next._internal_runtime.schema import DEFAULT_EVENT
from runtime.next.mission_definition import MissionDefinitionError, MissionDefinitionMalformedError
from runtime.next.transition_actions import ON_TRANSITION, TransitionAction, read_transition_actions

if TYPE_CHECKING:
    from pathlib import Path

    from runtime.next.mission_definition import DefinitionStep, MissionDefinition
    from specify_cli.status import GuardContext

LIFECYCLES_DIRNAME = "lifecycles"
LIFECYCLE_SUFFIX = ".lifecycle.yaml"
GUARDS_DIRNAME = "guards"
GUARD_SUFFIX = ".guard.yaml"
SUPPORTED_SCHEMA_MAJOR = "1"
GUARD_INTERFACE = "guard/1"

#: The keys of ``work_package_lifecycle`` (mission-type schema ``WorkPackageLifecycle``).
WORK_PACKAGE_LIFECYCLE_FIELDS: frozenset[str] = frozenset({"lifecycle", "add_guards"})
#: The keys of an ``add_guards`` entry (``AddedGuards``).
ADDED_GUARDS_FIELDS: frozenset[str] = frozenset({"transition", "guard"})
#: The keys of a step's ``work_package_moves`` entry (``WorkPackageMove``) and of its edge (``StateEdge``).
WORK_PACKAGE_MOVE_FIELDS: frozenset[str] = frozenset({"transition"})
STATE_EDGE_FIELDS: frozenset[str] = frozenset({"from", "to"})
#: The keys of a step's ``completes_when`` (``CompletesWhen``).
COMPLETES_WHEN_FIELDS: frozenset[str] = frozenset({"work_packages_in"})
#: The keys of a guard entry, on a lifecycle transition or a step transition (``GuardEntry``).
GUARD_ENTRY_FIELDS: frozenset[str] = frozenset({"ref", "config", "blocking"})
#: The keys of a lifecycle file, of one of its states and of one of its transitions (``lifecycle.schema.json``).
LIFECYCLE_FIELDS: frozenset[str] = frozenset({"schema_version", "id", "title", "description", "initial", "states", "transitions"})
STATE_FIELDS: frozenset[str] = frozenset({"id", "title", "description", "terminal", "outcome"})
#: The key of a lifecycle transition naming the authority kind taking it requires (packs rc.7, ADR-0097 decision 2).
AUTHORITY = "authority"
LIFECYCLE_TRANSITION_FIELDS: frozenset[str] = frozenset({"from", "to", "event", "guard", ON_TRANSITION, AUTHORITY})
#: The keys of a guard file (``guard.schema.json``) and of its ``limits``.
GUARD_FIELDS: frozenset[str] = frozenset(
    {"schema_version", "id", "title", "description", "interface", "implemented_by", "config_schema", "limits", "on_indeterminate"}
)
GUARD_LIMITS_FIELDS: frozenset[str] = frozenset({"timeout_seconds", "network"})
#: ``limits.timeout_seconds`` bounds (``guard.schema.json`` ``Limits``): at least a second, at most a day.
TIMEOUT_SECONDS_RANGE = (1, 86400)
#: The keys of an asset sidecar's ``executable`` block (Charter ADR-0054 decision 5), and the runtimes this Core runs.
ASSET_EXECUTABLE_FIELDS: frozenset[str] = frozenset({"runtime", "min_version", "entry", "args"})
ASSET_RUNTIMES: frozenset[str] = frozenset({"python"})
#: The closed list of built-in guards ``guard.schema.json`` names; Core implements these and no others.
BUILTIN_GUARDS: frozenset[str] = frozenset(
    {
        "transition-context-complete",
        "dependency-ready",
        "implementation-ready",
        "review-approved",
        "review-independent",
        "review-ref",
        "spec-kitty-pre-review",
    }
)
#: The built-in whose config schema is the packs contract's, not its guard file's (packs contract 0.1.0-rc.8).
REVIEW_INDEPENDENT = "review-independent"
#: The event-naming keys of a ``builtin:review-independent`` config.
REVIEW_INDEPENDENT_EVENT_KEYS: tuple[str, ...] = ("reviewer_events", "implementer_events", "since_events")
_EVENT_NAME_SCHEMA: Mapping[str, Any] = {
    "type": "string",
    "pattern": "^[a-z][a-z0-9_-]*$",
    "not": {"enum": ["y", "n", "yes", "no", "on", "off", "true", "false", "null"]},
}
_EVENT_LIST_SCHEMA: Mapping[str, Any] = {"type": "array", "minItems": 1, "uniqueItems": True, "items": _EVENT_NAME_SCHEMA}
#: ``interfaces/builtin-review-independent.config.schema.json`` of the packs contract 0.1.0-rc.8, its
#: descriptions left out (``tests/next/test_lifecycle_definition.py`` checks it against the vendored copy).
REVIEW_INDEPENDENT_CONFIG_SCHEMA: Mapping[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["separation", "reviewer_events", "implementer_events"],
    "properties": {
        "separation": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"enum": ["role", "profile", "tool"]}},
        },
        "reviewer_events": _EVENT_LIST_SCHEMA,
        "implementer_events": _EVENT_LIST_SCHEMA,
        "since_events": _EVENT_LIST_SCHEMA,
    },
}
#: The built-ins a step (Mission-level) transition may carry; the rest judge a Work Package.
STEP_TRANSITION_BUILTINS: frozenset[str] = frozenset({"transition-context-complete", "review-ref"})
ON_INDETERMINATE_VALUES: frozenset[str] = frozenset({"block", "pass"})
#: Every ``from`` of a lifecycle transition: each non-terminal state other than its target.
ANY_STATE = "*"

_ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_STATE_ID = re.compile(r"[a-z][a-z0-9]*(?:[_-][a-z0-9]+)*")
_EVENT_TOKEN = re.compile(r"[a-z][a-z0-9_-]*")
#: ``lifecycle.schema.json``'s ``RoleToken`` (packs rc.7): at most 64 characters, never the reserved ``generic``.
_ROLE_TOKEN = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_ROLE_TOKEN_MAX = 64
_RESERVED_ROLE = "generic"
_BUILTIN = re.compile(r"builtin:(.+)")
_ASSET = re.compile(rf"(?:{_ID}::)?asset:[A-Za-z0-9_/.-]+")
_VERSION = re.compile(r"\d+(?:\.\d+){0,2}")
#: JSON Schema keywords that reference another schema; a ``config_schema`` is compiled offline, so none is allowed.
_REFERENCE_KEYWORDS: frozenset[str] = frozenset({"$ref", "$dynamicRef", "$dynamicAnchor", "$recursiveRef", "$recursiveAnchor", "$anchor"})
#: Python ``re`` constructs RE2 refuses (backreferences, lookaround); a pattern that uses one means something else to Charter.
_NON_RE2 = re.compile(r"\(\?[=!]|\(\?<[=!]|\(\?P=|\\[1-9]|\\k<")


def _events_accepts_first_move(lane: _EventsLane) -> bool:
    """Whether Events 12 records ``lane`` as a work package's first state, asked through its public API.

    The payload is built without validation: ``validate_transition`` reads only the lanes,
    ``force``, ``reason`` and ``review_ref``, and a first move needs none of the evidence a
    validated payload would demand.
    """
    from spec_kitty_events import StatusTransitionPayload, validate_transition  # noqa: PLC0415 -- read once, at import

    probe = StatusTransitionPayload.model_construct(from_lane=None, to_lane=lane, force=False, reason="probe", review_ref="probe")
    return validate_transition(probe).valid


#: Events 12's recordable states: its lanes less the two that are never a Work Package's standing.
_RECORDABLE_STATES: frozenset[str] = frozenset(lane.value for lane in _EventsLane if lane not in (_EventsLane.GENESIS, _EventsLane.UNINITIALIZED))
#: Events 12's initial state: the lanes its public ``validate_transition`` accepts, unforced, as a first move.
_RECORDABLE_INITIAL: frozenset[str] = frozenset(lane.value for lane in _EventsLane if lane.value in _RECORDABLE_STATES and _events_accepts_first_move(lane))


# ---------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------


class LifecycleNotRecordableError(MissionDefinitionError):
    """The lifecycle has a state, initial state or edge Events 12 cannot record (spec C-005)."""

    error_code = "LIFECYCLE_NOT_RECORDABLE"


class LifecycleReferenceUnresolvedError(MissionDefinitionError):
    """A lifecycle or guard reference names no file of the definition, or names one bare id from two packs."""

    error_code = "LIFECYCLE_REFERENCE_UNRESOLVED"


class LifecycleInitialNotAStateError(MissionDefinitionError):
    error_code = "LIFECYCLE_INITIAL_NOT_A_STATE"


class LifecycleStateUnknownError(MissionDefinitionError):
    """A transition, a ``completes_when`` or an edge names a state the lifecycle does not declare."""

    error_code = "LIFECYCLE_STATE_UNKNOWN"


class LifecycleEdgeUnknownError(MissionDefinitionError):
    """A step's move or an ``add_guards`` entry names an edge the lifecycle does not declare."""

    error_code = "LIFECYCLE_EDGE_UNKNOWN"


class LifecycleEdgeAmbiguousError(MissionDefinitionError):
    """Two transitions of the lifecycle give one edge, once ``*`` and ``from`` lists are expanded."""

    error_code = "LIFECYCLE_EDGE_AMBIGUOUS"


class LifecycleTerminalExitError(MissionDefinitionError):
    """A transition leaves a state the lifecycle marks terminal."""

    error_code = "LIFECYCLE_TERMINAL_HAS_EXIT"


class GuardBuiltinUnknownError(MissionDefinitionError):
    error_code = "GUARD_BUILTIN_UNKNOWN"


class GuardAssetMalformedError(MissionDefinitionError):
    """An ``asset:`` guard whose carried asset declares an ``executable`` this Core cannot run as declared."""

    error_code = "GUARD_ASSET_MALFORMED"


class GuardConfigInvalidError(MissionDefinitionError):
    error_code = "GUARD_CONFIG_INVALID"


class GuardNotApplicableToStepError(MissionDefinitionError):
    """A step transition names a guard that judges a Work Package, not a Mission-level transition."""

    error_code = "GUARD_NOT_APPLICABLE_TO_STEP"


# ---------------------------------------------------------------------------
# The recorded form
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GuardEntry:
    """A guard a transition names: the guard's bare id, its configuration, and whether a failure blocks."""

    ref: str
    config: Mapping[str, Any] = field(default_factory=dict)
    blocking: bool = True


@dataclass(frozen=True)
class GuardDefinition:
    """A guard file: its implementation (a built-in or an asset), its config schema, limits and indeterminate verdict."""

    id: str
    implemented_by: str
    config_schema: Mapping[str, Any] | None = None
    on_indeterminate: str = "block"
    #: The guard's ``limits`` as authored (``timeout_seconds``, ``network``); see :attr:`timeout_seconds`.
    limits: Mapping[str, Any] = field(default_factory=dict)

    @property
    def builtin(self) -> str:
        """The built-in's name (``builtin:<name>``); the whole reference for an asset guard."""
        return self.implemented_by.removeprefix("builtin:")

    @property
    def asset(self) -> str | None:
        """The asset id an ``asset:`` / ``<pack>::asset:`` guard runs; ``None`` for a built-in."""
        from runtime.next.mission_definition import asset_reference  # imports this module

        return asset_reference(self.implemented_by)

    @property
    def timeout_seconds(self) -> int | None:
        """``limits.timeout_seconds`` when authored (the runner applies its default otherwise)."""
        value = self.limits.get("timeout_seconds")
        return value if isinstance(value, int) and not isinstance(value, bool) else None


@dataclass(frozen=True)
class AssetExecutableSpec:
    """An asset's ``executable`` block as authored and checked at load: what to run and with what."""

    runtime: str
    min_version: str
    entry: str
    args: tuple[str, ...] = ()


@dataclass(frozen=True)
class LifecycleState:
    id: str
    title: str
    terminal: bool = False
    #: The terminal outcome an author declared (ADR-0089 decision 12), carried as written.
    outcome: str | None = None


@dataclass(frozen=True)
class Edge:
    """One edge of the lifecycle: the event it is taken on (``None`` for ``next``), its guards and its actions, in authored order.

    The actions are recorded, never executed by Core (FR-016): no move path reads them.
    ``authority`` is the kind of authority taking the edge requires (ADR-0097 decision 2),
    ``None`` when it declares none; :mod:`specify_cli.core.authority` decides it at the move.
    """

    event: str | None = None
    guards: tuple[GuardEntry, ...] = ()
    actions: tuple[TransitionAction, ...] = ()
    authority: str | None = None


@dataclass(frozen=True)
class AuthoredTransition:
    """A lifecycle transition as authored: ``sources`` is ``None`` for ``*``."""

    sources: tuple[str, ...] | None
    to: str
    event: str | None = None
    guards: tuple[GuardEntry, ...] = ()
    actions: tuple[TransitionAction, ...] = ()
    authority: str | None = None


@dataclass(frozen=True)
class RecordedLifecycle:
    """A work-package lifecycle with its edges expanded: what Core decides Work Package moves from."""

    id: str
    initial: str
    states: tuple[LifecycleState, ...]
    edges: Mapping[tuple[str, str], Edge]
    #: The guards the edges name, by bare id.
    guards: Mapping[str, GuardDefinition] = field(default_factory=dict)

    @property
    def state_ids(self) -> frozenset[str]:
        return frozenset(state.id for state in self.states)

    @property
    def terminal_states(self) -> frozenset[str]:
        return frozenset(state.id for state in self.states if state.terminal)

    def edges_from(self, state: str) -> tuple[tuple[str, str], ...]:
        """The edges leaving ``state``, in the order they were declared."""
        return tuple(edge for edge in self.edges if edge[0] == state)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


class DefinitionReader(Protocol):
    """What this module needs of the definition reader: its checks, and its files, read so they are recorded and digested."""

    def fail(self, where: str, problem: str) -> MissionDefinitionMalformedError: ...

    def closed(self, data: Mapping[str, Any], accepted: frozenset[str], where: str) -> None: ...

    def mapping(self, value: object, where: str) -> Mapping[str, Any]: ...

    def text(self, data: Mapping[str, Any], key: str, where: str, *, required: bool = True) -> str: ...

    def items(self, data: Mapping[str, Any], key: str, where: str) -> list[Mapping[str, Any]]: ...

    def boolean(self, data: Mapping[str, Any], key: str, where: str) -> bool: ...

    def has_file(self, relative: str) -> bool: ...

    def yaml_file(self, relative: str, where: str) -> object: ...


def split_reference(reference: str, kind: str) -> tuple[str | None, str]:
    """``(pack, bare id)`` of a ``<id>`` or ``<pack>::<kind>:<id>`` reference; refuses any other form."""
    match = re.fullmatch(rf"(?:({_ID})::{kind}:)?({_ID})", reference)
    if match is None:
        raise MissionDefinitionMalformedError(f"{reference!r} is not a {kind} reference (<id> or <pack>::{kind}:<id>)")
    return match.group(1), match.group(2)


def read_guard_entries(reader: DefinitionReader, value: object, where: str) -> tuple[tuple[GuardEntry, str], ...]:
    """A ``guard`` list as authored: each entry with the reference it was written with."""
    if not isinstance(value, list) or not value:
        raise reader.fail(where, "'guard' must be a non-empty list of guard entries")
    entries: list[tuple[GuardEntry, str]] = []
    for index, item in enumerate(value):
        at = f"{where}, guard[{index}]"
        data = reader.mapping(item, at)
        reader.closed(data, GUARD_ENTRY_FIELDS, at)
        reference = reader.text(data, "ref", at)
        _, bare = _split(reader, reference, "guard", at)
        config = reader.mapping(data.get("config", {}), f"{at}, config")
        blocking = reader.boolean(data, "blocking", at) if "blocking" in data else True
        entries.append((GuardEntry(ref=bare, config=dict(config), blocking=blocking), reference))
    return tuple(entries)


def read_work_package_moves(reader: DefinitionReader, data: Mapping[str, Any], where: str) -> tuple[tuple[str, str], ...]:
    """A step's ``work_package_moves``, as ``(from, to)`` pairs in authored order."""
    moves: list[tuple[str, str]] = []
    for index, item in enumerate(reader.items(data, "work_package_moves", where)):
        at = f"{where}, work_package_moves[{index}]"
        reader.closed(item, WORK_PACKAGE_MOVE_FIELDS, at)
        moves.append(_state_edge(reader, item.get("transition"), f"{at}, transition"))
    if "work_package_moves" in data and not moves:
        raise reader.fail(where, "'work_package_moves' is empty; leave it out when the step moves no work package")
    return tuple(moves)


def read_completes_when(reader: DefinitionReader, data: Mapping[str, Any], where: str) -> tuple[str, ...] | None:
    """A step's ``completes_when.work_packages_in``; ``None`` when the step declares no completion condition."""
    if "completes_when" not in data:
        return None
    at = f"{where}, completes_when"
    condition = reader.mapping(data["completes_when"], at)
    reader.closed(condition, COMPLETES_WHEN_FIELDS, at)
    states = condition.get("work_packages_in")
    if not isinstance(states, list) or not states or not all(isinstance(state, str) for state in states):
        raise reader.fail(at, "'work_packages_in' must be a non-empty list of state ids")
    if len(set(states)) != len(states):
        raise reader.fail(at, "'work_packages_in' names a state twice")
    return tuple(states)


def _split(reader: DefinitionReader, reference: str, kind: str, where: str) -> tuple[str | None, str]:
    try:
        return split_reference(reference, kind)
    except MissionDefinitionMalformedError as exc:
        raise reader.fail(where, str(exc)) from exc


def _state_edge(reader: DefinitionReader, value: object, where: str) -> tuple[str, str]:
    edge = reader.mapping(value, where)
    reader.closed(edge, STATE_EDGE_FIELDS, where)
    return reader.text(edge, "from", where), reader.text(edge, "to", where)


class DefinitionResolver:
    """Resolves one definition's lifecycle and guard references against its own files, refusing what cannot run.

    One instance per definition read: it remembers which pack each bare id was named
    from, so two packs naming one id are refused wherever the two references sit.
    """

    def __init__(self, reader: DefinitionReader, definition_name: str) -> None:
        self.reader = reader
        self.name = definition_name
        self.guards: dict[str, GuardDefinition] = {}
        self._packs: dict[tuple[str, str], set[str | None]] = {}

    # -- references ------------------------------------------------------

    def _note(self, kind: str, reference: str, where: str) -> str:
        """The bare id of ``reference``; refuses one bare id that two packs name."""
        pack, bare = _split(self.reader, reference, kind, where)
        packs = self._packs.setdefault((kind, bare), set())
        packs.add(pack)
        if len(packs) > 1:
            named = ", ".join(sorted("this pack" if name is None else repr(name) for name in packs))
            raise LifecycleReferenceUnresolvedError(
                f"{self.name}: {where}: the {kind} {bare!r} is named from more than one pack ({named}); "
                f"the definition holds one {kind} per id, so which is meant cannot be told"
            )
        return bare

    def guard(self, reference: str, where: str) -> GuardDefinition:
        bare = self._note("guard", reference, where)
        if bare not in self.guards:
            self.guards[bare] = self._read_guard(bare, reference, where)
        return self.guards[bare]

    def _read_guard(self, bare: str, reference: str, where: str) -> GuardDefinition:
        relative = f"{GUARDS_DIRNAME}/{bare}{GUARD_SUFFIX}"
        if not self.reader.has_file(relative):
            raise LifecycleReferenceUnresolvedError(f"{self.name}: {where}: the guard {reference!r} names no file {relative} in the definition")
        at = relative
        data = self.reader.mapping(self.reader.yaml_file(relative, where), at)
        _check_schema_version(self.reader, data, at)
        self.reader.closed(data, GUARD_FIELDS, at)
        if self.reader.text(data, "id", at) != bare:
            raise self.reader.fail(at, f"'id' must be {bare!r}, its file name")
        if data.get("interface") != GUARD_INTERFACE:
            raise self.reader.fail(at, f"'interface' must be {GUARD_INTERFACE!r}")
        implemented_by = self.reader.text(data, "implemented_by", at)
        _check_implementation(implemented_by, f"{self.name}: {where}: the guard {bare!r} ({relative})")
        on_indeterminate = data.get("on_indeterminate", "block")
        if on_indeterminate not in ON_INDETERMINATE_VALUES:
            raise self.reader.fail(at, f"'on_indeterminate' must be one of {', '.join(sorted(ON_INDETERMINATE_VALUES))}")
        limits = self.reader.mapping(data.get("limits", {}), f"{at}, limits")
        self.reader.closed(limits, GUARD_LIMITS_FIELDS, f"{at}, limits")
        _check_limits(self.reader, limits, f"{at}, limits")
        config_schema = data.get("config_schema")
        if config_schema is not None and implemented_by == f"builtin:{REVIEW_INDEPENDENT}":
            raise GuardConfigInvalidError(
                f"{self.name}: {relative}: a guard implemented by builtin:{REVIEW_INDEPENDENT} declares no 'config_schema'; "
                "its config schema is the packs contract's"
            )
        if config_schema is not None:
            config_schema = dict(self.reader.mapping(config_schema, f"{at}, config_schema"))
            _check_config_schema(config_schema, f"{self.name}: {relative}")
        return GuardDefinition(id=bare, implemented_by=implemented_by, config_schema=config_schema, on_indeterminate=on_indeterminate, limits=dict(limits))

    def entries(self, value: object, where: str) -> tuple[GuardEntry, ...]:
        """A ``guard`` list, each entry's guard resolved and its ``config`` checked against the guard's schema."""
        result: list[GuardEntry] = []
        for index, (entry, reference) in enumerate(read_guard_entries(self.reader, value, where)):
            at = f"{where}, guard[{index}]"
            definition = self.guard(reference, at)
            _check_config(entry, definition, f"{self.name}: {at}")
            result.append(entry)
        return tuple(result)

    # -- the lifecycle ---------------------------------------------------

    def lifecycle(self, value: object) -> RecordedLifecycle:
        """Read ``work_package_lifecycle``: the lifecycle it references, its ``add_guards`` merged in."""
        where = "work_package_lifecycle"
        declared = self.reader.mapping(value, where)
        self.reader.closed(declared, WORK_PACKAGE_LIFECYCLE_FIELDS, where)
        reference = self.reader.text(declared, "lifecycle", where)
        bare = self._note("lifecycle", reference, where)
        relative = f"{LIFECYCLES_DIRNAME}/{bare}{LIFECYCLE_SUFFIX}"
        if not self.reader.has_file(relative):
            raise LifecycleReferenceUnresolvedError(
                f"{self.name}: {where}: the lifecycle {reference!r} names no file {relative} in the definition. A definition "
                f"directory supplied on its own carries its lifecycle and guards; supply it from its pack instead with "
                f"`spec-kitty mission-type add <pack-root> --mission-type <id>`"
            )
        lifecycle = self._read_lifecycle(bare, relative)
        added = self._added_guards(declared, where)
        edges = merge_add_guards(lifecycle.edges, added, f"{self.name}: {where}, add_guards")
        events = lifecycle_events(lifecycle)
        for index, (_, entries) in enumerate(added):
            for entry in entries:
                _check_config_events(entry, self.guards[entry.ref], events, f"{self.name}: {where}, add_guards[{index}]")
        names = {entry.ref for edge in edges.values() for entry in edge.guards}
        return RecordedLifecycle(
            id=lifecycle.id,
            initial=lifecycle.initial,
            states=lifecycle.states,
            edges=edges,
            guards={name: self.guards[name] for name in sorted(names)},
        )

    def _added_guards(self, declared: Mapping[str, Any], where: str) -> list[tuple[tuple[str, str], tuple[GuardEntry, ...]]]:
        added: list[tuple[tuple[str, str], tuple[GuardEntry, ...]]] = []
        if "add_guards" in declared and not declared["add_guards"]:
            raise self.reader.fail(where, "'add_guards' is empty; leave it out when the type adds no guard")
        for index, item in enumerate(self.reader.items(declared, "add_guards", where)):
            at = f"{where}, add_guards[{index}]"
            self.reader.closed(item, ADDED_GUARDS_FIELDS, at)
            edge = _state_edge(self.reader, item.get("transition"), f"{at}, transition")
            added.append((edge, self.entries(item.get("guard"), at)))
        return added

    def _read_lifecycle(self, bare: str, relative: str) -> RecordedLifecycle:
        at = relative
        data = self.reader.mapping(self.reader.yaml_file(relative, "work_package_lifecycle"), at)
        _check_schema_version(self.reader, data, at)
        self.reader.closed(data, LIFECYCLE_FIELDS, at)
        if self.reader.text(data, "id", at) != bare:
            raise self.reader.fail(at, f"'id' must be {bare!r}, its file name")
        states = self._states(data, at)
        initial = self.reader.text(data, "initial", at)
        if initial not in {state.id for state in states}:
            raise LifecycleInitialNotAStateError(f"{self.name}: {at}: 'initial' {initial!r} is not one of the lifecycle's states")
        transitions: list[AuthoredTransition] = []
        named_guards: list[tuple[GuardEntry, str, str]] = []
        for index, item in enumerate(self.reader.items(data, "transitions", at)):
            transition, entries = self._transition(item, f"{at}, transitions[{index}]")
            transitions.append(transition)
            named_guards.extend(entries)
        if not transitions:
            raise self.reader.fail(at, "declares no transitions")
        edges = expand_transitions(transitions, states, f"{self.name}: {at}")
        lifecycle = RecordedLifecycle(id=bare, initial=initial, states=states, edges=edges)
        # Recordability first: a lifecycle this Core cannot record is refused for that, whatever its guards are.
        check_recordable(lifecycle, f"{self.name}: {at}")
        for entry, reference, where in named_guards:
            _check_config(entry, self.guard(reference, where), f"{self.name}: {where}")
            _check_config_events(entry, self.guards[entry.ref], lifecycle_events(lifecycle), f"{self.name}: {where}")
        return lifecycle

    def _states(self, data: Mapping[str, Any], at: str) -> tuple[LifecycleState, ...]:
        states: list[LifecycleState] = []
        for index, item in enumerate(self.reader.items(data, "states", at)):
            where = f"{at}, states[{index}]"
            self.reader.closed(item, STATE_FIELDS, where)
            state_id = self.reader.text(item, "id", where)
            if not _STATE_ID.fullmatch(state_id):
                raise self.reader.fail(where, f"state id {state_id!r} must be lower case words joined by '_' or '-'")
            if any(state.id == state_id for state in states):
                raise self.reader.fail(where, f"state {state_id!r} is declared twice")
            terminal = self.reader.boolean(item, "terminal", where)
            outcome = item.get("outcome")
            if outcome is not None and not terminal:
                raise self.reader.fail(where, f"state {state_id!r} declares an outcome but is not terminal")
            states.append(LifecycleState(id=state_id, title=self.reader.text(item, "title", where), terminal=terminal, outcome=outcome))
        if not states:
            raise self.reader.fail(at, "declares no states")
        return tuple(states)

    def _transition(self, item: Mapping[str, Any], at: str) -> tuple[AuthoredTransition, list[tuple[GuardEntry, str, str]]]:
        """The transition as authored, and its guard entries with their references, resolved by the caller."""
        self.reader.closed(item, LIFECYCLE_TRANSITION_FIELDS, at)
        raw_from = item.get("from")
        sources: tuple[str, ...] | None
        if raw_from == ANY_STATE:
            sources = None
        elif isinstance(raw_from, str) and raw_from:
            sources = (raw_from,)
        elif isinstance(raw_from, list) and raw_from and all(isinstance(source, str) for source in raw_from) and len(set(raw_from)) == len(raw_from):
            sources = tuple(raw_from)
        else:
            raise self.reader.fail(at, "'from' must be a state id, a list of distinct state ids, or '*'")
        authored = read_guard_entries(self.reader, item["guard"], at) if "guard" in item else ()
        transition = AuthoredTransition(
            sources=sources,
            to=self.reader.text(item, "to", at),
            event=_event(self.reader, item, at),
            guards=tuple(entry for entry, _ in authored),
            actions=read_transition_actions(self.reader, item[ON_TRANSITION], at) if ON_TRANSITION in item else (),
            authority=_authority(self.reader, item, at),
        )
        return transition, [(entry, reference, f"{at}, guard[{index}]") for index, (entry, reference) in enumerate(authored)]

    # -- steps -----------------------------------------------------------

    def step_guards(self, step_id: str, value: object, where: str) -> tuple[GuardEntry, ...]:
        """A step transition's guards; refuses a built-in that judges a Work Package rather than the transition.

        An asset guard judges what its guard/1 input gives it, so it may guard a step transition.
        """
        entries = self.entries(value, where)
        for index, entry in enumerate(entries):
            definition = self.guards[entry.ref]
            if definition.asset is None and definition.builtin not in STEP_TRANSITION_BUILTINS:
                raise GuardNotApplicableToStepError(
                    f"{self.name}: {where}, guard[{index}]: step {step_id!r}'s transition names the guard {entry.ref!r} "
                    f"({definition.implemented_by}), which judges a Work Package; a step transition may carry only "
                    f"{', '.join(sorted(STEP_TRANSITION_BUILTINS))}"
                )
        return entries


def _event(reader: DefinitionReader, item: Mapping[str, Any], at: str) -> str | None:
    if "event" not in item:
        return None
    raw = item["event"]
    if not isinstance(raw, str) or not _EVENT_TOKEN.fullmatch(raw):
        raise reader.fail(at, f"'event' must be a token of lower-case letters, digits, '_' and '-', starting with a letter; got {raw!r}")
    return None if raw == DEFAULT_EVENT else raw


def _authority(reader: DefinitionReader, item: Mapping[str, Any], at: str) -> str | None:
    """A transition's ``authority``: a role token (``lifecycle.schema.json`` ``RoleToken``), never ``generic``; ``None`` when absent."""
    if AUTHORITY not in item:
        return None
    raw = item[AUTHORITY]
    if raw == _RESERVED_ROLE:
        raise reader.fail(at, f"'authority' may not be the reserved role {_RESERVED_ROLE!r}: it names no kind of authority")
    if not isinstance(raw, str) or len(raw) > _ROLE_TOKEN_MAX or not _ROLE_TOKEN.fullmatch(raw):
        raise reader.fail(at, f"'authority' must be a role token (lower-case words joined by '-', at most {_ROLE_TOKEN_MAX} characters); got {raw!r}")
    return raw


def _check_schema_version(reader: DefinitionReader, data: Mapping[str, Any], at: str) -> None:
    version = str(data.get("schema_version", ""))
    if version.split(".")[0] != SUPPORTED_SCHEMA_MAJOR:
        raise reader.fail(at, f"schema_version {version!r} is not supported (this Core reads {SUPPORTED_SCHEMA_MAJOR}.x)")


def _check_implementation(implemented_by: str, named: str) -> None:
    builtin = _BUILTIN.fullmatch(implemented_by)
    if builtin is not None:
        if builtin.group(1) not in BUILTIN_GUARDS:
            raise GuardBuiltinUnknownError(
                f"{named} is implemented by {implemented_by!r}, which is not a built-in this Core implements ({', '.join(sorted(BUILTIN_GUARDS))})"
            )
        return
    if _ASSET.fullmatch(implemented_by):
        # Accepted: whether the asset is carried and well formed is read from the definition's
        # ``assets/`` (:func:`read_asset_executable`); whether it may run is the grant's, at the move.
        return
    raise MissionDefinitionMalformedError(f"{named}: 'implemented_by' {implemented_by!r} is neither builtin:<id> nor an asset reference")


def _check_limits(reader: DefinitionReader, limits: Mapping[str, Any], at: str) -> None:
    """``timeout_seconds`` an integer within :data:`TIMEOUT_SECONDS_RANGE`, ``network`` a boolean."""
    if "timeout_seconds" in limits:
        timeout = limits["timeout_seconds"]
        low, high = TIMEOUT_SECONDS_RANGE
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not low <= timeout <= high:
            raise reader.fail(at, f"'timeout_seconds' must be an integer from {low} to {high}")
    if "network" in limits and not isinstance(limits["network"], bool):
        raise reader.fail(at, "'network' must be true or false")


def read_asset_executable(sidecar: Mapping[str, Any], named: str) -> AssetExecutableSpec:
    """The ``executable`` block of an asset sidecar, refused by name (``GUARD_ASSET_MALFORMED``) unless this Core can run it as declared.

    ``runtime`` must be one of :data:`ASSET_RUNTIMES`, ``min_version`` a dotted version of
    one to three numbers, ``entry`` a relative path that stays inside ``assets/`` and
    ``args`` (optional) a list of strings. Whether the running interpreter meets
    ``min_version`` is decided at the move, where an older one makes the guard unavailable.
    """
    executable = sidecar.get("executable")
    if not isinstance(executable, Mapping):
        raise GuardAssetMalformedError(f"{named}: the asset declares no 'executable' block")
    unknown = sorted(str(key) for key in executable if key not in ASSET_EXECUTABLE_FIELDS)
    if unknown:
        raise GuardAssetMalformedError(f"{named}: 'executable' has keys this Core does not read: {', '.join(unknown)}")
    runtime, min_version, entry = executable.get("runtime"), executable.get("min_version"), executable.get("entry")
    if runtime not in ASSET_RUNTIMES:
        raise GuardAssetMalformedError(f"{named}: 'executable.runtime' {runtime!r} is not one this Core runs ({', '.join(sorted(ASSET_RUNTIMES))})")
    if not isinstance(min_version, str) or _VERSION.fullmatch(min_version) is None:
        raise GuardAssetMalformedError(f"{named}: 'executable.min_version' {min_version!r} is not a version (for example 3.11)")
    if not isinstance(entry, str) or not _entry_stays_inside(entry):
        raise GuardAssetMalformedError(f"{named}: 'executable.entry' {entry!r} is not a relative path inside assets/")
    args = executable.get("args", [])
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise GuardAssetMalformedError(f"{named}: 'executable.args' must be a list of strings")
    return AssetExecutableSpec(runtime=str(runtime), min_version=min_version, entry=entry, args=tuple(args))


def _entry_stays_inside(entry: str) -> bool:
    if not entry.strip():
        return False
    flavours = (PurePosixPath(entry), PureWindowsPath(entry))
    return not any(flavour.is_absolute() or flavour.drive or ".." in flavour.parts for flavour in flavours)


# ---------------------------------------------------------------------------
# Expansion and invariants
# ---------------------------------------------------------------------------


def expand_transitions(transitions: Sequence[AuthoredTransition], states: Sequence[LifecycleState], named: str) -> dict[tuple[str, str], Edge]:
    """The lifecycle's edges: each ``from`` list and ``*`` (every non-terminal state but the target) expanded.

    Refuses a transition naming an undeclared state, one leaving a terminal state,
    and two transitions that give one edge (which of them a move takes could not be told).
    """
    declared = {state.id for state in states}
    terminal = {state.id for state in states if state.terminal}
    edges: dict[tuple[str, str], Edge] = {}
    for transition in transitions:
        if transition.to not in declared:
            raise LifecycleStateUnknownError(f"{named}: a transition goes to {transition.to!r}, which is not a state of the lifecycle")
        sources = transition.sources
        if sources is None:
            sources = tuple(state.id for state in states if not state.terminal and state.id != transition.to)
        for source in sources:
            if source not in declared:
                raise LifecycleStateUnknownError(f"{named}: a transition leaves {source!r}, which is not a state of the lifecycle")
            if source in terminal:
                raise LifecycleTerminalExitError(f"{named}: the edge {source} -> {transition.to} leaves {source!r}, which the lifecycle marks terminal")
            if (source, transition.to) in edges:
                raise LifecycleEdgeAmbiguousError(f"{named}: the edge {source} -> {transition.to} is given by more than one transition")
            edges[(source, transition.to)] = Edge(event=transition.event, guards=transition.guards, actions=transition.actions, authority=transition.authority)
    return edges


def merge_add_guards(
    edges: Mapping[tuple[str, str], Edge], added: Iterable[tuple[tuple[str, str], tuple[GuardEntry, ...]]], named: str
) -> dict[tuple[str, str], Edge]:
    """``edges`` with the type's added guards appended to theirs (add-only, ADR-0089 decision 6)."""
    merged = dict(edges)
    for edge, guards in added:
        if edge not in merged:
            raise LifecycleEdgeUnknownError(f"{named}: guards are added to the edge {edge[0]} -> {edge[1]}, which the lifecycle does not declare")
        merged[edge] = replace(merged[edge], guards=(*merged[edge].guards, *guards))
    return merged


def check_recordable(lifecycle: RecordedLifecycle, named: str) -> None:
    """Refuse a lifecycle whose states or initial state Events 12 cannot record (spec C-005, until S5).

    An edge Events 12 cannot record unforced is refused at the move, by ``move-task``'s check
    through Events' public ``validate_transition`` (Operator ruling, 25 Dec 2026).
    """
    unrecordable = sorted(state.id for state in lifecycle.states if state.id not in _RECORDABLE_STATES)
    if unrecordable:
        raise LifecycleNotRecordableError(
            f"{named}: the states {', '.join(map(repr, unrecordable))} cannot be recorded by this Core's status log "
            f"(Events 12 records {', '.join(sorted(_RECORDABLE_STATES))})"
        )
    if lifecycle.initial not in _RECORDABLE_INITIAL:
        raise LifecycleNotRecordableError(
            f"{named}: 'initial' is {lifecycle.initial!r}; this Core's status log starts a work package in {', '.join(sorted(_RECORDABLE_INITIAL))}"
        )


def check_step_declarations(lifecycle: RecordedLifecycle | None, steps: Iterable[DefinitionStep], named: str) -> None:
    """Refuse a step's move that is not an edge, and a ``completes_when`` state that is not a state, of ``lifecycle``."""
    for step in steps:
        where = f"{named}: step {step.id!r}"
        if lifecycle is None:
            if step.work_package_moves or step.completes_when is not None:
                field_name = "work_package_moves" if step.work_package_moves else "completes_when"
                raise LifecycleReferenceUnresolvedError(
                    f"{where}: '{field_name}' names a work-package lifecycle, and the definition declares no work_package_lifecycle"
                )
            continue
        for source, target in step.work_package_moves:
            if (source, target) not in lifecycle.edges:
                raise LifecycleEdgeUnknownError(f"{where}: the move {source} -> {target} is not an edge of the lifecycle {lifecycle.id!r}")
        for state in step.completes_when or ():
            if state not in lifecycle.state_ids:
                raise LifecycleStateUnknownError(f"{where}: completes_when names {state!r}, which is not a state of the lifecycle {lifecycle.id!r}")


# ---------------------------------------------------------------------------
# Guard configuration
# ---------------------------------------------------------------------------


def _check_config_schema(schema: Mapping[str, Any], named: str) -> None:
    """A ``config_schema`` must be a valid draft 2020-12 schema with no reference keyword and RE2-compatible patterns.

    Charter compiles it offline and evaluates its patterns as RE2 (ADR-0042 S4 as
    amended); Python's ``re`` would accept a backreference or lookaround that RE2
    refuses, so such a pattern is refused here rather than read differently.
    """
    import jsonschema  # deferred: jsonschema's import is slow and only a guard with a config schema needs it

    try:
        jsonschema.Draft202012Validator.check_schema(dict(schema))
    except jsonschema.SchemaError as exc:
        raise GuardConfigInvalidError(f"{named}: 'config_schema' is not a valid JSON Schema: {exc.message}") from exc
    for keyword, value in _walk(schema):
        if keyword in _REFERENCE_KEYWORDS:
            raise GuardConfigInvalidError(f"{named}: 'config_schema' uses {keyword!r}; a config schema references no other schema")
        if keyword == "pattern" and isinstance(value, str) and _NON_RE2.search(value):
            raise GuardConfigInvalidError(f"{named}: 'config_schema' pattern {value!r} uses a backreference or lookaround, which RE2 refuses")
        if keyword == "patternProperties" and isinstance(value, Mapping):
            for pattern in value:
                if _NON_RE2.search(str(pattern)):
                    raise GuardConfigInvalidError(f"{named}: 'config_schema' pattern {pattern!r} uses a backreference or lookaround, which RE2 refuses")


def _walk(node: object) -> Iterable[tuple[str, object]]:
    if isinstance(node, Mapping):
        for key, value in node.items():
            yield str(key), value
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _check_config(entry: GuardEntry, guard: GuardDefinition, named: str) -> None:
    schema = REVIEW_INDEPENDENT_CONFIG_SCHEMA if guard.implemented_by == f"builtin:{REVIEW_INDEPENDENT}" else guard.config_schema
    if schema is None:
        if entry.config:
            raise GuardConfigInvalidError(f"{named}: the guard {guard.id!r} declares no config_schema, so its 'config' cannot be checked")
        return
    import jsonschema  # deferred, as in _check_config_schema

    errors = sorted(jsonschema.Draft202012Validator(dict(schema)).iter_errors(dict(entry.config)), key=lambda error: list(error.path))
    if errors:
        problems = "; ".join(error.message for error in errors)
        raise GuardConfigInvalidError(f"{named}: the 'config' of the guard {guard.id!r} does not match its config_schema: {problems}")


def lifecycle_events(lifecycle: RecordedLifecycle) -> frozenset[str]:
    """The events the lifecycle's transitions are taken on, the default applied (``next``)."""
    return frozenset(edge.event or DEFAULT_EVENT for edge in lifecycle.edges.values())


def _check_config_events(entry: GuardEntry, guard: GuardDefinition, events: frozenset[str], named: str) -> None:
    """A ``builtin:review-independent`` entry names only events the lifecycle's transitions are taken on (``next`` always allowed).

    A misspelled implementer event would drop implementers silently and let a hand-off pass (packs contract 0.1.0-rc.8).
    """
    if guard.implemented_by != f"builtin:{REVIEW_INDEPENDENT}":
        return
    known = events | {DEFAULT_EVENT}
    for key in REVIEW_INDEPENDENT_EVENT_KEYS:
        unknown = [event for event in entry.config.get(key, ()) if event not in known]
        if unknown:
            raise GuardConfigInvalidError(
                f"{named}: the 'config' of the guard {guard.id!r} names {key} {', '.join(map(repr, unknown))}, which no transition "
                f"of the lifecycle is taken on ({', '.join(sorted(known))})"
            )


# ---------------------------------------------------------------------------
# The legacy seam
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LegacyLifecycle(RecordedLifecycle):
    """Core's incumbent work-package machine, as the lifecycle a Mission recorded without one runs under.

    Its states, initial state and edges are read from ``specify_cli.status.wp_state``
    (never copied), so its edges carry no guard entries: the incumbent's guards, its
    force rule and its integrity refusals stay in the state objects, and
    :meth:`check_move` is the one place a legacy Mission's moves are decided
    (spec US4, NFR-002). Only :func:`legacy_interpretation` and
    :func:`work_package_lifecycle` hand one out; S4's migration deletes it.
    """

    def check_move(self, source: str, target: str, context: GuardContext) -> tuple[bool, str | None]:
        """Decide ``source -> target`` exactly as the incumbent machine does: edge, guards, force.

        Returns ``(ok, error)``; the error carries the incumbent's own message.
        """
        # Deferred: importing ``specify_cli.status`` loads the CLI package, which only a legacy reading needs.
        from specify_cli.status import InvalidTransitionError, Lane, wp_state_for

        try:
            wp_state_for(Lane(source)).transition_to(Lane(target), context)
        except InvalidTransitionError as exc:
            # A reasonless refusal still names the move (#1775 review m4).
            return False, exc.reason or f"Illegal transition: {source} -> {target}"
        return True, None

    def allows_edge(self, source: str, target: str) -> bool:
        """Whether the incumbent machine has the unforced edge ``source -> target``, its ``genesis`` seed included."""
        from specify_cli.status import Lane, wp_state_for

        try:
            return bool(wp_state_for(Lane(source)).may_transition_to(Lane(target)))
        except ValueError:
            return False


def legacy_interpretation(definition: MissionDefinition) -> LegacyLifecycle | None:
    """The lifecycle a definition recorded without one runs under, or ``None`` when it has none.

    A definition that declares no ``work_package_lifecycle`` but whose steps include
    the work-package step ``implement`` was recorded before Core read lifecycles; it
    runs as it always did, under Core's incumbent work-package machine (spec US4,
    NFR-002): a :class:`LegacyLifecycle`, whose edges are that machine's and whose
    moves are decided by its guards (:meth:`LegacyLifecycle.check_move`).

    Every other definition gets ``None``: one that declares a lifecycle runs under
    it, and one with no work-package step has no work packages.

    This is the one confined interpretation of such definitions, and the one place
    the step id ``implement`` selects anything here. S4's migration (umbrella
    C-013) records the foundation lifecycle into those Missions and deletes it.
    """
    if definition.lifecycle is not None:
        return None
    if not _declares_incumbent_steps(step.id for step in (*definition.steps, *definition.on_demand_steps)):
        return None
    return _incumbent_lifecycle()


def work_package_lifecycle(definition: MissionDefinition | None) -> RecordedLifecycle:
    """The lifecycle a Mission's Work Package moves are decided by (spec FR-003, NFR-002).

    ``definition`` is the Mission's recorded definition, or ``None`` when it recorded
    none. A recorded lifecycle decides; every Mission without one (recorded before
    Core read lifecycles, or before it recorded definitions at all) keeps Core's
    incumbent machine, as :func:`legacy_interpretation` gives it. A Mission whose
    recorded definition has no work-package step is read the same way, so a move made
    in it anyway is decided as it always was.
    """
    if definition is not None and definition.lifecycle is not None:
        return definition.lifecycle
    if definition is not None:
        legacy = legacy_interpretation(definition)
        if legacy is not None:
            return legacy
    return _incumbent_lifecycle()


def recorded_work_package_lifecycle(mission_dir: Path) -> RecordedLifecycle:
    """:func:`work_package_lifecycle` of the definition the Mission in ``mission_dir`` recorded.

    ``mission_dir`` is the Mission's PRIMARY planning directory. Raises
    ``MissionDefinitionError`` when the record cannot be read or no longer matches its
    fingerprint (``frozen_definition``): no move is decided from a record whose content
    cannot be established.
    """
    from runtime.next.mission_definition import frozen_definition  # imports this module

    return work_package_lifecycle(frozen_definition(mission_dir))


@functools.cache
def _incumbent_lifecycle() -> LegacyLifecycle:
    # Deferred: importing ``specify_cli.status`` loads the CLI package, which only a legacy reading needs.
    from specify_cli.status import Lane, wp_state_for

    seeds = {lane.value for lane in wp_state_for(Lane.GENESIS).allowed_targets() if not wp_state_for(lane).is_terminal}
    if len(seeds) != 1:
        raise MissionDefinitionError(f"Core's work-package machine seeds more than one state ({', '.join(sorted(seeds))})")
    lanes = [lane for lane in Lane if lane not in (Lane.GENESIS, Lane.UNINITIALIZED)]
    states = tuple(LifecycleState(id=lane.value, title=lane.value, terminal=wp_state_for(lane).is_terminal) for lane in lanes)
    edges = {(lane.value, target.value): Edge() for lane in lanes for target in sorted(wp_state_for(lane).allowed_targets(), key=lanes.index)}
    return LegacyLifecycle(id="legacy-work-package", initial=seeds.pop(), states=states, edges=edges)


# ---------------------------------------------------------------------------
# What steps do with Work Packages (plan D3, D4)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StepWork:
    """What one step does with Work Packages: the moves it declares and when it may be left.

    ``moves`` are the lifecycle edges the step performs, in authored order;
    ``completes_when`` the states every Work Package must stand in before the step is
    left (``None``: the step declares none, and Core adds no rule of its own, D4).
    ``canceled_needs_operator`` is set only by :func:`legacy_step_work`: the incumbent
    ``review`` step counted a canceled Work Package only when an operator canceled it.
    ``pending_message`` too: the incumbent's own words when the step is not left yet
    (NFR-002); ``None`` gives Core's generic failure, which names the step and its states.
    ``resumed`` too: the states, other than its entry states, in which the incumbent
    ``implement`` handed a Work Package back to its performer (``in_progress``, never a
    ``claimed`` one, NFR-002); ``None`` hands back every such state the step moves out of.
    """

    id: str
    moves: tuple[tuple[str, str], ...] = ()
    completes_when: tuple[str, ...] | None = None
    canceled_needs_operator: bool = False
    pending_message: str | None = None
    resumed: tuple[str, ...] | None = None

    @property
    def moves_work_packages(self) -> bool:
        """Whether the step declares moves: it iterates Work Packages."""
        return bool(self.moves)

    def sources(self) -> tuple[str, ...]:
        """The states the step moves a Work Package out of, in authored order, each once."""
        return tuple(dict.fromkeys(source for source, _target in self.moves))

    def moves_from(self, state: str) -> tuple[tuple[str, str], ...]:
        """The moves the step declares out of ``state``, in authored order."""
        return tuple(move for move in self.moves if move[0] == state)

    def entry_states(self) -> tuple[str, ...]:
        """The states a Work Package enters the step from: sources no move of the step leads to.

        A Work Package in another source state was taken there by this step's own move
        (a claim, a start, a start of review): it is held by whoever made that move and is
        never handed out again (FR-012a).
        """
        targets = {target for _source, target in self.moves}
        return tuple(state for state in self.sources() if state not in targets)

    def resumed_states(self) -> tuple[str, ...]:
        """The states, other than its entry states, in which the step hands a Work Package back to its performer.

        Only a step that claims Work Packages resumes them (re-running the claim resumes, #8525);
        ``next`` asks this of such a step only (``decision._dispatch_states``).
        """
        entry = self.entry_states()
        held = tuple(state for state in self.sources() if state not in entry)
        if self.resumed is None:
            return held
        return tuple(state for state in held if state in self.resumed)

    def holds(self, state: str, *, operator_canceled: bool = False) -> bool:
        """Whether a Work Package standing in ``state`` meets ``completes_when`` (true when none is declared)."""
        if self.completes_when is None:
            return True
        if state not in self.completes_when:
            return False
        return not (self.canceled_needs_operator and state == _CANCELED and not operator_canceled)


@dataclass(frozen=True)
class MissionWork:
    """A Mission's steps as Core executes them over Work Packages (plan D3, D4).

    ``steps`` are the definition's ordered steps (on-demand steps are never chosen as
    an activity); ``lifecycle`` the lifecycle its moves are edges of; ``recorded`` is
    true when the definition records a lifecycle, false for the legacy reading.
    """

    lifecycle: RecordedLifecycle
    steps: tuple[StepWork, ...]
    recorded: bool

    def step(self, step_id: str) -> StepWork | None:
        return next((step for step in self.steps if step.id == step_id), None)

    @property
    def iterates_work_packages(self) -> bool:
        return any(step.moves_work_packages for step in self.steps)

    def moves_work_packages(self, step_id: str | None) -> bool:
        """Whether ``step_id`` names a step that declares moves."""
        step = self.step(step_id) if step_id else None
        return step is not None and step.moves_work_packages

    def claims(self, step: StepWork) -> bool:
        """Whether ``step`` takes Work Packages out of the lifecycle's initial state (it claims them)."""
        return any(source == self.lifecycle.initial for source, _target in step.moves)

    def verb(self, step_id: str) -> str:
        """The ``agent action`` verb that performs ``step_id`` for one Work Package (plan D5).

        The CLI verbs stay ``implement`` and ``review``: ``implement`` for a step that
        claims Work Packages (its moves leave the lifecycle's initial state), ``review``
        for any other.
        """
        step = self.step(step_id)
        return CLAIM_VERB if step is not None and self.claims(step) else REVIEW_VERB

    def handout_states(self, step: StepWork) -> tuple[str, ...]:
        """The entry states ``next`` hands a Work Package out of for ``step``: the ones its verb begins from.

        A step that claims Work Packages is performed through ``agent action implement``,
        which starts a package only from the lifecycle's initial state (a claim); any
        other entry state of the step (the foundation's ``blocked``) is not handed out, so
        ``next`` never names a package the verb then refuses. Unblocking stays a
        ``move-task``. Every other step hands out of all its entry states. The CLI verbs
        still pick a package by fixed states (``mission_runtime.resolution``); this narrows
        the hand-out to what they accept until they resolve through D3 (#8538).
        """
        entry = step.entry_states()
        if self.claims(step):
            return tuple(state for state in entry if state == self.lifecycle.initial)
        return entry

    def activity(self, state: str, *, eligible: bool = True, operator_canceled: bool = False) -> StepWork | None:
        """The step a Work Package standing in ``state`` belongs to (D3), or ``None``.

        The first step, in declaration order, that declares a move out of ``state`` and
        whose ``completes_when`` does not already hold for it. ``eligible`` is false for
        a Work Package in the initial state that cannot be claimed yet (its dependencies
        are not ready, #5669): such a package has no activity.
        """
        if not eligible:
            return None
        for step in self.steps:
            if step.moves_from(state) and not (step.completes_when is not None and step.holds(state, operator_canceled=operator_canceled)):
                return step
        return None

    def holding_step(self, state: str) -> StepWork | None:
        """The first step whose own move leads into ``state`` and declares none out of it (a Work Package held there)."""
        for step in self.steps:
            if any(target == state for _source, target in step.moves) and not step.moves_from(state):
                return step
        return None


_CANCELED = "canceled"

#: The ``agent action`` verbs (CLI entry points, not step ids; plan D5).
CLAIM_VERB = "implement"
REVIEW_VERB = "review"


def mission_work(definition: MissionDefinition | None, step_ids: Sequence[str] = ()) -> MissionWork:
    """The :class:`MissionWork` of a Mission's recorded ``definition``.

    A recorded lifecycle gives each step its declared moves and completion condition.
    A definition recorded without one, or no definition (``step_ids`` then names the
    run's steps; none named reads the incumbent :data:`INCUMBENT_STEP_IDS`), is read by
    :func:`legacy_step_work`.
    """
    if definition is not None and definition.lifecycle is not None:
        steps = tuple(StepWork(id=step.id, moves=step.work_package_moves, completes_when=step.completes_when) for step in definition.steps)
        return MissionWork(lifecycle=definition.lifecycle, steps=steps, recorded=True)
    ids = tuple(step.id for step in definition.steps) if definition is not None else (tuple(step_ids) or INCUMBENT_STEP_IDS)
    return MissionWork(lifecycle=_incumbent_lifecycle(), steps=legacy_step_work(ids), recorded=False)


#: The incumbent work-package steps, as :func:`legacy_step_work` reads them.
_INCUMBENT_IMPLEMENT = "implement"
_INCUMBENT_REVIEW = "review"
#: The steps a Mission that recorded no definition at all is read with.
INCUMBENT_STEP_IDS: tuple[str, ...] = (_INCUMBENT_IMPLEMENT, _INCUMBENT_REVIEW)


def _declares_incumbent_steps(step_ids: Iterable[str]) -> bool:
    """Whether a definition recorded without a lifecycle declares the incumbent work-package step ``implement``."""
    return _INCUMBENT_IMPLEMENT in set(step_ids)


def legacy_step_work(step_ids: Sequence[str]) -> tuple[StepWork, ...]:
    """The steps of a Mission recorded without a lifecycle, as the incumbent ran them (spec US4, NFR-002).

    Companion of :func:`legacy_interpretation`, and with it the one place a step id
    selects behaviour: a Mission whose steps include ``implement`` iterates Work
    Packages through ``implement`` and ``review`` exactly as Core did before it read
    lifecycles. Every other step, and every step of a Mission without ``implement``,
    moves none.

    * ``implement`` claims and starts a planned package and hands it to review
      (``planned -> claimed -> in_progress -> for_review``), and is left once every
      package is ``for_review``, ``approved``, ``done`` or ``canceled``.
    * ``review`` starts the review of a submitted package (``for_review -> in_review``;
      its verdict is the reviewer's own move) and is left once every package is
      ``approved`` or ``done``, or ``canceled`` by an operator.

    S4's migration (umbrella C-013) records the foundation lifecycle into these
    Missions and deletes this function.
    """
    iterates = _declares_incumbent_steps(step_ids)
    steps: list[StepWork] = []
    for step_id in step_ids:
        if iterates and step_id == _INCUMBENT_IMPLEMENT:
            steps.append(
                StepWork(
                    id=step_id,
                    moves=(("planned", "claimed"), ("claimed", "in_progress"), ("in_progress", "for_review")),
                    completes_when=("for_review", "approved", "done", _CANCELED),
                    pending_message="Not all work packages have required status (for_review, approved, or done)",
                    resumed=("in_progress",),
                )
            )
        elif iterates and step_id == _INCUMBENT_REVIEW:
            steps.append(
                StepWork(
                    id=step_id,
                    moves=(("for_review", "in_review"),),
                    completes_when=("approved", "done", _CANCELED),
                    canceled_needs_operator=True,
                    pending_message="Not all work packages are approved or done",
                )
            )
        else:
            steps.append(StepWork(id=step_id))
    return tuple(steps)
