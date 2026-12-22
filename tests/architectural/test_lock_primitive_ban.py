"""Lock-primitive ban gate (FR-010 / DIRECTIVE_043): repo-wide banned raw locking.

Modelled on ``tests/architectural/test_clock_import_ban.py`` +
``test_clock_call_ban.py`` (the ``kernel.clock`` dual gate) and
``tests/architectural/test_os_detection_ban.py`` (the sibling OS-detection
single-idiom-family gate this one most closely mirrors structurally). See
``tests.architectural._lock_gate_scan`` for the full rationale behind this
gate's scan-scope divergence from the clock template.

**Scope**: bans raw ``msvcrt``/``fcntl``/``filelock`` import AND call outside
``src/kernel/locks.py`` (the sole sanctioned door, T010), scanning ``src/``
ONLY -- ``tests/``/``scripts/`` legitimately exercise raw locking (the
parity harness in ``tests/kernel/test_lock_parity.py`` simulates it
directly) and are out of scope by design (post-tasks squad MF-1).

**C-004 (predicate honours the holder)**: the door is excluded from the ban
entirely (mirrors the OS-detection gate's ``relpath != door`` guard below),
so the door's own raw ``msvcrt.locking``/``fcntl.flock`` calls never trip
the predicate. The invariant enforced is
narrowly "no raw locking outside the sanctioned holder" -- never a blunt "no
read under lock" that would misfire on the door's own diagnostics.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.architectural import _lock_gate_scan as scan
from tests.architectural._scan_non_vacuity import scan_coverage_shortfall
from tests.architectural._ratchet_keys import CompositeKey, composite_key

pytestmark = [pytest.mark.architectural]

Violation = tuple[str, int]


def _violations_for_file(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return scan.find_lock_ban_violations(tree)


def collect_violations(paths: Iterable[Path]) -> list[Violation]:
    """``(repo-relative path, line)`` for every banned raw-lock shape across ``paths``."""
    violations: list[Violation] = []
    for path in paths:
        relpath = scan.relpath(path)
        violations.extend((relpath, lineno) for lineno in _violations_for_file(path))
    return sorted(violations)


def test_scan_reaches_every_tracked_file() -> None:
    """A detector that silently skips files must go red: the scan is compared with git, not a count (#8394)."""
    scanned = scan.iter_python_files()
    gaps = [gap for root in scan.SCAN_ROOTS for gap in scan_coverage_shortfall(scanned, root, excluded=scan.is_excluded)]
    assert not gaps, f"the scan missed tracked files: {gaps}"


def test_door_contains_the_concrete_floor() -> None:
    """Concrete floor (FR-010): the canonical door must actually CONTAIN both raw primitives.

    Non-vacuity: deleting ``kernel/locks.py``'s own ``msvcrt.locking``/
    ``fcntl.flock`` bodies (e.g. hollowing ``_os_lock`` out to a no-op) must
    fail this assertion, not silently pass -- a gate whose door can be
    emptied out while the gate stays green is not a floor at all.
    """
    violations = _violations_for_file(scan.DOOR_FILE)

    assert violations, f"{scan.relpath(scan.DOOR_FILE)} no longer contains a recognizable raw msvcrt/fcntl call -- the door's own body has been hollowed out."

    door_source = scan.DOOR_FILE.read_text(encoding="utf-8")
    assert "msvcrt.locking(" in door_source, "the door must retain its Windows-side msvcrt.locking() call"
    assert "fcntl.flock(" in door_source, "the door must retain its POSIX-side fcntl.flock() call"


class _LockFinding(NamedTuple):
    """One raw-lock finding: its content identity plus its current line."""

    key: CompositeKey
    lineno: int


#: The door's repo-relative path, fixed at import (before any test monkeypatches ``scan.REPO_ROOT``).
_DOOR_RELPATH = scan.relpath(scan.DOOR_FILE)


def _scanned_sources() -> dict[str, str]:
    """``{repo-relative path: source}`` for every scanned file."""
    return {scan.relpath(path): path.read_text(encoding="utf-8") for path in scan.iter_python_files()}


def _lock_findings(sources: Mapping[str, str]) -> list[_LockFinding]:
    """Every raw-lock finding outside the door, keyed by ``(relpath, qualname, token_line)``."""
    findings: list[_LockFinding] = []
    for relpath, source in sorted(sources.items()):
        if relpath == _DOOR_RELPATH:
            continue
        for lineno in scan.find_lock_ban_violations(ast.parse(source)):
            findings.append(_LockFinding((relpath, *composite_key(source, lineno)), lineno))
    return findings


def test_no_banned_raw_lock_usage_outside_the_door() -> None:
    """FR-010: no raw msvcrt/fcntl/filelock import or call outside kernel/locks.py.

    There is no exemption list: the per-work-package exemption files emptied
    when the migration finished and were retired (#8399). Non-vacuity: the
    ``test_planted_*`` tests feed planted usages to the same detector.
    """
    unexpected = _lock_findings(_scanned_sources())

    assert unexpected == [], (
        "Raw lock primitives (`import msvcrt`/`fcntl`/`filelock`, "
        "`msvcrt.locking(...)`, `fcntl.flock/lockf(...)`, `FileLock(...)`) "
        f"are banned outside {_DOOR_RELPATH} (the single door, FR-010). Route through "
        "kernel.locks (MachineFileLock / SyncMachineFileLock / machine_file_lock)."
        "\nViolations:\n" + "\n".join(f"  {finding.key[0]}:{finding.lineno}" for finding in unexpected)
    )


def test_planted_import_msvcrt_fires(tmp_path: Path) -> None:
    """C-009 non-vacuity: a planted ``import msvcrt`` in an unexempted file IS caught."""
    module = tmp_path / "offender.py"
    module.write_text("import msvcrt\n", encoding="utf-8")

    assert _violations_for_file(module) == [1]


def test_planted_import_fcntl_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("import fcntl\n", encoding="utf-8")

    assert _violations_for_file(module) == [1]


def test_planted_from_filelock_import_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("from filelock import FileLock\n", encoding="utf-8")

    assert _violations_for_file(module) == [1]


def test_planted_msvcrt_locking_call_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("import msvcrt\n\nmsvcrt.locking(3, 0, 1)\n", encoding="utf-8")

    assert _violations_for_file(module) == [1, 3]


def test_planted_fcntl_flock_call_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("import fcntl\n\nfcntl.flock(3, fcntl.LOCK_EX)\n", encoding="utf-8")

    assert _violations_for_file(module) == [1, 3]


def test_planted_fcntl_lockf_call_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("import fcntl\n\nfcntl.lockf(3, fcntl.LOCK_EX)\n", encoding="utf-8")

    assert _violations_for_file(module) == [1, 3]


def test_planted_filelock_constructor_call_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("from filelock import FileLock\n\nlock = FileLock('x')\n", encoding="utf-8")

    assert _violations_for_file(module) == [1, 3]


def test_planted_filelock_module_attribute_call_fires(tmp_path: Path) -> None:
    module = tmp_path / "offender.py"
    module.write_text("import filelock\n\nlock = filelock.FileLock('x')\n", encoding="utf-8")

    assert _violations_for_file(module) == [1, 3]


def test_in_function_usage_is_caught(tmp_path: Path) -> None:
    """Full-AST walk (not module-level-only): an in-function import/call is still caught."""
    module = tmp_path / "offender.py"
    module.write_text(
        "def helper():\n    import fcntl\n    fcntl.flock(3, fcntl.LOCK_EX)\n",
        encoding="utf-8",
    )

    assert _violations_for_file(module) == [2, 3]


def test_door_file_itself_is_exempt_by_construction() -> None:
    """The door holds raw lock primitives, and the gate excludes it by its own path."""
    door_relpath = scan.relpath(scan.DOOR_FILE)
    door_source = scan.DOOR_FILE.read_text(encoding="utf-8")

    assert door_relpath == _DOOR_RELPATH
    assert scan.find_lock_ban_violations(ast.parse(door_source)), "control: the door itself uses raw lock primitives"
    assert _lock_findings({door_relpath: door_source}) == []


def test_unrelated_locking_named_function_does_not_fire(tmp_path: Path) -> None:
    """Negative (over-fire boundary): an unrelated ``.locking(...)``/``.flock(...)`` on a non-msvcrt/fcntl receiver never fires."""
    module = tmp_path / "offender.py"
    source = (
        "class Scheduler:\n"
        "    def locking(self, *a):\n"
        "        pass\n\n\n"
        "class Herd:\n"
        "    def flock(self, *a):\n"
        "        pass\n\n\n"
        "Scheduler().locking(1)\n"
        "Herd().flock(2)\n"
    )
    module.write_text(source, encoding="utf-8")

    assert _violations_for_file(module) == []


def test_unrelated_filelock_named_callable_is_a_disclosed_over_fire(tmp_path: Path) -> None:
    """Disclosed limitation (not a negative): a bare ``FileLock(...)`` call fires by name alone.

    The detector matches the call SHAPE (a name-only call to ``FileLock``),
    not a verified import binding -- mirroring the clock gate's own
    disclosed residuals (``test_clock_call_ban.py``'s "HONEST LIMITS"
    section). In this repo no production code defines its own callable named
    ``FileLock``, so this over-fire never actually costs anything; recording
    it here (rather than silently assuming precision) keeps the gate honest
    about its detection boundary.
    """
    module = tmp_path / "offender.py"
    module.write_text("def FileLock(*a):\n    return None\n\n\nFileLock('x')\n", encoding="utf-8")

    assert _violations_for_file(module) == [5]
