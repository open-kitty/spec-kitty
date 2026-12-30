"""#5938: ``next`` leaves nothing uncommitted of its own in the coordination worktree.

An advance records its rows in the Mission's ledger, never in a file beside the Mission, so a
checkout stays as it was. What reaching the definition's end writes beside the Mission, the
retrospective record, ``next`` commits where it lies (``commit_end_of_run_files``): it stages only
that, never an operator's edit, and reports a commit it could not make.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.cli.commands._end_of_run_commit import commit_end_of_run_files
from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed
from tests._support.progression import progression_rows
from tests.integration.cli_mission_fixture_7545 import create_mission, dirty, flat, git, init_repo

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.timeout(900), pytest.mark.usefixtures("real_events")]


@pytest.fixture()
def mission(tmp_path: Path):
    repo, env = init_repo(tmp_path)
    return create_mission(repo, env, "beta", topology="coord")


def _next(mission):
    return mission.run("next", "--agent", "claude", "--mission", mission.slug, "--json", "--result", "success")


def test_an_advance_changes_no_file_of_the_coordination_worktree(mission) -> None:
    coord = mission.coordination_worktree()
    (coord / "operator-notes.md").write_text("mine\n", encoding="utf-8")
    head = git(coord, "rev-parse", "HEAD")

    proc = _next(mission)

    assert proc.returncode == 0, flat(proc)[-2000:]
    assert dirty(coord) == ["operator-notes.md"]
    assert git(coord, "rev-parse", "HEAD") == head
    assert progression_rows(mission.repo, mission.slug), "the advance is in the ledger"
    assert not list(mission.repo.rglob("mission-events.jsonl"))


def test_the_end_of_run_commit_stages_only_the_retrospective_record(mission) -> None:
    coord = mission.coordination_worktree()
    record = coord / "kitty-specs" / mission.slug / "retrospective.yaml"
    record.write_text("captured: true\n", encoding="utf-8")
    (coord / "operator-notes.md").write_text("mine\n", encoding="utf-8")

    assert commit_end_of_run_files(mission.repo, mission.slug) is None

    assert dirty(coord) == ["operator-notes.md"]
    head = git(coord, "rev-parse", "HEAD")
    assert commit_end_of_run_files(mission.repo, mission.slug) is None, "nothing left to commit is no warning"
    assert git(coord, "rev-parse", "HEAD") == head


def test_a_staging_the_commit_could_not_restore_is_named_with_its_stash(mission, monkeypatch: pytest.MonkeyPatch) -> None:
    coord = mission.coordination_worktree()
    (coord / "kitty-specs" / mission.slug / "retrospective.yaml").write_text("captured: true\n", encoding="utf-8")

    def _commit(**_kwargs: object) -> None:
        raise SafeCommitRecoveryFailed("restore failed", orphan_stash_ref="refs/stash-orphan", commit_sha="abc123")

    monkeypatch.setattr("specify_cli.git.commit_helpers.safe_commit", _commit)

    warning = commit_end_of_run_files(mission.repo, mission.slug)

    assert warning is not None and "git stash pop --index refs/stash-orphan" in warning


def test_commit_end_of_run_files_reports_a_failure_instead_of_raising(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The advance is already recorded, so a commit that cannot be made is a warning, never a failed ``next``."""
    monkeypatch.setattr(
        "specify_cli.cli.commands._end_of_run_commit.placement_seam",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    warning = commit_end_of_run_files(tmp_path, "no-such-mission")

    assert warning is not None and "boom" in warning and "commit them before accept" in warning
