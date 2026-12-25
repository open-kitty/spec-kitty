"""Guard evaluation: Core's builtins, evaluated against the move's inputs, and the decision they give.

See :mod:`.evaluation` (``evaluate``, ``decide``), :mod:`.builtins` (the six contract
builtins) and :mod:`.context` (``GuardInputs``). Guards record nothing and read no role.
"""

from __future__ import annotations

from specify_cli.status.guards.builtins import BUILTINS, GuardResult
from specify_cli.status.guards.context import GuardInputs, TransitionEdge
from specify_cli.status.guards.evaluation import GuardOutcome, decide, evaluate

__all__ = ["BUILTINS", "GuardInputs", "GuardOutcome", "GuardResult", "TransitionEdge", "decide", "evaluate"]
