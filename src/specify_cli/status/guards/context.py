"""What a guard is evaluated against: the move being attempted and the facts the caller already holds.

:class:`GuardInputs` is built by the caller from what it has when it attempts a move:
for a Work Package move, what ``status.transition_pipeline.prepare_transition``
already holds (its ``GuardContext`` inputs, the dependency readiness and, for the
move to review, the pre-review gate's verdict); for a step transition, the edge and
the actor. A built-in guard reads only these values. It reads no git, no file and no
event log, and it writes nothing.

An asset guard is run before the move is decided (``evaluation.run_asset_guard_on``,
outside any lock); the move then reads its verdict from :attr:`GuardInputs.asset_verdicts`.
What it is run with comes from the generic execution facts here
(:meth:`GuardInputs.parameters`: ``repository_root``, ``mission_directory``,
``work_package_id``, ``workspace``; a fact the caller lacks is left out, and no key is
specific to a Mission Type, C-004) and from the Mission's recorded copy
(:attr:`GuardInputs.definition`: its assets and its execution grant).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from specify_cli.status.models import parse_agent_boundary_string, recorded_profile

if TYPE_CHECKING:
    from pathlib import Path

    from runtime.next.mission_definition import MissionDefinition
    from specify_cli.core.dependency_graph import DependencyReadiness
    from specify_cli.status.guards.evaluation import AssetVerdict
    from specify_cli.status.models import DoneEvidence, ReviewResult


@dataclass(frozen=True)
class TransitionEdge:
    """The move being attempted: from ``source`` to ``target``, taken on ``event`` (``None`` for ``next``).

    For a Work Package move these are lifecycle state ids; for a step transition, step ids.
    """

    source: str
    target: str
    event: str | None = None


#: The actor dimensions a separation rule compares (packs contract 0.1.0-rc.8, ``builtin:review-independent``).
ACTOR_DIMENSIONS: tuple[str, ...] = ("role", "profile", "tool")
#: ``profile_source`` of a profile filled from the work package's frontmatter: planned, never proven (#6400, FR-013).
_PLANNED_PROFILE_SOURCE = "wp_frontmatter"


@dataclass(frozen=True)
class ActorDimensions:
    """The ``role``, ``profile`` and ``tool`` recorded on the actor of a transition; ``None`` when not recorded.

    Read from the recorded actor as written: a structured actor's keys, or a compact
    ``tool:model:profile:role`` string's segments. Nothing is inferred; an empty value is
    not recorded, and a profile filled from the work package's frontmatter
    (``profile_source: wp_frontmatter``) is planned, not recorded, so it is left out. So is a
    placeholder profile (``system``, ``unknown``: ``models.PLACEHOLDER_PROFILES``): it never
    separates two actors, so an approving review needs an explicitly described profile.
    """

    role: str | None = None
    profile: str | None = None
    tool: str | None = None

    @classmethod
    def of(cls, actor: object) -> ActorDimensions:
        """The dimensions recorded on *actor* (a structured dict, a compact string, or ``None``)."""
        if isinstance(actor, Mapping):
            planned = actor.get("profile_source") == _PLANNED_PROFILE_SOURCE
            return cls(
                role=_recorded(actor.get("role")),
                profile=None if planned else recorded_profile(actor.get("profile")),
                tool=_recorded(actor.get("tool")),
            )
        text = str(actor).strip() if actor is not None else ""
        if not text:
            return cls()
        try:
            tool, _model, profile, role = parse_agent_boundary_string(text)
        except ValueError:
            return cls(tool=text)
        return cls(role=role, profile=recorded_profile(profile), tool=tool)

    def value(self, dimension: str) -> str | None:
        """The recorded value of *dimension* (one of :data:`ACTOR_DIMENSIONS`)."""
        recorded: str | None = getattr(self, dimension)
        return recorded


def _recorded(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


@dataclass(frozen=True)
class RecordedAct:
    """One recorded transition of the subject, as a history-reading guard sees it.

    ``event`` is the lifecycle event the move was taken on, the default applied (``next``),
    or ``None`` when the move is not one of the lifecycle's transitions (the seed into its
    initial state, an attestation's self-transition): such a move names no reviewer or
    implementer and restarts nothing.
    """

    event: str | None
    actor: ActorDimensions


@dataclass(frozen=True)
class OwnedChangeEvidence:
    """Whether the Work Package's work window holds a change to its ``owned_files``, read before the move is decided.

    ``code`` is ``None`` when it does; otherwise the evidence code that refuses it
    (``IMPLEMENTATION_MISSING``, ``IMPLEMENTATION_UNREADABLE``, ``EVIDENCE_WINDOW_UNCOMPUTABLE``,
    ``OWNERSHIP_UNRESOLVED`` or a ``single_branch`` alias of one), and ``detail`` says what was read.
    """

    code: str | None
    detail: str = ""


@dataclass(frozen=True)
class GuardInputs:
    """The facts a guard is evaluated against, as the caller supplies them.

    A value the caller does not hold stays ``None``; each builtin says what it does then.
    ``dependency_readiness`` ``None`` fails (dependencies nobody could judge are not ready),
    and ``pre_review_verdict`` ``None`` (the gate found neither new failures nor a clean
    run, for example because it was skipped) is indeterminate.
    """

    edge: TransitionEdge
    actor: str | None = None
    #: The Work Package moved and its standing; ``None`` on a step transition.
    wp_id: str | None = None
    standing: str | None = None
    workspace_context: str | None = None
    reason: str | None = None
    review_ref: str | None = None
    evidence: DoneEvidence | None = None
    review_result: ReviewResult | None = None
    subtasks_complete: bool | None = None
    implementation_evidence_present: bool | None = None
    dependency_readiness: DependencyReadiness | None = None
    #: What the pre-review gate found on this move (:func:`pre_review_verdict`): ``False``
    #: when its run found new failures, ``True`` when it found none, ``None`` otherwise.
    pre_review_verdict: bool | None = None
    #: The repository root (the guard/1 parameter ``repository_root``).
    repo_root: Path | None = None
    mission_type: str | None = None
    step: str | None = None
    #: The Mission's PRIMARY planning directory, the one its recorded definition is read from.
    mission_directory: Path | None = None
    #: The Work Package's resolved workspace, when one exists.
    workspace: Path | None = None
    #: The Mission's recorded copy of its definition: the assets an asset guard runs and the execution grant.
    definition: MissionDefinition | None = None
    #: The asset guards of this edge, run before the move was decided, by guard id; ``None`` when none was run.
    asset_verdicts: Mapping[str, AssetVerdict] | None = None
    #: The Work Package's recorded transitions in recorded order, the move being decided not included;
    #: ``None`` when the caller did not read them (a history-reading guard cannot then be evaluated).
    history: tuple[RecordedAct, ...] | None = None
    #: The dimensions of the actor taking the move being decided.
    actor_dimensions: ActorDimensions | None = None
    #: The Work Package's owned-file evidence (``implementation-ready``); ``None`` when the caller read none.
    owned_change: OwnedChangeEvidence | None = None
    #: The ``config`` of the guard entry being evaluated (set by ``evaluation.evaluate``; empty when it states none).
    config: Mapping[str, Any] = field(default_factory=dict)

    def parameters(self) -> dict[str, str]:
        """The guard/1 ``parameters``: Core's generic execution facts this caller holds, as strings."""
        facts = {
            "repository_root": self.repo_root,
            "mission_directory": self.mission_directory,
            "work_package_id": self.wp_id,
            "workspace": self.workspace,
        }
        return {key: str(value) for key, value in facts.items() if value is not None and str(value)}


__all__ = ["ACTOR_DIMENSIONS", "ActorDimensions", "GuardInputs", "OwnedChangeEvidence", "RecordedAct", "TransitionEdge"]


#: Where ``move-task`` records the pre-review gate's result on the move to review (``policy_metadata``).
PRE_REVIEW_GATE_RECORD = "pre_review_gate"
#: The gate's findings that decide the guard (``review.pre_review_gate.GateOutcome`` values):
#: a run that found new failures against the baseline, and a run that found none.
_PRE_REVIEW_FOUND_NEW_FAILURES = "new_failures"
_PRE_REVIEW_FOUND_NO_NEW_FAILURES = "no_new_failures"


def pre_review_verdict(policy_metadata: Mapping[str, Any] | None) -> bool | None:
    """What the pre-review gate found on a move, read from the record ``move-task`` put on it.

    The guard reads the gate's finding (the record's ``outcome``), not what the gate did
    with it: ``False`` when the gate's run found new failures against the baseline,
    whether or not the repository opted into blocking on them
    (``review.fail_on_pre_review_regression``) and whether or not ``--force`` passed a
    block; ``True`` when its run found none. Every other record is ``None``
    (indeterminate, decided by the guard's ``on_indeterminate``): no record (the gate did
    not judge the move: ``agent status emit``), a skip (an
    undeclared gate, or the operator's escape hatch, which records ``no_coverage`` with
    the reason ``gate skipped — ...``), no coverage, an unverified baseline, a source
    mismatch, an oversized scope, a forced-past foreign tree.
    """
    record = (policy_metadata or {}).get(PRE_REVIEW_GATE_RECORD)
    if not isinstance(record, Mapping):
        return None
    outcome = record.get("outcome")
    if outcome == _PRE_REVIEW_FOUND_NEW_FAILURES:
        return False
    if outcome == _PRE_REVIEW_FOUND_NO_NEW_FAILURES:
        return True
    return None
