"""Kernel domain-agnostic sibling-path-resolution gate (FR-004, SC-002, NFR-002).

The documented dependency direction is::

    kernel (root) <- charter <- glossary/runtime/mission_runtime <- specify_cli

so no module under ``src/kernel/`` may hold a string identifying ``charter``,
``specify_cli``, or any mission-type name -- kernel must not know the
vocabulary of the layers above it.

Note (charter-code-topology-01M152G1, S5): the former ``src/doctrine``
package relocated to ``src/charter/offering`` (S2a), collapsing the
landscape chain from ``kernel <- doctrine <- charter <- ...`` to
``kernel <- charter <- ...``. This gate's forbidden vocabulary tracks that
collapse -- it now names ``"charter"`` (the layer that actually sits above
kernel today) rather than the retired ``"doctrine"`` name, so a real
``import charter`` / ``files("charter...")`` edge cannot slip through
vacuously just because the package was renamed.

Why this gate exists, given ``test_layer_rules.py`` already owns a pytestarch
``LayerRule`` for the same direction (``TestKernelIsolation.test_kernel_does_not_import_charter``):
**that rule is vacuous against the violation this gate targets.** pytestarch's
``LayerRule`` resolves *import edges* — it cannot see a string-literal
``importlib.resources.files("charter...")`` call, which is exactly the shape
``kernel.paths.get_package_asset_root()`` used before FR-004 (mission
``doctrine-consumer-surface-missions-extraction-01KZ6G6H``, back when the
package was still named ``doctrine``). Likewise
``test_charter_no_specify_cli_import.py`` (scoped to ``src/charter/``) and
``test_doctrine_wheel_closure.py`` (scoped to ``pyproject.toml`` manifest
declarations) do not cover a kernel-string-literal edge either (NFR-002) — a
gate that cannot fail on the one real violation it is nominally guarding is
worse than no gate, since it manufactures false confidence.

This module therefore mirrors ``collect_specify_cli_imports`` from
``test_charter_no_specify_cli_import.py``: it walks the **full AST**
(``ast.walk``), so an in-function, in-``try``, or f-string-embedded
occurrence is caught, not merely a module-level ``import`` statement.

Scope of the claim this gate proves (read this before citing it): it proves
zero occurrences of the literal strings ``"charter"``, ``"specify_cli"``, or
a mission-type name, in *code* positions (import statements, call arguments,
and f-string components) anywhere under ``src/kernel/``. Docstrings and
comments are explicitly out of scope -- ``ast`` does not expose comments at
all, and a docstring is excluded by position (the first statement of a
module/class/function body) rather than by content, so prose explaining the
boundary (e.g. "kernel/ must not import specify_cli") is never flagged. This
gate does not prove the absence of runtime coupling by other indirection
(``__import__``, environment-variable-supplied strings, etc.) -- those are
out of scope here by construction, same as the charter gate this mirrors.

Exemptions are content-addressed (DIR-041): ``_PRE_EXISTING_EXEMPTIONS`` holds
:class:`~tests.architectural._ratchet_keys.ContentDescriptor` values resolved
and matched through :mod:`tests.architectural._content_identity` (the single
matching authority), keyed by ``(rel_path, qualname, token_line)``. It is
empty since ``kernel/schema_utils.py`` was deleted (Mission
core-consumes-only-01MA3P9W); the drift and stale-descriptor proofs left with
it.
"""

from __future__ import annotations

import ast
import functools
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.architectural._content_identity import (
    partition_findings,
    resolve_allowlist,
)
from tests.architectural._ratchet_keys import CompositeKey, ContentDescriptor, composite_key

pytestmark = pytest.mark.architectural

_SRC = Path(__file__).resolve().parents[2] / "src"
_KERNEL_ROOT = _SRC / "kernel"

#: The exact forbidden literals (SC-002 / the mission's kernel-resolution-
#: primitive.md contract): the two upward-layer package names, plus the four
#: mission-type identifiers kernel.paths used to hard-code.
#:
#: ``"doctrine"`` was replaced by ``"charter"`` (charter-code-topology-01M152G1,
#: S5): the former ``src/doctrine`` package relocated to
#: ``src/charter/offering`` (S2a), collapsing the landscape chain to
#: ``kernel <- charter <- ...``. The forbidden vocabulary must name the layer
#: that now actually sits above kernel -- ``doctrine`` no longer exists as a
#: top-level package, so keeping it here would let a real
#: ``import charter`` / ``files("charter...")`` edge slip through vacuously.
_FORBIDDEN_STRINGS = frozenset(
    {
        "charter",
        "specify_cli",
        "software-dev",
        "documentation",
        "research",
        "plan",
    }
)

#: Import-statement module roots that are always forbidden regardless of the
#: exact-string check above (``import charter.x`` never has a bare
#: ``"charter"`` string node, but is exactly as much of a violation).
_FORBIDDEN_IMPORT_ROOTS = frozenset({"charter", "specify_cli"})

#: Content-addressed exemptions (DIR-041), matched by
#: :func:`tests.architectural._content_identity.partition_findings`. Empty: the
#: two ``kernel/schema_utils.py`` descriptors met their #3206 exit when the
#: module was deleted with the governance package (Mission
#: core-consumes-only-01MA3P9W, FR-001). Never add one for a file a later WP owns.
_PRE_EXISTING_EXEMPTIONS: tuple[ContentDescriptor, ...] = ()


def _matches_forbidden_vocabulary(value: str) -> bool:
    """True if ``value`` IS a forbidden root, or dot-segments into one.

    Segment/prefix-aware: catches both an exact forbidden literal
    (``"doctrine"``) and a dotted-module-path literal rooted in one
    (``"charter.offering.schemas"``) -- the string-literal shape
    ``importlib.resources.files("charter.offering.schemas")`` uses, which is the
    literal-string equivalent of ``import charter.offering.schemas`` already caught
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


def test_kernel_holds_no_charter_or_specify_cli_vocabulary() -> None:
    """FR-004 / SC-002: no ``src/kernel/**`` module names doctrine/specify_cli/mission-types.

    This is the FR-004 / SC-002 / NFR-002 gate. It fails on module-level
    imports, in-function imports, and any exact string literal (including as
    a call argument or f-string component) matching the forbidden vocabulary.
    See ``test_walker_catches_in_function_call_argument`` for the committed
    proof that the string-literal leg is real (mirrors the charter gate's own
    NFR-004-style self-mutation discipline).

    Each ``_PRE_EXISTING_EXEMPTIONS`` descriptor suppresses at most one
    finding, matched by content identity ``(rel_path, qualname, token_line)``
    rather than by line number -- any *other* violation, including a new one
    elsewhere in the same function, still reds this gate.
    """
    unexpected, _suppressed, _unused = _split_kernel_findings(_kernel_sources(), _resolved_kernel_allowlist()[0])
    violations = [(finding.key[0], finding.lineno, finding.detail) for finding in unexpected]

    assert violations == [], (
        "src/kernel/** must hold no doctrine-/specify_cli-identifying string or "
        "mission-type vocabulary, at any scope (kernel is the root layer; "
        "FR-004, SC-002, NFR-002).\nResolve via the domain-agnostic "
        "kernel.sibling_paths.resolve_installed_sibling primitive instead, "
        "with the caller supplying its own __file__ and sibling-relative "
        "path.\nViolations:\n" + "\n".join(f"  {rel}:{lineno} — {detail}" for rel, lineno, detail in violations)
    )


def test_walker_catches_in_function_call_argument(tmp_path: Path) -> None:
    """Non-vacuity (NFR-002/NFR-004): a call-argument string literal IS detected.

    Reproduces the exact shape ``kernel.paths.get_package_asset_root()`` used
    before FR-004 -- ``importlib.resources.files("charter")`` nested inside a
    function -- and asserts the walker flags it. Were the walker downgraded to
    a module-body-only or import-only scan (what the pre-existing pytestarch
    ``LayerRule`` effectively does), this test goes red, proving that rule's
    vacuity against this exact shape.
    """
    module = tmp_path / "paths.py"
    module.write_text(
        'import importlib.resources\n\n\ndef get_package_asset_root():\n    resource = importlib.resources.files("charter") / "missions"\n    return resource\n',
        encoding="utf-8",
    )

    violations = collect_forbidden_vocabulary(tmp_path, relative_to=tmp_path)

    assert violations == [("paths.py", 5, "string literal 'charter'")]


def test_walker_ignores_docstrings_and_prose(tmp_path: Path) -> None:
    """No false positives: docstrings/comments explaining the boundary are prose.

    Mirrors the mission's own trap #3 -- ``src/kernel/paths.py`` legitimately
    mentions "charter" and "specify_cli" in docstrings/comments explaining
    the layering rule (e.g. "kernel/ must not import specify_cli"); those are
    explanatory prose, not code, and must never be flagged.
    """
    (tmp_path / "clean.py").write_text(
        '"""This module about charter and specify_cli lives in kernel.\n\n'
        "kernel/ must not import specify_cli (architectural layer rule).\n"
        '"""\n'
        "from __future__ import annotations\n"
        "\n"
        "# import charter  <- a comment, not an import\n"
        "# Mirrors specify_cli.paths.render_runtime_path with identical semantics.\n"
        "\n"
        "\n"
        "def helper() -> None:\n"
        '    """Also mentions charter and specify_cli, but is a docstring."""\n'
        "    return None\n",
        encoding="utf-8",
    )

    assert collect_forbidden_vocabulary(tmp_path, relative_to=tmp_path) == []


# ---------------------------------------------------------------------------
# Line-drift tolerance (NFR-001): the exemptions must survive line drift
# ---------------------------------------------------------------------------


class _KernelFinding(NamedTuple):
    """One kernel vocabulary finding: its content identity plus its current line."""

    key: CompositeKey
    lineno: int
    detail: str


def _kernel_sources() -> dict[str, str]:
    """``{src-relative path: source}`` for every module under ``src/kernel/``."""
    return {str(path.relative_to(_SRC)): path.read_text(encoding="utf-8") for path in sorted(_KERNEL_ROOT.rglob("*.py")) if "__pycache__" not in path.parts}


def _kernel_findings(sources: Mapping[str, str]) -> list[_KernelFinding]:
    """Every vocabulary finding in *sources*, keyed by ``(rel, qualname, token_line)``."""
    findings: list[_KernelFinding] = []
    for rel, source in sorted(sources.items()):
        for _rel, lineno, detail in _scan_source(source, rel):
            findings.append(_KernelFinding((rel, *composite_key(source, lineno)), lineno, detail))
    return findings


def _source_under_src(rel: str) -> str:
    return (_SRC / rel).read_text(encoding="utf-8")


@functools.cache
def _resolved_kernel_allowlist() -> tuple[Counter[CompositeKey], list[tuple[ContentDescriptor, str]]]:
    """``_PRE_EXISTING_EXEMPTIONS`` resolved against the real tree (standing gate + stale test)."""
    return resolve_allowlist(_PRE_EXISTING_EXEMPTIONS, _source_under_src)


def _split_kernel_findings(sources: Mapping[str, str], allowed: Counter[CompositeKey]) -> tuple[list[_KernelFinding], list[_KernelFinding], Counter[CompositeKey]]:
    """Split the findings in *sources* into ``(unexpected, suppressed, unused)`` via :func:`partition_findings`."""
    findings = _kernel_findings(sources)
    unexpected, unused = partition_findings(((finding.key, finding) for finding in findings), allowed)
    reported = set(unexpected)
    return unexpected, [finding for finding in findings if finding not in reported], unused
