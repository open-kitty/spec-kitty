"""In-flight Missions stop ``upgrade`` until the operator chooses; salvage records a late definition (FR-009, FR-010).

Mission core-consumes-only-01MA3P9W, WP10 (T037, T038).

``upgrade`` from a release before 4.0.0rc10 names every unfinished Mission that records no
Mission Type definition and changes nothing until ``--in-flight wait`` (exit 0, nothing
changed) or ``--in-flight salvage`` (upgrade, then record a supplied definition per
Mission). A project whose earlier Missions are all finished upgrades without asking.
``spec-kitty mission-type record`` records the supplied definition, marked
``recorded_after_creation``; ``next`` refuses the Mission before and continues after.

The upgrade cases run on the released 3.2.7 fixture of ``test_retirement_upgrade.py``
through the module entry point, the salvage cases on a real git project through the CLI.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
import tarfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from specify_cli import app as cli_app
from specify_cli.status.ledger_services import bound_seams
from specify_cli.upgrade.in_flight import UPGRADE_IN_FLIGHT_MISSIONS, find_in_flight_missions, stop_applies
from specify_cli.version_utils import get_version
from tests._support.mission_definition import PINNED_DEFINITIONS, record_mission_type, write_definition
from tests._support.status_seed import start_ledger
from tests.runtime._next_mission_scaffold import commit_all, scaffold_software_dev
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, run_upgrade, upgrade_env

pytestmark = [pytest.mark.git_repo]

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "retirement"
_FIXTURE = _FIXTURES / "project-3.2.7.tgz"
_MISSION = "demo-inflight-01MABMDP"
_MISSION_ID = "01MABMDP0FCY4MN0NFN6MF6NQA"


# --------------------------------------------------------------------------- fixtures


def _write_mission(project: Path, slug: str, lanes: Mapping[str, str], *, merged: bool = False) -> Path:
    """A Mission as an earlier release left it: ``meta.json``, a committed status log, no ``mission-type/`` and no ledger."""
    mission_dir = project / "kitty-specs" / slug
    mission_dir.mkdir(parents=True)
    meta: dict[str, object] = {"mission_id": _MISSION_ID, "mission_slug": slug, "mission_type": "software-dev", "target_branch": "main"}
    if merged:
        meta["merged_at"] = "2026-12-01T00:00:00+00:00"
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (mission_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    rows = [
        {
            "event_id": f"01KZ{number:022d}",
            "mission_slug": slug,
            "wp_id": wp,
            "from_lane": "planned",
            "to_lane": lane,
            "at": "2026-01-01T00:00:00+00:00",
            "actor": "fixture",
            "force": True,
            "execution_mode": "worktree",
        }
        for number, (wp, lane) in enumerate(lanes.items())
    ]
    if rows:
        (mission_dir / "status.events.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return mission_dir


def _project(tmp_path: Path, fixture: Path = _FIXTURE) -> tuple[Path, dict[str, str]]:
    prepare_home(tmp_path, "cold")
    env = upgrade_env(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    with tarfile.open(fixture) as archive:
        archive.extractall(project, filter="data")
    git(project, env, "init", "-q", "-b", "main")
    git(project, env, "config", "user.email", "fixture@example.com")
    git(project, env, "config", "user.name", "Fixture")
    return project, env


def _commit(project: Path, env: Mapping[str, str]) -> None:
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "project as the earlier release left it")


def _tree(project: Path) -> dict[str, bytes]:
    return {
        path.relative_to(project).as_posix(): path.read_bytes()
        for path in sorted(project.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(project).parts
    }


def _version(project: Path) -> str:
    metadata = yaml.safe_load((project / ".kittify" / "metadata.yaml").read_text(encoding="utf-8"))
    return str(metadata["spec_kitty"]["version"])


# --------------------------------------------------------------------------- the stop (FR-009)


def test_an_in_flight_mission_stops_the_upgrade_and_changes_nothing(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _write_mission(project, _MISSION, {"WP01": "done", "WP02": "in_progress"})
    _commit(project, env)
    before = _tree(project)

    result = run_upgrade(project, env)

    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert UPGRADE_IN_FLIGHT_MISSIONS in output
    assert _MISSION in output and "--in-flight wait" in output and "--in-flight salvage" in output
    assert "1 of 2 work packages" in output, output
    assert _tree(project) == before, "a stopped upgrade changed a file"
    assert _version(project) == "3.2.7"


@pytest.mark.parametrize("fixture", ["project-3.2.7.tgz", "project-4.0.0rc9.tgz"])
def test_a_project_stamped_by_an_earlier_release_stops_on_upgrade_to_this_one(fixture: str, tmp_path: Path) -> None:
    """The threshold is not above the working version: a 3.x or rc9 project upgrading to this build stops."""
    project, env = _project(tmp_path, _FIXTURES / fixture)
    recorded = _version(project)
    _write_mission(project, _MISSION, {"WP01": "in_progress"})
    _commit(project, env)

    result = run_upgrade(project, env, "--json")

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert (payload["current_version"], payload["target_version"]) == (recorded, get_version())
    assert payload["error_code"] == UPGRADE_IN_FLIGHT_MISSIONS
    assert _version(project) == recorded


def test_the_last_published_release_is_below_the_threshold_and_this_build_is_not() -> None:
    """An rc9 -> working-version upgrade crosses; rc9 -> rc9 does not (guards a threshold above the build)."""
    assert stop_applies("4.0.0rc9", get_version()) is True
    assert stop_applies(get_version(), get_version()) is False
    assert stop_applies("4.0.0rc9", "4.0.0rc9") is False


def test_settled_but_not_landed_missions_pass_the_stop_and_are_named_with_the_remedy(tmp_path: Path) -> None:
    """U1: all work packages approved, not landed: no stop, but the notice names them (accept would refuse)."""
    project, env = _project(tmp_path)
    _write_mission(project, "all-approved", {"WP01": "approved", "WP02": "done"})
    _write_mission(project, "all-canceled", {"WP01": "canceled"})
    _write_mission(project, "landed-mission", {"WP01": "approved"}, merged=True)
    _commit(project, env)

    preview = run_upgrade(project, env, "--dry-run")
    result = run_upgrade(project, env, "--json")

    preview_output = preview.stdout + preview.stderr
    assert preview.returncode == 0, preview_output
    assert "  - all-approved" in preview_output and "spec-kitty mission-type record" in preview_output, preview_output
    assert "all-canceled" not in preview_output and "landed-mission" not in preview_output
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["in_flight_missions"] == []
    assert payload["settled_unlanded_missions"] == ["all-approved"]
    assert payload["settled_unlanded_remedy"] == "spec-kitty mission-type record <mission> <definition>"


def test_the_notice_says_mission_types_are_no_longer_bundled(tmp_path: Path) -> None:
    """U2: a crossing run says Core bundles no Mission Type, that the activation list is unread, and the supply route."""
    project, env = _project(tmp_path)
    _commit(project, env)

    result = run_upgrade(project, env, "--dry-run")

    output = " ".join((result.stdout + result.stderr).split())
    assert result.returncode == 0, output
    assert "Mission Types are no longer bundled" in output
    assert "mission_type_activations" in output
    assert "spec-kitty mission-type add <path>" in output and "spec-kitty init --mission-type <path>" in output


def test_the_stop_in_json_names_the_missions(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _write_mission(project, _MISSION, {"WP01": "in_review"})
    _commit(project, env)

    result = run_upgrade(project, env, "--json")

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["error_code"] == UPGRADE_IN_FLIGHT_MISSIONS
    assert [row["mission"] for row in payload["in_flight_missions"]] == [_MISSION]
    assert payload["in_flight_choice"] is None and payload["success"] is False


def test_wait_exits_zero_and_changes_nothing(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _write_mission(project, _MISSION, {"WP01": "planned"})
    _commit(project, env)
    before = _tree(project)

    result = run_upgrade(project, env, "--in-flight", "wait")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "nothing was changed" in result.stdout
    assert _tree(project) == before
    assert _version(project) == "3.2.7"


def test_salvage_upgrades_and_names_the_route(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _write_mission(project, _MISSION, {"WP01": "planned"})
    _commit(project, env)

    result = run_upgrade(project, env, "--in-flight", "salvage")

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "Start each again with `spec-kitty agent mission create`" in output
    assert _version(project) == get_version()
    # Once at 4.0.0rc10 or later, a later upgrade does not ask again: the earlier release is no longer the project's.
    again = run_upgrade(project, env)
    assert again.returncode == 0, again.stdout + again.stderr
    assert UPGRADE_IN_FLIGHT_MISSIONS not in again.stdout + again.stderr


def test_control_finished_missions_upgrade_without_asking(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _write_mission(project, "landed-mission", {"WP01": "in_progress"}, merged=True)
    _write_mission(project, "all-terminal", {"WP01": "done", "WP02": "canceled"})
    _write_mission(project, "all-approved", {"WP01": "approved", "WP02": "approved"})
    _write_mission(project, "no-work-packages", {})
    _commit(project, env)

    result = run_upgrade(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert UPGRADE_IN_FLIGHT_MISSIONS not in result.stdout + result.stderr
    assert _version(project) == get_version()


def test_an_unknown_choice_is_refused(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _commit(project, env)
    before = _tree(project)

    result = run_upgrade(project, env, "--in-flight", "later")

    assert result.returncode == 2, result.stdout + result.stderr
    assert _tree(project) == before


def test_finished_unfinished_and_recorded_missions_are_told_apart(tmp_path: Path) -> None:
    """The predicate on its own: landed, all-terminal and recorded Missions are not in flight, and no Events service is asked."""
    project = tmp_path / "p"
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    _write_mission(project, "a-open", {"WP01": "for_review"})
    _write_mission(project, "b-landed", {"WP01": "planned"}, merged=True)
    _write_mission(project, "c-terminal", {"WP01": "done", "WP02": "canceled"})
    recorded = _write_mission(project, "d-recorded", {"WP01": "planned"})
    record_mission_type(recorded)
    _write_mission(project, "e-empty", {})
    _write_mission(project, "f-approved", {"WP01": "approved", "WP02": "done", "WP03": "canceled"})
    _write_mission(project, "g-mixed", {"WP01": "approved", "WP02": "blocked"})

    def unavailable(_root: Path) -> Any:
        raise AssertionError("an upgrade asked the Events services whether an earlier release's Mission landed")

    with bound_seams(unavailable, unavailable):
        found = {mission.slug: mission.reason for mission in find_in_flight_missions(project)}

    assert sorted(found) == ["a-open", "g-mixed"]
    assert "1 of 2 work packages not approved, done or canceled (WP02)" in found["g-mixed"]


@pytest.mark.parametrize("lane", ["planned", "claimed", "in_progress", "for_review", "in_review", "blocked"])
def test_every_unsettled_lane_is_unfinished_activity(tmp_path: Path, lane: str) -> None:
    project = tmp_path / "p"
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    _write_mission(project, "m", {"WP01": "approved", "WP02": lane})

    assert [mission.slug for mission in find_in_flight_missions(project)] == ["m"]


@pytest.mark.parametrize(
    ("facts", "stops"),
    [
        (None, False),
        ({"issued_step_id": "plan"}, True),
        ({"blocked_reason": "needs input"}, True),
        ({"completed_step_ids": ("specify",)}, True),
        ({"completed_step_ids": ("specify", "plan")}, False),
        (RuntimeError("run index unreadable"), True),
    ],
    ids=["no-run", "issued", "blocked", "steps-left", "run-complete", "run-unreadable"],
)
def test_a_mission_without_work_packages_stops_only_on_unfinished_runtime_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, facts: object, stops: bool
) -> None:
    """No work packages is no outstanding implementation; a runtime run can still show unfinished activity."""
    from runtime.next import runtime_bridge_io
    from runtime.next.runtime_bridge_io import RuntimeAcceptanceFacts

    def _facts(_root: Path, _slug: str, *, mission_id: str | None = None) -> RuntimeAcceptanceFacts | None:
        if isinstance(facts, Exception):
            raise facts
        if facts is None:
            return None
        complete = RuntimeAcceptanceFacts(
            mission_family="research",
            step_ids=("specify", "plan"),
            completed_step_ids=("specify", "plan"),
            issued_step_id=None,
            blocked_reason=None,
        )
        assert isinstance(facts, dict)
        return dataclasses.replace(complete, **facts)

    monkeypatch.setattr(runtime_bridge_io, "read_runtime_acceptance_facts", _facts)
    project = tmp_path / "p"
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    _write_mission(project, "no-wps", {})

    found = find_in_flight_missions(project)

    assert [mission.slug for mission in found] == (["no-wps"] if stops else [])
    if stops:
        assert found[0].reason.startswith("no work packages, and its runtime run")


@pytest.mark.parametrize(
    ("current", "target", "applies"),
    [
        ("3.2.7", "4.0.0rc10", True),
        ("4.0.0rc9", "4.0.0rc10", True),
        ("4.0.0rc9", "4.0.0", True),
        ("unknown", "4.0.0rc10", True),
        ("4.0.0rc8", "4.0.0rc9", False),
        ("4.0.0rc9", "4.0.0rc9", False),
        ("4.0.0rc10", "4.0.0rc10", False),
        ("4.0.0rc10", "4.0.0", False),
        ("4.0.0", "4.0.1", False),
        ("4.0.0a1", "4.0.0a4", False),
    ],
)
def test_the_stop_applies_only_across_4_0_0rc10(current: str, target: str, applies: bool) -> None:
    assert stop_applies(current, target) is applies


# --------------------------------------------------------------------------- salvage (FR-010)

_SLUG = "042-parity-oracle"


def _cli(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> tuple[int, str]:
    monkeypatch.chdir(repo)
    outcome = CliRunner().invoke(cli_app, list(args))
    assert outcome.exception is None or isinstance(outcome.exception, SystemExit), outcome.output
    return outcome.exit_code, outcome.output


def _legacy_mission(tmp_path: Path) -> tuple[Path, Path]:
    """A Mission that records no definition (as an earlier release created it), committed."""
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    mission_dir = repo / "kitty-specs" / _SLUG
    start_ledger(mission_dir)
    shutil.rmtree(mission_dir / "mission-type")
    commit_all(repo, "a Mission created by an earlier release: no recorded definition")
    return repo, mission_dir


def test_next_refuses_before_salvage_and_continues_after(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _legacy_mission(tmp_path)

    code, output = _cli(repo, monkeypatch, "next", "--agent", "claude", "--mission", _SLUG, "--result", "success", "--json")
    assert code != 0 and "MISSION_DEFINITION_NOT_FOUND" in output, output

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")
    assert code == 0, output
    assert json.loads(output)["recorded_after_creation"] is True
    provenance = yaml.safe_load((mission_dir / "mission-type" / "provenance.yaml").read_text(encoding="utf-8"))
    assert provenance["recorded_after_creation"] is True and provenance["source"] == "supplied"

    code, output = _cli(repo, monkeypatch, "next", "--agent", "claude", "--mission", _SLUG, "--result", "success", "--json")
    assert code == 0, output
    assert json.loads(output)["kind"] == "step", output


def test_a_second_record_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _legacy_mission(tmp_path)
    assert _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"))[0] == 0
    recorded = (mission_dir / "mission-type" / "provenance.yaml").read_bytes()

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1 and json.loads(output)["error"]["code"] == "MISSION_ALREADY_RECORDED", output
    assert (mission_dir / "mission-type" / "provenance.yaml").read_bytes() == recorded


def test_a_mission_created_with_a_definition_is_never_re_recorded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)  # recorded at create

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1 and json.loads(output)["error"]["code"] == "MISSION_ALREADY_RECORDED", output


def test_a_definition_without_the_current_step_is_refused_by_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = scaffold_software_dev(tmp_path / "repo", _SLUG)
    start_ledger(repo / "kitty-specs" / _SLUG)
    commit_all(repo, "the Mission's identity")
    code, output = _cli(repo, monkeypatch, "next", "--agent", "claude", "--mission", _SLUG, "--result", "success", "--json")
    assert code == 0, output
    issued = json.loads(output)["step_id"]
    mission_dir = repo / "kitty-specs" / _SLUG
    shutil.rmtree(mission_dir / "mission-type")  # the run issued a step; the definition is now unrecorded
    without = write_definition(tmp_path / "partial" / "software-dev", "software-dev", ("plan", "tasks"))
    assert issued not in {"plan", "tasks"}

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(without), "--json")

    assert code == 1, output
    error = json.loads(output)["error"]
    assert error["code"] == "SALVAGE_STEP_NOT_IN_DEFINITION" and _SLUG in error["message"] and issued in error["message"], error
    # #8463: the refusal names the routes forward, and where they are explained.
    message = " ".join(error["message"].split())
    assert f"record a definition that declares {issued!r}" in message and "create a new Mission" in message, message
    assert "upgrade-to-4-0" in message, message
    assert not (mission_dir / "mission-type").exists(), "a refused salvage wrote the record"
    # Control: the definition that declares the step is recorded.
    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")
    assert code == 0, output


def test_a_definition_of_another_mission_type_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _legacy_mission(tmp_path)

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "research"), "--json")

    assert code == 1 and json.loads(output)["error"]["code"] == "MISSION_DEFINITION_ID_MISMATCH", output
    assert not (mission_dir / "mission-type").exists()


def test_a_mission_with_a_corrupt_meta_is_refused_and_nothing_is_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A corrupt meta.json cannot skip the Mission-Type check: the record is refused by code, before any write."""
    repo, mission_dir = _legacy_mission(tmp_path)
    (mission_dir / "meta.json").write_text("{not json", encoding="utf-8")
    before = _tree(repo)

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1 and json.loads(output)["error"]["code"] == "MISSION_META_UNREADABLE", output
    assert not (mission_dir / "mission-type").exists()
    assert _tree(repo) == before


def test_a_coordination_topology_mission_continues_after_salvage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The record lands in the Mission's definition home, and the step prompt reads it from there too.

    A Mission with a coordination topology keeps its status in the coordination worktree; its
    recorded definition lives beside ``meta.json`` on the planning surface. Salvage must not need a
    second copy in the coordination worktree for ``next`` to issue the step.
    """
    from mission_runtime import MissionTopology
    from tests.runtime._next_mission_scaffold import scaffold_coord_software_dev

    repo = tmp_path / "repo"
    feature_dir, coord_dir = scaffold_coord_software_dev(repo, "coord-salvage", MissionTopology.COORD, wps={})
    slug = feature_dir.name
    for directory in (feature_dir, coord_dir):
        shutil.rmtree(directory / "mission-type", ignore_errors=True)
    commit_all(repo, "a coordination-topology Mission an earlier release created: no recorded definition")

    code, output = _cli(repo, monkeypatch, "next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")
    assert "MISSION_DEFINITION_NOT_FOUND" in output, output  # control: refused before salvage

    code, output = _cli(repo, monkeypatch, "mission-type", "record", slug, str(PINNED_DEFINITIONS / "software-dev"), "--json")
    assert code == 0, output
    assert not (coord_dir / "mission-type").exists(), "salvage wrote a second copy into the coordination worktree"

    code, output = _cli(repo, monkeypatch, "next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")
    assert code == 0, output
    assert json.loads(output)["kind"] == "step", output


# --------------------------------------------------------------------------- Missions on their own branch (review cycle 1)

_BRANCH_SLUG = "topic-mission-01MABS26"
_BRANCH = f"kitty/mission-{_BRANCH_SLUG}"


def _mission_on_its_branch(project: Path, env: Mapping[str, str], lanes: Mapping[str, str], *, held_by_worktree: bool = False) -> None:
    """A default (rc5+) Mission: its meta.json and status live only on ``kitty/mission-<slug>``; upgrade runs from main."""
    _commit(project, env)
    git(project, env, "checkout", "-q", "-b", _BRANCH)
    mission_dir = _write_mission(project, _BRANCH_SLUG, lanes)
    meta = json.loads((mission_dir / "meta.json").read_text(encoding="utf-8"))
    meta.update({"mission_branch": _BRANCH, "topology": "single_branch", "topology_source": "default", "mid8": "01MABS26"})
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "the Mission on its topic branch")
    git(project, env, "checkout", "-q", "main")
    shutil.rmtree(project / "kitty-specs", ignore_errors=True)  # main holds no copy of it
    if held_by_worktree:
        git(project, env, "worktree", "add", "-q", str(project.parent / "topic-checkout"), _BRANCH)


@pytest.mark.parametrize("held_by_worktree", [False, True], ids=["no-checkout", "held-by-worktree"])
def test_a_mission_on_its_own_branch_stops_the_upgrade(tmp_path: Path, held_by_worktree: bool) -> None:
    project, env = _project(tmp_path)
    _mission_on_its_branch(project, env, {"WP01": "in_progress"}, held_by_worktree=held_by_worktree)

    result = run_upgrade(project, env, "--json")

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["error_code"] == UPGRADE_IN_FLIGHT_MISSIONS
    assert [row["mission"] for row in payload["in_flight_missions"]] == [_BRANCH_SLUG]
    assert _BRANCH in payload["in_flight_missions"][0]["reason"]
    assert _version(project) == "3.2.7"


_BRANCH_MISSION_ID = "01MABS26" + "A" * 18


def _sh(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_a_branch_mission_with_a_runtime_step_issued_is_in_flight_when_surveyed_from_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#8486: a default Mission with no work packages whose run has issued a step, surveyed from main.

    Its meta.json is only on its own branch, so the checkout resolves no mission_id; the run index
    keys its run by that id. The survey reads the id from the branch and finds the issued step.
    """
    repo = scaffold_software_dev(tmp_path / "repo", _BRANCH_SLUG)
    # The runtime run store is local state, never committed (a project's .gitignore keeps it out).
    with (repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
        exclude.write(".kittify/runtime/\n")
    mission_dir = repo / "kitty-specs" / _BRANCH_SLUG
    meta = json.loads((mission_dir / "meta.json").read_text(encoding="utf-8"))
    meta["mission_id"] = _BRANCH_MISSION_ID
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    start_ledger(mission_dir)
    commit_all(repo, "the Mission's identity")
    code, output = _cli(repo, monkeypatch, "next", "--agent", "claude", "--mission", _BRANCH_SLUG, "--result", "success", "--json")
    assert code == 0, output
    issued = json.loads(output)["step_id"]
    assert _BRANCH_MISSION_ID in json.loads((repo / ".kittify" / "runtime" / "feature-runs.json").read_text(encoding="utf-8"))
    # As an rc9 default Mission: it lives on its own branch and records no definition; main holds no copy.
    _sh(repo, "checkout", "-q", "-b", _BRANCH)
    shutil.rmtree(mission_dir / "mission-type")
    meta.update({"mission_branch": _BRANCH, "topology_source": "default", "mid8": "01MABS26"})
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    commit_all(repo, "the Mission on its topic branch, no recorded definition")
    _sh(repo, "checkout", "-q", "main")
    _sh(repo, "rm", "-rq", f"kitty-specs/{_BRANCH_SLUG}")
    commit_all(repo, "main holds no copy of it")

    found = find_in_flight_missions(repo)

    assert [mission.slug for mission in found] == [_BRANCH_SLUG], found
    assert repr(issued) in found[0].reason and _BRANCH in found[0].reason, found[0].reason


def test_control_a_finished_mission_on_its_own_branch_does_not_stop(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _mission_on_its_branch(project, env, {"WP01": "done", "WP02": "canceled"})

    result = run_upgrade(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert UPGRADE_IN_FLIGHT_MISSIONS not in result.stdout + result.stderr


@pytest.mark.parametrize("on_its_branch", [True, False], ids=["topic-branch", "checkout-listed"])
def test_a_mission_not_yet_started_passes_the_stop_and_is_named_with_the_remedy(tmp_path: Path, on_its_branch: bool) -> None:
    """#8527: an rc9 Mission just created (no work packages, no runtime run) is not in flight, but
    ``next`` cannot run it after the upgrade; the upgrade must name it with the record command, not stay silent."""
    project, env = _project(tmp_path, _FIXTURES / "project-4.0.0rc9.tgz")
    if on_its_branch:
        _mission_on_its_branch(project, env, {})
        slug = _BRANCH_SLUG
    else:
        _write_mission(project, "fresh-mission", {})
        _commit(project, env)
        slug = "fresh-mission"

    preview = run_upgrade(project, env, "--dry-run")
    result = run_upgrade(project, env, "--json")

    preview_output = " ".join((preview.stdout + preview.stderr).split())
    assert preview.returncode == 0, preview_output
    assert f"- {slug}" in preview_output and "spec-kitty next" in preview_output, preview_output
    assert "spec-kitty mission-type record <mission> <definition>" in preview_output, preview_output
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["in_flight_missions"] == []
    assert payload["settled_unlanded_missions"] == [slug]
    assert payload["settled_unlanded_remedy"] == "spec-kitty mission-type record <mission> <definition>"


def test_record_from_main_names_the_mission_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, env = _project(tmp_path)
    _mission_on_its_branch(project, env, {"WP01": "planned"})

    code, output = _cli(project, monkeypatch, "mission-type", "record", _BRANCH_SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1, output
    error = json.loads(output)["error"]
    assert error["code"] == "MISSION_NOT_FOUND" and f"git switch {_BRANCH}" in error["message"], error
    assert not (project / "kitty-specs").exists(), "a refused record wrote something"


# --------------------------------------------------------------------------- an unreadable status surface (B1)


def _coordination_mission_without_its_branch(project: Path) -> None:
    """A pre-4.0 ``lanes_with_coord`` Mission whose coordination branch is gone."""
    mission_dir = _write_mission(project, _MISSION, {"WP01": "planned"})
    meta = json.loads((mission_dir / "meta.json").read_text(encoding="utf-8"))
    meta.update({"topology": "lanes_with_coord", "coordination_branch": f"kitty/mission-{_MISSION}"})
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def test_a_mission_whose_coordination_branch_is_gone_is_reported_as_unreadable(tmp_path: Path) -> None:
    project = tmp_path / "p"
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    _coordination_mission_without_its_branch(project)

    found = find_in_flight_missions(project)

    assert [mission.slug for mission in found] == [_MISSION]
    assert found[0].reason.startswith("its status cannot be read")


def test_a_mission_whose_directory_cannot_be_resolved_is_in_flight(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The placement seam refusing a Mission's PRIMARY read (for example PLANNING_CHECKOUT_MISSING) is never read as finished."""
    import mission_runtime
    from specify_cli.core.paths import MissionMetaReadError

    project = tmp_path / "p"
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    _write_mission(project, _MISSION, {"WP01": "done"}, merged=True)
    assert find_in_flight_missions(project) == (), "control: a landed Mission is finished"

    def _refuse(*_args: object, **_kwargs: object) -> Path:
        raise MissionMetaReadError(project / "kitty-specs" / _MISSION / "meta.json", OSError("PLANNING_CHECKOUT_MISSING"))

    monkeypatch.setattr(mission_runtime, "read_dir_for", _refuse)
    found = find_in_flight_missions(project)

    assert [mission.slug for mission in found] == [_MISSION]
    assert found[0].reason.startswith("its Mission directory cannot be read") and "PLANNING_CHECKOUT_MISSING" in found[0].reason


@pytest.mark.parametrize("extra", [(), ("--json",), ("--dry-run",)], ids=["human", "json", "dry-run"])
def test_the_upgrade_names_an_unreadable_mission_without_a_traceback(tmp_path: Path, extra: tuple[str, ...]) -> None:
    project, env = _project(tmp_path)
    _coordination_mission_without_its_branch(project)
    _commit(project, env)

    result = run_upgrade(project, env, *extra)

    output = result.stdout + result.stderr
    assert "Traceback" not in output, output
    assert _MISSION in output and "cannot be read" in output, output
    assert result.returncode == (0 if extra == ("--dry-run",) else 1), output


# --------------------------------------------------------------------------- the JSON previews carry the result (S1)


@pytest.mark.parametrize("extra", [("--dry-run", "--json"), ("--project", "--json")], ids=["dry-run", "project"])
def test_the_json_previews_name_the_in_flight_missions(tmp_path: Path, extra: tuple[str, ...]) -> None:
    project, env = _project(tmp_path)
    _write_mission(project, _MISSION, {"WP01": "in_progress"})
    _write_mission(project, "all-approved", {"WP01": "approved"})
    _commit(project, env)

    result = run_upgrade(project, env, *extra)

    payload = json.loads(result.stdout)
    assert [row["mission"] for row in payload["in_flight_missions"]] == [_MISSION], payload
    assert payload["in_flight_stop_code"] == UPGRADE_IN_FLIGHT_MISSIONS


# --------------------------------------------------------------------------- a record is written whole or not at all (S5)


def test_a_failed_write_leaves_no_partial_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from runtime.next import mission_definition

    repo, mission_dir = _legacy_mission(tmp_path)
    real_freeze = mission_definition.freeze_definition

    def _fail_after_the_first_file(definition: object, feature_dir: Path, provenance: object) -> tuple[Path, ...]:
        target = feature_dir / "mission-type"
        target.mkdir(parents=True)
        (target / "partial.md").write_text("half a record", encoding="utf-8")
        raise OSError("disk full")

    monkeypatch.setattr(mission_definition, "freeze_definition", _fail_after_the_first_file)
    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1, output
    error = json.loads(output)["error"]
    assert error["code"] == "MISSION_RECORD_WRITE_FAILED" and "disk full" in error["message"], error
    assert not (mission_dir / "mission-type").exists(), "a failed write left a partial record"
    assert [path.name for path in mission_dir.iterdir() if path.name.startswith(".mission-type-record-")] == []
    # Control: once the write works, the record is made.
    monkeypatch.setattr(mission_definition, "freeze_definition", real_freeze)
    assert _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"))[0] == 0
    assert (mission_dir / "mission-type" / "provenance.yaml").is_file()


def test_an_incomplete_record_does_not_read_as_recorded(tmp_path: Path) -> None:
    project = tmp_path / "p"
    subprocess.run(["git", "init", "-q", "-b", "main", str(project)], check=True)
    partial = _write_mission(project, "partial-record", {"WP01": "planned"})
    (partial / "mission-type").mkdir()
    (partial / "mission-type" / "partial.md").write_text("half a record", encoding="utf-8")

    assert [mission.slug for mission in find_in_flight_missions(project)] == ["partial-record"]


def test_an_incomplete_record_is_named_not_overwritten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _legacy_mission(tmp_path)
    (mission_dir / "mission-type").mkdir()
    (mission_dir / "mission-type" / "partial.md").write_text("half a record", encoding="utf-8")

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1, output
    assert json.loads(output)["error"]["code"] == "MISSION_RECORD_INCOMPLETE", output
    assert [path.name for path in (mission_dir / "mission-type").iterdir()] == ["partial.md"]
