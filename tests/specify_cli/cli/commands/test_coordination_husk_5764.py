"""#5764: ``doctor coordination --fix`` repairs a coordination-worktree husk without losing it.

A husk is a plain directory, not a registered git worktree, at the coordination worktree path
(released 4.0.0rc5's ``mark-status`` left one with a fresh status log). The doctor reports it
with ``COORDINATION_WORKTREE_HUSK``, naming the status events the coordination branch lacks;
``--fix`` moves it aside under the git common dir (never deletes it) and re-materializes the
worktree from the branch. A refused materialization puts the husk back. The end-to-end board
outcome is pinned by ``tests/integration/test_p0_repro_5764_coord_husk_not_repaired.py``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.coordination.surface_resolver import CoordinationWorktreeUnmaterialized
from tests.specify_cli.cli.commands.test_coordination_remedy_5113 import _fresh_unmaterialized_coord_mission, _worktree_path

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_HUSK_EVENT = "01K9HUSK00000000000000T002"


def _leave_husk(repo: Path, mission_slug: str) -> Path:
    husk = _worktree_path(repo, mission_slug)
    log = husk / "kitty-specs" / mission_slug / "status.events.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"event_id": _HUSK_EVENT, "wp_id": "WP02", "to_lane": "in_progress"}) + "\n", encoding="utf-8")
    return husk


def _doctor(repo: Path, *args: str) -> str:
    from specify_cli.cli.commands.doctor import app as doctor_app

    result = CliRunner().invoke(doctor_app, ["coordination", *args])
    assert result.exit_code == 0, result.output
    return result.output


def _kept_husks(repo: Path) -> list[Path]:
    common = subprocess.run(["git", "-C", str(repo), "rev-parse", "--git-common-dir"], capture_output=True, text=True, check=True).stdout.strip()
    kept = (repo / common).resolve() / "spec-kitty" / "coordination-husks"
    return sorted(kept.iterdir()) if kept.is_dir() else []


def test_the_doctor_reports_a_husk_and_the_events_the_branch_lacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_report")
    _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)

    findings = json.loads(_doctor(repo, "--mission", mission_slug, "--json"))

    husk = [f for f in findings if f["error_code"] == "COORDINATION_WORKTREE_HUSK"]
    assert husk, findings
    assert _HUSK_EVENT in husk[0]["message"]
    assert "--fix" in husk[0]["next_step"]


def test_fix_keeps_the_husk_and_materializes_the_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_fix")
    husk = _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)

    output = _doctor(repo, "--mission", mission_slug, "--fix")

    assert (husk / ".git").exists(), f"the coordination worktree is materialized at {husk}\n{output}"
    kept = _kept_husks(repo)
    assert len(kept) == 1, kept
    assert _HUSK_EVENT in (kept[0] / "kitty-specs" / mission_slug / "status.events.jsonl").read_text(encoding="utf-8")
    assert _HUSK_EVENT in " ".join(output.split())
    # Idempotent: the materialized worktree is no husk, so a second run moves nothing.
    _doctor(repo, "--mission", mission_slug, "--fix")
    assert len(_kept_husks(repo)) == 1


def test_a_refused_materialization_puts_the_husk_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_refused")
    husk = _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)

    def _refuse(repo_root: Path, slug: str, **_kwargs: object) -> None:
        raise CoordinationWorktreeUnmaterialized(
            repo_root=repo_root,
            mission_slug=slug,
            mid8="",
            coordination_branch="",
            coord_candidate=husk,
            primary_candidate=repo_root / "kitty-specs" / slug,
        )

    monkeypatch.setattr("specify_cli.coordination.surface_resolver.materialize_coord_surface_for_write", _refuse)

    _doctor(repo, "--mission", mission_slug, "--fix")

    assert not (husk / ".git").exists()
    assert _HUSK_EVENT in (husk / "kitty-specs" / mission_slug / "status.events.jsonl").read_text(encoding="utf-8")
    assert _kept_husks(repo) == []
