"""Call-ban gate (FR-012(b) / SC-001 / C-008): repo-wide banned wall-clock CALLS.

Uses the whole-module entry point
``tests._support.wall_clock_assertions.find_wall_clock_call_violations``
(paired with ``anchored_module_name``). It flags every banned call anywhere
in a module. The older assert-scoped scan that ran at collection time was
retired once this ban had no exemptions left: a raw clock read inside an
``assert`` is a banned call like any other. This is the (b) leg of FR-012's
dual gate; ``test_clock_import_ban.py`` is the (a) leg.

THE CRITICAL FIX this gate depends on (per-source-root anchored module-name
resolution) lives in ``wall_clock_assertions.anchored_module_name`` -- see
its docstring. ``test_re_export_bypass_plant_fires_via_the_door`` below is
the committed, always-run proof that the fix is wired: it constructs the
exact ``from kernel.clock import datetime; datetime.now()`` bypass shape and
asserts it IS caught. Manually disabling the ``src/``-first anchor (see that
function's implementation) was verified during this WP's landing to make
this one test go red without touching any other test -- see the WP01b
report for the transcript.

HONEST LIMITS: see ``wall_clock_assertions.py``'s "Whole-module call-ban
entry point" section docstring -- cross-statement receiver binding is
resolved only within a function's (or the module's) own local alias map; a
``getattr(kernel.clock, "datetime").now()`` receiver is a disclosed,
accepted residual (it also carries no ``datetime`` import for the
import-ban to catch either).
"""

from __future__ import annotations

import ast
import contextlib
import functools
import inspect
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

import pytest

from tests._support.wall_clock_assertions import (
    WallClockCallViolation,
    anchored_module_name,
    door_module_name,
    find_wall_clock_call_violations,
)
from tests.architectural import _clock_gate_scan as scan

pytestmark = [pytest.mark.architectural]

CallSite = tuple[str, WallClockCallViolation]


def _violations_for_file(path: Path) -> list[WallClockCallViolation]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    module_name = anchored_module_name(path) or ""
    return find_wall_clock_call_violations(tree, module_name)


def collect_call_ban_violations(paths: Iterable[Path]) -> list[CallSite]:
    """``(repo-relative path, violation)`` for every banned call across ``paths``."""
    violations: list[CallSite] = []
    for path in paths:
        relpath = scan.relpath(path)
        violations.extend((relpath, violation) for violation in _violations_for_file(path))
    return sorted(violations, key=lambda item: (item[0], item[1].line))


@functools.cache
def _tree_call_sites(root: Path, files: tuple[Path, ...]) -> tuple[CallSite, ...]:
    """The whole-tree call-ban scan, computed ONCE per file for both real-tree tests (FR-006).

    Keyed on ``(resolved scan root, files)``. The value is an immutable tuple of
    ``(relpath, WallClockCallViolation)`` FINDINGS: each file's AST is parsed
    and dropped inside ``_violations_for_file`` and is never cached (caching
    trees cost ~+1.1 GB RSS). The cache lifetime is the file --
    ``_clear_tree_call_sites`` empties it at module teardown. Relpaths are
    computed against ``scan.REPO_ROOT``, so a key naming any other root is
    refused rather than answered with another tree's relpaths. Planted-offender
    and self-mutation tests keep calling the uncached ``collect_call_ban_violations``.
    """
    if root != scan.REPO_ROOT.resolve():
        raise ValueError(f"_tree_call_sites keyed on {root} but scan.REPO_ROOT is {scan.REPO_ROOT}")
    return tuple(collect_call_ban_violations(files))


@pytest.fixture(autouse=True, scope="module")
def _clear_tree_call_sites() -> Iterator[None]:
    """Bound the scan cache to this file: nothing outlives it on the worker (FR-006)."""
    yield
    _tree_call_sites.cache_clear()


def _real_tree_call_sites() -> list[CallSite]:
    """The real tree's call sites, via the per-file cache (the two real consumers' single entry point)."""
    return list(_tree_call_sites(scan.REPO_ROOT.resolve(), tuple(scan.iter_python_files())))


def test_scanned_file_floor_is_met() -> None:
    """NOTE-3: a detector silently scanning zero files must go red, not green."""
    scanned = scan.iter_python_files()

    assert len(scanned) > scan.MIN_SCANNED_FILES, (
        f"only {len(scanned)} files scanned under {[str(r) for r in scan.SCAN_ROOTS]} -- the call-ban gate would otherwise pass vacuously."
    )


def test_no_banned_wall_clock_call_outside_the_door() -> None:
    """FR-012(b)/SC-001: no ``.now``/``.utcnow``/``.today``/``time.time()`` call outside kernel.clock.

    There is no exemption list: every tracked site was remediated, and the empty
    per-owner exemption machinery was retired (#8399). Non-vacuity:
    ``test_a_real_violation_still_fails_the_consumer_alone`` plants a real call
    and sees this test fail.
    """
    violations = _real_tree_call_sites()

    assert violations == [], (
        "Raw wall-clock reads (`.now`/`.utcnow`/`.today`/`time.time()`) are "
        "banned outside src/kernel/clock.py (the single door, FR-012(b)). Use "
        "the matching kernel.clock producer instead.\nViolations:\n"
        + "\n".join(f"  {relpath}:{violation.line}: {violation.call} -- use {violation.suggestion}" for relpath, violation in violations)
    )


def test_door_file_itself_is_exempt() -> None:
    """The one sanctioned holder (`now_utc_iso`'s own `datetime.now(UTC)`) never fires."""
    violations = _violations_for_file(scan.DOOR_FILE)

    assert violations == []


def test_door_is_self_exempt_by_its_own_anchored_module_name() -> None:
    """The engine's self-exemption is keyed on the REAL anchored name, not a guess."""
    tree = ast.parse(scan.DOOR_FILE.read_text(encoding="utf-8"), filename=str(scan.DOOR_FILE))

    assert find_wall_clock_call_violations(tree, door_module_name()) == []


def test_planted_double_attr_call_fires(tmp_path: Path) -> None:
    """C-009 non-vacuity: a planted ``datetime.datetime.now()`` in an unexempted file IS caught."""
    module = tmp_path / "offender.py"
    module.write_text("import datetime\n\ndatetime.datetime.now()\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["datetime.datetime.now()"]


def test_re_export_bypass_plant_fires_via_the_door(tmp_path: Path) -> None:
    """SC-001's re-export-bypass proof: ``from kernel.clock import datetime; datetime.now()`` fires.

    This is the committed proof that the plan's "CRITICAL FIX (verified
    real)" -- anchoring the door's own module name at ``src/`` so it resolves
    as ``kernel.clock``, never ``src.kernel.clock`` -- is wired. Without that
    fix this assertion is empty (the import silently falls through as an
    unrecognized module and the bare ``datetime`` name gets shadowed instead
    of aliased); this was verified manually during this WP's landing by
    temporarily removing the ``src/``-first anchor and watching this test go
    red, then restoring it.
    """
    module = tmp_path / "offender.py"
    module.write_text("from kernel.clock import datetime\n\ndatetime.now()\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["datetime.now()"]


def test_re_export_bypass_via_module_alias_fires(tmp_path: Path) -> None:
    """The double-attribute re-export form: ``import kernel.clock as kc; kc.datetime.now()``."""
    module = tmp_path / "offender.py"
    module.write_text("import kernel.clock as kc\n\nkc.datetime.now()\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["kc.datetime.now()"]


def test_variable_split_form_fires(tmp_path: Path) -> None:
    """The variable-split form (no fluent ``.now()`` chain at the call site) still fires."""
    module = tmp_path / "offender.py"
    module.write_text("import datetime\n\nd = datetime\nd.now()\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["d.now()"]


def test_positional_now_call_fires(tmp_path: Path) -> None:
    """Plant-matrix (plan Sec 1.3): the plain positional form ``datetime.now(UTC)`` fires.

    C-009: non-vacuous by construction -- deleting ``("datetime", "now")``
    from ``_BANNED_CALLS`` (or the ``_normalize_alias``/``visit_Call`` check
    that consults it) reds this assertion.
    """
    module = tmp_path / "offender.py"
    module.write_text("from datetime import datetime, UTC\n\ndatetime.now(UTC)\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["datetime.now()"]


def test_module_alias_now_call_fires(tmp_path: Path) -> None:
    """Plant-matrix: the module-alias form ``import datetime as dt; dt.now()`` fires.

    C-009: non-vacuous -- removing the ``import datetime as X`` alias-binding
    branch in ``_WholeModuleClockVisitor.visit_Import`` (the
    ``parts[0] in {"datetime", "time"}`` case) reds this assertion, since
    ``dt`` would then resolve to nothing and ``dt.now()`` would not match
    ``_BANNED_CALLS``.
    """
    module = tmp_path / "offender.py"
    module.write_text("import datetime as dt\n\ndt.now()\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["dt.now()"]


def test_tz_keyword_form_fires(tmp_path: Path) -> None:
    """``datetime.now(tz=UTC)`` (keyword form) fires exactly like the positional form."""
    module = tmp_path / "offender.py"
    module.write_text("from datetime import datetime, UTC\n\ndatetime.now(tz=UTC)\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == ["datetime.now()"]


def test_utcnow_date_today_and_epoch_time_fire(tmp_path: Path) -> None:
    """The remaining banned spellings: ``utcnow()``, ``date.today()``, ``time.time()``."""
    module = tmp_path / "offender.py"
    module.write_text(
        "import datetime\nimport time\n\ndatetime.datetime.utcnow()\ndatetime.date.today()\ntime.time()\n",
        encoding="utf-8",
    )

    violations = _violations_for_file(module)

    assert [v.call for v in violations] == [
        "datetime.datetime.utcnow()",
        "datetime.date.today()",
        "time.time()",
    ]


def test_allowed_producer_call_does_not_fire(tmp_path: Path) -> None:
    """Negative (C-009 over-fire boundary): the door's own producer is not a banned call."""
    module = tmp_path / "offender.py"
    module.write_text("from kernel.clock import now_utc_iso\n\nnow_utc_iso()\n", encoding="utf-8")

    assert _violations_for_file(module) == []


def test_allowed_timedelta_and_annotation_do_not_fire(tmp_path: Path) -> None:
    """Negative: ``timedelta(...)`` and a ``datetime`` type annotation are never banned calls."""
    module = tmp_path / "offender.py"
    module.write_text(
        "from kernel.clock import datetime, timedelta\n\ndef schedule(when: datetime) -> timedelta:\n    return timedelta(seconds=1)\n",
        encoding="utf-8",
    )

    assert _violations_for_file(module) == []


def test_allowed_parse_iso_does_not_fire(tmp_path: Path) -> None:
    """Negative: a hypothetical parse helper name is not confused with a banned call."""
    module = tmp_path / "offender.py"
    module.write_text(
        "from kernel.clock import datetime\n\ndatetime.fromisoformat('2024-01-01T00:00:00+00:00')\n",
        encoding="utf-8",
    )

    assert _violations_for_file(module) == []


def test_allowed_from_epoch_producer_does_not_fire(tmp_path: Path) -> None:
    """Negative (C-009 over-fire boundary): the door's ``from_epoch`` parse helper is not a banned call.

    Non-vacuous: this would go red under a mutation that widened
    ``_BANNED_CALLS``/``_ALIASABLE_CLOCK_PATHS`` to also flag arbitrary
    door-imported names, or that treated any door re-export as banned
    outright rather than only the clock-callable ones.
    """
    module = tmp_path / "offender.py"
    module.write_text("from kernel.clock import from_epoch\n\nfrom_epoch(0.0)\n", encoding="utf-8")

    assert _violations_for_file(module) == []


def test_duration_clock_calls_do_not_fire(tmp_path: Path) -> None:
    """NFR-006 (the over-fire boundary): ``import time; time.monotonic()``/``perf_counter()`` never ban."""
    module = tmp_path / "offender.py"
    module.write_text("import time\n\ntime.monotonic()\ntime.perf_counter()\n", encoding="utf-8")

    assert _violations_for_file(module) == []


def test_message_mapping_suggests_correct_producer(tmp_path: Path) -> None:
    """SC-001: the violation's ``suggestion`` names the correct producer for >=4 representative spellings.

    Non-vacuity (C-009): flipping ``_isoformat_producer_suggestion``'s /
    ``_strftime_producer_suggestion``'s branch logic (or the
    ``_NOW_FAMILY_CALLS``/``_DATE_TODAY_CALLS``/``_EPOCH_CALL`` membership
    checks in ``wall_clock_assertions._suggested_producer``) to always return
    the generic fallback reds this test -- verified during review by
    temporarily short-circuiting ``_suggested_producer`` to always return
    ``_UNKNOWN_CALL_SUGGESTION`` and observing every assertion below fail.
    """
    module = tmp_path / "offender.py"
    module.write_text(
        "import datetime\nimport time\n\n"
        "datetime.now(datetime.UTC).isoformat()\n"
        "datetime.now(datetime.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')\n"
        "datetime.now(datetime.UTC).strftime('%Y%m%dT%H%M%SZ')\n"
        "time.time()\n"
        "datetime.date.today()\n",
        encoding="utf-8",
    )

    violations = _violations_for_file(module)
    suggestion_by_line = {v.line: v.suggestion for v in violations}

    assert suggestion_by_line[4] == "kernel.clock.now_utc_iso()"
    assert suggestion_by_line[5] == "kernel.clock.now_utc_stamp()"
    assert suggestion_by_line[6] == "kernel.clock.now_utc_compact_stamp()"
    assert suggestion_by_line[7] == "kernel.clock.now_utc().timestamp()"
    assert suggestion_by_line[8] == "kernel.clock.now_utc().date() (or an adjudicated naive-local fix per FR-011)"


def test_message_mapping_falls_back_to_generic_now_suggestion(tmp_path: Path) -> None:
    """SC-001 negative: a bare, unchained ``.now()`` gets the generic (not over-specific) producer suggestion.

    C-009: non-vacuous -- if ``_chained_attribute_call`` were mutated to
    always report a (spurious) chain, this would incorrectly assert a
    specific stamp/iso producer instead of the generic fallback, and fail.
    """
    module = tmp_path / "offender.py"
    module.write_text("import datetime\n\ndatetime.now(datetime.UTC)\n", encoding="utf-8")

    violations = _violations_for_file(module)

    assert [v.suggestion for v in violations] == [
        "kernel.clock.now_utc() (or now_utc_iso()/now_utc_stamp()/now_utc_compact_stamp()/now_utc_seconds() for a specific serialization contract)"
    ]


# ---------------------------------------------------------------------------
# FR-006 (ci-runtime-stabilisation, WP13): the whole-tree scan runs ONCE per
# file. These tests pin that the memo is keyed honestly on the scan root, holds
# an immutable value, and is really used by the two real-tree consumers.
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _isolated_tree_call_sites() -> Iterator[None]:
    """Hand a test an EMPTY memo and leave it EMPTY, however the test ends.

    Every test that seeds or exercises ``_tree_call_sites`` runs inside this, so
    a real consumer that runs after it in the same process (explicit node ids,
    ``--lf``/``--ff``, reordering) can never be served that test's findings.
    """
    _tree_call_sites.cache_clear()
    try:
        yield
    finally:
        _tree_call_sites.cache_clear()


@pytest.fixture
def isolated_tree_call_sites() -> Iterator[None]:
    with _isolated_tree_call_sites():
        yield


def _plant_offender(root: Path, name: str) -> Path:
    module = root / name
    module.write_text("import datetime\n\ndatetime.now(datetime.UTC)\n", encoding="utf-8")
    return module


def _counting_violations_for_file(monkeypatch: pytest.MonkeyPatch, result: list[WallClockCallViolation] | None = None) -> Counter[Path]:
    """Wrap the uncached per-file primitive with a per-path call counter.

    With ``result`` set the wrapper returns it instead of parsing (no AST work).
    """
    real = _violations_for_file
    calls: Counter[Path] = Counter()

    def _counting(path: Path) -> list[WallClockCallViolation]:
        calls[path] += 1
        return real(path) if result is None else list(result)

    monkeypatch.setattr(sys.modules[__name__], "_violations_for_file", _counting)
    return calls


@pytest.mark.usefixtures("isolated_tree_call_sites")
def test_tree_call_sites_scans_once_per_root_and_rescans_a_new_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Same root: each file is parsed once. A different root: a fresh scan, never A's findings."""
    root_a, root_b = tmp_path / "a", tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()
    files_a = (_plant_offender(root_a, "offender_a.py"),)
    files_b = (_plant_offender(root_b, "offender_b.py"),)
    calls = _counting_violations_for_file(monkeypatch)

    monkeypatch.setattr(scan, "REPO_ROOT", root_a.resolve())
    first = _tree_call_sites(root_a.resolve(), files_a)
    again = _tree_call_sites(root_a.resolve(), files_a)

    assert first == again
    assert [relpath for relpath, _ in first] == ["offender_a.py"]
    assert calls == Counter({files_a[0]: 1}), f"the second request must be served from the memo, got {calls}"

    monkeypatch.setattr(scan, "REPO_ROOT", root_b.resolve())
    fresh = _tree_call_sites(root_b.resolve(), files_b)

    assert [relpath for relpath, _ in fresh] == ["offender_b.py"], "a new root must be scanned fresh, never answered with A's findings"
    assert calls[files_b[0]] == 1


@pytest.mark.usefixtures("isolated_tree_call_sites")
def test_tree_call_sites_returns_an_immutable_value(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = (_plant_offender(tmp_path, "offender.py"),)
    monkeypatch.setattr(scan, "REPO_ROOT", tmp_path.resolve())

    result = _tree_call_sites(tmp_path.resolve(), files)

    assert isinstance(result, tuple)
    assert len(result) == 1


@pytest.mark.usefixtures("isolated_tree_call_sites")
def test_tree_call_sites_refuses_a_root_that_is_not_the_scan_root(tmp_path: Path) -> None:
    """The cached relpaths are relative to ``scan.REPO_ROOT``, so a key naming another root is dishonest."""
    assert tmp_path.resolve() != scan.REPO_ROOT.resolve(), "sanity: tmp_path is not the real scan root"

    with pytest.raises(ValueError, match="scan.REPO_ROOT"):
        _tree_call_sites(tmp_path.resolve(), ())


@pytest.mark.usefixtures("isolated_tree_call_sites")
def test_real_scan_pair_scans_each_file_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production path: the two REAL consumers share one scan -- every file is parsed exactly once across the pair."""
    calls = _counting_violations_for_file(monkeypatch, result=[])

    test_no_banned_wall_clock_call_outside_the_door()
    test_no_banned_wall_clock_call_outside_the_door()

    assert set(calls) == set(scan.iter_python_files())
    assert {path: count for path, count in calls.items() if count != 1} == {}, "a consumer still calling the primitive directly scans a file twice (FR-006)"


def test_the_isolation_leaves_an_empty_memo_after_a_test_seeds_the_real_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin: a test that warms the memo UNDER THE REAL KEY leaves nothing behind -- also when it raises."""
    _counting_violations_for_file(monkeypatch, result=[])
    real_key = (scan.REPO_ROOT.resolve(), tuple(scan.iter_python_files()))
    with _isolated_tree_call_sites():
        _tree_call_sites(*real_key)
        assert _tree_call_sites.cache_info().currsize == 1, "sanity: the synthetic findings are in the memo"
    assert _tree_call_sites.cache_info().currsize == 0

    def _seed_then_fail() -> None:
        with _isolated_tree_call_sites():
            _tree_call_sites(*real_key)
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        _seed_then_fail()
    assert _tree_call_sites.cache_info().currsize == 0, "an erroring test must not leave its findings behind either"


# ---------------------------------------------------------------------------
# Order independence of the per-file memo (FR-006 must not weaken the gate).
# A test that warms ``_tree_call_sites`` under the REAL key with synthetic
# findings must leave it empty, or a real consumer that runs after it in the
# same process (explicit node ids, ``--lf``/``--ff``, reordering) is served the
# fake world and goes green on a real violation.
# ---------------------------------------------------------------------------

_PLANTED_TREE_PLUGIN = """
from pathlib import Path

from tests.architectural import _clock_gate_scan as scan

_root = Path({root!r}).resolve()
(_root / "src").mkdir(parents=True, exist_ok=True)
(_root / "src" / "planted_offender.py").write_text("import datetime\\n\\nTICK = datetime.datetime.now()\\n", encoding="utf-8")
scan.REPO_ROOT = _root
scan.SCAN_ROOTS = (_root / "src",)
"""


def _run_pytest_with_planted_offender(tmp_path: Path, *node_ids: str) -> subprocess.CompletedProcess[str]:
    """Run ``node_ids`` in ONE fresh pytest process whose scan tree holds a real wall-clock call."""
    plugin_dir = tmp_path / "plugin"
    plugin_dir.mkdir()
    (plugin_dir / "planted_tree_plugin.py").write_text(_PLANTED_TREE_PLUGIN.format(root=str(tmp_path / "tree")), encoding="utf-8")
    repo_root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(plugin_dir), str(repo_root)])}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "planted_tree_plugin", "-p", "no:cacheprovider", "-o", "addopts=", "-q", "-rf", *node_ids],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


_CONSUMER_NODE = f"{Path(__file__).as_posix()}::test_no_banned_wall_clock_call_outside_the_door"
_SEED_NODE = f"{Path(__file__).as_posix()}::test_real_scan_pair_scans_each_file_once"


def test_a_real_violation_still_fails_the_consumer_alone(tmp_path: Path) -> None:
    """Control: with the planted offender the real consumer is red on its own (the harness is not vacuous)."""
    result = _run_pytest_with_planted_offender(tmp_path, _CONSUMER_NODE)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "planted_offender.py" in result.stdout, result.stdout


def test_a_memo_seeding_test_cannot_green_wash_a_following_real_consumer(tmp_path: Path) -> None:
    """FR-006 regression: seed-test THEN real consumer, one process -- the consumer must still go red."""
    result = _run_pytest_with_planted_offender(tmp_path, _SEED_NODE, _CONSUMER_NODE)

    assert result.returncode == 1, f"the consumer was served the seed test's fake findings and passed on a real violation:\n{result.stdout}{result.stderr}"
    assert re.search(r"^FAILED \S+::test_no_banned_wall_clock_call_outside_the_door", result.stdout, re.MULTILINE), result.stdout


def test_tree_call_sites_cache_is_released_by_the_module_finalizer(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-006: the module-scoped finalizer empties the whole-tree scan cache at file end.

    The finalizer's generator is driven directly (set-up half, then teardown
    half) against a stub cache, so the real ``_tree_call_sites`` is never cleared
    mid-file. Deleting the ``cache_clear()`` call from the fixture leaves the stub
    populated and fails this test.
    """

    @functools.cache
    def _stub() -> int:
        return 1

    _stub()
    assert _stub.cache_info().currsize == 1
    monkeypatch.setattr(sys.modules[__name__], "_tree_call_sites", _stub)  # resolved at call time by the fixture

    finalizer = inspect.unwrap(_clear_tree_call_sites)()
    assert next(finalizer) is None
    assert _stub.cache_info().currsize == 1, "set-up must not clear the cache; only teardown does"
    with pytest.raises(StopIteration):
        next(finalizer)

    assert _stub.cache_info().currsize == 0
