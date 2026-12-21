"""FR-005/NFR-002 -> fail-closed (#3831): ``mission current`` never substitutes a definition.

The warn-and-substitute-to-``software-dev`` fallback this module first pinned
was removed on purpose (#3831). Since FR-003 a Mission carries the definition
recorded in it at create (``kitty-specs/<mission>/mission-type/``), so
``mission current`` reads that, and nothing else:

* a Mission that recorded no definition fails closed (exit 1) with a visible
  error, never a silent ``software-dev`` panel, deterministically across repeats;
* a recorded definition that cannot be read fails closed with its own error;
* a recorded definition is shown with no warning (the non-vacuity direction).

These drive the real entry point through :class:`typer.testing.CliRunner`; only
the project-root lookup is patched.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner, Result

from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME
from specify_cli.cli.commands.mission_type import app as mission_type_app
from tests._support.mission_definition import record_mission_type

pytestmark = [pytest.mark.unit, pytest.mark.fast]

runner = CliRunner()


def _invoke_current(tmp_path: Path, mission_slug: str) -> Result:
    with patch(
        "specify_cli.cli.commands.mission_type.get_project_root_or_exit",
        return_value=tmp_path,
    ):
        return runner.invoke(mission_type_app, ["current", "--mission", mission_slug])


class TestFailsClosed:
    """No recorded definition, or an unreadable one, is a loud error, never a substitution."""

    def test_unrecorded_definition_fails_closed_deterministically(self, tmp_path: Path) -> None:
        mission_slug = "999-no-recorded-definition"
        (tmp_path / "kitty-specs" / mission_slug).mkdir(parents=True)

        for _ in range(2):
            result = _invoke_current(tmp_path, mission_slug)
            assert result.exit_code == 1, result.output
            assert "records no mission-type definition" in result.output
            assert "Active Mission" not in result.output

    def test_unreadable_recorded_definition_fails_closed(self, tmp_path: Path) -> None:
        mission_slug = "999-unreadable-definition"
        feature_dir = tmp_path / "kitty-specs" / mission_slug
        feature_dir.mkdir(parents=True)
        record_mission_type(feature_dir)
        for definition_file in (feature_dir / FROZEN_DEFINITION_DIRNAME).glob("*.mission-type.yaml"):
            definition_file.write_text("id: [unterminated\n", encoding="utf-8")

        result = _invoke_current(tmp_path, mission_slug)

        assert result.exit_code == 1, result.output
        assert "Failed to read the Mission's recorded definition" in result.output
        assert "Active Mission" not in result.output


class TestRecordedDefinitionShown:
    """Non-vacuity: the error is absent when the Mission recorded a readable definition."""

    @pytest.mark.parametrize("mission_type", ["software-dev", "research"])
    def test_recorded_definition_prints_no_warning(self, tmp_path: Path, mission_type: str) -> None:
        mission_slug = f"999-recorded-{mission_type}"
        feature_dir = tmp_path / "kitty-specs" / mission_slug
        feature_dir.mkdir(parents=True)
        record_mission_type(feature_dir, mission_type)

        result = _invoke_current(tmp_path, mission_slug)

        assert result.exit_code == 0, result.output
        assert "Active Mission" in result.output
        assert mission_type in result.output
        assert "Warning" not in result.output
        assert "Error" not in result.output
