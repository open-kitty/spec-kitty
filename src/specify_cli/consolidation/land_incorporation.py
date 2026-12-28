"""The one incorporation a consolidation performs, as the ``land`` actions it executes record it.

Consolidation is the incorporation boundary (Operator ruling, 28 Dec 2026, "Accept as an
interim implementation"): it executes the ``land`` action of every Work Package edge it
traverses, and all of them name this one incorporation. Executing several land actions
through one incorporation is one landing, not several; whether undertakings land as a
whole or in parts stays open (Wayfinder SA-1).

Its identity is the consolidation run (``ConsolidationState.mission_id`` and its
``started_at``, which a ``--resume`` keeps). Its content is what the run incorporates:
the Mission branch's tip, before the landing when done is recorded on that branch first,
or the target's tip after it. A landing that fails is rolled back with every record the
run wrote. A run that dies between recording done on the Mission branch and the landing
leaves a ``land`` outcome without its landing until ``consolidate --resume`` or
``--abort`` settles it (Operator ruling, 28 Dec 2026, interim).
"""

from __future__ import annotations

from pathlib import Path

from specify_cli.core.git_ops import run_command
from specify_cli.consolidation.state import ConsolidationState
from specify_cli.status import Incorporation

__all__ = ["run_incorporation"]


def run_incorporation(main_repo: Path, state: ConsolidationState, *, content_ref: str, target: str, strategy: str | None) -> Incorporation | None:
    """This run's incorporation, its content read at *content_ref*; ``None`` when that ref cannot be read.

    ``None`` leaves every ``land`` action unexecuted: the move is refused
    (``LAND_REQUIRES_INCORPORATION``) and the done check fails the run, which rolls back.
    """
    code, out, _err = run_command(["git", "rev-parse", "--verify", "--quiet", f"{content_ref}^{{commit}}"], capture=True, check_return=False, cwd=main_repo)
    revision = str(out).strip() if code == 0 and out else ""
    if not revision:
        return None
    return Incorporation(
        consolidation_id=f"{state.mission_id}@{state.started_at}",
        content_revision=revision,
        target=target,
        strategy=strategy,
    )
