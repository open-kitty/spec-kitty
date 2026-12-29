"""Remove the generated copies of surfaces Core no longer generates, where a manifest proves them.

Releases up to 3.2.7 rendered files from the pack Core then bundled:

* **Agent-profile files** (``.claude/agents/<id>.md``, ``.codex/agents/<id>.toml`` ...), each
  recorded in ``.kittify/agent_profiles_manifest.json``. Core projects none now, so the
  agent would keep loading profiles of a pack this project no longer has.
* **Command skills of commands Core no longer renders**
  (``.agents/skills/spec-kitty-charter/SKILL.md``; ``shims.registry.UNRENDERED_COMMANDS``),
  recorded in ``.kittify/command-skills-manifest.json``.

Ownership (Operator, 20 December 2026: "Remove proven, keep rest"): a copy is removed
only when its manifest records it **and** its bytes still hash to the recorded hash.
Any other copy -- edited, recorded by no manifest, behind a link, not a regular file --
is kept untouched and named in a warning. Nothing is retired by name, and an unreadable
manifest proves nothing (every copy it would cover is kept).

Never touched: the incumbent governance paths, ``.kittify/overrides/``,
``.kittify/config.yaml`` and either manifest. The tracked records are the proof every
other clone needs to remove its own unchanged copy, and the profile manifest's records
keep the ``.gitignore`` lines of the profile copies
(``agent_utils.ignore_entries.recorded_profile_copies``).

The copies are git-ignored per-clone output, so each clone removes its own.
:func:`remove_proven_generated_copies` records nothing: a second call finds nothing
proven left to remove. ``spec-kitty init`` on an existing project calls it, and so does
the upgrade step ``4.0.0_remove_pack_rendered_commands`` while it exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from specify_cli.asset_preservation import guard_destructive_removal
from specify_cli.tool_surface.operations import OwnershipProof

__all__ = [
    "GeneratedCopyRemoval",
    "generated_copies_left",
    "has_proven_generated_copies",
    "remove_proven_generated_copies",
]

_COMMAND_SKILL = "command skill"
_AGENT_PROFILE = "agent profile"


@dataclass(frozen=True)
class _GeneratedCopy:
    """A file an earlier release generated for a surface Core no longer generates."""

    path: str  # project-relative, POSIX
    surface: str
    recorded_hash: str | None  # the manifest's sha256, or ``None`` when no manifest records it
    command: str | None = None  # the command, for a command-skill copy

    def proven(self, project_path: Path) -> bool:
        """Recorded, a regular file reached through no link, and byte-identical to the recorded hash."""
        if self.recorded_hash is None:
            return False
        target = project_path / self.path
        if not _plain_file_inside(project_path, target):
            return False
        from specify_cli.skills.manifest_store import fingerprint_file

        try:
            digest: str = fingerprint_file(target)
            return digest == self.recorded_hash.removeprefix("sha256:")
        except OSError:
            return False


def _plain_file_inside(project_path: Path, target: Path) -> bool:
    """A regular file under ``project_path`` with no symlink on the way (never follow a link out)."""
    current = project_path
    for part in target.relative_to(project_path).parts:
        current = current / part
        if current.is_symlink():
            return False
    return target.is_file()


def _command_skill_copies(project_path: Path) -> tuple[list[_GeneratedCopy], list[str]]:
    """The command-skill copies of commands Core does not render, and any read problem."""
    from specify_cli.shims.registry import UNRENDERED_COMMANDS
    from specify_cli.skills import manifest_store
    from specify_cli.skills.command_skill_names import command_skill_rel_path, legacy_command_skill_rel_path
    from specify_cli.skills.manifest_errors import ManifestError

    problems: list[str] = []
    try:
        manifest = manifest_store.load(project_path)
        recorded = {entry.path: entry.content_hash for entry in manifest.entries}
    except (ManifestError, OSError, ValueError) as exc:
        recorded = {}
        problems.append(f".kittify/command-skills-manifest.json is unreadable ({exc}); no command-skill copy is proven, none removed")
    copies: list[_GeneratedCopy] = []
    for command in sorted(UNRENDERED_COMMANDS):
        for rel in (command_skill_rel_path(command), legacy_command_skill_rel_path(command)):
            copies.append(_GeneratedCopy(rel, _COMMAND_SKILL, recorded.get(rel), command))
    return copies, problems


def _profile_manifest_problem(project_path: Path) -> list[str]:
    """One warning when the profile manifest is present but unreadable (it then proves no copy)."""
    import json

    manifest = project_path / _MANIFESTS[_AGENT_PROFILE]
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        return [f"{_MANIFESTS[_AGENT_PROFILE]} is unreadable ({exc}); no agent-profile copy is proven, none removed"]
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return [f"{_MANIFESTS[_AGENT_PROFILE]} has no list of entries; no agent-profile copy is proven, none removed"]
    return []


def _profile_copies(project_path: Path) -> tuple[list[_GeneratedCopy], list[str]]:
    """Recorded profile copies; one outside a configured agent's profile location is never a candidate.

    The manifest is a tracked file: what it names is only a claim. A copy counts only at
    ``<agent root>/agents/<name><suffix>`` of an agent the project configures; any other
    recorded path (``.kittify/``, the project root, another agent's folder) is kept and reported.
    """
    from specify_cli.agent_utils.ignore_entries import ignored_agent_keys, profile_location_agent, recorded_profile_copies
    from specify_cli.core.agent_config import AgentConfigError

    try:
        configured = set(ignored_agent_keys(project_path))
    except AgentConfigError as exc:
        return [], [f".kittify/config.yaml is unreadable ({exc}); no agent-profile copy is removed"]
    copies: list[_GeneratedCopy] = []
    problems: list[str] = _profile_manifest_problem(project_path)
    for path, digest in recorded_profile_copies(project_path):
        if profile_location_agent(path) in configured:
            copies.append(_GeneratedCopy(path, _AGENT_PROFILE, digest))
        elif (project_path / path).exists() or (project_path / path).is_symlink():
            problems.append(f"Kept {path}: the agent-profile manifest records it, but it is not a profile location of a configured agent")
    return copies, problems


def _candidates(project_path: Path) -> tuple[list[_GeneratedCopy], list[str]]:
    commands, problems = _command_skill_copies(project_path)
    profiles, profile_problems = _profile_copies(project_path)
    return [*commands, *profiles], [*problems, *profile_problems]


def _present(project_path: Path, copy: _GeneratedCopy) -> bool:
    target = project_path / copy.path
    return target.is_symlink() or target.exists()


def _removable_copies(project_path: Path) -> list[_GeneratedCopy]:
    """The present copies a manifest proves generated and unchanged (what :meth:`apply` removes)."""
    candidates, _problems = _candidates(project_path)
    return [copy for copy in candidates if _present(project_path, copy) and copy.proven(project_path)]


def generated_copies_left(project_path: Path) -> list[str]:
    """Copies of no-longer-generated surfaces still on disk (existence only), for ``upgrade``'s notice."""
    candidates, _problems = _candidates(project_path)
    return sorted({copy.path for copy in candidates if _present(project_path, copy)})


def _kept_warning(copy: _GeneratedCopy) -> str:
    why = "no manifest records it" if copy.recorded_hash is None else "it differs from what Spec Kitty generated, or is not a plain file"
    return f"Kept {copy.path}: Spec Kitty no longer generates this {copy.surface}, but {why}; remove it yourself when you no longer need it"


_MANIFESTS = {_COMMAND_SKILL: ".kittify/command-skills-manifest.json", _AGENT_PROFILE: ".kittify/agent_profiles_manifest.json"}


@dataclass(frozen=True)
class _CopyProver:
    """Ownership of one copy: its manifest record still proves it (re-checked at removal time)."""

    copy: _GeneratedCopy

    def prove(self, path: Path, project_path: Path) -> OwnershipProof | None:
        if path != project_path / self.copy.path or not self.copy.proven(project_path):
            return None
        return OwnershipProof("manifest", f"{_MANIFESTS[self.copy.surface]}:{self.copy.path}")


def _remove_copy(project_path: Path, copy: _GeneratedCopy) -> bool:
    """Remove *copy* through the destructive guard; ``False`` when the guard kept it."""
    target = project_path / copy.path
    if not guard_destructive_removal(target, project_path, prover=_CopyProver(copy)).owned:
        return False
    parent = target.parent
    # Only the folder this copy alone filled (a command skill's own folder, or an emptied
    # ``.<agent>/agents/``); a folder holding anything else is left as it is.
    if parent != project_path and not any(parent.iterdir()):
        parent.rmdir()
    return True


@dataclass(frozen=True)
class GeneratedCopyRemoval:
    """What one pass did: lines for the operator, never a record on disk."""

    #: One line per copy removed (or, on a dry run, that would be removed).
    changes: tuple[str, ...]
    #: Copies kept because nothing proves them unchanged, and manifest read problems.
    warnings: tuple[str, ...]
    #: Proven copies that could not be removed (an operating-system error).
    errors: tuple[str, ...]
    #: Project-relative paths of the copies removed (empty on a dry run).
    removed: tuple[str, ...] = ()


def remove_proven_generated_copies(project_path: Path, *, dry_run: bool = False) -> GeneratedCopyRemoval:
    """Remove every present copy a manifest proves generated and unchanged; keep and name the rest."""
    candidates, problems = _candidates(project_path)
    present = [copy for copy in candidates if _present(project_path, copy)]
    proven = [copy for copy in present if copy.proven(project_path)]
    warnings = [*problems, *(_kept_warning(copy) for copy in present if copy not in proven)]
    if dry_run:
        return GeneratedCopyRemoval(tuple(f"Would remove {copy.path}" for copy in proven), tuple(warnings), ())
    changes: list[str] = []
    errors: list[str] = []
    removed: list[str] = []
    for copy in proven:
        try:
            was_removed = _remove_copy(project_path, copy)
        except OSError as exc:
            errors.append(f"Could not remove {copy.path}: {exc}")
            continue
        if not was_removed:
            warnings.append(_kept_warning(copy))
            continue
        removed.append(copy.path)
        changes.append(f"Removed {copy.path} ({copy.surface} Spec Kitty no longer generates; unchanged since it was generated)")
    return GeneratedCopyRemoval(tuple(changes), tuple(warnings), tuple(errors), tuple(removed))


def has_proven_generated_copies(project_path: Path) -> bool:
    """Whether a pass would remove anything (what the upgrade step's ``detect()`` asks)."""
    return bool(_removable_copies(project_path))
