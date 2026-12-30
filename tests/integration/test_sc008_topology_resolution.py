"""``agent tasks add-history`` records its note on the Mission, whatever directory it runs from (SC-008, #2647).

The command can run from a lane worktree. A write target derived from ``Path.cwd()`` would miss the
Mission. The tests use a real ``git worktree add`` and leave the project-root resolution unmocked, except
the last one, which hands the command the worktree as its project root.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.tasks import app as tasks_app
from specify_cli.core.paths import is_worktree_context
from specify_cli.status import Lane
from specify_cli.status.models import StatusEvent
from specify_cli.status.store import read_event_stream
from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import seed_status_event

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()

_MISSION_SLUG = "sc008-topology-repro"
_LANE_BRANCH = f"kitty/mission-{_MISSION_SLUG}-lane-c"

_SPEC_CONTENT = """\
# Spec
## Functional Requirements
| ID | Requirement | Acceptance Criteria | Status |
| --- | --- | --- | --- |
| FR-001 | First requirement | Done | proposed |
"""


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _build_repo_with_worktree(root: Path) -> tuple[Path, Path]:
    """Real git repo (main checkout) + a REAL linked lane worktree under ``root``.

    Returns ``(repo_root, worktree_path)``. The worktree is a genuine
    ``git worktree add`` result -- ``.git`` is a real gitdir-pointer file, so
    ``is_worktree_context(cwd)`` is tripped through its actual detection
    logic (mirrors the #2647 ``move-task`` repro discipline: a mocked cwd
    would make the invariant hollow).

    A flat (no ``meta.json``, no coordination topology) mission -- the
    simplest shape whose STATUS-partition directory is just
    ``repo_root/kitty-specs/<slug>``, so the "correct" vs. "decoy" write
    locations are unambiguous.
    """
    repo_root = root / "repo"
    repo_root.mkdir(parents=True)
    _git(repo_root, "init", "-q", "-b", "main")
    _git(repo_root, "config", "user.email", "t@example.com")
    _git(repo_root, "config", "user.name", "Test")
    _git(repo_root, "config", "commit.gpgsign", "false")

    (repo_root / ".kittify").mkdir(parents=True, exist_ok=True)
    (repo_root / ".kittify" / "config.yaml").write_text("agents:\n  available:\n    - claude\n", encoding="utf-8")

    feature_dir = repo_root / "kitty-specs" / _MISSION_SLUG
    tasks_dir = feature_dir / "tasks"
    tasks_dir.mkdir(parents=True)
    (feature_dir / "spec.md").write_text(_SPEC_CONTENT, encoding="utf-8")
    record_mission_type(feature_dir, "software-dev")
    (tasks_dir / "WP01-fixture.md").write_text(
        "---\n"
        "work_package_id: WP01\n"
        "title: Fixture WP01\n"
        "execution_mode: code_change\n"
        "agent: testbot\n"
        "owned_files:\n  - src/wp01/**\n"
        "authoritative_surface: src/wp01/\n"
        "---\n\n# WP01\n\n## Activity Log\n",
        encoding="utf-8",
    )
    (feature_dir / "tasks.md").write_text("# Work Packages\n\n## WP01 - fixture\n", encoding="utf-8")

    _git(repo_root, "add", ".")
    _git(repo_root, "commit", "-q", "-m", "fixture: sc008 mission bootstrap")

    worktree_path = repo_root / ".worktrees" / f"{_MISSION_SLUG}-lane-c"
    worktree_path.parent.mkdir(parents=True, exist_ok=True)
    _git(repo_root, "worktree", "add", "-b", _LANE_BRANCH, str(worktree_path), "main")
    assert (worktree_path / ".git").is_file(), "git worktree add must produce a real gitdir-pointer file"

    # Seed WP01's canonical status (the finalize-tasks bootstrap step) that
    # ``add-history`` reads the WP through. It is written AFTER the worktree is
    # cut and left uncommitted, so the decoy worktree copy still carries no
    # events file at all.
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id="seed-planned",
            mission_slug=_MISSION_SLUG,
            wp_id="WP01",
            from_lane=Lane.GENESIS,
            to_lane=Lane.PLANNED,
            at="2026-01-01T00:00:00+00:00",
            actor="fixture",
            force=True,
            execution_mode="worktree",
        ),
    )

    return repo_root, worktree_path


@pytest.fixture()
def mission_repo(tmp_path: Path) -> tuple[Path, Path]:
    return _build_repo_with_worktree(tmp_path)


def _invoke_add_history(note: str = "off-axis note") -> object:
    return runner.invoke(
        tasks_app,
        ["add-history", "WP01", "--mission", _MISSION_SLUG, "--agent", "claude", "--note", note, "--json"],
        catch_exceptions=False,
    )


# ---------------------------------------------------------------------------
# T031 -- ``agent tasks add-history`` (mandatory SC-008 evidence)
# ---------------------------------------------------------------------------


class TestAppendHistoryTopologyResolution:
    """The ``note`` annotation lands on the Mission's own ledger."""

    def test_lands_under_stored_topology_not_worktree_cwd(self, mission_repo: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
        repo_root, worktree_path = mission_repo
        monkeypatch.chdir(worktree_path)
        assert is_worktree_context(Path.cwd()) is True

        result = _invoke_add_history()
        assert result.exit_code == 0, result.output

        # Correct destination: the mission's stored-topology feature dir under
        # the MAIN repo root -- resolved via the placement seam's
        # ``write_dir(STATUS_STATE)``, NOT a Path.cwd()-derived join.
        correct_feature_dir = repo_root / "kitty-specs" / _MISSION_SLUG
        stream = read_event_stream(correct_feature_dir)
        notes = [a for a in stream.annotations if a.wp_id == "WP01"]
        assert len(notes) == 1, "expected exactly one note annotation on the stored-topology surface"
        assert notes[0].delta.note is not None
        assert "off-axis note" in notes[0].delta.note
        assert notes[0].actor == {
            "tool": "claude",
            "role": "implementer",
            "profile": "unknown",
            "profile_source": "unknown",
            "model": None,
        }  # #6400: structured actor

    def test_repo_root_cwd_still_works(self, mission_repo: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
        """No-regression sibling: the historically-working repo-root cwd stays green."""
        repo_root, _worktree_path = mission_repo
        monkeypatch.chdir(repo_root)

        result = _invoke_add_history("repo-root-cwd note")
        assert result.exit_code == 0, result.output

        stream = read_event_stream(repo_root / "kitty-specs" / _MISSION_SLUG)
        notes = [a for a in stream.annotations if a.wp_id == "WP01"]
        assert len(notes) == 1
        assert notes[0].delta.note is not None
        assert "repo-root-cwd note" in notes[0].delta.note


def test_a_project_root_found_in_the_worktree_is_healed(mission_repo: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A discovery that answers the lane worktree still records the note on the Mission."""
    repo_root, worktree_path = mission_repo
    monkeypatch.chdir(worktree_path)

    with patch("specify_cli.cli.commands.agent.tasks.locate_project_root", return_value=worktree_path):
        result = _invoke_add_history("bad-root note (healed)")

    assert result.exit_code == 0, result.output
    stream = read_event_stream(repo_root / "kitty-specs" / _MISSION_SLUG)
    assert any(a.wp_id == "WP01" and a.delta.note is not None and "bad-root note (healed)" in a.delta.note for a in stream.annotations)
