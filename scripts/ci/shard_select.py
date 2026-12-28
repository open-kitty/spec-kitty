"""The one shard selector for the per-module CI matrix and the file-partitioned batteries
(mission ci-runtime-stabilisation-01M3TZH6, WP01/WP02; research D-01, D-24, charter C-010).

``module-tests.yml`` (step ``select``) runs its ``module`` CLI; the architectural battery
plugin and the nightly ``integration-next`` selector call :func:`battery_parts`; the gates
that prove completeness import the same functions, so there is no second copy of the rule.

Balance is by test count, not by measured time (operator ruling 2026-12-28): a module row
deals its collected tests round-robin over the sorted list (:func:`deal`), and a battery
places its test files by how many test functions each one defines (:func:`count_test_functions`,
read from the checkout, largest first onto the least-loaded shard; :func:`balance_files`).
No timing table is read, committed or refreshed.
An untimed test is not an unexecuted test: every collected test still runs in exactly one
shard, and imperfect balance costs minutes, never correctness.

:func:`enumerate_base_files` is THE list of battery test files (the plugin and the gate
model both call it, D-24).

Everything at module scope is standard library only, so the workflows can run it with a
bare interpreter.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

__all__ = [
    "DEFAULT_OUT_PATH",
    "DEFAULT_PYTHON_FILES",
    "EXIT_NO_TESTS",
    "EXIT_USAGE",
    "MODULE_SELECTION_MARKER_EXPR",
    "NORECURSE_DIR_PATTERNS",
    "BatteryPartition",
    "balance_files",
    "battery_parts",
    "count_test_functions",
    "deal",
    "enumerate_base_files",
    "escape_workflow_command_message",
    "main",
    "parse_shard",
    "resolve_module_test_dirs",
]

#: The single marker authority for module-row selection: the wall-clock/benchmark
#: budget guards (``performance``) and the concurrency/load suite (``stress``)
#: belong to the nightly lanes, never to a module shard.
MODULE_SELECTION_MARKER_EXPR: Final = "not performance and not stress"

#: Exit status for "nothing to select" -- the legacy heredoc's value.
EXIT_NO_TESTS: Final = 64

#: Exit status for a malformed command line (a bad ``--shard``): argparse's own usage-error status.
EXIT_USAGE: Final = 2

DEFAULT_OUT_PATH: Final = "shard_tests.txt"

#: pytest's default ``python_files`` (``pytest.ini`` does not override it; pinned
#: by ``test_module_shard_registry.py``).
DEFAULT_PYTHON_FILES: Final = ("test_*.py", "*_test.py")

#: Directory-name patterns pytest does not recurse into: its documented default
#: ``norecursedirs`` (``*.egg .* _darcs build CVS dist node_modules venv {arch}``)
#: plus ``__pycache__`` (it holds no ``.py`` files worth walking).
NORECURSE_DIR_PATTERNS: Final = ("*.egg", ".*", "_darcs", "build", "CVS", "dist", "node_modules", "venv", "{arch}", "__pycache__")

_NODE_ID_SEPARATOR: Final = "::"
_LOG_PREFIX: Final = "module-tests"
_FAST_PART: Final = "fast"
_CONFTEST: Final = "conftest.py"
#: A test function or method definition, at any indentation (pytest's default ``python_functions``).
_TEST_FUNCTION: Final = re.compile(r"^[ \t]*(?:async[ \t]+)?def[ \t]+test", re.MULTILINE)


def deal(items: Iterable[str], bins: int) -> list[list[str]]:
    """Deal *items* round-robin into *bins* after sorting them: bin ``k`` gets every ``bins``-th item from ``k``.

    Sorting first makes the result a function of the set alone (determinism under any input
    order). Every item lands in exactly one bin, and bin sizes differ by at most one.
    """
    if bins < 1:
        raise ValueError(f"bins must be >= 1, got {bins}")
    ordered = sorted(items)
    return [ordered[start::bins] for start in range(bins)]


def count_test_functions(path: Path) -> int:
    """How many test functions *path* defines: its weight in a file partition (at least 1).

    A static count of ``def test...`` lines, read from the checkout, so every process that
    partitions the same tree gets the same weights. A parametrized test counts once; a file
    that cannot be read weighs 1, so it is still placed.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return 1
    return max(1, len(_TEST_FUNCTION.findall(text)))


def balance_files(files: Iterable[str], bins: int, *, root: Path) -> list[list[str]]:
    """Place *files* into *bins* by test count: heaviest first onto the least-loaded bin.

    Ties break by path, so the result is a function of the file set and the checkout alone.
    Every file lands in exactly one bin. With equal weights it is :func:`deal`.
    """
    if bins < 1:
        raise ValueError(f"bins must be >= 1, got {bins}")
    weighted = sorted(((count_test_functions(root / name), name) for name in set(files)), key=lambda item: (-item[0], item[1]))
    loads = [0] * bins
    placed: list[list[str]] = [[] for _ in range(bins)]
    for weight, name in weighted:
        target = loads.index(min(loads))
        loads[target] += weight
        placed[target].append(name)
    return [sorted(bin_files) for bin_files in placed]


def escape_workflow_command_message(message: str) -> str:
    """Escape *message* for a GitHub workflow command (``%``, CR and LF)."""
    return message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _is_norecurse_dir(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in NORECURSE_DIR_PATTERNS)


def _is_collectable_test_file(name: str, python_files: Sequence[str]) -> bool:
    # pytest has no private-prefix rule: with the default ``python_files`` an ``_x_test.py`` IS collected.
    if name == _CONFTEST:
        return False
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in python_files)


def _walk_test_files(start: Path, python_files: Sequence[str]) -> Iterable[Path]:
    if start.is_file():
        if _is_collectable_test_file(start.name, python_files):
            yield start
        return
    for current, dirs, names in os.walk(start):
        dirs[:] = sorted(d for d in dirs if not _is_norecurse_dir(d))
        for name in sorted(names):
            if _is_collectable_test_file(name, python_files):
                yield Path(current) / name


def enumerate_base_files(
    paths: Sequence[str],
    *,
    deselect: Iterable[str] = (),
    root: Path,
    python_files: Sequence[str] = DEFAULT_PYTHON_FILES,
) -> tuple[str, ...]:
    """THE list of battery test files: repo-relative posix paths, sorted, de-duplicated.

    Mirrors pytest's default collection: it walks each of *paths* under *root*,
    skips :data:`NORECURSE_DIR_PATTERNS`, keeps basenames matching *python_files*
    and drops ``conftest.py``. Only whole-file *deselect*
    entries apply; a node-level entry (containing ``::``) removes tests, not a
    file, so it cannot change the file set and is ignored here.
    """
    dropped = {entry for entry in deselect if _NODE_ID_SEPARATOR not in entry}
    found = {path.relative_to(root).as_posix() for rel in paths for path in _walk_test_files(root / rel, python_files)}
    return tuple(sorted(found - dropped))


@dataclass(frozen=True)
class BatteryPartition:
    """The battery split: ``parts`` by key -- ``fast`` (the roster) and the numbered ``1/n`` ... ``n/n``."""

    parts: Mapping[str, frozenset[str]]

    @property
    def shard_keys(self) -> tuple[str, ...]:
        """The numbered part keys, in order (every key but ``fast``)."""
        return tuple(key for key in self.parts if key != _FAST_PART)


def battery_parts(base_files: Sequence[str], roster: Sequence[str], shard_count: int, *, root: Path) -> BatteryPartition:
    """Partition *base_files* into the ``fast`` roster and *shard_count* numbered shards (:func:`balance_files`).

    Order-independent: the result depends only on the two sets and the files under *root*. Every base file is in
    exactly one part. Raises :class:`ValueError` for ``shard_count < 1`` or a roster entry
    outside *base_files*.
    """
    if shard_count < 1:
        raise ValueError(f"shard_count must be >= 1, got {shard_count}")
    base = set(base_files)
    outside = sorted(set(roster) - base)
    if outside:
        raise ValueError(f"roster entries not in the base files: {', '.join(outside)}")
    parts: dict[str, frozenset[str]] = {_FAST_PART: frozenset(roster)}
    for index, files in enumerate(balance_files(base - set(roster), shard_count, root=root), start=1):
        parts[f"{index}/{shard_count}"] = frozenset(files)
    return BatteryPartition(parts)


def resolve_module_test_dirs(module: str, registry_test_dirs_json: str) -> list[str]:
    """The existing test directories to collect for *module*.

    Aggregate and dual-tree modules declare an explicit ``test_dirs`` JSON list
    in the registry; prefer its existing entries. Every other module falls back
    to the mirrored ``tests/<module>`` directory. Returns ``[]`` when neither exists.
    """
    declared = json.loads(registry_test_dirs_json) if registry_test_dirs_json else []
    existing = [d for d in declared if os.path.isdir(d)]
    if existing:
        return existing
    mirror = f"tests/{module}"
    return [mirror] if os.path.isdir(mirror) else []


def _collect_node_ids(python: str, test_dirs: Sequence[str]) -> list[str]:
    collected = subprocess.run(
        [python, "-m", "pytest", *test_dirs, "-m", MODULE_SELECTION_MARKER_EXPR, "--collect-only", "-q"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in collected.stdout.splitlines() if _NODE_ID_SEPARATOR in line]


_SHARD_SPEC: Final = re.compile(r"([0-9]+)/([0-9]+)")


def parse_shard(shard: str) -> tuple[int, int]:
    """Parse a 1-based ``i/n`` shard spec (``1 <= i <= n``); raise :class:`ValueError` otherwise.

    ``0/2`` would otherwise select the last bin through ``[-1]`` and ``3/2`` would raise an
    ``IndexError``; both are a mis-wired matrix row and must fail loudly instead.
    """
    match = _SHARD_SPEC.fullmatch(shard)
    if match:
        idx, total = int(match.group(1)), int(match.group(2))
        if 1 <= idx <= total:
            return idx, total
    raise ValueError(f"shard {shard!r} is not 'i/n' with 1 <= i <= n")


def _error(message: str) -> int:
    print(f"::error::{_LOG_PREFIX}: {message}")
    return EXIT_NO_TESTS


def _select_module(args: argparse.Namespace) -> int:
    try:
        idx, total = parse_shard(args.shard)
    except ValueError as exc:
        print(f"::error::{_LOG_PREFIX}: {exc}")
        return EXIT_USAGE
    test_dirs = resolve_module_test_dirs(args.module, args.test_dirs)
    if not test_dirs:
        return _error(f"no test directory found for module {args.module!r} (looked for tests/{args.module} or the registry's test_dirs)")

    node_ids = _collect_node_ids(args.python, test_dirs)
    if not node_ids:
        return _error(f"pytest collected zero tests for module {args.module!r} under {test_dirs!r}")

    selected = deal(node_ids, total)[idx - 1]
    Path(args.out).write_text("\n".join(selected), encoding="utf-8")
    print(f"{_LOG_PREFIX}: selected {len(selected)}/{len(node_ids)} tests for {args.module} shard {idx}/{total}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="command", required=True)
    module = sub.add_parser("module", help="select one module row's shard of tests")
    module.add_argument("--module", required=True)
    module.add_argument("--shard", required=True, help="i/n, 1-based")
    module.add_argument("--test-dirs", default="", help="registry test_dirs as a JSON list (may be empty)")
    module.add_argument("--python", default=sys.executable, help="interpreter for the collect-only run")
    module.add_argument("--out", default=DEFAULT_OUT_PATH)
    parts = sub.add_parser("battery-parts", help="print the battery partition (file count per part)")
    parts.add_argument("--path", action="append", required=True, help="a test directory or file to enumerate (repeatable)")
    parts.add_argument("--deselect", action="append", default=[], help="a whole-file deselect (repeatable)")
    parts.add_argument("--roster", required=True, help="file listing the fast roster, one repo-relative path per line")
    parts.add_argument("--shards", type=int, required=True)
    parts.add_argument("--root", default=".")
    return parser


def _print_battery_parts(args: argparse.Namespace) -> int:
    root = Path(args.root)
    base = enumerate_base_files(args.path, deselect=args.deselect, root=root)
    roster = [line.strip() for line in Path(args.roster).read_text(encoding="utf-8").splitlines() if line.strip()]
    result = battery_parts(base, roster, args.shards, root=root)
    for key, files in result.parts.items():
        print(f"{key}: {len(files)} files")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns the process exit status."""
    args = _build_parser().parse_args(argv)
    if args.command == "battery-parts":
        return _print_battery_parts(args)
    return _select_module(args)


if __name__ == "__main__":
    raise SystemExit(main())
