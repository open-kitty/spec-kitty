"""Platform-aware runtime state path resolution for spec-kitty.

This module is a leaf — it must not import from specify_cli.auth
or any kernel subpackage other than ``kernel.paths``
(the asset-home authority it delegates to, and already imports here).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from kernel.paths import get_runtime_state_root, to_posix


@dataclass(frozen=True)
class RuntimeRoot:
    """Immutable descriptor of the runtime state root for the current platform.

    Fields
    ------
    platform:
        The normalised platform string: "win32", "darwin", or "linux".
    base:
        Absolute path to the top-level runtime state directory.  Subdirs are
        derived properties so callers never construct paths by hand.

    Notes
    -----
    This dataclass is frozen so it can safely be cached at module or function
    level by callers.  It performs no I/O and creates no directories.
    """

    platform: Literal["win32", "darwin", "linux"]
    base: Path

    @property
    def auth_dir(self) -> Path:
        return self.base / "auth"

    @property
    def cache_dir(self) -> Path:
        return self.base / "cache"


def get_runtime_root() -> RuntimeRoot:
    """Return the canonical runtime state root for the current platform.

    ``base`` is :func:`kernel.paths.get_runtime_state_root`, the one resolver of
    the runtime state root (``SPEC_KITTY_HOME`` when set to a non-empty value,
    else the non-roaming LocalAppData directory on Windows, else
    ``~/.spec-kitty``). This function adds only the ``platform`` label and the
    derived subdirectories; it holds no resolution rule of its own.

    This function is **pure** — it performs no I/O and creates no directories.
    Directory creation is the caller's responsibility.
    """
    return RuntimeRoot(platform=_current_platform(), base=get_runtime_state_root())


def render_runtime_path(path: Path, *, for_user: bool = True) -> str:
    """Render a runtime-state path for user-facing output.

    On Windows: returns the real absolute path
    (e.g. ``C:\\Users\\alice\\AppData\\Local\\spec-kitty\\auth``).

    On POSIX: returns a tilde-compressed form (``~/...``) when the path is
    under ``$HOME`` and *for_user* is ``True``, otherwise returns the absolute
    path as a string.

    Parameters
    ----------
    path:
        The path to render.  May be relative or not yet exist on disk.
    for_user:
        When ``False`` always return the absolute path regardless of platform.
    """
    abs_path = Path(path).resolve(strict=False)
    if not for_user:
        return str(abs_path)
    if _current_platform() == "win32":
        return str(abs_path)
    # POSIX tilde compression
    try:
        home = Path.home().resolve(strict=False)
        rel = abs_path.relative_to(home)
        return "~/" + to_posix(rel)
    except ValueError:
        return str(abs_path)


def _current_platform() -> Literal["win32", "darwin", "linux"]:
    """Return the normalised platform string for the current runtime."""
    if sys.platform.startswith("win"):
        return "win32"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"
