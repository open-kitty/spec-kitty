"""Deterministic mission planner with DAG-based step resolution.

Layer rule (C-001 / NFR-003): this module lives inside the runtime package
(``runtime.next._internal_runtime``): no ``charter`` or ``doctrine``
(Python modules) imports.

``kernel.clock`` is the one sanctioned exception (mission
``kernel-clock-single-door``, D-1): this invariant is about runtime
re-extractability -- not depending on the doctrine-family internals that
would break if ``runtime`` were ever split back into its own package -- not
about general purity. ``kernel`` is the stdlib-only layer floor every
package may import (it is not part of the doctrine family and carries no
doctrine-family coupling), so a ``kernel.clock`` import does not violate the
re-extractability rationale this rule protects.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any


# Internalized from spec-kitty-runtime 0.4.3 as part of
# `shared-package-boundary-cutover-01KQ22DS` (mission). See
# `runtime-standalone-package-retirement-01KQ20Z8` for the upstream
# public-API inventory.
from runtime.next._internal_runtime.schema import (
    MissionPolicySnapshot,
    END,
    MissionRunSnapshot,
    MissionTemplate,
    NextDecision,
    PromptStep,
    StepContextBundle,
)
from runtime.next.decision import DecisionKind


def _resolve_next_step(
    template: MissionTemplate,
    snapshot: MissionRunSnapshot,
) -> PromptStep | None:
    """Find the next runnable step via deterministic DAG traversal.

    1. Skip completed steps (in snapshot.completed_steps)
    2. Skip the currently issued step (snapshot.issued_step_id)
    3. For each remaining step, verify all depends_on are in completed_steps
    4. Among eligible steps, return the first in template order
    5. Return None if no step is eligible (all done or all blocked)
    """
    completed = set(snapshot.completed_steps)
    for step in template.steps:
        if step.id in completed or step.id == snapshot.issued_step_id:
            continue
        if any(dep not in completed for dep in step.depends_on):
            continue
        return step
    return None


def _has_remaining_steps(
    template: MissionTemplate,
    snapshot: MissionRunSnapshot,
) -> bool:
    """Return True if there are uncompleted steps (excluding the issued one)."""
    return any(step.id not in snapshot.completed_steps and step.id != snapshot.issued_step_id for step in template.steps)


def _check_template_drift(
    snapshot: MissionRunSnapshot,
    live_template_path: Path,
) -> str | None:
    """Return drift reason if live template hash differs from frozen hash.
    Returns None if no drift or if live template doesn't exist."""
    if not live_template_path.exists():
        return None
    live_bytes = live_template_path.read_bytes()
    live_hash = hashlib.sha256(live_bytes).hexdigest()  # noqa: TID251 - production raw SHA-256 owner
    if live_hash != snapshot.template_hash:
        return "Template changed during active run. Migration required."
    return None


#: The ``error_code`` of a run whose position names no step of its frozen template.
POSITION_NOT_A_STEP = "NEXT_POSITION_NOT_A_STEP"


def plan_next(
    snapshot: MissionRunSnapshot,
    mission_template: MissionTemplate,
    policy_snapshot: MissionPolicySnapshot,
    actor_context: dict[str, Any] | None = None,
    live_template_path: Path | None = None,
) -> NextDecision:
    """Compute the next deterministic decision for a mission run.

    Uses DAG-based resolution instead of linear step_index.
    Detects template drift if live_template_path is provided.
    """
    actor_context = actor_context or {}

    # Blocked reason takes priority over everything.
    if snapshot.blocked_reason:
        return NextDecision(
            kind=DecisionKind.blocked.value,
            run_id=snapshot.run_id,
            mission_key=snapshot.mission_key,
            step_id=snapshot.issued_step_id,
            reason=snapshot.blocked_reason,
        )

    # Template drift detection.
    if live_template_path is not None:
        drift_reason = _check_template_drift(snapshot, live_template_path)
        if drift_reason:
            return NextDecision(
                kind=DecisionKind.blocked.value,
                run_id=snapshot.run_id,
                mission_key=snapshot.mission_key,
                reason=drift_reason,
            )

    # A run that took a transition goes where it leads: the reserved end, or the
    # step it names (issued again when it was completed before: a declared
    # back-edge). A run that took none follows the listed order (the DAG).
    if snapshot.position == END:
        return NextDecision(
            kind=DecisionKind.terminal.value,
            run_id=snapshot.run_id,
            mission_key=snapshot.mission_key,
            reason="The run reached the definition's end",
        )
    if snapshot.position is not None:
        step = next((candidate for candidate in mission_template.steps if candidate.id == snapshot.position), None)
        if step is None:
            return NextDecision(
                kind=DecisionKind.blocked.value,
                run_id=snapshot.run_id,
                mission_key=snapshot.mission_key,
                reason=f"The run's position {snapshot.position!r} is not a step of its frozen template.",
                error_code=POSITION_NOT_A_STEP,
            )
    else:
        step = _resolve_next_step(mission_template, snapshot)

    if step is None:
        # Distinguish true completion from unschedulable DAG.
        if _has_remaining_steps(mission_template, snapshot):
            return NextDecision(
                kind=DecisionKind.blocked.value,
                run_id=snapshot.run_id,
                mission_key=snapshot.mission_key,
                reason="No eligible steps: remaining steps have unmet dependencies.",
            )
        return NextDecision(
            kind=DecisionKind.terminal.value,
            run_id=snapshot.run_id,
            mission_key=snapshot.mission_key,
            reason="All mission steps completed",
        )

    context = StepContextBundle(
        run_id=snapshot.run_id,
        mission_key=snapshot.mission_key,
        step_id=step.id,
        step_title=step.title,
        step_description=step.description,
        expected_output=step.expected_output,
        policy_snapshot=policy_snapshot,
        actor_context=actor_context,
    )

    prompt = step.prompt or f"Execute step '{step.id}': {step.title}"

    return NextDecision(
        kind=DecisionKind.step.value,
        run_id=snapshot.run_id,
        mission_key=snapshot.mission_key,
        step_id=step.id,
        step_title=step.title,
        prompt=prompt,
        context=context,
    )
