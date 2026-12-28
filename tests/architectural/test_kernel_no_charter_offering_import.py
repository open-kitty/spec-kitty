"""Kernel names no higher layer and no Mission Type, even in a string (FR-004, SC-002, NFR-002).

The dependency direction is::

    kernel (root) <- {runtime, mission_runtime} <- specify_cli

so no module under ``src/kernel/`` may hold a string identifying ``specify_cli``
or a mission-type name: kernel must not know the vocabulary of the layers above
it.

Why this gate exists beside the pytestarch ``LayerRule`` in
``test_layer_rules.py``: that rule resolves *import edges*. It cannot see a
string-literal ``importlib.resources.files("specify_cli...")`` call, the shape
``kernel.paths.get_package_asset_root()`` once used for the package then above
kernel. This module walks the **full AST** (``ast.walk``), so an in-function,
in-``try`` or f-string-embedded occurrence is caught, not only a module-level
``import`` statement.

Scope of the claim: zero occurrences of the literal string ``"specify_cli"`` or
a mission-type name in *code* positions (import statements, call arguments and
f-string components) anywhere under ``src/kernel/``. Docstrings and comments are
out of scope: ``ast`` does not expose comments, and a docstring is excluded by
position (the first statement of a module/class/function body), so prose
explaining the boundary is never flagged. The gate does not prove the absence of
runtime coupling by other indirection (``__import__``, strings supplied through
the environment).

The ``charter`` package this gate also named was deleted in 4.0.0 (Mission
core-consumes-only-01MA3P9W); that half, and the exemption list that emptied
with it, are gone. There are no exemptions.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.architectural

_SRC = Path(__file__).resolve().parents[2] / "src"
_KERNEL_ROOT = _SRC / "kernel"

#: The forbidden literals: the package above kernel, plus the four mission-type
#: identifiers ``kernel.paths`` used to hard-code.
_FORBIDDEN_STRINGS = frozenset(
    {
        "specify_cli",
        "software-dev",
        "documentation",
        "research",
        "plan",
    }
)

#: Import-statement module roots that are always forbidden regardless of the
#: exact-string check above (``import specify_cli.x`` never has a bare
#: ``"specify_cli"`` string node, but is exactly as much of a violation).
_FORBIDDEN_IMPORT_ROOTS = frozenset({"specify_cli"})


def _matches_forbidden_vocabulary(value: str) -> bool:
    """True if ``value`` IS a forbidden root, or dot-segments into one.

    Segment/prefix-aware: catches both an exact forbidden literal
    (``"specify_cli"``) and a dotted-module-path literal rooted in one
    (``"specify_cli.assets.schemas"``) -- the string-literal shape
    ``importlib.resources.files("specify_cli.assets.schemas")`` uses, which is the
    literal-string equivalent of ``import specify_cli.assets.schemas`` already caught
    by the ``ast.Import``/``ast.ImportFrom`` branches below via
    ``_module_root``. A bare exact-equality check (``value in
    _FORBIDDEN_STRINGS``) misses this dotted form entirely -- exactly the
    escape this gate exists to close.
    """
    return any(value == root or value.startswith(f"{root}.") for root in _FORBIDDEN_STRINGS)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Return ``id()`` of every AST node that is a docstring (excluded from the scan).

    A docstring is the first statement of a Module/ClassDef/FunctionDef/
    AsyncFunctionDef body, expressed as ``ast.Expr(value=ast.Constant(str))``.
    ``ast`` does not expose comments at all, so only docstrings need explicit
    exclusion here.
    """
    docstring_ids: set[int] = set()
    scopes = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if not isinstance(node, scopes):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
            docstring_ids.add(id(first.value))
    return docstring_ids


def _module_root(name: str) -> str:
    return name.split(".", 1)[0]


def _scan_source(source: str, rel: str) -> list[tuple[str, int, str]]:
    """Return ``(rel, lineno, detail)`` violations found in one module's *source*."""
    found: list[tuple[str, int, str]] = []
    tree = ast.parse(source)
    docstring_ids = _docstring_nodes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _module_root(alias.name) in _FORBIDDEN_IMPORT_ROOTS:
                    found.append((rel, node.lineno, f"import {alias.name}"))
        elif isinstance(node, ast.ImportFrom):
            if node.module and _module_root(node.module) in _FORBIDDEN_IMPORT_ROOTS:
                found.append((rel, node.lineno, f"from {node.module} import ..."))
        elif isinstance(node, ast.Constant):
            if id(node) in docstring_ids:
                continue
            if isinstance(node.value, str) and _matches_forbidden_vocabulary(node.value):
                found.append((rel, node.lineno, f"string literal {node.value!r}"))
    return found


def _scan_file(path: Path, relative_to: Path) -> list[tuple[str, int, str]]:
    """Return ``(relative_path, lineno, detail)`` violations found in a single file."""
    return _scan_source(path.read_text(encoding="utf-8"), str(path.relative_to(relative_to)))


def collect_forbidden_vocabulary(root: Path, *, relative_to: Path | None = None) -> list[tuple[str, int, str]]:
    """Return ``(relative_path, lineno, detail)`` for every violation under ``root``.

    Walks the full AST (``ast.walk``) so lazy in-function imports and
    call-argument/f-string string literals are all caught, excluding
    docstring positions. ``relative_path`` is relative to ``relative_to``
    (default: ``src/``), so this stays usable against a synthetic
    ``tmp_path`` tree in the non-vacuity tests below.
    """
    anchor = relative_to if relative_to is not None else _SRC
    found: list[tuple[str, int, str]] = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        found.extend(_scan_file(path, anchor))
    return found


def test_kernel_holds_no_specify_cli_or_mission_type_vocabulary() -> None:
    """FR-004 / SC-002: no ``src/kernel/**`` module names specify_cli or a mission type.

    Fails on module-level imports, in-function imports, and any string literal
    (including a call argument or f-string component) matching the forbidden
    vocabulary. ``test_walker_catches_in_function_call_argument`` is the
    committed proof that the string-literal leg is real.
    """
    assert any(_KERNEL_ROOT.rglob("*.py")), "non-vacuity: src/kernel holds modules to scan"
    violations = collect_forbidden_vocabulary(_KERNEL_ROOT)

    assert violations == [], (
        "src/kernel/** must hold no specify_cli-identifying string or "
        "mission-type vocabulary, at any scope (kernel is the root layer; "
        "FR-004, SC-002, NFR-002).\nMove the domain knowledge to the "
        "layer that owns it and pass it to kernel as a parameter."
        "\nViolations:\n" + "\n".join(f"  {rel}:{lineno} — {detail}" for rel, lineno, detail in violations)
    )


def test_walker_catches_in_function_call_argument(tmp_path: Path) -> None:
    """Non-vacuity (NFR-002/NFR-004): a call-argument string literal IS detected.

    Reproduces the shape ``kernel.paths.get_package_asset_root()`` used before
    FR-004 -- an ``importlib.resources.files(...)`` call on a higher package,
    nested inside a function -- and asserts the walker flags it. Were the walker downgraded to
    a module-body-only or import-only scan (what the pre-existing pytestarch
    ``LayerRule`` effectively does), this test goes red, proving that rule's
    vacuity against this exact shape.
    """
    module = tmp_path / "paths.py"
    module.write_text(
        "import importlib.resources\n\n\n"
        "def get_package_asset_root():\n"
        '    resource = importlib.resources.files("specify_cli") / "missions"\n'
        "    return resource\n",
        encoding="utf-8",
    )

    violations = collect_forbidden_vocabulary(tmp_path, relative_to=tmp_path)

    assert violations == [("paths.py", 5, "string literal 'specify_cli'")]


def test_walker_ignores_docstrings_and_prose(tmp_path: Path) -> None:
    """No false positives: docstrings/comments explaining the boundary are prose.

    Mirrors the mission's own trap #3 -- ``src/kernel/paths.py`` legitimately
    mentions "specify_cli" in docstrings/comments explaining
    the layering rule (e.g. "kernel/ must not import specify_cli"); those are
    explanatory prose, not code, and must never be flagged.
    """
    (tmp_path / "clean.py").write_text(
        '"""This module about specify_cli lives in kernel.\n\n'
        "kernel/ must not import specify_cli (architectural layer rule).\n"
        '"""\n'
        "from __future__ import annotations\n"
        "\n"
        "# import specify_cli  <- a comment, not an import\n"
        "# Mirrors specify_cli.paths.render_runtime_path with identical semantics.\n"
        "\n"
        "\n"
        "def helper() -> None:\n"
        '    """Also mentions specify_cli, but is a docstring."""\n'
        "    return None\n",
        encoding="utf-8",
    )

    assert collect_forbidden_vocabulary(tmp_path, relative_to=tmp_path) == []
