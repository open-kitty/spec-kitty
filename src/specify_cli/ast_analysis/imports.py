"""Canonical ``ast`` primitives for import bindings and ``__all__`` membership.

The stale-assertion analyzer (``src/specify_cli/post_merge/stale_assertions.py``)
uses these per-node predicates to detect a module-head re-export:

* ``import_binds_name`` — does *this* import statement bind or re-export
  *this* name?
* ``assignment_lists_dunder_all`` — does *this* ``__all__ = [...]``
  assignment list *this* name? It accepts ``__all__`` as a set literal too
  and is **not** ``AnnAssign``-aware.
"""

from __future__ import annotations

import ast

# ---------------------------------------------------------------------------
# Per-node module-head binding / re-export predicates
# (stale-assertion analyzer semantics)
# ---------------------------------------------------------------------------


def import_binds_name(node: ast.Import | ast.ImportFrom, name: str) -> bool:
    """Return True when an import statement binds/re-exports *name*.

    ``ast.ImportFrom`` matches on the imported symbol's ORIGINAL name
    (``alias.name``) as well as its local bound name (``alias.asname or
    alias.name``) — this covers both a direct re-export (``from mod import
    X``) and a shim that renames on import in either direction (``from mod
    import X as _X`` or ``from mod import other as X``).

    ``ast.Import`` is different: a bare import only ever binds its TOP-LEVEL
    local name (``import mod`` binds ``mod``; ``import mod as X`` binds
    ``X``; ``import pkg.sub`` binds ``pkg`` — never ``sub`` and never the
    dotted path). Matching on ``alias.name`` there (as ImportFrom does)
    would be wrong in both directions: ``import mod as X`` does NOT leave
    ``mod`` importable (only ``X`` is bound), and ``import pkg.sub`` DOES
    leave ``pkg`` importable even though ``alias.name`` is the dotted
    ``"pkg.sub"``.
    """
    if isinstance(node, ast.Import):
        return any((alias.asname or alias.name.split(".")[0]) == name for alias in node.names)
    return any(alias.name == name or alias.asname == name for alias in node.names)


def _targets_dunder_all(node: ast.Assign) -> bool:
    """Return True when *node* assigns to a module-level ``__all__`` name."""
    return any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets)


def assignment_lists_dunder_all(node: ast.Assign, name: str) -> bool:
    """Return True when an ``__all__ = [...]`` assignment lists *name*.

    Membership predicate for a single ``ast.Assign`` node. Accepts
    ``__all__`` expressed as a list, tuple, OR set literal, and looks for a
    string ``Constant`` equal to *name* among its elements.

    NOTE: this deliberately does NOT handle ``AnnAssign`` (typed
    ``__all__: list[str] = [...]``): the stale-assertion analyzer scans
    ``ast.Assign`` head statements only, and preserving that exact scope is
    required to keep its observable behavior unchanged.
    """
    if not _targets_dunder_all(node):
        return False
    if not isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
        return False
    return any(isinstance(elt, ast.Constant) and elt.value == name for elt in node.value.elts)
