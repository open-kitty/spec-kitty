"""Accept artifact-producing workflows through their existing frozen runtime.

The ordinary WP acceptance path is unchanged. This branch is only selected
when the recorded definition gives the Mission no Work Packages and it has no WP task files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from runtime.next.mission_definition import MissionDefinitionError, frozen_definition
from runtime.next.runtime_bridge import read_runtime_acceptance_facts
from runtime.next.runtime_bridge_cores import MISSING_ARTIFACT_MESSAGE, evaluate_guards
from runtime.next.runtime_bridge_io import gather_artifact_presence, presence_seam
from specify_cli.mission_metadata import resolve_mission_identity

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout


def is_artifact_only_acceptance(feature_dir: Path) -> bool:
    """Return whether the Mission in ``feature_dir`` may be accepted without work packages.

    It may when its recorded definition declares no work-package steps (FR-014,
    Operator ruling 20 December 2026, "Move both to declared steps"); it was the
    ``plan`` Mission Type id before. A Mission with no readable recorded definition
    keeps the WP path, which refuses it with the definition's own code.
    """
    try:
        definition = frozen_definition(feature_dir)
    except MissionDefinitionError:
        return False
    return definition is not None and not definition.code_producing()


@dataclass(frozen=True)
class NonWpRuntimeFacts:
    """The part of an acceptance summary that a non-WP runtime supplies.

    ``collect_feature_summary`` composes these with the checks it shares with
    the WP path (clarification, clean tree, path conventions, fix order).
    """

    activity_issues: list[str]
    #: Artifact names (relative to the planning dir) the runtime declares blocking.
    required_artifacts: list[str]
    missing_artifacts: list[str]


def collect_non_wp_runtime_facts(
    *,
    repo_root: Path,
    feature_dir: Path,
    status_feature_dir: Path,
    wp_tasks_dir: Path,
    owned: OwnedCheckout | None,
) -> NonWpRuntimeFacts | None:
    """Return runtime facts for an artifact-only mission, or ``None`` for the WP path."""
    from . import AcceptanceError

    identity = resolve_mission_identity(feature_dir)
    if not identity.mission_type or not is_artifact_only_acceptance(feature_dir):
        return None
    runtime_root = owned.owned_root if owned is not None else repo_root
    try:
        facts = read_runtime_acceptance_facts(runtime_root, feature_dir.name)
    except (OSError, ValueError, RuntimeError) as exc:
        code = getattr(exc, "error_code", None)
        detail = f" ({code}: {exc})" if code else ""
        raise AcceptanceError(f"Cannot read canonical mission runtime for acceptance{detail}; no state was changed") from exc
    if facts is None:
        return None
    wp_homes = {feature_dir, status_feature_dir, wp_tasks_dir}
    if any(next((home / "tasks").glob("WP*.md"), None) is not None for home in wp_homes):
        return None
    if facts.mission_family != identity.mission_type:
        raise AcceptanceError("Mission type does not match its recorded runtime; acceptance refused")

    # Fulfilment is the run reaching its definition's end through the transitions the
    # definition declares, never a step of a particular name (#8454 A2): a type that
    # ends on an authorised decision (Open Packs' research: authorize-publication ->
    # end on approve) is fulfilled when that decision is taken. Steps a declared branch
    # skipped are not owed.
    activity: list[str] = []
    if not facts.reached_end or facts.issued_step_id or facts.blocked_reason:
        pending = facts.issued_step_id or facts.blocked_reason or "the definition's end is not reached"
        activity.append(f"The Mission has not reached its definition's end ({pending}); acceptance refused")
    required: set[str] = set()
    missing: set[str] = set()
    missing_prefix = MISSING_ARTIFACT_MESSAGE.format(name="")
    # The presence check gets the Mission's placement seam (#7310 WP05, FR-010), so
    # classified artifacts resolve to their canonical home from the status directory.
    seam = presence_seam(repo_root, feature_dir.name, owned=owned)
    # The blocking outputs owed are those of the steps the run completed.
    for step_id in [step for step in facts.step_ids if step in set(facts.completed_step_ids)]:
        snapshot = gather_artifact_presence(status_feature_dir, mission_family=facts.mission_family, step_id=step_id, seam=seam)
        # The blocking artifacts are the ones the recorded definition declares (FR-003).
        required.update(snapshot.blocking_artifact_names or ())
        for failure in evaluate_guards(snapshot):
            if failure.startswith(missing_prefix):
                missing.add(failure[len(missing_prefix) :])
            else:
                activity.append(f"{step_id}: {failure}")
    if not required:
        activity.append("Non-WP runtime has no declared blocking artifacts; acceptance refused")
    return NonWpRuntimeFacts(activity_issues=activity, required_artifacts=sorted(required), missing_artifacts=sorted(missing))
