"""Engine-adapter seam for ``runtime.next.runtime_bridge`` (FR-013, #2531 WP03).

**Sole home of the ``_internal_runtime`` engine/planner private surface.** No
other module under ``src/runtime/next/`` may import or attribute-access the
``_internal_runtime.engine`` / ``.planner`` submodules -- enforced by the
architecture guard in ``tests/runtime/test_bridge_engine.py``. The adapter
wraps the reads and the planning the bridge and its seams need
(``_read_snapshot``, ``_load_frozen_template``, ``plan_next``, ``plan_advance``)
and the engine's one commit path (``commit_advance``). It writes no run event
and no snapshot of its own: the run-event journal and ``state.json`` are
written only by the engine's commit (#2562).

Each wrapper below re-exposes the identical private name it wraps and delegates
via a **live module-attribute lookup** (``_engine.<name>(...)`` /
``_planner.<name>(...)``), never a cached ``from ... import name`` binding. This
preserves the exact behavior the WP01 parity oracle depends on: the oracle
patches ``_internal_runtime.engine._append_event`` / ``._write_snapshot`` /
``._read_snapshot`` directly on the source module
(``tests/runtime/_bridge_oracle.py::capture_side_effects``), and a live
attribute lookup observes that patch regardless of which module performs the
call — a snapshotted ``from module import name`` would not.

The retrospective names this adapter needs are owned by
``runtime_bridge_retrospective`` and are called there directly, so a test that
intercepts one patches it on that module.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import yaml

from runtime.next._internal_runtime import engine as _engine
from runtime.next._internal_runtime import planner as _planner
from runtime.next._internal_runtime import GuardVerdict
from runtime.next._internal_runtime.schema import MissionPolicySnapshot, MissionRunSnapshot, MissionRuntimeError, MissionTemplate
from runtime.next import runtime_bridge_retrospective as _retrospective

if TYPE_CHECKING:
    from collections.abc import Callable

    from runtime.next._internal_runtime import MissionRunRef, NextDecision, ProgressionRecorder
    from runtime.next._internal_runtime.engine import AdvancePlan, ResultType, TransitionGuardCheck
    from runtime.next._internal_runtime.events import RuntimeEventEmitter
    from mission_runtime import OwnedCheckout
    from runtime.next._internal_runtime.schema import PromptTransition, PromptTransitionGuard
    from runtime.next.lifecycle_definition import GuardDefinition
    from runtime.next.mission_definition import MissionDefinition
    from specify_cli.core.authority import AuthorityRequirement
    from specify_cli.status import GuardOutcome, TransitionEdge
    from specify_cli.status.guards import AssetVerdict

# ---------------------------------------------------------------------------
# T011 — engine/planner private-access wrappers (reads and planning)
# ---------------------------------------------------------------------------


def _read_snapshot(run_dir: Path) -> MissionRunSnapshot:
    """Wrap ``_internal_runtime.engine._read_snapshot`` (live attribute lookup)."""
    return _engine._read_snapshot(run_dir)


def _load_frozen_template(run_dir: Path) -> MissionTemplate:
    """Wrap ``_internal_runtime.engine._load_frozen_template`` (live attribute lookup)."""
    return _engine._load_frozen_template(run_dir)


def plan_next(
    snapshot: MissionRunSnapshot,
    mission_template: MissionTemplate,
    policy_snapshot: MissionPolicySnapshot,
    actor_context: dict[str, Any] | None = None,
    live_template_path: Path | None = None,
) -> NextDecision:
    """Wrap ``_internal_runtime.planner.plan_next`` (live attribute lookup)."""
    return _planner.plan_next(
        snapshot,
        mission_template,
        policy_snapshot,
        actor_context=actor_context,
        live_template_path=live_template_path,
    )


# ---------------------------------------------------------------------------
# Guarded step transitions (FR-005): the chooser the engine takes a guarded branch with
# ---------------------------------------------------------------------------


@dataclass
class StepGuardSite:
    """Where a ``next`` runs a step transition's asset guards, and what it has already run.

    ``memo`` keeps each asset guard's verdict for one ``next`` call, keyed by step, target,
    event and guard, so the event check and the advance plan run a guard once between them.
    The plan is made outside the run-cursor lock and committed under it with a
    compare-and-swap on the issued step (``commit_advance``, ``StaleAdvancePlan``), so a
    guard is run before the lock and a run that moved meanwhile is refused, not retried.
    """

    repo_root: Path
    mission_slug: str
    owned: OwnedCheckout | None = None
    memo: dict[tuple[str, str, str | None, str], AssetVerdict] = field(default_factory=dict)
    _definition: tuple[MissionDefinition | None, str | None] | None = None

    def recorded(self) -> tuple[MissionDefinition | None, str | None]:
        """The Mission's recorded definition, or the cause it cannot be read (read once)."""
        if self._definition is None:
            from runtime.next.mission_definition import MissionDefinitionError
            from runtime.next.runtime_bridge_io import recorded_definition

            try:
                self._definition = (recorded_definition(self.repo_root, self.mission_slug, self.owned), None)
            except (MissionDefinitionError, OSError) as exc:
                self._definition = (None, f"the Mission's recorded definition cannot be read ({exc})")
        return self._definition


def step_role_requirement(site: StepGuardSite | None, step_id: str) -> AuthorityRequirement | None:
    """The authority the recorded step ``step_id`` requires (its ``role``, ADR-0097 decision 1); ``None`` when it declares none.

    Read from the Mission's recorded definition (``site``); a record that cannot be read
    here requires nothing here, and the advance's own reads report it.
    """
    from specify_cli.core.authority import AuthorityRequirement

    if site is None:
        return None
    definition, _unreadable = site.recorded()
    step = definition.step(step_id) if definition is not None else None
    if step is None or not step.role:
        return None
    return AuthorityRequirement(step.role, "step", step_id)


#: How a step transition's asset guard that never ran is named: it refuses whatever ``on_indeterminate`` says.
_STEP_NOT_EVALUATED = "not evaluated"


def _asset_step_verdict(
    site: StepGuardSite | None, agent: str | None, edge: TransitionEdge, guard: PromptTransitionGuard
) -> tuple[AssetVerdict, GuardDefinition] | str:
    """Run (once per site) the asset guard *guard* on a step transition, with the recorded definition it is judged by.

    Returns the cause it was not evaluated instead when there is no site, the recorded
    definition cannot be read, it carries no such guard, or it implements the guard
    otherwise than as an asset. Not evaluated is not "could not evaluate": the caller
    refuses it whatever ``on_indeterminate`` says, as the status door does.
    """
    from runtime.next.lifecycle_definition import GuardEntry
    from specify_cli.status import GuardInputs, run_asset_guard_on

    if site is None:
        return "this caller names no Mission to run it in"
    definition, unreadable = site.recorded()
    if definition is None:
        return unreadable or "the Mission records no definition"
    if definition.root is None:
        return "the Mission's recorded definition has no directory to run it in"
    recorded = definition.guards.get(guard.ref)
    if recorded is None:
        return f"the recorded definition carries no guard {guard.ref!r}"
    if recorded.asset is None:
        return f"the recorded definition implements guard {guard.ref!r} by {recorded.implemented_by!r}, not an asset"
    key = (edge.source, edge.target, edge.event, guard.ref)
    if key not in site.memo:
        mission_directory = definition.root.parent
        inputs = GuardInputs(edge=edge, actor=agent, step=edge.source, repo_root=site.repo_root, mission_directory=mission_directory, definition=definition)
        entry = GuardEntry(ref=guard.ref, config=dict(guard.config), blocking=guard.blocking)
        site.memo[key] = run_asset_guard_on(entry, recorded, inputs)
    return site.memo[key], recorded


def _step_guard_verdict(agent: str | None, step_id: str, event: str | None, transition: PromptTransition, site: StepGuardSite | None = None) -> GuardVerdict:
    """How the guards of ``transition`` of ``step_id`` judge it: why it may not be taken (empty when it may), and each outcome.

    Built-in guards are evaluated by Core's builtins (``specify_cli.status.guards``:
    ``evaluate``, then ``decide``) against what a step transition supplies. That is
    deliberately minimal:

    * ``edge``: from ``step_id`` to the transition's target, on ``event`` (``None``: ``next``);
    * ``actor``: the agent ``next`` names (``--agent``);
    * ``step``: ``step_id``.

    Nothing else: ``next`` carries no workspace, reason or review reference. So
    ``transition-context-complete`` asks for the actor, and also fails a transition on
    an event named ``start`` (no workspace) or ``reset`` (no reason); ``review-ref``
    fails unless it is non-blocking. A built-in a step transition may not carry
    (``GUARD_NOT_APPLICABLE_TO_STEP``, which the definition loader refuses at create)
    is counted as failing, so a hand-edited frozen template never takes it unjudged.

    An asset guard runs under guard/1 with the generic facts ``repository_root`` and
    ``mission_directory`` (``site``), only when the Mission's recorded copy carries the
    project's execution grant; its outcome is named as a move's is (``GUARD_FAILED``,
    ``GUARD_UNAVAILABLE``, ``GUARD_UNAUTHORISED``), judged by the recorded definition's
    guard (its ``on_indeterminate``), never the frozen template's. One that is not
    evaluated (no ``site``, an unreadable recorded definition, a guard it does not carry or
    implements otherwise) refuses the transition as unavailable, whatever
    ``on_indeterminate`` says.
    """
    from runtime.next.lifecycle_definition import STEP_TRANSITION_BUILTINS, GuardDefinition, GuardEntry, GuardNotApplicableToStepError
    from runtime.next.mission_definition import asset_reference
    from specify_cli.status import GuardInputs, GuardOutcome, GuardResult, TransitionEdge, decide, evaluate

    edge = TransitionEdge(source=step_id, target=transition.to, event=event)
    inputs = GuardInputs(edge=edge, actor=agent, step=step_id)
    outcomes: list[GuardOutcome] = []
    for guard in transition.guards:
        entry = GuardEntry(ref=guard.ref, config=dict(guard.config), blocking=guard.blocking)
        definition = GuardDefinition(id=guard.ref, implemented_by=guard.implemented_by, on_indeterminate=guard.on_indeterminate or "block")
        if asset_reference(guard.implemented_by) is not None:
            ran = _asset_step_verdict(site, agent, edge, guard)
            if isinstance(ran, str):
                cause = f"{_STEP_NOT_EVALUATED}: {ran}"
                outcomes.append(GuardOutcome(guard=guard.ref, result=GuardResult.INDETERMINATE, blocking=guard.blocking, cause=cause))
                continue
            verdict, recorded = ran
            outcomes.append(evaluate(entry, recorded, dataclasses.replace(inputs, asset_verdicts={guard.ref: verdict})))
            continue
        if not guard.implemented_by.startswith("builtin:") or definition.builtin not in STEP_TRANSITION_BUILTINS:
            finding = f"{GuardNotApplicableToStepError.error_code}: {guard.implemented_by} judges a Work Package, not a step transition"
            outcomes.append(GuardOutcome(guard=guard.ref, result=GuardResult.FAIL, findings=(finding,), blocking=guard.blocking))
            continue
        outcomes.append(evaluate(entry, definition, inputs))
    _allowed, refusals = decide(outcomes)
    assets = {guard.ref for guard in transition.guards if asset_reference(guard.implemented_by) is not None}
    return GuardVerdict(
        refusals=tuple(_named(outcome, coded=outcome.guard in assets) for outcome in refusals),
        outcomes=tuple(_recorded_outcome(outcome) for outcome in outcomes),
    )


def _recorded_outcome(outcome: GuardOutcome) -> dict[str, Any]:
    """*outcome* as the write contract records it (``GuardOutcome``); a guard that never ran is ``indeterminate`` there."""
    from specify_cli.status import GuardResult

    result = outcome.result if outcome.result in (GuardResult.PASS, GuardResult.FAIL) else GuardResult.INDETERMINATE
    findings = [{"message": message} for message in (outcome.cause, *outcome.findings) if message]
    return {"guard": outcome.guard, "result": result.value, "blocking": outcome.blocking} | ({"findings": findings} if findings else {})


def _named(outcome: GuardOutcome, *, coded: bool) -> str:
    """One refusing guard; an asset guard's is led by its outcome's code: ``[GUARD_FAILED] guard 'x' fail (...)``."""
    detail = f"guard {outcome.guard!r} {outcome.result.value}"
    reasons = [part for part in (outcome.cause, *outcome.findings) if part]
    if reasons:
        detail += f" ({'; '.join(reasons)})"
    return f"[{outcome.refusal_code}] {detail}" if coded and outcome.refusal_code else detail


def step_guard_check(agent: str | None, site: StepGuardSite | None = None) -> TransitionGuardCheck:
    """The guard check a ``next`` by ``agent`` injects into the engine (``guard_check``).

    The engine takes the one transition on the reported event whose guards pass under
    it; none passing is ``STEP_TRANSITION_NO_GUARD_PASSES``, more than one
    ``STEP_TRANSITION_AMBIGUOUS``; both are raised before anything is written. ``site``
    is where asset guards run (:class:`StepGuardSite`); one site shares their verdicts.
    """

    def check(step_id: str, event: str | None, transition: PromptTransition) -> GuardVerdict:
        return _step_guard_verdict(agent, step_id, event, transition, site)

    return check


#: Reading/planning failures of a read-only advance preview: an unreadable run
#: or template (``OSError`` / ``ValueError``, which covers pydantic validation
#: and JSON errors), a runtime error, or malformed template YAML. The real
#: advance that follows reads the same files and reports them with its own
#: existing semantics, so a caller that catches these only skips its
#: pre-resolution -- it never changes behaviour.
StaleAdvancePlan = _engine.StaleAdvancePlan
#: A reported event that selects no transition of the issued step (``--event``); nothing was written.
TransitionEventError = _engine.TransitionEventError
PLAN_UNAVAILABLE_ERRORS = (OSError, ValueError, MissionRuntimeError, yaml.YAMLError)


def plan_advance(
    run_ref: MissionRunRef,
    agent_id: str,
    result: str = "success",
    *,
    expected_issued_step: str | None = None,
    event: str | None = None,
    site: StepGuardSite | None = None,
) -> AdvancePlan:
    """Wrap ``_internal_runtime.engine.plan_advance`` (live attribute lookup) --
    the engine's single, pure "apply the result and plan the next step"
    authority (WP11 review cycle 1, findings 3/4).

    ``expected_issued_step`` carries the caller-evaluated bootstrap step into
    the plan so ``commit_advance`` can refuse a run whose issued step changed
    since (#5682 expected-step CAS). ``None`` preserves today's behaviour.
    ``event`` is the declared event the result reports (``next --event``); a guarded
    branch is judged by :func:`step_guard_check` for ``agent_id``."""
    return _engine.plan_advance(
        run_ref,
        agent_id,
        cast("ResultType", result),
        expected_issued_step=expected_issued_step,
        event=event,
        guard_check=step_guard_check(agent_id, site),
    )


def commit_advance(
    run_ref: MissionRunRef,
    plan: AdvancePlan,
    agent_id: str,
    emitter: RuntimeEventEmitter | None = None,
    *,
    before_run_completed: Callable[[], None] | None = None,
    record: ProgressionRecorder | None = None,
) -> NextDecision:
    """Wrap ``_internal_runtime.engine.commit_advance`` (live attribute lookup):
    commit a plan the caller already computed (no second planning). Raises
    :class:`StaleAdvancePlan` -- writing nothing -- when the run moved on.
    ``before_run_completed`` is the engine's abort-only guard on the
    transition into terminal (called before ``MissionRunCompleted``)."""
    return _engine.commit_advance(run_ref, plan, agent_id, emitter, before_run_completed=before_run_completed, record=record)


def reissue_blocked_step(run_ref: Any, agent: str, emitter: Any, record: Any = None) -> bool:
    """:func:`_engine.reissue_blocked_step`."""
    return _engine.reissue_blocked_step(run_ref, agent, emitter, record)


def check_reported_event(run_dir: Path, result: str, event: str | None, *, agent: str | None = None, site: StepGuardSite | None = None) -> None:
    """Wrap ``_internal_runtime.engine.check_reported_event`` (live attribute lookup): refuse,
    writing nothing, a result whose event selects no transition of the run's issued step,
    a guarded branch judged as :func:`plan_advance` judges it for ``agent``."""
    _engine.check_reported_event(run_dir, result, event, step_guard_check(agent, site))


def declared_events(run_dir: Path, step_id: str) -> list[dict[str, str]] | None:
    """Wrap ``_internal_runtime.engine.declared_event_transitions`` (live attribute lookup)."""
    return _engine.declared_event_transitions(run_dir, step_id)


class TerminalRetrospective:
    """The retrospective gate around ``MissionRunCompleted`` on the ``next_step`` /
    ``commit_advance`` paths.

    The policy is resolved lazily, on the first terminal call, so a
    non-terminal advance never reads it. :meth:`before_run_completed` is the
    engine's abort-only guard, called only on the transition into terminal:
    under a blocking policy it runs the policy error, if any, else the blocking
    capture, and maps any failure to the one typed
    :class:`RetrospectiveGateRefused`. The engine then aborts the commit before
    anything is written: no event, no emission, no ``state.json``.
    :meth:`after_run_completed` runs the non-blocking capture once the commit
    has returned, and only when the guard was reached, so a re-poll of an
    already-terminal run captures nothing.

    owned-checkout-lifecycle-authority WP11 (FR-009): retrospective policy is
    a P-local governance read for an owned mission, so ``config_root`` is the
    owned root when there is one.
    """

    def __init__(self, *, config_root: Path, mission_slug: str, feature_dir: Path) -> None:
        self._config_root = config_root
        self._mission_slug = mission_slug
        self._feature_dir = feature_dir
        self._resolved: tuple[bool, bool, Exception | None, str] | None = None
        self._reached_terminal = False

    def _resolve(self) -> tuple[bool, bool, Exception | None, str]:
        if self._resolved is None:
            policy, _source_map, policy_error = _retrospective._resolve_retrospective_policy_for_runtime(self._config_root)
            self._resolved = (
                bool(getattr(policy, "enabled", False)),
                _retrospective._retrospective_blocks_completion(policy),
                policy_error,
                _retrospective._resolve_mission_id_for_terminus(self._feature_dir),
            )
        return self._resolved

    def _capture(self, mission_id: str, *, block_on_failure: bool) -> None:
        _retrospective._run_retrospective_learning_capture(
            mission_id=mission_id,
            mission_slug=self._mission_slug,
            feature_dir=self._feature_dir,
            repo_root=self._config_root,
            block_on_failure=block_on_failure,
        )

    def before_run_completed(self) -> None:
        self._reached_terminal = True
        try:
            enabled, blocking, policy_error, mission_id = self._resolve()
            if enabled and blocking:
                if policy_error is not None:
                    raise policy_error
                self._capture(mission_id, block_on_failure=True)
        except Exception as exc:
            raise _retrospective.RetrospectiveGateRefused(exc) from exc

    def after_run_completed(self) -> None:
        if not self._reached_terminal:
            return
        enabled, blocking, _policy_error, mission_id = self._resolve()
        if enabled and not blocking:
            self._capture(mission_id, block_on_failure=False)
