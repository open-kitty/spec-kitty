"""What each state of a Mission's recorded lifecycle means for a work package's work windows (FR-024).

A work window says which commits on a shared branch are whose. Which states open one, which are review and
which mean nothing was done yet follows from what the definition declares, never from a state's name:

* **implementation**: a working state that belongs to the step that claims work packages, or to no step;
* **opening**: an implementation state the claiming step itself moves a work package into. Entering one is
  the grant to do the work;
* **writing**: where an opening move leaves a work package once its branch is made. A lifecycle that
  separates the claim from the start of the work enters a first opening state straight from the initial
  one, and that one is not writing yet;
* **submitted**: where the claiming step's moves hand the work over;
* **review**: a working state that belongs to another step;
* **settled**: accepted work, and work that landed.

A working state is any that is not initial, terminal, settled or excluded. A definition whose steps declare
no claim says nothing about who works when, so every working state then opens a window: the strict reading.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from specify_cli.status.standing import accepted_states

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout
    from runtime.next.lifecycle_definition import MissionWork

__all__ = ["WorkStates", "recorded_work_states", "work_states"]


@dataclass(frozen=True)
class WorkStates:
    """The states of one lifecycle by what they mean for a work window (see the module docstring).

    ``discontinued`` names the work packages an operator discontinued, each with the head of its branch
    then (``None`` when none was read): no move closes their window, so that act does.
    """

    initial: str
    opening: frozenset[str]
    implementation: frozenset[str]
    submitted: frozenset[str]
    review: frozenset[str]
    settled: frozenset[str]
    states: frozenset[str]
    writing: frozenset[str] = frozenset()
    discontinued: Mapping[str, str | None] = field(default_factory=dict)

    @property
    def allocated(self) -> frozenset[str]:
        """The unfinished states a work package stands in only after its lane branch was made."""
        return (self.implementation - (self.opening - self.writing)) | self.review

    @property
    def unstarted(self) -> frozenset[str]:
        """The states a work package can stand in without its work ever having started.

        No lane branch is made for a work package that only ever stood in these.
        """
        return self.states - self.opening - self.review - self.settled

    def with_discontinued(self, discontinued: Mapping[str, str | None]) -> WorkStates:
        return replace(self, discontinued=dict(discontinued))


def work_states(work: MissionWork) -> WorkStates:
    """The :class:`WorkStates` of a Mission with work packages."""
    lifecycle = work.lifecycle
    if lifecycle is None:
        raise ValueError("a Mission without work packages has no work states")
    settled = accepted_states(lifecycle) | {target for _source, target in lifecycle.land_edges()}
    names = frozenset(state.id for state in lifecycle.states)
    working = names - {lifecycle.initial} - settled - lifecycle.terminal_states - lifecycle.excluded_states
    claiming = [step for step in work.steps if step.moves_work_packages and work.claims(step)]
    if not claiming:
        return WorkStates(lifecycle.initial, working, working, settled, frozenset(), settled, names, working)
    owners = {state: next((step for step in work.steps if step.moves_from(state)), None) for state in working}
    implementation = frozenset(state for state, owner in owners.items() if owner is None or owner in claiming)
    entered = frozenset(target for step in claiming for _source, target in step.moves)
    opening = entered & implementation
    claimed = frozenset(target for source, target in lifecycle.edges if source == lifecycle.initial) & opening
    return WorkStates(
        initial=lifecycle.initial,
        opening=opening,
        implementation=implementation,
        submitted=entered - implementation - {lifecycle.initial},
        review=working - implementation,
        settled=settled,
        states=names,
        writing=opening - claimed or opening,
    )


def recorded_work_states(feature_dir: Path, *, owned: OwnedCheckout | None = None) -> WorkStates:
    """The :class:`WorkStates` of the lifecycle the Mission recorded.

    Raises :class:`~specify_cli.status.TransitionError` when the record cannot be read or the Mission has no
    work packages, as :func:`~specify_cli.status.resolve_work_package_lifecycle` does.
    """
    from runtime.next.decision import mission_work_at  # noqa: PLC0415 -- the runtime package loads this one
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, MissionDefinitionError  # noqa: PLC0415
    from specify_cli.status._mission_home import mission_home  # noqa: PLC0415
    from specify_cli.status.emit import TransitionError, _primary_planning_dir  # noqa: PLC0415

    home = _primary_planning_dir(feature_dir, owned=owned) if owned is not None else mission_home(feature_dir, FROZEN_DEFINITION_DIRNAME)
    try:
        return work_states(mission_work_at(home))
    except (MissionDefinitionError, ValueError) as exc:
        raise TransitionError(f"The Mission's recorded definition cannot be read ({exc})") from exc
