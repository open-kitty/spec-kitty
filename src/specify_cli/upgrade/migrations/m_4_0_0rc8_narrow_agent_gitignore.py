"""Migration: replace whole-folder agent ignores with Spec Kitty's own files (#6474).

Spec Kitty used to add every agent folder to ``.gitignore`` (``.claude/``,
``.gemini/``, ``.kiro/`` ... for all agents, whatever ``--ai`` chose, plus
``.agents/skills/``). That silently hid files a team commits on purpose, such
as ``.claude/settings.json``, ``.claude/rules/`` and ``.kiro/steering/``.

This migration:

1. Removes those whole-folder lines, but only where Spec Kitty wrote them: in
   the run of entries after its ``# Added by Spec Kitty CLI (auto-managed)``
   marker, or after the header the 0.4.8 migration wrote. A matching line
   anywhere else is the operator's own and is kept, with a warning.
2. Writes the agent-files block (``GitignoreManager.sync_agent_block``) for the
   configured agents: secrets and runtime-state folders, generated command
   files and skill folders, generated session files.
3. Warns about untracked files that the removed lines used to hide and that
   git now shows. It does not add them anywhere; the operator decides.

The legacy entry list is frozen here, so what counts as "written by Spec Kitty"
never moves with the live registry. The block's content is live on purpose: it
follows the project's configured agents and skills manifest.
"""

from __future__ import annotations

from pathlib import Path

from specify_cli.agent_utils.ignore_narrowing import (
    LEGACY_AGENT_ENTRIES,
    NARROWING_ERRORS,
    narrow_agent_ignores,
    plan_narrowing,
)

from ..registry import MigrationRegistry
from .base import BaseMigration, MigrationResult

#: The rule itself lives in ``agent_utils.ignore_narrowing`` (``spec-kitty init`` runs it too);
#: ``LEGACY_AGENT_ENTRIES`` stays importable from here for the later migration that reads it.
__all__ = ["LEGACY_AGENT_ENTRIES", "MIGRATION_ID", "NarrowAgentGitignoreMigration"]

MIGRATION_ID = "4.0.0rc8_narrow_agent_gitignore"


@MigrationRegistry.register
class NarrowAgentGitignoreMigration(BaseMigration):
    """Ignore only Spec Kitty's own files in agent folders, for configured agents."""

    migration_id = MIGRATION_ID
    description = "Replace whole-folder agent ignores with Spec Kitty's generated files for configured agents (#6474)"
    target_version = "4.0.0rc8"

    def detect(self, project_path: Path) -> bool:
        try:
            content, updated, _removed, _rules = plan_narrowing(project_path)
        except NARROWING_ERRORS:
            return True  # apply() reports the cause once.
        return updated != (content or "")

    def can_apply(self, project_path: Path) -> tuple[bool, str]:
        if not project_path.exists():
            return False, f"Project path does not exist: {project_path}"
        try:
            plan_narrowing(project_path)
        except NARROWING_ERRORS as exc:
            return False, f".gitignore cannot be narrowed: {exc}"
        return True, ""

    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:
        try:
            outcome = narrow_agent_ignores(project_path, dry_run=dry_run)
        except NARROWING_ERRORS as exc:
            return MigrationResult(success=False, errors=[str(exc)])

        verb = "Would remove" if dry_run else "Removed"
        changes = [f"{verb} agent ignore line: '{line}'" for line in outcome.removed]
        if outcome.changed:
            changes.append(f"{'Would write' if dry_run else 'Wrote'} the Spec Kitty agent-files block in .gitignore")
        if not changes:
            changes.append("Agent ignore rules already narrow")

        return MigrationResult(
            success=True,
            changes_made=changes,
            warnings=outcome.warnings,
            manual_review_required=bool(outcome.warnings),
            preserved_paths=[str(project_path / ".gitignore")] if outcome.warnings else [],
        )
