"""Whether the calling thread holds a Mission's status lock."""

from __future__ import annotations

import os
from pathlib import Path

from specify_cli.status.locking import _get_thread_locks


def holds_status_lock(lock_path: Path) -> bool:
    """Whether the calling thread currently holds the status lock file *lock_path* (real-path comparison)."""
    wanted = os.path.realpath(lock_path)
    return any(os.path.realpath(held) == wanted for held in _get_thread_locks())
