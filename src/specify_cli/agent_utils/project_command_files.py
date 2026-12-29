"""Remove the generated project-local command files an earlier release left in this clone.

Releases before 3.1.2 wrote the slash commands into the project
(``.claude/commands/spec-kitty.*.md``, ``.gemini/commands/spec-kitty.*.toml`` ...).
Since 3.1.2 they live in the user's home agent folders, and Spec Kitty writes none
into a project. The stable 3.1.2 step removed a project's copies only where the
upgrading machine already held the global replacement, and recorded itself in the
committed ``metadata.yaml``; the agent folders were git-ignored, so every other
clone kept its own copies and never ran the step. An agent then offers the stale
project command beside the current global one.

Ownership: a file is removed only when it is named ``spec-kitty.*``, sits directly
in a configured agent's command folder (or the legacy ``.codex/prompts``) and
carries the version marker Spec Kitty stamps on every command file it generates;
the removal goes through the destructive guard, which checks the marker again. A
file without the marker is the user's or unproven: it is kept and named. A command
folder is removed only when that leaves it empty.

:func:`remove_generated_project_command_files` records nothing: a second call
finds no marked file left. It is for a project at or past 3.2.7 (the floor
``spec-kitty init`` and ``spec-kitty upgrade`` accept), so it needs no evidence
from the operator's home.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from specify_cli.agent_utils.directories import get_agent_dirs_for_project
from specify_cli.asset_preservation import CanonicalContentProver, guard_destructive_removal
from specify_cli.tool_surface.operations import OwnershipProof

__all__ = ["ProjectCommandCleanup", "remove_generated_project_command_files"]

_COMMAND_FILE_PREFIX = "spec-kitty."
_VERSION_MARKER_PREFIX = "<!-- spec-kitty-command-version:"
_VERSION_MARKER_HEAD_LINES = 15
#: Codex prompts predate the Agent Skills surface; no configured agent names the folder now.
_LEGACY_CODEX_PROMPTS = (".codex", "prompts")


@dataclass(frozen=True)
class ProjectCommandCleanup:
    """What one pass did: lines for the operator, never a record on disk."""

    #: One line per file or emptied folder removed.
    changes: tuple[str, ...]
    #: Files kept because nothing proves Spec Kitty generated them, and removals that failed.
    warnings: tuple[str, ...]


class _EmptyDirectoryProver:
    """Prove that a command folder is empty and is not a link."""

    def prove(self, path: Path, project_path: Path) -> OwnershipProof | None:
        if path.is_symlink() or not path.is_dir() or any(path.iterdir()):
            return None
        return OwnershipProof("managed_path", f"empty-command-dir:{path.relative_to(project_path).as_posix()}")


def _command_dirs(project_path: Path) -> list[Path]:
    """The project's command folders that exist: the configured agents', and legacy Codex prompts."""
    pairs = [*get_agent_dirs_for_project(project_path), _LEGACY_CODEX_PROMPTS]
    found: list[Path] = []
    for agent_root, subdir in pairs:
        folder = project_path / agent_root / subdir
        if folder.is_dir() and not folder.is_symlink() and folder not in found:
            found.append(folder)
    return found


def _carries_version_marker(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8").splitlines()[:_VERSION_MARKER_HEAD_LINES]
    except (OSError, UnicodeDecodeError):
        return False
    return any(line.strip().startswith(_VERSION_MARKER_PREFIX) for line in head)


def remove_generated_project_command_files(project_path: Path) -> ProjectCommandCleanup:
    """Remove every marked ``spec-kitty.*`` command file in the project; keep and name the rest."""
    changes: list[str] = []
    warnings: list[str] = []
    for folder in _command_dirs(project_path):
        candidates = sorted(entry for entry in folder.iterdir() if entry.name.startswith(_COMMAND_FILE_PREFIX))
        if not candidates:
            continue
        for target in candidates:
            rel = target.relative_to(project_path).as_posix()
            if not _carries_version_marker(target):
                warnings.append(
                    f"Kept {rel}: Spec Kitty no longer writes command files into a project, but this one carries no "
                    "Spec Kitty version marker; remove it yourself when you no longer need it"
                )
                continue
            try:
                verdict = guard_destructive_removal(target, project_path, prover=CanonicalContentProver())
            except OSError as exc:
                warnings.append(f"Could not remove {rel}: {exc}")
                continue
            if verdict.owned:
                changes.append(f"Removed {rel} (generated command file; commands are installed in your home agent folder)")
            else:
                warnings.append(f"Kept {rel}: {verdict.reason}")
        try:
            emptied = guard_destructive_removal(folder, project_path, prover=_EmptyDirectoryProver()).owned
        except OSError as exc:
            warnings.append(f"Could not remove the emptied folder {folder.relative_to(project_path).as_posix()}: {exc}")
            continue
        if emptied:
            changes.append(f"Removed the emptied folder {folder.relative_to(project_path).as_posix()}/")
    return ProjectCommandCleanup(tuple(changes), tuple(warnings))
