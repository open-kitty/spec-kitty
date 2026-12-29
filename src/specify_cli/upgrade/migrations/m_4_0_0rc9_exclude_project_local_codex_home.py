"""Migration: keep a project-local Codex home out of git in every clone (#7729).

``4.0.0rc8_narrow_agent_gitignore`` replaced the whole-folder agent lines with
Spec Kitty's own files. A project whose ``.codex/`` is also a Codex home
(``CODEX_HOME=<project>/.codex``, advice Spec Kitty once gave) then had its
personal Codex state shown as untracked.

The committed agent-files block now ignores the Codex home state that is never
team config (``agent_utils.codex_home.CODEX_HOME_STATE_ENTRIES``). What the
block cannot decide is ``.codex/config.toml``: shared config in a plain project
folder, personal config in a Codex home. That is decided here, per clone: when
this clone's ``.codex/`` is a Codex home and git shows files from it, the
project's ``.codex/`` is added to the clone's common-dir ``.git/info/exclude``
(never committed) as a rule anchored at the project, so a sibling project's
team ``.codex/`` in the same repository stays visible. Files already committed
there stay tracked.

The effect lives outside version control, so the migration is clone-local: it
is pending in every clone until it has excluded a Codex home there. On the
upgrade path a clone without one is not settled (``detect()`` is False, so the
run records nothing that settles it) and is checked again on its next upgrade.
A clone seeded by ``spec-kitty init`` is the exception: the init seed records
every clone-local step whose ``detect()`` is False as done, so a Codex home that
appears there later is covered by the committed block only (``config.toml``
stays visible; tracked in #7782). An operator's own higher-precedence rule that
un-ignores ``.codex/`` (``!.codex/`` in a ``.gitignore``) wins over the exclude
rule: the step warns and succeeds rather than failing every upgrade. A narrower
negation (``!.codex/config.toml``) is pre-empted by the folder rule, since git
does not descend into an excluded folder; the note names ``git add -f``. Listing the other
agent-folder files git now shows is ``4.0.0rc9_report_newly_visible_agent_files``.
"""

from __future__ import annotations

from pathlib import Path

from specify_cli.agent_utils.codex_home_exclusion import codex_dir_from_root, codex_home_is_exposed, exclude_project_local_codex_home
from specify_cli.core.git_ops import is_git_repo

from ..registry import MigrationRegistry
from .base import BaseMigration, MigrationResult

__all__ = ["MIGRATION_ID", "ExcludeProjectLocalCodexHomeMigration", "codex_dir_from_root"]

MIGRATION_ID = "4.0.0rc9_exclude_project_local_codex_home"


@MigrationRegistry.register
class ExcludeProjectLocalCodexHomeMigration(BaseMigration):
    """Exclude a Codex-home ``.codex/`` in this clone's ``.git/info/exclude`` (#7729)."""

    migration_id = MIGRATION_ID
    description = "Keep a project-local Codex home out of git in every clone (#7729)"
    target_version = "4.0.0rc9"
    clone_local_effect = True  # effect is .git/info/exclude, never a committed file

    def detect(self, project_path: Path) -> bool:
        """Whether this clone's ``.codex/`` is a Codex home that git shows files from."""
        return codex_home_is_exposed(project_path)

    def can_apply(self, project_path: Path) -> tuple[bool, str]:
        if not is_git_repo(project_path):
            return False, "Not a git repository"
        return True, ""

    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:
        if not is_git_repo(project_path):
            return MigrationResult(success=True, changes_made=["Skipped: not a git repository"])
        outcome = exclude_project_local_codex_home(project_path, dry_run=dry_run)
        if not outcome.changes and not outcome.errors:
            return MigrationResult(success=True, changes_made=["No Codex home to exclude in this clone"])
        return MigrationResult(
            success=not outcome.errors,
            changes_made=list(outcome.changes),
            errors=list(outcome.errors),
            warnings=list(outcome.warnings),
            manual_review_required=outcome.manual_review_required,
        )
