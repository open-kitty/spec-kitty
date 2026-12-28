"""Tests for the retrospective lifecycle rows (WP03 — T015) and the summary classifier (T017).

Covers:
- T015: the three Mission-level rows the emit helpers write (``contracts/mission-write``), as the
  command sent to the write seam (predetermined acknowledgements).
- T017: classify_mission_record — four states; the capture outcome is the newest row the read
  service serves (supplied by hand).

FR-016: No env-var mutation in this test file (the stubbed services' address is the fixture's).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.retrospective.lifecycle_events import (
    Actor,
    FailureCategory,
    emit_captured,
    emit_capture_failed,
    emit_skipped,
)
from specify_cli.retrospective.schema import (
    GenActor,
    GenEvidenceRef,
    GenFinding,
    GenProposal,
    GenProvenance,
    GenRetrospectiveRecord,
    RecordValidationError,
)
from specify_cli.retrospective.summary import classify_mission_record
from tests._support.events_stub import StubbedEvents
from tests._support.ledger_harness import PredeterminedLedger
from tests._support.retrospective_rows import history_item, seed_retro_mission, served_history, written_rows

pytestmark = [pytest.mark.unit, pytest.mark.fast]

# ---------------------------------------------------------------------------
# Test fixture helpers
# ---------------------------------------------------------------------------

MISSION_ID = "01KS049J4V9CSWBKJHTY2FB69H"
MISSION_SLUG = "test-lifecycle-events-01KS049J"
CAPTURED = "RetrospectiveCaptured"
CAPTURE_FAILED = "RetrospectiveCaptureFailed"

_RUNTIME_ACTOR = Actor(kind="runtime", id="spec-kitty-cli@3.2.0", display="spec-kitty runtime")
_HUMAN_ACTOR = Actor(kind="human", id="robert@example.com", display="Robert Douglass")

_POLICY_SOURCE = {
    "enabled": "<default>",
    "timing": "<default>",
    "failure_policy": "<default>",
}

_STRICT_POLICY_SOURCE = {
    "enabled": ".kittify/charter/charter.md:retrospective.enabled",
    "timing": ".kittify/charter/charter.md:retrospective.timing",
    "failure_policy": ".kittify/charter/charter.md:retrospective.failure_policy",
}

_CAPTURED_PAYLOAD = {
    "actor": {"kind": "runtime", "id": "spec-kitty-generator", "display": None},
    "evidence_ref_count": 0,
    "findings_status": "ran_no_findings",
    "generator_version": "1.0",
    "policy_source": dict(_POLICY_SOURCE),
    "proposal_count": 0,
    "provenance_kind": "runtime_post_completion",
    "record_path": f"kitty-specs/{MISSION_SLUG}/retrospective.yaml",
}
_FAILED_PAYLOAD = {
    "actor": {"kind": "runtime", "id": "spec-kitty-generator", "display": None},
    "attempted_provenance_kind": "runtime_post_completion",
    "failure_category": "generator_exception",
    "failure_message": "boom",
    "missing_artifacts": None,
    "policy_source": {},
    "remediation_hint": None,
}


def make_gen_record(
    *,
    findings_status: str = "ran_no_findings",
    provenance_kind: str = "runtime_post_completion",
    helped: list[GenFinding] | None = None,
    proposals: list[GenProposal] | None = None,
    evidence_refs: list[GenEvidenceRef] | None = None,
) -> GenRetrospectiveRecord:
    """Build a minimal valid GenRetrospectiveRecord for event emission tests."""
    return GenRetrospectiveRecord(
        schema_version=1,
        mission_id=MISSION_ID,
        mission_slug=MISSION_SLUG,
        mission_number=None,
        friendly_name="Test Lifecycle Events Mission",
        mission_type="software-dev",
        target_branch="main",
        created_at="2026-05-19T10:00:00+00:00",
        created_by=GenActor(kind="runtime", id="spec-kitty-cli@3.2.0"),
        provenance=GenProvenance(
            kind=provenance_kind,
            invoked_at="2026-05-19T10:00:00+00:00",
            policy_resolved_from=_POLICY_SOURCE,
        ),
        policy_source=dict(_POLICY_SOURCE),
        findings_status=findings_status,
        helped=helped or [],
        not_helpful=[],
        gaps=[],
        proposals=proposals or [],
        evidence_refs=evidence_refs or [],
        generator_version="1.0",
    )


@pytest.fixture
def mission(tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> Path:
    """A Mission in ``kitty-specs/<slug>`` that can carry Mission-level rows (its ledger was started by MissionCreated)."""
    predetermined_ledger.started(MISSION_ID)
    return seed_retro_mission(tmp_path / "kitty-specs" / MISSION_SLUG, MISSION_ID, MISSION_SLUG)


def _failed(
    repo_root: Path,
    *,
    failure_category: FailureCategory = "missing_artifacts",
    remediation_hint: str | None = "Run migrate normalize-lifecycle.",
    missing_artifacts: list[str] | None = None,
) -> str:
    return emit_capture_failed(
        MISSION_SLUG,
        repo_root,
        failure_category=failure_category,
        failure_message="Missing artifacts",
        remediation_hint=remediation_hint,
        policy_source=_POLICY_SOURCE,
        attempted_provenance_kind="runtime_post_completion",
        missing_artifacts=["kitty-specs/test/spec.md"] if missing_artifacts is None and failure_category == "missing_artifacts" else missing_artifacts,
        actor=_RUNTIME_ACTOR,
    )


def _skipped(repo_root: Path, reason: str) -> str:
    return emit_skipped(MISSION_SLUG, repo_root, skip_reason=reason, skip_reason_source="cli_flag", policy_source=_STRICT_POLICY_SOURCE, actor=_HUMAN_ACTOR)


# ---------------------------------------------------------------------------
# T015: the rows the emit helpers write
# ---------------------------------------------------------------------------


class TestEmitCaptured:
    def test_emit_captured_writes_one_captured_row(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """emit_captured sends one RetrospectiveCaptured row for the Mission, its payload drawn from the record."""
        record = make_gen_record(
            findings_status="has_findings",
            helped=[GenFinding(id="h-001", category="process", summary="A finding")],
        )

        event_id = emit_captured(record, tmp_path, provenance_kind="runtime_post_completion", actor=_RUNTIME_ACTOR)

        (row,) = written_rows(predetermined_ledger)
        assert len(event_id) == 26
        assert (row.event_type, row.mission_id) == (CAPTURED, MISSION_ID)
        assert row.definition.actual_instance.definition_ref == "software-dev"
        payload = row.payload
        assert payload.findings_status == "has_findings"
        assert payload.provenance_kind == "runtime_post_completion"
        assert payload.generator_version == "1.0"
        assert payload.policy_source == _POLICY_SOURCE
        assert (payload.proposal_count, payload.evidence_ref_count) == (0, 0)
        assert (payload.actor.kind, payload.actor.id, payload.actor.display) == ("runtime", "spec-kitty-cli@3.2.0", "spec-kitty runtime")
        assert predetermined_ledger.writes[0][2].context.actor == "spec-kitty-cli@3.2.0"

    def test_emit_captured_record_path_is_repository_relative(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """#5868: record_path is repository-relative POSIX, never an absolute host path."""
        emit_captured(make_gen_record(), tmp_path, provenance_kind="explicit_create", actor=_RUNTIME_ACTOR)

        record_path = written_rows(predetermined_ledger)[0].payload.record_path
        assert record_path == f"kitty-specs/{MISSION_SLUG}/retrospective.yaml"
        assert str(tmp_path) not in record_path

    def test_emit_captured_rejects_synthesize_fabricate_with_findings(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """emit_captured rejects synthesize_fabricate + has_findings (defense-in-depth); nothing is sent."""
        record = make_gen_record(
            findings_status="has_findings",
            helped=[GenFinding(id="h-001", category="process", summary="A finding")],
        )

        with pytest.raises(RecordValidationError) as exc_info:
            emit_captured(record, tmp_path, provenance_kind="synthesize_fabricate", actor=_RUNTIME_ACTOR)
        assert "synthesize_fabricate" in str(exc_info.value)
        assert predetermined_ledger.writes == []

    def test_emit_captured_synthesize_fabricate_ran_no_findings_ok(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """emit_captured accepts synthesize_fabricate + ran_no_findings."""
        emit_captured(make_gen_record(findings_status="ran_no_findings"), tmp_path, provenance_kind="synthesize_fabricate", actor=_RUNTIME_ACTOR)

        assert written_rows(predetermined_ledger)[0].payload.provenance_kind == "synthesize_fabricate"

    def test_each_emit_is_its_own_write(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """Two captures are two logical writes, each with its own Idempotency-Key."""
        record = make_gen_record()
        emit_captured(record, tmp_path, provenance_kind="explicit_create", actor=_RUNTIME_ACTOR)
        emit_captured(record, tmp_path, provenance_kind="backfill", actor=_RUNTIME_ACTOR)

        keys = [key for _what, _mid, _request, key in predetermined_ledger.writes]
        assert len(keys) == 2
        assert len(set(keys)) == 2
        assert all(str(key).startswith(f"{MISSION_ID}:") for key in keys)


class TestEmitCaptureFailed:
    def test_emit_capture_failed_writes_one_failed_row(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """emit_capture_failed sends one RetrospectiveCaptureFailed row with the failure as given."""
        _failed(tmp_path)

        (row,) = written_rows(predetermined_ledger)
        assert (row.event_type, row.mission_id) == (CAPTURE_FAILED, MISSION_ID)
        assert row.payload.failure_category == "missing_artifacts"
        assert row.payload.failure_message == "Missing artifacts"
        assert row.payload.missing_artifacts == ["kitty-specs/test/spec.md"]
        assert row.payload.attempted_provenance_kind == "runtime_post_completion"

    def test_emit_capture_failed_remediation_hint_can_be_none(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """emit_capture_failed accepts None remediation_hint."""
        _failed(tmp_path, failure_category="other", remediation_hint=None, missing_artifacts=None)

        assert written_rows(predetermined_ledger)[0].payload.remediation_hint is None


class TestEmitSkipped:
    def test_emit_skipped_writes_one_skipped_row(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """emit_skipped sends one RetrospectiveSkipped row; the bypassed provenance is always the strict gate."""
        _skipped(tmp_path, "Strict gate blocking; will author post-merge.")

        (row,) = written_rows(predetermined_ledger)
        assert (row.event_type, row.mission_id) == ("RetrospectiveSkipped", MISSION_ID)
        assert row.payload.skip_reason == "Strict gate blocking; will author post-merge."
        assert row.payload.bypassed_provenance_kind == "runtime_strict_gate"
        assert row.payload.would_have_attempted is True

    @pytest.mark.parametrize("reason", ["", "   "], ids=["empty", "whitespace"])
    def test_emit_skipped_without_a_reason_raises(self, tmp_path: Path, mission: Path, predetermined_ledger: PredeterminedLedger, reason: str) -> None:
        """emit_skipped refuses an empty or whitespace-only skip_reason; nothing is sent."""
        with pytest.raises(ValueError, match="skip_reason MUST be non-empty"):
            _skipped(tmp_path, reason)
        assert predetermined_ledger.writes == []


# ---------------------------------------------------------------------------
# T017: classify_mission_record
# ---------------------------------------------------------------------------


class TestClassifyMissionRecord:
    def _make_gen_record_yaml(
        self,
        tmp_path: Path,
        mission_id: str,
        findings_status: str,
    ) -> Path:
        """Write a minimal GenRetrospectiveRecord YAML to tmp_path/retrospective.yaml."""
        record_dir = tmp_path
        record_dir.mkdir(parents=True, exist_ok=True)
        retro_path = record_dir / "retrospective.yaml"

        content = {
            "schema_version": 1,
            "mission_id": mission_id,
            "mission_slug": "test-classify",
            "mission_number": None,
            "friendly_name": "Test",
            "mission_type": "software-dev",
            "target_branch": "main",
            "created_at": "2026-05-19T10:00:00+00:00",
            "created_by": {"kind": "runtime", "id": "spec-kitty", "display": None},
            "provenance": {
                "kind": "runtime_post_completion",
                "invoked_at": "2026-05-19T10:00:00+00:00",
                "policy_resolved_from": {},
                "command": None,
            },
            "policy_source": {"enabled": "<default>"},
            "findings_status": findings_status,
            "helped": [],
            "not_helpful": [],
            "gaps": [],
            "proposals": [],
            "evidence_refs": [],
            "generator_version": "1.0",
            "provenance_history": [],
        }

        import yaml as _yaml  # stdlib yaml for simple dict write

        try:
            retro_path.write_text(_yaml.dump(content), encoding="utf-8")
        except ImportError:
            # Fall back to ruamel
            from ruamel.yaml import YAML
            import io

            y = YAML()
            buf = io.StringIO()
            y.dump(content, buf)
            retro_path.write_text(buf.getvalue(), encoding="utf-8")
        return record_dir

    def test_classify_has_findings(self, tmp_path: Path) -> None:
        """Record with findings_status=has_findings → 'has_findings'."""
        feature_dir = self._make_gen_record_yaml(tmp_path, MISSION_ID, "has_findings")
        result = classify_mission_record(feature_dir, repo_root=tmp_path)
        assert result == "has_findings"

    def test_classify_ran_no_findings(self, tmp_path: Path) -> None:
        """Record with findings_status=ran_no_findings → 'ran_no_findings'."""
        feature_dir = self._make_gen_record_yaml(tmp_path, MISSION_ID, "ran_no_findings")
        result = classify_mission_record(feature_dir, repo_root=tmp_path)
        assert result == "ran_no_findings"

    def test_classify_missing_without_a_mission_id(self, tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """No record + no mission_id (no ledger to ask) → 'missing'."""
        feature_dir = tmp_path / "empty"
        feature_dir.mkdir()
        assert classify_mission_record(feature_dir, repo_root=tmp_path) == "missing"

    def test_classify_missing_when_the_service_holds_no_ledger(self, tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """No record + MISSION_LEDGER_NOT_FOUND → 'missing' (a Mission that never recorded a row)."""
        feature_dir = seed_retro_mission(tmp_path / "no-ledger", MISSION_ID)
        assert classify_mission_record(feature_dir, repo_root=tmp_path) == "missing"

    def test_classify_missing_when_the_newest_outcome_is_captured(self, tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """No record + the newest served capture outcome is a RetrospectiveCaptured → 'missing' (the record was cleaned up)."""
        feature_dir = seed_retro_mission(tmp_path / "with-captured", MISSION_ID)
        predetermined_ledger.serve("mission_history", MISSION_ID, served_history(history_item(CAPTURED, MISSION_ID, _CAPTURED_PAYLOAD)))
        assert classify_mission_record(feature_dir, repo_root=tmp_path) == "missing"

    def test_classify_failed_when_the_newest_outcome_is_a_failure(self, tmp_path: Path, predetermined_ledger: PredeterminedLedger) -> None:
        """No record + the newest served capture outcome is a RetrospectiveCaptureFailed → 'failed'."""
        feature_dir = seed_retro_mission(tmp_path / "with-failed", MISSION_ID)
        predetermined_ledger.serve("mission_history", MISSION_ID, served_history(history_item(CAPTURE_FAILED, MISSION_ID, _FAILED_PAYLOAD)))
        assert classify_mission_record(feature_dir, repo_root=tmp_path) == "failed"

    def test_classify_asks_for_the_newest_capture_outcome(self, tmp_path: Path, stubbed_events: StubbedEvents) -> None:
        """The read Core sends: the Mission's history of the two capture-outcome types, newest first."""
        feature_dir = seed_retro_mission(tmp_path / "asked", MISSION_ID)
        path = f"/missions/{MISSION_ID}/history?eventType={CAPTURED}&eventType={CAPTURE_FAILED}&order=desc&limit=500"
        stubbed_events.read.serve(
            path, {"missionId": MISSION_ID, "anomalies": [], "next": None, "rows": [history_item(CAPTURE_FAILED, MISSION_ID, _FAILED_PAYLOAD)]}
        )

        assert classify_mission_record(feature_dir, repo_root=tmp_path) == "failed"
        assert [r.path for r in stubbed_events.read.requests] == [f"/api/v1{path}"]

    def test_classify_record_with_unknown_findings_status_falls_back_to_has_findings(self, tmp_path: Path) -> None:
        """Record with unrecognized findings_status falls through to 'has_findings'."""
        feature_dir = tmp_path / "unknown-status"
        feature_dir.mkdir()
        retro_path = feature_dir / "retrospective.yaml"
        # findings_status has an unrecognized value → GenRecord path falls through,
        # Pydantic path also fails → conservatively returns "has_findings".
        retro_path.write_text(
            "findings_status: unknown_value\nschema_version: 1\n",
            encoding="utf-8",
        )
        result = classify_mission_record(feature_dir, repo_root=tmp_path)
        # Falls through to conservative "has_findings" return.
        assert result == "has_findings"

    def test_classify_unreadable_record_file_returns_has_findings(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """When record file exists but read raises, returns 'has_findings' conservatively."""
        feature_dir = tmp_path / "unreadable"
        feature_dir.mkdir()
        retro_path = feature_dir / "retrospective.yaml"
        retro_path.write_text("schema_version: 1\n", encoding="utf-8")

        original_read_text = Path.read_text

        def failing_read_text(self: Path, *args: object, **kwargs: object) -> str:
            if self.name == "retrospective.yaml":
                raise OSError("Simulated unreadable")
            return original_read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", failing_read_text)
        result = classify_mission_record(feature_dir, repo_root=tmp_path)
        # Both YAML and Pydantic fallback fail → "has_findings" conservative.
        assert result == "has_findings"

    def test_classify_pydantic_fallback_completed_with_findings(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Pydantic fallback: non-dict YAML + completed record with findings → 'has_findings'."""
        feature_dir = tmp_path / "pydantic-fallback-findings"
        feature_dir.mkdir()
        retro_path = feature_dir / "retrospective.yaml"
        # Write YAML that is a list (not a dict) — first try falls through since not isinstance(raw, dict).
        retro_path.write_text("- status: completed\n", encoding="utf-8")

        # Mock read_record and the Pydantic record object.
        from unittest.mock import MagicMock
        import specify_cli.retrospective.summary as _summary_mod

        mock_record = MagicMock()
        mock_record.status = "completed"
        mock_record.helped = [MagicMock()]
        mock_record.not_helpful = []
        mock_record.gaps = []
        mock_record.proposals = []
        monkeypatch.setattr(_summary_mod, "read_record", lambda _path: mock_record)

        result = classify_mission_record(feature_dir, repo_root=tmp_path)
        assert result == "has_findings"

    def test_classify_pydantic_fallback_completed_no_findings(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Pydantic fallback: non-dict YAML + completed record with no findings → 'ran_no_findings'."""
        feature_dir = tmp_path / "pydantic-fallback-empty"
        feature_dir.mkdir()
        retro_path = feature_dir / "retrospective.yaml"
        retro_path.write_text("- status: completed\n", encoding="utf-8")

        from unittest.mock import MagicMock
        import specify_cli.retrospective.summary as _summary_mod

        mock_record = MagicMock()
        mock_record.status = "completed"
        mock_record.helped = []
        mock_record.not_helpful = []
        mock_record.gaps = []
        mock_record.proposals = []
        monkeypatch.setattr(_summary_mod, "read_record", lambda _path: mock_record)

        result = classify_mission_record(feature_dir, repo_root=tmp_path)
        assert result == "ran_no_findings"


# ---------------------------------------------------------------------------
# Edge-case tests for lifecycle_events branch coverage (FR-021)
# ---------------------------------------------------------------------------


class TestLifecycleEventsEdgeCases:
    """Branch-coverage tests for the emit helpers."""

    def test_emit_captured_empty_mission_slug_raises(self, tmp_path: Path) -> None:
        """emit_captured with empty mission_slug raises ValueError."""
        import dataclasses

        record = make_gen_record()
        bad_record = dataclasses.replace(record, mission_slug="")
        with pytest.raises(ValueError, match="mission_slug must be non-empty"):
            emit_captured(
                bad_record,
                tmp_path,
                provenance_kind="runtime_post_completion",
                actor=_RUNTIME_ACTOR,
            )

    def test_emit_capture_failed_empty_mission_slug_raises(self, tmp_path: Path) -> None:
        """emit_capture_failed with empty mission_slug raises ValueError."""
        with pytest.raises(ValueError, match="mission_slug must be non-empty"):
            emit_capture_failed(
                "",  # empty mission_slug
                tmp_path,
                failure_category="other",
                failure_message="test error",
                remediation_hint=None,
                policy_source={},
                attempted_provenance_kind="runtime_post_completion",
                missing_artifacts=None,
                actor=_RUNTIME_ACTOR,
            )

    def test_emit_skipped_empty_mission_slug_raises(self, tmp_path: Path) -> None:
        """emit_skipped with empty mission_slug raises ValueError."""
        with pytest.raises(ValueError, match="mission_slug must be non-empty"):
            emit_skipped(
                "",  # empty mission_slug
                tmp_path,
                skip_reason="Test reason.",
                skip_reason_source="cli_flag",
                policy_source={},
                actor=_RUNTIME_ACTOR,
            )


# ---------------------------------------------------------------------------
# Coverage tests for summary.py helper functions (pre-WP03 uncovered paths)
# ---------------------------------------------------------------------------


class TestSummaryHelperEdgeCases:
    """Edge-case coverage for pre-WP03 helper functions in summary.py."""

    def test_is_legacy_naive_datetime_gets_utc_added(self) -> None:
        """_is_legacy handles a naive datetime string (no tz info) without error."""
        from specify_cli.retrospective.summary import _is_legacy

        # A clearly old date — naive datetime → gets UTC added → should be legacy.
        result = _is_legacy("2025-01-01T00:00:00")
        assert result is True

    def test_is_legacy_invalid_string_returns_false(self) -> None:
        """_is_legacy returns False on an unparseable datetime string."""
        from specify_cli.retrospective.summary import _is_legacy

        result = _is_legacy("not-a-date")
        assert result is False

    def test_mission_is_in_flight_no_meta_json(self, tmp_path: Path) -> None:
        """_mission_is_in_flight returns False if meta.json doesn't exist."""
        from specify_cli.retrospective.summary import _mission_is_in_flight

        result = _mission_is_in_flight(tmp_path / "no-such-dir")
        assert result is False

    def test_mission_is_in_flight_in_progress_status(self, tmp_path: Path) -> None:
        """_mission_is_in_flight returns True when status is non-terminal."""
        from specify_cli.retrospective.summary import _mission_is_in_flight

        mission_dir = tmp_path / "mission"
        mission_dir.mkdir()
        (mission_dir / "meta.json").write_text('{"status": "in_progress"}', encoding="utf-8")
        result = _mission_is_in_flight(mission_dir)
        assert result is True

    def test_mission_is_in_flight_exception_returns_false(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """_mission_is_in_flight returns False on json.loads error."""
        from specify_cli.retrospective.summary import _mission_is_in_flight

        mission_dir = tmp_path / "bad-json-mission"
        mission_dir.mkdir()
        (mission_dir / "meta.json").write_text("not valid json !!!", encoding="utf-8")
        result = _mission_is_in_flight(mission_dir)
        assert result is False

    def test_read_proposal_events_empty_slug_returns_zeros(self, tmp_path: Path) -> None:
        """_read_proposal_events with empty mission_slug returns (0, 0, 0)."""
        from specify_cli.retrospective.summary import _read_proposal_events

        result = _read_proposal_events(tmp_path, "")
        assert result == (0, 0, 0)

    def test_read_proposal_events_no_events_file_returns_zeros(self, tmp_path: Path) -> None:
        """_read_proposal_events with no events file returns (0, 0, 0)."""
        from specify_cli.retrospective.summary import _read_proposal_events

        result = _read_proposal_events(tmp_path, "no-such-mission")
        assert result == (0, 0, 0)

    def test_read_proposal_events_counts_events(self, tmp_path: Path) -> None:
        """_read_proposal_events counts proposal events correctly."""
        from specify_cli.retrospective.summary import _read_proposal_events

        mission_slug = "test-mission-prop"
        feature_dir = tmp_path / "kitty-specs" / mission_slug
        feature_dir.mkdir(parents=True)
        events_path = feature_dir / "status.events.jsonl"
        events_path.write_text(
            '{"event_name": "retrospective.proposal.generated"}\n'
            '{"event_name": "retrospective.proposal.generated"}\n'
            '{"event_name": "retrospective.proposal.applied"}\n'
            '{"event_name": "retrospective.proposal.rejected"}\n'
            "bad json\n"
            "\n",
            encoding="utf-8",
        )
        gen, app, rej = _read_proposal_events(tmp_path, mission_slug)
        assert gen == 2
        assert app == 1
        assert rej == 1
