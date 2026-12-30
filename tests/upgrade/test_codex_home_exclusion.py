"""A project-local Codex home is kept out of git in this clone (#7729).

``spec-kitty init`` on an existing project, and so ``spec-kitty upgrade``, adds the
project's ``.codex/`` to the clone's ``.git/info/exclude`` (anchored at the project)
when it is a Codex home git shows files from. Nothing records that it ran: a clone
that gets a Codex home later is excluded on the next run.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.core.agent_config import AgentConfig, save_agent_config
from specify_cli.gitignore_manager import GitignoreManager
from specify_cli.agent_utils import codex_home_exclusion as exclusion
from specify_cli.agent_utils.codex_home_exclusion import CodexHomeExclusion, exclude_project_local_codex_home

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

_ROOT_RULE = "/.codex/"
_GIT = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")


@pytest.fixture(autouse=True)
def _no_codex_home_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CODEX_HOME", raising=False)


def _init(repo: Path) -> Path:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    return repo


def _narrowed(project: Path) -> Path:
    """A project with the committed agent-files block for codex and cursor."""
    (project / ".kittify").mkdir(parents=True, exist_ok=True)
    save_agent_config(project, AgentConfig(available=["codex", "cursor"]))
    assert GitignoreManager(project).protect_all_agents().success
    return project


def _project(tmp_path: Path) -> Path:
    return _narrowed(_init(tmp_path))


def _write(project: Path, *paths: str) -> None:
    for rel in paths:
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x\n", encoding="utf-8")


def _exclude(project: Path, *, dry_run: bool = False) -> CodexHomeExclusion:
    return exclude_project_local_codex_home(project, dry_run=dry_run)


def _exposed(project: Path) -> bool:
    """Whether a run would exclude a Codex home here (nothing is written)."""
    return bool(_exclude(project, dry_run=True).changes)


def _exclude_lines(repo: Path) -> list[str]:
    exclude = repo / ".git" / "info" / "exclude"
    return exclude.read_text(encoding="utf-8").splitlines() if exclude.exists() else []


def _untracked(repo: Path, *prefixes: str) -> list[str]:
    out = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "-uall"], check=True, capture_output=True, text=True).stdout
    wanted = prefixes or (".codex/", ".cursor/")
    return sorted(line[3:] for line in out.splitlines() if line.startswith("?? ") and line[3:].startswith(wanted))


class TestCodexHomeExclusion:
    def test_codex_home_is_excluded_in_this_clone(self, tmp_path: Path) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/version.json", ".codex/config.toml")
        assert _untracked(project) == [".codex/config.toml"]  # the committed block leaves config.toml to the clone
        assert _exposed(project)

        result = _exclude(project)

        assert not result.errors, result.errors
        assert _ROOT_RULE in _exclude_lines(project)
        assert _untracked(project) == []
        assert result.changes == (f"Added {_ROOT_RULE} to .git/info/exclude (this clone's .codex/ is a Codex home)",)
        assert any("Codex home" in warning for warning in result.warnings)
        assert not _exposed(project)  # settled: nothing shows any more

    def test_apply_is_idempotent(self, tmp_path: Path) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/auth.json", ".codex/config.toml")

        _exclude(project)
        second = _exclude(project)

        assert not second.errors
        assert _exclude_lines(project).count(_ROOT_RULE) == 1
        assert second == CodexHomeExclusion()

    def test_plain_project_codex_folder_is_not_detected(self, tmp_path: Path) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/config.toml", ".cursor/rules/team.md")

        assert not _exposed(project)
        assert _ROOT_RULE not in _exclude_lines(project)

    def test_a_clone_without_a_codex_home_is_not_settled(self, tmp_path: Path) -> None:
        """Review finding 3: with no Codex home the step is not applicable, so a later one is still excluded."""
        project = _project(tmp_path)
        _write(project, ".cursor/rules/team.md")
        assert not _exposed(project)  # the runner records nothing that settles it

        _write(project, ".codex/version.json", ".codex/config.toml")  # the clone gets a Codex home later

        assert _exposed(project)
        assert not _exclude(project).errors
        assert _untracked(project, ".codex/") == []

    def test_codex_home_env_marks_a_folder_without_markers(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/config.toml")
        monkeypatch.setenv("CODEX_HOME", str(project / ".codex"))

        assert not _exclude(project).errors

        assert _ROOT_RULE in _exclude_lines(project)
        assert _untracked(project) == []

    def test_dry_run_writes_nothing(self, tmp_path: Path) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/version.json", ".codex/config.toml")
        before = _exclude_lines(project)

        result = _exclude(project, dry_run=True)

        assert not result.errors
        assert _exclude_lines(project) == before
        assert result.changes == (f"Would add {_ROOT_RULE} to .git/info/exclude (this clone's .codex/ is a Codex home)",)

    def test_tracked_team_files_stay_tracked(self, tmp_path: Path) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/config.toml")
        subprocess.run(["git", "-C", str(project), *_GIT, "add", ".codex/config.toml", ".gitignore"], check=True)
        subprocess.run(["git", "-C", str(project), *_GIT, "commit", "-q", "-m", "team config"], check=True)
        _write(project, ".codex/version.json", ".codex/logs_2.sqlite", ".codex/new-team-file.md")

        assert not _exclude(project).errors

        tracked = subprocess.run(["git", "-C", str(project), "ls-files"], check=True, capture_output=True, text=True).stdout.split()
        assert ".codex/config.toml" in tracked
        assert _untracked(project) == []

    def test_project_below_the_repository_root_gets_an_anchored_rule(self, tmp_path: Path) -> None:
        """Review finding 2: paths are compared from the repository root; a sibling project's team .codex/ stays visible."""
        repo = _init(tmp_path / "repo")
        project = _narrowed(repo / "svc-a")
        sibling = _narrowed(repo / "svc-b")
        _write(project, ".codex/version.json", ".codex/config.toml")
        _write(sibling, ".codex/config.toml")
        assert _exposed(project)

        result = _exclude(project)

        assert not result.errors, result.errors
        assert "/svc-a/.codex/" in _exclude_lines(repo)
        assert _untracked(repo, "svc-a/.codex/") == []
        assert _untracked(repo, "svc-b/.codex/") == ["svc-b/.codex/config.toml"]

    def test_a_failed_exclude_write_is_a_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Review finding 4: the step never claims a rule it did not write."""
        project = _project(tmp_path)
        _write(project, ".codex/version.json", ".codex/config.toml")
        monkeypatch.setattr(exclusion, "exclude_from_git_index", lambda *_args, **_kwargs: None)  # swallowed OSError

        result = _exclude(project)

        assert result.errors
        assert "Could not write /.codex/ to .git/info/exclude" in result.errors[0]
        assert not result.changes

    @pytest.mark.parametrize("negation", ["!.codex/", "!/.codex/"])
    def test_an_operator_rule_that_unignores_the_folder_wins_without_failing(self, tmp_path: Path, negation: str) -> None:
        """Review cycle 2, N1: an operator's own whole-folder negation is respected; no upgrade fails over it."""
        project = _project(tmp_path)
        with (project / ".gitignore").open("a", encoding="utf-8") as handle:
            handle.write(f"{negation}\n")
        _write(project, ".codex/version.json", ".codex/config.toml")

        first = _exclude(project)
        second = _exclude(project)

        for result in (first, second):
            assert not result.errors, result.errors
            assert result.manual_review_required
            assert "a rule of your own in a .gitignore un-ignores" in result.warnings[0]
        assert _exclude_lines(project).count(_ROOT_RULE) == 1
        assert ".codex/config.toml" in _untracked(project)  # the operator's rule decides

    @pytest.mark.parametrize("folder", ["foo[1]", "a*b", "what?", "back\\slash"])
    def test_a_project_path_with_glob_characters_is_excluded(self, tmp_path: Path, folder: str) -> None:
        """Review cycle 3, F1(a): the written rule escapes gitignore glob characters, so it matches the project."""
        repo = _init(tmp_path / "repo")
        project = _narrowed(repo / "apps" / folder)
        _write(project, ".codex/version.json", ".codex/config.toml")

        result = _exclude(project)

        assert not result.errors, result.errors
        assert _untracked(repo, f"apps/{folder}/.codex/") == []
        assert "un-ignores" not in " ".join(result.warnings)

    def test_files_still_visible_without_an_operator_negation_is_a_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Review cycle 3, F1(b): only a proven operator negation turns 'still visible' into a warning."""
        project = _project(tmp_path)
        _write(project, ".codex/version.json", ".codex/config.toml")

        # The rule reads as written but matches nothing (as an unescaped glob would); no operator rule exists.
        monkeypatch.setattr(exclusion, "exclude_from_git_index", lambda *_args, **_kwargs: None)
        monkeypatch.setattr(exclusion, "_exclude_has_rule", lambda _project, _rule: True)

        result = _exclude(project)

        assert result.errors
        assert "does not hide" in result.errors[0]
        assert ".codex/config.toml" in _untracked(project)

    @pytest.mark.parametrize(
        ("path", "pattern"),
        [
            (".codex/", ".codex/"),
            ("trailing ", "trailing\\ "),
        ],
    )
    def test_escape_gitignore(self, path: str, pattern: str) -> None:
        assert exclusion._escape_gitignore(path) == pattern

    def test_the_negation_probe_reads_a_failed_git_call_as_unproven(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        project = _project(tmp_path)

        def _fail(*_args: object, **_kwargs: object) -> object:
            raise OSError("git missing")

        monkeypatch.setattr(exclusion, "untracked_paths", _fail)
        assert not exclusion._exclude_alone_hides(project, ".codex/")
        monkeypatch.setattr(exclusion, "git_exclude_file", lambda _path: None)
        assert not exclusion._exclude_alone_hides(project, ".codex/")

    def test_a_narrow_negation_is_pre_empted_by_the_folder_rule(self, tmp_path: Path) -> None:
        """Review cycle 2, N2 (a recorded choice): git never descends into the excluded Codex home."""
        project = _project(tmp_path)
        with (project / ".gitignore").open("a", encoding="utf-8") as handle:
            handle.write("!.codex/config.toml\n")
        _write(project, ".codex/version.json", ".codex/config.toml")

        result = _exclude(project)

        assert not result.errors, result.errors
        assert _untracked(project) == []
        assert "git add -f" in result.warnings[0]

    @pytest.mark.parametrize("unreadable", ["no_exclude_file", "exclude_is_a_directory"])
    def test_an_unreadable_exclude_file_reads_as_not_written(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unreadable: str) -> None:
        exclude: Path | None = None
        if unreadable == "exclude_is_a_directory":
            exclude = tmp_path / "exclude-is-a-directory"
            exclude.mkdir()
        monkeypatch.setattr(exclusion, "git_exclude_file", lambda _path: exclude)

        assert not exclusion._exclude_has_rule(tmp_path, _ROOT_RULE)

    def test_outside_a_repository_nothing_happens(self, tmp_path: Path) -> None:
        _write(tmp_path, ".codex/version.json")

        assert not _exposed(tmp_path)
        assert _exclude(tmp_path) == CodexHomeExclusion()
        assert exclusion.codex_dir_from_root(tmp_path) is None

    def test_a_failed_git_read_shows_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        project = _project(tmp_path)
        _write(project, ".codex/version.json", ".codex/config.toml")

        def _fail(*_args: object, **_kwargs: object) -> tuple[()]:
            raise OSError("git missing")

        monkeypatch.setattr(exclusion, "status_entries", _fail)

        assert not _exposed(project)
