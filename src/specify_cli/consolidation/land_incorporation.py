"""The one incorporation a consolidation performs, as the ``land`` actions it executes record it.

Consolidation is the incorporation boundary (Operator ruling, 28 Dec 2026, "Accept as an
interim implementation"): it executes the ``land`` action of every Work Package edge it
traverses, and all of them name this one incorporation. Executing several land actions
through one incorporation is one landing, not several; whether undertakings land as a
whole or in parts stays open (Wayfinder SA-1).

Its identity is the consolidation run (``ConsolidationState.mission_id`` and its
``started_at``, which a ``--resume`` keeps). Its content is the target's tip the
reconciliation gate verified, which the record keeps too, so a run that resumes after the
landing tells the same landing again and the ledger holds it once.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from specify_cli.consolidation.state import ConsolidationState
from specify_cli.core.git_ops import run_command
from specify_cli.status import Incorporation

__all__ = ["run_incorporation"]


def run_incorporation(main_repo: Path, state: ConsolidationState, *, target: str, strategy: str | None) -> Incorporation | None:
    """This run's incorporation; ``None`` when the record names no verified landing, or its commit cannot be read.

    ``None`` leaves every ``land`` action unexecuted: the move is refused
    (``LAND_REQUIRES_INCORPORATION``), the done check fails the run, and ``--resume``
    completes it.
    """
    landed = state.reconciliation_passed_target_sha
    if not landed:
        return None
    ret, committed_at, _err = run_command(["git", "show", "-s", "--format=%ct", landed], capture=True, check_return=False, cwd=main_repo)
    if ret != 0 or not committed_at.strip().isdigit():
        return None
    return Incorporation(
        consolidation_id=f"{state.mission_id}@{state.started_at}",
        content_revision=landed,
        target=target,
        target_revision=landed,
        strategy=strategy,
        landed_at=datetime.fromtimestamp(int(committed_at), UTC).isoformat(),
    )
