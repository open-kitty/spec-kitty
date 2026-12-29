"""Lifecycle rows the retired envelope migration rewrote stay readable (#8095).

``migrate_lifecycle_envelope`` is removed. Where it ran, it rewrote every lifecycle row that
carried a ``project_uuid``, whatever its event type except ``ReviewerSelfApproval``, to a
14-key envelope with ``schema_version`` ``"3.0.0"`` and no ``aggregate_type``. Nothing rewrites such rows
back, so the obligation to read them outlives the migration. Whether any project holds them
is not known: at most a project that a 4.0.0 pre-release upgraded from below 3.2.6rc2.

The row shape below follows the output of the migration's own ``apply()`` on a Mission the
current release created, captured before the removal: the six added values are that row's.
``lamport_clock`` is ``None`` there; an earlier build of the migration wrote ``0`` instead, so
both values exist on disk and the readable-row tests run over both. The tests feed the row to
the readers of local rows that judge a ``MissionCreated`` row: the snapshot reducer and the
mission-state audit. (The resume probe no longer reads local rows: it reads the Mission's ledger.)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from specify_cli.audit.engine import run_audit
from specify_cli.audit.models import AuditOptions, Severity
from specify_cli.status import emit_status_transition, is_rewritten_lifecycle_envelope
from specify_cli.status.reducer import materialize
from tests._support.mission_definition import ensure_recorded_lifecycle

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_MISSION_ID = "01ABCDEF000000000000000000"
_SLUG = "rewritten-01ABCDEF"
_LOG = "status.events.jsonl"
_PROJECT_UUID = "aa8b49cc-24a1-4cd8-86b5-9edc331f57e2"


#: The two ``lamport_clock`` values the migration wrote over its lifetime.
_CLOCKS = pytest.mark.parametrize("clock", [None, 0], ids=["clock-none", "clock-zero"])


def _as_rewritten(row: dict[str, Any], clock: int | None = None) -> dict[str, Any]:
    """*row* as ``migrate_lifecycle_envelope`` wrote it: six keys added, ``aggregate_type`` dropped."""
    rewritten = {key: value for key, value in row.items() if key != "aggregate_type"}
    rewritten.update(
        schema_version="3.0.0",
        build_id="00f36fc0-f2e0-56c3-b6ec-9857337a93ec",
        causation_id=None,
        correlation_id=row["event_id"],
        data_tier=0,
        lamport_clock=clock,
        node_id="b805cd5cee74",
    )
    return rewritten


def _mission(repo_root: Path) -> Path:
    """A Mission with a ``MissionCreated`` row as releases before Events 13 wrote it, then one lane transition."""
    feature_dir = repo_root / "kitty-specs" / _SLUG
    feature_dir.mkdir(parents=True)
    ensure_recorded_lifecycle(feature_dir)
    meta = {
        "mission_id": _MISSION_ID,
        "mission_number": None,
        "slug": _SLUG,
        "mission_slug": _SLUG,
        "mission_type": "software-dev",
        "friendly_name": "Rewritten",
        "purpose_tldr": "Keep rewritten rows readable.",
        "purpose_context": "A Mission whose creation row a pre-release rewrote.",
        "target_branch": "main",
        "topology": "single_branch",
        "created_at": "2026-08-22T09:00:00+00:00",
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (feature_dir / "spec.md").write_text("# Mission Specification\n", encoding="utf-8")
    payload = {
        key: meta[key]
        for key in (
            "mission_slug",
            "mission_id",
            "mission_number",
            "mission_type",
            "friendly_name",
            "purpose_tldr",
            "purpose_context",
            "target_branch",
            "created_at",
        )
    }
    created = {
        "event_id": "01ABCDEF000000000000000001",
        "event_type": "MissionCreated",
        "aggregate_id": _MISSION_ID,
        "aggregate_type": "Mission",
        "schema_version": "5.0.0",
        "timestamp": meta["created_at"],
        "payload": {**payload, "wp_count": 0},
        "project_uuid": _PROJECT_UUID,
        "project_slug": "proj",
    }
    (feature_dir / _LOG).write_text(json.dumps(created, sort_keys=True) + "\n", encoding="utf-8")
    for lane in ("planned", "claimed"):
        emit_status_transition(feature_dir=feature_dir, mission_slug=_SLUG, wp_id="WP01", to_lane=lane, actor="claude")
    return feature_dir


def _rewrite_mission_created(feature_dir: Path, transform: Any = _as_rewritten) -> None:
    log = feature_dir / _LOG
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert sum(row.get("event_type") == "MissionCreated" for row in rows) == 1
    rows = [transform(row) if row.get("event_type") == "MissionCreated" else row for row in rows]
    log.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def test_only_the_shape_the_migration_wrote_counts_as_rewritten(tmp_path: Path) -> None:
    feature_dir = _mission(tmp_path)
    rows = [json.loads(line) for line in (feature_dir / _LOG).read_text(encoding="utf-8").splitlines()]
    created = next(row for row in rows if row.get("event_type") == "MissionCreated")
    transition = next(row for row in rows if "to_lane" in row)

    assert is_rewritten_lifecycle_envelope(_as_rewritten(created))
    assert is_rewritten_lifecycle_envelope(_as_rewritten(created, clock=0))
    assert not is_rewritten_lifecycle_envelope(created)
    assert not is_rewritten_lifecycle_envelope(transition)
    assert not is_rewritten_lifecycle_envelope({**_as_rewritten(created), "aggregate_type": "Mission"})
    assert not is_rewritten_lifecycle_envelope({**_as_rewritten(created), "schema_version": "4.0.0"})
    assert not is_rewritten_lifecycle_envelope({**_as_rewritten(created), "event_type": "SomethingElse"})
    assert not is_rewritten_lifecycle_envelope({**_as_rewritten(created), "event_type": "ReviewerSelfApproval"})
    assert not is_rewritten_lifecycle_envelope({**_as_rewritten(created), "project_uuid": None})
    assert not is_rewritten_lifecycle_envelope({key: value for key, value in _as_rewritten(created).items() if key != "node_id"})
    assert not is_rewritten_lifecycle_envelope({"event_type": "MissionCreated", "schema_version": "3.0.0"})


@_CLOCKS
def test_the_snapshot_is_the_same_with_a_rewritten_creation_row(tmp_path: Path, clock: int | None) -> None:
    feature_dir = _mission(tmp_path)
    before = materialize(feature_dir)

    _rewrite_mission_created(feature_dir, lambda row: _as_rewritten(row, clock))
    after = materialize(feature_dir)

    assert after.work_packages == before.work_packages
    assert after.work_packages["WP01"]["lane"] == "claimed"
    assert after.summary == before.summary


def _audit_findings(repo_root: Path) -> list[Any]:
    report = run_audit(AuditOptions(repo_root=repo_root))
    assert report.missions, "the audit must have scanned the Mission"
    return [finding for result in report.missions for finding in result.findings]


@_CLOCKS
def test_the_mission_state_audit_reads_a_rewritten_row_as_a_lifecycle_row(tmp_path: Path, clock: int | None) -> None:
    feature_dir = _mission(tmp_path)
    _rewrite_mission_created(feature_dir, lambda row: _as_rewritten(row, clock))

    findings = _audit_findings(tmp_path)

    assert "FORBIDDEN_KEY" not in {finding.code for finding in findings}, findings
    assert [finding for finding in findings if finding.severity <= Severity.WARNING] == []


def test_the_mission_state_audit_still_flags_a_row_that_only_lost_its_aggregate_type(tmp_path: Path) -> None:
    """A ``5.0.0`` row without ``aggregate_type`` is not the rewritten shape, so it keeps its finding."""
    feature_dir = _mission(tmp_path)
    _rewrite_mission_created(feature_dir, lambda row: {key: value for key, value in row.items() if key != "aggregate_type"})

    findings = _audit_findings(tmp_path)

    assert "FORBIDDEN_KEY" in {finding.code for finding in findings}, findings
