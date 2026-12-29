"""``builtin:review-independent`` and the owned-file leg of ``implementation-ready`` (packs contract 0.1.0-rc.8, FR-025).

The independence guard judges the Work Package's recorded transitions under the separation
rule its config states; the cases below use Open Packs v0.6.0's foundation config (the
Operator's rule, Decision Moment 01MASHG67RP3Y482Z5EJ4J2HHD: the roles differ, and the
profile or the tool differs). ``implementation-ready`` fails when the owned-file evidence
found no change, and cannot be evaluated when the evidence could not be read.
"""

from __future__ import annotations

from typing import Any

import pytest

from runtime.next.lifecycle_definition import GuardDefinition, GuardEntry
from specify_cli.status.guards import GuardInputs, GuardOutcome, GuardResult, TransitionEdge, evaluate
from specify_cli.status.actor import build_system_actor, compose_status_actor
from specify_cli.status.guards.context import ActorDimensions, OwnedChangeEvidence, RecordedAct

pytestmark = [pytest.mark.unit, pytest.mark.fast]

#: Open Packs v0.6.0, foundation ``work-package`` lifecycle, the ``in_review -> approved`` entry's config.
FOUNDATION_CONFIG: dict[str, Any] = {
    "separation": [["role"], ["profile", "tool"]],
    "reviewer_events": ["start_review", "approve"],
    "implementer_events": ["claim", "start", "next"],
    "since_events": ["reset"],
}
APPROVE = TransitionEdge("in_review", "approved", "approve")

PEDRO = ActorDimensions(role="implementer", profile="python-pedro", tool="claude")
RENATA = ActorDimensions(role="reviewer", profile="reviewer-renata", tool="claude")
PEDRO_REVIEWING = ActorDimensions(role="reviewer", profile="python-pedro", tool="claude")
HUMAN = ActorDimensions(role="reviewer", profile="human", tool="user")


def _independence(history: tuple[RecordedAct, ...] | None, approver: ActorDimensions, config: dict[str, Any] | None = None) -> GuardOutcome:
    definition = GuardDefinition(id="review-independent", implemented_by="builtin:review-independent")
    inputs = GuardInputs(edge=APPROVE, history=history, actor_dimensions=approver)
    return evaluate(GuardEntry(ref="review-independent", config=config or FOUNDATION_CONFIG), definition, inputs)


def _implemented_by(implementer: ActorDimensions, reviewer: ActorDimensions) -> tuple[RecordedAct, ...]:
    return (
        RecordedAct(event=None, actor=ActorDimensions(role="system", tool="finalize-tasks")),
        RecordedAct(event="claim", actor=implementer),
        RecordedAct(event="start", actor=implementer),
        RecordedAct(event="next", actor=implementer),
        RecordedAct(event="start_review", actor=reviewer),
    )


def test_another_profile_reviewing_is_separated() -> None:
    assert _independence(_implemented_by(PEDRO, RENATA), RENATA).result is GuardResult.PASS


def test_a_person_reviewing_an_agents_work_is_separated() -> None:
    """DM 01MAVAQ05FVZTF92BXMWVY8KN1: a person with no agent profile records ``human``, so the profile differs."""
    assert _independence(_implemented_by(PEDRO, HUMAN), HUMAN).result is GuardResult.PASS


def test_the_implementer_approving_its_own_work_fails_although_its_role_differs() -> None:
    """A role difference alone never separates (the Operator's rule): same profile and tool fails."""
    outcome = _independence(_implemented_by(PEDRO, PEDRO_REVIEWING), PEDRO_REVIEWING)

    assert outcome.result is GuardResult.FAIL
    assert "profile 'python-pedro'" in outcome.describe()


def test_a_dimension_recorded_on_one_side_only_never_separates() -> None:
    """A profile the implementer never recorded proves nothing: same tool, profile unknown on one side, fails."""
    unprofiled = ActorDimensions(role="implementer", tool="claude")

    assert _independence(_implemented_by(unprofiled, RENATA), RENATA).result is GuardResult.FAIL


def test_a_hand_off_between_implementers_counts_every_implementer() -> None:
    """A claims, B implements, B approves: B is an implementer of the window, so it is not separated."""
    other = ActorDimensions(role="implementer", profile="java-jenny", tool="claude")
    history = (
        RecordedAct(event="claim", actor=PEDRO),
        RecordedAct(event="start", actor=PEDRO),
        RecordedAct(event="next", actor=other),
        RecordedAct(event="start_review", actor=RENATA),
    )
    approver = ActorDimensions(role="reviewer", profile="java-jenny", tool="claude")

    assert _independence(history, approver).result is GuardResult.FAIL


def test_the_window_restarts_after_the_last_reset() -> None:
    """An implementer before a reset is out of the window; only the cycle since it is judged."""
    history = (
        RecordedAct(event="claim", actor=RENATA),
        RecordedAct(event="reset", actor=ActorDimensions(role="implementer", profile="operator", tool="operator")),
        RecordedAct(event="claim", actor=PEDRO),
        RecordedAct(event="next", actor=PEDRO),
        RecordedAct(event="start_review", actor=RENATA),
    )

    assert _independence(history, RENATA).result is GuardResult.PASS
    without_reset = {key: value for key, value in FOUNDATION_CONFIG.items() if key != "since_events"}
    assert _independence(history, RENATA, without_reset).result is GuardResult.FAIL


def test_the_move_being_decided_counts_as_a_reviewer_act() -> None:
    """With no review claim recorded, the approving actor is still a reviewer of the window."""
    history = (RecordedAct(event="claim", actor=PEDRO), RecordedAct(event="next", actor=PEDRO))

    assert _independence(history, PEDRO_REVIEWING).result is GuardResult.FAIL
    assert _independence(history, RENATA).result is GuardResult.PASS


@pytest.mark.parametrize(
    "history",
    [
        pytest.param(None, id="history-not-read"),
        pytest.param((RecordedAct(event="start_review", actor=RENATA),), id="no-implementer"),
    ],
)
def test_it_cannot_be_evaluated_without_a_history_or_an_implementer(history: tuple[RecordedAct, ...] | None) -> None:
    outcome = _independence(history, RENATA)

    assert outcome.result is GuardResult.INDETERMINATE
    assert not outcome.counts_as_pass


@pytest.mark.parametrize(
    ("actor", "expected"),
    [
        ({"tool": "claude", "role": "reviewer", "profile": "reviewer-renata", "model": "opus"}, ActorDimensions("reviewer", "reviewer-renata", "claude")),
        ({"tool": "claude", "role": "reviewer", "profile": "planned", "profile_source": "wp_frontmatter"}, ActorDimensions("reviewer", None, "claude")),
        ("claude:opus:python-pedro:implementer", ActorDimensions("implementer", "python-pedro", "claude")),
        ("claude", ActorDimensions(None, None, "claude")),
        ({"tool": " ", "role": "", "profile": None}, ActorDimensions()),
        (None, ActorDimensions()),
    ],
)
def test_actor_dimensions_are_read_as_recorded(actor: object, expected: ActorDimensions) -> None:
    """Nothing is inferred: a frontmatter-planned profile and an empty value are not recorded."""
    assert ActorDimensions.of(actor) == expected


# ---------------------------------------------------------------------------
# Placeholder profiles (Operator ruling, 28 Dec 2026): every actor records a profile, and
# ``system`` / ``unknown`` record that nobody described it, so they never separate two actors.
# The actors below are built by the real writers and read back as the guard reads them.
# ---------------------------------------------------------------------------


def _recorded(actor: dict[str, str | None]) -> ActorDimensions:
    return ActorDimensions.of(actor)


@pytest.mark.parametrize(
    "placeholder_reviewer",
    [
        pytest.param(compose_status_actor(role="reviewer", tool="claude", binding=None), id="unknown"),
        pytest.param({**build_system_actor("claude"), "role": "reviewer"}, id="system"),
    ],
)
@pytest.mark.parametrize(
    "implementer",
    [
        pytest.param(compose_status_actor(role="implementer", tool="claude", binding=None, agent_profile="python-pedro"), id="profiled"),
        pytest.param(compose_status_actor(role="implementer", tool="claude", binding=None), id="unknown"),
        pytest.param({**build_system_actor("claude"), "role": "implementer"}, id="system"),
    ],
)
def test_a_placeholder_profile_never_separates_a_reviewer(placeholder_reviewer: dict[str, str | None], implementer: dict[str, str | None]) -> None:
    """A reviewer recording ``unknown`` or ``system`` is never separated from an implementer of its tool, whatever that one recorded."""
    reviewer = _recorded(placeholder_reviewer)
    assert reviewer.profile is None

    outcome = _independence(_implemented_by(_recorded(implementer), reviewer), reviewer)

    assert outcome.result is GuardResult.FAIL


@pytest.mark.parametrize(
    "implementer",
    [
        pytest.param(compose_status_actor(role="implementer", tool="claude", binding=None), id="unknown"),
        pytest.param({**build_system_actor("claude"), "role": "implementer"}, id="system"),
    ],
)
def test_an_implementer_with_a_placeholder_is_not_separated_by_it(implementer: dict[str, str | None]) -> None:
    """The placeholder on the implementer's side proves nothing either: an explicit reviewer profile of the same tool does not differ from it."""
    reviewer = _recorded(compose_status_actor(role="reviewer", tool="claude", binding=None, agent_profile="reviewer-renata"))

    assert _independence(_implemented_by(_recorded(implementer), reviewer), reviewer).result is GuardResult.FAIL


def test_an_explicitly_profiled_reviewer_still_satisfies_it() -> None:
    """Control: the same writers with an explicit profile on both sides separate the reviewer."""
    implementer = _recorded(compose_status_actor(role="implementer", tool="claude", binding=None, agent_profile="python-pedro"))
    reviewer = _recorded(compose_status_actor(role="reviewer", tool="claude", binding=None, agent_profile="reviewer-renata"))

    assert _independence(_implemented_by(implementer, reviewer), reviewer).result is GuardResult.PASS


@pytest.mark.parametrize("placeholder", ["unknown", "system"])
def test_a_compact_placeholder_profile_is_not_recorded(placeholder: str) -> None:
    assert ActorDimensions.of(f"claude:opus:{placeholder}:reviewer") == ActorDimensions("reviewer", None, "claude")


def _implementation_ready(owned_change: OwnedChangeEvidence | None) -> GuardOutcome:
    definition = GuardDefinition(id="implementation-ready", implemented_by="builtin:implementation-ready")
    inputs = GuardInputs(edge=APPROVE, subtasks_complete=True, implementation_evidence_present=True, owned_change=owned_change)
    return evaluate(GuardEntry(ref="implementation-ready"), definition, inputs)


@pytest.mark.parametrize(
    ("owned_change", "result"),
    [
        pytest.param(OwnedChangeEvidence(None, "WP01's evidence window a..b changes its owned_files"), GuardResult.PASS, id="owned-change"),
        pytest.param(None, GuardResult.PASS, id="not-read"),
        pytest.param(OwnedChangeEvidence("IMPLEMENTATION_MISSING", "no change to WP01's owned_files"), GuardResult.FAIL, id="missing"),
        pytest.param(OwnedChangeEvidence("SINGLE_BRANCH_IMPLEMENTATION_MISSING"), GuardResult.FAIL, id="missing-single-branch"),
        pytest.param(OwnedChangeEvidence("IMPLEMENTATION_UNREADABLE", "bad revision"), GuardResult.INDETERMINATE, id="unreadable"),
        pytest.param(OwnedChangeEvidence("OWNERSHIP_UNRESOLVED"), GuardResult.INDETERMINATE, id="ownership"),
    ],
)
def test_implementation_ready_reads_the_owned_file_evidence(owned_change: OwnedChangeEvidence | None, result: GuardResult) -> None:
    outcome = _implementation_ready(owned_change)

    assert outcome.result is result
    if owned_change is not None and owned_change.code is not None:
        assert owned_change.code in outcome.describe()
