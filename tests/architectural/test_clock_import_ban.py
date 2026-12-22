"""Import-ban gate (FR-012(a) / SC-001 / C-008): repo-wide raw ``datetime`` import ban.

Modelled on ``tests/architectural/test_kernel_no_charter_offering_import.py``: walks
the FULL AST (``ast.walk``) over every ``.py`` file under ``src/``, ``tests/``,
and ``scripts/`` (C-008's scope), so an in-function or in-``try`` stdlib
``datetime`` import is caught, not merely a module-level ``import``
statement. The one sanctioned holder is ``src/kernel/clock.py`` (the door,
landed in WP01a); every other occurrence is a violation. There is no exemption
list: the per-owner exemption files emptied when the remediation finished, and
that machinery was retired (#8399).

This is the (a) leg of FR-012's dual gate; the (b) leg (banned CALLS, e.g.
``datetime.now()``) is the sibling ``test_clock_call_ban.py``, which reuses a
different -- whole-module -- entry point of the same shared alias engine
(``tests/_support/wall_clock_assertions.py``). ``import time`` alone is never
banned here (only ``datetime`` imports); the call-ban separately bans the
``time.time()`` CALL (NFR-006 leaves ``time.monotonic``/``perf_counter``
untouched).
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from pathlib import Path

import pytest

from tests.architectural import _clock_gate_scan as scan
from tests.architectural._scan_non_vacuity import scan_coverage_shortfall

pytestmark = [pytest.mark.architectural]


def _datetime_import_linenos(path: Path) -> list[int]:
    """Line numbers of every raw stdlib ``datetime`` import in ``path``, full-AST."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    linenos: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".", 1)[0] == "datetime" for alias in node.names):
                linenos.append(node.lineno)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".", 1)[0] == "datetime":
            linenos.append(node.lineno)
    return linenos


def collect_import_ban_violations(paths: Iterable[Path]) -> list[tuple[Path, int]]:
    """``(path, lineno)`` for every raw ``datetime`` import outside the door, across ``paths``."""
    door = scan.DOOR_FILE.resolve()
    violations: list[tuple[Path, int]] = []
    for path in paths:
        if path.resolve() == door:
            continue
        violations.extend((path, lineno) for lineno in _datetime_import_linenos(path))
    return sorted(violations, key=lambda item: (str(item[0]), item[1]))


def test_scan_reaches_every_tracked_file() -> None:
    """A detector that silently skips files must go red: the scan is compared with git, not a count (#8394)."""
    scanned = scan.iter_python_files()
    gaps = [gap for root in scan.SCAN_ROOTS for gap in scan_coverage_shortfall(scanned, root)]
    assert not gaps, f"the scan missed tracked files: {gaps}"


def test_no_raw_datetime_import_outside_the_door() -> None:
    """FR-012(a)/SC-001: no ``import datetime``/``from datetime import ...`` outside kernel.clock.

    Non-vacuity: the ``test_planted_*`` tests below feed a planted import to the
    same detector this test runs over the tree.
    """
    violations = collect_import_ban_violations(scan.iter_python_files())

    assert violations == [], (
        "Raw stdlib `datetime` imports are banned outside src/kernel/clock.py "
        "(the single door, FR-012(a)). Import from kernel.clock instead.\nViolations:\n"
        + "\n".join(f"  {scan.relpath(p)}:{lineno}" for p, lineno in violations)
    )


def test_planted_import_violation_fires(tmp_path: Path) -> None:
    """C-009 non-vacuity: a planted ``import datetime`` in an unexempted file IS caught."""
    module = tmp_path / "offender.py"
    module.write_text("import datetime\n\ndatetime.timedelta(seconds=1)\n", encoding="utf-8")

    violations = collect_import_ban_violations([module])

    assert violations == [(module, 1)]


def test_planted_from_import_violation_fires(tmp_path: Path) -> None:
    """A ``from datetime import datetime`` (not a bare ``import datetime``) is also caught."""
    module = tmp_path / "offender.py"
    module.write_text("from datetime import datetime\n", encoding="utf-8")

    violations = collect_import_ban_violations([module])

    assert violations == [(module, 1)]


def test_in_function_import_is_caught(tmp_path: Path) -> None:
    """Full-AST walk (not module-level-only): an in-function import is still caught."""
    module = tmp_path / "offender.py"
    module.write_text(
        "def helper():\n    import datetime\n    return datetime.timedelta(seconds=1)\n",
        encoding="utf-8",
    )

    violations = collect_import_ban_violations([module])

    assert violations == [(module, 2)]


def test_door_file_itself_is_exempt() -> None:
    """The one sanctioned holder never counts as a violation of its own gate."""
    violations = collect_import_ban_violations([scan.DOOR_FILE])

    assert violations == []


def test_import_time_alone_is_not_banned_here(tmp_path: Path) -> None:
    """NFR-006: a bare ``import time`` (no ``datetime`` import) is never flagged by THIS gate."""
    module = tmp_path / "offender.py"
    module.write_text("import time\n\ntime.monotonic()\n", encoding="utf-8")

    violations = collect_import_ban_violations([module])

    assert violations == []
