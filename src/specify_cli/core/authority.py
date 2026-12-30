"""The authority a decision requires, and the one place Core decides it (FR-017, FR-018; Charter ADR-0097).

A lifecycle edge's ``authority`` and a step's ``role`` each name an authority *kind*
(ADR-0097 decisions 1 and 2). Core resolves who holds a kind only against the source
the project's activation names (``ActivationConfig.authoritySource``, read through the
provider seam), and only through a resolver registered for the source's URI scheme. It
never infers authority from a step name, a state, a passed guard, a capability, a
profile selection or a role pin, and it never treats the move's actor label as
authority: the actor is passed to the resolver as stated.

Core ships no resolver: nothing yet defines how a source is consulted (research R-10,
D-10). The registry here is empty, and a test registers one.

The decision (:func:`decide`) has three answers:

* **asserted**: no source is named (ordinary ungoverned operation), or the source cannot
  be queried. A named source with no resolver for its scheme, or whose resolver gives no
  answer, is reported with the notice ``AUTHORITY_SOURCE_UNAVAILABLE``; a provider that is
  unavailable is reported with its own ``CHARTER_*`` code. Neither refuses: the Operator
  ruled "Never block for now" (26 Dec 2026, Decision Moment 01MARP9T6N420K2ANDKEMJ41ED), a
  transitional departure from ADR-0097 decision 5 and Keystone D7 that is retired with
  the first real resolver.
* **verified**: the source says the actor holds the kind.
* **refused**, ``AUTHORITY_NOT_HELD`` (:class:`AuthorityNotHeld`): the source says the actor
  does not. Only a resolver produces it, so today only a test-registered one.

``force`` bridges guards, not authority (ADR-0097 decision 5; Operator ruling 26 Dec 2026,
Decision Moment 01MARP9XKE14B02Z3YSTZFY29G): no caller passes it here.

An admitted decision is shown in the move's output and recorded on the row of the move it
was decided for (:func:`row_records`, spec-kitty-events #429).
"""

from __future__ import annotations

import contextlib
import enum
import json
from collections.abc import Iterator, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from specify_cli.core.errors import StructuredError

#: What other modules use; the rest are module-level parts of the one decision. ``resolver_registered``
#: is how a resolver joins the port (none ships, FR-018), allow-listed until the first real one.
__all__ = [
    "AuthorityDecision",
    "AuthorityNotHeld",
    "AuthorityRequirement",
    "acting_for_step",
    "collect_decisions",
    "decide_all",
    "decided",
    "pending_step_requirement",
    "resolver_registered",
    "row_records",
    "settle_step",
]

#: The refusal: the named source says the actor does not hold the kind (contracts/cli.md).
AUTHORITY_NOT_HELD = "AUTHORITY_NOT_HELD"
#: The reported notice, never a refusal: a source is named but could not be queried (contracts/cli.md).
AUTHORITY_SOURCE_UNAVAILABLE = "AUTHORITY_SOURCE_UNAVAILABLE"

Actor = str | Mapping[str, str | None]
Origin = Literal["edge", "step", "act"]


class Basis(enum.StrEnum):
    """How an admitted decision's authority stands: as the actor asserted it, or as the source verified it."""

    ASSERTED = "asserted"
    VERIFIED = "verified"


class Holding(enum.Enum):
    """A resolver's answer: the actor holds the kind, does not, or the source gives no answer."""

    HOLDS = "holds"
    DOES_NOT_HOLD = "does_not_hold"
    NO_ANSWER = "no_answer"


@dataclass(frozen=True)
class AuthorityRequirement:
    """A kind of authority a decision requires, and what requires it: an edge (``"a -> b"``), a step (its id) or an operator's act (named in words)."""

    kind: str
    origin: Origin
    subject: str

    def describe(self) -> str:
        if self.origin == "act":
            return self.subject
        return f"the edge {self.subject}" if self.origin == "edge" else f"step {self.subject!r}"


@dataclass(frozen=True)
class AuthoritySource:
    """The source an activation names; ``uri`` identifies it and need not be how a resolver connects."""

    uri: str

    @property
    def scheme(self) -> str:
        return self.uri.split(":", 1)[0].lower()


@dataclass(frozen=True)
class ProviderGap:
    """The provider could not say whether a source is named: its ``CHARTER_*`` code and detail."""

    code: str
    activation: str
    detail: str


#: What the activation says about its source: none named, a named source, or a provider that could not say.
SourceSituation = AuthoritySource | ProviderGap | None


class AuthorityResolver(Protocol):
    """Answers whether ``actor`` holds ``kind`` according to ``source``; connection and credentials are the resolver's own.

    A resolver that cannot answer returns :attr:`Holding.NO_ANSWER`; an exception it raises is a
    defect, not an answer, and propagates.
    """

    def holds(self, kind: str, actor: Actor, source: AuthoritySource) -> Holding: ...


#: Resolvers by URI scheme. Core registers none (FR-018).
_RESOLVERS: dict[str, AuthorityResolver] = {}


def register_resolver(scheme: str, resolver: AuthorityResolver) -> None:
    """Make ``resolver`` answer for sources whose URI has ``scheme``."""
    _RESOLVERS[scheme.lower()] = resolver


def unregister_resolver(scheme: str) -> None:
    _RESOLVERS.pop(scheme.lower(), None)


@contextlib.contextmanager
def resolver_registered(scheme: str, resolver: AuthorityResolver) -> Iterator[None]:
    """``resolver`` answers for ``scheme`` within the block (how a test stands in for a real resolver)."""
    register_resolver(scheme, resolver)
    try:
        yield
    finally:
        unregister_resolver(scheme)


@dataclass(frozen=True)
class AuthorityNotice:
    """Why an admitted decision is asserted although a source should have answered: reported, never a refusal."""

    code: str
    message: str


@dataclass(frozen=True)
class AuthorityDecision:
    """An admitted decision that required an authority."""

    requirement: AuthorityRequirement
    actor: Actor
    basis: Basis
    source: AuthoritySource | None = None
    notice: AuthorityNotice | None = None

    @property
    def record(self) -> dict[str, str]:
        """``{kind, basis, source?}``: the value the row carries (FR-019); ``source`` only when verified."""
        record = {"kind": self.requirement.kind, "basis": self.basis.value}
        if self.basis is Basis.VERIFIED and self.source is not None:
            record["source"] = self.source.uri
        return record

    def to_output(self) -> dict[str, object]:
        """The machine-readable form a move's ``--json`` carries: the record, what required it, and any notice."""
        output: dict[str, object] = {**self.record, "required_by": self.requirement.describe()}
        if self.notice is not None:
            output["notice"] = {"code": self.notice.code, "message": self.notice.message}
        return output

    def line(self) -> str:
        """The human line a move prints."""
        text = f"Authority {self.requirement.kind!r} for {self.requirement.describe()}: {self.basis.value}"
        if self.basis is Basis.VERIFIED and self.source is not None:
            text += f" by {self.source.uri}"
        if self.notice is not None:
            text += f" ({self.notice.code}: {self.notice.message})"
        return text


class AuthorityNotHeld(StructuredError):
    """The named source answers that the actor does not hold the kind the edge or step requires; nothing was written."""

    error_code = AUTHORITY_NOT_HELD

    def __init__(self, requirement: AuthorityRequirement, actor: Actor, source: AuthoritySource) -> None:
        self.requirement = requirement
        self.actor = actor
        self.source = source
        super().__init__(
            f"[{AUTHORITY_NOT_HELD}] {requirement.describe()} requires the authority {requirement.kind!r}, which the actor "
            f"{actor_label(actor)} does not hold according to the authority source {source.uri}; nothing was written"
        )


def actor_label(actor: Actor) -> str:
    """The actor as stated, for a message: a plain identity quoted, a structured actor as compact JSON."""
    if isinstance(actor, str):
        return repr(actor)
    return json.dumps(dict(actor), sort_keys=True, separators=(",", ":"))


def decide(requirement: AuthorityRequirement, actor: Actor, situation: SourceSituation) -> AuthorityDecision:
    """Decide one requirement for ``actor`` (ADR-0097 decision 5, as the "Never block for now" ruling applies it).

    Raises :class:`AuthorityNotHeld` only when a registered resolver answers "does not hold".
    """
    if situation is None:
        return AuthorityDecision(requirement, actor, Basis.ASSERTED)
    if isinstance(situation, ProviderGap):
        notice = AuthorityNotice(
            situation.code,
            f"whether Charter activation {situation.activation} names an authority source could not be read ({situation.detail}); "
            "the decision is asserted by the actor, not verified",
        )
        return AuthorityDecision(requirement, actor, Basis.ASSERTED, notice=notice)
    resolver = _RESOLVERS.get(situation.scheme)
    if resolver is None:
        return _unqueried(requirement, actor, situation, f"Core has no resolver for its scheme {situation.scheme!r}")
    holding = resolver.holds(requirement.kind, actor, situation)
    if holding is Holding.HOLDS:
        return AuthorityDecision(requirement, actor, Basis.VERIFIED, source=situation)
    if holding is Holding.DOES_NOT_HOLD:
        raise AuthorityNotHeld(requirement, actor, situation)
    return _unqueried(requirement, actor, situation, "its resolver gave no answer")


def _unqueried(requirement: AuthorityRequirement, actor: Actor, source: AuthoritySource, why: str) -> AuthorityDecision:
    message = (
        f"the authority source {source.uri} is named but could not be queried ({why}); the authority {requirement.kind!r} is asserted by the actor, not verified"
    )
    return AuthorityDecision(requirement, actor, Basis.ASSERTED, source=source, notice=AuthorityNotice(AUTHORITY_SOURCE_UNAVAILABLE, message))


def source_situation(project_root: Path) -> SourceSituation:
    """The authority source the project's activation names, through the provider seam (FR-018).

    No pointer: no source. A provider that is unavailable, or refuses the read, is a
    :class:`ProviderGap`: the seam's own ``on_unavailable`` handling governs what the
    operation does about the provider; an authority decision goes on as asserted with
    the gap stated, and adds no refusal of its own.
    """
    from specify_cli.core import governance_provider as gp

    read = gp.authority_source(project_root)
    if isinstance(read, gp.NotEstablished):
        return None
    if isinstance(read, gp.AuthoritySourceAnswered):
        return AuthoritySource(read.uri) if read.uri is not None else None
    if isinstance(read, gp.Unavailable):
        return ProviderGap(read.code.value, read.activation, read.detail)
    return ProviderGap(read.code, read.activation, read.detail)


def decide_all(requirements: Sequence[AuthorityRequirement], actor: Actor, project_root: Path) -> tuple[AuthorityDecision, ...]:
    """Decide every requirement in order, reading the source at most once and only when one is required.

    The first refusal is raised; the admitted decisions are returned, and nothing is noted
    here: a status door hands them to :func:`settle_step` once the move they were decided
    for is written, which notes them for the operation's output (:func:`collect_decisions`)
    and settles a step role among them.
    """
    if not requirements:
        return ()
    situation = source_situation(project_root)
    return tuple(decide(requirement, actor, situation) for requirement in requirements)


def row_records(decisions: Sequence[AuthorityDecision], moves: Sequence[tuple[str, str]]) -> list[dict[str, str] | None]:
    """The authority record of each ``(from, to)`` move's row, in order; ``None`` for a move that required none.

    A row carries one record: the authority of its own edge. The role of the step the operation acts for is
    decided with the first move, so it goes on the first move's row when that edge declares none itself.
    """
    edges = {decision.requirement.subject: decision.record for decision in decisions if decision.requirement.origin == "edge"}
    role = next((decision.record for decision in decisions if decision.requirement.origin == "step"), None)
    return [edges.get(f"{source} -> {target}", role if index == 0 else None) for index, (source, target) in enumerate(moves)]


def settle_step(decisions: Sequence[AuthorityDecision]) -> None:
    """Note *decisions* for the operation's output and mark the open step's role decided, once their move is written.

    Called by a status door after its write, and only then: a move refused or failed after
    its decisions were made notes none of them and leaves the step's role pending, so the
    operation's next move decides it again, no decision is reported for a move that was
    not made, and a retry that is written reports its decisions once.
    """
    noted = _DECIDED.get()
    if noted is not None:
        noted.extend(decisions)
    acting = _ACTING.get()
    if acting is not None and acting.decision is None:
        acting.decision = next((decision for decision in decisions if decision.requirement == acting.requirement), None)


@dataclass
class ActingStep:
    """The step an operation acts for, and its role's decision once a move of the step was decided."""

    requirement: AuthorityRequirement
    decision: AuthorityDecision | None = None


_ACTING: ContextVar[ActingStep | None] = ContextVar("authority_acting_step", default=None)


@contextlib.contextmanager
def acting_for_step(requirement: AuthorityRequirement) -> Iterator[ActingStep]:
    """Within, the moves made are the step's own: its role is decided with the first move's edges, at the status door.

    A step's role is the authority its decisions require (ADR-0097 decision 1), and the step
    decides when it moves a Work Package (decision 2). An operation that makes no move (a
    resume) therefore decides nothing; the first move decides the role once, before the
    edge's own authority, so a refusal names which of the two failed.
    """
    acting = ActingStep(requirement)
    token = _ACTING.set(acting)
    try:
        yield acting
    finally:
        _ACTING.reset(token)


def pending_step_requirement() -> AuthorityRequirement | None:
    """The role of the step the open operation acts for, until a move of it has been decided; ``None`` otherwise."""
    acting = _ACTING.get()
    return acting.requirement if acting is not None and acting.decision is None else None


_DECIDED: ContextVar[list[AuthorityDecision] | None] = ContextVar("authority_decisions", default=None)


@contextlib.contextmanager
def collect_decisions() -> Iterator[list[AuthorityDecision]]:
    """Within, the decisions of every written move (:func:`settle_step`) are noted in the yielded list, for the command's output; a nested use joins it."""
    current = _DECIDED.get()
    if current is not None:
        yield current
        return
    noted: list[AuthorityDecision] = []
    token = _DECIDED.set(noted)
    try:
        yield noted
    finally:
        _DECIDED.reset(token)


def decided() -> tuple[AuthorityDecision, ...]:
    """The decisions of the moves written so far in the open operation; empty outside one."""
    return tuple(_DECIDED.get() or ())
