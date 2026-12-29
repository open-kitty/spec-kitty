"""WP03 (accept-path-convention-override-01M14P41) T014: coverage for the
#3785 optional-artifact SSOT fold.

``_missing_artifacts`` used to derive its optional-artifact set from a hardcoded
list that had drifted from the mission's declared ``artifacts.optional`` -- it
omitted software-dev's ``checklists/`` (FR-006, User Story 3). The fold makes the
set config-driven via :meth:`Mission.get_optional_artifacts`, and a load-bearing
guard (C-009) for an artifacts-less config so the #3783 regression (a
``SimpleNamespace`` mission with no ``artifacts`` attribute) never raises
``AttributeError``. The hardcoded fallback list is removed (Operator answer,
21 December 2026): a Mission with no recorded definition is refused instead.

Tests here pin, with dict/set-equality assertions:

* The optional set is derived from the Mission's recorded definition (its
  non-blocking mission-level outputs) and INCLUDES ``checklists/`` when the
  definition declares it (the token the old hardcoded list dropped).
* (Retired 2026-12-28, operator ruling; ``tests/architectural/data/removed_tests.json``:
  the end-to-end ``contracts`` severity case, since Open Packs v0.6.0 declares
  ``contracts/`` as no deliverable; ``test_declared_deliverable_blocks_accept.py``
  carries the surviving guarantee.)
* An artifacts-less mission stub declares no optional artifact, with no ``AttributeError``.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from specify_cli.acceptance import (
    _missing_artifacts,
    _optional_artifact_tokens,
)
from specify_cli.acceptance.recorded_conventions import RecordedMission, recorded_mission
from tests._support.mission_definition import pinned_with_outputs, record_mission_type

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

# The software-dev definition as recorded, declaring ``contracts/`` and ``checklists/``
# besides the pinned definition's own non-blocking outputs. The optional set is the
# SSOT the fold reads from; ``checklists/`` is absent from the historical fallback.
_DECLARED_OPTIONAL = ("contracts/", "checklists/")
_EXPECTED_SOFTWARE_DEV_OPTIONAL = {
    "research.md",
    "gap-analysis.md",
    "quickstart.md",
    "data-model.md",
    "lint-report.json",
    "contracts/",
    "checklists/",
}


def _recorded_software_dev(tmp_path: Path) -> RecordedMission:
    mission_dir = tmp_path / "recorded"
    mission_dir.mkdir()
    source = pinned_with_outputs(tmp_path / "definition", "software-dev", _DECLARED_OPTIONAL)
    record_mission_type(mission_dir, source=source)
    mission = recorded_mission(mission_dir)
    assert mission is not None
    return mission


# ---------------------------------------------------------------------------
# T013: config-driven optional set (now includes checklists/)
# ---------------------------------------------------------------------------


def test_optional_tokens_derived_from_mission_include_checklists(tmp_path: Path) -> None:
    """FR-006: the optional set comes from the recorded definition and carries
    ``checklists/`` -- the token the drifted hardcoded list omitted."""
    mission = _recorded_software_dev(tmp_path)

    tokens = set(_optional_artifact_tokens(mission))

    assert tokens == _EXPECTED_SOFTWARE_DEV_OPTIONAL
    # Regression pin: the fold's whole point is that ``checklists/`` is now considered.
    assert "checklists/" in tokens


def test_missing_artifacts_reports_checklists_from_config(tmp_path: Path) -> None:
    """``_missing_artifacts`` flags a mission-declared optional (``checklists/``)
    that is absent on disk -- proof the set is config-driven end to end.

    ``Path`` trailing-slash normalization maps the ``checklists/`` /
    ``contracts/`` tokens to their bare relative strings.
    """
    mission = _recorded_software_dev(tmp_path)
    feature_dir = tmp_path / "feature"
    feature_dir.mkdir()
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / name).write_text("done\n")

    _missing_required, missing_optional = _missing_artifacts(feature_dir, mission)

    assert set(missing_optional) == {
        "research.md",
        "gap-analysis.md",
        "quickstart.md",
        "data-model.md",
        "lint-report.json",
        "contracts",
        "checklists",
    }


# ---------------------------------------------------------------------------
# C-003: contracts/ severity (blocking) is unchanged, end-to-end
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# C-009: an artifacts-less mission (no AttributeError, and no manufactured list)
# ---------------------------------------------------------------------------


def test_artifacts_less_mission_declares_no_optional_artifact() -> None:
    """C-009: a mission whose ``config`` has no ``artifacts`` attribute -- the
    #3783 ``SimpleNamespace`` stub -- declares no optional artifact, without
    raising ``AttributeError``; Core adds none of its own.
    """
    stub = SimpleNamespace(
        name="Software Dev Kitty",
        config=SimpleNamespace(paths={"workspace": "src", "tests": "tests", "deliverables": "contracts"}),
    )

    assert _optional_artifact_tokens(stub) == []
