"""Canonical ``MissionCreated`` payload builder (#2270).

Before this module, three code paths derived the ``MissionCreated`` defaults
independently — ``core/mission_creation.py``, ``sync/emitter.py`` (a verbatim
duplicate), and ``status/lifecycle_events.py`` (a third, divergent inline
fallback). They could drift on the default ``friendly_name`` (raw slug vs
space-joined slug segments — see :func:`default_mission_display_name`;
NOT title-cased), the default ``purpose_context`` text (the old
``lifecycle_events.py`` fallback read "Local mission for {name} (target
branch: {branch})."; this module's :func:`default_mission_purpose_context`
is the new shared text — also a silent behavioral default change, same as
``friendly_name``), ``created_at`` (now vs absent), and None-field wire shape.

This is the single canonical builder both surfaces consume so they cannot drift.
It lives in the CORE set and imports nothing from INTEGRATION (``sync`` /
``tracker``): the sync emitter consumes it, never the reverse (preserves the
CORE↛INTEGRATION boundary that PR #2172 established — see #2270's hard non-goal).

The payload is the generated Events client's ``MissionCreatedPayload`` (``contracts/mission-write``):
it validates on construction, and the row envelope (``mission_id``, ``definition``) is the writer's
(:func:`specify_cli.status.mission_rows.record_mission_event`), never this payload's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from kernel.clock import now_utc_iso

if TYPE_CHECKING:
    from openkitty_events_mission_write_client import MissionCreatedPayload


def default_mission_display_name(mission_slug: str) -> str:
    """Derive a human-readable mission title from a kebab-case slug."""
    parts = [part for part in str(mission_slug).strip().split("-") if part]
    if not parts:
        return "Mission"
    return " ".join(parts)


def default_mission_purpose_context(display_name: str, target_branch: str) -> str:
    """Default purpose context, aligned across the local + sync payload paths."""
    return f"This mission advances {display_name} on {target_branch} so stakeholders can track the work from mission creation onward."


def build_mission_created_payload(
    *,
    mission_slug: str,
    target_branch: str,
    mission_type: str,
    wp_count: int,
    mission_number: int | None = None,
    friendly_name: str | None = None,
    purpose_tldr: str | None = None,
    purpose_context: str | None = None,
    created_at: str | None = None,
    actor: str | None = None,
) -> MissionCreatedPayload:
    """Build the ``MissionCreated`` payload from source facts, as the generated client's model.

    Pure: no I/O. Applies the shared default derivation (space-joined slug display name,
    tldr/context fallbacks, ``created_at`` -> now). Raises ``pydantic.ValidationError`` on
    input the contract rejects. ``actor`` is the opaque WHO of the creation moment; left
    ``None`` it stays absent from the payload.
    """
    from openkitty_events_mission_write_client import MissionCreatedPayload

    display_name = (friendly_name or "").strip() or default_mission_display_name(mission_slug)
    tldr = (purpose_tldr or "").strip() or display_name
    context = (purpose_context or "").strip() or default_mission_purpose_context(display_name, target_branch)
    optional = {"actor": actor} if actor is not None else {}
    return MissionCreatedPayload(
        mission_slug=mission_slug,
        mission_number=mission_number,
        mission_type=mission_type,
        target_branch=target_branch,
        wp_count=wp_count,
        friendly_name=display_name,
        purpose_tldr=tldr,
        purpose_context=context,
        created_at=created_at or now_utc_iso(),
        **optional,
    )
