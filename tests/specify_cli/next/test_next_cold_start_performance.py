"""Statistical performance guard for ``spec-kitty next`` cold-start (FR-003, #3787).

Off-PR only: ``@pytest.mark.performance`` is auto-skipped by ``tests/conftest.py``
unless ``SPEC_KITTY_RUN_PERFORMANCE=1``, so this runs solely in
``.github/workflows/performance.yml``'s ``next`` domain leg (paths include
``tests/specify_cli/next``) — never on a PR-blocking path (C-002). It is the
non-gating, statistical replacement for the retired single-shot
``scripts/check_nfr_003_latency.py`` wall-clock ceiling.

Each measured round spawns a FRESH ``python -m specify_cli next`` subprocess,
because "cold-start" is a fresh process — the exact cost a real mission-loop
invocation pays. An in-process ``benchmark.pedantic`` call would reuse the warm
interpreter/import cache and measure something structurally faster and
different. The measurement mechanism mirrors the retired gate's
``subprocess.run`` shape (that script is being deleted as a *gate*, but its
measurement shape was correct). ``rounds``/``iterations`` are pinned (not
pytest-benchmark auto-calibration) so a ~1s/round subprocess cannot balloon CI
wall-time.

pytest-benchmark compares the median against the committed per-domain baseline
under ``tests/performance/baselines/`` with ``--benchmark-compare-fail=median:50%``
(a relative delta), so runner variance never false-reds and only a genuine
step-change regression fails. A missing baseline on first run is a pass
(pytest-benchmark exit 4, handled by the workflow); refresh the baseline via the
workflow_dispatch ``update_baseline`` path — the pipeline never auto-commits it.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from tests._support.mission_definition import record_mission_type
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.performance, pytest.mark.integration]

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FIXTURE = _REPO_ROOT / "tests" / "fixtures" / "clean_install_fixture_mission"
_MISSION = "clean-install-fixture-01KQ22XX"
_ROUNDS = 5
_WARMUP_ROUNDS = 1


def _fixture_project(tmp_path: Path) -> Path:
    """A git repository holding a copy of the no-charter fixture Mission.

    A Mission runs only from the definition ``agent mission create`` recorded, and the
    committed fixture records none, so the copy records the pinned software-dev definition
    first, as ``test_next_output_preservation`` does for the same fixture.
    """
    project = tmp_path / "mission"
    shutil.copytree(_FIXTURE, project)
    record_mission_type(project / "kitty-specs" / _MISSION)
    start_ledger(project / "kitty-specs" / _MISSION)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=project, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "fixture"],
        cwd=project,
        check=True,
        capture_output=True,
    )
    return project


def _run_next_cold(project: Path) -> None:
    """One cold-start invocation: a fresh interpreter runs the read-only query."""
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "specify_cli",
            "next",
            "--agent",
            "test",
            "--mission",
            _MISSION,
            "--json",
        ],
        cwd=str(project),
        capture_output=True,
        check=False,
    )
    # A non-zero exit is a real failure of the thing under test, not a perf
    # signal — fail loudly rather than silently benchmarking an error path.
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")


@pytest.mark.performance
@pytest.mark.benchmark(group="next")
def test_next_cold_start_subprocess_benchmark(benchmark: BenchmarkFixture, tmp_path: Path) -> None:
    """FR-003 (#3787): statistical, subprocess-based ``next`` cold-start guard."""
    project = _fixture_project(tmp_path)
    # pytest-benchmark 5.2.3 ships ``pedantic`` without a typed signature.
    benchmark.pedantic(  # type: ignore[no-untyped-call]
        _run_next_cold,
        args=(project,),
        rounds=_ROUNDS,
        warmup_rounds=_WARMUP_ROUNDS,
        iterations=1,
    )
