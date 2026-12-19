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
    AuditStep,
    DecisionRequest,
    MissionPolicySnapshot,
    MissionRunSnapshot,
    MissionTemplate,
    NextDecision,
    PromptStep,
    StepContextBundle,
)
from runtime.next.decision import DecisionKind

def _resolve_next_unified_step(
    template: MissionTemplate,
    snapshot: MissionRunSnapshot,
) -> PromptStep | AuditStep | None:
    """Find the next runnable step via deterministic DAG traversal.

    Combined sequence: regular steps first (template order), then audit steps
    (template order, with depends_on resolved).

    1. Skip completed steps (in snapshot.completed_steps)
    2. Skip the currently issued step (snapshot.issued_step_id)
    3. For each remaining step, verify all depends_on are in completed_steps
    4. Among eligible steps, return the first by combined sequence order
    5. Return None if no step is eligible (all done or all blocked)
    """
    completed = set(snapshot.completed_steps)

    for step in template.steps:
        if step.id in completed:
            continue
        if step.id == snapshot.issued_step_id:
            continue
        unmet = [dep for dep in step.depends_on if dep not in completed]
        if unmet:
            continue
        return step

    for audit_step in template.audit_steps:
        if audit_step.id in completed:
            continue
        if audit_step.id == snapshot.issued_step_id:
            continue
        unmet = [dep for dep in audit_step.depends_on if dep not in completed]
        if unmet:
            continue
        return audit_step

    return None


def _has_remaining_steps(
    template: MissionTemplate,
    snapshot: MissionRunSnapshot,
) -> bool:
    """Return True if there are uncompleted steps (excluding issued), in both regular and audit lists."""
    for step in template.steps:
        if step.id in snapshot.completed_steps:
            continue
        if step.id == snapshot.issued_step_id:
            continue
        return True
    for audit_step in template.audit_steps:
        if audit_step.id in snapshot.completed_steps:
            continue
        if audit_step.id == snapshot.issued_step_id:
            continue
        return True
    return False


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


def plan_next(
    snapshot: MissionRunSnapshot,
    mission_template: MissionTemplate,
    policy_snapshot: MissionPolicySnapshot,
    actor_context: dict[str, Any] | None = None,
    live_template_path: Path | None = None,
) -> NextDecision:
    """Compute the next deterministic decision for a mission run.

    Uses DAG-based resolution instead of linear step_index.
    Checks pending decisions before DAG traversal.
    Detects template drift if live_template_path is provided.
    """
    actor_context = actor_context or {}

    # Blocked reason takes priority over everything.
    if snapshot.blocked_reason:
        return NextDecision(
            kind=DecisionKind.blocked.value,
            run_id=snapshot.run_id,
            mission_key=snapshot.mission_key,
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

    # Pending decisions block before DAG traversal.
    if snapshot.pending_decisions:
        first_key = sorted(snapshot.pending_decisions.keys())[0]  # deterministic
        req = DecisionRequest.model_validate(snapshot.pending_decisions[first_key])
        # Derive input_key from decision_id prefix for input-keyed decisions.
        input_key: str | None = None
        if req.decision_id.startswith("input:"):
            input_key = req.decision_id[len("input:"):]
        return NextDecision(
            kind=DecisionKind.decision_required.value,
            run_id=snapshot.run_id,
            mission_key=snapshot.mission_key,
            step_id=req.step_id,
            decision_id=req.decision_id,
            input_key=input_key,
            question=req.question,
            options=req.options if req.options else None,
            reason="pending_decision",
        )

    # DAG-based step resolution (unified: PromptStep + AuditStep).
    step = _resolve_next_unified_step(mission_template, snapshot)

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

    # --- AuditStep handling ---
    if isinstance(step, AuditStep):
        if step.audit.enforcement == "blocking":
            # Blocking audit → decision_required; input_key is None for audit decisions.
            return NextDecision(
                kind=DecisionKind.decision_required.value,
                run_id=snapshot.run_id,
                mission_key=snapshot.mission_key,
                step_id=step.id,
                step_title=step.title,
                decision_id=f"audit:{step.id}",
                input_key=None,
                question=f"Audit checkpoint: {step.title}. Approve to continue?",
                options=["approve", "reject"],
            )
        else:
            # Advisory audit → emit as a regular step; no requires_inputs check.
            context = StepContextBundle(
                run_id=snapshot.run_id,
                mission_key=snapshot.mission_key,
                step_id=step.id,
                step_title=step.title,
                step_description=step.description,
                expected_output=None,
                policy_snapshot=policy_snapshot,
                actor_context=actor_context,
            )
            return NextDecision(
                kind=DecisionKind.step.value,
                run_id=snapshot.run_id,
                mission_key=snapshot.mission_key,
                step_id=step.id,
                step_title=step.title,
                prompt=f"Execute audit step '{step.id}': {step.title}",
                context=context,
            )

    # --- PromptStep handling ---
    # Check for missing required inputs -> emit input-keyed decision.
    missing_inputs = [
        required
        for required in step.requires_inputs
        if required not in snapshot.inputs and required not in snapshot.decisions
    ]
    if missing_inputs:
        missing = missing_inputs[0]
        decision_id = f"input:{missing}"
        return NextDecision(
            kind=DecisionKind.decision_required.value,
            run_id=snapshot.run_id,
            mission_key=snapshot.mission_key,
            step_id=step.id,
            decision_id=decision_id,
            input_key=missing,
            question=f"Input required before step '{step.id}': provide value for '{missing}'.",
            reason="missing_required_input",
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
