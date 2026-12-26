"""Which governance provider a project has, and what it answers.

A project is governed through a provider when it carries the tracked pointer
``.kittify/charter/charter-service.json``, naming the Charter activation it uses
(the file First Contact writes). That file is the one discriminator between the
three situations Core keeps apart:

* **No provider established** -- no pointer. An ordinary operating condition:
  Core runs with what the project itself supplies.
* **Established, answering** -- the provider answers the question asked, with
  guidance, with an authoritative determination that nothing applies, or with
  an explicit refusal.
* **Established, unavailable** -- the pointer is present but no answer could be
  obtained. This is never read as "nothing applies".

The pointer also carries the project's one statement about unavailability,
``on_unavailable: refuse | report`` (default ``refuse``). It decides whether an
operation that *consults for guidance* continues with a stated gap. It never
makes a required input optional, and it never overrides a provider's explicit
refusal.

Core holds no copy of the activation and no fallback resolver: when a provider is
established, nothing local is consulted in its place.

**Work in flight keeps its recorded definition** (the Architect's ruling of
23 December 2026 on #8455, "Continue with a stated gap"). When the live activation
no longer puts a Mission's type in force (``CHARTER_MISSION_TYPE_NOT_IN_FORCE``), an
operation on a Mission that already exists continues under the definition recorded
at its creation, with the gap stated (:class:`NotInForce`): no live guidance is
delivered for it, and the operator and the performer are both told so. Creating a
Mission of that type still refuses (:func:`provided_definition`), and every other
explicit refusal still refuses.

Within one operation (:func:`one_consultation_per_operation`) each question is
asked once, and the answer that decided whether the operation may proceed is the
one its prompt carries (NFR-002). Every read is bounded by the Charter client's
own request timeouts (``charter_provider.REQUEST_TIMEOUT``).
"""

from __future__ import annotations

import atexit
import contextlib
import enum
import json
import tempfile
from collections.abc import Iterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from kernel.tree_removal import remove_tool_owned_tree
from specify_cli.core.errors import StructuredError

if TYPE_CHECKING:
    from runtime.next.mission_definition import MissionDefinition
    from specify_cli.core.charter_provider import OfferedMissionTypes, RecordedDefinition

#: The tracked pointer a governed project carries (the path First Contact uses).
POINTER_PATH = Path(".kittify") / "charter" / "charter-service.json"

#: The stable code for "no governance provider is established" (provider states
#: family, NFR-003), used where an operation exists only to read the provider.
NOT_ESTABLISHED_CODE = "CHARTER_PROVIDER_NOT_ESTABLISHED"

OnUnavailable = Literal["refuse", "report"]
_ON_UNAVAILABLE_VALUES: tuple[OnUnavailable, ...] = ("refuse", "report")


class UnavailableCode(enum.StrEnum):
    """Why an established provider gave no answer."""

    POINTER_UNREADABLE = "CHARTER_POINTER_UNREADABLE"
    CLIENT_MISSING = "CHARTER_CLIENT_MISSING"
    NOT_CONFIGURED = "CHARTER_NOT_CONFIGURED"
    NO_ANSWER = "CHARTER_NO_ANSWER"
    CONTRACT_MISMATCH = "CHARTER_CONTRACT_MISMATCH"


@dataclass(frozen=True)
class Pointer:
    """What the tracked pointer says: the activation used, and the statement about unavailability."""

    activation_id: str
    revision: str
    on_unavailable: OnUnavailable = "refuse"


@dataclass(frozen=True)
class NotEstablished:
    """No governance provider is established for this project."""


@dataclass(frozen=True)
class Established:
    """A provider is established. ``fault`` is set when the pointer itself cannot be read."""

    pointer: Pointer | None
    fault: str | None = None

    @property
    def activation(self) -> str:
        return self.pointer.activation_id if self.pointer is not None else "(unreadable pointer)"

    @property
    def on_unavailable(self) -> OnUnavailable:
        # A pointer that cannot be read states nothing, so the default holds.
        return self.pointer.on_unavailable if self.pointer is not None else "refuse"


ProviderState = NotEstablished | Established


@dataclass(frozen=True)
class Answered:
    """The provider's guidance for the question asked."""

    activation: str
    revision: str
    governance_fingerprint: str
    text: str


@dataclass(frozen=True)
class NothingApplies:
    """The provider determined, authoritatively, that no guidance applies to the question."""

    activation: str
    revision: str
    governance_fingerprint: str


@dataclass(frozen=True)
class ProviderRefused:
    """The provider answered with an explicit refusal."""

    activation: str
    code: str
    detail: str


@dataclass(frozen=True)
class Unavailable:
    """The provider is established and could not be asked, or did not answer."""

    activation: str
    code: UnavailableCode
    detail: str
    on_unavailable: OnUnavailable


@dataclass(frozen=True)
class NotInForce:
    """The live activation no longer puts an existing Mission's type in force: a stated gap.

    The Mission continues under its recorded definition; no live guidance applies
    to it (ruling of 23 December 2026 on #8455).
    """

    activation: str
    code: str
    detail: str


Guidance = NotEstablished | Answered | NothingApplies | ProviderRefused | Unavailable | NotInForce


def for_work_in_flight(guidance: Guidance) -> Guidance:
    """The answer for an operation on a Mission that already exists.

    A refusal because the live activation no longer puts the type in force becomes
    :class:`NotInForce`, a stated gap; every other answer is returned unchanged.
    """
    from specify_cli.core.charter_provider import MISSION_TYPE_NOT_IN_FORCE  # noqa: PLC0415 -- the provider's one code authority

    if isinstance(guidance, ProviderRefused) and guidance.code == MISSION_TYPE_NOT_IN_FORCE:
        return NotInForce(guidance.activation, guidance.code, guidance.detail)
    return guidance


@dataclass(frozen=True)
class ProfileAnswered:
    """The agent profile in force under the activation, as the provider serves it.

    ``profile`` carries the provider's profile fields as served; Core presents
    them and resolves nothing of its own (FR-020).
    """

    activation: str
    revision: str
    governance_fingerprint: str
    profile_id: str
    profile: Mapping[str, object]


ProfileRead = NotEstablished | ProfileAnswered | ProviderRefused | Unavailable


@dataclass(frozen=True)
class AuthoritySourceAnswered:
    """What the activation the pointer names says about its authority source (Charter ADR-0097 decision 3).

    ``uri`` is ``ActivationConfig.authoritySource.uri`` as served by ``getActivation``, covered by
    ``revision``; ``None`` when the activation names no source. Charter never contacts it, and
    neither does this read: resolving a holder is :mod:`specify_cli.core.authority`'s port.
    """

    activation: str
    revision: str
    uri: str | None


AuthoritySourceRead = NotEstablished | AuthoritySourceAnswered | ProviderRefused | Unavailable


class GovernanceRefusal(StructuredError):
    """An operation that needs the provider cannot proceed; nothing has been changed."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = code


def provider_state(project_root: Path) -> ProviderState:
    """The governance provider situation of ``project_root``, by its tracked pointer."""
    path = project_root / POINTER_PATH
    if not path.exists():
        return NotEstablished()
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return Established(pointer=None, fault=f"{POINTER_PATH.as_posix()} cannot be read: {exc}")
    if not isinstance(record, dict):
        return Established(pointer=None, fault=f"{POINTER_PATH.as_posix()} is not a JSON object")
    activation_id, revision = record.get("activation_id"), record.get("revision")
    on_unavailable = record.get("on_unavailable", "refuse")
    if not isinstance(activation_id, str) or not activation_id or not isinstance(revision, str):
        return Established(pointer=None, fault=f"{POINTER_PATH.as_posix()} names no activation_id and revision")
    if on_unavailable not in _ON_UNAVAILABLE_VALUES:
        return Established(pointer=None, fault=f"{POINTER_PATH.as_posix()}: on_unavailable must be 'refuse' or 'report', not {on_unavailable!r}")
    return Established(pointer=Pointer(activation_id=activation_id, revision=revision, on_unavailable=on_unavailable))


_Question = tuple[str | None, str | None]
_ANSWERS: ContextVar[dict[_Question, Guidance] | None] = ContextVar("governance_answers", default=None)
#: The authority source read within the open operation, by project root (asked at most once).
_SOURCES: ContextVar[dict[Path, AuthoritySourceRead] | None] = ContextVar("governance_authority_sources", default=None)


@contextlib.contextmanager
def one_consultation_per_operation() -> Iterator[None]:
    """Within, the provider is asked each question at most once (NFR-002).

    An operation that checks the provider's answer before it acts (``preflight``)
    and then delivers it in a prompt (``consult``) asks once: the prompt carries
    the very answer the check accepted. Usable as a decorator on a command; a
    nested use joins the operation already open.
    """
    if _ANSWERS.get() is not None:
        yield
        return
    token = _ANSWERS.set({})
    sources = _SOURCES.set({})
    try:
        yield
    finally:
        _SOURCES.reset(sources)
        _ANSWERS.reset(token)


def consult(project_root: Path, *, mission_type: str | None, action: str | None) -> Guidance:
    """Ask the established provider what applies to ``action`` of ``mission_type``.

    Never raises for an unavailable provider: unavailability is a result, reported
    with its code, so no caller can mistake it for "nothing applies".
    """
    state = provider_state(project_root)
    if isinstance(state, NotEstablished):
        return state
    if state.pointer is None:
        return Unavailable(state.activation, UnavailableCode.POINTER_UNREADABLE, state.fault or "", state.on_unavailable)
    answers = _ANSWERS.get()
    question: _Question = (mission_type, action)
    if answers is not None and question in answers:
        return answers[question]
    guidance = _ask(state, mission_type=mission_type, action=action)
    if answers is not None:
        answers[question] = guidance
    return guidance


def read_profile(project_root: Path, profile_id: str) -> ProfileRead:
    """The agent profile ``profile_id`` in force under the project's activation, as the provider serves it.

    Nothing local is read in its place: no provider established is a result of
    its own, and an unavailable provider is reported with its code (FR-020).
    """
    state = provider_state(project_root)
    if isinstance(state, NotEstablished):
        return state
    if state.pointer is None:
        return Unavailable(state.activation, UnavailableCode.POINTER_UNREADABLE, state.fault or "", state.on_unavailable)
    return _read_profile(state, profile_id)


def authority_source(project_root: Path) -> AuthoritySourceRead:
    """The authority source the project's activation names, read through the provider (FR-018).

    No pointer: :class:`NotEstablished`, so no source. An unreadable pointer or a provider
    that gives no answer is :class:`Unavailable`, a refusal :class:`ProviderRefused`; the
    caller decides what follows from either (:mod:`specify_cli.core.authority`). Within one
    operation (:func:`one_consultation_per_operation`) it is read once.
    """
    state = provider_state(project_root)
    if isinstance(state, NotEstablished):
        return state
    if state.pointer is None:
        return Unavailable(state.activation, UnavailableCode.POINTER_UNREADABLE, state.fault or "", state.on_unavailable)
    sources = _SOURCES.get()
    key = project_root.resolve()
    if sources is not None and key in sources:
        return sources[key]
    from specify_cli.core import charter_provider

    read: AuthoritySourceRead = charter_provider.read_authority_source(state)
    if sources is not None:
        sources[key] = read
    return read


def _ask(state: Established, *, mission_type: str | None, action: str | None) -> Guidance:
    """The consultation itself, through the Charter client."""
    from specify_cli.core import charter_provider

    guidance: Guidance = charter_provider.consult(state, mission_type=mission_type, action=action)
    return guidance


def _read_profile(state: Established, profile_id: str) -> ProfileRead:
    """The profile read itself, through the Charter client."""
    from specify_cli.core import charter_provider

    read: ProfileRead = charter_provider.read_profile(state, profile_id)
    return read


#: What a refusal leaves behind, for an operation that refuses before it writes anything.
NOTHING_CHANGED = "Nothing was changed."


def preflight(project_root: Path, *, mission_type: str | None, action: str | None, operation: str, outcome: str = NOTHING_CHANGED) -> Guidance:
    """Consult before an operation hands work to a performer; refuse before its work moves.

    Refuses when the provider explicitly refuses, and when it is unavailable and the
    project's statement is ``refuse``. Otherwise returns the guidance for the caller
    to deliver, including a stated gap under ``report``. ``outcome`` is what the
    refusal tells the operator was left as it was; the caller states it, because
    only the caller knows what it records about a refused invocation.
    """
    # Every caller acts on a Mission that already exists (``next``, a step's prompt,
    # ``agent action implement/review``): a type the live activation dropped is a gap.
    guidance = for_work_in_flight(consult(project_root, mission_type=mission_type, action=action))
    if isinstance(guidance, ProviderRefused):
        raise GovernanceRefusal(
            guidance.code,
            f"{operation} refused: the governance provider (Charter activation {guidance.activation}) refused: {guidance.detail}. {outcome}",
        )
    if isinstance(guidance, Unavailable) and guidance.on_unavailable == "refuse":
        raise GovernanceRefusal(guidance.code.value, _unavailable_refusal(guidance, operation, outcome))
    return guidance


def provided_definition(project_root: Path, mission_type: str, *, operation: str) -> RecordedDefinition | None:
    """The Mission Type definition a governed project's provider supplies, written into a scratch directory.

    ``None`` when no provider is established: the project supplies its own. For a
    governed project the definition is a required input, so the project's
    ``on_unavailable`` statement does not apply: without it the Mission cannot be
    created, and nothing local stands in for it.
    """
    from specify_cli.core import charter_provider

    state = provider_state(project_root)
    if isinstance(state, NotEstablished):
        return None
    if state.pointer is None:
        code, detail = UnavailableCode.POINTER_UNREADABLE.value, state.fault or ""
    else:
        workdir = Path(tempfile.mkdtemp(prefix="spec-kitty-definition-"))
        atexit.register(remove_tool_owned_tree, workdir, tool_root=workdir, reason="scratch copy of a provider-supplied Mission Type definition", best_effort=True)
        result = charter_provider.obtain_definition(state, mission_type, workdir)
        if isinstance(result, charter_provider.RecordedDefinition):
            return result
        code = result.code.value if isinstance(result, Unavailable) else result.code
        detail = result.detail
    raise GovernanceRefusal(
        code,
        f"{operation} refused: this project is governed through Charter activation {state.activation}, "
        f"which must supply the {mission_type} Mission Type definition, and it did not ({code}: {detail}). "
        "A local definition is not used in its place. Nothing was changed.",
    )


@dataclass(frozen=True)
class ServedDefinition:
    """A Mission Type definition Charter served, loaded and checked, with its provenance."""

    definition: MissionDefinition
    #: The provenance a Mission records for it (``source`` is ``charter``).
    provenance: dict[str, str]


def served_definition(project_root: Path, mission_type: str, *, operation: str) -> ServedDefinition | None:
    """The definition a governed project's Charter activation serves for ``mission_type``: the one read every surface uses (#8541).

    ``None`` when no provider is established. Refuses as :func:`provided_definition`
    does, and raises ``MissionDefinitionIdMismatchError`` when Charter served a
    definition of another Mission Type: create, record, show and design-context
    never use a definition whose id is not the one they asked for.
    """
    from runtime.next.mission_definition import MissionDefinitionIdMismatchError, load_mission_definition

    recorded = provided_definition(project_root, mission_type, operation=operation)
    if recorded is None:
        return None
    definition = load_mission_definition(recorded.directory)
    if definition.id != mission_type:
        raise MissionDefinitionIdMismatchError(
            f"{operation} refused: Charter activation {recorded.activation} served a definition of "
            f"Mission Type {definition.id!r} for {mission_type!r}. Nothing was changed."
        )
    provenance = {
        "source": "charter",
        "activation": recorded.activation,
        "revision": recorded.revision,
        "governance_fingerprint": recorded.governance_fingerprint,
        "source_fingerprint": recorded.source_fingerprint,
        "pack": recorded.pack_id,
    }
    if recorded.lifecycle_pack is not None:
        # The lifecycle may come from another pack of the type's depends_on closure; the record names it by bare id.
        provenance["lifecycle_pack"] = recorded.lifecycle_pack
    # Execution of the pack's code is granted in the project (FR-007): the activation that served it
    # grants nothing, so the copy carries a grant only when the project recorded one for this pack and revision.
    from specify_cli.core.execution_grants import with_project_grant

    return ServedDefinition(with_project_grant(project_root, definition, recorded.pack_id), provenance)


def offered_mission_types(project_root: Path, *, operation: str) -> OfferedMissionTypes | None:
    """The Mission Types a governed project's activation puts in force.

    ``None`` when no provider is established: the project supplies its own. A
    governed project's offering is Charter's to answer; nothing local stands in for
    it, so a refusal or an unavailable provider refuses the read with its code.
    """
    from specify_cli.core import charter_provider

    state = provider_state(project_root)
    if isinstance(state, NotEstablished):
        return None
    if state.pointer is None:
        code, detail = UnavailableCode.POINTER_UNREADABLE.value, state.fault or ""
    else:
        result = charter_provider.list_mission_types(state)
        if isinstance(result, charter_provider.OfferedMissionTypes):
            return result
        code = result.code.value if isinstance(result, Unavailable) else result.code
        detail = result.detail
    raise GovernanceRefusal(
        code,
        f"{operation} refused: this project is governed through Charter activation {state.activation}, "
        f"which answers which Mission Types are in force, and it did not ({code}: {detail}). "
        "The local .kittify/mission-types/ store is not shown in its place. Nothing was changed.",
    )


#: A local Mission Type definition offered where Charter supplies them (commission Q6).
LOCAL_DEFINITION_GOVERNED = "MISSION_DEFINITION_GOVERNED"


def local_definition_refusal(project_root: Path, operation: str) -> GovernanceRefusal | None:
    """The refusal of a local definition in a governed project, or ``None`` when none is established.

    In a governed project Charter supplies the Mission Type definitions: a local one
    would be an authority competing with it, and create would not use it anyway.
    """
    state = provider_state(project_root)
    if isinstance(state, NotEstablished):
        return None
    return GovernanceRefusal(
        LOCAL_DEFINITION_GOVERNED,
        f"{operation} refused: this project is governed through Charter activation {state.activation}, "
        "which supplies its Mission Type definitions; a local definition is not used in their place. "
        f"To use a Mission Type, register the pack that holds it with Charter and put it in force in activation {state.activation} "
        "(docs/guides/how-to/governance/connect-to-a-charter-service.md). Nothing was changed.",
    )


def record_command(project_root: Path, mission: str = "<mission>", *, untyped: bool = False) -> str:
    """The ``mission-type record`` command this project accepts, for remediation text (Afterimage R2).

    In a governed project Charter supplies the definition, so the command takes no path (a
    path is refused); ``untyped`` adds ``--mission-type <id>`` for a Mission whose
    ``meta.json`` names no type. Otherwise the operator names the definition to record.
    """
    if isinstance(provider_state(project_root), NotEstablished):
        return f"spec-kitty mission-type record {mission} <definition>"
    return f"spec-kitty mission-type record {mission}" + (" --mission-type <id>" if untyped else "")


def _situation(guidance: Unavailable) -> str:
    """Why the governance is missing, in words that keep incompatibility apart from unreachability."""
    if guidance.code is UnavailableCode.CONTRACT_MISMATCH:
        return "it answers on a contract this Core cannot read"
    return "it could not be asked"


def _unavailable_refusal(guidance: Unavailable, operation: str, outcome: str) -> str:
    return (
        f"{operation} refused: this project is governed through Charter activation {guidance.activation}, "
        f"and {_situation(guidance)} ({guidance.code.value}: {guidance.detail}). {outcome} "
        f'To continue with the gap stated instead, set "on_unavailable": "report" in {POINTER_PATH.as_posix()}.'
    )


def gap_notice(guidance: Guidance, operation: str) -> str | None:
    """The operator's statement that ``operation`` goes on without the governance it is subject to.

    Under ``report`` an operation that hands work to a performer continues when the
    provider is unavailable; the performer's prompt states the gap, and this line
    states it to whoever ran the command, so governed work never turns ungoverned
    unannounced. ``None`` when nothing is missing.
    """
    if isinstance(guidance, NotInForce):
        return (
            f"Warning: {guidance.code}: {operation} continues under the Mission's recorded definition WITHOUT live "
            f"governance: Charter activation {guidance.activation} no longer puts its Mission Type in force ({guidance.detail}). "
            "The performer's prompt states the gap. To govern it again, put the Mission Type back in force in Charter."
        )
    if not isinstance(guidance, Unavailable):
        return None
    return (
        f"Warning: {guidance.code.value}: {operation} continues WITHOUT the governance of Charter activation "
        f"{guidance.activation}: {_situation(guidance)} ({guidance.detail}). The performer's prompt states the gap. "
        f'To refuse instead, set "on_unavailable": "refuse" in {POINTER_PATH.as_posix()}.'
    )


def gap_record(guidance: Guidance) -> dict[str, str] | None:
    """The machine-readable form of :func:`gap_notice`: ``{code, activation, detail}``, or ``None``.

    A JSON result carries it as ``governance_gap`` exactly when the operation goes on
    without the governance it is subject to, so an orchestrator reading stdout sees the
    gap the operator is warned of on stderr.
    """
    if isinstance(guidance, NotInForce):
        return {"code": guidance.code, "activation": guidance.activation, "detail": guidance.detail}
    if isinstance(guidance, Unavailable):
        return {"code": guidance.code.value, "activation": guidance.activation, "detail": guidance.detail}
    return None


def render(guidance: Guidance) -> str | None:
    """The guidance section a performer receives, or ``None`` when no provider is established."""
    if isinstance(guidance, NotEstablished):
        return None
    if isinstance(guidance, Answered):
        provenance = f"revision {guidance.revision}, governance {guidance.governance_fingerprint}"
        return f"Governance from Charter activation {guidance.activation} ({provenance}):\n\n{guidance.text}"
    if isinstance(guidance, NothingApplies):
        return (
            f"Governance: Charter activation {guidance.activation} (revision {guidance.revision}, "
            f"governance {guidance.governance_fingerprint}) determined that no governance applies to this step."
        )
    if isinstance(guidance, ProviderRefused):
        return f"Governance: REFUSED by Charter activation {guidance.activation} ({guidance.code}: {guidance.detail})."
    if isinstance(guidance, NotInForce):
        return (
            f"Governance: NOT IN FORCE. Charter activation {guidance.activation} no longer puts this Mission's type in force "
            f"({guidance.code}: {guidance.detail}). The Mission continues under the definition recorded at its creation, "
            "and no live governance is delivered for this step."
        )
    return (
        f"Governance: UNAVAILABLE. This project is governed through Charter activation {guidance.activation}, "
        f"and {_situation(guidance)} ({guidance.code.value}: {guidance.detail}). "
        "Obligations may apply to this step that this prompt does not show."
    )
