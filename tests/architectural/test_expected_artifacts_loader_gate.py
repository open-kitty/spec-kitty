"""Non-vacuous arch-gate (FR-011, DIRECTIVE_043): bare ``ExpectedArtifactManifest``
construction is forbidden outside the one module that owns it.

Mission ``expected-artifacts-loader-unification-01M1C9VQ`` (#3770/#3412, epic
#3410) gave ``ExpectedArtifactManifest`` ONE loading authority and deleted the
orphan ``ExpectedArtifactManifest.from_yaml_file`` (which constructed via
``cls(**data)``). Mission core-consumes-only-01MA3P9W deleted the governance
package that held that authority: the manifest is now projected from a
Mission's recorded definition, and the model, its one constructor
(``manifest_from_definition``) and its loader (``ManifestRegistry``) share
``specify_cli/dossier/manifest.py``. This gate keeps both defect classes dead:

- a bare ``ExpectedArtifactManifest.model_validate(`` call anywhere would
  regrow a mirror loader;
- a bare ``ExpectedArtifactManifest(`` construction outside the owning module
  would reopen the ``from_yaml_file`` class of bug (a second way to build a
  manifest that bypasses the recorded definition).

**AST, not regex (load-bearing).** A regex for ``ExpectedArtifactManifest(``
would false-match a class statement; the detector only visits ``ast.Call``
nodes, so ``class ExpectedArtifactManifest:`` is structurally invisible to it
(``test_model_class_definition_is_not_flagged``).

**Allowlist:** exactly ``specify_cli/dossier/manifest.py``, holding exactly one
construction call (in ``manifest_from_definition``) and no ``model_validate``.

Non-vacuity (DIRECTIVE_043): equality floors on the allowlist and on the owning
module's call count, self-mutation tests that plant a forbidden call in an
unexempted file, a scanned-file floor, and negative controls.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import ast

import pytest

pytestmark = [pytest.mark.architectural]

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src"

#: The class this gate polices. Kept as a single constant so the two AST
#: match branches (model_validate receiver / bare-construction callee) key
#: off one literal, never a duplicated string.
_TARGET_CLASS = "ExpectedArtifactManifest"

#: The ONLY module (``src/``-relative, POSIX) permitted to construct
#: ``ExpectedArtifactManifest(`` directly. Frozen: DIRECTIVE_043's
#: shrink-only rule means this set may only shrink in a future mission
#: (e.g. if the authority itself is further split) -- never silently grow.
#: Growing it is a one-line diff to THIS constant, which is the intended
#: code-review checkpoint.
ALLOWLIST_MODULES: frozenset[str] = frozenset(
    {
        "specify_cli/dossier/manifest.py",
    }
)

#: NOTE-3 (mirrors the clock-gate precedent, tests/architectural/_clock_gate_scan.py):
#: a detector silently scanning zero files must go red, not pass vacuously.
MIN_SCANNED_FILES = 500


class _Violation(NamedTuple):
    """One forbidden call site: 1-indexed source line + the matched call shape."""

    line: int
    kind: str  # "model_validate" | "construction"


class _ManifestConstructionVisitor(ast.NodeVisitor):
    """Flags ``<expr matching ExpectedArtifactManifest>.model_validate(...)``
    and bare ``<expr matching ExpectedArtifactManifest>(...)`` calls.

    "Matching" means: the literal name ``ExpectedArtifactManifest`` (always
    recognized, since it is never rebound to something else's identity by
    that name), OR a local alias introduced by
    ``from <anywhere> import ExpectedArtifactManifest as <alias>`` in the
    same file. A qualified attribute chain (``module.ExpectedArtifactManifest``,
    ``module.ExpectedArtifactManifest.model_validate``) is matched via its
    right-most attribute name, so an aliased module import
    (``import specify_cli.dossier.manifest as em``)
    does not evade detection either -- only the FINAL path segment has to
    read ``ExpectedArtifactManifest`` (or a same-file import alias of it).
    """

    def __init__(self) -> None:
        self.violations: list[_Violation] = []
        self._aliases: set[str] = {_TARGET_CLASS}

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == _TARGET_CLASS:
                self._aliases.add(alias.asname or alias.name)
        self.generic_visit(node)

    def _terminal_name(self, node: ast.expr) -> str | None:
        """The final identifier of a (possibly chained) attribute/name expression."""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return None

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "model_validate":
            receiver = self._terminal_name(func.value)
            if receiver in self._aliases:
                self.violations.append(_Violation(node.lineno, "model_validate"))
        elif isinstance(func, ast.Name) and func.id in self._aliases:
            self.violations.append(_Violation(node.lineno, "construction"))
        elif isinstance(func, ast.Attribute) and func.attr == _TARGET_CLASS:
            # Qualified bare construction, e.g. `module.ExpectedArtifactManifest(...)`.
            self.violations.append(_Violation(node.lineno, "construction"))
        self.generic_visit(node)


def _relpath(path: Path) -> str:
    """``src/``-relative POSIX path -- matches ``ALLOWLIST_MODULES``' key format."""
    return path.resolve().relative_to(SRC_ROOT).as_posix()


def find_violations_in_source(source: str) -> list[_Violation]:
    """The gate's real detector, exposed for both file scanning and self-mutation tests."""
    tree = ast.parse(source)
    visitor = _ManifestConstructionVisitor()
    visitor.visit(tree)
    return sorted(visitor.violations, key=lambda v: v.line)


def find_violations_in_file(path: Path) -> list[_Violation]:
    return find_violations_in_source(path.read_text(encoding="utf-8"))


def iter_src_python_files() -> list[Path]:
    """Every ``.py`` file under ``src/``, ``__pycache__`` excluded."""
    return sorted(p for p in SRC_ROOT.rglob("*.py") if "__pycache__" not in p.parts)


def collect_violations_by_module() -> dict[str, list[_Violation]]:
    """``{repo-relative module path: [violations]}`` for every ``src/`` file with a hit."""
    result: dict[str, list[_Violation]] = {}
    for path in iter_src_python_files():
        violations = find_violations_in_file(path)
        if violations:
            result[_relpath(path)] = violations
    return result


# ---------------------------------------------------------------------------
# Non-vacuity leg 3: refactor-stable scan scope, guarded against silently
# scanning zero files.
# ---------------------------------------------------------------------------


def test_scanned_file_floor_is_met() -> None:
    scanned = iter_src_python_files()

    assert len(scanned) > MIN_SCANNED_FILES, f"only {len(scanned)} files scanned under {SRC_ROOT} -- the bare-construction gate would otherwise pass vacuously."


# ---------------------------------------------------------------------------
# The gate itself.
# ---------------------------------------------------------------------------


def test_no_forbidden_construction_outside_allowlist() -> None:
    """FR-011: no bare ``model_validate(``/``ExpectedArtifactManifest(`` outside the owning module."""
    by_module = collect_violations_by_module()

    offenders = {module: violations for module, violations in by_module.items() if module not in ALLOWLIST_MODULES}

    assert offenders == {}, (
        "Bare `ExpectedArtifactManifest.model_validate(`/`ExpectedArtifactManifest(` "
        "construction is forbidden outside the canonical loader "
        f"({sorted(ALLOWLIST_MODULES)}). Route through "
        "`specify_cli.dossier.manifest.ManifestRegistry.load_manifest` instead. Offenders:\n"
        + "\n".join(f"  {module}:{violation.line} ({violation.kind})" for module, violations in sorted(offenders.items()) for violation in violations)
    )


# ---------------------------------------------------------------------------
# Non-vacuity leg 1 (concrete floor) + leg 4 (shrink-only).
# ---------------------------------------------------------------------------


def test_allowlist_is_exactly_the_owning_module() -> None:
    """Concrete floor + shrink-only: the allowlist is an equality check.

    Widening it requires editing ``ALLOWLIST_MODULES`` -- a diff to THIS file --
    which is DIRECTIVE_043's code-review checkpoint for "never silently grow".
    """
    assert frozenset({"specify_cli/dossier/manifest.py"}) == ALLOWLIST_MODULES


def test_owning_module_contains_its_one_construction() -> None:
    """Concrete floor: the owning module actually builds the manifest, once.

    Guards against the gate passing vacuously because its target moved or
    disappeared out from under it.
    """
    owner = SRC_ROOT / "specify_cli" / "dossier" / "manifest.py"
    assert owner.is_file(), "the owning module is missing"

    violations = find_violations_in_file(owner)

    assert [v.kind for v in violations] == ["construction"], f"expected exactly 1 construction in the owning module, found {violations}"


# ---------------------------------------------------------------------------
# Non-vacuity leg 2: self-mutation -- prove the detector is not theater.
# ---------------------------------------------------------------------------


def test_forbidden_model_validate_call_is_flagged_via_self_mutation(tmp_path: Path) -> None:
    """A planted `ExpectedArtifactManifest.model_validate(` in an unexempted file IS caught."""
    module = tmp_path / "offender.py"
    module.write_text(
        "from specify_cli.dossier.manifest import ExpectedArtifactManifest\n\n"
        "def offending_loader(raw):\n"
        "    return ExpectedArtifactManifest.model_validate(raw)\n",
        encoding="utf-8",
    )

    violations = find_violations_in_file(module)

    assert [v.kind for v in violations] == ["model_validate"]
    assert violations[0].line == 4


def test_forbidden_bare_construction_call_is_flagged_via_self_mutation(tmp_path: Path) -> None:
    """A planted bare `ExpectedArtifactManifest(` construction in an unexempted file IS caught.

    This is the ``from_yaml_file``/``cls(**data)`` class of bypass (D6):
    a ``model_validate``-only gate would miss this shape entirely.
    """
    module = tmp_path / "offender.py"
    module.write_text(
        "from specify_cli.dossier.manifest import ExpectedArtifactManifest\n\ndef offending_constructor(**data):\n    return ExpectedArtifactManifest(**data)\n",
        encoding="utf-8",
    )

    violations = find_violations_in_file(module)

    assert [v.kind for v in violations] == ["construction"]
    assert violations[0].line == 4


def test_aliased_import_construction_is_flagged_via_self_mutation(tmp_path: Path) -> None:
    """`from ... import ExpectedArtifactManifest as EAM; EAM(...)` is caught too (alias-of-name form)."""
    module = tmp_path / "offender.py"
    module.write_text(
        "from specify_cli.dossier.manifest import ExpectedArtifactManifest as EAM\n\ndef offending(**data):\n    return EAM(**data)\n",
        encoding="utf-8",
    )

    violations = find_violations_in_file(module)

    assert [v.kind for v in violations] == ["construction"]


def test_qualified_module_attribute_construction_is_flagged(tmp_path: Path) -> None:
    """`module.ExpectedArtifactManifest(...)` (qualified attribute form) is caught (no import-tracking needed)."""
    module = tmp_path / "offender.py"
    module.write_text(
        "import specify_cli.dossier.manifest as em\n\ndef offending(**data):\n    return em.ExpectedArtifactManifest(**data)\n",
        encoding="utf-8",
    )

    violations = find_violations_in_file(module)

    assert [v.kind for v in violations] == ["construction"]


# ---------------------------------------------------------------------------
# Negative controls -- the detector must NOT over-fire.
# ---------------------------------------------------------------------------


def test_model_class_definition_is_not_flagged(tmp_path: Path) -> None:
    """The class statement itself (`class ExpectedArtifactManifest(BaseModel):`) is not a Call -- no false positive.

    This is the exact reason the contract mandates AST over regex: a regex
    for `ExpectedArtifactManifest(` matches this line's substring, but
    `ast.ClassDef` never produces an `ast.Call` node for its base-class
    list, so the real detector correctly ignores it with zero special-case
    logic.
    """
    module = tmp_path / "model.py"
    module.write_text(
        "from pydantic import BaseModel\n\n\nclass ExpectedArtifactManifest(BaseModel):\n    pass\n",
        encoding="utf-8",
    )

    assert find_violations_in_file(module) == []


def test_unrelated_model_validate_call_is_not_flagged(tmp_path: Path) -> None:
    """`SomeOtherModel.model_validate(...)` is not flagged -- the detector binds to the specific class name."""
    module = tmp_path / "offender.py"
    module.write_text(
        "from pydantic import BaseModel\n\n\nclass SomeOtherModel(BaseModel):\n    pass\n\n\nSomeOtherModel.model_validate({})\n",
        encoding="utf-8",
    )

    assert find_violations_in_file(module) == []


def test_locally_shadowed_bare_name_is_still_flagged_conservatively(tmp_path: Path) -> None:
    """A same-named local function (no import of the real model) is STILL flagged -- deliberately conservative.

    The detector does no full symbol resolution (it is a lightweight
    per-file AST walk, matching the house style of the other call-ban
    gates in this directory); it matches the bare name
    ``ExpectedArtifactManifest`` unconditionally, whether or not the file
    actually imports the real model. This means a hypothetical unrelated
    local function sharing the exact class name would also be flagged
    (a false positive in the adversarial-shadow case). That direction is
    the SAFE one for an arch-gate: erring toward over-flagging a
    vanishingly unlikely name collision is preferable to a detector that
    can be evaded by NOT importing the real class -- which would defeat
    the whole point of a construction ban.
    """
    module = tmp_path / "offender.py"
    module.write_text(
        "def ExpectedArtifactManifest(*args, **kwargs):\n    raise NotImplementedError\n\n\nExpectedArtifactManifest()\n",
        encoding="utf-8",
    )

    assert find_violations_in_file(module) == [_Violation(5, "construction")]


# ---------------------------------------------------------------------------
# T021 grep proof, mechanically re-checked (not just documented in the docstring).
# ---------------------------------------------------------------------------


def test_single_module_owns_all_matching_calls() -> None:
    """SC-001: exactly ONE production module contains any matching call."""
    by_module = collect_violations_by_module()

    assert set(by_module) == {"specify_cli/dossier/manifest.py"}, f"expected exactly one module with matching calls, found: {sorted(by_module)}"


def test_from_yaml_file_is_fully_retired() -> None:
    """FR-013/WP01-T003: `ExpectedArtifactManifest.from_yaml_file` (the `cls(**data)` orphan) is gone from src/."""
    hits = [_relpath(path) for path in iter_src_python_files() if "from_yaml_file" in path.read_text(encoding="utf-8")]

    assert hits == [], f"`from_yaml_file` must be fully deleted from src/ (FR-013); still referenced in: {hits}"
