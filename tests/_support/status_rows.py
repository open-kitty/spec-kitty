"""One place in the test support that knows the work-package status row shape.

Tests that need a raw ``status.events.jsonl`` row build it with
:func:`transition_row` and write it with :func:`write_rows`, so a change to the row
shape (Events 13, ``lane.transitioned.v2``: a ``definition`` member on every row,
data-model "Work-package status row") is made here once, not in each test.

Today Core is on Events 12, whose row has no ``definition``: the factory accepts the
argument and leaves it out of the row. The single switch point is
:data:`_ROW_CARRIES_DEFINITION`, for WP05 to flip when Core adopts Events 13.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from kernel.clock import UTC, datetime, timedelta
from specify_cli.status.store import serialize_event_line

__all__ = ["definition_ref_for", "transition_row", "write_rows"]

# SWITCH POINT (WP05): Events 12 rows carry no ``definition``. Set this to True when
# Core adopts Events 13, whose rows carry ``{lifecycle_id, definition_ref, revision}``.
_ROW_CARRIES_DEFINITION = False

#: A fixed base for rows that name no time, so consecutive rows sort in the order built.
_BASE_AT = datetime(2026, 1, 1, tzinfo=UTC)
_SEQUENCE = itertools.count()
_DIGEST_PREFIX = "sha256:"


def _next_at() -> str:
    return (_BASE_AT + timedelta(seconds=next(_SEQUENCE))).isoformat()


def _event_id(sequence: int) -> str:
    """A 26-character ULID-shaped id, unique within the process."""
    return f"01TEST{sequence:020d}"


def transition_row(
    wp_id: str,
    from_lane: str | None,
    to_lane: str,
    *,
    at: str | None = None,
    actor: str = "test",
    force: bool = False,
    reason: str | None = None,
    definition: Mapping[str, str] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """One work-package transition row in the shape Core's status log holds today.

    ``definition`` is the recorded lifecycle reference (:func:`definition_ref_for`);
    it is written only once the row shape carries it (the switch point above).
    ``extra`` adds or overrides any other member (``mission_slug``, ``evidence``, ...).
    """
    row: dict[str, Any] = {
        "event_id": _event_id(next(_SEQUENCE)),
        "wp_id": wp_id,
        "from_lane": from_lane,
        "to_lane": to_lane,
        "at": at or _next_at(),
        "actor": actor,
        "force": force,
        "execution_mode": "worktree",
        "reason": reason,
        "review_ref": None,
        "evidence": None,
        "policy_metadata": None,
    }
    if _ROW_CARRIES_DEFINITION and definition is not None:
        row["definition"] = dict(definition)
    row.update(extra)
    return row


def write_rows(path: Path, rows: Iterable[Mapping[str, Any]]) -> Path:
    """Write ``rows`` to ``path`` as a status log, one canonical JSON line each; returns ``path``.

    The bytes are the status store's own (``serialize_event_line``). The file is
    replaced, not appended to; its parent directory is created.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(serialize_event_line(row) + "\n" for row in rows), encoding="utf-8")
    return path


def definition_ref_for(mission_dir: Path) -> dict[str, str]:
    """The ``{lifecycle_id, definition_ref, revision}`` a row names for the definition ``mission_dir`` records.

    ``definition_ref`` is the Mission Type id and ``revision`` the recorded digest
    as ``sha256:<hex>`` (data-model.md, research R-2). Raises ``ValueError`` when the Mission records no definition
    or its definition declares no work-package lifecycle.
    """
    from runtime.next.mission_definition import frozen_definition

    definition = frozen_definition(mission_dir)
    if definition is None:
        raise ValueError(f"{mission_dir} records no Mission Type definition")
    if definition.lifecycle is None:
        raise ValueError(f"{mission_dir}: the recorded {definition.id!r} declares no work-package lifecycle")
    revision = definition.digest if definition.digest.startswith(_DIGEST_PREFIX) else f"{_DIGEST_PREFIX}{definition.digest}"
    return {"lifecycle_id": definition.lifecycle.id, "definition_ref": definition.id, "revision": revision}
