"""The review context never presents citations as undeclared when the Mission's definition is unreadable (#8389)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from specify_cli.requirement_mapping.text import Resolution
from specify_cli.review import context_inputs
from specify_cli.review.context_block import render_review_context
from tests._support.mission_definition import record_mission_type
from tests.review.test_context_block import _range

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_SPEC = "# Spec\n\n| FR-001 | Export | Operators can export the ledger as CSV. |\n"


def _mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    mission_dir = tmp_path / "kitty-specs" / "001-demo"
    mission_dir.mkdir(parents=True)
    (mission_dir / "spec.md").write_text(_SPEC, encoding="utf-8")
    record_mission_type(mission_dir, "software-dev")
    seam = SimpleNamespace(read_dir=lambda _kind: mission_dir)
    monkeypatch.setattr(context_inputs, "placement_seam", lambda *_a, **_k: seam)
    return mission_dir


def test_a_readable_definition_resolves_the_citation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _mission(tmp_path, monkeypatch)
    (cited,) = context_inputs.cited_requirements(tmp_path, "001-demo", ["FR-001"])
    assert cited.resolution is Resolution.DECLARED


def test_an_unreadable_definition_is_shown_on_every_citation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mission_dir = _mission(tmp_path, monkeypatch)
    (definition,) = (mission_dir / "mission-type").glob("*.mission-type.yaml")
    definition.write_text("id: [unterminated\n", encoding="utf-8")

    cited = context_inputs.cited_requirements(tmp_path, "001-demo", ["FR-001", "FR-002"])

    assert [item.resolution for item in cited] == [Resolution.DEFINITION_UNREADABLE, Resolution.DEFINITION_UNREADABLE]
    lines = render_review_context(_range(), cited)
    assert any("FR-001" in line and "recorded definition cannot be read" in line for line in lines)
    assert not any("not declared" in line for line in lines)
