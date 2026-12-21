"""Kernel-floor exception bases shared by every layer above.

Lives in ``kernel`` because every other package may depend on ``kernel`` but
``kernel`` depends on nothing else.

``GuardedReadError`` is the base for the guarded-read + CLI error-presentation
seam (mission ``cli-error-surface-seam``, umbrella #2899). The former
``KittyInternalConsistencyError`` base had no subclass left once the charter
read surfaces were deleted (Mission core-consumes-only-01MA3P9W, FR-001).
"""

from __future__ import annotations

__all__ = [
    "GuardedReadError",
]


class GuardedReadError(Exception):
    """Base for a read/decode failure collapsed by ``kernel.guarded_read.read_guarded``.

    The single type the global CLI error-presentation hook catches (see
    ``contracts/error-envelope.md``). Every legacy typed reader error (e.g.
    ``UnsafePathSegmentError``, ``MissionMetaReadError``, ``MetaDecodeError``)
    and every new domain-read error subclasses this via multiple inheritance
    so their existing ``except <LegacyError>`` / ``except ValueError`` call
    sites keep matching (D3 — subclass, never flat-replace).

    Plain ``Exception`` subclass, deliberately not tied to ``OSError`` — a
    re-parented legacy error also inherits ``ValueError``/``RuntimeError``
    via multiple inheritance, and an ``OSError`` base would force an
    incompatible MRO for those.

    Positional-compatible constructor: several re-parented legacy errors
    build their own message text and pass it as a single positional argument
    to ``super().__init__(...)`` — a required-kwargs signature would raise
    ``TypeError`` at every one of those call sites (and at their existing
    test constructors). ``path``/``reason`` are optional keyword-only
    attributes populated by :func:`kernel.guarded_read.read_guarded`; a
    legacy error that does not pass them leaves both ``None``, and
    :meth:`__str__` falls back to the positional ``args`` message (the
    presentation hook falls back the same way).

    Attributes:
        path: The offending file/handle, or ``None`` when not path-scoped.
        reason: The actionable human-facing message, or ``None`` when the
            subclass's own ``args`` already carries it.
    """

    def __init__(self, *args: object, path: str | None = None, reason: str | None = None) -> None:
        super().__init__(*args)
        self.path = path
        self.reason = reason

    def __str__(self) -> str:
        if self.reason is not None:
            return self.reason
        return super().__str__()
