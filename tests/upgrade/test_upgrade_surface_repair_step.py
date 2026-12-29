"""``spec-kitty upgrade`` has exactly one surface-repair path: the prepared one.

The real ``upgrade`` command is driven in-process through ``CliRunner``, with a counter
around the live apply seam, to pin when the surface repair is applied and when it is
skipped: applied after a successful preparation on a real run; skipped when preparation
raises, on a dry run, and after a failed migration. What each of those runs reports is a
row of the outcome matrix in ``test_upgrade_outcome_rendering.py``.
"""

from __future__ import annotations

import contextlib
import shutil
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from specify_cli import app as root_app
from specify_cli.cli.commands import upgrade as upgrade_module

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


_test_app = typer.Typer(add_completion=False)
_test_app.command()(upgrade_module.upgrade)
_runner = CliRunner()


@pytest.mark.slow
def test_upgrade_recreates_a_deleted_tool_folder_without_an_owner_effect_conflict(tmp_path: Path) -> None:
    """#4275: managed skills and agent profiles both plan ``create .claude``; it must be planned once."""
    project = tmp_path / "project"
    project.mkdir()
    # A real project is git-tracked; post-cutover ledger-diff selection (version
    # window retired) surfaces a migration whose charter resolution needs a git root.
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=project, check=True, capture_output=True)
    with contextlib.chdir(project):
        init_result = _runner.invoke(root_app, ["init", "--ai", "claude,codex", "--non-interactive"], catch_exceptions=False)
    assert init_result.exit_code == 0, init_result.output
    assert (project / ".claude").is_dir()
    assert (project / ".agents" / "skills").is_dir()

    shutil.rmtree(project / ".claude")

    with contextlib.chdir(project):
        result = _runner.invoke(root_app, ["upgrade", "--yes"], catch_exceptions=False)

    assert result.exit_code == 0, result.output
    assert "Owner effect conflict" not in result.output
    assert (project / ".claude").is_dir()
    assert any((project / ".claude").iterdir())
    assert (project / ".agents" / "skills").is_dir()
