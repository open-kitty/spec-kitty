"""doc-kitty's frontmatter shape over the ``docs/`` corpus (#6929, ADR ``2026-10-31-1`` D-7/D-8).

What ``tests/docs/test_dockitty_frontmatter_shape.py`` checks the live tree against:
the ADR ``status`` -> ``doc_status`` mapping, the ADR ``kind``, which pages are
skipped (the excluded folders), and doc-kitty's own frontmatter verdict on every
page it validates.

These names lived in ``dockitty_frontmatter_migration.py``, the one-shot frontmatter
migration of #6929. That migration has run and nothing runs it any more, so it was
retired (Operation Alexandria); the shape rules it shared with the test live here.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final

from scripts.docs._dockitty_contract import FrontmatterFindings, is_excluded, validate_frontmatter
from scripts.docs._inventory import parse_frontmatter
from scripts.docs._page_scope import iter_docs_pages

__all__ = ["ADR_DOC_STATUS", "ADR_KIND", "is_skipped", "validate_tree"]

#: MADR ``status`` -> doc-kitty ``doc_status`` (ADR D-7; ruling 5: Proposed stays published).
ADR_DOC_STATUS: Final[Mapping[str, str]] = {"Accepted": "active", "Proposed": "active", "Superseded": "superseded"}
ADR_KIND: Final[str] = "ADR"

_DOCS_PREFIX: Final[str] = "docs/"


def is_skipped(rel: str) -> bool:
    """True for a page under ``docs/`` in an excluded folder: doc-kitty never reads it."""
    return is_excluded(rel)


def validate_tree(docs_root: Path) -> dict[str, FrontmatterFindings]:
    """doc-kitty's frontmatter verdict on every page it validates, keyed by ``docs/<rel>``.

    The page set is doc-kitty's: every page outside the excluded folders, drafts
    included, ``log.md`` left out (reserved and frontmatter-free upstream).
    """
    verdicts: dict[str, FrontmatterFindings] = {}
    for path in iter_docs_pages(docs_root):
        rel = path.relative_to(docs_root).as_posix()
        if is_excluded(rel) or path.name.lower() == "log.md":
            continue
        verdicts[f"{_DOCS_PREFIX}{rel}"] = validate_frontmatter(rel, parse_frontmatter(path.read_text(encoding="utf-8")))
    return verdicts
