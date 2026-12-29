"""Migration: remove the generated copies of surfaces Core 4.0.0 no longer generates (FR-006, FR-011).

The rule lives in :mod:`specify_cli.skills.generated_copy_removal`, which ``spec-kitty init``
on an existing project also calls: a copy is removed only when its manifest records it
and its bytes still hash to the recorded hash; every other copy is kept and named.

Clone-local: the copies are git-ignored per-clone output, so every clone removes its
own on its next ``upgrade``. ``apply()`` is idempotent: a second run finds nothing
proven left to remove. Neither manifest is edited.
"""

from __future__ import annotations

from pathlib import Path

from specify_cli.skills.generated_copy_removal import generated_copies_left, has_proven_generated_copies, remove_proven_generated_copies

from ..registry import MigrationRegistry
from .base import BaseMigration, MigrationResult

__all__ = [
    "RemovePackRenderedCopiesMigration",
    "generated_copies_left",
]


@MigrationRegistry.register
class RemovePackRenderedCopiesMigration(BaseMigration):
    """Remove the manifest-proven, unchanged copies of surfaces Core 4.0.0 no longer generates."""

    migration_id = "4.0.0_remove_pack_rendered_commands"
    description = "Remove unchanged generated copies of the charter command skill and agent profiles"
    # The release this change ships in: the working version stays 4.0.0rc10 until it is
    # qualified (Operator ruling 21 December 2026). A target above the run's requested
    # target is out of scope for that run, so 4.0.0 would never run on an upgrade to it.
    target_version = "4.0.0rc10"
    clone_local_effect = True  # the copies are git-ignored per-clone output; every clone removes its own

    def detect(self, project_path: Path) -> bool:
        return has_proven_generated_copies(project_path)

    def can_apply(self, project_path: Path) -> tuple[bool, str]:
        del project_path
        return True, ""

    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:
        outcome = remove_proven_generated_copies(project_path, dry_run=dry_run)
        return MigrationResult(
            success=not outcome.errors,
            changes_made=list(outcome.changes),
            errors=list(outcome.errors),
            warnings=list(outcome.warnings),
        )
