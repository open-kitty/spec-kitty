"""The served status history of a Mission.

:func:`read_events` and :func:`read_event_stream` return the history the Events read
service serves, in receipt order. Core neither writes nor parses a stored status log.
"""

from __future__ import annotations

from pathlib import Path

from .models import EventStream, StatusEvent

#: The status log earlier releases committed. Nothing writes it; one still present is an archive.
EVENTS_FILENAME = "status.events.jsonl"


class StoreError(Exception):
    """Raised when a Mission's status cannot be read or recorded."""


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
