"""#5443 / FR-022 -- the upgrade commit carries the migration's own ``git rm --cached``.

The collector (``migration_index_untracks``) and the commit it feeds must record a
migration's own untrack of a committed, now-ignored file, or the file stays tracked
and ignored at once. The end-to-end tests that drove this through ``spec-kitty
upgrade --yes`` rode ``3.2.0rc35_kittify_runtime_git_hygiene``, removed with the
migrations below the 3.2.7 upgrade floor; no migration a supported project still
runs untracks a committed file. The collector and the commit path are pinned
in-process below.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.upgrade._legacy_upgrade_fixture import (
    MARKED_COMMAND_FILE,
    build_legacy,
    git,
)

pytestmark = [pytest.mark.git_repo, pytest.mark.non_sandbox, pytest.mark.regression]

_SKILL = ".agents/skills/spec-kitty.plan/SKILL.md"
_SKILL_BYTES = "demo skill\n"
#: A committed local-runtime file, as a project carries it.
_RUNTIME = ".kittify/encoding-provenance/global.jsonl"
_RUNTIME_BYTES = '{"path": "src/app.py"}\n'
_EXTRA = {_SKILL: _SKILL_BYTES, _RUNTIME: _RUNTIME_BYTES, ".claude/commands/spec-kitty.implement.md": MARKED_COMMAND_FILE}


def _legacy(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    return build_legacy(tmp_path, agents=["claude"], gitignore=".kittify/workspaces/\n", home="warm", extra_files=_EXTRA)


def test_only_ignored_present_non_baseline_deletions_are_the_migrations_untracks(tmp_path: Path) -> None:
    """The collector keeps a staged deletion only when the file is on disk, now ignored, and was clean at baseline."""
    from specify_cli.git.baseline_commit import capture_upgrade_baseline, migration_index_untracks

    project, env = _legacy(tmp_path)
    git(project, env, "rm", "--cached", "-q", "--", "docs/old.md")  # operator's, before the run
    baseline = capture_upgrade_baseline(project)
    assert baseline is not None
    # what a migration then does: untrack one ignored file, one not-ignored file, one file that is gone
    (project / ".gitignore").write_text(".kittify/workspaces/\n.agents/skills/\n", encoding="utf-8")
    git(project, env, "rm", "--cached", "-q", "--", _SKILL, "src/app.py")
    git(project, env, "rm", "-q", "--", "kitty-specs/001-demo/meta.json")
    assert migration_index_untracks(project, baseline) == [Path(_SKILL)]
    assert migration_index_untracks(project, None) == []
