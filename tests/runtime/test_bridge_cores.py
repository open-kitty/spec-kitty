"""``runtime_bridge_cores.evaluate_guards``: a step's guards are its declared outputs and its ``completes_when``.

In memory, no I/O. Neither the step's id nor the Mission Type's adds a check (the Architect's
ruling of 22 December 2026). What a planning step's files have to contain is
``finalize-tasks``'s to judge (``test_mission_finalize_phases.py``,
``test_feature_finalize_bootstrap.py``, ``tests/runtime/test_finalize_requirement_verdicts.py``).
"""

from __future__ import annotations

import pytest

from runtime.next import runtime_bridge_cores as cores
from runtime.next.runtime_bridge_io import ArtifactPresenceSnapshot

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def _snapshot(
    *,
    step_id: str,
    present: frozenset[str] = frozenset(),
    declared: frozenset[str] | None = frozenset(),
    ready: bool | None = None,
    completes_when: tuple[str, ...] | None = None,
) -> ArtifactPresenceSnapshot:
    return ArtifactPresenceSnapshot(
        present_artifacts=present,
        mission_family="acme-custom",
        step_id=step_id,
        blocking_artifact_names=declared,
        wp_advance_ready=ready,
        wp_driven=completes_when is not None,
        wp_completes_when=completes_when,
    )


def test_the_completion_guard_names_the_step_and_the_states_it_declares() -> None:
    """Plan D4: a step's ``completes_when`` holds the run until every work package meets it."""
    states = ("hung", "lit")

    assert cores.evaluate_guards(_snapshot(step_id="hang-pieces", ready=True, completes_when=states)) == []
    assert cores.evaluate_guards(_snapshot(step_id="hang-pieces", ready=False, completes_when=states)) == [
        "Not every work package stands in a state that completes step 'hang-pieces' (hung, lit)"
    ]


def test_a_step_that_declares_no_completion_state_is_not_held_by_the_board() -> None:
    assert cores.evaluate_guards(_snapshot(step_id="review", ready=False)) == []


@pytest.mark.parametrize("step_id", ["specify", "tasks", "tasks-finalize", "gathering", "accept", "whatever"])
@pytest.mark.parametrize("output", ["deliverable.md", "docs/**/*.md"])
def test_a_step_waits_for_the_blocking_outputs_its_definition_declares(step_id: str, output: str) -> None:
    """A step that declares nothing requires nothing (#8454 A1); one that declares an output is held until it exists."""
    declared = frozenset({output})

    assert cores.evaluate_guards(_snapshot(step_id=step_id)) == []
    assert cores.evaluate_guards(_snapshot(step_id=step_id, declared=declared)) == [f"Required artifact missing: {output}"]
    assert cores.evaluate_guards(_snapshot(step_id=step_id, present=declared, declared=declared)) == []


def test_only_the_outputs_still_missing_are_reported() -> None:
    snapshot = _snapshot(step_id="whatever", present=frozenset({"already-here.md"}), declared=frozenset({"already-here.md", "still-missing.md"}))

    assert cores.evaluate_guards(snapshot) == ["Required artifact missing: still-missing.md"]


def test_a_mission_without_a_recorded_definition_declares_nothing() -> None:
    assert cores.evaluate_guards(_snapshot(step_id="specify", declared=None)) == []
