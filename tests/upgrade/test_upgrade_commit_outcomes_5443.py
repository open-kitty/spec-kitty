"""#5443 — what ``spec-kitty upgrade`` does after a failure, with ignored files, in a cold HOME, with held files.

Companion to ``test_upgrade_commit_scope_5443``: the P0-class holes the validation
squad found around the schema-3 migration's commit (a failed run still committed
its backup, an ignored secret reached history, a cold HOME suppressed the whole
commit, an upgraded worktree followed none of the main checkout's rules).
Everything runs through ``python -m specify_cli upgrade --yes`` in a hermetic sandbox.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

import pytest

from specify_cli.git import baseline_commit as autocommit
from tests.upgrade._legacy_upgrade_fixture import (
    build_legacy,
    git,
    head,
    status_z,
)


pytestmark = [pytest.mark.git_repo, pytest.mark.non_sandbox]


# ---------------------------------------------------------------------------
# autocommit exclusions, in-process on a real repository (not red-first: they
# pin new branches of ``prepare_upgrade_commit_files`` / ``commit_touched_checkout``)
# ---------------------------------------------------------------------------


def _hermetic_process_env(monkeypatch: pytest.MonkeyPatch, env: Mapping[str, str]) -> None:
    """Point this process's git at the sandbox so in-process probes never see ambient config."""

    for key in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(key)
    for key in ("HOME", "GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_GLOBAL", "GIT_TERMINAL_PROMPT"):
        monkeypatch.setenv(key, env[key])


def _in_process_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, gitignore: str, extra_files: Mapping[str, str] | None = None
) -> tuple[Path, dict[str, str]]:
    project, env = build_legacy(tmp_path, agents=["claude"], gitignore=gitignore, extra_files=extra_files)
    _hermetic_process_env(monkeypatch, env)
    return project, env


def test_prepare_excludes_ignored_at_baseline_even_after_unignore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, _env = _in_process_project(tmp_path, monkeypatch, gitignore="cache/\n")
    (project / "cache").mkdir()
    (project / "cache" / "a.txt").write_text("a\n", encoding="utf-8")
    baseline = autocommit.capture_upgrade_baseline(project)
    assert baseline is not None

    (project / ".gitignore").write_text("*.pyc\n", encoding="utf-8")  # a migration un-ignores the directory
    (project / "cache" / "b.txt").write_text("b\n", encoding="utf-8")

    files = {path.as_posix() for path in autocommit.prepare_upgrade_commit_files(project, baseline)}
    assert ".gitignore" in files
    assert not {"cache/a.txt", "cache/b.txt"} & files


def test_prepare_excludes_backup_copy_of_ignored_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, _env = _in_process_project(tmp_path, monkeypatch, gitignore=".kittify/workspaces/\n")
    token = project / ".kittify" / "workspaces" / "token.json"
    token.parent.mkdir(parents=True)
    token.write_text("{}\n", encoding="utf-8")
    baseline = autocommit.capture_upgrade_baseline(project)
    assert baseline is not None

    backup = project / "backup" / "workspaces"
    backup.mkdir(parents=True)
    shutil.copy2(token, backup / "token.json")
    (project / "backup" / "kept.txt").write_text("not a copy of an ignored file\n", encoding="utf-8")

    files = {path.as_posix() for path in autocommit.prepare_upgrade_commit_files(project, baseline)}
    assert "backup/workspaces/token.json" not in files
    assert "backup/kept.txt" in files


def test_prepare_keeps_migration_untrack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    skill = ".agents/skills/demo/SKILL.md"
    project, env = _in_process_project(tmp_path, monkeypatch, gitignore="*.pyc\n", extra_files={skill: "# demo\n"})
    baseline = autocommit.capture_upgrade_baseline(project)
    assert baseline is not None
    head0 = head(project, env)

    git(project, env, "rm", "--cached", "-q", "--", skill)  # what the 3.2.5 gitignore backfill does

    assert skill not in {path.as_posix() for path in autocommit.prepare_upgrade_commit_files(project, baseline)}
    assert autocommit.commit_touched_checkout(project, baseline, "2.1.0", "4.0.0") == (False, [], None)
    assert head(project, env) == head0
    assert ("D ", skill) in status_z(project, env)
    assert (project / skill).exists()


def test_prepare_keeps_a_staged_deletion_whose_file_is_gone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, env = _in_process_project(tmp_path, monkeypatch, gitignore="*.pyc\n")
    baseline = autocommit.capture_upgrade_baseline(project)
    assert baseline is not None

    git(project, env, "rm", "-q", "--", "docs/old.md")

    assert "docs/old.md" in {path.as_posix() for path in autocommit.prepare_upgrade_commit_files(project, baseline)}
