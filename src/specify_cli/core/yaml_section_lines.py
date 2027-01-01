"""Taking keys out of one section of a YAML file the team also edits, without rewriting the file (#7907)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import YAMLError

__all__ = ["SectionCut", "cut_section_keys"]


class SectionCut(NamedTuple):
    """The keys found in the section, and the text without them: ``None`` when only a rewrite could take them out."""

    found: tuple[str, ...] = ()
    text: str | None = None


def cut_section_keys(text: str, section: str, keys: Sequence[str]) -> SectionCut:
    """Take the lines of *keys* out of the top-level *section* of *text*.

    Only their own lines go, and the section's own line when nothing is left in it, so every
    other byte stays, comments included. The result is parsed and must hold exactly the rest of
    the document; otherwise (several keys on one line, a value over more lines, an anchor used
    elsewhere) there is no text. A document that does not parse holds no keys.
    """
    try:
        document = YAML().load(text)
    except YAMLError:
        return SectionCut()
    block = document.get(section) if isinstance(document, CommentedMap) else None
    if not isinstance(block, CommentedMap):
        return SectionCut()
    # Only the section's own keys: one that a merge (``<<``) brings in stands elsewhere in the file.
    positions = block.lc.data or {}
    found = tuple(key for key in keys if key in positions)
    if not found:
        return SectionCut()
    rest = {key: value for key, value in block.items() if key not in found}
    dropped = {positions[key][0] for key in found}
    expected = {key: rest if key == section else value for key, value in document.items() if key != section or rest}
    if not rest:
        dropped.add(document.lc.data[section][0])
    kept = "".join(line for number, line in enumerate(text.splitlines(keepends=True)) if number not in dropped)
    try:
        same = (YAML().load(kept) or {}) == expected
    except YAMLError:
        same = False
    return SectionCut(found, kept if same else None)
