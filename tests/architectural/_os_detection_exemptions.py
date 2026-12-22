"""Exemption loader for the OS-detection ban gate (FR-012).

This gate has a single violation shape (one banned idiom hit, at call-site
granularity). It reads every ``tests/architectural/_exemptions/os-detect-ban-*.txt``
file; nothing else in that directory is loaded here
(``root_vacuous_denial.txt`` belongs to the root-vacuous-denial gate and has
its own reader).

Each file is one line per exempted site, in the content-addressed form
rendered by :func:`tests.architectural._content_identity.render_descriptor_line`::

    <repo-relative path>::<qualname>::<token_substring>[::<occurrence>]

(e.g. ``src/kernel/locks.py::_os_lock::if sys . platform ==``). The line is a
:class:`~tests.architectural._ratchet_keys.ContentDescriptor`: it resolves to
exactly one finding by enclosing qualname and normalized-token substring, so
it survives line drift, and a stale line fails the gate (FR-007). The owning
file's name becomes the descriptor's ``rationale``, so per-file semantics
survive the union. A ``<path>:<line>`` pin is refused with a ``ValueError``
naming the file and the line (DIR-041). Blank lines and ``#``-prefixed
comments are ignored.

Three files exist:

- ``os-detect-ban-sanctioned-raw.txt`` -- the PERMANENT module-scope
  Windows-only C-module import guard (``if <win-check>: import
  msvcrt/fcntl``) in ``kernel/locks.py``. Not expected to reach zero
  (contracts/safe-delete-and-os-seam.md Sec C: "OS allowlist: import-guards
  only").
- ``os-detect-ban-mypy-narrowing.txt`` -- the PERMANENT call-site dispatches
  in ``kernel/locks.py`` (``_os_lock`` / ``_os_unlock``) that keep the raw
  ``sys.platform`` literal so mypy prunes the branch for the other platform.
- ``os-detect-ban-deferred.txt`` -- sites deferred outside the original
  mission's scope: ``specify_cli/__init__.py`` (NG-01, argv-work/version-bump
  coupling) and ``paths/windows_paths.py`` (a census gap found at landing,
  flagged for a follow-up rather than silently routed or left un-gated).
"""

from __future__ import annotations

from pathlib import Path

from tests.architectural._content_identity import parse_descriptor_line
from tests.architectural._ratchet_keys import ContentDescriptor

_EXEMPTIONS_DIR = Path(__file__).resolve().parent / "_exemptions"
_GLOB_PATTERN = "os-detect-ban-*.txt"


def _iter_exemption_entries() -> list[tuple[str, str]]:
    """``(owning file name, entry line)`` for every non-blank, non-comment line."""
    entries: list[tuple[str, str]] = []
    for path in sorted(_EXEMPTIONS_DIR.glob(_GLOB_PATTERN)):
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            entries.append((path.name, stripped))
    return entries


def load_os_detection_exemptions() -> frozenset[ContentDescriptor]:
    """Every content descriptor exempted from the OS-detection ban (rationale = owning file)."""
    exemptions: set[ContentDescriptor] = set()
    for filename, line in _iter_exemption_entries():
        try:
            exemptions.add(parse_descriptor_line(line, rationale=filename))
        except ValueError as exc:
            raise ValueError(f"{filename}: {exc}") from exc
    return frozenset(exemptions)
