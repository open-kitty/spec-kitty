"""The write-service adapter behind the EventBridge port: work-package transitions as Events 13 rows (#6195, T025/T026).

A :class:`~runtime.next.event_bridge.WorkPackageTransition` arrives as Core's rows (one
:class:`~specify_cli.status.models.StatusEvent`, then at most one
:class:`~specify_cli.status.models.InnerStateChanged`). :class:`ServiceEventBridge` turns them into the
generated client's ``TransitionUnitRequest`` and sends it through the launcher-bound write seam
(:mod:`specify_cli.status.ledger_services`), addressed by the Mission's ``mission_id``. It holds no
fallback: a refusal propagates as :class:`~specify_cli.status.write_client.StatusWriteRefused`, and a
transition that cannot be expressed in the contract is refused before anything is sent.

It is the port's adapter unless another is bound (:mod:`specify_cli.events.event_bridge`), and the only writer.

**What a row carries** (the facts the intended architecture needs, not every incumbent field):

* kept: the structured actor (role, profile, tool, model), ``from_lane`` / ``to_lane``, ``at``,
  ``force``, ``reason`` / ``reason_source``, ``execution_mode``, ``evidence``, ``review_ref`` /
  ``review_result``, the recorded ``definition`` and, when the caller has it, the ``authority``;
* interim, carried in the open ``policy_metadata`` only while a kept guarantee reads them:
  :data:`INTERIM_POLICY_METADATA` names each key with its reader;
* claim facts (``agent``, ``shell_pid``, ``shell_pid_created_at`` on a claim's ``policy_metadata``) move
  into the unit's annotation, where Events 13 holds the holder slots;
* obsolete, never sent: Core's ``event_id`` (the service mints ids), ``mission_slug``, and the
  ``policy_metadata`` keys no decision reads back from history (``pre_review_gate``, read only from the
  in-flight request; ``rollback_reset``, ``merge_phase``, ``target_branch``, ``migration_original_actor``;
  ``tool`` / ``profile`` / ``model`` / ``shell_pid`` on approval hops, which the structured actor already
  carries), and the annotation's ``tracker_refs`` (the tracker integration is retired, ADR 2026-12-17-1).

The logical write's ``Idempotency-Key`` is ``<mission_id>:<event_id>`` of Core's transition row: the
same row retried is the same logical write.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from runtime.next.event_bridge import TransitionRow as PortRow, WorkPackageTransition
from specify_cli.core.errors import StructuredError

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import AnnotationDelta, AnnotationRow, AuthorityRecord, DefinitionReference, TransitionRow, TransitionUnitRequest

    from specify_cli.status import InnerStateChanged, StatusEvent

__all__ = [
    "INTERIM_POLICY_METADATA",
    "ServiceEventBridge",
    "TransitionNotExpressible",
    "annotation_delta",
    "annotation_row",
    "transition_row",
    "transition_unit",
]

#: The ``policy_metadata`` keys a transition row still carries, each with the kept guarantee that reads it.
#: Interim: each goes when its reader is re-keyed or retired; every other key is not sent.
INTERIM_POLICY_METADATA: Mapping[str, str] = {
    "lane_head": (
        "the approval-stamp bound on the approved claim (ADR 2026-10-04-5; consolidation/approved_bound.py),"
        " the review range (review/wp_range.py) and the canceled-content attribution windows (consolidation/wp_attribution.py)"
    ),
    "lane_head_presync": "the approval-stamp bound's fallback when lane_head is absent from this clone (#7802; consolidation/approved_bound.py effective_stamp)",
    "wp_window": "the work-package window (FR-024, ADR 2026-11-08-2; status/wp_window_selector.py)",
    "attestation": (
        "the operator attestations: approved_reviewed (approval bound, approved_bound.py), canceled_superseded"
        " (canceled-content attribution, canceled_attestation.py), no_implementation (owned-file evidence #6715, wp_evidence.py), lost_window (#8630)"
    ),
    "attested_by": "the operator who gave the lost_window attestation: the landing move it rides on names consolidate as its actor (#8630)",
}

#: The claim facts Core records on a claim's ``policy_metadata``; Events 13 carries them in the claim's annotation
#: (the holder slots), which stale detection (core/stale_detection.py) and implementer-of-record read.
_CLAIM_FACTS = ("agent", "shell_pid", "shell_pid_created_at")

#: What a claim's annotation carries: those facts, and who implements when the claim is to do the work. A release leaves
#: ``implementer`` alone, so the work package keeps its implementer of record (#4786).
_CLAIM_ANNOTATION_FACTS = (*_CLAIM_FACTS, "implementer")

#: The annotation members the contract's ``AnnotationDelta`` carries; any other set member is refused.
_DELTA_FIELDS = (
    "agent",
    "agent_profile",
    "agent_profile_version",
    "assignee",
    "model",
    "note",
    "provider",
    "role",
    "shell_pid",
    "shell_pid_created_at",
    "subtasks",
)


class TransitionNotExpressible(StructuredError):
    """A transition Core cannot express as an Events 13 row; nothing was sent."""

    error_code = "TRANSITION_NOT_EXPRESSIBLE"

    def __str__(self) -> str:
        return f"{self.args[0]}\nError code: {self.error_code}."


def _plain(value: Any) -> Any:
    return value.to_dict() if hasattr(value, "to_dict") else value


def _interim_policy_metadata(policy_metadata: Mapping[str, Any] | None) -> dict[str, Any] | None:
    kept = {key: value for key, value in (policy_metadata or {}).items() if key in INTERIM_POLICY_METADATA}
    return kept or None


def transition_row(event: StatusEvent, *, definition: DefinitionReference, authority: AuthorityRecord | None = None) -> TransitionRow:
    """The ``TransitionRow`` for Core's transition *event*, under the recorded *definition*."""
    from openkitty_events_mission_write_client import Actor, TransitionRow

    if not event.mission_id:
        raise TransitionNotExpressible(f"{event.wp_id}: the transition names no mission_id, and Events addresses a ledger by mission_id")
    return TransitionRow(
        kind="transition",
        mission_id=event.mission_id,
        wp_id=event.wp_id,
        from_lane=None if str(event.from_lane) == "genesis" else str(event.from_lane),
        to_lane=str(event.to_lane),
        at=event.at,
        actor=Actor(dict(event.actor) if isinstance(event.actor, Mapping) else event.actor),
        force=event.force,
        reason=event.reason,
        reason_source=event.reason_source,
        execution_mode=event.execution_mode,
        evidence=_plain(event.evidence),
        review_ref=event.review_ref,
        review_result=_plain(event.review_result),
        policy_metadata=_interim_policy_metadata(event.policy_metadata),
        definition=definition,
        authority=authority,
    )


def annotation_delta(annotation: InnerStateChanged) -> AnnotationDelta | None:
    """The ``AnnotationDelta`` of Core's annotation; ``None`` when it changes nothing Events holds.

    In the contract an absent member means no change and ``null`` clears the slot, so what Core marks as
    released is sent as null:

    * ``release_runtime_claim`` clears the claim slots (:data:`_CLAIM_FACTS`), and a value the same delta
      sets then wins, as in Core's reducer: a hand-back releases the claim and names its next holder at once;
    * the all-empty ``ReviewOverride`` clears the ``review`` slot.

    An empty text means no change in Core and is left out. ``tracker_refs`` is obsolete and refused when set.
    """
    from openkitty_events_mission_write_client import AnnotationDelta

    delta = annotation.delta
    if getattr(delta, "tracker_refs", None) or getattr(delta, "tracker_refs_replace", None):
        raise TransitionNotExpressible(f"{annotation.wp_id}: tracker_refs are not carried (the tracker integration is retired)")
    members: dict[str, Any] = dict.fromkeys(_CLAIM_FACTS) if delta.release_runtime_claim else {}
    members.update({name: value for name in _DELTA_FIELDS if (value := getattr(delta, name)) not in (None, "")})
    if delta.review is not None:
        members["review"] = None if delta.review.is_release_sentinel else _plain(delta.review)
    if "subtasks" in members:
        members["subtasks"] = {str(k): str(v) for k, v in dict(members["subtasks"]).items()}
    return AnnotationDelta(**members) if members else None


def annotation_row(annotation: InnerStateChanged, *, mission_id: str) -> AnnotationRow | None:
    """The ``AnnotationRow`` of an annotation written on its own; ``None`` when it changes nothing Events holds."""
    from openkitty_events_mission_write_client import Actor, AnnotationRow

    delta = annotation_delta(annotation)
    if delta is None:
        return None
    actor = dict(annotation.actor) if isinstance(annotation.actor, Mapping) else annotation.actor
    return AnnotationRow(kind="annotation", mission_id=mission_id, wp_id=annotation.wp_id, at=annotation.at, actor=Actor(actor), delta=delta)


def _mission_id(write_location: Path) -> str:
    from specify_cli.mission_metadata import resolve_mission_identity
    from specify_cli.status import mission_home

    mission_id = resolve_mission_identity(mission_home(write_location, "meta.json")).mission_id
    if not mission_id:
        raise TransitionNotExpressible(f"{write_location.name}: meta.json names no mission_id, and Events addresses a ledger by mission_id")
    return str(mission_id)


def transition_unit(transition: WorkPackageTransition, *, definition: DefinitionReference) -> tuple[str, TransitionUnitRequest, str]:
    """The ``(mission_id, TransitionUnitRequest, idempotency key)`` of one port unit: a transition and at most one annotation."""
    from openkitty_events_mission_write_client import AuthorityRecord, TransitionUnitRequest

    from specify_cli.status import InnerStateChanged, StatusEvent

    first, *rest = transition.rows
    if not isinstance(first, StatusEvent):
        raise TransitionNotExpressible(f"a unit starts with its transition, not {type(first).__name__}")
    annotations = [row for row in rest if isinstance(row, InnerStateChanged) and row.wp_id == first.wp_id]
    if len(rest) > 1 or len(annotations) != len(rest):
        raise TransitionNotExpressible(f"{first.wp_id}: a unit carries one transition and at most one annotation of the same work package")
    record = transition.authority.get(first.event_id)
    row = transition_row(first, definition=definition, authority=AuthorityRecord.from_dict(dict(record)) if record else None)
    unit = TransitionUnitRequest(transition=row, annotation=_with_claim_facts(first, annotation_delta(annotations[0]) if annotations else None))
    return row.mission_id, unit, f"{row.mission_id}:{first.event_id}"


def _with_claim_facts(event: StatusEvent, annotation: AnnotationDelta | None) -> AnnotationDelta | None:
    """Carry a claim's facts in the unit's annotation; a fact the annotation already sets differently is refused."""
    from openkitty_events_mission_write_client import AnnotationDelta

    facts = {key: (event.policy_metadata or {}).get(key) for key in _CLAIM_ANNOTATION_FACTS}
    facts = {key: value for key, value in facts.items() if value is not None}
    if not facts:
        return annotation
    members = annotation.to_dict() if annotation is not None else {}
    clashing = sorted(key for key, value in facts.items() if key in members and members[key] != value)
    if clashing:
        raise TransitionNotExpressible(f"{event.wp_id}: the claim and its annotation disagree on {', '.join(clashing)}")
    return AnnotationDelta(**{**members, **facts})


def _recorded_definition(write_location: Path) -> DefinitionReference:
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, frozen_definition
    from specify_cli.status import mission_home, work_package_row_definition

    definition = frozen_definition(mission_home(write_location, FROZEN_DEFINITION_DIRNAME))
    if definition is None:
        raise TransitionNotExpressible(f"{write_location}: the Mission recorded no definition, so its work-package rows name none")
    reference: DefinitionReference = work_package_row_definition(definition)
    return reference


def _units(transition: WorkPackageTransition) -> list[WorkPackageTransition]:
    """The port unit's rows as single units, each a transition with the annotations that follow it."""
    from specify_cli.status import StatusEvent

    starts = [index for index, row in enumerate(transition.rows) if isinstance(row, StatusEvent)]
    if not starts or starts[0] != 0:
        raise TransitionNotExpressible("a unit starts with its transition")
    ends = [*starts[1:], len(transition.rows)]
    return [replace(transition, rows=transition.rows[start:end]) for start, end in zip(starts, ends, strict=True)]


def _is_standalone_annotation(transition: WorkPackageTransition) -> bool:
    from specify_cli.status import InnerStateChanged

    return len(transition.rows) == 1 and isinstance(transition.rows[0], InnerStateChanged)


def _as_recorded(transition: WorkPackageTransition, minted: Sequence[str]) -> tuple[PortRow, ...]:
    """The unit's rows under the ids the service minted; an annotation that changed nothing Events holds has none."""
    ids = [*minted, *(row.event_id for row in transition.rows[len(minted) :])]
    rows: list[Any] = list(transition.rows)  # StatusEvent and InnerStateChanged, the dataclasses the port carries
    return tuple(replace(row, event_id=event_id) for row, event_id in zip(rows, ids, strict=False))


class ServiceEventBridge:
    """Send each work-package transition unit to the Events write service.

    One transition goes to the unit route and several to the batch route, which records all of them or none.
    An annotation on its own goes to the annotation route.

    A transition never starts a ledger, only ``MissionCreated`` does (FR-004): the service would accept one,
    so a Mission without a ledger is refused here, as :func:`~specify_cli.status.mission_rows.record_mission_rows` does.
    """

    def record_work_package_transition(self, transition: WorkPackageTransition) -> tuple[PortRow, ...]:
        from openkitty_events_mission_write_client import TransitionBatch

        from specify_cli.status import ledger_write_seam, require_mission_ledger

        if _is_standalone_annotation(transition):
            return self._record_annotation(transition)
        definition = _recorded_definition(transition.write_location)
        parts = _units(transition)
        units = [transition_unit(unit, definition=definition) for unit in parts]
        mission_id, first, key = units[0]
        require_mission_ledger(transition.write_location, mission_id)
        seam = ledger_write_seam(transition.write_location)
        if len(units) == 1:
            return _as_recorded(parts[0], seam.record_transition_unit(mission_id, first, idempotency_key=key))
        if any(other != mission_id for other, _unit, _key in units):
            raise TransitionNotExpressible("a batch names one Mission")
        minted = seam.record_transition_batch(mission_id, TransitionBatch(units=[unit for _mission, unit, _key in units]), idempotency_key=key)
        return tuple(row for part, ids in zip(parts, minted, strict=True) for row in _as_recorded(part, ids))

    def _record_annotation(self, transition: WorkPackageTransition) -> tuple[PortRow, ...]:
        from specify_cli.status import ledger_write_seam, require_mission_ledger

        annotation: Any = transition.rows[0]
        mission_id = _mission_id(transition.write_location)
        row = annotation_row(annotation, mission_id=mission_id)
        if row is None:
            return transition.rows
        require_mission_ledger(transition.write_location, mission_id)
        ids = ledger_write_seam(transition.write_location).record_annotation(mission_id, row, idempotency_key=f"{mission_id}:{annotation.event_id}")
        return _as_recorded(transition, ids)
