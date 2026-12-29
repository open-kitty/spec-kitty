"""Remove generated project-local command files, deciding from the project's own stamp (#6954).

As of 3.1.2, slash commands (``spec-kitty.*.md``, ``spec-kitty.*.toml``, etc.) are
installed globally to the user's home agent directories, so per-project copies are
no longer needed. Removing them must preserve any user customization the CLI cannot
prove safe to delete.

A file that lacks the version marker is user-authored or unproven: it is preserved
in place and reported for manual review (the only "held" case). A file that carries
the marker is ours. In a project stamped at or past 3.1.2 it is removed whatever the
operator's home holds. In a project with no readable stamp, or one below 3.1.2, it is
removed only when the global runtime (``~/.kittify/missions/``) and the exact global
replacement file are present, and kept with a note otherwise.

``3.1.2_globalize_commands``, which decided from the operator's home alone, is
removed; its rules live here (ADR ``2026-10-17-1``, Amendment 2026-12-29).
"""

from __future__ import annotations

from pathlib import Path

from packaging.version import InvalidVersion, Version

from kernel.paths import to_posix
from specify_cli.agent_utils.directories import get_agent_dirs_for_project
from specify_cli.asset_preservation import CanonicalContentProver, guard_destructive_removal
from specify_cli.runtime.home import get_kittify_home
from specify_cli.tool_surface.operations import OwnershipProof

from ..metadata import ProjectMetadata
from ..registry import MigrationRegistry
from .base import BaseMigration, MigrationResult

#: The version from which commands are installed globally.
_GLOBALIZATION_BOUNDARY = "3.1.2"

_VERSION_MARKER_PREFIX = "<!-- spec-kitty-command-version:"
_VERSION_MARKER_HEAD_LINES = 15

_HOLD = "hold"
_KEEP = "keep"
_REMOVE = "remove"


def _agent_key_for_root(agent_root: str) -> str | None:
    """Return the agent key for a command-dir root, or ``None`` when it has none."""
    try:
        from specify_cli.agent_utils.directories import AGENT_DIR_TO_KEY  # noqa: PLC0415
    except Exception:
        return None
    key = AGENT_DIR_TO_KEY.get(agent_root)
    return key if isinstance(key, str) else None


class _EmptyDirectoryProver:
    """Prove that an agent command directory is empty and has no symlink identity."""

    def prove(self, path: Path, project_path: Path) -> OwnershipProof | None:
        if path.is_symlink() or not path.is_dir() or any(path.iterdir()):
            return None
        return OwnershipProof("managed_path", f"empty-command-dir:{path.relative_to(project_path).as_posix()}")


@MigrationRegistry.register
class StampGlobalizeCommandsMigration(BaseMigration):
    """Remove generated project-local commands based on the project's own stamp."""

    migration_id = "4.0.0rc8_stamp_globalize_commands"
    description = "Remove generated project-local command files using the project stamp, not the operator home"
    target_version = "4.0.0rc8"

    @staticmethod
    def _iter_agent_command_dirs(project_path: Path) -> list[tuple[str, str]]:
        """Return candidate command dirs, including legacy Codex prompt roots."""
        agent_dirs = list(get_agent_dirs_for_project(project_path))
        legacy_codex_dir = project_path / ".codex" / "prompts"
        if legacy_codex_dir.is_dir():
            agent_dirs.append((".codex", "prompts"))
        return agent_dirs

    def detect(self, project_path: Path) -> bool:
        """Return True if any project-local spec-kitty command file exists."""
        for agent_root, subdir in self._iter_agent_command_dirs(project_path):
            agent_dir = project_path / agent_root / subdir
            if agent_dir.is_dir() and any(candidate.name.startswith("spec-kitty.") for candidate in agent_dir.iterdir()):
                return True
        return False

    def can_apply(self, project_path: Path) -> tuple[bool, str]:
        del project_path  # every check happens per file inside apply()
        return True, ""

    @staticmethod
    def _global_runtime_present() -> bool:
        """Return True when the user-global runtime tree is available."""
        try:
            missions_dir = get_kittify_home() / "missions"
        except Exception:
            return False
        if not missions_dir.is_dir():
            return False
        return any(p.is_dir() for p in missions_dir.iterdir())

    @staticmethod
    def _is_generated_file(path: Path) -> bool:
        """Return True when the file head contains a spec-kitty version marker."""
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False
        return any(line.strip().startswith(_VERSION_MARKER_PREFIX) for line in content.splitlines()[:_VERSION_MARKER_HEAD_LINES])

    @staticmethod
    def _rel(path: Path, project_path: Path) -> str:
        return to_posix(path.relative_to(project_path))

    def _preserve(
        self,
        *,
        changes: list[str],
        preserved_paths: list[str],
        rel: str,
        reason: str,
        dry_run: bool,
    ) -> None:
        verb = "Would preserve" if dry_run else "Preserved"
        changes.append(f"{verb}: {rel} ({reason})")
        preserved_paths.append(rel)

    @staticmethod
    def _global_command_file_present(agent_root: str, subdir: str, filename: str) -> bool:
        """Ask the canonical owner for the exact global replacement file."""
        agent_key = _agent_key_for_root(agent_root)
        if agent_key is not None:
            try:
                from specify_cli.runtime.agent_commands import (  # noqa: PLC0415
                    get_global_command_dir,
                )

                return bool((get_global_command_dir(agent_key) / filename).is_file())
            except Exception:
                return False
        try:
            global_agent_dir = Path.home() / agent_root / subdir
        except Exception:
            return False
        return (global_agent_dir / filename).is_file()

    def _is_past_globalization_boundary(self, project_path: Path) -> bool:
        """Return whether the project stamp is past the globalization boundary."""
        metadata = ProjectMetadata.load(project_path / ".kittify")
        if metadata is None:
            return False
        try:
            return Version(metadata.version) >= Version(_GLOBALIZATION_BOUNDARY)
        except (InvalidVersion, TypeError):
            return False

    def _classify(
        self,
        *,
        target: Path,
        agent_root: str,
        subdir: str,
        runtime_present: bool,
        globalized: bool = False,
    ) -> tuple[str, str]:
        """Decide what to do with one project-local command file.

        Returns ``(action, reason)`` where *action* is ``"hold"`` (no version marker:
        operator-authored or unproven, held for manual review), ``"keep"`` (generated,
        but the global runtime or exact global replacement is absent) or ``"remove"``.
        The marker check comes first: only a missing marker means "customised". A
        stamped project (*globalized*) removes a generated file without machine evidence.
        """
        if not self._is_generated_file(target):
            return _HOLD, "no version marker (user-authored or unproven file)"
        if globalized:
            return _REMOVE, ""
        if not runtime_present:
            return _KEEP, "global runtime (~/.kittify/missions/) not found"
        if not self._global_command_file_present(agent_root, subdir, target.name):
            return _KEEP, f"no global equivalent at ~/{agent_root}/{subdir}/{target.name}"
        return _REMOVE, ""

    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:
        changes: list[str] = []
        warnings: list[str] = []
        preserved_paths: list[str] = []
        globalized = self._is_past_globalization_boundary(project_path)
        runtime_present = True if globalized else self._global_runtime_present()
        verb_keep = "Would keep" if dry_run else "Kept"

        for agent_root, subdir in self._iter_agent_command_dirs(project_path):
            agent_dir = project_path / agent_root / subdir
            if not agent_dir.is_dir():
                continue

            targets = sorted(candidate for candidate in agent_dir.iterdir() if candidate.name.startswith("spec-kitty."))
            for target in targets:
                rel = self._rel(target, project_path)
                action, reason = self._classify(
                    target=target,
                    agent_root=agent_root,
                    subdir=subdir,
                    runtime_present=runtime_present,
                    globalized=globalized,
                )
                if action == _HOLD:
                    self._preserve(
                        changes=changes,
                        preserved_paths=preserved_paths,
                        rel=rel,
                        reason=reason,
                        dry_run=dry_run,
                    )
                    continue
                if action == _KEEP:
                    changes.append(f"{verb_keep}: {rel} (generated; {reason})")
                    continue

                if dry_run:
                    changes.append(f"Would remove: {rel}")
                    continue

                try:
                    verdict = guard_destructive_removal(target, project_path, prover=CanonicalContentProver())
                except OSError as exc:
                    changes.append(f"Kept: {rel} (generated; unlink failed: {exc})")
                    warnings.append(f"Could not remove {rel}: {exc}")
                else:
                    if verdict.owned:
                        changes.append(f"Removed: {rel}")
                    else:
                        changes.append(f"Kept: {rel} (generated; {verdict.reason})")
                        warnings.append(verdict.diagnostic)

            if not dry_run and agent_dir.is_dir():
                try:
                    verdict = guard_destructive_removal(agent_dir, project_path, prover=_EmptyDirectoryProver())
                except OSError as exc:
                    warnings.append(f"Could not remove empty directory {self._rel(agent_dir, project_path)}: {exc}")
                else:
                    if verdict.owned:
                        changes.append(f"Removed empty directory: {self._rel(agent_dir, project_path)}")

        return MigrationResult(
            success=True,
            changes_made=changes,
            warnings=warnings,
            manual_review_required=bool(preserved_paths),
            preserved_paths=preserved_paths,
        )
