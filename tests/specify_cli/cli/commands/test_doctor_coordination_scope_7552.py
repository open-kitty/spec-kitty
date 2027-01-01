"""#7552: ``doctor coordination --fix`` acts only on the Missions named.

Driven through the real ``doctor`` Typer app (the pre-existing entry point),
against real git repositories:

* ``--fix`` with no scope refuses and mutates nothing (FR-001);
* ``--fix --all-missions`` keeps the repository-wide repair (FR-002);
* ``--fix --mission A`` reports and repairs only A, stranded-revert markers
  included (FR-003);
* ``--mission`` with ``--all-missions`` refuses (FR-004).

A Mission held only by its Mission branch (FR-006, FR-007) is read through the
custody service since #8841; what the command does with it is tested in
``tests/cli/commands/test_doctor_coordination_custody.py``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands import _coordination_doctor as cd
from specify_cli.cli.commands.doctor import app as doctor_app

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

_RUNNER = CliRunner()

A_SLUG = "alpha-mission-01J6XW9K"
A_ID = "01J6XW9KABCDEFGHJKMNPQRSTV"
B_SLUG = "bravo-mission-01J6ZZ00"
B_ID = "01J6ZZ00ABCDEFGHJKMNPQRSTV"
# Mission C, held only by its Mission branch: the fixture of ``test_coordination_husk_5764.py``.
C_SLUG = "charlie-mission-01J7AAAA"
C_ID = "01J7AAAAABCDEFGHJKMNPQRSTV"
C_BRANCH = f"kitty/mission-{C_SLUG}"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@x.com")
    _git(repo, "config", "user.name", "T")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("seed\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "seed")
    return repo


def _write_mission(repo: Path, slug: str, mission_id: str, **extra: object) -> Path:
    mission_dir = repo / "kitty-specs" / slug
    mission_dir.mkdir(parents=True)
    (mission_dir / "spec.md").write_text("# spec\n")
    meta = {"mission_slug": slug, "mission_id": mission_id, **extra}
    (mission_dir / "meta.json").write_text(json.dumps(meta))
    return mission_dir / "meta.json"


@pytest.fixture
def two_never_created(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    """Missions A and B, each declaring a coordination branch that was never created."""
    repo = _init_repo(tmp_path)
    meta_a = _write_mission(repo, A_SLUG, A_ID, coordination_branch="kitty/mission-never-created-aaaaaaaa")
    meta_b = _write_mission(repo, B_SLUG, B_ID, coordination_branch="kitty/mission-never-created-bbbbbbbb")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "missions")
    monkeypatch.setattr(cd, "locate_project_root", lambda: repo)
    monkeypatch.chdir(repo)
    return repo, meta_a, meta_b


def _invoke(*args: str) -> tuple[int, str]:
    result = _RUNNER.invoke(doctor_app, ["coordination", *args])
    return result.exit_code, result.output


# ---------------------------------------------------------------------------
# FR-001 / FR-002 / FR-004: the scope gate
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("json_flag", [(), ("--json",)])
def test_fix_without_scope_refuses_and_mutates_nothing(two_never_created: tuple[Path, Path, Path], json_flag: tuple[str, ...]) -> None:
    _repo, meta_a, meta_b = two_never_created
    before = (meta_a.read_bytes(), meta_b.read_bytes())

    code, output = _invoke("--fix", *json_flag)

    assert code == 1
    assert "COORDINATION_FIX_SCOPE_REQUIRED" in output
    assert "--mission" in output and "--all-missions" in output
    assert (meta_a.read_bytes(), meta_b.read_bytes()) == before


def test_fix_all_missions_repairs_every_mission(two_never_created: tuple[Path, Path, Path]) -> None:
    _repo, meta_a, meta_b = two_never_created

    code, output = _invoke("--fix", "--all-missions")

    assert code == 0, output
    assert "coordination_branch" not in json.loads(meta_a.read_text())
    assert "coordination_branch" not in json.loads(meta_b.read_text())


def test_fix_with_mission_repairs_only_that_mission(two_never_created: tuple[Path, Path, Path]) -> None:
    _repo, meta_a, meta_b = two_never_created
    before_b = meta_b.read_bytes()

    code, output = _invoke("--fix", "--mission", A_SLUG)

    assert code == 0, output
    assert "coordination_branch" not in json.loads(meta_a.read_text())
    assert meta_b.read_bytes() == before_b


def test_mission_and_all_missions_together_refuse(two_never_created: tuple[Path, Path, Path]) -> None:
    _repo, meta_a, meta_b = two_never_created
    before = (meta_a.read_bytes(), meta_b.read_bytes())

    code, output = _invoke("--fix", "--mission", A_SLUG, "--all-missions")

    assert code == 1
    assert "COORDINATION_FIX_SCOPE_CONFLICT" in output
    assert (meta_a.read_bytes(), meta_b.read_bytes()) == before


def test_report_without_fix_needs_no_scope(two_never_created: tuple[Path, Path, Path]) -> None:
    """The read-only report keeps scanning every Mission with no flag (C-003)."""
    _repo, meta_a, meta_b = two_never_created
    before = (meta_a.read_bytes(), meta_b.read_bytes())

    code, output = _invoke("--json")

    payload = json.loads(output)
    assert {f["error_code"] for f in payload} >= {"COORDINATION_WORKTREE_NEVER_CREATED"}
    assert "COORDINATION_FIX_SCOPE_REQUIRED" not in output
    assert code == 0
    assert (meta_a.read_bytes(), meta_b.read_bytes()) == before

    # ``--all-missions`` without ``--fix`` still reports, and says it has no effect.
    code, output = _invoke("--all-missions")
    assert code == 0
    assert "only applies with --fix" in output
    assert (meta_a.read_bytes(), meta_b.read_bytes()) == before


@pytest.mark.parametrize("how", ["corrupt_file", "reader_returns_none"])
def test_named_mission_with_unreadable_meta_is_never_reported_healthy(
    two_never_created: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """A named Mission whose meta.json is unreadable fails closed, and the other Mission is untouched.

    ``reader_returns_none`` pins the branch a resolved-then-unreadable Mission takes
    (the resolver itself skips a corrupt file, so ``corrupt_file`` may stop earlier:
    no checkout then holds the Mission, and with no custody service here the run says
    it could not look on the Mission branches, #8841).
    """
    _repo, meta_a, meta_b = two_never_created
    if how == "corrupt_file":
        meta_a.write_text("{not json")
    else:
        monkeypatch.setattr(cd, "_read_scanned_meta", lambda _dir: None)
    before = (meta_a.read_bytes(), meta_b.read_bytes())

    code, output = _invoke("--fix", "--mission", A_SLUG, "--json")

    assert code == 1, output
    stops_earlier = ("MISSION_NOT_FOUND", "COORDINATION_BRANCH_SCAN_NOT_PERFORMED", "COORDINATION_META_UNREADABLE")
    expected = ("COORDINATION_META_UNREADABLE",) if how == "reader_returns_none" else stops_earlier
    assert any(code_name in output for code_name in expected), output
    assert (meta_a.read_bytes(), meta_b.read_bytes()) == before
