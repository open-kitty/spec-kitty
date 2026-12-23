"""AST writes-gate for ``status.events.jsonl`` (FR-011, R14).

Mission ``fsm-write-path-integrity-01M1TZV6`` WP03 (contract
``contracts/write-gates.md`` sections 2 and 3). ``status/store.py`` is the
only module that may write the mission event log. This gate scans every
``src/**/*.py`` for write-mode file operations whose path resolves
statically to a ``status.events.jsonl`` file and fails when one lives
anywhere else:

* ``open(p, "a" | "w" | ...)``, ``p.open("ab")``, ``p.write_text(...)``,
  ``p.write_bytes(...)``;
* ``os.open(p, O_WRONLY | O_APPEND | O_TRUNC | ...)``;
* ``os.replace(tmp, p)`` / ``os.rename(tmp, p)`` / ``shutil.move(tmp, p)``
  -- the atomic-rename landing step IS the durable write, so a destination
  that is the event log counts.

The two out-of-store writers that legitimately exist are named in
``ALLOWED_OUT_OF_STORE_WRITE_SITES`` by (module, enclosing function, kind,
path expression, open mode), without a count (#8399): a write of the same
path in a different mode, such as an unlocked append beside the exclusive
create, or in a different function of the same module, is reported.

Path resolution is static and best-effort. Resolved shapes: string
constants; f-strings; ``Path(...) / "status.events.jsonl"``; ``feature_dir /
EVENTS_FILENAME`` (the store constant under any import alias, or a module
constant holding the literal); names assigned in the same function or at
module level; ``self.<attr>`` assigned anywhere in the module; calls to
same-module functions whose every ``return`` resolves; and function
PARAMETERS, resolved through every same-module call site of that function
(all callers must agree). A write whose path the scanner still cannot
resolve is NOT a pass (contract section 2): every unresolved write whose
path expression is event-named (``events_path``, ``self._events_path``,
...) is pinned in ``EXPECTED_UNRESOLVED_EVENT_NAMED_WRITE_SITES``, and the
dynamic event-log writers that rule cannot name are pinned in
``KNOWN_DYNAMIC_EVENT_LOG_WRITE_SITES`` (each must still be live).

Positive census (section 2): the scanner must find the store's own writes;
a scan that matches zero writers anywhere is itself a failure.

The lock-composition census (R14) that enumerated every module taking the
Mission write lock was withdrawn (#8399): taking the lock is the safe door
every writer is told to use, and a new writer behind it is still a write this
gate (or the ``status/_unsafe`` door gate) reports.

Non-vacuity floor (section 3): synthetic sources for every write shape and
every path-resolution rule are fed to the SAME scanner and must each
report exactly one event-log write.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.architectural._write_site_scan import (
    STORE_MODULE,
    classify_call,
    WriteSite,
    module_name_for,
    scan_write_sites,
    scan_write_sites_from_source,
)
from tests.architectural.conftest import SourceFile

pytestmark = [pytest.mark.architectural, pytest.mark.fast]

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC = _REPO_ROOT / "src"


#: The out-of-store event-log writers, by (module, enclosing function, kind,
#: path expression, open mode). No count (#8399): each entry names a distinct
#: operation the store has no primitive for. The mode is part of the name, so an
#: append beside an exclusive create is a different site; so is the function, so
#: the same write in another function of the module (outside the lock region the
#: named function runs in) is reported. A second exclusive create of the same
#: path in the same function is not reported; it cannot clobber an existing log.
#: Each entry must still be live (``test_allowed_out_of_store_sites_are_live``).
ALLOWED_OUT_OF_STORE_WRITE_SITES: frozenset[tuple[str, str, str, str, str]] = frozenset(
    {
        # Sparse-checkout hydration (#5883): a lane checkout carries no status
        # files, so the bytes git already holds for the log are written into the
        # worktree for materialize() to read. Exclusive create: a concurrent
        # writer's log is never clobbered.
        ("specify_cli.lanes.auto_rebase", "_hydrate_status_events_from_index", "open", "events_path", "x"),
        # Legacy whole-log rebuild migration (writer census family 9, WP07):
        # read -> reconcile -> rewrite under ONE acquisition of the Mission
        # status lock, landed atomically (tmp + ``os.replace``), so a concurrent
        # locked append waits and lands after the rewrite. The function runs only
        # inside that lock (``test_mission_write_discipline`` rule 2 locked sink).
        ("specify_cli.migration.rebuild_state", "_rebuild_event_log_locked", "os.replace", "str(events_file)", "replace"),
    }
)

#: Unresolved write sites whose path expression is event-named. Pinned so a
#: new dynamic event-log write cannot slip in as "unresolved" (contract
#: section 2). Each is explained; a change here is a change to the write
#: surface and must be reviewed, not absorbed.
EXPECTED_UNRESOLVED_EVENT_NAMED_WRITE_SITES: frozenset[tuple[str, str, str]] = frozenset(
    {
        # Merge-time union projection: writes source-union-original bytes of
        # the log onto the trusted target checkout. The path comes from a
        # trust helper called with several filenames, so callers disagree.
        ("specify_cli.consolidation.bookkeeping_projection", "write_bytes", "trusted_target_events_path"),
        # The Mission write primitive's verified rollback (#5819): opens the log
        # ``r+b`` once, measures and truncates that same descriptor, never
        # extends it. The only truncating site in ``src/specify_cli`` (the Mission
        # write discipline gate pins that). The path is a ``RollbackPoint`` field.
        ("specify_cli.status.mission_write", "Path.open", "point.events_path"),
    }
)

#: Dynamic event-log writers the event-name rule cannot see (parameter
#: paths named ``path`` / ``target``). Each must still be found unresolved
#: on the tree; a resolved or vanished entry fails the live check.
KNOWN_DYNAMIC_EVENT_LOG_WRITE_SITES: frozenset[tuple[str, str, str]] = frozenset(
    {
        # Three-way event-log merge driver output (``output_path or ours``).
        ("specify_cli.status.event_log_merge", "Path.open", "target"),
        # #2804 gate-artifact restore after a squash merge (the log is one of
        # the preserved gate artifacts).
        ("specify_cli.consolidation.phase_advance", "write_bytes", "path"),
    }
)


@dataclass(frozen=True)
class TreeScan:
    events_writes: tuple[WriteSite, ...]
    unresolved_writes: tuple[WriteSite, ...]


def scan_src_tree(src_source_tree: Mapping[Path, SourceFile]) -> TreeScan:
    events_writes: list[WriteSite] = []
    unresolved: list[WriteSite] = []
    for path, entry in src_source_tree.items():
        module = module_name_for(path)
        tree = entry.tree
        assert isinstance(tree, ast.Module)
        sites = scan_write_sites(module, tree)
        events_writes.extend(site for site in sites if site.targets_events_log)
        unresolved.extend(site for site in sites if site.path_text is None)
    return TreeScan(tuple(events_writes), tuple(unresolved))


def _allowed_name(site: WriteSite) -> tuple[str, str, str, str, str]:
    return (site.module, site.function, site.kind, site.path_expr, site.mode)


def out_of_store_violations(events_writes: Iterable[WriteSite]) -> list[WriteSite]:
    """Every out-of-store event-log write that is not one of the named writers (mode included)."""
    return [site for site in events_writes if site.module != STORE_MODULE and _allowed_name(site) not in ALLOWED_OUT_OF_STORE_WRITE_SITES]


def stale_allowed_sites(events_writes: Iterable[WriteSite]) -> frozenset[tuple[str, str, str, str, str]]:
    """Named writers no longer found on the tree."""
    return ALLOWED_OUT_OF_STORE_WRITE_SITES - {_allowed_name(site) for site in events_writes}


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def tree_scan(src_source_tree: Mapping[Path, SourceFile]) -> TreeScan:
    return scan_src_tree(src_source_tree)


def test_no_out_of_store_writes(tree_scan: TreeScan) -> None:
    """Every resolved write of a status.events.jsonl path lives in store.py or is a named writer."""
    violations = out_of_store_violations(tree_scan.events_writes)
    assert not violations, (
        "status.events.jsonl is written outside specify_cli.status.store:\n"
        + "\n".join(f"  {site.module}:{site.lineno} in {site.function}: {site.kind}({site.path_expr}, {site.mode!r})" for site in violations)
        + "\n\nRoute the write through the status FSM (emit_status_transition / BookkeepingTransaction); "
        "raw appends go through store.py behind status/_unsafe.py (FR-010/FR-011)."
    )


def test_store_writes_are_found(tree_scan: TreeScan) -> None:
    """Positive census: the scanner sees the store's own writes, so the gate is not empty."""
    store_sites = [site for site in tree_scan.events_writes if site.module == STORE_MODULE]
    assert store_sites, "the scanner found no status.events.jsonl write in store.py -- the gate matches nothing"
    # The store's only write to the event log is the atomic rename in append_raw_rows_atomic
    # (``os.replace(tmp, path)``); the plain in-place append door was deleted (#6614).
    assert {(site.kind, site.mode) for site in store_sites} == {("os.replace", "replace")}, store_sites
    assert {site.module for site in tree_scan.events_writes if _allowed_name(site) not in ALLOWED_OUT_OF_STORE_WRITE_SITES} == {STORE_MODULE}


def test_allowed_out_of_store_sites_are_live(tree_scan: TreeScan) -> None:
    """A named writer that is no longer on the tree must be removed from the list."""
    stale = stale_allowed_sites(tree_scan.events_writes)
    assert not stale, f"ALLOWED_OUT_OF_STORE_WRITE_SITES names writers no longer found: {sorted(stale)}"


def test_unresolved_write_paths_are_pinned(tree_scan: TreeScan) -> None:
    """Unresolved is not a pass: event-named dynamic writes and the known dynamic writers are pinned.

    Contract section 2. A new unresolved write whose path expression is
    event-named is a change to the write surface and must be reviewed; a
    known dynamic writer that resolves (or disappears) must be re-classified.
    """
    unresolved = {site.key for site in tree_scan.unresolved_writes}
    event_named = {site.key for site in tree_scan.unresolved_writes if site.is_event_named}
    assert event_named == EXPECTED_UNRESOLVED_EVENT_NAMED_WRITE_SITES, (
        "event-named unresolved write sites changed.\n"
        f"  new: {sorted(event_named - EXPECTED_UNRESOLVED_EVENT_NAMED_WRITE_SITES)}\n"
        f"  gone: {sorted(EXPECTED_UNRESOLVED_EVENT_NAMED_WRITE_SITES - event_named)}"
    )
    missing = KNOWN_DYNAMIC_EVENT_LOG_WRITE_SITES - unresolved
    assert not missing, f"known dynamic event-log writers no longer found unresolved: {sorted(missing)}"


# ---------------------------------------------------------------------------
# Non-vacuity floor (contract section 3)
# ---------------------------------------------------------------------------

_SYNTHETIC_WRITERS: tuple[tuple[str, str, str], ...] = (
    (
        "open-append-local-name",
        'from pathlib import Path\ndef bad(root: Path) -> None:\n    p = root / "status.events.jsonl"\n    with open(p, "a") as fh:\n        fh.write("x")\n',
        "open",
    ),
    ("path-open-ab", 'def bad(root):\n    (root / "status.events.jsonl").open("ab").truncate(0)\n', "Path.open"),
    ("write-text", 'def bad(root):\n    Path(str(root / "status.events.jsonl")).write_text("")\n', "write_text"),
    ("write-bytes-fstring", 'def bad(root):\n    Path(f"{root}/status.events.jsonl").write_bytes(b"")\n', "write_bytes"),
    ("os-open-flags", 'import os\ndef bad(root):\n    os.open(root / "status.events.jsonl", os.O_WRONLY | os.O_APPEND)\n', "os.open"),
    ("os-replace-destination", 'import os\ndef bad(root, tmp):\n    os.replace(tmp, root / "status.events.jsonl")\n', "os.replace"),
    ("shutil-move-keyword", 'import shutil\ndef bad(root, tmp):\n    shutil.move(tmp, dst=str(root / "status.events.jsonl"))\n', "shutil.move"),
    (
        "events-filename-alias",
        'from specify_cli.status import EVENTS_FILENAME as _EV\ndef bad(d):\n    with (d / _EV).open("a") as fh:\n        fh.write("")\n',
        "Path.open",
    ),
    ("module-constant", 'LOG = "status.events.jsonl"\ndef bad(d):\n    open(d / LOG, "w")\n', "open"),
    (
        "self-attribute",
        'class T:\n    def __init__(self, d):\n        self._p = d / "status.events.jsonl"\n    def roll(self):\n        self._p.open("ab").truncate(0)\n',
        "Path.open",
    ),
    (
        "same-module-function-return",
        'EV = "status.events.jsonl"\ndef _p(d):\n    return d / EV\ndef bad(d):\n    with _p(d).open("a") as fh:\n        fh.write("")\n',
        "Path.open",
    ),
    (
        "parameter-via-call-site",
        'def _w(p, row):\n    with p.open("a") as fh:\n        fh.write(row)\ndef bad(d):\n    _w(d / "status.events.jsonl", "x")\n',
        "Path.open",
    ),
    (
        "keyword-only-parameter-via-call-site",
        'def _w(*, events_path):\n    events_path.open("ab").truncate(0)\ndef bad(d):\n    _w(events_path=d / "status.events.jsonl")\n',
        "Path.open",
    ),
    (
        "constructor-parameter-via-self",
        "class T:\n    def __init__(self, events_path):\n        self._e = events_path\n"
        '    def roll(self):\n        self._e.open("ab").truncate(0)\n'
        'def mk(d):\n    return T(d / "status.events.jsonl")\n',
        "Path.open",
    ),
    ("unknown-mode-is-fail-closed", 'def bad(d, mode):\n    open(d / "status.events.jsonl", mode)\n', "open"),
)


@pytest.mark.parametrize(("case", "source", "kind"), _SYNTHETIC_WRITERS, ids=[case for case, _, _ in _SYNTHETIC_WRITERS])
def test_writes_gate_is_not_vacuous(case: str, source: str, kind: str, tree_scan: TreeScan) -> None:
    """Every write shape and resolution rule reports exactly one event-log write in a rogue module."""
    sites = scan_write_sites_from_source("specify_cli.synthetic.rogue_writer", source)
    hits = [site for site in sites if site.targets_events_log]
    assert len(hits) == 1, f"{case}: expected one event-log write, scanner reported {sites}"
    assert hits[0].kind == kind
    assert out_of_store_violations(hits) == hits
    assert tree_scan.events_writes, "real-tree scan matched zero writers"


#: One named writer per kind, as source: ``fn`` and ``mode`` let the floor plant
#: the SAME path in the SAME module under another function or another open
#: mode, which the name must catch.
_NAMED_SHAPES: tuple[tuple[str, str, str, tuple[str, str, str, str, str]], ...] = (
    (
        "open-exclusive-checkout-materialization",
        'def {fn}(d):\n    events_path = d / "status.events.jsonl"\n    with open(events_path, "{mode}", encoding="utf-8") as handle:\n        handle.write("")\n',
        "a",
        ("specify_cli.lanes.auto_rebase", "_hydrate_status_events_from_index", "open", "events_path", "x"),
    ),
    (
        "os-replace-rewrite",
        'import os\ndef {fn}(d, tmp):\n    events_file = d / "status.events.jsonl"\n    os.{mode}(str(tmp), str(events_file))\n',
        "rename",
        ("specify_cli.migration.rebuild_state", "_rebuild_event_log_locked", "os.replace", "str(events_file)", "replace"),
    ),
)


@pytest.mark.parametrize(("case", "template", "other", "name"), _NAMED_SHAPES, ids=[case for case, _, _, _ in _NAMED_SHAPES])
def test_writes_gate_names_writers_by_function_and_mode(case: str, template: str, other: str, name: tuple[str, str, str, str, str]) -> None:
    """The named writer passes; the same path written another way, or in another function, of the same module is reported."""
    module, function, _kind, _expr, mode = name

    def event_writes(source: str) -> list[WriteSite]:
        return [site for site in scan_write_sites_from_source(module, source) if site.targets_events_log]

    allowed = event_writes(template.format(fn=function, mode=mode))
    assert [_allowed_name(site) for site in allowed] == [name], f"{case}: template does not produce the named writer"
    assert out_of_store_violations(allowed) == []
    for planted_source, what in ((template.format(fn=function, mode=other), "another mode"), (template.format(fn="elsewhere", mode=mode), "another function")):
        planted = event_writes(planted_source)
        assert planted and out_of_store_violations(planted) == planted, f"{case}: a write in {what} slipped through on the name"
    assert stale_allowed_sites([]) == ALLOWED_OUT_OF_STORE_WRITE_SITES, "an empty scan must report every named writer stale"


def test_writes_gate_ignores_reads_and_other_files() -> None:
    """Reads of the event log and writes of other files are not reported."""
    benign = (
        'def ok(d):\n    with open(d / "status.events.jsonl", "r") as fh:\n        fh.read()\n'
        '    (d / "status.events.jsonl").read_text()\n'
        '    with open(d / "other.jsonl", "a") as fh:\n        fh.write("")\n'
        '    (d / "status.events.jsonl.tmp").open("w").write("")\n'
    )
    sites = scan_write_sites_from_source("specify_cli.synthetic.reader", benign)
    assert [site for site in sites if site.targets_events_log] == []
    assert [site.path_text for site in sites] == ["other.jsonl", "status.events.jsonl.tmp"]


def test_writes_gate_reports_unresolved_paths_instead_of_passing() -> None:
    """A parameter with no or disagreeing call sites is reported unresolved, never as clean."""
    orphan = scan_write_sites_from_source("specify_cli.synthetic.dynamic", 'def w(events_path):\n    with open(events_path, "a") as fh:\n        fh.write("")\n')
    assert len(orphan) == 1 and orphan[0].path_text is None and orphan[0].is_event_named
    disagreeing = 'def w(p):\n    p.write_text("")\ndef a(d):\n    w(d / "status.events.jsonl")\ndef b(d):\n    w(d / "status.json")\n'
    sites = scan_write_sites_from_source("specify_cli.synthetic.dynamic", disagreeing)
    assert len(sites) == 1 and sites[0].path_text is None and not sites[0].targets_events_log


# ---------------------------------------------------------------------------
# Invocation index single writer (#6614)
# ---------------------------------------------------------------------------

#: The only function in ``src/`` that may append to ``kitty-ops/ops-index.jsonl``.
EXPECTED_INDEX_WRITERS: frozenset[tuple[str, str]] = frozenset({("specify_cli.invocation.writer", "InvocationWriter._append_to_index")})

_INDEX_LITERALS: frozenset[str] = frozenset({"ops-index.jsonl", "kitty-ops/ops-index.jsonl"})
_INDEX_CONSTANT_NAMES: frozenset[str] = frozenset({"INDEX_PATH"})


def _docstring_nodes(tree: ast.Module) -> set[int]:
    """``id()`` of every docstring ``Constant`` node, so prose mentions are never matched."""
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def _module_index_constants(tree: ast.Module) -> frozenset[str]:
    """Module-level names bound to an exact index path literal, plus ``INDEX_PATH`` under any import alias."""
    names = set(_INDEX_CONSTANT_NAMES)
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and node.value.value in _INDEX_LITERALS:
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.ImportFrom):
            names.update(alias.asname for alias in node.names if alias.name in _INDEX_CONSTANT_NAMES and alias.asname)
    return frozenset(names)


def _top_level_functions(tree: ast.Module) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """``(qualified name, node)`` for each top-level function and each method of a top-level class."""
    found: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found.append((node.name, node))
        elif isinstance(node, ast.ClassDef):
            found.extend((f"{node.name}.{item.name}", item) for item in node.body if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef))
    return found


def _refers_to_index(fn: ast.AST, constants: frozenset[str], docstrings: set[int]) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in _INDEX_LITERALS and id(node) not in docstrings:
            return True
        if isinstance(node, ast.Name) and node.id in constants:
            return True
        if isinstance(node, ast.Attribute) and node.attr in constants:
            return True
    return False


def _called_names(fn: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                names.add(func.id)
            elif isinstance(func, ast.Attribute):
                names.add(func.attr)
    return names


#: The interim locked append door (#6606, ``kernel.event_log_append``): a call to
#: it is a write, though it holds no raw write-mode file operation of its own.
_LOCKED_APPEND_DOORS: frozenset[str] = frozenset({"append_event_log_lines"})


def _is_write_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    return name in _LOCKED_APPEND_DOORS or classify_call(node) is not None


def _writing_function_names(functions: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]) -> set[str]:
    """Short names of module functions that write (a write-mode file operation or the locked door), directly or via a same-module callee."""
    direct = {qual.rsplit(".", 1)[-1] for qual, fn in functions if any(_is_write_call(n) for n in ast.walk(fn))}
    writing = set(direct)
    grew = True
    while grew:
        grew = False
        for qual, fn in functions:
            short = qual.rsplit(".", 1)[-1]
            if short not in writing and _called_names(fn) & writing:
                writing.add(short)
                grew = True
    return writing


def scan_index_writers(module: str, tree: ast.Module) -> set[tuple[str, str]]:
    """Functions that refer to the invocation index (code constant, not prose) and perform a file write."""
    functions = _top_level_functions(tree)
    constants = _module_index_constants(tree)
    docstrings = _docstring_nodes(tree)
    writing = _writing_function_names(functions)
    return {(module, qual) for qual, fn in functions if qual.rsplit(".", 1)[-1] in writing and _refers_to_index(fn, constants, docstrings)}


def scan_index_writers_from_source(module: str, source: str) -> set[tuple[str, str]]:
    return scan_index_writers(module, ast.parse(source))


def test_invocation_index_has_a_single_writer(src_source_tree: Mapping[Path, SourceFile]) -> None:
    """Only ``InvocationWriter._append_to_index`` appends to ``kitty-ops/ops-index.jsonl``.

    A function census rather than a path census: the plain path resolver cannot
    follow ``INDEX_PATH`` across modules, and the writer's shared
    ``_append_line_no_follow`` staticmethod is called with different paths. A
    function is reported when it names the index in code (never in a docstring)
    and contains, or calls a same-module function that contains, a write-mode
    file operation.

    Known limits (recorded at review, not worth a cross-module call graph): a
    write delegated to a helper in another module, a method of a nested class,
    and module-level code are not followed.
    """
    found: set[tuple[str, str]] = set()
    for path, entry in src_source_tree.items():
        assert isinstance(entry.tree, ast.Module)
        found |= scan_index_writers(module_name_for(path), entry.tree)
    assert found == EXPECTED_INDEX_WRITERS, (
        f"kitty-ops/ops-index.jsonl is written outside specify_cli.invocation.writer: {sorted(found - EXPECTED_INDEX_WRITERS)}; "
        f"missing expected writer: {sorted(EXPECTED_INDEX_WRITERS - found)}"
    )


_INDEX_WRITER_SOURCE = (
    "INDEX_PATH = 'kitty-ops/ops-index.jsonl'\n"
    "def append_to_index(repo_root, record):\n"
    "    index_path = repo_root / INDEX_PATH\n"
    "    with index_path.open('a', encoding='utf-8') as f:\n"
    "        f.write('x')\n"
)


def test_index_census_is_not_vacuous() -> None:
    """Planted writers are reported; read-only and prose-only mentions are not."""
    planted = scan_index_writers_from_source("specify_cli.cli.commands.invocations_cmd", _INDEX_WRITER_SOURCE)
    assert planted == {("specify_cli.cli.commands.invocations_cmd", "append_to_index")}
    literal = scan_index_writers_from_source("specify_cli.rogue", "def w(d):\n    open(d / 'ops-index.jsonl', 'a').write('x')\n")
    assert literal == {("specify_cli.rogue", "w")}
    locked = scan_index_writers_from_source("specify_cli.rogue", "def w(d):\n    append_event_log_lines(d / 'ops-index.jsonl', ['x'])\n")
    assert locked == {("specify_cli.rogue", "w")}
    delegated = scan_index_writers_from_source(
        "specify_cli.rogue",
        "INDEX = 'kitty-ops/ops-index.jsonl'\ndef _w(p):\n    p.write_text('x')\ndef w(d):\n    _w(d / INDEX)\n",
    )
    assert ("specify_cli.rogue", "w") in delegated
    aliased = scan_index_writers_from_source(
        "specify_cli.rogue",
        "from specify_cli.invocation.writer import INDEX_PATH as _IDX\ndef w(root):\n    (root / _IDX).open('a').write('x')\n",
    )
    assert aliased == {("specify_cli.rogue", "w")}
    read_only = (
        "from specify_cli.invocation.writer import INDEX_PATH\n"
        "def _iter_records(repo_root, events_dir):\n"
        "    if repo_root is not None:\n"
        "        index_path = repo_root / INDEX_PATH\n"
        "    else:\n"
        "        index_path = events_dir / 'ops-index.jsonl'\n"
        "    return index_path.read_text()\n"
    )
    assert scan_index_writers_from_source("specify_cli.reader", read_only) == set()
    prose = 'def started(p):\n    """Appends to kitty-ops/ops-index.jsonl afterwards."""\n    with p.open("x") as f:\n        f.write("")\n'
    assert scan_index_writers_from_source("specify_cli.prose", prose) == set()


def test_index_census_floor_finds_the_live_writer(src_source_tree: Mapping[Path, SourceFile]) -> None:
    """The live scan sees the writer's own function, so the census is not matching nothing."""
    writer = next(path for path in src_source_tree if module_name_for(path) == "specify_cli.invocation.writer")
    entry = src_source_tree[writer]
    assert isinstance(entry.tree, ast.Module)
    assert ("specify_cli.invocation.writer", "InvocationWriter._append_to_index") in scan_index_writers("specify_cli.invocation.writer", entry.tree)
