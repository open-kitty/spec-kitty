"""Keep every production root on the public surface of Events' generated clients."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.architectural.test_shared_package_boundary import _PRODUCTION_ROOTS

pytestmark = pytest.mark.architectural

_PACKAGES = ("openkitty_events_mission_status_client", "openkitty_events_mission_write_client")


def _is_private_segment(segment: str) -> bool:
    """A single leading underscore marks private; dunders (``__version__``) are public."""
    return segment.startswith("_") and not (segment.startswith("__") and segment.endswith("__"))


def _is_private_module(module: str) -> bool:
    """True when *module* is one of the clients or a submodule with a private segment."""
    head, *rest = module.split(".")
    return head in _PACKAGES and any(_is_private_segment(part) for part in rest)


def _private_imports(paths: list[Path]) -> list[str]:
    """Report private events imports: a private module path or a private imported name.

    The gate checks ``alias.name`` (the name taken from the package), never
    ``asname``, so ``from pkg import public as _local`` stays clean and
    ``from pkg.mod import _private as public_name`` is caught. A private
    attribute read through a name bound from a client package
    (``from pkg.conformance import validators; validators._MAP``) is caught
    too. Docstrings are not parsed as imports. There is no allowlist. Known
    limit: a dynamic ``importlib.import_module("pkg._mod")`` is not followed.
    """
    offenders: list[str] = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        offenders.extend(_private_import_findings(path, tree))
        offenders.extend(_private_attribute_findings(path, tree))
    return offenders


def _private_import_findings(path: Path, tree: ast.Module) -> list[str]:
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if _is_private_module(node.module):
                found.append(f"{path}:{node.lineno} -> {node.module}")
            elif node.module.split(".")[0] in _PACKAGES:
                found.extend(f"{path}:{node.lineno} -> {node.module}.{alias.name}" for alias in node.names if _is_private_segment(alias.name))
        elif isinstance(node, ast.Import):
            found.extend(f"{path}:{node.lineno} -> {alias.name}" for alias in node.names if _is_private_module(alias.name))
    return found


def _package_bound_names(tree: ast.Module) -> dict[str, str]:
    """Local names bound by an import from a client package, mapped to their origin."""
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 and node.module.split(".")[0] in _PACKAGES:
            bound.update({alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names})
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in _PACKAGES:
                    local = alias.asname or alias.name.split(".")[0]
                    bound[local] = alias.name if alias.asname else local
    return bound


def _attribute_chain(node: ast.Attribute) -> tuple[str, list[str]] | None:
    """Return ``(root name, segments)`` for ``root.a.b`` or ``None`` when the root is not a Name."""
    segments = [node.attr]
    value = node.value
    while isinstance(value, ast.Attribute):
        segments.append(value.attr)
        value = value.value
    if not isinstance(value, ast.Name):
        return None
    return value.id, segments[::-1]


def _private_attribute_findings(path: Path, tree: ast.Module) -> list[str]:
    """Flag a private segment anywhere in an attribute chain rooted at a package-bound name."""
    bound = _package_bound_names(tree)
    found: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Attribute) and _is_private_segment(node.attr)):
            continue
        chain = _attribute_chain(node)
        if chain is not None and chain[0] in bound:
            found.append(f"{path}:{node.lineno} -> {bound[chain[0]]}.{'.'.join(chain[1])}")
    return found


def test_cli_never_imports_private_events_names(tmp_path: Path) -> None:
    """Scan every production root and prove the same oracle rejects planted bypasses."""
    corpus = sorted(path for root in _PRODUCTION_ROOTS for path in root.rglob("*.py"))
    assert corpus
    assert _private_imports(corpus) == []

    control = tmp_path / "control.py"
    control.write_text(
        '"""from openkitty_events_mission_write_client.api.validators import _EVENT_TYPE_TO_MODEL"""\n'
        "from openkitty_events_mission_write_client import Event as _Event\n"
        "from openkitty_events_mission_write_client.models import reduce\n"
        "from openkitty_events_mission_write_client import __version__\n"
        "from openkitty_events_mission_write_client.api import validators\n"
        "validators.validate_event\n"
        "reduce.__name__\n",
        encoding="utf-8",
    )
    assert _private_imports([control]) == []

    for index, (source, expected) in enumerate(
        (
            (
                "from openkitty_events_mission_write_client.api.validators import _EVENT_TYPE_TO_MODEL\n",
                "openkitty_events_mission_write_client.api.validators._EVENT_TYPE_TO_MODEL",
            ),
            ("from openkitty_events_mission_write_client.models import _RUNTIME_SLOTS as slots\n", "openkitty_events_mission_write_client.models._RUNTIME_SLOTS"),
            ("import openkitty_events_mission_write_client._private\n", "openkitty_events_mission_write_client._private"),
            (
                "from openkitty_events_mission_write_client.api import validators\nvalidators._EVENT_TYPE_TO_MODEL\n",
                "openkitty_events_mission_write_client.api.validators._EVENT_TYPE_TO_MODEL",
            ),
            (
                "import openkitty_events_mission_write_client.api.validators as v\nv._EVENT_TYPE_TO_MODEL\n",
                "openkitty_events_mission_write_client.api.validators._EVENT_TYPE_TO_MODEL",
            ),
            (
                "import openkitty_events_mission_write_client.status\nopenkitty_events_mission_write_client.status._reduce\n",
                "openkitty_events_mission_write_client.status._reduce",
            ),
        )
    ):
        fault = tmp_path / f"fault{index}.py"
        fault.write_text(source, encoding="utf-8")
        assert [finding.split(" -> ", 1)[1] for finding in _private_imports([fault])] == [expected]
