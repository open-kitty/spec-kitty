"""What a step does with Work Packages is read from its moves, never from a state's name (#8712, #8447).

Two lifecycles are asked the same questions. The foundation ``work-package`` lifecycle is the
one Core's names came from; ``PIECE`` is a museum's: crated, hanging, hung, lit, with no claim
state, no review pickup and one terminal state. Neither the steps nor the states of the second
share a name with the first, so an answer that depended on a name would be empty or wrong here.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from runtime.next.lifecycle_definition import Edge, LifecycleState, MissionWork, RecordedLifecycle, StepWork
from tests._support.mission_definition import foundation_lifecycle

pytestmark = [pytest.mark.unit, pytest.mark.fast]

FOUNDATION = foundation_lifecycle().work
HANG = StepWork(id="hang-pieces", moves=(("crated", "hanging"), ("hanging", "hung")), completes_when=("hung", "lit"))
JUDGE = StepWork(id="judge-light", moves=(("hung", "lit"), ("hung", "hanging")), completes_when=("lit",))
PIECE = RecordedLifecycle(
    id="museum-piece",
    initial="crated",
    states=(LifecycleState("crated", "In its crate"), LifecycleState("hanging", "Being hung"), LifecycleState("hung", "Hung"), LifecycleState("lit", "Lit", True)),
    edges={("crated", "hanging"): Edge(), ("hanging", "hung"): Edge(), ("hung", "lit"): Edge(), ("hung", "hanging"): Edge()},
    steps=(StepWork(id="choose-pieces"), HANG, StepWork(id="night-watch"), JUDGE, StepWork(id="open-doors")),
).work


#: Open Packs' research inquiry: a line may be settled before anyone investigates it, and its challenge step is
#: complete also when a line went back for more evidence.
_INVESTIGATE = StepWork(
    id="investigate",
    moves=(("proposed", "investigating"), ("proposed", "rejected"), ("investigating", "challenged")),
    completes_when=("challenged", "accepted", "rejected"),
)
_CHALLENGE = StepWork(
    id="challenge",
    moves=(("challenged", "investigating"), ("challenged", "accepted"), ("challenged", "rejected")),
    completes_when=("investigating", "accepted", "rejected"),
)
INQUIRY = RecordedLifecycle(
    id="inquiry",
    initial="proposed",
    states=tuple(LifecycleState(name, name) for name in ("proposed", "investigating", "challenged", "accepted", "rejected")),
    edges={move: Edge() for step in (_INVESTIGATE, _CHALLENGE) for move in step.moves},
    steps=(_INVESTIGATE, _CHALLENGE),
).work


def test_starting_a_step_takes_its_moves_up_to_the_performers_first_decision() -> None:
    assert HANG.start_path("crated") == ("hanging",)
    assert HANG.start_path("hanging") == ()  # the next move hands the piece over
    assert JUDGE.start_path("hung") == ()  # judging is started where the piece stands
    implement = FOUNDATION.step("implement")
    review = FOUNDATION.step("review")
    assert implement is not None and review is not None
    assert implement.start_path("planned") == ("claimed", "in_progress")
    assert review.start_path("for_review") == ("in_review",)


def test_a_start_with_several_states_to_go_to_is_the_performers_to_choose() -> None:
    step = StepWork(id="hang", moves=(("crated", "framed"), ("crated", "bare"), ("framed", "hung"), ("bare", "hung")), completes_when=("hung",))

    assert step.start_path("crated") == ()
    assert step.start_choices("crated") == ("framed", "bare")


@pytest.mark.parametrize(
    ("question", "foundation", "piece"),
    [
        ("working_states", {"claimed", "in_progress"}, {"hanging"}),
        ("claimed_states", {"claimed"}, {"hanging"}),
        ("hand_in_states", {"for_review"}, {"hung"}),
        ("awaiting_states", {"for_review"}, {"hung"}),
        ("decided_states", {"in_review"}, {"hung"}),
        ("held_states", {"in_review"}, set()),
        ("approval_states", {"approved", "done"}, {"lit"}),
        ("abandoned_states", {"canceled"}, set()),
        ("landing_states", {"done"}, set()),
    ],
)
def test_the_part_a_state_plays_comes_from_the_moves(question: str, foundation: set[str], piece: set[str]) -> None:
    assert getattr(FOUNDATION, question)() == foundation
    assert getattr(PIECE, question)() == piece


def test_starting_a_review_never_accepts_the_work_when_its_step_names_no_completion() -> None:
    """The review step may reopen accepted work and declares no ``completes_when``: the lifecycle's ``land`` edge says where it is accepted."""
    review = StepWork(id="review", moves=(("for_review", "approved"), ("for_review", "in_progress"), ("approved", "in_progress")))
    lifecycle = foundation_lifecycle()
    bare = {move: Edge() for move in review.moves}
    work = replace(lifecycle, edges={**lifecycle.edges, **bare}, steps=(*(step for step in lifecycle.steps if step.id != "review"), review)).work

    (step,) = (step for step in work.steps if step.id == "review")
    assert step.start_path("for_review") == ()
    assert work.verdict_moves("for_review") == ("approved", "in_progress")
    assert "approved" not in work.held_states()
    assert work.reopens("approved", "in_progress")


@pytest.mark.parametrize(
    ("work", "waiting", "verdicts"),
    [(FOUNDATION, "for_review", ("approved", "planned")), (PIECE, "hung", ("lit", "hanging"))],
    ids=["foundation", "piece"],
)
def test_a_review_leads_where_the_judging_steps_moves_do(work: MissionWork, waiting: str, verdicts: tuple[str, str]) -> None:
    assert work.verdict_moves(waiting) == verdicts
    assert work.reviewable(waiting)


def test_a_step_that_may_be_left_with_work_sent_back_still_approves_only_onward() -> None:
    assert INQUIRY.verdict_moves("challenged") == ("accepted", "investigating")
    assert INQUIRY.approval_states() == {"accepted", "rejected"}


def test_work_settled_before_it_began_is_not_recorded_as_reviewed() -> None:
    assert INQUIRY.records_approval("challenged", "rejected")
    assert not INQUIRY.records_approval("proposed", "rejected")
    assert FOUNDATION.records_approval("in_review", "approved")


def test_a_piece_goes_back_by_the_edge_that_returns_it_to_the_wall() -> None:
    assert PIECE.sends_back("hung", "hanging")
    assert PIECE.rewinds("hung", "hanging")
    assert not PIECE.sends_back("hung", "lit")
    assert PIECE.is_review_act("hung", "hanging")
    assert not PIECE.is_review_act("hanging", "hung")


def test_a_verb_takes_the_piece_its_step_can_start_on() -> None:
    standings = {"WP01": "lit", "WP02": "hung", "WP03": "crated"}

    assert PIECE.pick("implement", standings) == "WP03"
    assert PIECE.pick("review", standings) == "WP02"
    assert PIECE.pick("implement", {"WP01": "lit"}) is None


def test_a_move_across_several_states_follows_the_steps() -> None:
    assert PIECE.hops("crated", "hung") == ("hanging", "hung")
    assert FOUNDATION.hops("planned", "in_progress") == ("claimed", "in_progress")
    assert FOUNDATION.hops("blocked", "planned") == ("planned",)  # not by resuming it first and sending it back from there
    for target in ("for_review", "in_review", "approved", "blocked"):
        assert FOUNDATION.hops("blocked", target) == (target,)  # nor does any other move lift the block on the way
    assert PIECE.hops("lit", "crated") == ("crated",)  # no way there: the undeclared move stands alone, to be refused


def test_work_is_parked_only_where_the_lifecycle_lets_it_be_taken_up_again() -> None:
    """The remedy for an occupied checkout; ``--to blocked`` was printed to Missions that declare no such state."""
    assert FOUNDATION.interruptions("in_progress") == ("blocked",)
    assert PIECE.interruptions("hanging") == ()
