"""Every migrated status reader agrees, from every cwd, in every coordination state (WP06, SC-001).

Mission lane-worktree-model-hardening, FR-005, FR-043, SC-001; ADR
``2026-11-06-2-one-status-read-contract``. One ``lanes_with_coord`` Mission (WP04's matrix
builder, real git, nothing patched in the resolution path) with one ledger ending ``in_progress``.

Each reader is invoked through the entry its command uses (``CliRunner`` for the CLI readers,
the command's own read function for the internal ones) and its WP01 answer is compared with the
authority. Coordination states: ``present`` (materialized worktree), ``empty`` (worktree checked
out, Mission directory gone) and
``absent`` (no worktree). Working directories: the repository root checkout, the lane checkout
and the coordination worktree (when one is checked out).

``events tail`` still follows a file by byte offset, so where no checkout holds the coordination branch's
Mission directory it refuses with ``status_surface_on_ref`` instead of printing an empty history.

``agent tasks status`` joined the matrix with #7335 / #7408 (it read the PRIMARY copy when no
coordination worktree existed). Commands whose readers live outside WP06's files (``next``,
``accept``, ``issue-verdict``) are migrated, and joined to this matrix, by the follow-ups of #7310.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from typer.testing import CliRunner

from tests.status.test_status_read_matrix import (
    COORD_BRANCH,
    KITTY_SPECS,
    LANES_WITH_COORD,
    MATERIALIZED,
    MID8,
    SLUG,
    UNMATERIALIZED,
    MatrixMission,
    build_matrix_mission,
    git,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

AUTHORITY = "in_progress"
PRESENT = "present"
EMPTY_POST_FIX = "empty"
ABSENT = "absent"
CWD_ROOT = "root"
CWD_LANE = "lane"
CWD_COORD = "coord"

_runner = CliRunner()


def build_mission(base: Path, coord_state: str) -> MatrixMission:
    """The parity Mission in *coord_state* (``present`` / ``empty`` / ``absent``)."""
    mission_id = f"{MID8}{[PRESENT, EMPTY_POST_FIX, ABSENT].index(coord_state):018d}"
    if coord_state == PRESENT:
        return build_matrix_mission(base, LANES_WITH_COORD, MATERIALIZED, mission_id=mission_id)
    mission = build_matrix_mission(base, LANES_WITH_COORD, UNMATERIALIZED, mission_id=mission_id)
    if coord_state == EMPTY_POST_FIX:
        coord_worktree = mission.repo / ".worktrees" / f"{SLUG}-coord"
        git(mission.repo, "worktree", "add", "-q", str(coord_worktree), COORD_BRANCH)
        shutil.rmtree(coord_worktree / KITTY_SPECS / SLUG)
        return MatrixMission(
            repo=mission.repo,
            topology=mission.topology,
            coord_state=coord_state,
            lane_worktree=mission.lane_worktree,
            coord_worktree=coord_worktree,
        )
    return mission


def cwd_root(mission: MatrixMission, cwd: str) -> Path:
    if cwd == CWD_LANE:
        assert mission.lane_worktree is not None
        return mission.lane_worktree
    if cwd == CWD_COORD:
        assert mission.coord_worktree is not None
        return mission.coord_worktree
    return mission.repo


def _first_json(output: str) -> dict[str, Any]:
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("{"):
            parsed: dict[str, Any] = json.loads(line)
            return parsed
    raise AssertionError(f"no JSON object in output:\n{output}")


# ---------------------------------------------------------------------------
# Readers: each returns WP01's lane as the command reports it
# ---------------------------------------------------------------------------


def _mission_status_claim(root: Path) -> str:
    from specify_cli.status.aggregate import MissionStatus

    return str(MissionStatus.load(root, SLUG).claim("WP01").current_lane)


def _retrospect_completion_check(root: Path) -> str:
    from specify_cli.cli.commands.retrospect import _check_mission_completed

    open_wps = _check_mission_completed(cast(Any, SimpleNamespace(mission_slug=SLUG)), root)
    lanes = {entry["wp_id"]: entry["lane"] for entry in open_wps}
    return lanes.get("WP01", "<no open WP01>")


def _implement_claim_preflight(root: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    from specify_cli.cli.commands import implement_phases

    seen: dict[str, Any] = {}

    def _capture(wp_id: str, _deps: list[str], work_packages: dict[str, Any]) -> None:
        seen.update(work_packages)

    monkeypatch.setattr(implement_phases.dependency_graph, "ensure_wp_claim_preconditions", _capture)
    monkeypatch.setattr(implement_phases.workspace_context, "resolve_mission_target_branch", lambda *_a, **_k: "main")
    ctx = implement_phases.ImplementContext(
        repo_root=root,
        auto_commit=False,
        mission_slug=SLUG,
        mission_dir=root / KITTY_SPECS / SLUG,
        wp_file=root / KITTY_SPECS / SLUG / "tasks" / "WP01.md",
        declared_deps=[],
    )
    implement_phases.claim_preflight(ctx, "WP01")
    return str(seen.get("WP01", {}).get("lane", "<unseeded>"))


def _finalize_execution_has_begun(root: Path) -> str:
    from specify_cli.cli.commands.agent.mission_finalize_planning_pin import _execution_has_begun

    # The finalize gate reports a boolean; the authority (in_progress) means "begun".
    return AUTHORITY if _execution_has_begun(root, SLUG) else "<not begun>"


def _events_tail(root: Path) -> str:
    from specify_cli.cli.commands.events import app

    result = _runner.invoke(app, ["--mission", SLUG, "--once", "--json"])
    if result.exit_code != 0:
        payload = _first_json(result.output)
        return f"refused:{payload.get('error')}"
    rows = [json.loads(line) for line in result.output.splitlines()]
    lanes = [row["to_lane"] for row in rows if row["kind"] == "transition"]
    return lanes[-1] if lanes else "<empty history>"


def _agent_tasks_status(root: Path) -> str:
    """The board's WP01 lane (#7335); a non-zero exit is reported as a refusal with its error text."""
    from specify_cli.cli.commands.agent.tasks import app

    result = _runner.invoke(app, ["status", "--mission", SLUG, "--json"])
    start = result.output.find("{")
    if start < 0:
        return f"refused:exit {result.exit_code}"
    payload: dict[str, Any] = json.JSONDecoder().raw_decode(result.output[start:])[0]  # the indent=2 envelope
    if result.exit_code != 0:
        error = payload.get("error")
        return f"refused:{error.get('code') if isinstance(error, dict) else error}"
    lanes = {wp["id"]: wp["lane"] for wp in payload["work_packages"]}
    return str(lanes.get("WP01", "<no WP01>"))


READERS: dict[str, Callable[..., str]] = {
    "MissionStatus.claim": _mission_status_claim,
    "retrospect": _retrospect_completion_check,
    "implement claim_preflight": _implement_claim_preflight,
    "finalize-tasks execution gate": _finalize_execution_has_begun,
    "events tail": _events_tail,
    "agent tasks status": _agent_tasks_status,
}

CELLS: list[tuple[str, str]] = [
    (PRESENT, CWD_ROOT),
    (PRESENT, CWD_LANE),
    (PRESENT, CWD_COORD),
    (EMPTY_POST_FIX, CWD_ROOT),
    (EMPTY_POST_FIX, CWD_LANE),
    (EMPTY_POST_FIX, CWD_COORD),
    (ABSENT, CWD_ROOT),
    (ABSENT, CWD_LANE),
]


def _observe(reader: str, root: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    fn = READERS[reader]
    try:
        if reader == "implement claim_preflight":
            return fn(root, monkeypatch)
        return fn(root)
    except Exception as exc:  # a reader that raises is a divergent cell, named by its type
        return f"!{type(exc).__name__}"


def test_status_readers_agree_across_cwd_and_coord_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """SC-001: 0 divergent cells across (coordination state x cwd x reader)."""
    missions = {state: build_mission(tmp_path / state, state) for state in (PRESENT, EMPTY_POST_FIX, ABSENT)}
    divergent: list[str] = []
    matrix_lines: list[str] = []
    for coord_state, cwd in CELLS:
        mission = missions[coord_state]
        root = cwd_root(mission, cwd)
        for reader in READERS:
            with monkeypatch.context() as patch:
                patch.chdir(root)
                observed = _observe(reader, root, patch)
            want = AUTHORITY
            mark = "ok" if observed == want else "DIVERGENT"
            matrix_lines.append(f"{coord_state:8} {cwd:6} {reader:30} {observed:40} want={want} {mark}")
            if observed != want:
                divergent.append(f"{coord_state}/{cwd}/{reader}")

    assert not divergent, "divergent cells:\n" + "\n".join(matrix_lines)


# ---------------------------------------------------------------------------
# N4 (WP05 review): a refused status read is never an empty history
# ---------------------------------------------------------------------------


@pytest.fixture
def _refused_reads() -> Iterator[None]:
    """The read service refuses every read, as it does when it cannot be reached."""
    from specify_cli.status import CoreReadCode, StatusReadRefused
    from specify_cli.status.ledger_services import bound_seams

    def _refuse(_repo_root: Path) -> Any:
        raise StatusReadRefused(CoreReadCode.SERVICE_UNREACHABLE, "the read service did not answer")

    with bound_seams(_refuse, _refuse):
        yield


_REFUSING_READERS = ["MissionStatus.claim", "retrospect", "implement claim_preflight", "finalize-tasks execution gate"]


@pytest.mark.parametrize("reader", _REFUSING_READERS)
def test_a_refused_read_fails_closed_for_every_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest, reader: str) -> None:
    """N4: a reader never answers from no history when the services refuse the read."""
    mission = build_mission(tmp_path, ABSENT)
    monkeypatch.chdir(mission.repo)
    assert _observe(reader, mission.repo, monkeypatch) == AUTHORITY
    request.getfixturevalue("_refused_reads")

    assert _observe(reader, mission.repo, monkeypatch) == "!StatusReadRefused"


def test_agent_tasks_status_fails_closed_on_a_refused_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """#7335: the board refuses; it never renders an empty one."""
    mission = build_mission(tmp_path, ABSENT)
    monkeypatch.chdir(mission.repo)
    request.getfixturevalue("_refused_reads")

    observed = _observe("agent tasks status", mission.repo, monkeypatch)

    assert observed.startswith("refused:"), observed
