"""Tests for the status validation engine.

Covers: validate_transition_legality, validate_done_evidence and ValidationResult.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.status.validate import (
    ValidationResult,
    validate_done_evidence,
    validate_transition_legality,
)
from tests._support.mission_definition import foundation_lifecycle
from tests._support.standing import pinned_work

#: The lifecycle a Mission's rows are legal under: the foundation one the pinned software-dev records.
LIFECYCLE = foundation_lifecycle()


pytestmark = [pytest.mark.fast]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_event(
    *,
    event_id: str = "01HXYZ0123456789ABCDEFGHJK",
    mission_slug: str = "034-test-feature",
    wp_id: str = "WP01",
    from_lane: str = "planned",
    to_lane: str = "claimed",
    at: str = "2026-02-08T12:00:00Z",
    actor: str = "claude-opus",
    force: bool = False,
    execution_mode: str = "worktree",
    reason: str | None = None,
    review_ref: str | None = None,
    evidence: dict | None = None,
    **extra,
) -> dict:
    """Build a valid event dict with optional overrides."""
    event: dict = {
        "event_id": event_id,
        "mission_slug": mission_slug,
        "wp_id": wp_id,
        "from_lane": from_lane,
        "to_lane": to_lane,
        "at": at,
        "actor": actor,
        "force": force,
        "execution_mode": execution_mode,
    }
    if reason is not None:
        event["reason"] = reason
    if review_ref is not None:
        event["review_ref"] = review_ref
    if evidence is not None:
        event["evidence"] = evidence
    event.update(extra)
    return event


def _make_done_evidence(
    reviewer: str = "reviewer-1",
    verdict: str = "approved",
    reference: str = "ref-001",
) -> dict:
    return {
        "review": {
            "reviewer": reviewer,
            "verdict": verdict,
            "reference": reference,
        }
    }


# ---------------------------------------------------------------------------
# ValidationResult
# ---------------------------------------------------------------------------


class TestValidationResult:
    def test_empty_result_passes(self):
        r = ValidationResult()
        assert r.passed is True
        assert r.errors == []
        assert r.warnings == []

    def test_with_errors_fails(self):
        r = ValidationResult(errors=["something bad"])
        assert r.passed is False

    def test_with_only_warnings_passes(self):
        r = ValidationResult(warnings=["minor issue"])
        assert r.passed is True

    def test_phase_source_default(self):
        r = ValidationResult()
        assert r.phase_source == ""


# ---------------------------------------------------------------------------
# validate_transition_legality
# ---------------------------------------------------------------------------


class TestValidateTransitionLegality:
    def test_all_legal_transitions(self):
        """Legal transitions should produce zero findings.

        Every edge of the foundation lifecycle the Mission records, plus the
        ``genesis`` seed into its initial state.
        """
        legal_pairs = sorted({*LIFECYCLE.edges, ("genesis", LIFECYCLE.initial)})
        events = [
            _make_event(
                event_id=f"01HXYZ012345678{i:09d}ABCDE",
                from_lane=f,
                to_lane=t,
                at=f"2026-02-{8 + i // 24:02d}T{i % 24:02d}:00:00Z",
            )
            for i, (f, t) in enumerate(legal_pairs)
        ]
        findings = validate_transition_legality(events, LIFECYCLE)
        assert findings == []

    def test_illegal_transition(self):
        """planned -> done is not a legal transition."""
        events = [
            _make_event(from_lane="planned", to_lane="done"),
        ]
        findings = validate_transition_legality(events, LIFECYCLE)
        assert len(findings) == 1
        assert "illegal transition planned -> done" in findings[0]

    def test_forced_illegal_transition_not_flagged(self):
        """Force bypasses transition legality check."""
        events = [
            _make_event(
                from_lane="planned",
                to_lane="done",
                force=True,
                reason="emergency",
            ),
        ]
        findings = validate_transition_legality(events, LIFECYCLE)
        assert findings == []

    def test_missing_lanes_skipped(self):
        """Events with missing lane fields are skipped (the write service refuses such rows)."""
        events = [{"event_id": "01HXYZ0123456789ABCDEFGHJK"}]
        findings = validate_transition_legality(events, LIFECYCLE)
        assert findings == []


# ---------------------------------------------------------------------------
# validate_done_evidence
# ---------------------------------------------------------------------------


class TestValidateDoneEvidence:
    def test_done_with_full_evidence(self):
        evidence = _make_done_evidence()
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence=evidence,
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert findings == []

    def test_done_without_evidence_not_forced(self):
        events = [
            _make_event(from_lane="for_review", to_lane="done"),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert len(findings) == 1
        assert "done without evidence (not forced)" in findings[0]

    def test_done_with_force_no_evidence(self):
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                force=True,
                reason="emergency close",
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert findings == []

    def test_done_evidence_missing_reviewer(self):
        evidence = {
            "review": {
                "verdict": "approved",
                "reference": "ref-001",
            }
        }
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence=evidence,
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert any("missing reviewer identity" in f for f in findings)

    def test_done_evidence_missing_verdict(self):
        evidence = {
            "review": {
                "reviewer": "reviewer-1",
                "reference": "ref-001",
            }
        }
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence=evidence,
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert any("missing verdict" in f for f in findings)

    def test_done_evidence_missing_reference(self):
        evidence = {
            "review": {
                "reviewer": "reviewer-1",
                "verdict": "approved",
            }
        }
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence=evidence,
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert any("missing approval reference" in f for f in findings)

    def test_done_evidence_missing_review_section(self):
        evidence = {"repos": []}
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence=evidence,
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert any("missing review section" in f for f in findings)

    def test_done_evidence_not_a_dict(self):
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence="just-a-string",
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert any("not a dict" in f for f in findings)

    def test_non_done_events_skipped(self):
        """Events not transitioning to done are ignored."""
        events = [
            _make_event(from_lane="planned", to_lane="claimed"),
            _make_event(from_lane="claimed", to_lane="in_progress"),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert findings == []

    def test_done_evidence_with_extra_fields(self):
        """Extra fields in evidence should not cause findings."""
        evidence = _make_done_evidence()
        evidence["custom_field"] = "extra"
        events = [
            _make_event(
                from_lane="for_review",
                to_lane="done",
                evidence=evidence,
            ),
        ]
        findings = validate_done_evidence(events, pinned_work())
        assert findings == []
