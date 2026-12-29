"""Guard evaluation: Core's builtins and asset guards, evaluated against the move's inputs, and the decision they give.

See :mod:`.evaluation` (``evaluate``, ``decide``; ``run_asset_guard_on`` and
``asset_verdicts_for_edges``, which run asset guards before a move is decided),
:mod:`.builtins` (the seven contract builtins), :mod:`.asset_runner` (guard/1) and
:mod:`.context` (``GuardInputs``). Guards record nothing; only ``review-independent`` reads a role.
"""

from __future__ import annotations

from specify_cli.status.guards.builtins import BUILTINS, GuardResult
from specify_cli.status.guards.context import GuardInputs, TransitionEdge
from specify_cli.status.guards.evaluation import (
    AssetGuardVerdicts,
    AssetVerdict,
    GuardOutcome,
    asset_verdicts_for_edges,
    decide,
    evaluate,
    refusal_codes,
    run_asset_guard_on,
)

__all__ = [
    "BUILTINS",
    "AssetGuardVerdicts",
    "AssetVerdict",
    "GuardInputs",
    "GuardOutcome",
    "GuardResult",
    "TransitionEdge",
    "asset_verdicts_for_edges",
    "decide",
    "evaluate",
    "refusal_codes",
    "run_asset_guard_on",
]
