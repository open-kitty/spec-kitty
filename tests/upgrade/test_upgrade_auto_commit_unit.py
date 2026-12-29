"""Tests for upgrade auto-commit path filtering and commit wiring."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from specify_cli.git import baseline_commit as autocommit


# ---------------------------------------------------------------------------
# _git_status_paths – parsing logic (real subprocess mock)
# ---------------------------------------------------------------------------


pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_git_status_paths_parses_modified_files(tmp_path: Path, monkeypatch) -> None:
    """Porcelain output with modified files is parsed correctly."""
    # Simulate: " M src/foo.py\0 M src/bar.py\0"
    raw = b" M src/foo.py\0 M src/bar.py\0"
    fake_result = MagicMock(returncode=0, stdout=raw)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: fake_result,
    )
    paths = autocommit.git_status_paths(tmp_path)
    assert paths == {"src/foo.py", "src/bar.py"}


def test_git_status_paths_parses_added_and_untracked(tmp_path: Path, monkeypatch) -> None:
    """New files (A) and untracked files (??) are both captured."""
    raw = b"A  .kittify/metadata.yaml\0?? docs/new.md\0"
    fake_result = MagicMock(returncode=0, stdout=raw)
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)
    paths = autocommit.git_status_paths(tmp_path)
    assert paths == {".kittify/metadata.yaml", "docs/new.md"}


def test_git_status_paths_handles_rename(tmp_path: Path, monkeypatch) -> None:
    """Rename entries use the destination (new) path.

    In ``--porcelain -z`` output the field order is *reversed* relative to
    the human format: ``R  <new>\0<old>\0`` (git-status(1), "Porcelain
    Format Version 1"). The previous fixture here encoded the order
    backwards, which let the parser silently keep the *old* name (#2492).
    """
    raw = b"R  new.py\0old.py\0"
    fake_result = MagicMock(returncode=0, stdout=raw)
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)
    paths = autocommit.git_status_paths(tmp_path)
    assert "new.py" in paths
    assert "old.py" not in paths


def test_git_status_paths_handles_rename_followed_by_other_entry(tmp_path: Path, monkeypatch) -> None:
    """The source field of a rename is consumed, so the entry after it is
    still parsed as its own path (no off-by-one)."""
    raw = b"R  new.py\0old.py\0 M docs/x.md\0"
    fake_result = MagicMock(returncode=0, stdout=raw)
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)
    assert autocommit.git_status_paths(tmp_path) == {"new.py", "docs/x.md"}


def test_git_status_paths_handles_real_git_rename(tmp_path: Path) -> None:
    """Against real git (not a fixture): a staged rename reports the new name
    and not the old one, so the commit-set never names a path that no longer
    exists (#2492)."""

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    (tmp_path / "old.py").write_text("print('hi')\n", encoding="utf-8")
    git("add", "old.py")
    git("commit", "-qm", "add old.py")
    git("mv", "old.py", "new.py")

    paths = autocommit.git_status_paths(tmp_path)

    assert paths is not None
    assert "new.py" in paths
    assert "old.py" not in paths


def test_prepare_copy_stages_only_destination_when_source_was_clean(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Copy identity protects ownership without staging the unchanged source."""
    raw = b"C  new.py\0old.py\0"
    fake_result = MagicMock(returncode=0, stdout=raw)
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)

    files = autocommit.prepare_upgrade_commit_files(tmp_path, baseline_paths=set())

    assert files == [Path("new.py")]


def test_prepare_copy_excludes_destination_when_source_was_dirty(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A copy of pre-run operator dirt remains operator-owned at its new path."""
    raw = b"C  new.py\0old.py\0"
    fake_result = MagicMock(returncode=0, stdout=raw)
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)

    files = autocommit.prepare_upgrade_commit_files(tmp_path, baseline_paths={"old.py"})

    assert files == []


def test_git_status_paths_returns_none_on_failure(tmp_path: Path, monkeypatch) -> None:
    """Non-zero returncode → None (not empty set)."""
    fake_result = MagicMock(returncode=128, stdout=b"")
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)
    result = autocommit.git_status_paths(tmp_path)
    assert result is None


def test_git_status_paths_empty_repo(tmp_path: Path, monkeypatch) -> None:
    """Clean working tree returns empty set (not None)."""
    fake_result = MagicMock(returncode=0, stdout=b"")
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: fake_result)
    result = autocommit.git_status_paths(tmp_path)
    assert result == set()


def test_git_status_paths_strips_dot_slash(tmp_path: Path) -> None:
    """Leading ./ is normalised away (the normalizer, not a fabricated git line).

    git never prints ``./src/foo.py`` under ``-z`` and ``kernel.git`` rejects a
    non-normalised path, so the old fabricated-output fixture can no longer be
    fed through ``git_status_paths``; the normalisation rule is pinned directly.
    """
    assert autocommit._normalize_status_path("./src/foo.py") == "src/foo.py"


# ---------------------------------------------------------------------------
# _is_upgrade_commit_eligible – edge cases
# ---------------------------------------------------------------------------


def test_eligible_subdirectory_file(tmp_path: Path) -> None:
    assert autocommit.is_upgrade_commit_eligible("kitty-specs/001/WP01.md", tmp_path) is True


def test_eligible_rejects_empty(tmp_path: Path) -> None:
    assert autocommit.is_upgrade_commit_eligible("", tmp_path) is False


def test_eligible_preserves_whitespace_only_filename(tmp_path: Path) -> None:
    """Spaces are valid Git path bytes and must not alias another filename."""
    assert autocommit.is_upgrade_commit_eligible("   ", tmp_path) is True


# Root-level files written by the upgrade run (clean at baseline, dirty
# after) are committed like any other path: the gitignore-backfill
# migrations (.gitignore, #2385), the merge-driver / diff-attribute
# migrations (.gitattributes)
# and the session-presence surfaces AGENTS.md / GEMINI.md (surface repair,
# #2491) all write at the root. A depth-based "no '/' → skip" rule plus a
# hand-kept allowlist drifted four times and left them dirty (#2492
# follow-up); ownership is the pre-run baseline, not the path depth.
_ROOT_FILES_UPGRADE_WRITES = [".gitignore", ".gitattributes", ".claudeignore", "AGENTS.md", "GEMINI.md"]


@pytest.mark.parametrize("path", _ROOT_FILES_UPGRADE_WRITES)
def test_eligible_accepts_root_files_upgrade_writes(tmp_path: Path, path: str) -> None:
    assert autocommit.is_upgrade_commit_eligible(path, tmp_path) is True


@pytest.mark.parametrize("path", ["README.md", "CLAUDE.md", "pyproject.toml"])
def test_eligible_root_files_are_not_special_cased_by_depth(tmp_path: Path, path: str) -> None:
    """Eligibility does not depend on path depth. Pre-existing operator edits
    to these files are kept out of the commit by the baseline (see
    ``test_prepare_upgrade_commit_files_excludes_preexisting_changes`` and
    the real-git test below), not by a filename or depth rule."""
    assert autocommit.is_upgrade_commit_eligible(path, tmp_path) is True


@pytest.mark.parametrize("path", [".gitignore", ".zshrc", "AGENTS.md", "README.md"])
def test_eligible_rejects_root_files_when_checkout_is_home(path: str) -> None:
    """When the checkout *is* ``$HOME`` (#3652 hazard) root-level files are the
    operator's dotfiles and are never committed, whatever their name."""
    assert autocommit.is_upgrade_commit_eligible(path, Path.home().resolve()) is False


def test_eligible_accepts_nested_paths_when_checkout_is_home(tmp_path: Path) -> None:
    """Only root-level files and ``~/.kittify`` are excluded in ``$HOME``;
    a nested project's own files remain eligible (unchanged behaviour)."""
    home = Path.home().resolve()
    assert autocommit.is_upgrade_commit_eligible("Code/demo/.kittify/metadata.yaml", home) is True


def test_eligible_rejects_parent_traversal(tmp_path: Path) -> None:
    assert autocommit.is_upgrade_commit_eligible("../secret.txt", tmp_path) is False


def test_eligible_accepts_kittify_in_non_home(tmp_path: Path) -> None:
    assert autocommit.is_upgrade_commit_eligible(".kittify/metadata.yaml", tmp_path) is True


def test_eligible_rejects_home_kittify(monkeypatch) -> None:
    home = Path.home().resolve()
    assert autocommit.is_upgrade_commit_eligible(".kittify/metadata.yaml", home) is False


# ---------------------------------------------------------------------------
# _prepare_upgrade_commit_files
# ---------------------------------------------------------------------------


def test_prepare_upgrade_commit_files_includes_root_files_written_by_the_run(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Root files dirty after the run but clean at baseline were written by
    the run and are part of the commit-set; root files already dirty at
    baseline are excluded — by the baseline, not by their depth."""
    project_path = tmp_path / "project"
    project_path.mkdir()

    monkeypatch.setattr(
        autocommit,
        "git_status_paths",
        lambda _repo: {
            ".kittify/metadata.yaml",
            "kitty-specs/001-test/tasks/WP01.md",
            "README.md",
            "CLAUDE.md",
            ".gitattributes",
            "AGENTS.md",
            "docs/guides/upgrade.md",
        },
    )

    files = autocommit.prepare_upgrade_commit_files(
        project_path,
        baseline_paths={"README.md", "CLAUDE.md"},
    )

    assert {str(path) for path in files} == {
        ".kittify/metadata.yaml",
        "kitty-specs/001-test/tasks/WP01.md",
        "docs/guides/upgrade.md",
        ".gitattributes",
        "AGENTS.md",
    }


def test_prepare_upgrade_commit_files_excludes_preexisting_changes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_path = tmp_path / "project"
    project_path.mkdir()

    monkeypatch.setattr(
        autocommit,
        "git_status_paths",
        lambda _repo: {
            ".kittify/metadata.yaml",
            "kitty-specs/001-test/tasks/WP01.md",
        },
    )

    files = autocommit.prepare_upgrade_commit_files(
        project_path,
        baseline_paths={"kitty-specs/001-test/tasks/WP01.md"},
    )

    assert [str(path) for path in files] == [".kittify/metadata.yaml"]


def test_prepare_upgrade_commit_files_skips_home_level_kittify(monkeypatch) -> None:
    project_path = Path.home().resolve()

    monkeypatch.setattr(
        autocommit,
        "git_status_paths",
        lambda _repo: {
            ".kittify/metadata.yaml",
            ".gitignore",
            ".zshrc",
            "Code/demo/.kittify/metadata.yaml",
            "Code/demo/kitty-specs/001-test/tasks/WP01.md",
        },
    )

    files = autocommit.prepare_upgrade_commit_files(project_path, baseline_paths=set())

    # ~/.kittify and root-level dotfiles never enter a commit when the
    # checkout is $HOME itself (#3652 hazard).
    assert {str(path) for path in files} == {
        "Code/demo/.kittify/metadata.yaml",
        "Code/demo/kitty-specs/001-test/tasks/WP01.md",
    }


def test_prepare_upgrade_commit_files_expands_untracked_directories(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_path = tmp_path / "project"
    skill_dir = project_path / ".agents" / "skills" / "new-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
    refs_dir = skill_dir / "references"
    refs_dir.mkdir()
    (refs_dir / "guide.md").write_text("guide\n", encoding="utf-8")

    backup_dir = project_path / ".kittify" / ".migration-backup"
    backup_dir.mkdir(parents=True)
    (backup_dir / "manifest.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(
        autocommit,
        "git_status_paths",
        lambda _repo: {
            ".agents/skills/new-skill",
            ".kittify/.migration-backup",
        },
    )

    files = autocommit.prepare_upgrade_commit_files(project_path, baseline_paths=set())

    assert [str(path) for path in files] == [
        ".agents/skills/new-skill/SKILL.md",
        ".agents/skills/new-skill/references/guide.md",
        ".kittify/.migration-backup/manifest.json",
    ]


def test_prepare_upgrade_commit_files_skips_empty_directories(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_path = tmp_path / "project"
    empty_dir = project_path / ".agents" / "skills" / "empty-skill"
    empty_dir.mkdir(parents=True)

    monkeypatch.setattr(
        autocommit,
        "git_status_paths",
        lambda _repo: {
            ".agents/skills/empty-skill",
        },
    )

    files = autocommit.prepare_upgrade_commit_files(project_path, baseline_paths=set())

    assert files == []


def test_prepare_skips_when_baseline_is_none(tmp_path: Path) -> None:
    """When baseline git status failed (None), skip auto-commit entirely."""
    files = autocommit.prepare_upgrade_commit_files(tmp_path, baseline_paths=None)
    assert files == []


def test_prepare_skips_when_current_status_fails(tmp_path: Path, monkeypatch) -> None:
    """When post-upgrade git status fails, skip auto-commit."""
    monkeypatch.setattr(autocommit, "git_status_paths", lambda _repo: None)
    files = autocommit.prepare_upgrade_commit_files(tmp_path, baseline_paths=set())
    assert files == []


# ---------------------------------------------------------------------------
# _auto_commit_upgrade_changes
# ---------------------------------------------------------------------------


def test_auto_commit_upgrade_changes_calls_safe_commit(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_path = tmp_path / "project"
    project_path.mkdir()

    monkeypatch.setattr(
        autocommit,
        "prepare_upgrade_commit_files",
        lambda _project, baseline_paths: [
            Path(".kittify/metadata.yaml"),
            Path("kitty-specs/001-test/tasks/WP01.md"),
        ],
    )

    captured: dict[str, object] = {}

    def _fake_safe_commit(**kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(autocommit, "safe_commit", _fake_safe_commit)
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *_args, **_kwargs: "main\n",
    )

    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=project_path,
        baseline_paths=set(),
        from_version="0.13.0",
        to_version="0.14.0",
    )

    assert committed is True
    assert warning is None
    assert committed_paths == [
        ".kittify/metadata.yaml",
        "kitty-specs/001-test/tasks/WP01.md",
    ]
    from specify_cli.core.commit_guard import GuardCapability

    assert captured["repo_root"] == project_path
    assert captured["worktree_root"] == project_path
    # T009: the upgrade flow constructs a ref-only CommitTarget (C-007) for the
    # current branch and asserts UPGRADE_BOOKKEEPING (no message-prefix channel).
    assert captured["target"].ref == "main"
    assert captured["capability"] is GuardCapability.UPGRADE_BOOKKEEPING
    assert captured["paths"] == (
        Path(".kittify/metadata.yaml"),
        Path("kitty-specs/001-test/tasks/WP01.md"),
    )
    assert "0.13.0 -> 0.14.0" in str(captured["message"])


def test_auto_commit_returns_warning_on_safe_commit_failure(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """When safe_commit raises the caller gets a warning string."""
    project_path = tmp_path / "project"
    project_path.mkdir()

    monkeypatch.setattr(
        autocommit,
        "prepare_upgrade_commit_files",
        lambda _project, baseline_paths: [Path("kitty-specs/001/WP01.md")],
    )
    monkeypatch.setattr(
        autocommit,
        "safe_commit",
        lambda **_kw: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=project_path,
        baseline_paths=set(),
        from_version="0.13.0",
        to_version="0.14.0",
    )

    assert committed is False
    assert warning is not None
    assert "review and commit manually" in warning
    assert committed_paths == ["kitty-specs/001/WP01.md"]


def test_auto_commit_noop_when_no_new_files(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """No files to commit → (False, [], None) with no safe_commit call."""
    monkeypatch.setattr(
        autocommit,
        "prepare_upgrade_commit_files",
        lambda _project, baseline_paths: [],
    )

    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=tmp_path,
        baseline_paths=set(),
        from_version="0.13.0",
        to_version="0.14.0",
    )

    assert committed is False
    assert committed_paths == []
    assert warning is None


def test_auto_commit_noop_when_baseline_is_none(
    tmp_path: Path,
) -> None:
    """None baseline propagates through to no-op (no accidental commits)."""
    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=tmp_path,
        baseline_paths=None,
        from_version="0.13.0",
        to_version="0.14.0",
    )

    assert committed is False
    assert committed_paths == []
    assert warning is None


def test_commit_set_is_porcelain_derived_not_hardcoded(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """#2105 regression pin: the commit-set must include EVERYTHING the run
    changed (manifest updates, newly-installed skills), never just
    .kittify/metadata.yaml. Guards against regressing to a hardcoded list."""
    checkout = tmp_path / "project"
    skill_dir = checkout / ".agents" / "skills" / "new-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Skill\n", encoding="utf-8")

    monkeypatch.setattr(
        autocommit,
        "git_status_paths",
        lambda _repo: {
            ".kittify/metadata.yaml",
            ".kittify/command-skills-manifest.json",
            ".agents/skills/new-skill",
        },
    )
    captured: dict[str, object] = {}

    def _fake_safe_commit(**kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(autocommit, "safe_commit", _fake_safe_commit)
    monkeypatch.setattr(subprocess, "check_output", lambda *_a, **_kw: "main\n")

    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=checkout,
        baseline_paths=set(),
        from_version="3.2.3",
        to_version="3.2.4",
    )

    assert committed is True
    assert warning is None
    assert set(committed_paths) == {
        ".kittify/metadata.yaml",
        ".kittify/command-skills-manifest.json",
        ".agents/skills/new-skill/SKILL.md",
    }


def test_commit_skipped_on_detached_head(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A detached-HEAD checkout has no branch to land the bookkeeping commit
    on — never guess a ref; skip with a warning instead."""
    monkeypatch.setattr(
        autocommit,
        "prepare_upgrade_commit_files",
        lambda _checkout, baseline_paths: [Path(".kittify/metadata.yaml")],
    )
    monkeypatch.setattr(
        autocommit,
        "safe_commit",
        lambda **_kw: (_ for _ in ()).throw(AssertionError("safe_commit must not run on detached HEAD")),
    )
    # `git branch --show-current` prints an empty line on detached HEAD.
    monkeypatch.setattr(subprocess, "check_output", lambda *_a, **_kw: "\n")

    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=tmp_path,
        baseline_paths=set(),
        from_version="3.2.3",
        to_version="3.2.4",
    )

    assert committed is False
    assert committed_paths == [".kittify/metadata.yaml"]
    assert warning == autocommit.DETACHED_HEAD_WARNING


def test_commit_skipped_when_branch_detection_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """When `git branch --show-current` raises, the commit is skipped with a
    warning — never fabricate "main" (FR-013/C7). A prior version of this
    behavior fell back to a hardcoded "main" ref and committed anyway; that
    risked landing upgrade churn on a branch the checkout was never on."""
    monkeypatch.setattr(
        autocommit,
        "prepare_upgrade_commit_files",
        lambda _checkout, baseline_paths: [Path(".kittify/metadata.yaml")],
    )
    monkeypatch.setattr(
        autocommit,
        "safe_commit",
        lambda **_kw: (_ for _ in ()).throw(AssertionError("safe_commit must not run when branch detection fails")),
    )
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *_a, **_kw: (_ for _ in ()).throw(subprocess.CalledProcessError(1, "git")),
    )

    committed, committed_paths, warning = autocommit.commit_touched_checkout(
        checkout=tmp_path,
        baseline_paths=set(),
        from_version="3.2.3",
        to_version="3.2.4",
    )

    assert committed is False
    assert committed_paths == [".kittify/metadata.yaml"]
    assert warning == autocommit.BRANCH_DETECTION_FAILED_WARNING


# ---------------------------------------------------------------------------
# upgrade() function – auto-commit wiring (no-migrations path)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# upgrade_worktrees_only — public entry point (tech-debt follow-up #2387)
# ---------------------------------------------------------------------------


def test_upgrade_worktrees_only_delegates_to_private_impl(tmp_path: Path, monkeypatch) -> None:
    """upgrade_worktrees_only() must call _upgrade_worktrees with an empty
    migrations list, forwarding target_version, dry_run, auto_commit and the worktree selection.

    This pins the public-method contract introduced as the #2387 follow-up:
    the no-migrations CLI path must no longer call the private ``_upgrade_worktrees``
    directly.
    """
    from specify_cli.upgrade.runner import MigrationRunner
    from specify_cli.upgrade.worktree_selection import WorktreeSelection

    project_path = tmp_path / "project"
    project_path.mkdir()

    calls: list[dict] = []

    def _fake_upgrade_worktrees(
        target_version: str,
        migrations: list,
        dry_run: bool,
        auto_commit: bool = False,
        worktree_selection: object = None,
    ) -> dict:
        calls.append(
            {
                "target_version": target_version,
                "migrations": migrations,
                "dry_run": dry_run,
                "auto_commit": auto_commit,
                "worktree_selection": worktree_selection,
            }
        )
        return {"warnings": [], "errors": []}

    runner = MigrationRunner(project_path)
    monkeypatch.setattr(runner, "_upgrade_worktrees", _fake_upgrade_worktrees)

    selection = WorktreeSelection.all()
    result = runner.upgrade_worktrees_only("3.9.0", dry_run=True, auto_commit=False, worktree_selection=selection)

    assert result == {"warnings": [], "errors": []}
    assert len(calls) == 1
    assert calls[0]["target_version"] == "3.9.0"
    assert calls[0]["migrations"] == []
    assert calls[0]["dry_run"] is True
    assert calls[0]["auto_commit"] is False
    assert calls[0]["worktree_selection"] is selection


def test_upgrade_worktrees_only_passes_auto_commit(tmp_path: Path, monkeypatch) -> None:
    """auto_commit=True is forwarded through the public entry point."""
    from specify_cli.upgrade.runner import MigrationRunner

    project_path = tmp_path / "project"
    project_path.mkdir()

    calls: list[dict] = []

    def _fake_upgrade_worktrees(
        target_version: str,
        migrations: list,
        dry_run: bool,
        auto_commit: bool = False,
        worktree_selection: object = None,
    ) -> dict:
        calls.append({"auto_commit": auto_commit})
        return {"warnings": [], "errors": []}

    runner = MigrationRunner(project_path)
    monkeypatch.setattr(runner, "_upgrade_worktrees", _fake_upgrade_worktrees)

    runner.upgrade_worktrees_only("3.9.0", dry_run=False, auto_commit=True)

    assert calls[0]["auto_commit"] is True
