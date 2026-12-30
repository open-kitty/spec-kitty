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
#: only with operator-authored provenance, decided by the recorded lifecycle (``status.standing.is_finished``).
#: The one definition of this set: import it, do not retype it.
REVIEWED_LANES: frozenset[str] = frozenset({"approved", "done"})

#: The ``reason_source`` discriminator value that marks a canceled event's
#: reason as operator-authored (as opposed to the CLI's auto-synthesized
#: default). Projected onto the reduced snapshot by
#: ``specify_cli.status.reducer`` (FR-001 / C-002).
OPERATOR_REASON_SOURCE = "operator"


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
