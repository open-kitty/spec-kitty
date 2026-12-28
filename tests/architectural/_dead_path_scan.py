"""Shared scan machinery for the dead-path architectural gates.

Mission ``doctrine-consumer-surface-missions-extraction-01KZ6G6H`` WP01
(FR-001, NFR-003, NFR-004). Promoted out of the original monolithic
``test_no_dead_doctrine_paths.py`` (mission ``doctrine-silence-guards-01KYFV7Q``
WP07), which mixed three distinct scan scopes behind one shared set of
helpers. That file was split by *actual scan scope*; the ``src/``-wide Gates A
and B (``test_no_dead_cli_paths.py``) were retired with the DRG and pack layers
they guarded (core-consumes-only-01MA3P9W, WP05, FR-001/FR-002). What remains:

``tests/architectural/test_no_dead_doctrine_paths.py`` -- Gate C, the
asset-tree-scoped gate (``src/specify_cli/assets/``, formerly
``src/charter/offering/``).

``tests/architectural/test_dead_builtin_doc_paths.py`` -- Gate D, the
``docs/``-scoped gate.

This module carries the machinery both of the above import so nothing is
duplicated: the ``Site`` dataclass, the repo-root constants, the text-file
reader, and the shared error-message renderer. Mirrors the existing
convention of underscore-prefixed shared modules in this directory
(``_gate_coverage.py``, ``_clock_gate_scan.py``). **Not a test module** --
pytest collects zero tests from it (no ``def test_`` functions, no ``Test*``
classes).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_ROOT = _REPO_ROOT / "src"
#: Core's shipped asset tree (skills, templates, READMEs): the markdown Gate C
#: checks. It replaced ``src/charter/offering/`` and ``packs/built-in/`` as the
#: shipped text root when the governance package was deleted
#: (core-consumes-only-01MA3P9W, WP01 moved the assets; FR-002 dropped the packs).
_ASSETS_ROOT = _SRC_ROOT / "specify_cli" / "assets"


@dataclass(frozen=True, order=True)
class Site:
    """One matched occurrence, addressed repo-relatively."""

    path: str
    line: int
    text: str


def _rel(path: Path, root: Path) -> str:
    """Repo-relative address, falling back to *root* for scanner unit tests."""
    try:
        return path.relative_to(_REPO_ROOT).as_posix()
    except ValueError:
        return path.relative_to(root).as_posix()


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _render(sites: tuple[Site, ...]) -> str:
    return "\n".join(f"  {site.path}:{site.line}: {site.text}" for site in sites)
