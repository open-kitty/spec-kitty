"""What ``setup-plan`` and ``finalize-tasks`` report when Mission ledger rows could not be recorded.

Both commands record their phase rows on the Mission's ledger through the Events services, and neither
fails when a service refuses: the planning work itself is on disk and committed. The refusal is reported
instead, as text and in ``--json`` (``unrecorded_ledger_rows``). Running the command again records what is
missing, because :func:`specify_cli.status.record_lifecycle_facts_once` skips the rows the ledger holds.
"""

from __future__ import annotations

from collections.abc import Sequence

__all__ = ["note_unrecorded_rows"]


def note_unrecorded_rows(
    unrecorded: list[dict[str, object]] | None, exc: Exception, rows: Sequence[str], *, command: str, mission_slug: str, json_output: bool
) -> None:
    """Add *rows*, which *exc* kept off the ledger, to the command's *unrecorded* list; without ``--json`` also print a warning.

    A Mission with no ledger (``MISSION_LEDGER_NOT_FOUND``) is raised again: running the command again cannot record its rows.
    """
    from rich.markup import escape

    from specify_cli.cli.console import console
    from specify_cli.status import is_missing_ledger_refusal

    if is_missing_ledger_refusal(exc):
        raise exc
    next_step = f"Run `{command} --mission {mission_slug}` again to record them."
    code = getattr(exc, "error_code", None) or type(exc).__name__
    if unrecorded is not None:
        unrecorded.append({"rows": list(rows), "error_code": code, "message": str(exc), "next_step": next_step})
    if not json_output:
        reason = str(exc) if code in str(exc) else f"{exc}\nError code: {code}."
        console.print(f"[yellow]Warning:[/yellow] not recorded on the Mission's ledger: {escape(', '.join(rows))}.", highlight=False)
        console.print(escape(f"{reason}\n{next_step}"), highlight=False)
