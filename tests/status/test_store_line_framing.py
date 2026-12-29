"""Row framing and the byte rule of a status event log row (#7439, #7441).

:func:`~specify_cli.status.store.jsonl_lines` ends a row only at LF, CRLF or a lone CR.
``str.splitlines()`` also breaks at VT, FF, FS, GS, RS, U+0085, U+2028 and U+2029, which may
appear raw inside a JSON string, so a row holding one of them was cut into undecodable halves.
"""

from __future__ import annotations

from typing import Any

import pytest
from spec_kitty_events.persistence import serialize_record

from specify_cli.events import sanitize_event_for_log
from specify_cli.status.models import Lane, StatusEvent
from specify_cli.status.store import (
    StoreError,
    jsonl_lines,
    serialize_event_line,
)

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_MISSION_ID = "01KNXQS9ATWWFXS3K5ZJ9E5008"

#: Characters ``str.splitlines()`` treats as line boundaries that are legal raw
#: inside a JSON string: the reader cases below write them unescaped into a row.
_NON_BREAK_SEPARATORS = ["\x85", "\u2028", "\u2029"]

#: The C0 separators ``str.splitlines()`` also breaks at. ``json.dumps`` always
#: escapes them and a raw one inside a JSON string is invalid JSON, so a reader
#: case could not tell framing from decoding; they are pinned at the framing
#: seam (:func:`jsonl_lines`) instead.
_C0_SEPARATORS = ["\x0b", "\x0c", "\x1c", "\x1d", "\x1e"]


def _row(event_id: str, reason: str | None = None) -> dict[str, Any]:
    event = StatusEvent(
        event_id=event_id,
        mission_slug="034-feature-name",
        wp_id="WP01",
        from_lane=Lane.PLANNED,
        to_lane=Lane.CLAIMED,
        at="2026-02-08T12:00:00Z",
        actor="claude-opus",
        force=False,
        execution_mode="worktree",
        reason=reason,
        mission_id=_MISSION_ID,
    )
    row: dict[str, Any] = event.to_dict()
    return row


_FIRST_ID = "01HXYZ0123456789ABCDEFGHJK"
_SECOND_ID = "01HXYZ0123456789ABCDEFGHJM"


@pytest.mark.parametrize("separator", _C0_SEPARATORS + _NON_BREAK_SEPARATORS, ids=lambda s: f"U+{ord(s):04X}")
def test_jsonl_lines_breaks_rows_only_at_lf_crlf_and_lone_cr(separator: str) -> None:
    """The raw separator stays inside its row; only real line breaks end one."""
    text = f"a{separator}b\nc\r\nd\re"
    assert list(jsonl_lines(text)) == [(1, f"a{separator}b"), (2, "c"), (3, "d"), (4, "e")]


# ---------------------------------------------------------------------------
# Writer byte rule (#7441): non-finite numbers refuse, LF on every OS
# ---------------------------------------------------------------------------


_NON_FINITE = {"inf": float("inf"), "-inf": float("-inf"), "nan": float("nan")}


def _evidence_row(value: object) -> dict[str, Any]:
    row = _row(_SECOND_ID)
    row["evidence"] = {"x": value}
    return row


class TestWriterByteRule:
    @pytest.mark.parametrize("value", list(_NON_FINITE.values()), ids=list(_NON_FINITE))
    def test_serialize_event_line_refuses_non_finite(self, value: float) -> None:
        with pytest.raises(StoreError, match="non-finite"):
            serialize_event_line(_evidence_row(value))

    def test_row_bytes_match_the_events_contract(self) -> None:
        """Ratchet (passes on base): core's row equals spec-kitty-events' ``serialize_record``.

        ``spec_kitty_events.persistence.serialize_record`` is the contract byte rule
        ``json.dumps(record, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\\n"``.
        """
        row = _row(_FIRST_ID, reason="café   done")
        expected = serialize_record(sanitize_event_for_log(row)).decode("ascii")
        assert serialize_event_line(row) + "\n" == expected
