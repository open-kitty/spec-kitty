"""Evaluating a guard a transition names, and deciding a move from the outcomes.

:func:`evaluate` judges one guard entry against :class:`GuardInputs` and returns a
:class:`GuardOutcome`. It is pure and records nothing: recording outcomes, where a
caller does, is the caller's. It dispatches on the guard's implementation:

* a ``builtin:`` guard is evaluated in process (:mod:`.builtins`);
* an ``asset:`` guard is not run here. Its verdict was decided before the move, outside
  any lock, by :func:`run_asset_guard_on` (or :func:`asset_verdicts_for_edges` for a Work
  Package move), and :func:`evaluate` reads it from ``inputs.asset_verdicts``. An asset
  guard with no verdict there was not evaluated by the door that is moving, and refuses
  the move whatever its ``on_indeterminate`` says.

**Where side effects begin.** :func:`run_asset_guard_on` and :func:`asset_verdicts_for_edges`
run pack code (``asset_runner.run_asset_guard``: a child process with the guard/1 input on
stdin) when, and only when, the Mission's recorded copy carries the project's execution
grant (FR-007). Without one the outcome is ``unauthorised`` and nothing is run. Each run is
announced on stderr first (:mod:`.run_warning`).

The four outcomes stay distinct (FR-006; :data:`REFUSAL_CODES`): ``passed``
(:attr:`GuardResult.PASS`) admits the move; ``failed`` (``FAIL``, ``GUARD_FAILED``),
``unavailable`` (``INDETERMINATE``, ``GUARD_UNAVAILABLE``) and ``unauthorised``
(``UNAUTHORISED``, ``GUARD_UNAUTHORISED``) refuse it. ``on_indeterminate`` applies to
``unavailable`` only.

:func:`decide` applies each entry's ``blocking`` flag and each guard's
``on_indeterminate`` to the outcomes of one move: a blocking guard that fails, that is
unauthorised, or that is indeterminate when its definition does not say ``pass``,
refuses the move. An absent ``on_indeterminate`` blocks.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from specify_cli.status.guards.builtins import BUILTINS, GuardResult
from specify_cli.status.guards.context import GuardInputs, TransitionEdge
from specify_cli.status.guards.run_warning import warn_pack_code_runs

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import GuardDefinition, GuardEntry
    from runtime.next.mission_definition import MissionDefinition
    from specify_cli.status.guards.asset_runner import AssetExecutable, AssetFinding, AssetGuardOutcome, GuardRequest

#: The ``on_indeterminate`` value under which an indeterminate result lets the move proceed.
INDETERMINATE_PASSES = "pass"
#: The event a transition authored without one is taken on (guard/1 ``definition.event``, the default applied).
DEFAULT_EVENT = "next"

#: The code each refusing result is named by (``contracts/cli.md``): the outcomes never share one.
REFUSAL_CODES: Mapping[GuardResult, str] = {
    GuardResult.FAIL: "GUARD_FAILED",
    GuardResult.INDETERMINATE: "GUARD_UNAVAILABLE",
    GuardResult.UNAUTHORISED: "GUARD_UNAUTHORISED",
}
#: A Work Package move whose asset guards were evaluated from another state than the one it holds now.
GUARD_STATE_MOVED = "GUARD_STATE_MOVED"

_NOT_EVALUATED = "not evaluated before this move was decided: this door runs no asset guard"
_RUNNER_KINDS: Mapping[str, GuardResult] = {"passed": GuardResult.PASS, "failed": GuardResult.FAIL, "unavailable": GuardResult.INDETERMINATE}

#: What runs one asset guard: ``asset_runner.run_asset_guard``'s signature.
AssetRunner = Callable[..., "AssetGuardOutcome"]


@dataclass(frozen=True)
class GuardOutcome:
    """One guard's verdict on a move, with the terms :func:`decide` judges it under.

    ``findings`` explain a failure or an indeterminate result (empty on a pass).
    ``cause`` says why an asset guard is unavailable or unauthorised.
    ``blocking`` is the entry's; ``on_indeterminate`` is the guard definition's
    (``None`` when it declares none, which blocks).
    """

    guard: str
    result: GuardResult
    findings: tuple[str, ...] = ()
    blocking: bool = True
    on_indeterminate: str | None = None
    cause: str | None = None

    @property
    def counts_as_pass(self) -> bool:
        """True when the move may proceed as far as this guard is concerned, blocking or not."""
        if self.result is GuardResult.PASS:
            return True
        return self.result is GuardResult.INDETERMINATE and self.on_indeterminate == INDETERMINATE_PASSES

    @property
    def refusal_code(self) -> str | None:
        """The code this outcome refuses a move with (``None`` for a pass)."""
        return REFUSAL_CODES.get(self.result)

    def describe(self) -> str:
        """``guard '<id>' <result>``, then the cause and the findings: how a refusal names this guard."""
        text = f"guard {self.guard!r} {self.result.value}"
        if self.cause:
            text += f" ({self.cause})"
        if self.findings:
            text += f": {' '.join(self.findings)}"
        return text


@dataclass(frozen=True)
class AssetVerdict:
    """What running (or not running) one asset guard on one edge came to, decided before the move.

    ``result`` is ``PASS`` (passed), ``FAIL`` (failed), ``INDETERMINATE`` (unavailable) or
    ``UNAUTHORISED``; ``cause`` says why it is unavailable or unauthorised.
    """

    result: GuardResult
    findings: tuple[str, ...] = ()
    cause: str | None = None


@dataclass(frozen=True)
class AssetGuardVerdicts:
    """The asset guards of a Work Package move, run before its write, by edge.

    ``evaluated_from`` is the state the Work Package held when they were run. A move
    decided from another state finds no verdict for its edge and is refused
    (:data:`GUARD_STATE_MOVED`): a guard judged one edge, not the one now taken.
    """

    evaluated_from: str
    by_edge: Mapping[tuple[str, str], Mapping[str, AssetVerdict]]

    def on(self, source: str, target: str) -> Mapping[str, AssetVerdict] | None:
        return self.by_edge.get((source, target))


def evaluate(entry: GuardEntry, definition: GuardDefinition, inputs: GuardInputs) -> GuardOutcome:
    """Evaluate the guard *entry* names, implemented as *definition* says, against *inputs*.

    A built-in is evaluated here; an asset guard's verdict is read from
    ``inputs.asset_verdicts`` (module docstring). Raises ``GuardBuiltinUnknownError`` for
    a built-in this Core does not implement; a recorded definition that passed the
    loader carries none.
    """
    # Imported here, not at module level: the ``specify_cli.status`` facade re-exports this
    # module (SR-2), and ``runtime.next.lifecycle_definition`` imports that facade while it loads.
    from runtime.next.lifecycle_definition import GuardBuiltinUnknownError

    if entry.ref != definition.id:
        raise ValueError(f"guard entry {entry.ref!r} is evaluated against the definition of {definition.id!r}")
    on_indeterminate = definition.on_indeterminate or None
    if definition.asset is not None:
        verdict = (inputs.asset_verdicts or {}).get(entry.ref)
        if verdict is None:
            # Not evaluated is not "could not evaluate": it refuses whatever on_indeterminate says.
            return GuardOutcome(guard=entry.ref, result=GuardResult.INDETERMINATE, blocking=entry.blocking, cause=_NOT_EVALUATED)
        return GuardOutcome(
            guard=entry.ref, result=verdict.result, findings=verdict.findings, blocking=entry.blocking, on_indeterminate=on_indeterminate, cause=verdict.cause
        )
    builtin = BUILTINS.get(definition.builtin)
    if builtin is None:
        raise GuardBuiltinUnknownError(f"guard {definition.id!r} is implemented by {definition.implemented_by!r}, which is not a builtin this Core implements")
    result, findings = builtin(dataclasses.replace(inputs, config=entry.config))
    return GuardOutcome(guard=entry.ref, result=result, findings=findings, blocking=entry.blocking, on_indeterminate=on_indeterminate)


def decide(outcomes: Iterable[GuardOutcome]) -> tuple[bool, tuple[GuardOutcome, ...]]:
    """Whether the move is allowed, and the outcomes that refuse it.

    A non-blocking guard never refuses the move, whatever its result.
    """
    refusals = tuple(outcome for outcome in outcomes if outcome.blocking and not outcome.counts_as_pass)
    return not refusals, refusals


def refusal_codes(refusals: Iterable[GuardOutcome]) -> tuple[str, ...]:
    """The distinct codes of *refusals*, in the order they first appear."""
    return tuple(dict.fromkeys(code for code in (outcome.refusal_code for outcome in refusals) if code))


# ---------------------------------------------------------------------------
# Running asset guards: side effects begin here
# ---------------------------------------------------------------------------


def run_asset_guard_on(
    entry: GuardEntry,
    guard: GuardDefinition,
    inputs: GuardInputs,
    *,
    lifecycle_id: str | None = None,
    runner: AssetRunner | None = None,
) -> AssetVerdict:
    """Run the asset guard *entry* names on ``inputs.edge``, when the project granted it execution.

    The guard runs only when ``inputs.definition`` (the Mission's recorded copy) carries
    an execution grant; the grant was checked against the copy's fingerprint when the
    copy was read (``frozen_definition``), so its presence decides. Without one the
    verdict is ``unauthorised`` and *runner* is not called. An asset the copy does not
    carry, or that cannot run, is ``unavailable`` with the cause named, never an error.

    *lifecycle_id* names the Work Package lifecycle the edge belongs to; without it the
    edge is a step transition, and ``inputs.edge.source`` is the step. *runner* defaults to
    ``asset_runner.run_asset_guard``.
    """
    from specify_cli.core.execution_grants import recorded_grant  # noqa: PLC0415 -- core imports the status package

    definition = inputs.definition
    grant = recorded_grant(definition) if definition is not None else None
    if definition is None or grant is None:
        return AssetVerdict(GuardResult.UNAUTHORISED, cause="the project has not granted this pack execution, so the guard did not run")
    prepared = _asset_request(entry, guard, inputs, definition, grant.pack, lifecycle_id)
    if isinstance(prepared, AssetVerdict):
        return prepared
    executable, request = prepared
    if runner is None:
        from specify_cli.status.guards.asset_runner import run_asset_guard  # noqa: PLC0415

        runner = run_asset_guard
    warn_pack_code_runs("guard", guard.id, executable, grant)
    outcome = runner(executable, request, timeout_seconds=guard.timeout_seconds)
    return AssetVerdict(_RUNNER_KINDS[outcome.kind], findings=tuple(_finding_text(finding) for finding in outcome.findings), cause=outcome.cause)


def _finding_text(finding: AssetFinding) -> str:
    """A guard's finding as a refusal shows it: its path, then its message (shortened for display only)."""
    return f"{finding.path}: {finding.display()}" if finding.path else finding.display()


def _asset_request(
    entry: GuardEntry,
    guard: GuardDefinition,
    inputs: GuardInputs,
    definition: MissionDefinition,
    pack: str,
    lifecycle_id: str | None,
) -> tuple[AssetExecutable, GuardRequest] | AssetVerdict:
    """The executable and guard/1 request for one run, or the ``unavailable`` verdict saying why there is none."""
    from runtime.next.mission_definition import ASSETS_DIRNAME, MissionDefinitionError, asset_executable  # noqa: PLC0415
    from specify_cli.status.guards.asset_runner import AssetExecutable, GuardRequest, PackRef  # noqa: PLC0415

    asset_id = guard.asset
    if asset_id is None or definition.root is None:
        return AssetVerdict(GuardResult.INDETERMINATE, cause=f"guard {guard.id!r} names no asset this Mission's recorded copy can run")
    assets_dir = definition.root / ASSETS_DIRNAME
    try:
        spec = asset_executable(assets_dir, asset_id, f"guard {guard.id!r}")
    except MissionDefinitionError as exc:
        return AssetVerdict(GuardResult.INDETERMINATE, cause=f"[{exc.error_code}] {exc}")
    edge = inputs.edge
    try:
        request = GuardRequest(
            guard=PackRef(pack, guard.id),
            mission_type=PackRef(pack, definition.id),
            from_state=edge.source,
            to_state=edge.target,
            event=edge.event or DEFAULT_EVENT,
            lifecycle=PackRef(pack, lifecycle_id) if lifecycle_id is not None else None,
            step=None if lifecycle_id is not None else edge.source,
            config=dict(entry.config) if entry.config else None,
            parameters=inputs.parameters(),
        )
    except ValueError as exc:
        return AssetVerdict(GuardResult.INDETERMINATE, cause=f"its guard/1 input cannot be built ({exc})")
    executable = AssetExecutable(runtime=spec.runtime, min_version=spec.min_version, entry=spec.entry, assets_dir=assets_dir, args=spec.args)
    return executable, request


def asset_verdicts_for_edges(
    edges: Sequence[TransitionEdge],
    inputs: GuardInputs,
    *,
    runner: AssetRunner | None = None,
) -> AssetGuardVerdicts | None:
    """Run the asset guards of each Work Package edge in *edges*, in order, before the move's write.

    ``inputs.definition`` is the Mission's recorded copy, whose lifecycle names the
    edges' guards; *edges* chain from ``edges[0].source``, the state the Work Package
    holds now (a batch takes several). An edge outside the lifecycle, or without an asset
    guard, runs nothing (the move's own decision refuses or admits it). Returns ``None``
    when the lifecycle names no asset guard at all, so the move is decided as before.
    """
    definition = inputs.definition
    lifecycle = definition.lifecycle if definition is not None else None
    if lifecycle is None or not edges or not any(guard.asset is not None for guard in lifecycle.guards.values()):
        return None
    by_edge: dict[tuple[str, str], Mapping[str, AssetVerdict]] = {}
    for move in edges:
        declared = lifecycle.edges.get((move.source, move.target))
        if declared is None:
            continue
        on_edge = dataclasses.replace(inputs, edge=TransitionEdge(source=move.source, target=move.target, event=declared.event))
        by_edge[(move.source, move.target)] = {
            entry.ref: run_asset_guard_on(entry, lifecycle.guards[entry.ref], on_edge, lifecycle_id=lifecycle.id, runner=runner)
            for entry in declared.guards
            if lifecycle.guards[entry.ref].asset is not None
        }
    return AssetGuardVerdicts(evaluated_from=edges[0].source, by_edge=by_edge)


__all__ = [
    "AssetGuardVerdicts",
    "AssetVerdict",
    "GuardOutcome",
    "asset_verdicts_for_edges",
    "decide",
    "evaluate",
    "refusal_codes",
    "run_asset_guard_on",
]
