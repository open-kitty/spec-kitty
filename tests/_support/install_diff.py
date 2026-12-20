"""Compare an install against the base golden hashes and the declared differences (T023).

``tests/specify_cli/assets/golden/install_hashes.json`` pins every file
``init --ai <agent>`` wrote at the base; ``declared_diffs.json`` declares which
of them the cut may change. Every other hashed file must stay byte-identical.

A declaration has a ``kind``:

* a loss kind (``ended``, ``interim_loss``, ``retired``): the file may be absent
  or differ;
* ``edited``: the file is still installed and its bytes changed on purpose. The
  reason must name the WP, ruling or commit that made the edit, and
  ``expected_sha256`` pins the edited bytes (one digest per declared file), so the
  declaration excuses that one edit, not any bytes: a further, undeclared edit of
  the same file is flagged. The declaration is itself a failure once it no longer
  describes a change (the file is identical to the base, or no longer
  installed).

:func:`compare` is the one comparison; the T023 run and the golden gate both
call it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

__all__ = ["EDITED", "EXPECTED", "LOSS_KINDS", "Comparison", "compare", "declaration_problems"]

#: A declared, intentional byte change of a file that is still installed.
EDITED = "edited"
#: Declared kinds under which a base file may be absent (or differ).
LOSS_KINDS: frozenset[str] = frozenset({"ended", "interim_loss", "retired"})
#: An edited reason must name what made the edit: a work package, a ruling or a commit.
_ATTRIBUTION = re.compile(r"\bWP\d{2}\b|\bruling\b|\bround \d+\b|\b[0-9a-f]{10,40}\b", re.IGNORECASE)
#: The key of an ``edited`` declaration that pins each declared file's edited bytes.
EXPECTED = "expected_sha256"
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Comparison:
    """The outcome of comparing one agent's install with the golden hashes."""

    identical: int = 0
    undeclared: tuple[str, ...] = ()
    stale_edits: tuple[str, ...] = ()
    added: tuple[str, ...] = field(default=())

    @property
    def ok(self) -> bool:
        """No undeclared change and no stale ``edited`` declaration."""
        return not self.undeclared and not self.stale_edits


def declaration_problems(diffs: Iterable[Mapping[str, object]]) -> list[str]:
    """Why each declaration in ``diffs`` is malformed; empty when every one is valid."""
    problems: list[str] = []
    for entry in diffs:
        kind = entry.get("kind")
        selector = entry.get("selector")
        reason = str(entry.get("reason") or "").strip()
        if kind not in LOSS_KINDS | {EDITED}:
            problems.append(f"{selector}: unknown kind {kind!r}")
        if not reason:
            problems.append(f"{selector}: no reason")
        elif kind == EDITED and not _ATTRIBUTION.search(reason):
            problems.append(f"{selector}: an edited reason must name the WP, ruling or commit that made the edit")
        if kind == EDITED:
            problems.extend(_edited_problems(selector, entry))
    return problems


def _edited_problems(selector: object, entry: Mapping[str, object]) -> list[str]:
    """Why an ``edited`` declaration does not pin exactly its files' edited bytes."""
    files = entry.get("files")
    if not files:
        return [f"{selector}: an edited declaration names no file"]
    expected = entry.get(EXPECTED)
    if not isinstance(expected, Mapping):
        return [f"{selector}: an edited declaration must pin each file's edited bytes in {EXPECTED}"]
    assert isinstance(files, list)
    problems: list[str] = []
    if set(expected) != {str(f) for f in files}:
        problems.append(f"{selector}: {EXPECTED} must name exactly the declared files")
    bad = sorted(str(k) for k, v in expected.items() if not isinstance(v, str) or not _SHA256.fullmatch(v))
    if bad:
        problems.append(f"{selector}: {EXPECTED} holds a value that is not a sha256 for {', '.join(bad)}")
    return problems


def _edited_digests(agent: str, diffs: Iterable[Mapping[str, object]]) -> dict[str, str]:
    """Each ``edited`` file of ``agent`` (path without the agent prefix) -> its pinned edited sha256."""
    prefix = f"{agent}:"
    found: dict[str, str] = {}
    for entry in diffs:
        if entry.get("kind") == EDITED:
            expected = entry.get(EXPECTED) or {}
            assert isinstance(expected, Mapping)
            found.update({str(f)[len(prefix) :]: str(d) for f, d in expected.items() if str(f).startswith(prefix)})
    return found


def _declared_files(agent: str, diffs: Iterable[Mapping[str, object]], kinds: frozenset[str]) -> set[str]:
    prefix = f"{agent}:"
    found: set[str] = set()
    for entry in diffs:
        if entry.get("kind") in kinds:
            files = entry.get("files") or []
            assert isinstance(files, list)
            found.update(str(f)[len(prefix) :] for f in files if str(f).startswith(prefix))
    return found


def compare(agent: str, golden: Mapping[str, str], installed: Mapping[str, str], diffs: Iterable[Mapping[str, object]]) -> Comparison:
    """Compare ``installed`` (path -> sha256) with ``golden`` for ``agent`` under ``diffs``.

    A golden file that is absent must carry a loss declaration; one whose bytes
    changed must carry a loss or an ``edited`` declaration whose pinned digest
    matches the installed bytes. An ``edited`` file that is identical or absent is
    reported as a stale declaration.
    """
    diffs = list(diffs)
    lost_ok = _declared_files(agent, diffs, LOSS_KINDS)
    edited = _declared_files(agent, diffs, frozenset({EDITED}))
    pinned = _edited_digests(agent, diffs)
    undeclared: list[str] = []
    stale: list[str] = []
    identical = 0
    for rel, digest in sorted(golden.items()):
        now = installed.get(rel)
        if now == digest:
            identical += 1
            if rel in edited:
                stale.append(f"{rel} (identical to the base)")
        elif now is None:
            if rel in edited:
                stale.append(f"{rel} (no longer installed)")
            elif rel not in lost_ok:
                undeclared.append(f"{rel} (absent)")
        elif rel in lost_ok:
            continue
        elif rel not in edited:
            undeclared.append(f"{rel} (changed)")
        elif pinned.get(rel) != now:
            undeclared.append(f"{rel} (changed beyond its declared edit)")
    added = tuple(sorted(rel for rel in installed if rel not in golden))
    return Comparison(identical=identical, undeclared=tuple(undeclared), stale_edits=tuple(stale), added=added)
