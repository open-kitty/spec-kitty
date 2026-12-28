"""Tests for ``scripts/ci/shard_select.py``, the one shard selector (mission
ci-runtime-stabilisation-01M3TZH6, WP01/WP02).

The guarantees pinned here: every collected test (module rows) and every base file
(batteries) lands in exactly one shard; the assignment is a function of the collected
set alone, so the same collection always gives the same split; shard sizes differ by
at most one (balance by count, operator ruling 2026-12-28); and the CLI fails closed on
a malformed shard, a missing test directory, zero collected tests or a collection error.
"""

from __future__ import annotations

import json
import os
import random
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.ci.shard_select import (
    EXIT_NO_TESTS,
    EXIT_USAGE,
    MODULE_SELECTION_MARKER_EXPR,
    BatteryPartition,
    balance_files,
    battery_parts,
    count_test_functions,
    deal,
    enumerate_base_files,
    escape_workflow_command_message,
    main,
    parse_shard,
    resolve_module_test_dirs,
)

pytestmark = pytest.mark.fast

_REPO_ROOT = Path(__file__).resolve().parents[2]
_REGISTRY_PATH = _REPO_ROOT / ".github" / "ci-module-registry.yml"
_MODULE_TESTS_WORKFLOW = _REPO_ROOT / ".github" / "workflows" / "module-tests.yml"

_RANDOM_SEED = 5510
#: A root holding none of the synthetic paths: every file weighs 1.
_NO_TREE = Path(__file__).parent / "_no_such_tree"
_RANDOM_CASES = 200


def _registry_rows() -> list[dict[str, Any]]:
    payload = yaml.safe_load(_REGISTRY_PATH.read_text(encoding="utf-8"))
    return list(payload["modules"])


# --------------------------------------------------------------------------- #
# deal -- the one assignment rule
# --------------------------------------------------------------------------- #


def test_deal_places_every_item_in_exactly_one_bin_with_sizes_within_one() -> None:
    rng = random.Random(_RANDOM_SEED)
    for case in range(_RANDOM_CASES):
        items = [f"case{case}::t{i}" for i in range(rng.randint(0, 400))]
        bins = deal(items, rng.randint(1, 8))
        flat = [item for shard in bins for item in shard]
        assert sorted(flat) == sorted(items), f"case {case}: an item was lost or duplicated"
        sizes = [len(shard) for shard in bins]
        assert max(sizes) - min(sizes) <= 1, f"case {case}: sizes {sizes}"


def test_deal_is_a_function_of_the_set_not_the_input_order() -> None:
    items = [f"tests/a/test_{i}.py::t" for i in range(23)]
    expected = deal(items, 4)
    rng = random.Random(_RANDOM_SEED)
    for _ in range(25):
        assert deal(rng.sample(items, len(items)), 4) == expected


def test_deal_is_round_robin_over_the_sorted_items() -> None:
    assert deal(["e", "c", "a", "d", "b"], 2) == [["a", "c", "e"], ["b", "d"]]
    assert deal(["a"], 3) == [["a"], [], []]


@pytest.mark.parametrize("bins", [0, -1])
def test_deal_rejects_fewer_than_one_bin(bins: int) -> None:
    with pytest.raises(ValueError, match="bins"):
        deal(["a"], bins)


def _workflow_step(step_id: str) -> dict[str, Any]:
    workflow = yaml.safe_load(_MODULE_TESTS_WORKFLOW.read_text(encoding="utf-8"))
    for step in workflow["jobs"]["test"]["steps"]:
        if step.get("id") == step_id:
            return dict(step)
    raise AssertionError(f"module-tests.yml job `test` has no step with id {step_id!r}")


def test_select_step_calls_the_module_and_carries_no_inline_heredoc() -> None:
    run = str(_workflow_step("select")["run"])
    assert "-m scripts.ci.shard_select module" in run
    assert "<<'PY'" not in run


def test_runner_step_marker_equals_the_shared_selection_constant() -> None:
    """Selector and runner can never drift apart again (C-010)."""
    run = str(_workflow_step("pytest-run")["run"])
    assert f'-m "{MODULE_SELECTION_MARKER_EXPR}"' in run


def test_marker_constant_value() -> None:
    assert MODULE_SELECTION_MARKER_EXPR == "not performance and not stress"


# --------------------------------------------------------------------------- #
# resolve_module_test_dirs
# --------------------------------------------------------------------------- #


def test_resolve_falls_back_to_the_mirrored_tests_directory_when_json_is_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "tests" / "alpha").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert resolve_module_test_dirs("alpha", "") == ["tests/alpha"]


def test_resolve_falls_back_to_the_mirror_when_no_declared_directory_exists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "tests" / "alpha").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert resolve_module_test_dirs("alpha", json.dumps(["tests/ghost"])) == ["tests/alpha"]


def test_resolve_keeps_only_declared_directories_that_exist_and_ignores_the_mirror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("tests/alpha", "tests/extra_one", "tests/extra_two"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "tests" / "not_a_dir.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    declared = json.dumps(["tests/extra_one", "tests/ghost", "tests/not_a_dir.py", "tests/extra_two"])
    assert resolve_module_test_dirs("alpha", declared) == ["tests/extra_one", "tests/extra_two"]


def test_resolve_returns_an_empty_list_when_neither_declared_nor_mirror_exists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "alpha").write_text("a file, not a directory", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert resolve_module_test_dirs("alpha", "") == []
    assert resolve_module_test_dirs("alpha", json.dumps(["tests/ghost"])) == []


def test_every_registry_row_resolves_to_existing_test_directories_from_the_repo_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real registry rows, fed the way the workflow feeds ``--test-dirs``."""
    monkeypatch.chdir(_REPO_ROOT)
    for row in _registry_rows():
        declared = row.get("test_dirs") or []
        resolved = resolve_module_test_dirs(row["module"], json.dumps(declared) if declared else "")
        assert resolved, f"{row['module']}: no test directory resolves"
        assert all(Path(d).is_dir() for d in resolved)
        if declared:
            assert resolved == declared, f"{row['module']}: declared test_dirs must be used verbatim"


# --------------------------------------------------------------------------- #
# The CLI path module-tests.yml runs: main(["module", ...])
# --------------------------------------------------------------------------- #

_COLLECT_NOISE = ("", "5 tests collected in 0.01s")


class _Fixture:
    """A throwaway repo root with a stub ``--python`` that fakes ``pytest --collect-only -q``."""

    def __init__(self, root: Path, node_ids: list[str]) -> None:
        self.root = root
        self.out = root / "shard_tests.txt"
        self.argv_log = root / "stub-argv.txt"
        ids_file = root / "stub-ids.txt"
        ids_file.write_text("\n".join([*node_ids[:2], _COLLECT_NOISE[0], *node_ids[2:], _COLLECT_NOISE[1]]) + "\n", encoding="utf-8")
        self.python = root / "stub-python"
        self.python.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > '{self.argv_log}'\ncat '{ids_file}'\n", encoding="utf-8")
        self.python.chmod(self.python.stat().st_mode | stat.S_IXUSR)

    def argv(self, module: str, shard: str, *, test_dirs: str = "") -> list[str]:
        return [
            "module",
            "--module", module,
            "--shard", shard,
            "--test-dirs", test_dirs,
            "--python", str(self.python),
            "--out", str(self.out),
        ]  # fmt: skip


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: str, node_ids: list[str]) -> _Fixture:
    (tmp_path / "tests" / module).mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    return _Fixture(tmp_path, node_ids)


def test_main_writes_the_dealt_selection_byte_exact_with_no_trailing_newline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    node_ids = [f"tests/alpha/test_a.py::t{i}" for i in range(9)]
    fx = _fixture(tmp_path, monkeypatch, "alpha", node_ids)

    assert main(fx.argv("alpha", "2/3")) == 0

    expected = ["tests/alpha/test_a.py::t1", "tests/alpha/test_a.py::t4", "tests/alpha/test_a.py::t7"]
    assert fx.out.read_bytes() == "\n".join(expected).encode()
    assert capsys.readouterr().out == "module-tests: selected 3/9 tests for alpha shard 2/3\n"


def test_main_shards_partition_the_collected_tests_exactly_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    node_ids = [f"tests/alpha/test_{i % 3}.py::t{i}" for i in range(11)]
    fx = _fixture(tmp_path, monkeypatch, "alpha", node_ids)

    seen: list[str] = []
    for idx in (1, 2, 3):
        assert main(fx.argv("alpha", f"{idx}/3")) == 0
        seen += fx.out.read_text(encoding="utf-8").splitlines()
    assert sorted(seen) == sorted(node_ids)
    assert len(seen) == len(set(seen)), "a test ran in two shards"


def test_main_keeps_every_test_in_its_own_shard_when_collection_order_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Same ids, different collection order: the same shard selects the same tests."""
    node_ids = [f"tests/alpha/test_a.py::t{i}" for i in range(6)]
    fx = _fixture(tmp_path, monkeypatch, "alpha", node_ids)
    assert main(fx.argv("alpha", "1/2")) == 0
    in_order = fx.out.read_text(encoding="utf-8")

    reordered = [node_ids[i] for i in (3, 1, 5, 0, 4, 2)]
    fx = _Fixture(tmp_path, reordered)
    assert main(fx.argv("alpha", "1/2")) == 0

    assert fx.out.read_text(encoding="utf-8") == in_order


def test_main_keeps_only_collected_node_lines_and_runs_the_shared_marker_over_the_resolved_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    node_ids = ["tests/alpha/test_a.py::t0", "tests/alpha/test_a.py::t1", "tests/alpha/test_b.py::t2"]
    fx = _fixture(tmp_path, monkeypatch, "alpha", node_ids)

    assert main(fx.argv("alpha", "1/1")) == 0

    # blank and summary lines (no "::") are not node ids and must not be selected
    assert fx.out.read_text(encoding="utf-8").splitlines() == node_ids
    assert fx.argv_log.read_text(encoding="utf-8").splitlines() == [
        "-m", "pytest", "tests/alpha", "-m", MODULE_SELECTION_MARKER_EXPR, "--collect-only", "-q",
    ]  # fmt: skip


def test_main_uses_declared_test_dirs_and_drops_missing_ones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fx = _fixture(tmp_path, monkeypatch, "alpha", ["tests/alpha/test_a.py::t0"])
    (tmp_path / "tests" / "extra").mkdir()

    declared = json.dumps(["tests/extra", "tests/ghost"])
    assert main(fx.argv("alpha", "1/1", test_dirs=declared)) == 0
    assert fx.argv_log.read_text(encoding="utf-8").splitlines()[2:3] == ["tests/extra"]


def test_main_reports_a_missing_test_directory_with_the_error_annotation_and_exit_64(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fx = _fixture(tmp_path, monkeypatch, "alpha", ["tests/alpha/test_a.py::t0"])

    code = main(fx.argv("ghost", "1/1"))

    assert code == EXIT_NO_TESTS == 64
    assert capsys.readouterr().out == ("::error::module-tests: no test directory found for module 'ghost' (looked for tests/ghost or the registry's test_dirs)\n")
    assert not fx.out.exists()
    assert not fx.argv_log.exists(), "must not run the collector when there is nothing to collect"


@pytest.mark.parametrize(("shard", "expected"), [("1/1", (1, 1)), ("1/3", (1, 3)), ("3/3", (3, 3)), ("2/10", (2, 10))])
def test_parse_shard_accepts_one_based_indices_up_to_the_total(shard: str, expected: tuple[int, int]) -> None:
    assert parse_shard(shard) == expected


@pytest.mark.parametrize("shard", ["0/2", "3/2", "1/0", "0/0", "-1/2", "1/-2", "1", "", "/", "1/", "/2", "a/b", "1/2/3", " 1/2", "1.0/2"])
def test_parse_shard_rejects_anything_but_i_over_n_with_1_le_i_le_n(shard: str) -> None:
    """``0/2`` must not silently pick the last bin via ``[-1]`` and ``3/2`` must not IndexError."""
    with pytest.raises(ValueError, match="1 <= i <= n"):
        parse_shard(shard)


@pytest.mark.parametrize("shard", ["0/2", "3/2", "1/0", "x/y", "2"])
def test_main_rejects_a_malformed_shard_with_a_usage_error_and_selects_nothing(
    shard: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fx = _fixture(tmp_path, monkeypatch, "alpha", ["tests/alpha/test_a.py::t0", "tests/alpha/test_a.py::t1"])

    code = main(fx.argv("alpha", shard))

    assert code == EXIT_USAGE == 2
    assert code != EXIT_NO_TESTS
    out = capsys.readouterr().out
    assert out.startswith("::error::module-tests: ")
    assert repr(shard) in out
    assert not fx.out.exists(), "a bad shard must never write a selection"
    assert not fx.argv_log.exists(), "must not run the collector for an invalid shard"


def test_main_reports_zero_collected_tests_with_the_error_annotation_and_exit_64(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fx = _fixture(tmp_path, monkeypatch, "alpha", [])
    fx.python.write_text("#!/bin/sh\necho 'no tests collected in 0.01s'\n", encoding="utf-8")

    code = main(fx.argv("alpha", "1/1"))

    assert code == 64
    assert capsys.readouterr().out == ("::error::module-tests: pytest collected zero tests for module 'alpha' under ['tests/alpha']\n")
    assert not fx.out.exists()


def test_the_module_entry_point_exits_with_the_selector_status(tmp_path: Path) -> None:
    """``python -m scripts.ci.shard_select`` -- the literal workflow invocation -- propagates the exit code."""
    (tmp_path / "tests").mkdir()
    env = {**os.environ, "PYTHONPATH": str(_REPO_ROOT)}
    result = subprocess.run(
        [sys.executable, "-m", "scripts.ci.shard_select", "module", "--module", "ghost", "--shard", "1/1", "--out", "o.txt"],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert result.returncode == 64
    assert result.stdout.startswith("::error::module-tests: no test directory found for module 'ghost'")


def test_node_collection_failure_fails_the_selector_instead_of_shipping_a_partial_selection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Pins ``check=True`` in ``_collect_node_ids`` (WP01 review carry-over).

    A collection error exits pytest non-zero; its stdout may still list the node
    ids collected before the error, so ignoring the status would silently ship a
    partial selection.
    """
    fx = _fixture(tmp_path, monkeypatch, "alpha", ["tests/alpha/test_a.py::t0"])
    fx.python.write_text("#!/bin/sh\necho 'tests/alpha/test_a.py::t0'\necho 'ERROR collecting tests/alpha/test_b.py'\nexit 2\n", encoding="utf-8")

    with pytest.raises(subprocess.CalledProcessError):
        main(fx.argv("alpha", "1/1"))
    assert not fx.out.exists()


def test_escape_workflow_command_message_escapes_percent_and_line_breaks() -> None:
    assert escape_workflow_command_message("100% a\r\nb\nc") == "100%25 a%0D%0Ab%0Ac"
    assert escape_workflow_command_message("plain") == "plain"


# --- enumeration ----------------------------------------------------------- #

_SYNTHETIC_TREE: dict[str, str] = {
    "pkg/test_a.py": "def test_a():\n    pass\n",
    "pkg/b_test.py": "def test_b():\n    pass\n",
    "pkg/sub/test_c.py": "def test_c():\n    pass\n",
    "pkg/conftest.py": "",
    "pkg/_helper.py": "def test_helper_should_not_count():\n    pass\n",
    # pytest has no private-prefix rule: `*_test.py` matches, so this IS collected.
    "pkg/_private_test.py": "def test_private():\n    pass\n",
    "pkg/_test_private.py": "def test_private_prefix_form():\n    pass\n",
    "pkg/_fixtures/test_fixture_like.py": "def test_fixture_like():\n    pass\n",
    "pkg/.hidden/test_d.py": "def test_d():\n    pass\n",
    "pkg/__pycache__/test_e.cpython-312.pyc": "",
    "pkg/data/test_f.txt": "def test_f():\n    pass\n",
}


def _write_tree(root: Path, tree: dict[str, str]) -> None:
    for rel, body in tree.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")


def _pytest_collected_files(cwd: Path, *args: str) -> list[str]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *args, "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=cwd, capture_output=True, text=True, check=False,
    )  # fmt: skip
    return sorted({line.split("::", 1)[0] for line in proc.stdout.splitlines() if "::" in line})


def test_enumerate_base_files_follows_pytests_default_collection_rules(tmp_path: Path) -> None:
    _write_tree(tmp_path, _SYNTHETIC_TREE)

    enumerated = enumerate_base_files(["pkg"], deselect=("pkg/b_test.py",), root=tmp_path)

    assert enumerated == ("pkg/_fixtures/test_fixture_like.py", "pkg/_private_test.py", "pkg/sub/test_c.py", "pkg/test_a.py")
    # encode pytest's behaviour, not our belief about it
    assert list(enumerated) == _pytest_collected_files(tmp_path, "pkg", "--deselect", "pkg/b_test.py")


def test_enumerate_base_files_keeps_suffix_style_test_files_without_a_deselect(tmp_path: Path) -> None:
    _write_tree(tmp_path, _SYNTHETIC_TREE)
    enumerated = enumerate_base_files(["pkg"], root=tmp_path)
    assert "pkg/b_test.py" in enumerated
    assert list(enumerated) == _pytest_collected_files(tmp_path, "pkg")


def test_enumerate_base_files_ignores_node_level_deselects_and_accepts_file_arguments(tmp_path: Path) -> None:
    _write_tree(tmp_path, _SYNTHETIC_TREE)
    enumerated = enumerate_base_files(["pkg/test_a.py", "pkg/_helper.py", "pkg/sub"], deselect=("pkg/test_a.py::test_a",), root=tmp_path)
    assert enumerated == ("pkg/sub/test_c.py", "pkg/test_a.py")


def test_enumerate_base_files_is_sorted_and_deduplicated_across_overlapping_paths(tmp_path: Path) -> None:
    _write_tree(tmp_path, _SYNTHETIC_TREE)
    enumerated = enumerate_base_files(["pkg/sub", "pkg"], root=tmp_path)
    assert list(enumerated) == sorted(set(enumerated))


_BATTERY_PATH = "tests/architectural"
_BATTERY_BASE_DESELECTS = (
    "tests/architectural/test_no_legacy_terminology.py",
    "tests/architectural/test_layer_rules.py",
    "tests/architectural/test_pyproject_shape.py",
    "tests/architectural/test_archive_root_byte_identical.py",
)
#: Enumerated files that legitimately define zero tests (so pytest lists no item for them).
_ENUMERATED_FILES_WITH_NO_TESTS: tuple[str, ...] = ()


@pytest.mark.slow
def test_battery_enumeration_equals_what_pytest_really_collects() -> None:
    """The exact contract the battery partition proof (WP05/WP06) relies on."""
    deselects = [arg for path in _BATTERY_BASE_DESELECTS for arg in ("--deselect", path)]
    collected = set(_pytest_collected_files(_REPO_ROOT, _BATTERY_PATH, *deselects))
    enumerated = set(enumerate_base_files([_BATTERY_PATH], deselect=_BATTERY_BASE_DESELECTS, root=_REPO_ROOT))

    assert enumerated - set(_ENUMERATED_FILES_WITH_NO_TESTS) == collected
    assert collected, "collection produced nothing -- the comparison would be vacuous"


# --- battery_parts --------------------------------------------------------- #


def _battery_inputs() -> tuple[list[str], list[str]]:
    base = [f"t/test_{i:02d}.py" for i in range(12)]
    roster = ["t/test_00.py", "t/test_05.py"]
    return base, roster


def test_battery_parts_partition_the_base_into_fast_and_numbered_shards() -> None:
    base, roster = _battery_inputs()

    result = battery_parts(base, roster, 2, root=_NO_TREE)

    assert isinstance(result, BatteryPartition)
    assert set(result.parts) == {"fast", "1/2", "2/2"}
    assert result.shard_keys == ("1/2", "2/2")
    assert result.parts["fast"] == frozenset(roster)
    parts = list(result.parts.values())
    assert sum(len(p) for p in parts) == len(base), "parts must be pairwise disjoint"
    assert frozenset().union(*parts) == frozenset(base)
    assert abs(len(result.parts["1/2"]) - len(result.parts["2/2"])) <= 1


def test_battery_parts_are_deterministic_under_shuffled_input_order() -> None:
    base, roster = _battery_inputs()
    expected = battery_parts(base, roster, 3, root=_NO_TREE)
    rng = random.Random(_RANDOM_SEED)
    for _ in range(25):
        assert battery_parts(rng.sample(base, len(base)), rng.sample(roster, len(roster)), 3, root=_NO_TREE).parts == expected.parts


def test_battery_parts_reject_a_roster_entry_outside_the_base() -> None:
    base, _ = _battery_inputs()
    with pytest.raises(ValueError, match=r"t/test_99\.py"):
        battery_parts(base, ["t/test_99.py"], 2, root=_NO_TREE)


@pytest.mark.parametrize("shard_count", [0, -1])
def test_battery_parts_reject_a_shard_count_below_one(shard_count: int) -> None:
    base, roster = _battery_inputs()
    with pytest.raises(ValueError, match="shard_count"):
        battery_parts(base, roster, shard_count, root=_NO_TREE)


def test_battery_parts_with_everything_on_the_fast_roster_has_empty_numbered_shards() -> None:
    result = battery_parts(["a.py"], ["a.py"], 2, root=_NO_TREE)
    assert result.parts == {"fast": frozenset({"a.py"}), "1/2": frozenset(), "2/2": frozenset()}


def test_battery_parts_cli_prints_each_part_with_its_file_count(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write_tree(tmp_path, {f"t/test_{i}.py": "def test_x():\n    pass\n" for i in range(4)})
    roster = tmp_path / "fast.txt"
    roster.write_text("t/test_0.py\n", encoding="utf-8")

    code = main(["battery-parts", "--path", "t", "--roster", str(roster), "--shards", "2", "--root", str(tmp_path)])

    out = capsys.readouterr().out
    assert code == 0
    assert "fast: 1 files" in out
    assert "1/2: 2 files" in out
    assert "2/2: 1 files" in out


def _shard_info_step() -> dict[str, Any]:
    workflow = yaml.safe_load(_MODULE_TESTS_WORKFLOW.read_text(encoding="utf-8"))
    steps = next(job["steps"] for job in workflow["jobs"].values() if any(s.get("id") == "shard-info" for s in job.get("steps", [])))
    return next(step for step in steps if step.get("id") == "shard-info")


def _run_shard_info(tmp_path: Path, shard: str) -> subprocess.CompletedProcess[str]:
    output = tmp_path / "github_output"
    output.write_text("", encoding="utf-8")
    env = {"PATH": os.environ["PATH"], "SHARD": shard, "MODULE": "m", "ROOTS": "r", "COV_TARGET": "c", "GITHUB_OUTPUT": str(output)}
    return subprocess.run(["bash", "-c", _shard_info_step()["run"]], env=env, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("shard", ["$(touch pwned)/2", "1/2; id", "0/2", "1/0", "a/b", "12", ""])
def test_shard_info_refuses_a_malformed_shard_input(tmp_path: Path, shard: str) -> None:
    """``inputs.shard`` feeds later steps; anything but ``N/M`` with positive integers fails the step."""
    result = _run_shard_info(tmp_path, shard)
    assert result.returncode == 1
    assert "::error::module-tests: shard must be N/M" in result.stdout


def test_shard_info_accepts_a_well_formed_shard_input(tmp_path: Path) -> None:
    result = _run_shard_info(tmp_path, "3/12")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "github_output").read_text(encoding="utf-8").splitlines() == ["idx=3", "total=12", "slug=3-of-12"]


def test_select_step_reads_the_shard_through_env_not_expression_interpolation() -> None:
    workflow = yaml.safe_load(_MODULE_TESTS_WORKFLOW.read_text(encoding="utf-8"))
    select = next(step for job in workflow["jobs"].values() for step in job.get("steps", []) if step.get("id") == "select")
    assert "steps.shard-info.outputs" not in select["run"]
    assert select["env"]["SHARD_IDX"] == "${{ steps.shard-info.outputs.idx }}"


# --- balance by test count (operator ruling 2026-12-28: "see if the split can be balanced") ---------


def _write_tests(root: Path, name: str, count: int) -> str:
    body = "".join(f"def test_{index}():\n    pass\n" for index in range(count))
    (root / name).write_text(body, encoding="utf-8")
    return name


def test_count_test_functions_counts_functions_methods_and_async(tmp_path: Path) -> None:
    path = tmp_path / "test_mixed.py"
    source = (
        "def test_a():\n    pass\n\n",
        "class TestB:\n    def test_c(self):\n        pass\n\n    async def test_d(self):\n        pass\n\n",
        "def helper():\n    pass\n",
    )
    path.write_text("".join(source), encoding="utf-8")
    assert count_test_functions(path) == 3


def test_a_file_without_tests_or_that_cannot_be_read_still_weighs_one(tmp_path: Path) -> None:
    empty = tmp_path / "test_empty.py"
    empty.write_text("X = 1\n", encoding="utf-8")
    assert count_test_functions(empty) == 1
    assert count_test_functions(tmp_path / "test_missing.py") == 1


def test_a_heavy_file_gets_a_shard_of_its_own(tmp_path: Path) -> None:
    """Round-robin by path would pair the heavy file with a light one; the test-count weight does not."""
    heavy = _write_tests(tmp_path, "test_a_heavy.py", 30)
    light = [_write_tests(tmp_path, f"test_light_{index}.py", 5) for index in range(6)]
    bins = balance_files([heavy, *light], 2, root=tmp_path)
    assert [heavy] in bins
    assert sorted(light) == sorted(next(b for b in bins if heavy not in b))
    assert deal([heavy, *light], 2)[0].count(heavy) == 1 and len(deal([heavy, *light], 2)[0]) > 1


def test_balance_files_places_every_file_once_whatever_the_input_order(tmp_path: Path) -> None:
    rng = random.Random(_RANDOM_SEED)
    files = [_write_tests(tmp_path, f"test_{index}.py", rng.randint(1, 20)) for index in range(40)]
    expected = balance_files(files, 3, root=tmp_path)
    assert sorted(name for b in expected for name in b) == sorted(files)
    for _ in range(10):
        assert balance_files(rng.sample(files, len(files)), 3, root=tmp_path) == expected


def test_balance_files_with_equal_weights_is_the_count_deal(tmp_path: Path) -> None:
    files = [f"t/test_{index:02d}.py" for index in range(11)]
    assert balance_files(files, 3, root=_NO_TREE) == deal(files, 3)


def test_balance_files_rejects_fewer_than_one_bin() -> None:
    with pytest.raises(ValueError, match="bins"):
        balance_files(["a.py"], 0, root=_NO_TREE)
