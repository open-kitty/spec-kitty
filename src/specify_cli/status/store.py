"""Served status history, and the text parser for archived status logs.

:func:`read_events` and :func:`read_event_stream` return the history the Events
read service serves. Nothing here writes. The text parser reads a
``status.events.jsonl`` an earlier release committed (as git blobs or in repairs).

Earlier rows (T024, FR-023):
    Events written before WP05 carry only ``mission_slug`` for mission
    identity. Events written after WP05 carry both ``mission_slug`` AND
    ``mission_id`` (a ULID from meta.json).

    The text parser tolerates both shapes and resolves the
    ``mission_id`` for legacy events by reading the corresponding
    ``meta.json`` file. The slug→mission_id mapping is cached per call
    inside ``_SlugResolver`` to avoid repeated disk reads.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.paths import (
    MissionMetaReadError,
    assert_safe_path_segment,
    load_meta_fail_closed,
)
from specify_cli.core.utils import ensure_within_any
from specify_cli.events import sanitize_event_for_log

from .models import WP_ID_PATTERN, EventStream, InnerStateChanged, StatusEvent

#: Wire discriminator for off-axis runtime-state annotation events
#: (``InnerStateChanged``). These are never
#: skip-and-dropped — and are decoded by ``InnerStateChanged.from_dict``,
#: never ``StatusEvent.from_dict``.
ANNOTATION_KIND = "annotation"

logger = logging.getLogger(__name__)

EVENTS_FILENAME = "status.events.jsonl"

# Regex patterns for identity classification (T024)
_ULID_PATTERN = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")
_WP_ID_PATTERN = WP_ID_PATTERN

#: The only row breaks of the event log: CRLF, LF or a lone CR (#7439). Unlike
#: ``str.splitlines()`` this never breaks at U+0085, U+2028, U+2029 or the C0
#: separators, which may sit raw inside a JSON string of a single row.
_LINE_BREAK = re.compile(r"\r\n|\n|\r")


class StoreError(Exception):
    """Raised when the event store encounters corruption or I/O errors."""


def _events_path(feature_dir: Path) -> Path:
    """Return the canonical path to the events JSONL file."""
    return feature_dir / EVENTS_FILENAME


class _SlugResolver:
    """Cache-backed slug → mission_id resolver.

    Reads ``meta.json`` from the kitty-specs directory alongside the
    event log to resolve a legacy ``mission_slug`` to its canonical
    ``mission_id`` (ULID).  Results are cached in memory to avoid
    repeated disk reads within a single :func:`read_events` call.

    Orphaned slugs (whose meta.json does not exist or does not contain
    a ``mission_id``) are logged as a warning and return ``None``.
    """

    def __init__(self, feature_dir: Path) -> None:
        # feature_dir is the directory that owns status.events.jsonl.
        # The slug→dir mapping uses sibling kitty-specs directories.
        self._feature_dir = feature_dir
        self._mission_specs_root: Path | None = self._find_mission_specs_root()
        self._cache: dict[str, str | None] = {}

    def _find_mission_specs_root(self) -> Path | None:
        """Resolve the kitty-specs root that owns this feature dir's siblings.

        This is a **feature-dir-relative** lookup, NOT a canonical-repo-root
        resolution: ``_SlugResolver`` reads *sibling* missions' ``meta.json`` from
        the same ``kitty-specs/`` directory that contains ``self._feature_dir``.
        Anchoring on ``feature_dir`` (rather than ``resolve_canonical_root``) is
        both correct for that purpose and CWD-invariant (pure path arithmetic on
        the given feature dir). It also stays robust when the feature dir is not
        inside a git repo (offline repair, orphaned events, bare-dir fixtures) —
        where the canonical-root resolver would jump to an unrelated repo root and
        miss the co-located ``meta.json`` (post-merge regression fix; the genuine
        lock-anchor sites — emit/wpl/lifecycle — remain on ``resolve_canonical_root``).
        """
        candidate = self._feature_dir.parent
        if candidate.name == KITTY_SPECS_DIR:
            return candidate
        two_up = candidate.parent
        if two_up.name == KITTY_SPECS_DIR:
            return two_up
        return candidate

    @staticmethod
    def _is_safe_slug(mission_slug: str) -> bool:
        """Return True when *mission_slug* is a safe single path segment.

        The slug is UNTRUSTED — it flows straight out of a ``status.events.jsonl``
        event record (``mission_slug`` / ``feature_slug``). Delegates to the
        canonical ``assert_safe_path_segment`` guard (the same one the sibling
        ``aggregate._validate_mission_slug`` uses) so a traversal slug such as
        ``"../../../../tmp/evil"`` can never build a ``meta_path`` outside the
        specs root. On rejection this logs a warning and returns False so the
        caller can fail closed (return None) rather than raise.
        """
        try:
            assert_safe_path_segment(mission_slug)
        except ValueError as exc:
            logger.warning(
                "Refusing to resolve unsafe mission_slug %r (traversal guard); mission_id will be None: %s",
                mission_slug,
                exc,
            )
            return False
        return True

    def _is_contained(self, mission_slug: str, meta_path: Path) -> bool:
        """Return True when *meta_path* resolves inside the specs root.

        The segment grammar (``_is_safe_slug``) rejects ``..`` and separators, but
        a grammar-valid slug can still name a **symlink directory** under the specs
        root whose target lives elsewhere — the composed ``meta_path`` would then
        ``resolve()`` outside the root and read an attacker-controlled file. The
        canonical ``ensure_within_any`` seam (C-002) catches this by validating the
        *resolved* path against the trusted root.

        ``roots`` is **keyword-only**: the positional form would raise ``TypeError``
        and the containment would silently never run. The logical (un-resolved)
        ``_mission_specs_root`` is passed deliberately — ``ensure_within_any``
        resolves both sides with ``resolve(strict=False)``, so a legitimate slug
        under a *symlinked* specs root still validates (NFR-003, no macOS false
        reject) while a symlink escaping the root is rejected.

        Fail-closed (C-004): on ``ValueError`` return False (the caller returns
        ``None``), logging at most one WARNING per distinct slug — the caller caches
        the result so a repeated bad slug is neither re-checked nor re-warned
        (NFR-004).
        """
        root = self._mission_specs_root
        if root is None:  # pragma: no cover - guarded by caller
            return False
        try:
            ensure_within_any(meta_path, roots=[root])
        except ValueError as exc:
            logger.warning(
                "Refusing to resolve mission_slug %r: composed meta path escapes the specs root (symlink/containment guard); mission_id will be None: %s",
                mission_slug,
                exc,
            )
            return False
        return True

    def resolve(self, mission_slug: str) -> str | None:
        """Return the mission_id for *mission_slug*, or None if unresolvable.

        Reads ``<mission_specs_root>/<mission_slug>/meta.json`` and extracts
        the ``mission_id`` field.  Returns None if the file is missing,
        the field is absent, or JSON is malformed (logs a warning).
        """
        if mission_slug in self._cache:
            return self._cache[mission_slug]

        if not self._is_safe_slug(mission_slug):
            # Fail-closed: a hostile/corrupt slug (e.g. "../../etc") must never
            # build a path that escapes the specs root. Cache the None result so
            # the same bad slug is not re-validated on subsequent events.
            self._cache[mission_slug] = None
            return None

        mission_id: str | None = None
        if self._mission_specs_root is not None:
            meta_path = self._mission_specs_root / mission_slug / "meta.json"
            if not self._is_contained(mission_slug, meta_path):
                # Fail-closed: the slug passed the segment grammar but the composed
                # path still escapes the specs root — e.g. ``mission_slug`` names a
                # *symlink directory* under the root whose target lives elsewhere
                # (FR-002, IC-01). The grammar gate cannot see this; resolved-path
                # containment can. Cache None so the same bad slug is not re-checked
                # nor re-warned (NFR-004).
                self._cache[mission_slug] = None
                return None
            if meta_path.exists():
                try:
                    # FR-007: fail-closed reader routing. Malformed meta surfaces
                    # typed MissionMetaReadError instead of raw ValueError.
                    data = load_meta_fail_closed(meta_path.parent)
                except (OSError, MissionMetaReadError) as exc:
                    logger.warning(
                        "Could not read meta.json for slug %r: %s",
                        mission_slug,
                        exc,
                    )
                else:
                    if isinstance(data, dict):
                        mission_id = data.get("mission_id") or None
            else:
                logger.warning(
                    "No meta.json found for mission_slug %r (orphaned event); mission_id will be None for these events",
                    mission_slug,
                )

        self._cache[mission_slug] = mission_id
        return mission_id


def _resolve_mission_id_from_dict(
    raw: dict[str, Any],
    resolver: _SlugResolver,
) -> str | None:
    """Resolve the canonical mission_id from a raw event dict.

    Strategy (T024):
    1. If the event already carries ``mission_id`` (new-format), use it.
    2. If ``aggregate_id`` looks like a ULID, treat it as ``mission_id``.
    3. If ``mission_slug`` / ``feature_slug`` is present, resolve via meta.json.
    4. Return None for unresolvable events (caller logs/skips as appropriate).
    """
    # New-format event: mission_id field present directly
    if raw.get("mission_id"):
        return str(raw["mission_id"])

    # Legacy path: try to resolve from mission_slug
    slug = raw.get("mission_slug") or raw.get("feature_slug") or ""
    if slug:
        return resolver.resolve(slug)

    return None


def serialize_event_line(event_dict: Mapping[str, Any]) -> str:
    """Return the canonical single-line JSON for one event-log row (no newline).

    The one authority for the on-disk row shape: every writer (append, batch
    append) and the mission-state repair route through it, so they cannot
    diverge (#5811). The bytes follow the spec-kitty-events contract
    (``serialize_record``): sorted keys, ASCII escapes, no NaN or Infinity.

    Raises:
        StoreError: the row holds a non-finite number, which is not valid JSON
            (#7441); the caller writes nothing.
    """
    try:
        return json.dumps(sanitize_event_for_log(event_dict), sort_keys=True, allow_nan=False)
    except ValueError as exc:
        raise StoreError(f"Refusing to write event {_event_ident(event_dict)}: non-finite number (NaN/Infinity) is not valid JSON") from exc


def _event_ident(event_dict: Mapping[str, Any]) -> str:
    """A short human handle for an event row: its ``event_id`` and ``wp_id`` when present."""
    parts = [str(event_dict[key]) for key in ("event_id", "wp_id") if event_dict.get(key)]
    return " ".join(parts) if parts else "<unidentified>"


def jsonl_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield ``(1-based physical line number, line)`` for each row of JSONL *text*.

    This is the single home of status JSONL row framing for the store readers,
    the status-write guard (``coordination/status_surface_guard.py``) and the
    event-log merge (``status/event_log_merge.py``). ``lifecycle_events.py``
    and ``dup_key_repair.py`` still split on
    their own (a listed follow-up). Rows end only at CRLF, LF or
    a lone CR (see :data:`_LINE_BREAK`), so a row whose string field holds
    U+2028 or a similar separator stays one row.
    """
    return enumerate(_LINE_BREAK.split(text), start=1)


def _decode_json_line(line: str, line_number: int) -> Any:
    """Decode one JSONL row, mapping every decode failure to :class:`StoreError`.

    Besides syntax errors, CPython's decoder raises a plain ``ValueError`` for an
    integer over 4300 digits and ``RecursionError`` for very deep nesting
    (#7439); all of them become ``StoreError("Invalid JSON on line N: ...")``.
    """
    try:
        return json.loads(line)
    except (ValueError, RecursionError) as exc:
        raise StoreError(f"Invalid JSON on line {line_number}: {exc}") from exc


# Registration point: any new non-lane lifecycle event that uses the "type"
# envelope shape MUST be added here, or the text parser fails loudly on a
# stored log that holds one, with "missing required to_lane" (issue #1782).
_RETROSPECTIVE_LIFECYCLE_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "RetrospectiveCaptured",
        "RetrospectiveCaptureFailed",
        "RetrospectiveSkipped",
    }
)


def is_retrospective_lifecycle_event(obj: Mapping[str, Any]) -> bool:
    """Return True for retrospective lifecycle rows using the ``type`` envelope.

    Core no longer writes these rows here (they are Mission-level rows of the
    Mission's ledger, ``contracts/mission-write``); a log written before that
    may still hold them. They are not lane transitions, so they are skipped in
    place — never removed.
    """
    event_type = obj.get("type")
    return isinstance(event_type, str) and event_type in _RETROSPECTIVE_LIFECYCLE_EVENT_TYPES


def is_non_lane_event(obj: Mapping[str, Any]) -> bool:
    """Return True for non-lane events that intentionally share the JSONL file."""
    # InnerStateChanged annotations are NOT skip-and-dropped: they are surfaced
    # to reduce() via the annotation read path. This explicit branch is placed
    # FIRST (before the ``event_type`` presence-skip below) so that even if a
    # future annotation envelope grows an ``event_type`` key, the annotation can
    # never be silently re-skipped (FR-001 discriminator reconciliation).
    if obj.get("kind") == ANNOTATION_KIND:
        return False

    event_name = obj.get("event_name")
    if isinstance(event_name, str) and event_name.startswith("retrospective."):
        return True

    # WP03: Skip the three new canonical retrospective lifecycle events which use
    # a "type" field (not "event_name") per contracts/retrospective-events.contract.md.
    # These are descriptive lifecycle events, not lane transitions.
    if is_retrospective_lifecycle_event(obj):
        return True

    # #4897 (T008): consult the SINGLE authoritative non-lane event-type
    # registry (specify_cli.status.lifecycle_events) FIRST. This is the same
    # registry migration/mission_state.py's `_is_preserved_non_lane_row` now
    # consults, so a DecisionPoint* row (or any LIFECYCLE_EVENT_TYPES row)
    # can never again be treated as non-lane HERE but prunable THERE.
    from .lifecycle_events import is_authoritative_non_lane_event_type

    if is_authoritative_non_lane_event_type(obj.get("event_type")):
        return True

    # Why: Skip ANY OTHER mission-level event (a future event-type written
    # by a non-status-emitter subsystem, not yet added to the registry
    # above) that shares status.events.jsonl with lane-transition events.
    # Two cooperating subsystems write to this file with incompatible
    # schemas: the status emitter writes lane-transition events
    # (carrying wp_id, from_lane, to_lane), while a non-status-emitter
    # subsystem (e.g. the Decision Moment Protocol) writes mission-level
    # events that carry a top-level `event_type` field instead.
    # Discriminating on event_type PRESENCE (not a specific value
    # allowlist) is future-proof AND preserves the existing fail-loud
    # contract for malformed lane-transition events: a corrupted lane
    # event missing wp_id but ALSO missing event_type still hits
    # StatusEvent.from_dict below and raises as today. See FR-010 and
    # tests/status/test_read_events_tolerates_decision_events.py, which
    # pins this presence-based fallback.
    return "event_type" in obj


def _partition_event_stream_from_text(feature_dir: Path, content: str) -> EventStream:
    """Deserialize JSONL text into an :class:`EventStream`.

    Partitions each line by its wire discriminator:

    - ``kind == "annotation"`` decodes via :meth:`InnerStateChanged.from_dict`
      into the ``annotations`` list (never through ``StatusEvent.from_dict``,
      which hard-requires ``from_lane``/``to_lane``).
    - retrospective / decision (non-lane) events are skipped in place.
    - everything else decodes as a lane ``StatusEvent`` (with ``mission_id``
      back-fill for legacy rows) into the ``transitions`` list.

    A dict carrying an unknown ``kind`` value is a hard error (fail loud — a
    silent skip would lose runtime state). Handles both legacy events
    (``mission_slug`` only) and new events (``mission_slug`` + ``mission_id``).

    Blank lines are silently skipped. Raises :class:`StoreError` on invalid
    JSON **or** invalid event structure, including the 1-based line number.
    """
    resolver = _SlugResolver(feature_dir)
    transitions: list[StatusEvent] = []
    annotations: list[InnerStateChanged] = []
    for line_number, raw_line in jsonl_lines(content):
        stripped = raw_line.strip()
        if not stripped:
            continue
        obj = _decode_json_line(stripped, line_number)
        if not isinstance(obj, dict):
            raise StoreError(f"Invalid event structure on line {line_number}: expected JSON object")

        kind = obj.get("kind")
        if kind is not None:
            if kind == ANNOTATION_KIND:
                try:
                    annotations.append(InnerStateChanged.from_dict(obj))
                except (KeyError, ValueError, TypeError, AttributeError) as exc:
                    raise StoreError(f"Invalid event structure on line {line_number}: {exc}") from exc
                continue
            # An unknown kind is never silently skipped — fail loud.
            raise StoreError(f"Unknown event kind {kind!r} on line {line_number}")

        if is_non_lane_event(obj):
            continue

        try:
            # Resolve mission_id from the raw dict before parsing,
            # so that from_dict() receives it even for legacy events.
            resolved_mission_id = _resolve_mission_id_from_dict(obj, resolver)
            if resolved_mission_id is not None and "mission_id" not in obj:
                # Inject resolved value so from_dict() populates the field
                obj = {**obj, "mission_id": resolved_mission_id}
            event = StatusEvent.from_dict(obj)
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise StoreError(f"Invalid event structure on line {line_number}: {exc}") from exc
        transitions.append(event)
    return EventStream(transitions=transitions, annotations=annotations)


def read_events_from_text(feature_dir: Path, content: str) -> list[StatusEvent]:
    """Deserialize lane ``StatusEvent`` objects from JSONL text.

    Backward-compatible transitions-only view. Off-axis ``annotation`` events
    are partitioned out and NOT returned here — use
    :func:`read_event_stream_from_text` when the annotations are needed.

    Handles both legacy events (``mission_slug`` only) and new events
    (``mission_slug`` + ``mission_id``).  For legacy events, the
    ``mission_id`` is resolved from the corresponding ``meta.json`` via
    the slug resolver (cached per call).

    Blank lines are silently skipped.
    Raises :class:`StoreError` on invalid JSON **or** invalid event
    structure, including the 1-based line number in the message.
    """
    # ``EventStream`` comes from a ``follow_imports = "skip"`` module, so a narrow
    # ``mypy --strict`` run reads ``.transitions`` as ``Any`` and returning it
    # directly trips ``no-any-return`` (#6051). Binding it to an annotated local
    # satisfies that check; under the same skip ``StatusEvent`` is also ``Any``,
    # so this adds no real element typing. Behavior is unchanged.
    transitions: list[StatusEvent] = _partition_event_stream_from_text(feature_dir, content).transitions
    return transitions


def read_event_stream_from_text(feature_dir: Path, content: str) -> EventStream:
    """Deserialize JSONL text into an :class:`EventStream` (transitions +
    annotations). Same parsing semantics as :func:`read_events_from_text`,
    but surfaces the off-axis ``annotation`` events instead of dropping them.
    """
    return _partition_event_stream_from_text(feature_dir, content)


def read_events(feature_dir: Path) -> list[StatusEvent]:
    """The served lane moves of the Mission in *feature_dir*, in receipt order.

    The transitions-only view of :func:`read_event_stream`. Raises :class:`StoreError`
    when the read service refuses or the Mission has no ledger.
    """
    return list(read_event_stream(feature_dir).transitions)


def read_event_stream(feature_dir: Path) -> EventStream:
    """The served history of the Mission in *feature_dir*: lane moves and annotations, in receipt order.

    Raises :class:`StoreError` when the read service refuses or the Mission has no ledger.
    """
    from .served_status import served_stream  # noqa: PLC0415 -- served_status loads the clients

    stream: EventStream = served_stream(feature_dir)
    return stream
