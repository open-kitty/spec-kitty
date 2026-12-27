"""Unit tests for the canonical ``specify_cli.ast_analysis.imports`` primitives.

These pin the exact behavior the stale-assertion analyzer relies on:

* ``import_binds_name`` / ``assignment_lists_dunder_all`` — the
  stale-assertion analyzer's per-node predicates (set-literal aware, NOT
  AnnAssign-aware, Import vs ImportFrom binding distinction).
"""

from __future__ import annotations

import ast

import pytest

from specify_cli.ast_analysis.imports import (
    assignment_lists_dunder_all,
    import_binds_name,
)

pytestmark = [pytest.mark.unit]


def _first(tree: ast.Module) -> ast.stmt:
    return tree.body[0]


# ---------------------------------------------------------------------------
# import_binds_name (stale-assertion analyzer semantics)
# ---------------------------------------------------------------------------


class TestImportBindsName:
    @pytest.mark.parametrize(
        ("src", "name", "expected"),
        [
            # ImportFrom: direct re-export
            ("from mod import parse", "parse", True),
            # ImportFrom: renamed on import (local bound name matches)
            ("from mod import parse as _parse", "_parse", True),
            # ImportFrom: original name still matches even when aliased
            ("from mod import parse as _parse", "parse", True),
            # ImportFrom: renamed onto the target name
            ("from mod import other as parse", "parse", True),
            ("from mod import other as parse", "other", True),
            ("from mod import something_else", "parse", False),
            # Import: bare import binds top-level local name only
            ("import parse", "parse", True),
            ("import mod as parse", "parse", True),
            ("import mod as parse", "mod", False),
            # Import: dotted import binds the top-level package, not the leaf
            ("import pkg.sub", "pkg", True),
            ("import pkg.sub", "sub", False),
            ("import pkg.sub", "pkg.sub", False),
        ],
    )
    def test_binding(self, src: str, name: str, expected: bool) -> None:
        node = _first(ast.parse(src))
        assert isinstance(node, (ast.Import, ast.ImportFrom))
        assert import_binds_name(node, name) is expected


# ---------------------------------------------------------------------------
# assignment_lists_dunder_all (stale-assertion analyzer semantics)
# ---------------------------------------------------------------------------


class TestAssignmentListsDunderAll:
    def test_list_membership(self) -> None:
        node = _first(ast.parse('__all__ = ["Foo", "Bar"]'))
        assert isinstance(node, ast.Assign)
        assert assignment_lists_dunder_all(node, "Foo") is True
        assert assignment_lists_dunder_all(node, "Missing") is False

    def test_tuple_membership(self) -> None:
        node = _first(ast.parse('__all__ = ("Foo",)'))
        assert isinstance(node, ast.Assign)
        assert assignment_lists_dunder_all(node, "Foo") is True

    def test_set_membership_is_accepted(self) -> None:
        # This predicate accepts ``__all__`` as a set literal too.
        node = _first(ast.parse('__all__ = {"Foo", "Bar"}'))
        assert isinstance(node, ast.Assign)
        assert assignment_lists_dunder_all(node, "Bar") is True

    def test_non_all_assignment_returns_false(self) -> None:
        node = _first(ast.parse('OTHER = ["Foo"]'))
        assert isinstance(node, ast.Assign)
        assert assignment_lists_dunder_all(node, "Foo") is False

    def test_dynamic_value_returns_false(self) -> None:
        node = _first(ast.parse("__all__ = sorted(names)"))
        assert isinstance(node, ast.Assign)
        assert assignment_lists_dunder_all(node, "Foo") is False
