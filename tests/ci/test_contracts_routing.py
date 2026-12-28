"""Pin the CI routing of the top-level ``contracts/`` tree and of Core's contract check against Events.

One glob, ``contracts/fixtures/**``, joins the router's ``corpus`` filter group so an edit
under ``contracts/`` selects the blocking corpus job (which runs the corpus-marked
contract tests) and nothing else beyond the always-on jobs. Since #6915 only the core-owned
fixtures remain under ``contracts/``.

Since the Events 13 cut (Operator ruling 2026-12-28) Core's 0.1 Python mission-status and
mission-write contract suites are retired: the generated Events clients, driven by Core's
seams against the pinned services, are the contract check. It runs in ``tests (contract tools)``,
gated on the ``contract_tools`` group; this module pins that the group selects the job for the
changes only it can see (a pin bump, a lock change, the launchers and seams) and that the job
runs files that exist. Pinned from the parsed router, the same authority the
tests-selection scripts read.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.ci.gate_selection import HEAVY_BATTERY_JOB, load_router, select_battery_gates, select_gates, select_modules
from scripts.ci.prose_only import prose_only_pr_verdict
from tests.architectural import _gate_coverage as gc

pytestmark = pytest.mark.fast

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_GLOB = "contracts/fixtures/**"
CONTRACTS_ONLY_PATHS = (
    "contracts/fixtures/fixture_01_single_wp_status_changed.json",
    "contracts/fixtures/fixture_02_mixed_batch.json",
)

_BASE_SOURCE = 'def f() -> int:\n    """Old words."""\n    return 1\n'
_DOCSTRING_ONLY_HEAD = 'def f() -> int:\n    """New words."""\n    return 1\n'
_CODE_HEAD = 'def f() -> int:\n    """Old words."""\n    return 2\n'


def _corpus_gated_jobs() -> frozenset[str]:
    router = load_router()
    return frozenset(job for job, groups in router.job_gates.items() if "corpus" in groups)


def test_contracts_glob_is_in_the_corpus_group_exactly_once() -> None:
    corpus = load_router().filters["corpus"]

    assert corpus.count(CONTRACTS_GLOB) == 1
    assert len(corpus) > 1, "the corpus group still carries its existing globs"


def test_no_other_filter_group_claims_the_contracts_glob() -> None:
    claimed_by = [group for group, globs in load_router().filters.items() if CONTRACTS_GLOB in globs]

    assert claimed_by == ["corpus"]


def test_a_corpus_gated_job_exists_to_receive_the_selection() -> None:
    """Non-vacuity: the selection assertions below compare against a non-empty set."""
    assert _corpus_gated_jobs()


def test_contracts_only_diff_selects_the_corpus_job_and_no_module_shard() -> None:
    router = load_router()

    selection = select_gates(CONTRACTS_ONLY_PATHS, router=router)

    assert selection.matched_groups == {"corpus"}
    assert selection.selected_jobs == router.always_on_jobs | _corpus_gated_jobs()
    assert selection.selected_code_shards == frozenset()
    assert not selection.unmatched_src
    assert select_modules(CONTRACTS_ONLY_PATHS, router=router) == frozenset()


@pytest.mark.parametrize("path", ["kitty-ops/x.jsonl", "kitty-ops/closures.jsonl", "kitty-ops/01ABC.jsonl"])
def test_an_ops_data_only_diff_no_longer_selects_the_corpus_job(path: str) -> None:
    """The retired reality check was the corpus job's only reader of ``kitty-ops/`` (Events 13 cut), so the glob left the group."""
    router = load_router()

    selection = select_gates([path], router=router)

    # #6994: kitty-ops/** is a scan scope of the archive-freeze gates, so it still selects a SCOPED heavy battery run.
    assert selection.matched_groups == {"arch_scan_scope"}
    assert selection.selected_jobs == router.always_on_jobs | {HEAVY_BATTERY_JOB}
    assert not _corpus_gated_jobs() & selection.selected_jobs
    assert select_battery_gates([path], router=router) is not None


def test_codeowners_alone_selects_nothing_in_the_router() -> None:
    router = load_router()

    selection = select_gates([".github/CODEOWNERS"], router=router)

    assert selection.matched_groups == frozenset()
    assert selection.selected_jobs == router.always_on_jobs
    assert select_modules([".github/CODEOWNERS"], router=router) == frozenset()


def test_scrub_documentation_copy_equals_the_router_corpus_group() -> None:
    scrub = json.loads((ROOT / "tests" / "release" / "ci_retirement_scrub.json").read_text(encoding="utf-8"))
    (corpus_row,) = [row for row in scrub["non_src_router_groups"] if row["group"] == "corpus"]

    assert sorted(corpus_row["roots"]) == sorted(load_router().filters["corpus"])


def _doc_globs() -> tuple[str, ...]:
    """The glob set the router's prose-scan job passes to the classifier (docs plus corpus)."""
    filters = load_router().filters
    return tuple(filters["docs"]) + tuple(filters["corpus"])


def _getter(head_by_path: dict[str, str]) -> Callable[[str, str], str | None]:
    def blob(path: str, side: str) -> str | None:
        return _BASE_SOURCE if side == "base" else head_by_path[path]

    return blob


def test_contracts_files_plus_a_docstring_only_edit_classify_as_prose_only() -> None:
    """R-11: contracts paths count as corpus, so they no longer block the prose-only down-route."""
    paths = ["contracts/fixtures/fixture_01_single_wp_status_changed.json", "contracts/fixtures/fixture_02_mixed_batch.json", "src/pkg/mod.py"]

    assert prose_only_pr_verdict(paths, _getter({"src/pkg/mod.py": _DOCSTRING_ONLY_HEAD}), _doc_globs()) is True


def test_contracts_files_plus_a_code_edit_do_not_classify_as_prose_only() -> None:
    paths = ["contracts/fixtures/fixture_01_single_wp_status_changed.json", "src/pkg/mod.py"]

    assert prose_only_pr_verdict(paths, _getter({"src/pkg/mod.py": _CODE_HEAD}), _doc_globs()) is False


def test_a_contracts_only_diff_is_not_prose_only_because_it_never_needed_the_down_route() -> None:
    assert prose_only_pr_verdict(list(CONTRACTS_ONLY_PATHS[:2]), _getter({}), _doc_globs()) is False


# -- the one CI home of every corpus-marked tests/contract module ------------------------------------------------------------------
#
# ``tests (corpus-blocking)`` is the only router job that selects ``-m "corpus and not windows_ci"`` over tests/contract since the
# 0.1 mission-status suites were retired; it names its modules. A corpus-marked tests/contract module it does not name has no
# blocking per-PR home (Packs' corpus lane is advisory), so it must be named there.

ROUTER_WORKFLOW = ROOT / ".github" / "workflows" / "ci-router.yml"
ROUTER_CORPUS_JOB = "tests-corpus-blocking"
CONTRACT_CHECK_JOB = "tests-contract-tools"
CONTRACT_TESTS_DIR = ROOT / "tests" / "contract"
CORPUS_MARKER = "corpus and not windows_ci"


def _router_jobs() -> dict[str, Any]:
    jobs: dict[str, Any] = yaml.safe_load(ROUTER_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    return jobs


def _pytest_command_of(job: Mapping[str, Any]) -> str:
    logical = "\n".join(str(step.get("run", "")) for step in job.get("steps", [])).replace("\\\n", " ")
    commands = [line for line in logical.splitlines() if re.search(r"(?<![\w-])pytest(?![\w-])", line)]
    assert len(commands) == 1, f"expected exactly one pytest command, found {commands}"
    return commands[0]


def router_contract_modules() -> frozenset[str]:
    return frozenset(re.findall(r"tests/contract/test_\w+\.py", _pytest_command_of(_router_jobs()[ROUTER_CORPUS_JOB])))


def unhomed(corpus_modules: frozenset[str], router_modules: frozenset[str]) -> list[str]:
    return sorted(corpus_modules - router_modules)


def live_contract_modules() -> frozenset[str]:
    found = frozenset(f"tests/contract/{path.name}" for path in sorted(CONTRACT_TESTS_DIR.glob("test_*.py")))
    assert found, "no tests/contract module was found"
    return found


@functools.cache
def collected_corpus_modules() -> frozenset[str]:
    """The ``tests/contract`` modules that really collect a test under the corpus marker (``pytest --collect-only``)."""
    probe = gc.Gate(workflow="probe", job="probe", shard=None, paths=["tests/contract"], marker_expr=CORPUS_MARKER)
    nodeids = gc.collect_job_nodeids(probe)
    modules = frozenset(nodeid.split("::", 1)[0] for nodeid in nodeids if nodeid.startswith("tests/contract/"))
    assert modules, "non-vacuity: the corpus marker collected no tests/contract module"
    return modules


def test_the_corpus_job_selects_the_marker_and_names_only_live_contract_modules() -> None:
    command = _pytest_command_of(_router_jobs()[ROUTER_CORPUS_JOB])
    assert f'-m "{CORPUS_MARKER}"' in command
    named = router_contract_modules()
    assert named, "non-vacuity: the corpus job names a tests/contract module"
    assert sorted(named - live_contract_modules()) == []


def test_every_corpus_marked_contract_module_is_run_by_the_corpus_job() -> None:
    corpus = collected_corpus_modules()
    assert corpus <= live_contract_modules()
    assert unhomed(corpus, router_contract_modules()) == []


def test_a_planted_unnamed_corpus_module_is_refused() -> None:
    planted = "tests/contract/test_planted_unrun.py"
    assert unhomed(collected_corpus_modules() | {planted}, router_contract_modules()) == [planted]


def test_a_module_with_an_unmarked_source_and_a_real_corpus_collection_is_still_judged(tmp_path: Path) -> None:
    """The mark can arrive without the literal text ``pytest.mark.corpus`` in the module: only the real collection sees it."""
    plugin = tmp_path / "indirect_mark.py"
    plugin.write_text('import pytest\nMARKS = [getattr(pytest.mark, "cor" + "pus")]\n', encoding="utf-8")
    planted = tmp_path / "test_indirect.py"
    planted.write_text("import indirect_mark\nimport pytest\n\npytestmark = indirect_mark.MARKS\n\n\ndef test_x() -> None:\n    pass\n", encoding="utf-8")
    assert "pytest.mark.corpus" not in planted.read_text(encoding="utf-8")
    probe = gc.Gate(workflow="probe", job="probe", shard=None, paths=[str(planted)], marker_expr=CORPUS_MARKER)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PYTHONPATH", str(tmp_path))
        collected = gc.collect_job_nodeids(probe)
    assert collected, "the indirectly applied corpus mark must be collected under the corpus marker"


# -- Core's contract check against Events runs in `tests (contract tools)` -----------------------------------------------------------

# The changes the module shards cannot see, each of which changes what the contract check exercises.
_CONTRACT_CHECK_TRIGGERS = (
    "pins/write-service.source.yaml",
    "pins/read-service.source.yaml",
    "uv.lock",
    "src/specify_cli/services/launcher.py",
    "src/specify_cli/services/launch_protocol.py",
    "src/specify_cli/status/write_client.py",
    "src/specify_cli/status/read_client.py",
    "src/kernel/service_pin.py",
    "tests/_support/events_services.py",
)


def _contract_check_files() -> list[str]:
    return re.findall(r"tests/\S+\.py", _pytest_command_of(_router_jobs()[CONTRACT_CHECK_JOB]))


def test_the_contract_check_job_runs_the_real_service_seams_and_existing_files() -> None:
    job = _router_jobs()[CONTRACT_CHECK_JOB]
    files = _contract_check_files()

    assert job["name"] == "tests (contract tools)"
    assert "tests/status/test_events_client_seams.py" in files, "the real-service client seams are the contract check"
    assert [path for path in files if not (ROOT / path).is_file()] == []
    needs = job.get("needs", [])
    assert (needs if isinstance(needs, list) else [needs]) == ["changes"]
    assert _normalised(job["if"]) == "needs.changes.outputs.contract_tools == 'true'"
    sync = [step for step in job["steps"] if step.get("uses") == "./.github/actions/sync-services"]
    assert len(sync) == 1 and not (sync[0].get("with") or {}).get("extras-only"), "the job must fetch the service builds, not only the extras"


@pytest.mark.parametrize("path", _CONTRACT_CHECK_TRIGGERS)
def test_a_change_the_contract_check_depends_on_selects_it(path: str) -> None:
    assert (ROOT / path).is_file(), f"control: {path} exists"
    selection = select_gates([path], router=load_router())
    assert CONTRACT_CHECK_JOB in selection.selected_jobs


def test_the_contract_check_job_runs_its_own_files_when_they_change() -> None:
    router = load_router()
    for path in _contract_check_files():
        assert CONTRACT_CHECK_JOB in select_gates([path], router=router).selected_jobs, path
    assert CONTRACT_CHECK_JOB not in select_gates(["docs/README.md"], router=router).selected_jobs, "control: a docs-only diff does not"


def _normalised(condition: str) -> str:
    text = " ".join(str(condition).split())
    return text[3:-2].strip() if text.startswith("${{") and text.endswith("}}") else text


# -- the Packs advisory corpus lane deselects only live modules (moved from test_mission_status_routing.py, #6915) ---------------

PACKS_WORKFLOW = ROOT / ".github" / "workflows" / "packs.yml"
PACKS_CORPUS_JOB = "built-in-corpus-suite"


def _packs_contract_deselects(path: Path = PACKS_WORKFLOW) -> list[str]:
    gates = [gate for gate in gc.parse_workflow(path) if gate.job == PACKS_CORPUS_JOB]
    assert len(gates) == 1, "the Packs corpus job runs exactly one pytest command"
    return [entry for entry in gates[0].ignores if entry.startswith("tests/contract/")]


def test_every_contract_module_the_packs_corpus_lane_deselects_exists() -> None:
    deselected = _packs_contract_deselects()
    assert deselected, "non-vacuity: the Packs corpus lane deselects the router-owned contract modules"
    assert [entry for entry in deselected if not (ROOT / entry.split("::", 1)[0]).is_file()] == []


def test_a_planted_stale_deselect_is_seen(tmp_path: Path) -> None:
    text = PACKS_WORKFLOW.read_text(encoding="utf-8")
    token = " --deselect tests/contract/test_example_round_trip.py"
    assert text.count(token) == 1, "control: the Packs command names the token once"
    planted = tmp_path / "packs.yml"
    planted.write_text(text.replace(token, token + " --deselect tests/contract/test_gone_away.py"), encoding="utf-8")
    assert "tests/contract/test_gone_away.py" in _packs_contract_deselects(planted)
    assert not (ROOT / "tests/contract/test_gone_away.py").is_file()
