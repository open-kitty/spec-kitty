"""Content hash used by tests to fingerprint fixture files.

Moved from ``src/kernel/hasher.py`` (core-consumes-only-01MA3P9W, WP05, round 8):
its only src caller, the charter bundle sync and status freshness of the deleted
governance package, is gone, so it is a test helper now. Only ``hash_content``
survives; the charter staleness helpers (``hash_charter``, ``is_stale``) had no
caller left.
"""

from __future__ import annotations

import hashlib

from kernel.text_decode import normalize_newlines

__all__ = ["hash_content"]


def hash_content(content: str) -> str:
    """Return ``sha256:<hexdigest>`` of *content*, BOM- and newline-agnostic.

    A leading BOM is dropped, line endings are canonicalised to ``\\n`` and outer
    whitespace is stripped before hashing.
    """
    normalized = normalize_newlines(content.lstrip("\ufeff")).strip()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()  # noqa: TID251 - this helper is the content-hash owner the ban points tests to
    return f"sha256:{digest}"
