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
5. The progression is recorded only when every action succeeded. The outcomes are recorded
   on the transition row (``policy_metadata["transition_actions"]``, :func:`with_outcomes`).

The three kinds:

* ``executor_action: land`` is performed by the incorporation boundary, which is
  consolidation (Operator ruling, 28 Dec 2026, "Accept as an interim implementation"). A
  caller that incorporated content hands the :class:`Incorporation` it performed, and the
  ``land`` of each edge it takes records that one incorporation. Several land actions
  executed through one incorporation are one landing, not several. Anywhere else,
  ``land`` is not executable here: the move is refused and consolidation is named.
  An edge that declares ``land`` beside another action is refused too: consolidation takes
  the edge before its landing is final (interim, Operator ruling 28 Dec 2026), so the other
  action would run on content that may be rolled back, and could not be undone with it.
* ``run: {asset, config?}`` runs a code asset the Mission's recorded copy carries, to
  action/1 (``asset_runner.run_asset_action``), under the copy's execution grant, as an
  asset guard runs. Exit 0 is done; anything else failed.
* ``emit: <event>`` is refused by name: no Events capability can carry an authored event
  today (Events 13.0.0-rc.1). Core never treats it as optional (Operator ruling, 28 Dec
  2026, "Refuse execution, not definition supply").

Which edge carries ``land`` is read from the recorded lifecycle, never from a state name.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from specify_cli.status.emit import TransitionError
from specify_cli.status.mission_write import append_refusal_to_error

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import RecordedLifecycle
    from runtime.next.mission_definition import MissionDefinition
    from runtime.next.transition_actions import TransitionAction
    from specify_cli.status.guards.asset_runner import ActionRequest, AssetActionOutcome, AssetExecutable

__all__ = [
    "ACTIONS_RECORD_KEY",
    "LAND_REQUIRES_INCORPORATION",
    "TRANSITION_ACTION_FAILED",
    "TRANSITION_ACTION_NOT_EXECUTABLE",
    "ActionContext",
    "ActionOutcome",
    "Incorporation",
    "TransitionActionRefused",
    "actions_on",
    "check_executable",
    "mission_definition",
    "mission_lifecycle",
    "note_unrecorded",
    "perform",
    "with_outcomes",
]

#: Where a taken progression records its actions' outcomes (``policy_metadata``).
ACTIONS_RECORD_KEY = "transition_actions"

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
    ``consolidation_id``. The fields follow the Events 13 ``LandingFact``.
    """

    consolidation_id: str
    content_revision: str
    target: str
    target_revision: str | None = None
    strategy: str | None = None

    def to_record(self) -> dict[str, str]:
        record = {"consolidation_id": self.consolidation_id, "content_revision": self.content_revision, "target": self.target}
        if self.target_revision:
            record["target_revision"] = self.target_revision
        if self.strategy:
            record["strategy"] = self.strategy
        return record


@dataclass(frozen=True)
class ActionOutcome:
    """What performing one action came to, as recorded: its kind, operand, result and detail."""

    action: TransitionAction
    result: ActionResult
    detail: str
    incorporation: Incorporation | None = None

    def to_record(self) -> dict[str, Any]:
        record: dict[str, Any] = {"kind": self.action.kind, "operand": self.action.operand, "result": self.result, "detail": self.detail}
        if self.incorporation is not None:
            record["incorporation"] = self.incorporation.to_record()
        return record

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
        self.outcomes = tuple(outcomes)


def actions_on(lifecycle: RecordedLifecycle | None, source: str, target: str) -> tuple[TransitionAction, ...]:
    """The actions the recorded lifecycle's ``source -> target`` edge declares, in authored order."""
    if lifecycle is None:
        return ()
    edge = lifecycle.edges.get((source, target))
    return edge.actions if edge is not None else ()


def mission_lifecycle(feature_dir: Path) -> RecordedLifecycle | None:
    """The lifecycle a Mission's moves are decided by; ``None`` when its record cannot be read (a move refuses that by name)."""
    from specify_cli.status.emit import _resolve_work_package_lifecycle  # noqa: PLC0415

    try:
        return _resolve_work_package_lifecycle(feature_dir)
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
    if len(actions) > 1 and any(action.lands for action in actions):
        raise TransitionActionRefused(
            TRANSITION_ACTION_NOT_EXECUTABLE,
            f"{context.wp_id} cannot take {context.edge}: it declares land beside another action, and this Core performs land only as an edge's one action, "
            "because consolidation takes the edge before the landing is final and could not undo the other action. "
            "The move was not made and none of its actions ran.",
        )


def _not_executable(action: TransitionAction, context: ActionContext) -> tuple[str, str] | None:
    if action.kind == "emit":
        return (
            TRANSITION_ACTION_NOT_EXECUTABLE,
            f"emits the event {action.operand!r}, and no Events capability this Core uses can carry an authored event",
        )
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


def perform(actions: Sequence[TransitionAction], context: ActionContext, *, earlier: Sequence[ActionOutcome] = ()) -> tuple[ActionOutcome, ...]:
    """Perform *actions* in authored order, after :func:`check_executable`; their outcomes when all succeeded.

    Raises :class:`TransitionActionRefused` (``TRANSITION_ACTION_FAILED``) at the first
    failure, carrying the outcomes so far, the failed one last; no later action runs.
    *earlier* are outcomes of the same operation's earlier moves (a batch): a refusal
    carries them too, ahead of this edge's.
    """
    check_executable(actions, context)
    outcomes: list[ActionOutcome] = []
    for action in actions:
        outcome = _perform_one(action, context)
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


def _perform_one(action: TransitionAction, context: ActionContext) -> ActionOutcome:
    if action.kind == "executor_action":
        incorporation = context.incorporation
        if incorporation is None:  # check_executable refused it; kept truthful
            return ActionOutcome(action, "failed", "no incorporation was performed")
        return ActionOutcome(
            action,
            "succeeded",
            f"landed by consolidation {incorporation.consolidation_id} on {incorporation.target} at {incorporation.content_revision}",
            incorporation=incorporation,
        )
    prepared = _run_inputs(action, context)
    if isinstance(prepared, str):  # cannot happen after check_executable; kept truthful
        return ActionOutcome(action, "failed", prepared)
    executable, request = prepared
    runner = context.runner
    if runner is None:
        from specify_cli.status.guards.asset_runner import run_asset_action  # noqa: PLC0415

        runner = run_asset_action
    result = runner(executable, request, timeout_seconds=context.timeout_seconds)
    if result.kind == "done":
        return ActionOutcome(action, "succeeded", "the asset exited 0")
    return ActionOutcome(action, "failed", result.cause or "the asset failed")


def _run_inputs(action: TransitionAction, context: ActionContext) -> tuple[AssetExecutable, ActionRequest] | str:
    """The executable and action/1 request of a ``run`` action, or why it cannot run here."""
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
    return executable, request


def note_unrecorded(error: BaseException, events: Sequence[Any]) -> None:
    """Append to *error*, raised while recording moves whose actions already ran, what those actions did.

    *events* are the moves' built rows; the outcomes are read from their
    :data:`ACTIONS_RECORD_KEY` record. The actions are not undone, so the error says so.
    """
    ran = [
        f"{record.get('kind')} {record.get('operand')!r} {record.get('result')}: {record.get('detail')}"
        for event in events
        for record in ((getattr(event, "policy_metadata", None) or {}).get(ACTIONS_RECORD_KEY) or ())
        if isinstance(record, Mapping)
    ]
    if ran:
        append_refusal_to_error(error, f"Performed before the progression could be recorded, and not undone: {'; '.join(ran)}.")


def with_outcomes(policy_metadata: Mapping[str, Any] | None, outcomes: Sequence[ActionOutcome]) -> dict[str, Any] | None:
    """*policy_metadata* with the outcomes recorded under :data:`ACTIONS_RECORD_KEY`; unchanged when there are none."""
    if not outcomes:
        return dict(policy_metadata) if policy_metadata is not None else None
    merged = dict(policy_metadata or {})
    merged[ACTIONS_RECORD_KEY] = [outcome.to_record() for outcome in outcomes]
    return merged
