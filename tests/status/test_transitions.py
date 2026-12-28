"""Unit tests for the transition matrix, alias resolution, and guard conditions.

These tests verify the 9-lane model constants and ``validate_transition`` under the
foundation work-package lifecycle the pinned software-dev records (Core holds no
lifecycle of its own, FR-005).
"""

from __future__ import annotations


import pytest

from specify_cli.status.models import NON_DISPLAY_LANES, DoneEvidence, GuardContext, Lane, ReviewApproval, ReviewResult
from specify_cli.status.transitions import (
    CANONICAL_LANES,
    LANE_ALIASES,
    TERMINAL_LANES,
    is_terminal,
    resolve_lane_alias,
    validate_transition,
)
from specify_cli.status.wp_state import _check_review_result_consistency
from tests._support.mission_definition import foundation_lifecycle

#: The lifecycle these moves are decided by: the foundation work-package lifecycle the pinned software-dev records.
LIFECYCLE = foundation_lifecycle()

pytestmark = pytest.mark.fast


class TestConstants:
    def test_canonical_lanes_count(self) -> None:
        assert len(CANONICAL_LANES) == 9

    def test_all_canonical_lanes_in_enum(self) -> None:
        """All CANONICAL_LANES values are in the Lane enum.

        Relocated from the retired ``tests/status/test_parity.py`` (WP09 /
        NFR-006): mutation M5 (renaming a CANONICAL_LANES entry) reds no other
        test.
        """
        for lane_str in CANONICAL_LANES:
            assert Lane(lane_str), f"{lane_str} not in Lane enum"

    def test_all_enum_values_in_canonical_lanes(self) -> None:
        """The reverse half of the CANONICAL_LANES <-> Lane biconditional: every
        Lane member is in CANONICAL_LANES unless it is a NON_DISPLAY_LANES
        sentinel (``genesis`` pre-finalize state, ``uninitialized`` read
        sentinel), which must stay OUT of the board/display set.

        Relocated from the retired ``tests/status/test_parity.py`` (WP09 /
        NFR-006). Without it a newly-added ``Lane`` member left unregistered in
        CANONICAL_LANES / NON_DISPLAY_LANES would go uncaught -- the count pin
        stays green and the parity table simply never exercises the orphan lane.
        """
        for lane in Lane:
            if lane in NON_DISPLAY_LANES:
                assert lane.value not in CANONICAL_LANES, f"{lane.value} must stay out of CANONICAL_LANES (non-display lane)"
                continue
            assert lane.value in CANONICAL_LANES, f"{lane.value} in Lane enum but not in CANONICAL_LANES"

    def test_terminal_lanes(self) -> None:
        assert frozenset({"done", "canceled"}) == TERMINAL_LANES

    def test_doing_alias(self) -> None:
        assert LANE_ALIASES == {
            "doing": "in_progress",
        }


class TestResolveAlias:
    def test_doing_resolves_to_in_progress(self) -> None:
        assert resolve_lane_alias("doing") == "in_progress"

    def test_in_review_is_first_class_lane(self) -> None:
        """in_review is no longer an alias — it resolves to itself."""
        assert resolve_lane_alias("in_review") == "in_review"

    def test_passthrough_canonical_lane(self) -> None:
        assert resolve_lane_alias("planned") == "planned"
        assert resolve_lane_alias("claimed") == "claimed"
        assert resolve_lane_alias("in_progress") == "in_progress"

    def test_case_insensitive(self) -> None:
        assert resolve_lane_alias("Doing") == "in_progress"
        assert resolve_lane_alias("DOING") == "in_progress"

    def test_strips_whitespace(self) -> None:
        assert resolve_lane_alias("  doing  ") == "in_progress"
        assert resolve_lane_alias("  planned  ") == "planned"


class TestIsTerminal:
    def test_done_is_terminal(self) -> None:
        assert is_terminal("done") is True

    def test_canceled_is_terminal(self) -> None:
        assert is_terminal("canceled") is True

    def test_in_progress_not_terminal(self) -> None:
        assert is_terminal("in_progress") is False

    def test_planned_not_terminal(self) -> None:
        assert is_terminal("planned") is False

    def test_doing_alias_not_terminal(self) -> None:
        assert is_terminal("doing") is False


class TestLegalTransitions:
    """Smoke tests for representative legal transitions.

    Full matrix coverage is in test_wp_state.py property tests.
    """

    @pytest.mark.parametrize(
        "from_lane,to_lane,kwargs",
        [
            ("planned", "claimed", {"actor": "agent-1"}),
            ("claimed", "in_progress", {"workspace_context": "worktree:/nonexistent/wt1"}),
            (
                "in_progress",
                "for_review",
                {
                    "subtasks_complete": True,
                    "implementation_evidence_present": True,
                },
            ),
            # for_review -> in_review (reviewer claims review)
            ("for_review", "in_review", {"actor": "reviewer-1"}),
            # in_review outbound (all require review_result)
            (
                "in_review",
                "approved",
                {
                    "review_result": ReviewResult(reviewer="r", verdict="approved", reference="ref"),
                },
            ),
            (
                "in_review",
                "in_progress",
                {
                    "review_result": ReviewResult(reviewer="r", verdict="changes_requested", reference="feedback://1"),
                    "review_ref": "feedback://1",
                },
            ),
            (
                "in_review",
                "planned",
                {
                    "review_result": ReviewResult(reviewer="r", verdict="changes_requested", reference="feedback://2"),
                },
            ),
            (
                "approved",
                "done",
                {"evidence": DoneEvidence(review=ReviewApproval(reviewer="r", verdict="approved", reference="ref"))},
            ),
            ("approved", "in_progress", {"review_ref": "feedback-789"}),
            ("approved", "planned", {"review_ref": "feedback-999"}),
            ("in_progress", "planned", {"reason": "reassigning"}),
            ("planned", "blocked", {}),
            ("claimed", "blocked", {}),
            ("in_progress", "blocked", {}),
            ("for_review", "blocked", {}),
            ("in_review", "blocked", {"review_result": ReviewResult(reviewer="r", verdict="blocked", reference="ref")}),
            ("approved", "blocked", {}),
            ("blocked", "in_progress", {}),
            ("planned", "canceled", {}),
            ("claimed", "canceled", {}),
            ("in_progress", "canceled", {}),
            ("for_review", "canceled", {}),
            ("in_review", "canceled", {"review_result": ReviewResult(reviewer="r", verdict="canceled", reference="ref")}),
            ("approved", "canceled", {}),
            ("blocked", "canceled", {}),
        ],
    )
    def test_legal_transition_accepted(
        self,
        from_lane: str,
        to_lane: str,
        kwargs: dict,
    ) -> None:
        ok, error = validate_transition(from_lane, to_lane, GuardContext(**kwargs), lifecycle=LIFECYCLE)
        assert ok is True, f"Expected ok for {from_lane}->{to_lane}: {error}"
        assert error is None


class TestIllegalTransitions:
    @pytest.mark.parametrize(
        "from_lane,to_lane",
        [
            ("planned", "done"),
            ("planned", "in_progress"),
            ("planned", "for_review"),
            ("planned", "approved"),
            ("claimed", "for_review"),
            ("claimed", "approved"),
            ("claimed", "done"),
            ("claimed", "planned"),
            # for_review outbound: only in_review, blocked, canceled are legal
            ("for_review", "approved"),
            ("for_review", "done"),
            ("for_review", "in_progress"),
            ("for_review", "planned"),
            ("done", "planned"),
            ("done", "in_progress"),
            ("done", "for_review"),
            ("done", "approved"),
            ("canceled", "planned"),
            ("canceled", "in_progress"),
            ("blocked", "planned"),
            ("blocked", "for_review"),
            ("blocked", "approved"),
            ("blocked", "done"),
        ],
    )
    def test_illegal_transition_rejected(self, from_lane: str, to_lane: str) -> None:
        # A review pointer, so Core's own rewind check (for_review -> in_progress) is not what refuses: the edge is.
        ok, error = validate_transition(from_lane, to_lane, GuardContext(review_ref="feedback://1"), lifecycle=LIFECYCLE)
        assert ok is False
        assert error is not None
        assert "Illegal transition" in error


class TestForceOverride:
    def test_force_allows_terminal_exit(self) -> None:
        ok, error = validate_transition(
            "done",
            "planned",
            GuardContext(force=True, actor="admin", reason="reopening"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True
        assert error is None

    def test_force_without_actor_rejected(self) -> None:
        ok, error = validate_transition("done", "planned", GuardContext(force=True, reason="reopening"), lifecycle=LIFECYCLE)
        assert ok is False
        assert "actor and reason" in error

    def test_force_without_reason_rejected(self) -> None:
        ok, error = validate_transition("done", "planned", GuardContext(force=True, actor="admin"), lifecycle=LIFECYCLE)
        assert ok is False
        assert "actor and reason" in error

    def test_force_with_empty_actor_rejected(self) -> None:
        ok, error = validate_transition("done", "planned", GuardContext(force=True, actor="", reason="reopening"), lifecycle=LIFECYCLE)
        assert ok is False

    def test_force_with_empty_reason_rejected(self) -> None:
        ok, error = validate_transition("done", "planned", GuardContext(force=True, actor="admin", reason=""), lifecycle=LIFECYCLE)
        assert ok is False

    def test_force_on_legal_transition_bypasses_guards(self) -> None:
        # in_review -> done normally requires review_result, but force bypasses
        ok, error = validate_transition(
            "in_review",
            "done",
            GuardContext(force=True, actor="admin", reason="emergency override"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True
        assert error is None

    def test_force_cannot_target_genesis(self) -> None:
        ok, error = validate_transition(
            "planned",
            "genesis",
            GuardContext(force=True, actor="admin", reason="force regression"),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert error == "Illegal transition: planned -> genesis"


class TestGuardConditions:
    def test_review_result_for_in_review_to_in_progress(self) -> None:
        """in_review -> in_progress requires review_result (its review pointer given, so that is what refuses)."""
        ok, error = validate_transition("in_review", "in_progress", GuardContext(review_ref="feedback://1"), lifecycle=LIFECYCLE)
        assert ok is False
        assert "review_result" in error.lower()

    def test_review_result_for_in_review_to_planned(self) -> None:
        """in_review -> planned requires review_result."""
        ok, error = validate_transition("in_review", "planned", GuardContext(), lifecycle=LIFECYCLE)
        assert ok is False
        assert "review_result" in error.lower()

    def test_review_result_for_in_review_to_planned_accepted(self) -> None:
        ok, error = validate_transition(
            "in_review",
            "planned",
            GuardContext(review_result=ReviewResult(reviewer="r", verdict="changes_requested", reference="feedback://1")),
            lifecycle=LIFECYCLE,
        )
        assert ok is True
        assert error is None

    def test_review_result_for_in_review_to_planned_empty_reviewer_rejected(self) -> None:
        ok, error = validate_transition(
            "in_review",
            "planned",
            GuardContext(review_result=ReviewResult(reviewer="", verdict="changes_requested", reference="feedback://1")),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "reviewer" in error.lower()

    def test_review_result_for_in_review_to_planned_empty_reference_rejected(self) -> None:
        ok, error = validate_transition(
            "in_review",
            "planned",
            GuardContext(review_result=ReviewResult(reviewer="r", verdict="changes_requested", reference="   ")),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "reference" in error.lower()

    def test_review_result_for_in_review_to_approved(self) -> None:
        """in_review -> approved requires review_result."""
        ok, error = validate_transition("in_review", "approved", GuardContext(), lifecycle=LIFECYCLE)
        assert ok is False
        assert "review_result" in error.lower()

    def test_review_result_for_in_review_to_approved_with_result(self) -> None:
        ok, error = validate_transition(
            "in_review",
            "approved",
            GuardContext(review_result=ReviewResult(reviewer="r", verdict="approved", reference="PR#42")),
            lifecycle=LIFECYCLE,
        )
        assert ok is True

    def test_in_review_approval_requires_approved_verdict(self) -> None:
        ok, error = validate_transition(
            "in_review",
            "approved",
            GuardContext(review_result=ReviewResult(reviewer="r", verdict="changes_requested", reference="feedback://1")),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "approval" in error.lower()

    def test_in_review_approval_rejects_non_approval_evidence(self) -> None:
        result = ReviewResult(reviewer="r", verdict="changes_requested", reference="feedback://1")
        evidence = DoneEvidence(review=ReviewApproval(reviewer="r", verdict="changes_requested", reference="feedback://1"))
        ok, error = validate_transition(
            "in_review",
            "approved",
            GuardContext(review_result=result, evidence=evidence),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "approval" in error.lower()

    def test_in_review_review_ref_must_match_result(self) -> None:
        ok, error = validate_transition(
            "in_review",
            "planned",
            GuardContext(
                review_ref="feedback://other",
                review_result=ReviewResult(reviewer="r", verdict="changes_requested", reference="feedback://1"),
            ),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "match" in error.lower()

    def test_in_review_evidence_must_match_result(self) -> None:
        result = ReviewResult(reviewer="r", verdict="approved", reference="PR#42")
        evidence = DoneEvidence(review=ReviewApproval(reviewer="other", verdict="approved", reference="PR#42"))
        ok, error = validate_transition(
            "in_review",
            "done",
            GuardContext(review_result=result, evidence=evidence),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "match" in error.lower()

    def test_review_result_consistency_requires_result(self) -> None:
        ok, error = _check_review_result_consistency(GuardContext())
        assert ok is False
        assert "review_result" in error

    def test_workspace_context_provided(self) -> None:
        ok, error = validate_transition(
            "claimed",
            "in_progress",
            GuardContext(workspace_context="worktree:/nonexistent/wt1"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True

    def test_subtasks_required_for_in_progress_to_for_review(self) -> None:
        ok, error = validate_transition(
            "in_progress",
            "for_review",
            GuardContext(implementation_evidence_present=True),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "completed subtasks" in error.lower()

    def test_implementation_evidence_required_for_in_progress_to_for_review(self) -> None:
        ok, error = validate_transition(
            "in_progress",
            "for_review",
            GuardContext(subtasks_complete=True),
            lifecycle=LIFECYCLE,
        )
        assert ok is False
        assert "implementation evidence" in error.lower()

    def test_subtasks_and_implementation_evidence_allow_for_review(self) -> None:
        ok, error = validate_transition(
            "in_progress",
            "for_review",
            GuardContext(subtasks_complete=True, implementation_evidence_present=True),
            lifecycle=LIFECYCLE,
        )
        assert ok is True

    def test_reason_for_abandon_provided(self) -> None:
        ok, error = validate_transition("in_progress", "planned", GuardContext(reason="reassigning to other agent"), lifecycle=LIFECYCLE)
        assert ok is True

    def test_conflict_detection_allows_distinct_actor(self) -> None:
        """for_review -> in_review is allow-only: a different actor ALLOWs.

        Re-pointed (WP01): the FSM guard carries no role and never invokes the
        collision predicate, so it cannot express a role-carrying reject — it
        must ALLOW. The genuine reviewer-vs-reviewer reject is asserted at the
        ``in_review`` re-claim lifecycle test, not here (NFR-002).
        """
        ok, error = validate_transition(
            "for_review",
            "in_review",
            GuardContext(actor="reviewer-B", current_actor="reviewer-A"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True, f"allow-only guard must permit a distinct actor; error={error}"

    def test_conflict_detection_allows_same_actor_reclaim(self) -> None:
        """for_review -> in_review permits idempotent re-claim by the same actor."""
        ok, error = validate_transition(
            "for_review",
            "in_review",
            GuardContext(actor="reviewer-A", current_actor="reviewer-A"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True

    def test_conflict_detection_no_current_actor(self) -> None:
        """for_review -> in_review succeeds when no prior actor is set."""
        ok, error = validate_transition(
            "for_review",
            "in_review",
            GuardContext(actor="reviewer-A"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True


class TestAliasInTransitions:
    def test_doing_alias_in_from_lane(self) -> None:
        ok, error = validate_transition(
            "doing",
            "for_review",
            GuardContext(subtasks_complete=True, implementation_evidence_present=True),
            lifecycle=LIFECYCLE,
        )
        assert ok is True

    def test_doing_alias_in_to_lane(self) -> None:
        ok, error = validate_transition(
            "claimed",
            "doing",
            GuardContext(workspace_context="worktree:/nonexistent/wt1"),
            lifecycle=LIFECYCLE,
        )
        assert ok is True

    def test_doing_alias_both_lanes(self) -> None:
        # doing -> doing means in_progress -> in_progress — not a legal transition
        ok, error = validate_transition("doing", "doing", GuardContext(), lifecycle=LIFECYCLE)
        assert ok is False


class TestUnknownLanes:
    def test_unknown_from_lane(self) -> None:
        ok, error = validate_transition("nonexistent", "planned", GuardContext(), lifecycle=LIFECYCLE)
        assert ok is False
        assert "Unknown lane" in error

    def test_unknown_to_lane(self) -> None:
        ok, error = validate_transition("planned", "nonexistent", GuardContext(), lifecycle=LIFECYCLE)
        assert ok is False
        assert "Unknown lane" in error


class TestTerminalForceExitParity:
    """Dedicated terminal force-exit parity (T002): done/canceled -> any lane."""

    @pytest.mark.parametrize("terminal", ["done", "canceled"])
    @pytest.mark.parametrize(
        "target",
        ["planned", "claimed", "in_progress", "for_review", "in_review", "approved", "blocked"],
    )
    def test_force_exit_from_terminal_with_actor_and_reason(self, terminal: str, target: str) -> None:
        ok, err = validate_transition(terminal, target, GuardContext(force=True, actor="admin", reason="reopen"), lifecycle=LIFECYCLE)
        assert ok is True
        assert err is None

    @pytest.mark.parametrize("terminal", ["done", "canceled"])
    def test_force_exit_requires_actor(self, terminal: str) -> None:
        ok, err = validate_transition(terminal, "planned", GuardContext(force=True, reason="reopen"), lifecycle=LIFECYCLE)
        assert ok is False
        assert err is not None and "actor and reason" in err

    @pytest.mark.parametrize("terminal", ["done", "canceled"])
    def test_force_exit_requires_reason(self, terminal: str) -> None:
        ok, err = validate_transition(terminal, "planned", GuardContext(force=True, actor="admin"), lifecycle=LIFECYCLE)
        assert ok is False
        assert err is not None and "actor and reason" in err

    @pytest.mark.parametrize("terminal", ["done", "canceled"])
    def test_terminal_exit_without_force_is_illegal(self, terminal: str) -> None:
        ok, err = validate_transition(terminal, "planned", GuardContext(), lifecycle=LIFECYCLE)
        assert ok is False
        assert err is not None and "Illegal transition" in err


# ---------------------------------------------------------------------------
# WP02 / T010: acceptable-ending authority + shared provenance accessor.
#
# The single acceptable-ending predicate (FR-005) and the single shared reader
# of WP01's ``reason_source`` snapshot slot (paula: no 3-site whack-a-field)
# live in ``specify_cli.status_lanes`` — a pure-constants module. Terminality,
# acceptability, and provenance are three SEPARABLE decisions (post-spec F2):
# ``is_acceptable_ending`` must reject every non-canceled non-terminal lane,
# admit ``approved``/``done`` unconditionally, and admit ``canceled`` only with
# operator-authored provenance.
# ---------------------------------------------------------------------------

from specify_cli.status_lanes import (  # noqa: E402 -- grouped with the T010 block it serves
    CANONICAL_LANES as _STATUS_LANES_CANONICAL,
    has_operator_provenance,
    is_acceptable_ending,
)


class TestAcceptableEndingPredicate:
    """Truth table for ``is_acceptable_ending`` over all nine lanes × provenance."""

    _ACCEPTABLE_WITHOUT_PROVENANCE = {"approved", "done"}

    @pytest.mark.parametrize("lane", list(_STATUS_LANES_CANONICAL))
    @pytest.mark.parametrize("has_provenance", [True, False])
    def test_truth_table_all_lanes(self, lane: str, has_provenance: bool) -> None:
        expected = lane in self._ACCEPTABLE_WITHOUT_PROVENANCE or (lane == "canceled" and has_provenance)
        assert is_acceptable_ending(lane, has_provenance=has_provenance) is expected

    def test_all_nine_lanes_are_covered(self) -> None:
        # Guards against a lane being added to the model without a decision here.
        assert len(_STATUS_LANES_CANONICAL) == 9

    def test_approved_and_done_ignore_provenance(self) -> None:
        for lane in ("approved", "done"):
            assert is_acceptable_ending(lane, has_provenance=False) is True
            assert is_acceptable_ending(lane, has_provenance=True) is True

    def test_canceled_turns_on_provenance(self) -> None:
        assert is_acceptable_ending("canceled", has_provenance=True) is True
        assert is_acceptable_ending("canceled", has_provenance=False) is False

    @pytest.mark.parametrize("lane", ["planned", "claimed", "in_progress", "for_review", "in_review", "blocked"])
    def test_non_terminal_lanes_never_acceptable(self, lane: str) -> None:
        assert is_acceptable_ending(lane, has_provenance=True) is False
        assert is_acceptable_ending(lane, has_provenance=False) is False


class TestHasOperatorProvenance:
    """The single shared reader of the ``reason_source`` snapshot slot."""

    def test_operator_snapshot_is_operator(self) -> None:
        snapshot = {"lane": "canceled", "reason_source": "operator", "cancellation_reason": "replan"}
        assert has_operator_provenance(snapshot) is True

    def test_synthetic_snapshot_is_not_operator(self) -> None:
        snapshot = {"lane": "canceled", "reason_source": "synthetic", "cancellation_reason": "Force move to canceled"}
        assert has_operator_provenance(snapshot) is False

    def test_none_snapshot_is_not_operator(self) -> None:
        assert has_operator_provenance(None) is False

    def test_legacy_snapshot_without_reason_source_is_not_operator(self) -> None:
        # A snapshot with no ``reason_source`` key at all (a non-canceled WP, or
        # a snapshot shape predating the slot): the accessor never guesses.
        assert has_operator_provenance({"lane": "done"}) is False
        assert has_operator_provenance({}) is False
