"""Keep a project-local Codex home out of git in this clone (#7729).

Narrowing the agent ignore lines (``agent_utils.ignore_narrowing``) replaces the
whole-folder ``.codex/`` line with Spec Kitty's own files. A project whose
``.codex/`` is also a Codex home (``CODEX_HOME=<project>/.codex``, advice Spec
Kitty once gave) would then show its personal Codex state as untracked.

The committed agent-files block ignores the Codex home state that is never team
config (``agent_utils.codex_home.CODEX_HOME_STATE_ENTRIES``). What the block
cannot decide is ``.codex/config.toml``: shared config in a plain project folder,
personal config in a Codex home. That is decided here, per clone: when this
clone's ``.codex/`` is a Codex home and git shows files from it, the project's
``.codex/`` is added to the clone's common-dir ``.git/info/exclude`` (never
committed) as a rule anchored at the project, so a sibling project's team
``.codex/`` in the same repository stays visible. Files already committed there
stay tracked.

An operator's own higher-precedence rule that un-ignores ``.codex/`` (``!.codex/``
in a ``.gitignore``) wins over the exclude rule: the result warns and succeeds. A
narrower negation (``!.codex/config.toml``) is pre-empted by the folder rule,
since git does not descend into an excluded folder; the note names ``git add -f``.

:func:`exclude_project_local_codex_home` records nothing: once the rule hides the
folder, git shows no file from it and a second call does nothing. ``spec-kitty
init`` on an existing project calls it after the narrowing, and so does the
upgrade step ``4.0.0rc9_exclude_project_local_codex_home`` while it exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from kernel.git import GitCommandError, status_entries, untracked_paths
from kernel.git_topology import GitTopologyError, git_toplevel_uncached
from specify_cli.agent_utils.codex_home import CODEX_DIR, is_codex_home
from specify_cli.core.git_ops import exclude_from_git_index, git_exclude_file, is_git_repo

__all__ = [
    "CodexHomeExclusion",
    "codex_dir_from_root",
    "codex_home_is_exposed",
    "exclude_project_local_codex_home",
]

_EXCLUSION_NOTE = (
    "This clone's .codex/ folder is a Codex home (CODEX_HOME state found), so it was added to .git/info/exclude "
    "to keep its personal files out of git in this clone only. Files already committed under .codex/ stay tracked; "
    "use 'git add -f' to add a new team file there."
)


def codex_dir_from_root(project_path: Path) -> str | None:
    """The project's ``.codex/`` as a path relative to the repository top level, or ``None`` outside a repository."""
    try:
        top = git_toplevel_uncached(project_path)
        prefix = project_path.resolve().relative_to(top).as_posix()
    except (GitTopologyError, OSError, ValueError):
        return None
    return CODEX_DIR if prefix == "." else f"{prefix}/{CODEX_DIR}"


def _visible_codex_files(project_path: Path, codex_dir: str) -> list[str]:
    """Untracked, unignored files git shows under the project's ``.codex/`` (repository-root paths)."""
    try:
        entries = status_entries(project_path, pathspecs=[CODEX_DIR], untracked="all", optional_locks=False)
    except (GitCommandError, OSError, ValueError):
        return []
    return sorted(path for path in (entry.path.as_posix() for entry in entries if entry.xy == "??") if path.startswith(codex_dir))


def _exposed_codex_home(project_path: Path) -> tuple[str, list[str]] | None:
    """``(codex dir from root, visible files)`` when this clone's Codex home shows files, else ``None``."""
    if not (project_path / CODEX_DIR).is_dir() or not is_codex_home(project_path):
        return None
    codex_dir = codex_dir_from_root(project_path)
    if codex_dir is None:
        return None
    visible = _visible_codex_files(project_path, codex_dir)
    return (codex_dir, visible) if visible else None


def _exclude_has_rule(project_path: Path, rule: str) -> bool:
    """Whether the common-dir ``info/exclude`` holds *rule* as a line of its own."""
    exclude_file = git_exclude_file(project_path)
    if exclude_file is None:
        return False
    try:
        return rule in exclude_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False


#: Characters a gitignore pattern reads as glob syntax or an escape.
_GITIGNORE_SPECIAL = frozenset("\\[]*?")


def _escape_gitignore(path: str) -> str:
    """*path* as a literal gitignore pattern: glob characters and a trailing space are backslash-escaped."""
    escaped = "".join(f"\\{char}" if char in _GITIGNORE_SPECIAL else char for char in path)
    return f"{escaped[:-1]}\\ " if escaped.endswith(" ") else escaped


def _exclude_alone_hides(project_path: Path, codex_dir: str) -> bool:
    """Whether ``info/exclude`` by itself hides every untracked file under *codex_dir*.

    ``git status`` ranks a ``.gitignore`` above ``info/exclude``, so files that this file alone hides but
    ``git status`` still shows are shown by an operator's ``!`` negation in a ``.gitignore``. A failed read
    proves nothing and reads as False.
    """
    exclude_file = git_exclude_file(project_path)
    if exclude_file is None:
        return False
    try:
        top = git_toplevel_uncached(project_path)
        shown = untracked_paths(top, exclude_from=exclude_file.resolve(), pathspecs=[codex_dir])
    except (GitCommandError, GitTopologyError, OSError, ValueError):
        return False
    return not shown


def _overridden_warning(rule: str, visible: list[str]) -> str:
    return (
        f"Added {rule} to .git/info/exclude, but a rule of your own in a .gitignore un-ignores this clone's Codex home, "
        f"so git still shows {len(visible)} file(s) there, for example {visible[0]}. Spec Kitty keeps your rule; "
        "remove it, or add your own ignore rule for the personal Codex files, before you stage everything."
    )


@dataclass(frozen=True)
class CodexHomeExclusion:
    """What one pass did: lines for the operator, never a record on disk."""

    changes: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    #: The operator's own rule still shows the files; they must act before staging everything.
    manual_review_required: bool = False


def codex_home_is_exposed(project_path: Path) -> bool:
    """Whether this clone's ``.codex/`` is a Codex home that git shows files from."""
    return is_git_repo(project_path) and _exposed_codex_home(project_path) is not None


def exclude_project_local_codex_home(project_path: Path, *, dry_run: bool = False) -> CodexHomeExclusion:
    """Add the project's ``.codex/`` to this clone's ``.git/info/exclude`` when it is an exposed Codex home.

    Outside a git repository, without a Codex home, or when git already shows no
    file from it, nothing is written and the result is empty.
    """
    if not is_git_repo(project_path):
        return CodexHomeExclusion()
    exposed = _exposed_codex_home(project_path)
    if exposed is None:
        return CodexHomeExclusion()

    codex_dir, _visible = exposed
    rule = f"/{_escape_gitignore(codex_dir)}"
    if dry_run:
        return CodexHomeExclusion(changes=(f"Would add {rule} to .git/info/exclude (this clone's .codex/ is a Codex home)",))

    exclude_from_git_index(project_path, [rule])
    if not _exclude_has_rule(project_path, rule):
        return CodexHomeExclusion(errors=(f"Could not write {rule} to .git/info/exclude; this clone's Codex home files stay visible",))
    still_visible = _visible_codex_files(project_path, codex_dir)
    if still_visible and not _exclude_alone_hides(project_path, codex_dir):
        return CodexHomeExclusion(errors=(f"The rule {rule} in .git/info/exclude does not hide this clone's Codex home; git still shows {still_visible[0]}",))
    added = (f"Added {rule} to .git/info/exclude (this clone's .codex/ is a Codex home)",)
    if still_visible:
        # The exclude file alone hides the files, so only a higher-precedence rule of the operator's own
        # (a ``!`` negation in a .gitignore) can show them. Respect it: warn and do not fail.
        return CodexHomeExclusion(changes=added, warnings=(_overridden_warning(rule, still_visible),), manual_review_required=True)
    return CodexHomeExclusion(changes=added, warnings=(_EXCLUSION_NOTE,))
