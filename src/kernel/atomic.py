"""Atomic file write utility.

Guarantees: file is either complete old content or complete new content,
never partial. Uses write-to-temp-then-rename on the same filesystem.

The no-op-stable comparison core (``substantively_equal``, umbrella #1914)
lived here until its only adopter, the deleted charter synthesizer, left Core
(Mission core-consumes-only-01MA3P9W, FR-001).
"""

from __future__ import annotations

import contextlib
import os
import stat
import tempfile
from collections.abc import Callable
from contextvars import ContextVar, Token
from pathlib import Path

__all__ = [
    "atomic_write",
    "notify_written",
    "observe_writes",
    "stop_observing_writes",
]

#: The observer the current context installed with :func:`observe_writes`, told about each file written.
_WRITE_OBSERVER: ContextVar[Callable[[Path, bytes], None] | None] = ContextVar("kernel_atomic_write_observer", default=None)


def observe_writes(observer: Callable[[Path, bytes], None]) -> Token[Callable[[Path, bytes], None] | None]:
    """Tell *observer* ``(path, bytes)`` after every :func:`atomic_write` (and :func:`notify_written`) in this context.

    For a caller that must know exactly which files, and which bytes, one operation wrote (the finalize
    write ledger). An observer already installed keeps hearing about every write too. Returns the token :func:`stop_observing_writes` takes.
    """
    outer = _WRITE_OBSERVER.get()

    def both(path: Path, content: bytes) -> None:
        if outer is not None:
            outer(path, content)
        observer(path, content)

    return _WRITE_OBSERVER.set(both)


def stop_observing_writes(token: Token[Callable[[Path, bytes], None] | None]) -> None:
    """Remove the observer :func:`observe_writes` installed."""
    _WRITE_OBSERVER.reset(token)


def notify_written(path: Path, content: bytes) -> None:
    """Tell the installed observer, if any, that *path* now holds *content* (for writers that do not use :func:`atomic_write`)."""
    observer = _WRITE_OBSERVER.get()
    if observer is not None:
        observer(path, content)


def _clear_readonly_for_replace(path: Path) -> int | None:
    """Make a read-only destination replaceable; return its mode to re-apply.

    NO-FOLLOW + MASKED (mirrors ``specify_cli.core.safe_delete.force_writable``):
    a symlink destination is skipped (never chmod through the link onto a target
    that may live outside the managed tree), and only the ``S_IMODE`` permission
    bits are considered. Returns the destination's original mode when its owner
    write bit had to be restored (so the caller re-applies it after the replace),
    or ``None`` when the destination is absent, a symlink, or already writable
    (the cases where today's behaviour is unchanged).
    """
    if path.is_symlink() or not path.exists():
        return None
    original = stat.S_IMODE(path.lstat().st_mode)
    if original & stat.S_IWRITE:
        return None
    path.chmod(original | stat.S_IWRITE)
    return original


def atomic_write(path: Path, content: str | bytes, *, mkdir: bool = False) -> None:
    """Write *content* atomically to *path*.

    Parameters
    ----------
    path : Path
        Target file path.
    content : str | bytes
        File content. ``str`` is encoded to UTF-8; ``bytes`` is written raw.
    mkdir : bool
        If True, create parent directories before writing.
    """
    if mkdir:
        path.parent.mkdir(parents=True, exist_ok=True)

    raw = content.encode("utf-8") if isinstance(content, str) else content

    # On Windows ``os.replace`` REFUSES a read-only destination with WinError 5;
    # POSIX ignores the target mode (#6228). Restore the destination's owner
    # write bit before the replace so the overwrite succeeds on every platform,
    # then re-apply its original mode afterward so a managed read-only file stays
    # read-only and the upgrade self-converges. NO-FOLLOW + MASKED: a symlink
    # destination is left untouched (never chmod through the link).
    restore_mode = _clear_readonly_for_replace(path)

    fd, tmp_path = tempfile.mkstemp(
        dir=path.parent,
        prefix=".atomic-",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        # fd is now closed by the context manager
        Path(tmp_path).replace(path)
        if restore_mode is not None:
            with contextlib.suppress(OSError):
                path.chmod(restore_mode)
        notify_written(path, raw)
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        with contextlib.suppress(OSError):
            Path(tmp_path).unlink()
        # The replace did not land (its content is unchanged), so restore the
        # destination's original mode we relaxed above — a managed read-only file
        # must not be left writable by a failed overwrite.
        if restore_mode is not None:
            with contextlib.suppress(OSError):
                path.chmod(restore_mode)
        raise
