"""Cross-platform path primitives at the kernel floor.

Provides the runtime STATE root resolver (and its hardening door), the
``is_windows`` seam, the forward-slash tree-path seams and the charter path
constants. They have no spec-kitty-specific dependencies and are consumed by
every layer above (``runtime``, ``mission_runtime``, ``specify_cli``).

Core ships no packs and keeps no package-bundled mission assets (Mission
core-consumes-only-01MA3P9W, FR-002): the built-in-pack root resolution, the
``get_package_asset_root`` door and the kernel duplicates of
``get_kittify_home`` and ``render_runtime_path`` were deleted with it. The
surviving ``get_kittify_home`` and ``render_runtime_path`` live in
``specify_cli.runtime.home`` and ``specify_cli.paths``.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePath, PurePosixPath

#: PUBLIC: canonical name of the runtime STATE directory — the single owner of
#: the string, so no consumer re-types it (DIRECTIVE_044). The user-global
#: runtime root ends in it (``~/.spec-kitty`` on POSIX). Repository-LOCAL lock
#: state deliberately shares the name (``<repo_root>/.spec-kitty``); those
#: consumers take it from here or through the ``specify_cli.paths`` re-export.
RUNTIME_STATE_DIR_NAME = ".spec-kitty"

#: PUBLIC: the project's charter document and structured charter, relative to the
#: project root. Path constants only: Core reads neither file's content as
#: governance (Mission core-consumes-only-01MA3P9W, FR-018; moved from the deleted
#: ``charter.bundle``).
CHARTER_MD = Path(".kittify/charter/charter.md")
CHARTER_YAML = Path(".kittify/charter/charter.yaml")


def is_windows() -> bool:
    """Return True when running on Windows.

    The one canonical, patchable OS-detection seam (FR-004/FR-005, C-003).
    Consumers import this module attribute -- ``from kernel.paths import
    is_windows`` -- and call it (``is_windows()``), never an inline
    ``os.name``/``sys.platform``/``platform.system()`` literal, so tests can
    monkeypatch ``kernel.paths.is_windows`` without ever faking ``os.name``
    (which flips ``pathlib`` to ``WindowsPath`` and crashes pytest). Binding
    the imported name too early -- ``import kernel.paths; kernel.paths.is_windows()``
    at *module* scope, then calling the bound name later -- would freeze the
    pre-monkeypatch function object; call through the module attribute at
    call time instead.
    """
    return os.name == "nt"


def get_runtime_state_root() -> Path:
    """Return the spec-kitty runtime STATE root for the current platform.

    This is a **different** root from
    ``specify_cli.runtime.home.get_kittify_home`` (the ``.kittify`` home) --
    the two are deliberately kept separate and this function must never
    collapse them. It exists so a pre-import loader
    (e.g. a future ``.kitty.env`` reader) can resolve the runtime state root
    using stdlib + ``kernel.paths`` only, without importing ``specify_cli``.

    Resolution order (``specify_cli.paths.windows_paths.get_runtime_root()``
    delegates here for its ``base``, so there is one rule):

    1. ``SPEC_KITTY_HOME`` environment variable, used verbatim (all
       platforms).
    2. Windows: ``platformdirs.user_data_dir("spec-kitty", appauthor=False,
       roaming=False)`` (non-roaming ``%LOCALAPPDATA%\\spec-kitty``), falling
       back to ``Path.home() / ".spec-kitty"`` if the platformdirs call
       raises (e.g. a constrained/simulated Windows runtime where the
       underlying ctypes/registry lookup is unavailable).
    3. POSIX: ``~/.spec-kitty``.

    This function is pure -- it performs no I/O and creates no directories.

    Returns:
        Path: Absolute path to the runtime state root.
    """
    if env_home := os.environ.get("SPEC_KITTY_HOME"):
        return Path(env_home)

    if is_windows():
        # platformdirs is the only sanctioned third-party import in kernel/.
        from platformdirs import user_data_dir  # noqa: PLC0415

        try:
            return Path(str(user_data_dir("spec-kitty", appauthor=False, roaming=False)))
        except Exception:
            # Keep a constrained/simulated Windows runtime (ctypes/registry lookup
            # unavailable) from crashing before callers can patch or inspect
            # this resolver.
            return Path.home() / RUNTIME_STATE_DIR_NAME

    return Path.home() / RUNTIME_STATE_DIR_NAME


def ensure_runtime_state_root() -> Path:
    """Create (or re-harden) the runtime STATE root at ``0o700``, returning it.

    The single side-effecting door for the runtime-state root.
    :func:`get_runtime_state_root` (and its specify_cli mirror
    ``specify_cli.paths.get_runtime_root``) stay **pure** resolvers, pinned by
    their own contracts ("resolution creates no directories"), so the actual
    ``mkdir``/``chmod`` cannot live in either. This kernel-floor door lets
    BOTH the specify_cli hardening path
    (``specify_cli.paths.windows_paths.ensure_runtime_root``, #4812/#4760) and
    the runtime prompt-namespace path
    (``runtime.next._tmp_namespace.prompt_tmp_dir``, #4721) share ONE
    hardening implementation without either importing the other -- ``runtime``
    must not import ``specify_cli`` (enforced layer direction
    ``kernel <- runtime <- specify_cli``), but both may import ``kernel``.
    Before this door the two hardened the same root with two independent
    ``mkdir(mode=0o700)+chmod(0o700)`` copies ("redundant but not divergent"),
    a DIRECTIVE_044 canonical-source gap that would drift the moment the mode
    policy changed in one and not the other.

    Idempotent and safe to call on every write: an already-existing directory
    is re-chmod'd to ``0o700`` rather than trusted at whatever mode a pre-fix
    write left it (ambient umask, typically ``0o755``).
    """
    root = get_runtime_state_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    root.chmod(0o700)
    return root


def to_posix(path: Path | str) -> str:
    """Normalize a path (or path-like string) to a forward-slashed string.

    The single separator-normalization seam. For a ``PurePath`` it returns
    ``.as_posix()``; for a ``str`` (git stdout, a glob pattern, user input) it
    swaps ``\\`` for ``/``. Git object/pathspec syntax and cross-platform path
    comparison require forward slashes (#2836); scattering
    ``str(x).replace(...)`` across the tree re-invited the exact per-site Windows
    drift #2836 fixed, so every such normalization routes here. Only the
    separator is touched — surrounding concerns (``.strip()``, ``.rstrip("/")``,
    splitting) stay at the call site.
    """
    if isinstance(path, PurePath):
        return path.as_posix()
    return path.replace("\\", "/")


def posix_tree_path(parts: tuple[str, ...]) -> str:
    """Join path ``parts`` into a git tree path (always forward-slashed).

    Git's ``HEAD:<path>`` object syntax and ``ls-files`` pathspec require
    forward slashes. Rendering with ``str(Path(*parts))`` uses ``os.sep`` — a
    backslash on Windows — which git rejects, making committed specs misreport
    as uncommitted (#2836). ``PurePosixPath`` renders with ``/`` on every host,
    closing the defect by construction: the string is built from the
    separator-agnostic ``parts`` tuple, never re-parsed through a host-native
    ``Path``.

    This lives in ``kernel`` as the single behaviour-agnostic tree-path seam so
    consumers in different layers (``specify_cli.missions._substantive`` and
    ``cli.commands.agent.mission_finalize``) render tree paths identically
    without importing from one another. It is the seam the #2836 regression is
    witnessed against: because the bug is a POSIX/Windows *rendering* difference
    it cannot be caught by a black-box input test on POSIX, so the guard
    substitutes ``PureWindowsPath`` for the module ``Path`` symbol to prove a
    reverted ``str(Path(*parts))`` form would reintroduce backslashes.
    """
    return PurePosixPath(*parts).as_posix() if parts else ""


def repo_tree_path(file_path: Path, repo_root: Path) -> tuple[Path, str]:
    """Return ``(git_cwd, tree_path)`` for a repo file; tree path forward-slashed.

    ``git_cwd`` is the linked-worktree root when ``file_path`` lives under
    ``.worktrees/<name>/`` — branch tree paths start at that worktree root, so a
    file at ``.worktrees/<name>/kitty-specs/<slug>/spec.md`` is addressed as
    ``kitty-specs/<slug>/spec.md`` — else the primary repo root. The tree path is
    always forward-slashed via :func:`posix_tree_path` (#2836).

    Canonical worktree-aware tree-path seam: both the committedness check
    (``specify_cli.missions._substantive._git_commit_check_context``) and
    finalize's branch-artifact reporting
    (``cli.commands.agent.mission_finalize._branch_tree_relative_path``) route
    through here, so the worktree-strip logic lives in exactly one place. Raises
    ``ValueError`` when ``file_path`` is not under ``repo_root``.
    """
    repo_abs = repo_root.resolve()
    rel = file_path.resolve().relative_to(repo_abs)
    parts = rel.parts
    if len(parts) > 2 and parts[0] == ".worktrees":
        worktree_root = repo_abs / parts[0] / parts[1]
        if worktree_root.is_dir():
            return worktree_root, posix_tree_path(parts[2:])
    return repo_abs, posix_tree_path(parts)


__all__ = [
    "CHARTER_MD",
    "CHARTER_YAML",
    "get_runtime_state_root",
    "is_windows",
    "repo_tree_path",
    "to_posix",
]
# ``posix_tree_path`` is intentionally NOT exported: it is the internal
# forward-slash-join primitive behind ``repo_tree_path`` (the public seam other
# layers consume). It stays a module-level function so the #2836 regression
# witness can substitute ``Path`` and call it directly, but it is not part of the
# public API — keeping it out of ``__all__`` satisfies the dead-symbol gate.
