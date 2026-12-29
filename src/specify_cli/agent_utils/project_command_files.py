"""Clear the generated project-local command files an earlier release left in this clone.

Releases before 3.1.2 wrote the slash commands into the project
(``.claude/commands/spec-kitty.*.md``, ``.gemini/commands/spec-kitty.*.toml`` ...).
Since 3.1.2 they live in the user's home agent folders, and Spec Kitty writes none
into a project. The stable 3.1.2 step removed a project's copies only where the
upgrading machine already held the global replacement, and recorded itself in the
committed ``metadata.yaml``; the agent folders were git-ignored, so every other
clone kept its own copies and never ran the step. An agent then offers the stale
project command beside the current global one.

Ownership: a file is cleared only when it is a regular file named ``spec-kitty.*``,
sits directly in a configured agent's command folder (or the legacy
``.codex/prompts``) and carries the version marker Spec Kitty stamps on every
command file it generates. The marker proves who created the file, not that it is
unchanged, and the agent folders were git-ignored, so git holds no copy of an edit.
Each cleared file is therefore **moved, never deleted**: copied verbatim under
:data:`ARCHIVE_REL` (a fresh timestamped folder per file, never overwriting an
earlier copy) and only then removed, through the destructive guard. A file without
the marker is the user's or unproven: it is kept and named. A command folder is
removed only when that leaves it empty.

Nothing outside the project is touched: a command folder reached through a link
(any path component from the project root down, so ``.windsurf`` linked to a shared
folder counts) is skipped whole and named, before anything in it is read. When the
archive location itself is reached through a link, or is not a directory, nothing
is cleared at all.

:func:`remove_generated_project_command_files` records nothing: a second call
finds no marked file left. It is for a project at or past 3.2.7 (the floor
``spec-kitty init`` and ``spec-kitty upgrade`` accept), so it needs no evidence
from the operator's home.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from specify_cli.agent_utils.directories import get_agent_dirs_for_project
from specify_cli.asset_preservation import guard_destructive_removal
from specify_cli.tool_surface.operations import OwnershipProof

__all__ = ["ARCHIVE_REL", "ProjectCommandCleanup", "remove_generated_project_command_files"]

#: Where cleared command files are kept (the ``.kittify/backups/<what>/`` convention).
ARCHIVE_REL = ".kittify/backups/project-command-files"
_COMMAND_FILE_PREFIX = "spec-kitty."
_VERSION_MARKER_PREFIX = "<!-- spec-kitty-command-version:"
_VERSION_MARKER_HEAD_LINES = 15
#: Codex prompts predate the Agent Skills surface; no configured agent names the folder now.
_LEGACY_CODEX_PROMPTS = (".codex", "prompts")


@dataclass(frozen=True)
class ProjectCommandCleanup:
    """What one pass did: lines for the operator, never a record on disk."""

    #: One line per file moved to the archive or emptied folder removed.
    changes: tuple[str, ...]
    #: Files and folders kept (unproven, or behind a link), and moves that failed.
    warnings: tuple[str, ...]
    #: Project-relative archive paths of the files moved, in order.
    archived: tuple[str, ...] = ()


class _EmptyDirectoryProver:
    """Prove that a command folder is empty and is not a link."""

    def prove(self, path: Path, project_path: Path) -> OwnershipProof | None:
        if path.is_symlink() or not path.is_dir() or any(path.iterdir()):
            return None
        return OwnershipProof("managed_path", f"empty-command-dir:{path.relative_to(project_path).as_posix()}")


class _ArchiveBranch:
    """Prover that never proves, so the guard copies the file to the archive before it removes it.

    The marker was already checked by the caller; the guard's proven branch deletes
    with no copy, and an edited file must survive.
    """

    def prove(self, path: Path, project_path: Path) -> OwnershipProof | None:  # noqa: ARG002 -- protocol shape; deliberately proves nothing
        return None


def _linked_component(project_path: Path, rel: str) -> str | None:
    """The first component of *rel*, from the project root down, that is a link; else ``None``."""
    current = project_path
    for part in Path(rel).parts:
        current = current / part
        if current.is_symlink():
            return current.relative_to(project_path).as_posix()
    return None


def _command_dirs(project_path: Path) -> tuple[list[Path], list[str]]:
    """The project's own command folders, and a warning per folder reached through a link.

    The configured agents' folders and the legacy Codex prompts. Every component from the
    project root down is checked before the folder is looked at, so a linked folder is
    never listed, read or changed.
    """
    pairs = [*get_agent_dirs_for_project(project_path), _LEGACY_CODEX_PROMPTS]
    found: list[Path] = []
    skipped: list[str] = []
    for agent_root, subdir in pairs:
        rel = f"{agent_root}/{subdir}"
        linked = _linked_component(project_path, rel)
        if linked is not None:
            warning = f"Left {rel}/ alone: {linked} is a link, and Spec Kitty changes no command file it reaches through a link"
            if warning not in skipped:
                skipped.append(warning)
            continue
        folder = project_path / rel
        if folder.is_dir() and folder not in found:
            found.append(folder)
    return found, skipped


def _archive_refusal(project_path: Path) -> str | None:
    """Why no file can be moved to the archive (a link or a non-directory on its path), else ``None``."""
    linked = _linked_component(project_path, ARCHIVE_REL)
    if linked is not None:
        return f"{linked} is a link"
    current = project_path
    for part in Path(ARCHIVE_REL).parts:
        current = current / part
        if os.path.lexists(current) and not current.is_dir():
            return f"{current.relative_to(project_path).as_posix()} is not a folder"
    return None


def _is_regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except OSError:
        return False


def _carries_version_marker(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8").splitlines()[:_VERSION_MARKER_HEAD_LINES]
    except (OSError, UnicodeDecodeError):
        return False
    return any(line.strip().startswith(_VERSION_MARKER_PREFIX) for line in head)


def _candidates(folder: Path) -> list[Path]:
    return sorted(entry for entry in folder.iterdir() if entry.name.startswith(_COMMAND_FILE_PREFIX))


def remove_generated_project_command_files(project_path: Path, *, dry_run: bool = False) -> ProjectCommandCleanup:
    """Move every marked ``spec-kitty.*`` command file in the project to the archive; keep and name the rest.

    With ``dry_run`` nothing is moved or removed: ``changes`` names what would be moved.
    """
    changes: list[str] = []
    archived: list[str] = []
    folders, warnings = _command_dirs(project_path)
    folders = [folder for folder in folders if _candidates(folder)]
    refusal = _archive_refusal(project_path)
    if refusal is not None and folders:
        names = ", ".join(f"{folder.relative_to(project_path).as_posix()}/" for folder in folders)
        warnings.append(
            f"Left the command files in {names} alone: their copies would go to {ARCHIVE_REL}/, but {refusal}. "
            "Make it a plain folder inside the project, then re-run `spec-kitty init`"
        )
        return ProjectCommandCleanup((), tuple(warnings))
    for folder in folders:
        for target in _candidates(folder):
            rel = target.relative_to(project_path).as_posix()
            if not (_is_regular_file(target) and _carries_version_marker(target)):
                warnings.append(
                    f"Kept {rel}: Spec Kitty no longer writes command files into a project, but this one carries no "
                    "Spec Kitty version marker; remove it yourself when you no longer need it"
                )
                continue
            if dry_run:
                changes.append(f"Would move {rel} to {ARCHIVE_REL}/ (generated command file; commands are installed in your home agent folder)")
                continue
            try:
                verdict = guard_destructive_removal(target, project_path, prover=_ArchiveBranch(), backup_parent=project_path / ARCHIVE_REL)
            except OSError as exc:
                warnings.append(f"Could not move {rel} to {ARCHIVE_REL}/: {exc}")
                continue
            if verdict.backup_path is None:  # pragma: no cover - the guard archives every present unproven path
                warnings.append(f"Kept {rel}: {verdict.reason}")
                continue
            copy = verdict.backup_path.relative_to(project_path).as_posix()
            # Tell the upgrade committer where the copy came from: a copy of a file git ignored
            # (3.2.7 ignored the agent folders whole) is then never committed (#5443, FR-020).
            from specify_cli.git.baseline_commit import record_upgrade_mutation

            record_upgrade_mutation(target, verdict.backup_path, is_move=True)
            archived.append(copy)
            changes.append(f"Moved {rel} to {copy} (generated command file; commands are installed in your home agent folder)")
        if dry_run:
            continue
        try:
            emptied = guard_destructive_removal(folder, project_path, prover=_EmptyDirectoryProver()).owned
        except OSError as exc:
            warnings.append(f"Could not remove the emptied folder {folder.relative_to(project_path).as_posix()}: {exc}")
            continue
        if emptied:
            changes.append(f"Removed the emptied folder {folder.relative_to(project_path).as_posix()}/")
    return ProjectCommandCleanup(tuple(changes), tuple(warnings), tuple(archived))
