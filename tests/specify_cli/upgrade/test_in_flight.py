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

import json
import shutil
import subprocess
import tarfile
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from specify_cli import app as cli_app
from specify_cli.status.models import Lane, StatusEvent
from specify_cli.missions.unfinished import earlier_release_mission_count
from specify_cli.upgrade.in_flight_stop import UPGRADE_IN_FLIGHT_MISSIONS, stop_applies
from specify_cli.version_utils import get_version
from tests._support.mission_definition import PINNED_DEFINITIONS, write_definition
from tests._support.status_seed import seed_status_events
from tests.runtime._next_mission_scaffold import commit_all, scaffold_software_dev
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, run_upgrade, upgrade_env

pytestmark = [pytest.mark.git_repo]

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "retirement"
_FIXTURE = _FIXTURES / "project-3.2.7.tgz"
_MISSION = "demo-inflight-01MABMDP"
_MISSION_ID = "01MABMDP0FCY4MN0NFN6MF6NQA"


# --------------------------------------------------------------------------- fixtures


def _write_mission(project: Path, slug: str, lanes: Mapping[str, str], *, merged: bool = False) -> Path:
    """A Mission as an earlier release left it: ``meta.json``, a status log, no ``mission-type/``."""
    mission_dir = project / "kitty-specs" / slug
    mission_dir.mkdir(parents=True)
    meta: dict[str, object] = {"mission_id": _MISSION_ID, "mission_slug": slug, "mission_type": "software-dev", "target_branch": "main"}
    if merged:
        meta["merged_at"] = "2026-12-01T00:00:00+00:00"
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (mission_dir / "spec.md").write_text("# Spec\n", encoding="utf-8")
    events = [
        StatusEvent(
            event_id=f"seed-{wp}",
            mission_slug=slug,
            wp_id=wp,
            from_lane=Lane.PLANNED,
            to_lane=Lane(lane),
            at="2026-01-01T00:00:00+00:00",
            actor="fixture",
            force=True,
            execution_mode="worktree",
        )
        for wp, lane in lanes.items()
    ]
    if events:
        seed_status_events(mission_dir, events, record_definition=False)  # as an earlier release left it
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


def test_the_last_published_release_is_below_the_threshold_and_this_build_is_not() -> None:
    """An rc9 -> working-version upgrade crosses; rc9 -> rc9 does not (guards a threshold above the build)."""
    assert stop_applies("4.0.0rc9", get_version()) is True
    assert stop_applies(get_version(), get_version()) is False
    assert stop_applies("4.0.0rc9", "4.0.0rc9") is False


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


def test_control_a_finished_mission_on_its_own_branch_does_not_stop(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    _mission_on_its_branch(project, env, {"WP01": "done", "WP02": "canceled"})

    result = run_upgrade(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert UPGRADE_IN_FLIGHT_MISSIONS not in result.stdout + result.stderr


def test_record_from_main_names_the_mission_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, env = _project(tmp_path)
    _mission_on_its_branch(project, env, {"WP01": "planned"})

    code, output = _cli(project, monkeypatch, "mission-type", "record", _BRANCH_SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1, output
    error = json.loads(output)["error"]
    assert error["code"] == "MISSION_NOT_FOUND" and f"git switch {_BRANCH}" in error["message"], error
    assert not (project / "kitty-specs").exists(), "a refused record wrote something"


# --------------------------------------------------------------------------- the JSON previews carry the result (S1)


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

    assert earlier_release_mission_count(project) == 1, "a partial record is no record: the Mission still counts as an earlier release's"


def test_an_incomplete_record_is_named_not_overwritten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, mission_dir = _legacy_mission(tmp_path)
    (mission_dir / "mission-type").mkdir()
    (mission_dir / "mission-type" / "partial.md").write_text("half a record", encoding="utf-8")

    code, output = _cli(repo, monkeypatch, "mission-type", "record", _SLUG, str(PINNED_DEFINITIONS / "software-dev"), "--json")

    assert code == 1, output
    assert json.loads(output)["error"]["code"] == "MISSION_RECORD_INCOMPLETE", output
    assert [path.name for path in (mission_dir / "mission-type").iterdir()] == ["partial.md"]
