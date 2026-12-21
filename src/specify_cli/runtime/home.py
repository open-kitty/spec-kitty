"""The user-global runtime home directory.

``get_kittify_home`` resolves the user-global runtime directory; on Windows it
delegates to ``specify_cli.paths`` for the unified ``%LOCALAPPDATA%\\spec-kitty``
runtime root. The former ``get_package_asset_root`` delegate is gone: Core ships
no packs and bundles no mission assets (Mission core-consumes-only-01MA3P9W,
FR-002).
"""

from __future__ import annotations

import os
from pathlib import Path

from kernel.paths import is_windows


def get_kittify_home() -> Path:
    """Return the path to the user-global runtime directory.

    On Windows this resolves to the unified ``%LOCALAPPDATA%\\spec-kitty\\``
    root (via ``specify_cli.paths.get_runtime_root()``) so that every consumer
    in ``specify_cli`` sees the same Windows runtime root per Q3=C of the
    Windows Compatibility Hardening mission.  POSIX behavior is unchanged
    (returns ``~/.kittify`` for back-compat with existing installs).

    The ``SPEC_KITTY_HOME`` environment variable always wins regardless of
    platform.
    """
    if env_home := os.environ.get("SPEC_KITTY_HOME"):
        return Path(env_home)

    if is_windows():
        from specify_cli.paths import get_runtime_root  # noqa: PLC0415

        return get_runtime_root().base

    return Path.home() / ".kittify"


__all__ = ["get_kittify_home"]
