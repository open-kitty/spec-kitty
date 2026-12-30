"""Checks of a Mission's served status history against the rules Core owns.

Transition legality against the recorded lifecycle, and done-evidence completeness.
The Events services own the form, order and continuity of the rows. Each function
returns human-readable findings that reference specific event_ids.

This module is a library -- it reports problems but never modifies data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING


from .transitions import lifecycle_allows_edge

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import MissionWork, RecordedLifecycle


@dataclass
class ValidationResult:
    """Aggregate result of all validation checks."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    phase_source: str = ""

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0


def validate_transition_legality(events: list[dict], lifecycle: RecordedLifecycle) -> list[str]:
    """Replay events in order and check each transition is legal.

    Edge legality is decided by the Mission's recorded ``lifecycle``
    (:func:`~specify_cli.status.transitions.lifecycle_allows_edge`), the sole edge
    authority: ``genesis`` is accepted as a seed ``from_lane`` into its initial state.
    Force transitions are always legal (skipped).
    Events are judged in the order given, which is the order the read service serves.
    A row without a ``from_lane`` (a work package's first move) or ``to_lane`` is skipped.
    """
    findings: list[str] = []

    for event in events:
        from_lane = event.get("from_lane")
        to_lane = event.get("to_lane")
        event_id = event.get("event_id", "unknown")
        force = event.get("force", False)

        if from_lane is None or to_lane is None:
            continue

        if force:
            # Forced transitions are legal but noteworthy
            continue

        if not lifecycle_allows_edge(lifecycle, str(from_lane), str(to_lane)):
            findings.append(f"Event {event_id}: illegal transition {from_lane} -> {to_lane}")

    return findings


def validate_done_evidence(events: list[dict], work: MissionWork) -> list[str]:
    """Check every move that concludes an approved work package has evidence or a force flag.

    The states are ``MissionWork.concluding_states`` (the foundation's ``done``); other moves are skipped.
    Force-flagged done transitions bypass the evidence requirement.
    """
    findings: list[str] = []
    concluding = work.concluding_states()

    for event in events:
        if event.get("to_lane") not in concluding:
            continue

        event_id = event.get("event_id", "unknown")
        force = event.get("force", False)

        if force:
            continue  # Forced done transitions bypass evidence requirement

        evidence = event.get("evidence")
        if not evidence:
            findings.append(f"Event {event_id}: done without evidence (not forced)")
            continue

        # Check evidence structure
        if not isinstance(evidence, dict):
            findings.append(f"Event {event_id}: done evidence is not a dict")
            continue

        review = evidence.get("review")
        if not review:
            findings.append(f"Event {event_id}: done evidence missing review section")
        elif not isinstance(review, dict):
            findings.append(f"Event {event_id}: done evidence review is not a dict")
        else:
            if not review.get("reviewer"):
                findings.append(f"Event {event_id}: done evidence missing reviewer identity")
            if not review.get("verdict"):
                findings.append(f"Event {event_id}: done evidence missing verdict")
            if not review.get("reference"):
                findings.append(f"Event {event_id}: done evidence missing approval reference")

    return findings
