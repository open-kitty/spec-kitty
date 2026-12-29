"""Classifier for status.json mission artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from ..detectors import detect_legacy_keys
from ..models import MissionFinding, Severity
from ..shape_registry import check_unknown_keys
from ._details import format_exception_detail


def classify_status_json(mission_dir: Path) -> list[MissionFinding]:
    """Classify a stored status.json for legacy and unknown keys.

    Nothing writes ``status.json`` any more: a copy is the archive of an earlier release, so it is
    not compared with the current status.

    Args:
        mission_dir: Path to the mission directory.

    Returns:
        A list of :class:`~specify_cli.audit.models.MissionFinding` objects.
        Never raises — all exceptions become findings.
    """
    path = mission_dir / "status.json"
    if not path.exists():
        return []

    findings: list[MissionFinding] = []

    try:
        raw_text = path.read_text(encoding="utf-8")
        obj = json.loads(raw_text)
    except OSError as exc:
        return [
            MissionFinding(
                code="CORRUPT_JSON",
                severity=Severity.ERROR,
                artifact_path="status.json",
                detail=f"could not read file: {format_exception_detail(exc)}",
            )
        ]
    except json.JSONDecodeError as exc:
        return [
            MissionFinding(
                code="CORRUPT_JSON",
                severity=Severity.ERROR,
                artifact_path="status.json",
                detail=f"JSON decode error: {exc.msg}",
            )
        ]

    if not isinstance(obj, dict):
        return [
            MissionFinding(
                code="CORRUPT_JSON",
                severity=Severity.ERROR,
                artifact_path="status.json",
                detail="top-level JSON value must be an object",
            )
        ]

    # Legacy key detection
    findings.extend(detect_legacy_keys(obj, "status.json"))

    # Unknown key detection
    findings.extend(check_unknown_keys("status.json", obj, "status.json"))

    return findings
