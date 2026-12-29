"""The served review verdict: how Core reads it, and the gate that consults it."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.post_merge.review_artifact_consistency import (
    find_rejected_review_artifact_conflicts,
)
from specify_cli.review.artifacts import ReviewCycleArtifact
from specify_cli.status.models import (
    DoneEvidence,
    InnerStateChanged,
    Lane,
    ReviewOverride,
    ReviewResult,
    StatusEvent,
    WPInnerStateDelta,
)
from specify_cli.status.reducer import (
    ReviewResultLookup,
    event_sourced_review_result,
    review_result_from_state,
    wp_snapshot_state,
)
from tests._support.status_seed import seed_status_event, seed_status_events
from tests.reliability.fixtures import (
    MissionFixture,
    WorkPackageSpec,
    create_mission_fixture,
    write_work_package,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _make_event(
    *,
    event_id: str = "01HXYZ0000000000000000000A",
    mission_slug: str = "034-feature-name",
    wp_id: str = "WP01",
    from_lane: Lane = Lane.PLANNED,
    to_lane: Lane = Lane.CLAIMED,
    at: str = "2026-02-08T12:00:00Z",
    actor: str = "claude-opus",
    force: bool = False,
    execution_mode: str = "worktree",
    reason: str | None = None,
    review_ref: str | None = None,
    review_result: ReviewResult | None = None,
    evidence: DoneEvidence | None = None,
) -> StatusEvent:
    """Helper to build StatusEvent with sensible defaults."""
    return StatusEvent(
        event_id=event_id,
        mission_slug=mission_slug,
        wp_id=wp_id,
        from_lane=from_lane,
        to_lane=to_lane,
        at=at,
        actor=actor,
        force=force,
        execution_mode=execution_mode,
        reason=reason,
        review_ref=review_ref,
        review_result=review_result,
        evidence=evidence,
    )


def _write_review_cycle_artifact(
    artifact_dir: Path,
    *,
    wp_id: str = "WP01",
    mission_slug: str = "034-feature-name",
    cycle_number: int,
    verdict: str,
) -> Path:
    """Write a real ``review-cycle-N.md`` artifact (WP07 T029 fixtures)."""
    artifact = ReviewCycleArtifact(
        cycle_number=cycle_number,
        wp_id=wp_id,
        mission_slug=mission_slug,
        reviewer_agent="reviewer-renata",
        reviewed_at="2026-02-08T12:00:00+00:00",
        body=f"# Review\n\nVerdict: {verdict}\n",
    )
    path = artifact_dir / f"review-cycle-{cycle_number}.md"
    artifact.write(path)
    return path


def _in_review_exit_events(
    *,
    review_result: ReviewResult | None,
    target: Lane = Lane.APPROVED,
    force: bool = False,
    reason: str | None = None,
) -> list[StatusEvent]:
    """Build a planned->claimed->in_review->target event chain for WP01.

    The final hop carries the verdict.
    """
    return [
        _make_event(
            event_id="01HXYZ00000000000000000A1",
            wp_id="WP01",
            from_lane=Lane.PLANNED,
            to_lane=Lane.CLAIMED,
            at="2026-02-08T10:00:00Z",
        ),
        _make_event(
            event_id="01HXYZ00000000000000000A2",
            wp_id="WP01",
            from_lane=Lane.CLAIMED,
            to_lane=Lane.IN_REVIEW,
            at="2026-02-08T11:00:00Z",
        ),
        _make_event(
            event_id="01HXYZ00000000000000000A3",
            wp_id="WP01",
            from_lane=Lane.IN_REVIEW,
            to_lane=target,
            at="2026-02-08T12:00:00Z",
            actor="reviewer-a",
            force=force,
            reason=reason,
            review_result=review_result,
        ),
    ]


class TestServedVerdictSlots:
    """``review_result`` and ``review`` (the arbiter override) never collapse, and an old verdict stops counting."""

    def test_both_slots_populated_independently(self, tmp_path: Path) -> None:
        """An override recorded after a standing rejection: both facts survive, neither erases the other."""
        feature_dir = tmp_path / "kitty-specs" / "069-override"
        feature_dir.mkdir(parents=True)
        rr = ReviewResult(reviewer="reviewer-a", verdict="changes_requested", reference="feedback://m/WP01/review-cycle-1.md")
        override = ReviewOverride(at="2026-02-08T13:00:00Z", actor="arbiter-a", wp_id="WP01", reason="ship anyway")
        annotation = InnerStateChanged(
            event_id="01HXYZ00000000000000000B1",
            wp_id="WP01",
            at="2026-02-08T13:00:00Z",
            actor="arbiter-a",
            delta=WPInnerStateDelta(review=override),
        )
        seed_status_events(feature_dir, [*_in_review_exit_events(review_result=rr, target=Lane.IN_PROGRESS), annotation])

        state = wp_snapshot_state(feature_dir, "WP01")

        assert state is not None
        assert state["review_result"] == rr.to_dict()
        assert state["review"] == override.to_dict()

    def test_a_verdict_older_than_the_latest_start_of_work_no_longer_counts(self, tmp_path: Path) -> None:
        """The work package goes back, is claimed again and returns to review: the first cycle's approval is not this one's."""
        feature_dir = tmp_path / "kitty-specs" / "069-second-cycle"
        feature_dir.mkdir(parents=True)
        rr = ReviewResult(reviewer="reviewer-a", verdict="approved", reference="review-cycle://m/WP01/review-cycle-1.md")
        seed_status_events(feature_dir, _in_review_exit_events(review_result=rr, target=Lane.APPROVED))
        assert event_sourced_review_result(feature_dir, "WP01").result == rr

        hops = [(Lane.APPROVED, Lane.PLANNED), (Lane.PLANNED, Lane.CLAIMED), (Lane.CLAIMED, Lane.IN_PROGRESS), (Lane.IN_PROGRESS, Lane.FOR_REVIEW)]
        seed_status_events(feature_dir, [_make_event(from_lane=source, to_lane=target, force=True, reason="again") for source, target in hops])

        assert event_sourced_review_result(feature_dir, "WP01") == ReviewResultLookup(slot_present=True, result=None, cleared_without_verdict=True)


class TestEventSourcedReviewResultReader:
    """T027/T028 (WP07) — ``review_result_from_state`` / ``event_sourced_review_result``."""

    def test_lookup_from_state_slot_absent(self) -> None:
        lookup = review_result_from_state({"lane": "in_progress"})
        assert lookup == ReviewResultLookup(slot_present=False, result=None)

    def test_lookup_from_state_slot_null(self) -> None:
        lookup = review_result_from_state({"lane": "planned", "review_result": None})
        assert lookup == ReviewResultLookup(slot_present=True, result=None, cleared_without_verdict=True)

    def test_lookup_from_state_slot_populated(self) -> None:
        rr = ReviewResult(reviewer="r", verdict="approved", reference="review-cycle://m/WP01/1.md")
        lookup = review_result_from_state({"lane": "approved", "review_result": rr.to_dict()})
        assert lookup == ReviewResultLookup(slot_present=True, result=rr)

    def test_lookup_from_state_malformed_slot_fails_closed(self) -> None:
        """A slot value that is not a mapping (or missing required fields) is
        treated as ``slot_present=True, result=None`` — fail-closed, not a crash."""
        lookup = review_result_from_state({"lane": "approved", "review_result": "not-a-mapping"})
        assert lookup == ReviewResultLookup(slot_present=True, result=None)
        assert lookup.cleared_without_verdict is False

        lookup_missing_fields = review_result_from_state({"lane": "approved", "review_result": {"reviewer": "r"}})
        assert lookup_missing_fields == ReviewResultLookup(slot_present=True, result=None)

    def test_event_sourced_review_result_migrated_wp(self, tmp_path: Path) -> None:
        """A migrated mission (slot populated) reads its verdict from the
        snapshot without touching any frontmatter fallback path at all."""
        feature_dir = tmp_path / "kitty-specs" / "069-migrated"
        feature_dir.mkdir(parents=True)
        rr = ReviewResult(reviewer="r", verdict="approved", reference="review-cycle://m/WP01/1.md")
        for event in _in_review_exit_events(review_result=rr, target=Lane.APPROVED):
            seed_status_event(feature_dir, event)

        lookup = event_sourced_review_result(feature_dir, "WP01")

        assert lookup.slot_present is True
        assert lookup.result == rr

    def test_event_sourced_review_result_never_reviewed_wp_slot_absent(self, tmp_path: Path) -> None:
        """T027 (synthetic): a WP with no in_review exit -> slot absent (fallback
        applies at the CALLER, e.g. find_rejected_review_artifact_conflicts)."""
        feature_dir = tmp_path / "kitty-specs" / "069-unreviewed"
        feature_dir.mkdir(parents=True)
        seed_status_event(
            feature_dir,
            _make_event(
                event_id="01A",
                wp_id="WP01",
                from_lane=Lane.PLANNED,
                to_lane=Lane.CLAIMED,
                at="2026-02-08T10:00:00Z",
            ),
        )

        lookup = event_sourced_review_result(feature_dir, "WP01")

        assert lookup == ReviewResultLookup(slot_present=False, result=None)

    def test_event_sourced_review_result_unknown_wp_slot_absent(self, tmp_path: Path) -> None:
        """A work package the ledger does not name has no verdict slot."""
        feature_dir = tmp_path / "kitty-specs" / "069-other-wp"
        feature_dir.mkdir(parents=True)
        seed_status_event(feature_dir, _make_event(wp_id="WP07"))

        lookup = event_sourced_review_result(feature_dir, "WP99")

        assert lookup == ReviewResultLookup(slot_present=False, result=None)

    def test_event_sourced_review_result_fails_closed_on_a_refused_read(self, tmp_path: Path) -> None:
        """A refused status read must not crash the reader: fail closed to slot-absent."""
        feature_dir = tmp_path / "kitty-specs" / "069-no-ledger"
        feature_dir.mkdir(parents=True)

        lookup = event_sourced_review_result(feature_dir, "WP01")

        assert lookup == ReviewResultLookup(slot_present=False, result=None)


def _append_mission_events(mission: MissionFixture, events: list[StatusEvent]) -> None:
    """Re-stamp each event's mission identity onto ``mission`` and append it.

    ``_in_review_exit_events``/``_make_event`` default to a fixed
    ``mission_slug`` for the plain-reducer tests above; the gate-level tests
    below need each event to carry the SAME fixture mission's identity so
    ``find_rejected_review_artifact_conflicts``' partition resolution (keyed
    off ``feature_dir.name``) matches. Centralizing the re-stamp here (rather
    than repeating the ``StatusEvent(...)`` reconstruction per test) is the
    Sonar S1192 response for this module.
    """
    for event in events:
        seed_status_event(
            mission.mission_dir,
            StatusEvent(
                event_id=event.event_id,
                mission_slug=mission.mission_slug,
                mission_id=mission.mission_id,
                wp_id=event.wp_id,
                from_lane=event.from_lane,
                to_lane=event.to_lane,
                at=event.at,
                actor=event.actor,
                force=event.force,
                execution_mode=event.execution_mode,
                reason=event.reason,
                review_result=event.review_result,
            ),
        )


class TestFindRejectedReviewArtifactConflictsEventSourced:
    """T029 (WP07) — the merge/lane gate consults the event-sourced answer too,
    with the event winning on disagreement (FR-001)."""

    def test_event_approved_overrides_frontmatter_rejected(self, tmp_path: Path) -> None:
        mission = create_mission_fixture(tmp_path, mission_slug="034-verdict-seam")
        write_work_package(mission, WorkPackageSpec(lane="approved"))
        rr = ReviewResult(
            reviewer="reviewer-a",
            verdict="approved",
            reference="review-cycle://034-verdict-seam/WP01/review-cycle-2.md",
        )
        _append_mission_events(mission, _in_review_exit_events(review_result=rr, target=Lane.APPROVED))
        artifact_dir = mission.tasks_dir / "WP01-regression-harness"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        _write_review_cycle_artifact(
            artifact_dir,
            wp_id="WP01",
            mission_slug=mission.mission_slug,
            cycle_number=2,
            verdict="rejected",
        )

        findings = find_rejected_review_artifact_conflicts(mission.mission_dir)

        assert findings == []

    def test_event_changes_requested_overrides_frontmatter_approved(self, tmp_path: Path) -> None:
        """The reverse disagreement (T029): event says changes_requested, the
        frontmatter's latest artifact reads approved -- the gate refuses."""
        mission = create_mission_fixture(tmp_path, mission_slug="034-verdict-seam")
        write_work_package(mission, WorkPackageSpec(lane="approved"))
        rr = ReviewResult(
            reviewer="reviewer-a",
            verdict="changes_requested",
            reference="feedback://034-verdict-seam/WP01/review-cycle-2.md",
        )
        _append_mission_events(mission, _in_review_exit_events(review_result=rr, target=Lane.APPROVED))
        artifact_dir = mission.tasks_dir / "WP01-regression-harness"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        _write_review_cycle_artifact(
            artifact_dir,
            wp_id="WP01",
            mission_slug=mission.mission_slug,
            cycle_number=2,
            verdict="approved",
        )

        findings = find_rejected_review_artifact_conflicts(mission.mission_dir)

        assert len(findings) == 1
        assert findings[0].wp_id == "WP01"
        assert findings[0].verdict == "changes_requested"

    def test_forced_null_review_result_yields_no_findings(self, tmp_path: Path) -> None:
        """T028's edge case, at the gate -- REPOINTED by WP05
        (verdict-seam-write-unification-01KZ9Q35, T028/FR-013/D-PLAN-8): a
        forced transition with no ``ReviewResult`` used to defer to the
        gate's (then-active) frontmatter-based check. That check is now
        retired outright: the pure-event gate never reads
        ``review-cycle-N.md`` frontmatter at all, and G2
        (contracts/verdict-authority-read.md) requires a damaged/absent
        event slot to read as "no block", never a fabricated rejection
        sourced from frontmatter. A rejected on-disk artifact is still
        written here to prove it is genuinely never consulted -- if it
        were, this test would fail the OTHER way (a spurious finding)."""
        mission = create_mission_fixture(tmp_path, mission_slug="034-verdict-seam")
        write_work_package(mission, WorkPackageSpec(lane="approved"))
        _append_mission_events(
            mission,
            _in_review_exit_events(review_result=None, target=Lane.APPROVED, force=True, reason="forced, no review"),
        )
        artifact_dir = mission.tasks_dir / "WP01-regression-harness"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        _write_review_cycle_artifact(
            artifact_dir,
            wp_id="WP01",
            mission_slug=mission.mission_slug,
            cycle_number=2,
            verdict="rejected",
        )

        findings = find_rejected_review_artifact_conflicts(mission.mission_dir)

        assert findings == [], (
            "G2: a damaged (slot-present, result=None) event-sourced verdict "
            "must never fall back to reading frontmatter -- fail-closed-safe "
            "means 'no block', not a fabricated rejection"
        )

    def test_absent_event_sourced_verdict_yields_no_findings(self, tmp_path: Path) -> None:
        """REPOINTED by WP05 (verdict-seam-write-unification-01KZ9Q35,
        T028/FR-013/D-PLAN-8): this pinned the pre-existing
        frontmatter-only fallback path (T027's slot-absent case). That
        fallback is now retired -- the pure-event gate never reads
        ``review-cycle-N.md`` frontmatter, so a WP with no ``review_result``
        ever emitted produces NO finding, regardless of what a stray
        on-disk artifact says (G2: absent means 'no block')."""
        mission = create_mission_fixture(tmp_path, mission_slug="034-verdict-seam")
        write_work_package(mission, WorkPackageSpec(lane="approved"))
        seed_status_event(
            mission.mission_dir,
            StatusEvent(
                event_id="01KQKV85APPROVED000000001",
                mission_slug=mission.mission_slug,
                mission_id=mission.mission_id,
                wp_id="WP01",
                from_lane=Lane.FOR_REVIEW,
                to_lane=Lane.APPROVED,
                at="2026-02-08T12:00:00Z",
                actor="reviewer-a",
                force=False,
                execution_mode="worktree",
            ),
        )
        artifact_dir = mission.tasks_dir / "WP01-regression-harness"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        _write_review_cycle_artifact(
            artifact_dir,
            wp_id="WP01",
            mission_slug=mission.mission_slug,
            cycle_number=2,
            verdict="rejected",
        )

        findings = find_rejected_review_artifact_conflicts(mission.mission_dir)

        assert findings == [], "G2: an absent event-sourced verdict must never fall back to reading frontmatter -- fail-closed-safe means 'no block'"

    def test_arbiter_override_clears_gate_over_changes_requested_review_result(self, tmp_path: Path) -> None:
        """T026's precedence rule, exercised at the gate: an arbiter override
        clears the gate over a ``review_result`` of ``changes_requested`` --
        without erasing that ``review_result`` value (``TestServedVerdictSlots`` above)."""
        mission = create_mission_fixture(tmp_path, mission_slug="034-verdict-seam")
        write_work_package(mission, WorkPackageSpec(lane="approved"))
        rr = ReviewResult(
            reviewer="reviewer-a",
            verdict="changes_requested",
            reference="feedback://034-verdict-seam/WP01/review-cycle-2.md",
        )
        _append_mission_events(mission, _in_review_exit_events(review_result=rr, target=Lane.APPROVED))
        override = ReviewOverride(at="2026-02-08T13:00:00Z", actor="arbiter-a", wp_id="WP01", reason="ship anyway")
        seed_status_events(
            mission.mission_dir,
            [
                InnerStateChanged(
                    event_id="01HXYZ000000000000000000C1",
                    wp_id="WP01",
                    at="2026-02-08T13:00:00Z",
                    actor="arbiter-a",
                    delta=WPInnerStateDelta(review=override),
                )
            ],
        )
        artifact_dir = mission.tasks_dir / "WP01-regression-harness"
        artifact_dir.mkdir(parents=True, exist_ok=True)
        _write_review_cycle_artifact(
            artifact_dir,
            wp_id="WP01",
            mission_slug=mission.mission_slug,
            cycle_number=2,
            verdict="rejected",
        )

        findings = find_rejected_review_artifact_conflicts(mission.mission_dir)

        assert findings == []
