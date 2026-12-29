"""Migration 4.0.0rc10: remove the retired ``spec-kitty-event-log`` merge driver.

Earlier releases merged ``status.events.jsonl`` and ``decisions.events.jsonl`` with
``spec-kitty merge-driver-event-log``. Both histories now live in the Mission's ledger in
the Events services, nothing writes the files, and the command is gone. A line left in
``.gitattributes`` would still send a merge of an archived log to it, and the merge
attribute guard refuses a merge under a mapping Core does not declare.

Only Core's own lines and its own driver command are removed. No status log is read or
changed: one kept in a project stays as it is, and git merges it as text.
"""

from __future__ import annotations

from pathlib import Path

from ..registry import MigrationRegistry
from ._merge_driver_seeding import git_config
from .base import BaseMigration, MigrationResult

_CONFIG_SECTION = "merge.spec-kitty-event-log"
_DRIVER_COMMAND = "spec-kitty merge-driver-event-log %O %A %B"

#: The ``.gitattributes`` lines earlier releases wrote for the retired driver.
RETIRED_ENTRIES: frozenset[str] = frozenset(
    {
        "kitty-specs/**/status.events.jsonl merge=spec-kitty-event-log",
        "kitty-specs/**/decisions.events.jsonl merge=spec-kitty-event-log",
    }
)


def _attribute_lines(project_path: Path) -> list[str]:
    """The lines of ``.gitattributes`` with their own line endings (empty without the file)."""
    path = project_path / ".gitattributes"
    return path.read_bytes().decode("utf-8").splitlines(keepends=True) if path.is_file() else []


def _retired_lines(project_path: Path) -> list[str]:
    return sorted({line.strip() for line in _attribute_lines(project_path)} & RETIRED_ENTRIES)


def _driver_configured(project_path: Path) -> bool:
    return (project_path / ".git").exists() and git_config(project_path, "--get", f"{_CONFIG_SECTION}.driver") == _DRIVER_COMMAND


@MigrationRegistry.register
class RetireEventLogMergeDriverMigration(BaseMigration):
    """Remove the event-log driver's ``.gitattributes`` lines and its local git config."""

    migration_id = "4.0.0rc10_retire_event_log_merge_driver"
    description = "Remove the retired status and decision log merge driver from .gitattributes and the local git config"
    target_version = "4.0.0rc10"
    # The git config half exists per clone, so each clone settles it for itself.
    clone_local_effect = True

    def detect(self, project_path: Path) -> bool:
        return bool(_retired_lines(project_path)) or _driver_configured(project_path)

    def can_apply(self, project_path: Path) -> tuple[bool, str]:
        if not project_path.exists():
            return False, f"Project path does not exist: {project_path}"
        return True, ""

    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:
        retired = _retired_lines(project_path)
        configured = _driver_configured(project_path)
        if dry_run:
            planned = [f"Would remove .gitattributes entry: {line}" for line in retired]
            if configured:
                planned.append(f"Would remove git config section {_CONFIG_SECTION}")
            return MigrationResult(success=True, changes_made=planned)

        if retired:
            kept = [line for line in _attribute_lines(project_path) if line.strip() not in RETIRED_ENTRIES]
            (project_path / ".gitattributes").write_bytes("".join(kept).encode("utf-8"))
        changes = [f"Removed .gitattributes entry: {line}" for line in retired]
        if configured:
            if git_config(project_path, "--remove-section", _CONFIG_SECTION) is None:
                return MigrationResult(success=False, changes_made=changes, errors=[f"git config --local --remove-section {_CONFIG_SECTION} failed"])
            changes.append(f"Removed git config section {_CONFIG_SECTION}")
        return MigrationResult(success=True, changes_made=changes)
