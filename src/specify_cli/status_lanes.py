"""Shared status-lane constants without importing status orchestration.

Core keeps these names itself. Up to Events 12 the ``spec_kitty_events``
package declared the lane list and :data:`PACKAGE_LANES` mirrored its ``Lane``
enum (#6448); Events 13 holds no lane list, so the values are written here, in
the order Events 12 declared them, and stay until S4 and S1b-beta retire them.
The literal ratchet in ``tests/status/test_status_lanes_derivation.py`` keeps
any change to them deliberate.

:data:`CANONICAL_LANES` is the authorable subset, the lanes a transition, a
frontmatter value or an operator may name. It excludes
:data:`NON_AUTHORABLE_LANES`, which holds only ``genesis``: the producer-side
state of a work package before finalize, which is never authored and appears
only as the ``from_lane`` of a WP's first transition.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: Every lane Core knows, ``genesis`` included, in the order Events 12 declared them.
PACKAGE_LANES: tuple[str, ...] = (
    "genesis",
    "planned",
    "claimed",
    "in_progress",
    "for_review",
    "in_review",
    "approved",
    "done",
    "blocked",
    "canceled",
)

#: Lanes nobody may author (see the module docstring).
NON_AUTHORABLE_LANES: frozenset[str] = frozenset({"genesis"})

#: The authorable lanes: :data:`PACKAGE_LANES` minus :data:`NON_AUTHORABLE_LANES`,
#: order kept. A change is caught by the literal ratchet in
#: ``tests/status/test_status_lanes_derivation.py``.
CANONICAL_LANES: tuple[str, ...] = tuple(lane for lane in PACKAGE_LANES if lane not in NON_AUTHORABLE_LANES)

TERMINAL_LANES: frozenset[str] = frozenset({"done", "canceled"})

#: Lanes a work package reaches only through a passed review: ``approved`` and
#: ``done``. They are an acceptable mission ending *unconditionally*, regardless
#: of provenance. ``canceled`` is a TERMINAL lane (see :data:`TERMINAL_LANES`)
#: but is deliberately NOT here: acceptability, terminality, and provenance are
#: three separable decisions (post-spec squad F2). ``canceled`` is acceptable
#: only with operator-authored provenance, decided in :func:`is_acceptable_ending`.
#: The one definition of this set: import it, do not retype it.
REVIEWED_LANES: frozenset[str] = frozenset({"approved", "done"})

#: The lanes a work package can occupy without ever having started: any other
#: lane can create its lane branch (a claim does, and so does ``agent action
#: review`` on a WP forced into ``for_review``). Read by the consolidation
#: never-started-lane proof (#5937) and the backfill claim-seed skip (#8274).
#: The one definition of this set: import it, do not retype it.
NEVER_STARTED_LANES: frozenset[str] = frozenset({"planned", "blocked", "canceled"})

#: The lanes a work package that never started may have LEFT: the never-started lanes
#: plus the pre-finalize ``genesis``. A transition out of any other lane proves the
#: work package started, even when the event into that lane is missing (#8274, #8309).
NEVER_STARTED_FROM_LANES: frozenset[str] = NEVER_STARTED_LANES | NON_AUTHORABLE_LANES

#: The ``reason_source`` discriminator value that marks a canceled event's
#: reason as operator-authored (as opposed to the CLI's auto-synthesized
#: default). Projected onto the reduced snapshot by
#: ``specify_cli.status.reducer`` (FR-001 / C-002).
OPERATOR_REASON_SOURCE = "operator"


def is_acceptable_ending(lane: str, *, has_provenance: bool) -> bool:
    """Return whether ``lane`` is an acceptable mission ending.

    The single acceptable-ending authority (FR-005), consumed by ``accept``,
    ``merge``, and the dependency-readiness gate. Terminality
    (``{done, canceled}``), acceptability (``{approved, done}``), and provenance
    are three separable decisions (post-spec squad F2): this predicate must NOT
    be confused with a terminal-lane check.

    Truth table (contract ``acceptable-ending-predicate.md``):

    * ``approved`` / ``done`` → ``True`` (``has_provenance`` ignored).
    * ``canceled`` → ``True`` iff ``has_provenance`` (operator-authored).
    * every other lane → ``False``.

    Pure: no I/O. Provenance is resolved by the caller from the reduced
    snapshot via :func:`has_operator_provenance` (C-002). References the
    canonical :data:`TERMINAL_LANES` set only to classify ``canceled``.
    """
    if lane in REVIEWED_LANES:
        return True
    # ``done`` already returned above, so the only remaining TERMINAL lane is
    # ``canceled`` — the sole lane whose acceptability turns on provenance.
    if lane in TERMINAL_LANES:
        return has_provenance
    return False


def has_operator_provenance(wp_snapshot: Mapping[str, Any] | None) -> bool:
    """Return whether a reduced WP snapshot carries operator-authored cancellation provenance.

    The single shared reader of WP01's ``reason_source`` snapshot slot (paula:
    avoid a 3-site ``reason_source == "operator"`` whack-a-field). ``accept``
    (WP02), ``merge`` (WP03), and the dependency gate (WP04) all read provenance
    through this one accessor rather than inlining the slot name.

    Returns ``False`` for a ``None`` snapshot, a snapshot with no
    ``reason_source`` key (a legacy snapshot, or any non-canceled WP — the slot
    is only ever projected onto a canceled snapshot, NFR-002), and a synthetic
    cancellation. Returns ``True`` only when ``reason_source`` is exactly
    ``operator``. Pure: no I/O.
    """
    if wp_snapshot is None:
        return False
    return wp_snapshot.get("reason_source") == OPERATOR_REASON_SOURCE
