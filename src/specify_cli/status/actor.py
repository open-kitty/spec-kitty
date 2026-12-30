"""The structured status actor and the role rule (#6400).

The one actor-building authority for status transitions and annotations written by
agent and operator commands (FR-004). ``status.emit.build_resolved_actor`` and
``build_self_asserting_actor`` are thin delegates to :func:`compose_status_actor` and
:func:`build_status_actor`.

Writers emit ``{tool, role, profile, profile_source, model}`` (#6721). ``profile`` comes from the
dispatch binding (``--invocation-id`` or ``--profile``), else the profile segment of a compact
``--agent``, else the default below; ``profile_source`` (:class:`~specify_cli.status.models.ProfileSource`)
says which. A default ``unknown`` profile is replaced by the one the work package's frontmatter plans,
where the row is recorded and its work package known (:func:`with_planned_profile`).

* ``role`` comes from the action (:func:`role_for_hop`), never from the profile (FR-006).
* Every actor records a profile (Operator ruling, 28 Dec 2026). When none is asserted,
  :func:`compose_status_actor` applies the one default: a person's stand-in records its person
  profile (Decision Moment 01MAVAQ05FVZTF92BXMWVY8KN1: ``user`` and ``implement-command``
  record ``human``, ``operator`` records ``operator``, :data:`PERSON_PROFILES`), so
  ``review-independent`` can separate a person from an agent; a system write records the
  placeholder ``system``; any other agent or person actor records the placeholder ``unknown``.
  Its ``profile_source`` is ``unknown`` (Operator ruling, 30 Dec 2026). A placeholder
  (``models.PLACEHOLDER_PROFILES``) is never a description of who acted: every
  identity reader treats it as absent, so it never proves independence. ``model`` is never
  synthesized (C-002/C-007).
* Two builders: :func:`build_status_actor` is strict (an explicit operator ``--agent``
  that does not parse raises) and :func:`actor_from_option` is lenient (free text and
  recorded identities that do not parse are kept whole as ``tool``). Only this module
  decides that fallback; every dict goes through :func:`compose_status_actor`.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from .lane_reader import CanonicalStatusNotFoundError, get_wp_lane
from .models import (
    MIGRATION_ACTOR_PREFIX,
    SYSTEM_PROFILE,
    UNKNOWN_PROFILE,
    Lane,
    ProfileSource,
    actor_full_identity,
    parse_agent_boundary_string,
    refuse_seed_shaped_identity,
)
from .resolved_binding import ResolvedBinding
from .transitions import resolve_lane_alias

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork
    from .models import ActorField, EventStream, InnerStateChanged, StatusEvent

__all__ = [
    "ActorRole",
    "actor_from_option",
    "build_status_actor",
    "build_system_actor",
    "default_profile",
    "MERGE_ACTOR",
    "PERSON_PROFILES",
    "compose_status_actor",
    "recorded_identity",
    "role_for_hop",
    "role_for_wp",
    "with_planned_profile",
]


#: The profile a person's stand-in tool records when no profile is asserted (Decision Moment 01MAVAQ05FVZTF92BXMWVY8KN1):
#: ``user`` is written when nobody passed ``--agent`` (a person at the CLI); ``operator`` when acting on operator authority.
#: ``implement-command`` is the stand-in ``spec-kitty implement`` records when nobody passed ``--agent``.
PERSON_PROFILES: dict[str, str] = {"user": "human", "human": "human", "implement-command": "human", "operator": "operator"}

#: The identity every merge-time bookkeeping write records (#6722). It stays a plain
#: string -- the readers project the structured actor back to it -- and both emits and the
#: done-write refusal probe build their actor from this one value. It lives here, below
#: ``consolidation``, so ``runtime`` can recognise a system ``done`` write by actor.
MERGE_ACTOR = "merge"


class ActorRole(StrEnum):
    """The closed role vocabulary: what kind of agency wrote the event (FR-006).

    ``implementer`` and ``reviewer`` are set by the action (:func:`role_for_hop`),
    never by the profile. ``system`` is set only by :func:`build_system_actor`: the
    program wrote the event, with no agent dispatch behind it, either on its own (a
    seed, a recovery catch-up, consolidation bookkeeping) or on the operator's behalf
    (an attestation, whose ``tool`` is the operator identity it records) (#6722).
    """

    IMPLEMENTER = "implementer"
    REVIEWER = "reviewer"
    SYSTEM = "system"


def role_for_hop(work: MissionWork, from_lane: str | Lane | None, to_lane: str | Lane, *, records_review_verdict: bool = False) -> str:
    """The actor role for a ``from_lane -> to_lane`` hop.

    ``reviewer`` for a hop the Mission's steps make a review act (``MissionWork.is_review_act``:
    starting a review, deciding it, an approval, and any move while a reviewer holds the
    Work Package), and for any hop whose event records a review verdict (``records_review_verdict``): a rejection
    straight out of ``for_review`` names its actor as the reviewer in the same event's
    ``review_result``, so the role must agree (#8099). ``implementer`` for every other
    hop, including a forced operator rewind that carries no verdict (#6955). Lane
    names are normalized first.
    """
    target = resolve_lane_alias(str(to_lane))
    source = resolve_lane_alias(str(from_lane)) if from_lane is not None else None
    if records_review_verdict or work.is_review_act(source or "", target):
        return str(ActorRole.REVIEWER)
    return str(ActorRole.IMPLEMENTER)


def role_for_wp(feature_dir: Path, wp_id: str, to_lane: str | Lane | None = None, *, records_review_verdict: bool = False) -> str:
    """The actor role for a write on ``wp_id``, read off its current lane once (FR-006).

    For a transition (``to_lane`` given) this is :func:`role_for_hop` from the current
    lane. For a note (no ``to_lane``) it is ``reviewer`` while a reviewer holds the WP
    (``MissionWork.held_states``), else ``implementer``. A Mission with no event log yet has no current lane (the WP
    cannot be in review).
    """
    try:
        current: str | None = str(get_wp_lane(feature_dir, wp_id))
    except CanonicalStatusNotFoundError:
        current = None
    from .emit import resolve_mission_work  # noqa: PLC0415 -- emit imports this module

    work = resolve_mission_work(feature_dir)
    if to_lane is not None:
        return role_for_hop(work, current, to_lane, records_review_verdict=records_review_verdict)
    return str(ActorRole.REVIEWER) if current in work.held_states() else str(ActorRole.IMPLEMENTER)


def compose_status_actor(
    *,
    role: str,
    tool: str | None,
    binding: ResolvedBinding | None,
    agent_profile: str | None = None,
    agent_model: str | None = None,
    agent_profile_source: ProfileSource = ProfileSource.AGENT_STRING,
) -> dict[str, str | None]:
    """Assemble the ``{role, profile, profile_source, tool, model}`` actor from an already-parsed tool.

    The dispatch-resolved ``binding`` wins for ``profile`` and ``model``; the
    self-asserted ``agent_profile`` / ``agent_model`` (parsed from a compact ``--agent``)
    only fill a gap it leaves open. Empty strings count as absent. With no profile from
    either, :func:`default_profile` supplies one, so every actor records a profile.
    ``profile_source`` names the input that gave the profile: the binding's own source,
    *agent_profile_source*, or ``unknown`` for a default.
    """
    binding_profile = binding.agent_profile if binding is not None else None
    binding_model = binding.model if binding is not None else None
    if binding is not None and binding_profile:
        profile, source = binding_profile, binding.profile_source or ProfileSource.UNKNOWN
    elif agent_profile:
        profile, source = agent_profile, agent_profile_source
    else:
        profile, source = default_profile(role=role, tool=tool), ProfileSource.UNKNOWN
    return {
        "role": role,
        "profile": profile,
        "profile_source": str(source),
        "tool": tool,
        "model": binding_model or agent_model or None,
    }


def default_profile(*, role: str, tool: str | None) -> str:
    """The profile an actor records when none was asserted: the one default (Operator ruling, 28 Dec 2026).

    A system write records ``system``; a person's stand-in tool its person profile
    (:data:`PERSON_PROFILES`); any other actor ``unknown``. ``system`` and ``unknown`` are
    placeholders (``models.PLACEHOLDER_PROFILES``) that never separate two actors.
    """
    if role == ActorRole.SYSTEM:
        return SYSTEM_PROFILE
    return PERSON_PROFILES.get(tool or "", UNKNOWN_PROFILE)


def build_status_actor(
    *,
    role: str,
    agent: str | None,
    fallback_tool: str | None,
    binding: ResolvedBinding | None,
) -> dict[str, str | None]:
    """Build the status actor from a compact ``--agent`` value (FR-004).

    Only the parsed **bare** tool reaches ``tool`` (#2861); ``fallback_tool`` (for
    example ``"user"``) carries the slot when no ``agent`` is given. An ``agent`` with
    an empty tool segment raises :class:`ValueError` (from
    :func:`~specify_cli.status.models.parse_agent_boundary_string`).
    """
    parsed_tool: str | None = None
    agent_model: str | None = None
    agent_profile: str | None = None
    if agent:
        parsed_tool, agent_model, agent_profile, _role = parse_agent_boundary_string(agent)
    return compose_status_actor(
        role=role,
        tool=parsed_tool or fallback_tool,
        binding=binding,
        agent_profile=agent_profile,
        agent_model=agent_model,
    )


def build_system_actor(tool: str) -> dict[str, str | None]:
    """The structured actor of a system write (#6722): ``{tool, role: system, profile: system, profile_source: unknown, model: null}``.

    The same shape the agent and operator paths record, so no consumer branches
    on who wrote the event. ``tool`` is the identity the writer records, kept **whole**:
    a ``migration:<id>`` seed identity is never routed through
    :func:`~specify_cli.status.models.parse_agent_boundary_string`, which would split it
    into a tool and a model and quietly stop it being a seed.

    ``profile`` and ``model`` are not arguments: a system writer has no dispatch binding.
    ``profile`` is the placeholder ``system`` (:func:`default_profile`), which never proves
    independence; ``model`` stays ``None``. A blank identity raises rather than recording an
    actor that names nobody.
    """
    identity = tool.strip()
    if not identity:
        raise ValueError("system actor requires a non-blank tool identity")
    return compose_status_actor(role=str(ActorRole.SYSTEM), tool=identity, binding=None)


#: Segments of the compact ``tool:model:profile:role`` form; a value with more is not one.
_COMPACT_AGENT_SEGMENTS = 4


def actor_from_option(
    actor: str, role: str, *, binding: ResolvedBinding | None = None, recorded: bool = False, recorded_source: ProfileSource = ProfileSource.UNKNOWN
) -> dict[str, str | None]:
    """The lenient builder: the structured actor of a free-text or recorded identity (#6400, FR-011).

    Used for ``agent status emit --actor`` and an identity read back from the record
    (a recorded reviewer or agent).

    Caller-supplied values FAIL CLOSED (#6754): a value shaped like a reconstruction
    seed is refused, because only an in-process migration may write one. A caller that
    is replaying an identity it read *out of the log* passes ``recorded=True`` and the
    value is kept whole, so a recorded seed stays a seed. Every other caller refuses.

    The value is kept whole as ``tool`` (``profile`` and ``model`` from ``binding`` only) when it:

    * starts with :data:`~specify_cli.status.models.MIGRATION_ACTOR_PREFIX` — reachable
      only with ``recorded=True``, which is how a recorded seed keeps its status;
    * has more than four ``:`` segments, so it is not a compact agent string;
    * fails :func:`~specify_cli.status.models.parse_agent_boundary_string` (an empty
      tool segment, e.g. ``":x"``).

    Otherwise it is parsed like a compact ``--agent``: the bare tool, the model and the
    profile segment; the role segment is ignored (``role`` comes from the action). A profile
    read back from the record is not one the caller named, so with ``recorded=True`` its
    source is *recorded_source* (:func:`recorded_identity`).

    Raises:
        ValueError: When ``recorded`` is false and *actor* is seed-shaped
            (:func:`~specify_cli.status.models.refuse_seed_shaped_identity`).
    """
    if not recorded:
        refuse_seed_shaped_identity(actor, option="--actor")
    if actor.startswith(MIGRATION_ACTOR_PREFIX) or len(actor.split(":")) > _COMPACT_AGENT_SEGMENTS:
        return compose_status_actor(role=role, tool=actor, binding=binding)
    try:
        tool, agent_model, agent_profile, _role = parse_agent_boundary_string(actor)
    except ValueError:
        return compose_status_actor(role=role, tool=actor, binding=binding)
    return compose_status_actor(
        role=role,
        tool=tool,
        binding=binding,
        agent_profile=agent_profile,
        agent_model=agent_model,
        agent_profile_source=recorded_source if recorded else ProfileSource.AGENT_STRING,
    )


def recorded_identity(stream: EventStream, wp_id: str, identity: str, role: str) -> tuple[str, ProfileSource]:
    """*identity*, read back from the record, with the profile *wp_id*'s rows recorded for it and where that came from.

    A Mission's row serves the agent as its tool alone when ``--profile`` or a dispatch named the
    profile. The newest row by that tool, move or note, then says who it was. It must name a profile
    and be in *role*: a resume by somebody else, or by nobody named, is a note, and repeating an
    older claim over it would record one agent's work as another's, who could then approve it.
    Otherwise nobody described this actor and *identity* comes back as it was given.
    A recorded seed or a value that is no compact identity is returned whole.
    """
    if identity.startswith(MIGRATION_ACTOR_PREFIX) or len(identity.split(":")) > _COMPACT_AGENT_SEGMENTS:
        return identity, ProfileSource.UNKNOWN
    # Record order is ``event_id`` order, across moves and notes.
    rows: list[StatusEvent | InnerStateChanged] = [*stream.transitions, *stream.annotations]
    rows.sort(key=lambda row: row.event_id, reverse=True)
    actors = [row.actor for row in rows if row.wp_id == wp_id and isinstance(row.actor, Mapping)]
    wanted = actor_full_identity(identity) or ""
    tool, _, rest = wanted.partition(":")
    model, _, profile = rest.partition(":")
    if not profile:
        newest = next((actor for actor in actors if actor.get("tool") == tool), {})
        described = (actor_full_identity(newest) or "") if newest.get("role") == role else ""
        if not described or described.endswith(":") or (model and not described.startswith(f"{tool}:{model}:")):
            return identity, ProfileSource.UNKNOWN
        identity = wanted = described
    source = next((actor.get("profile_source") for actor in actors if actor_full_identity(actor) == wanted), None)
    return identity, ProfileSource(source) if source else ProfileSource.UNKNOWN


def with_planned_profile(actor: ActorField, feature_dir: Path, wp_id: str) -> ActorField:
    """*actor* with the profile *wp_id*'s frontmatter plans, when nobody described it (#6721).

    Only the ``unknown`` placeholder is replaced. A person's profile stays (``human`` separates a
    person from an agent; the plan does not), and so does a system write's. The result is marked
    ``wp_frontmatter``, which no identity reader counts. A work package file that is missing or
    unreadable plans nothing: a status write never fails on it.
    """
    if not isinstance(actor, dict) or actor.get("profile") != UNKNOWN_PROFILE or actor.get("profile_source") != ProfileSource.UNKNOWN:
        return actor
    planned = _planned_profile(feature_dir, wp_id)
    if planned is None:
        return actor
    return {**actor, "profile": planned, "profile_source": str(ProfileSource.WP_FRONTMATTER)}


def _planned_profile(feature_dir: Path, wp_id: str) -> str | None:
    """The ``agent_profile`` authored in *wp_id*'s file, or ``None``."""
    from specify_cli.core.wp_task_files import match_wp_task_files  # noqa: PLC0415
    from specify_cli.frontmatter import FrontmatterError  # noqa: PLC0415 -- the frontmatter reader imports this package

    from ._mission_home import mission_home  # noqa: PLC0415 -- imports emit, which imports this module
    from .wp_metadata import read_authored_wp_frontmatter  # noqa: PLC0415

    try:
        for path in match_wp_task_files(mission_home(feature_dir, "tasks"), wp_id):
            return (read_authored_wp_frontmatter(path)[0].agent_profile or "").strip() or None
    except (OSError, ValueError, FrontmatterError):
        return None
    return None
