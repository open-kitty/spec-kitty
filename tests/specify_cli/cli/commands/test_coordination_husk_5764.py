"""#5764: ``doctor coordination --fix`` repairs a coordination-worktree husk without losing it.

A husk is a plain directory, not a registered git worktree, at the coordination worktree path
(released 4.0.0rc5's ``mark-status`` left one with a fresh status log). The doctor reports it
with ``COORDINATION_WORKTREE_HUSK``, naming its path;
``--fix`` moves it aside under the git common dir (never deletes it) and re-materializes the
worktree from the branch. A refused materialization puts the husk back. The end-to-end board
outcome is pinned by ``tests/integration/test_p0_repro_5764_coord_husk_not_repaired.py``.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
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


def test_the_doctor_reports_a_husk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_report")
    path = _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)

    findings = json.loads(_doctor(repo, "--mission", mission_slug, "--json"))

    husk = [f for f in findings if f["error_code"] == "COORDINATION_WORKTREE_HUSK"]
    assert husk, findings
    assert str(path) in husk[0]["message"]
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


def _coord_branch(repo: Path, mission_slug: str) -> str:
    meta = json.loads((repo / "kitty-specs" / mission_slug / "meta.json").read_text(encoding="utf-8"))
    return str(meta["coordination_branch"])


def _assert_husk_in_place(husk: Path, mission_slug: str) -> None:
    assert not (husk / ".git").exists()
    assert _HUSK_EVENT in (husk / "kitty-specs" / mission_slug / "status.events.jsonl").read_text(encoding="utf-8")


def test_a_husk_whose_branch_is_gone_is_left_in_place_and_not_reported_materialized(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review finding 1: the materializer returns quietly for a deleted branch; the fix must not claim success."""
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_branch_gone")
    husk = _leave_husk(repo, mission_slug)
    subprocess.run(["git", "-C", str(repo), "branch", "-D", _coord_branch(repo, mission_slug)], check=True, capture_output=True)
    monkeypatch.chdir(repo)

    report = json.loads(_doctor(repo, "--mission", mission_slug, "--json"))
    output = _doctor(repo, "--mission", mission_slug, "--fix")

    found = [f for f in report if f["error_code"] == "COORDINATION_WORKTREE_HUSK"]
    assert found and "does not exist" in found[0]["next_step"], report
    assert "Materialized" not in output
    _assert_husk_in_place(husk, mission_slug)
    assert _kept_husks(repo) == []


def test_a_materializer_that_returns_without_a_worktree_puts_the_husk_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review finding 1: success is the postcondition (a registered checkout at the path), not the absence of an error."""
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_quiet_noop")
    husk = _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)
    monkeypatch.setattr("specify_cli.coordination.surface_resolver.materialize_coord_surface_for_write", lambda *_args, **_kwargs: None)

    output = _doctor(repo, "--mission", mission_slug, "--fix")

    assert "Materialized" not in output
    _assert_husk_in_place(husk, mission_slug)
    assert _kept_husks(repo) == []


def test_an_error_after_the_move_puts_the_husk_back_and_names_where_it_was_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review finding 3: any exception after the move (here a RuntimeError) still puts the husk back."""
    from specify_cli.cli.commands.doctor import app as doctor_app

    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_raises")
    husk = _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)

    def _explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("git exploded")

    monkeypatch.setattr("specify_cli.coordination.surface_resolver.materialize_coord_surface_for_write", _explode)

    result = CliRunner().invoke(doctor_app, ["coordination", "--mission", mission_slug, "--fix"])

    assert isinstance(result.exception, RuntimeError)
    assert "coordination-husks" in " ".join(result.output.split()), "the kept path is printed before anything can fail"
    _assert_husk_in_place(husk, mission_slug)
    assert _kept_husks(repo) == []


def test_a_blocked_put_back_is_reported_truthfully(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review finding 4: when something now occupies the path, the husk stays kept and the output says where."""
    repo, mission_slug = _fresh_unmaterialized_coord_mission(tmp_path, "husk_blocked")
    husk = _leave_husk(repo, mission_slug)
    monkeypatch.chdir(repo)

    def _leave_a_directory(repo_root: Path, slug: str, **_kwargs: object) -> None:
        (husk / "leftover").mkdir(parents=True)
        raise CoordinationWorktreeUnmaterialized(
            repo_root=repo_root, mission_slug=slug, mid8="", coordination_branch="", coord_candidate=husk, primary_candidate=repo_root / "kitty-specs" / slug
        )

    monkeypatch.setattr("specify_cli.coordination.surface_resolver.materialize_coord_surface_for_write", _leave_a_directory)

    output = " ".join(_doctor(repo, "--mission", mission_slug, "--fix").split())

    assert "put back" not in output
    kept = _kept_husks(repo)
    assert len(kept) == 1 and str(kept[0]) in output
    assert _HUSK_EVENT in (kept[0] / "kitty-specs" / mission_slug / "status.events.jsonl").read_text(encoding="utf-8")


@pytest.fixture
def branch_only_mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A coordination Mission only its own Mission branch carries (no checkout holds it), as in #7552.

    The custody service is stubbed at its contract and answers what the branch holds (#8841).
    """
    from specify_cli.cli.commands import _coordination_doctor as cd
    from tests._support.custody_stub import addressed_custody_stub
    from tests.specify_cli.cli.commands.test_doctor_coordination_scope_7552 import C_BRANCH, C_ID, C_SLUG, _git, _init_repo, _write_mission

    repo = _init_repo(tmp_path)
    _git(repo, "checkout", "-q", "-b", C_BRANCH)
    meta_path = _write_mission(
        repo, C_SLUG, C_ID, mission_branch=C_BRANCH, coordination_branch=C_BRANCH, target_branch="main", topology="lanes_with_coord", topology_source="default"
    )
    meta = meta_path.read_bytes()
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "mission C")
    _git(repo, "checkout", "-q", "main")
    monkeypatch.setattr(cd, "locate_project_root", lambda: repo)
    monkeypatch.chdir(repo)
    with addressed_custody_stub(repo, tmp_path, monkeypatch) as custody:
        custody.hold(C_ID, C_SLUG, f"refs/heads/{C_BRANCH}", meta)
        yield repo


def _branch_only_husk(repo: Path) -> Path:
    from specify_cli.cli.commands import _coordination_doctor as cd
    from specify_cli.coordination.workspace import CoordinationWorkspace
    from tests.specify_cli.cli.commands.test_doctor_coordination_scope_7552 import C_ID, C_SLUG

    husk: Path = CoordinationWorkspace.worktree_path(repo, C_SLUG, cd._resolve_coord_short(C_SLUG, C_ID))
    log = husk / "kitty-specs" / C_SLUG / "status.events.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"event_id": _HUSK_EVENT}) + "\n", encoding="utf-8")
    return husk


def test_a_branch_only_missions_husk_is_repaired_under_mission(branch_only_mission: Path) -> None:
    """Review finding 2: a Mission only its branch carries gets its identity passed to the materializer."""
    from tests.specify_cli.cli.commands.test_doctor_coordination_scope_7552 import C_BRANCH, C_SLUG

    husk = _branch_only_husk(branch_only_mission)

    output = _doctor(branch_only_mission, "--fix", "--mission", C_SLUG)

    held = subprocess.run(["git", "-C", str(branch_only_mission), "worktree", "list", "--porcelain"], capture_output=True, text=True, check=True).stdout
    assert f"branch refs/heads/{C_BRANCH}" in held, output
    assert (husk / ".git").exists()
    assert len(_kept_husks(branch_only_mission)) == 1


def test_an_unscoped_fix_leaves_a_branch_only_missions_husk_in_place(branch_only_mission: Path) -> None:
    """Review finding 2: like a missing worktree, a branch-only Mission is repaired only under ``--mission``."""
    husk = _branch_only_husk(branch_only_mission)

    output = _doctor(branch_only_mission, "--fix", "--all-missions", "--json")

    assert "COORDINATION_WORKTREE_NOT_RESTORED" in output
    assert not (husk / ".git").exists()
    assert _kept_husks(branch_only_mission) == []
