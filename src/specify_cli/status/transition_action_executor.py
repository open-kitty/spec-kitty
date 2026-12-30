"""Core executes the ``on_transition`` actions a recorded lifecycle edge declares (Charter ADR-0096).

A Work Package move along an edge whose recorded lifecycle lists actions is taken only
when they ran. The Operator ruled the order (28 Dec 2026, "Accept, with explicit
partial-failure semantics"): authorisation permits execution, and only successful
execution permits recording the progression.

1. The edge's guards are evaluated (the status pipeline, before this module is reached).
2. :func:`check_executable` establishes that every action of the edge can be performed,
   before any of them runs. A refusal names the action (``TRANSITION_ACTION_NOT_EXECUTABLE``,
   ``LAND_REQUIRES_INCORPORATION``) and nothing has happened.
3. :func:`perform` runs the actions in authored order and returns their outcomes.
4. When one fails, the move is refused (``TRANSITION_ACTION_FAILED``). The outcomes of the
   actions that already ran stay in the refusal, because an unchanged lifecycle state
   does not mean the world is unchanged.
5. The progression is recorded only when every action succeeded.

What happened is recorded as facts of the attempt, beside the transition row
(``status.outcome_facts``): an emission or a landing when its action runs, and the
progression's outcome, taken or refused, when the attempt ends.

The three kinds:

* ``executor_action: land`` is performed by the incorporation boundary, which is
  consolidation (Operator ruling, 28 Dec 2026, "Accept as an interim implementation"). A
  caller that incorporated content hands the :class:`Incorporation` it performed, and the
  ``land`` of each edge it takes records that one incorporation. Several land actions
  executed through one incorporation are one landing, not several. Anywhere else,
  ``land`` is not executable here: the move is refused and consolidation is named.
  Consolidation takes the edge once its landing is verified, so ``land`` has happened before
  any action of the edge can run: an edge that lists an action before its ``land`` is refused,
  because the authored order could not be kept.
* ``run: {asset, config?}`` runs a code asset the Mission's recorded copy carries, to
  action/1 (``asset_runner.run_asset_action``), under the copy's execution grant, as an
  asset guard runs. Exit 0 is done; anything else failed.
* ``emit: {namespace, type}`` is performed by recording the emission fact, whose row is the
  authored event. An event written as one joined identifier is refused by name: the fact names
  the namespace and the type apart, and Core does not guess where one ends.

Which edge carries ``land`` is read from the recorded lifecycle, never from a state name.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from specify_cli.status.emit import TransitionError

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import RecordedLifecycle
    from runtime.next.mission_definition import MissionDefinition
    from runtime.next.transition_actions import TransitionAction
    from specify_cli.core.execution_grants import ExecutionGrant
    from specify_cli.status.guards.asset_runner import ActionRequest, AssetActionOutcome, AssetExecutable
    from specify_cli.status.outcome_facts import MoveAttempt

__all__ = [
    "LAND_REQUIRES_INCORPORATION",
    "TRANSITION_ACTION_FAILED",
    "TRANSITION_ACTION_NOT_EXECUTABLE",
    "ActionContext",
    "ActionOutcome",
    "Incorporation",
    "PerformedMove",
    "PerformedMoves",
    "TransitionActionRefused",
    "actions_on",
    "check_executable",
    "mission_definition",
    "mission_lifecycle",
    "perform",
]

#: An action of the edge cannot be performed by this Core here; nothing ran.
TRANSITION_ACTION_NOT_EXECUTABLE = "TRANSITION_ACTION_NOT_EXECUTABLE"
#: The edge carries ``land``, and the move was not made by an incorporation; nothing ran.
LAND_REQUIRES_INCORPORATION = "LAND_REQUIRES_INCORPORATION"
#: An action ran and failed; the progression is refused, earlier outcomes are kept.
TRANSITION_ACTION_FAILED = "TRANSITION_ACTION_FAILED"

ActionResult = Literal["succeeded", "failed"]
#: What runs one ``run`` action: ``asset_runner.run_asset_action``'s signature.
ActionRunner = Callable[..., "AssetActionOutcome"]


@dataclass(frozen=True)
class Incorporation:
    """The incorporation an operation performed: what consolidation landed, where and how.

    It is the record a ``land`` action's outcome points to. One incorporation can execute
    the ``land`` of several Work Packages' edges; they all name this one
    ``consolidation_id``. The fields follow the Events 13 ``LandingFact``; ``landed_at`` is
    when the landing happened, the same however often it is told (``None``: when it is recorded).
    """

    consolidation_id: str
    content_revision: str
    target: str
    target_revision: str | None = None
    strategy: str | None = None
    landed_at: str | None = None


@dataclass(frozen=True)
class ActionOutcome:
    """What performing one action came to: its kind, operand, result and detail."""

    action: TransitionAction
    result: ActionResult
    detail: str

    def describe(self) -> str:
        return f"{self.action.kind} {self.action.operand!r} {self.result}: {self.detail}"


@dataclass(frozen=True)
class ActionContext:
    """What performing an edge's actions needs: the edge, the Mission's recorded copy, the facts an asset is given.

    ``incorporation`` is set only by the incorporation boundary (consolidation), for the
    landing it performed. ``definition`` is the Mission's recorded copy (``None`` when it
    records none; a ``run`` action is then not executable).
    """

    wp_id: str
    source: str
    target: str
    event: str | None
    lifecycle_id: str
    definition: MissionDefinition | None = None
    repo_root: Path | None = None
    mission_directory: Path | None = None
    workspace: Path | None = None
    incorporation: Incorporation | None = None
    timeout_seconds: int | None = None
    runner: ActionRunner | None = field(default=None, compare=False)

    @property
    def edge(self) -> str:
        return f"{self.source} -> {self.target}"

    def parameters(self) -> dict[str, str]:
        """The action/1 ``parameters``: Core's generic execution facts (the guard/1 set)."""
        facts = {
            "repository_root": self.repo_root,
            "mission_directory": self.mission_directory,
            "work_package_id": self.wp_id,
            "workspace": self.workspace,
        }
        return {key: str(value) for key, value in facts.items() if value is not None and str(value)}


class TransitionActionRefused(TransitionError):
    """A move whose edge's actions could not be performed, or one of which failed.

    ``code`` names why; ``outcomes`` are the actions that ran before the refusal, in order
    (empty when nothing ran). A landing that succeeded is among them: the caller keeps it.
    """

    def __init__(self, code: str, message: str, outcomes: Sequence[ActionOutcome] = ()) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.outcomes = tuple(outcomes)


def actions_on(lifecycle: RecordedLifecycle | None, source: str, target: str) -> tuple[TransitionAction, ...]:
    """The actions the recorded lifecycle's ``source -> target`` edge declares, in authored order."""
    if lifecycle is None:
        return ()
    edge = lifecycle.edges.get((source, target))
    return edge.actions if edge is not None else ()


def mission_lifecycle(feature_dir: Path) -> RecordedLifecycle | None:
    """The lifecycle a Mission's moves are decided by; ``None`` when its record cannot be read (a move refuses that by name)."""
    from specify_cli.status.emit import resolve_work_package_lifecycle  # noqa: PLC0415

    try:
        return resolve_work_package_lifecycle(feature_dir)
    except TransitionError:
        return None


def mission_definition(feature_dir: Path) -> MissionDefinition | None:
    """The Mission's recorded copy, for a ``run`` action's asset and grant; ``None`` when it records none or cannot be read."""
    from specify_cli.status.emit import _recorded_definition_or_none  # noqa: PLC0415

    return _recorded_definition_or_none(feature_dir)


def check_executable(actions: Sequence[TransitionAction], context: ActionContext) -> None:
    """Refuse the move unless every action of its edge can be performed here; runs nothing.

    Checked for every action before any runs, so a refusal leaves the world untouched.
    """
    for index, action in enumerate(actions):
        problem = _not_executable(action, context)
        if problem is not None:
            code, why = problem
            named = f"its action {index + 1} of {len(actions)}, {action.kind} {action.operand!r}"
            raise TransitionActionRefused(code, f"{context.wp_id} cannot take {context.edge}: {named}, {why}. The move was not made and none of its actions ran.")
    if any(action.lands for action in actions[1:]):
        raise TransitionActionRefused(
            TRANSITION_ACTION_NOT_EXECUTABLE,
            f"{context.wp_id} cannot take {context.edge}: it lists another action before its land, and consolidation takes the edge only once the content "
            "has landed, so that action could not run first. List land first. "
            "The move was not made and none of its actions ran.",
        )


def _not_executable(action: TransitionAction, context: ActionContext) -> tuple[str, str] | None:
    if action.kind == "emit":
        if action.event is None:
            return (
                TRANSITION_ACTION_NOT_EXECUTABLE,
                "names its event as one joined identifier, which does not say where the namespace ends; the definition must write it as {namespace, type}",
            )
        return None
    if action.kind == "executor_action":
        if not action.lands:
            return TRANSITION_ACTION_NOT_EXECUTABLE, "is not an executor action this Core performs"
        if action.config:
            return TRANSITION_ACTION_NOT_EXECUTABLE, f"declares the config {dict(action.config)!r}, which this Core's landing does not honour"
        if context.incorporation is None:
            return (
                LAND_REQUIRES_INCORPORATION,
                "lands the Work Package's contribution, which only consolidation performs; run `spec-kitty consolidate` to land it",
            )
        return None
    prepared = _run_inputs(action, context)
    return (TRANSITION_ACTION_NOT_EXECUTABLE, prepared) if isinstance(prepared, str) else None


def perform(
    actions: Sequence[TransitionAction], context: ActionContext, attempt: MoveAttempt, *, earlier: Sequence[ActionOutcome] = ()
) -> tuple[ActionOutcome, ...]:
    """Perform *actions* in authored order, after :func:`check_executable`; their outcomes when all succeeded.

    Raises :class:`TransitionActionRefused` (``TRANSITION_ACTION_FAILED``) at the first
    failure, carrying the outcomes so far, the failed one last; no later action runs.
    An emission or a landing is recorded through *attempt* as it is performed, and one the
    ledger does not take has failed.
    *earlier* are outcomes of the same operation's earlier moves (a batch): a refusal
    carries them too, ahead of this edge's.
    """
    check_executable(actions, context)
    outcomes: list[ActionOutcome] = []
    for index, action in enumerate(actions):
        outcome = _perform_one(action, index, context, attempt)
        outcomes.append(outcome)
        if outcome.result == "failed":
            done = [ran.describe() for ran in (*earlier, *outcomes[:-1])]
            kept = f" Already performed, and not undone: {'; '.join(done)}." if done else ""
            raise TransitionActionRefused(
                TRANSITION_ACTION_FAILED,
                f"{context.wp_id} did not take {context.edge}: {outcome.describe()}.{kept} The progression was not recorded.",
                (*earlier, *outcomes),
            )
    return tuple(outcomes)


def _perform_one(action: TransitionAction, index: int, context: ActionContext, attempt: MoveAttempt) -> ActionOutcome:
    if action.kind != "run":
        from specify_cli.status.write_client import StatusWriteRefused  # noqa: PLC0415

        try:
            return _perform_recorded(action, index, context, attempt)
        except StatusWriteRefused as exc:
            return ActionOutcome(action, "failed", f"the ledger did not take its record ({exc})")
    prepared = _run_inputs(action, context)
    if isinstance(prepared, str):  # cannot happen after check_executable; kept truthful
        return ActionOutcome(action, "failed", prepared)
    executable, request, grant = prepared
    runner = context.runner
    if runner is None:
        from specify_cli.status.guards.asset_runner import run_asset_action  # noqa: PLC0415

        runner = run_asset_action
    from specify_cli.status.guards.run_warning import warn_pack_code_runs  # noqa: PLC0415

    warn_pack_code_runs("run action", request.asset.id, executable, grant)
    result = runner(executable, request, timeout_seconds=context.timeout_seconds)
    if result.kind == "done":
        return ActionOutcome(action, "succeeded", "the asset exited 0")
    return ActionOutcome(action, "failed", result.cause or "the asset failed")


def _perform_recorded(action: TransitionAction, index: int, context: ActionContext, attempt: MoveAttempt) -> ActionOutcome:
    """Perform an ``emit`` or a ``land``, each of which is on the ledger once performed."""
    if action.event is not None:
        event_id = attempt.record_emission(action.event, index)
        return ActionOutcome(action, "succeeded", f"emitted as {event_id}")
    incorporation = context.incorporation
    if incorporation is None:  # check_executable refused it; kept truthful
        return ActionOutcome(action, "failed", "no incorporation was performed")
    attempt.record_landing(incorporation)
    return ActionOutcome(
        action, "succeeded", f"landed by consolidation {incorporation.consolidation_id} on {incorporation.target} at {incorporation.content_revision}"
    )


def _run_inputs(action: TransitionAction, context: ActionContext) -> tuple[AssetExecutable, ActionRequest, ExecutionGrant] | str:
    """The executable, the action/1 request and the grant of a ``run`` action, or why it cannot run here."""
    from runtime.next.mission_definition import ASSETS_DIRNAME, MissionDefinitionError, asset_executable, asset_reference  # noqa: PLC0415
    from specify_cli.core.execution_grants import recorded_grant  # noqa: PLC0415 -- core imports the status package
    from specify_cli.status.guards.asset_runner import ActionRequest, AssetExecutable, PackRef  # noqa: PLC0415

    definition = context.definition
    grant = recorded_grant(definition) if definition is not None else None
    if definition is None or definition.root is None or grant is None:
        return "runs a code asset, and the project has not granted this Mission's pack execution"
    if "::" in action.operand:
        # Supply records only the assets the Mission's own copy carries, under a bare reference;
        # a pack-qualified one is never fingerprinted with the copy, so it is not run.
        return "names its asset by a pack-qualified reference, and this Core runs only assets the Mission's recorded copy carries (asset:<id>)"
    asset_id = asset_reference(action.operand)
    if asset_id is None:
        return "names no asset"
    assets_dir = definition.root / ASSETS_DIRNAME
    try:
        spec = asset_executable(assets_dir, asset_id, f"run action {action.operand!r}")
    except MissionDefinitionError as exc:
        return f"cannot be run from the Mission's recorded copy ([{exc.error_code}] {exc})"
    try:
        request = ActionRequest(
            asset=PackRef(grant.pack, asset_id),
            mission_type=PackRef(grant.pack, definition.id),
            lifecycle=PackRef(grant.pack, context.lifecycle_id),
            from_state=context.source,
            to_state=context.target,
            event=context.event or "transition",
            config=dict(action.config) if action.config else None,
            parameters=context.parameters(),
        )
    except ValueError as exc:
        return f"cannot be given its action/1 input ({exc})"
    executable = AssetExecutable(runtime=spec.runtime, min_version=spec.min_version, entry=spec.entry, assets_dir=assets_dir, args=spec.args)
    return executable, request, grant


@dataclass
class PerformedMove:
    """One attempted move whose edge declares actions, and what those that ran came to."""

    attempt: MoveAttempt
    outcomes: tuple[ActionOutcome, ...] = ()


@dataclass
class PerformedMoves:
    """The moves of one operation whose edges' actions ran, until their progressions are on the ledger."""

    moves: list[PerformedMove] = field(default_factory=list)

    def refused(self, reason: str) -> str | None:
        """Record each attempt as refused; why, when the ledger did not take it (the refusal itself stands)."""
        from specify_cli.status.write_client import StatusWriteRefused  # noqa: PLC0415

        try:
            for move in self.moves:
                move.attempt.record_refused(reason)
        except StatusWriteRefused as exc:
            return f"The refusal could not be recorded on the ledger: {exc}"
        return None

    def taken(self, recorded: Sequence[Any]) -> None:
        """Record each attempt as taken, by the transition rows in *recorded* (their minted ids, in the moves' order).

        The progression is already on the ledger, so an outcome the ledger then does not take
        does not undo or fail the move: it is reported by name.
        """
        from specify_cli.status.write_client import StatusWriteRefused  # noqa: PLC0415

        for move, event in zip(self.moves, recorded, strict=True):
            try:
                move.attempt.record_taken(str(event.event_id))
            except StatusWriteRefused as exc:
                logger.warning("%s took %s -> %s, but the outcome of its actions could not be recorded: %s", event.wp_id, event.from_lane, event.to_lane, exc)

    @contextlib.contextmanager
    def until_recorded(self) -> Iterator[None]:
        """Name, on an error raised while the progressions are recorded, the actions that already ran.

        No refusal is recorded here: after such an error the ledger may or may not hold the
        progression, and Core does not state which.
        """
        try:
            yield
        except BaseException as exc:
            ran = [outcome.describe() for move in self.moves for outcome in move.outcomes]
            if ran:
                _append_to_error(exc, f"Performed before the progression could be recorded, and not undone: {'; '.join(ran)}.")
            raise


def _append_to_error(exc: BaseException, text: str) -> None:
    """Add *text* to the message of *exc*, so whatever prints the error shows it."""
    if exc.args and isinstance(exc.args[0], str):
        exc.args = (f"{exc.args[0]} [{text}]", *exc.args[1:])
    elif isinstance(exc, OSError) and exc.strerror:
        exc.strerror = f"{exc.strerror} [{text}]"
    else:
        exc.add_note(text)
