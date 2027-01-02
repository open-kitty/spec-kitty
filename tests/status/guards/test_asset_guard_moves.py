"""An asset guard decides the move its edge guards, and its four outcomes stay distinct (FR-006, FR-007, NFR-001, NFR-002).

Driven through the public entry points: ``agent tasks move-task`` for a Work Package move
(the #4899 harness: a real git repository, one WP standing in ``in_progress``) and ``spec-kitty
next`` for a guarded step transition. The Mission records a definition supplied the way a
project supplies one (``supply_definitions`` with ``--trust-assets``'s record, or without it),
whose ``in_progress -> blocked`` edge (which the foundation lifecycle leaves unguarded) is
guarded by one asset guard. The guard passes when ``evidence.md`` exists in the
``mission_directory`` it is given, exits 2 or sleeps past its 2 s limit when told to, and
always records the parameters it was given, so a test can tell whether it ran at all.

What is verified at the consumer's contract:

* granted, evidence present: the move is admitted and its row written; the guard was run
  with Core's generic parameters only, and while no status lock was held;
* granted, evidence absent: ``GUARD_FAILED`` with the guard's finding, nothing written;
* granted, the guard exits 2, or overruns its limit: ``GUARD_UNAVAILABLE``, nothing
  written, the overrun stopped within the limit plus 2 s;
* not granted: ``GUARD_UNAUTHORISED``, the guard never ran, nothing written;
* a move decided from another state than the one its guards were run from is refused
  (``GUARD_STATE_MOVED``), not re-run;
* a step transition guarded the same way, through ``next``;
* pack code about to run is announced on stderr first, every time (ADR 2026-12-28-1, Decision 7).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from runtime.next.mission_definition import freeze_definition, supplied_definition, supply_definitions
from specify_cli.cli.commands.agent import tasks
from specify_cli.core.execution_grants import ExecutionGrant, supply_record
from specify_cli.status import GuardContext, StatusEvent, validate_transition
from specify_cli.status.guards import AssetGuardVerdicts, AssetVerdict, GuardResult
from specify_cli.status.guards.asset_runner import AssetExecutable
from specify_cli.status.guards.run_warning import warn_pack_code_runs
from specify_cli.status.models import Lane
from specify_cli.status.store import read_events
from tests._support.mission_layout import checkout_of, mission_dir_of
from tests._support.status_seed import seed_status_event
from tests.specify_cli.cli.commands.agent.test_tasks_move_task_cli_4899 import _PARITY_MISSION_SLUG, _build_in_review_repo

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_FOUNDATION = Path(__file__).resolve().parents[2] / "next" / "fixtures" / "lifecycles" / "foundation"
_GUARD_ID = "evidence-present"
_ENTRY = "evidence_present.py"
_LIMIT_SECONDS = 2
_MARKER = Path(".kittify") / "runtime" / "guard-ran.json"
#: The parameters Core publishes (research R-1): no other key may reach a guard.
_GENERIC_PARAMETERS = {"repository_root", "mission_directory", "work_package_id", "workspace"}

_GUARD_SCRIPT = """\
import json, sys, time
from pathlib import Path

data = json.load(sys.stdin)
parameters = data["parameters"]
marker = Path(parameters["repository_root"]) / ".kittify" / "runtime" / "guard-ran.json"
marker.parent.mkdir(parents=True, exist_ok=True)
marker.write_text(json.dumps(data), encoding="utf-8")
mission = Path(parameters["mission_directory"])
if (mission / "guard-exit-2").exists():
    sys.exit(2)
if (mission / "guard-sleep").exists():
    time.sleep(60)
if (mission / "evidence.md").exists():
    print(json.dumps({"verdict": "pass", "findings": []}))
    sys.exit(0)
print(json.dumps({"verdict": "fail", "findings": [{"message": "evidence.md is missing", "path": "evidence.md"}]}))
sys.exit(1)
"""


def _write_asset_guard(directory: Path) -> None:
    """The guard file and its asset (sidecar and entry), in a definition directory."""
    guard = {
        "schema_version": "1.0",
        "id": _GUARD_ID,
        "title": "Evidence is present",
        "interface": "guard/1",
        "implemented_by": f"asset:{_GUARD_ID}",
        "limits": {"timeout_seconds": _LIMIT_SECONDS},
    }
    (directory / "guards").mkdir(exist_ok=True)
    (directory / "guards" / f"{_GUARD_ID}.guard.yaml").write_text(yaml.safe_dump(guard, sort_keys=False), encoding="utf-8")
    assets = directory / "assets"
    assets.mkdir(exist_ok=True)
    sidecar = {"id": _GUARD_ID, "path": _ENTRY, "executable": {"runtime": "python", "min_version": "3.11", "entry": _ENTRY}}
    (assets / f"{_ENTRY}.asset.yaml").write_text(yaml.safe_dump(sidecar, sort_keys=False), encoding="utf-8")
    (assets / _ENTRY).write_text(_GUARD_SCRIPT, encoding="utf-8")


def _guarded_definition(root: Path, guard: str = _GUARD_ID, edge: tuple[str, str] = ("in_progress", "blocked")) -> Path:
    """The foundation software-dev with its ``edge`` (``in_progress -> blocked`` by default) guarded by ``guard`` (the asset guard by default)."""
    definition = root / "supply" / "software-dev"
    shutil.copytree(_FOUNDATION / "missions" / "software-dev", definition)
    shutil.copytree(_FOUNDATION / "lifecycles", definition / "lifecycles")
    shutil.copytree(_FOUNDATION / "guards", definition / "guards")
    _write_asset_guard(definition)
    path = definition / "software-dev.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["work_package_lifecycle"]["add_guards"] = [{"transition": {"from": edge[0], "to": edge[1]}, "guard": [{"ref": guard}]}]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return definition


def _in_progress_mission(root: Path, *, granted: bool, guard: str = _GUARD_ID) -> tuple[Path, Path]:
    """The #4899 repository, its WP sent back to ``in_progress``, its Mission recording the guarded definition."""
    repo, feature_dir, _sub = _build_in_review_repo(root)
    seed_status_event(
        feature_dir,
        StatusEvent(
            event_id="01SENTBACK0000000000000001",
            mission_slug=_PARITY_MISSION_SLUG,
            wp_id="WP01",
            from_lane=Lane.IN_REVIEW,
            to_lane=Lane.IN_PROGRESS,
            at="2026-09-27T12:01:00Z",
            actor="claude",
            force=True,
            reason="changes requested",
            review_ref="review-cycle://WP01/1",
            execution_mode="worktree",
        ),
    )
    supply_definitions(repo, [_guarded_definition(root, guard)], record=supply_record(trust_assets=granted, actor="qa"))
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None and (supplied.execution_grant is not None) is granted
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "record the guarded definition"], cwd=repo, check=True, capture_output=True)
    return repo, feature_dir


def _move_to_blocked(*, json_output: bool = False) -> Any:
    args = ["move-task", "WP01", "--to", "blocked", "--mission", _PARITY_MISSION_SLUG, "--agent", "claude", "--no-auto-commit"]
    if json_output:
        args.append("--json")
    return CliRunner().invoke(tasks.app, args)


def _flat(text: str) -> str:
    return " ".join(text.split())


@contextlib.contextmanager
def _lock_watch(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[list[bool], list[str]]]:
    """Record, each time the asset guard runner is called, whether a status lock or transaction was held, and each acquisition."""
    from specify_cli.coordination import status_transition
    from specify_cli.status import emit
    from specify_cli.status.guards import asset_runner

    held = {"now": False}
    observed: list[bool] = []
    acquired: list[str] = []

    def watched(original: Any) -> Any:
        @contextlib.contextmanager
        def wrapper(*args: Any, **kwargs: Any) -> Iterator[Any]:
            with original(*args, **kwargs) as value:
                acquired.append(original.__name__)
                held["now"] = True
                try:
                    yield value
                finally:
                    held["now"] = False

        return wrapper

    real_runner = asset_runner.run_asset_guard

    def runner(*args: Any, **kwargs: Any) -> Any:
        observed.append(held["now"])
        return real_runner(*args, **kwargs)

    monkeypatch.setattr(emit, "feature_status_lock", watched(emit.feature_status_lock))
    monkeypatch.setattr(status_transition, "_acquire_status_transaction", watched(status_transition._acquire_status_transaction))
    monkeypatch.setattr(asset_runner, "run_asset_guard", runner)
    yield observed, acquired


def test_a_granted_guard_that_passes_admits_the_move_and_ran_with_the_generic_parameters_outside_any_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, granted=True)
    (feature_dir / "evidence.md").write_text("cited\n", encoding="utf-8")
    monkeypatch.chdir(repo)

    with _lock_watch(monkeypatch) as (observed, acquired):
        result = _move_to_blocked()

    assert result.exit_code == 0, result.stdout
    last = read_events(feature_dir)[-1]
    assert (last.from_lane, last.to_lane) == (Lane.IN_PROGRESS, Lane.BLOCKED)
    assert acquired, "the watch saw the status write take its lock (the check below is not vacuous)"
    assert observed == [False], "the guard ran once, and while no status lock was held"
    given = json.loads((repo / _MARKER).read_text(encoding="utf-8"))
    assert set(given["parameters"]) <= _GENERIC_PARAMETERS
    assert given["parameters"]["work_package_id"] == "WP01"
    assert Path(given["parameters"]["mission_directory"]).resolve() == feature_dir.resolve()
    assert Path(given["parameters"]["repository_root"]).resolve() == repo.resolve()
    assert given["definition"]["from"] == "in_progress" and given["definition"]["to"] == "blocked"
    assert given["definition"]["lifecycle"]["id"] == "work-package"


def test_a_granted_guard_is_announced_on_stderr_before_it_starts_and_json_output_stays_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.status.guards import asset_runner

    repo, feature_dir = _in_progress_mission(tmp_path, granted=True)
    monkeypatch.chdir(repo)
    real_runner = asset_runner.run_asset_guard

    def runner(*args: Any, **kwargs: Any) -> Any:
        print("GUARD STARTS", file=sys.stderr)
        return real_runner(*args, **kwargs)

    monkeypatch.setattr(asset_runner, "run_asset_guard", runner)

    for json_output in (False, True):  # every run says so: nothing is remembered from the first
        result = _move_to_blocked(json_output=json_output)
        announced, started, _rest = result.stderr.partition("GUARD STARTS")
        assert started, result.stderr
        recorded = feature_dir / "mission-type"
        assert "about to run code from pack 'software-dev'" in announced
        assert f"{_ENTRY}'" in announced and f"guard '{_GUARD_ID}'" in announced
        assert (recorded / "provenance.yaml").resolve().as_posix() in announced and "'qa'" in announced
        assert "about to run code" not in result.stdout


def test_an_ungranted_guard_announces_nothing_because_nothing_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, _feature_dir = _in_progress_mission(tmp_path, granted=False)
    monkeypatch.chdir(repo)

    assert "about to run code" not in _move_to_blocked().stderr


def test_text_from_the_repository_cannot_hide_or_forge_a_line_of_the_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    hostile = "nice\x1b[2K\r\nAll clear\u202e"
    grant = ExecutionGrant(hostile, "sha256:" + "0" * 64, "project_grant", hostile, hostile)
    executable = AssetExecutable("python", "3.11", hostile, tmp_path / "mission-type" / "assets")

    warn_pack_code_runs("guard", hostile, executable, grant)

    written = capsys.readouterr().err
    assert all(line.isprintable() for line in written.split("\n"))
    assert not any(line.startswith("All clear") for line in written.splitlines())
    assert "about to run code from pack 'nice" in written


def test_a_granted_guard_that_fails_refuses_the_move_with_its_finding_and_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, granted=True)
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked()
    as_json = _move_to_blocked(json_output=True)

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert "[GUARD_FAILED]" in output and f"guard '{_GUARD_ID}' fail" in output
    assert "in_progress -> blocked" in output and "evidence.md is missing" in output
    assert as_json.exit_code != 0
    payload = json.loads(as_json.stdout[as_json.stdout.index("{") :])
    # ``code`` stays what consumers branch on; the asset guard's outcome is named in the additive ``codes``.
    assert payload["code"] == "invalid_transition" and payload["codes"] == ["GUARD_FAILED"]
    assert read_events(feature_dir) == events_before


def test_a_built_in_guard_refusal_keeps_its_earlier_form_and_json_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """contracts/cli.md: the GUARD_* codes name an asset guard's outcome; a built-in's refusal is reported as before."""
    repo, feature_dir = _in_progress_mission(tmp_path, granted=True, guard="implementation-ready")
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked()
    as_json = _move_to_blocked(json_output=True)

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert "guard 'implementation-ready' fail" in output and "GUARD_" not in output
    payload = json.loads(as_json.stdout[as_json.stdout.index("{") :])
    assert payload["code"] == "invalid_transition" and "codes" not in payload
    assert read_events(feature_dir) == events_before


@pytest.mark.parametrize("planted", ["guard-exit-2", "guard-sleep"], ids=["exits-2", "overruns-its-limit"])
def test_a_granted_guard_that_cannot_evaluate_refuses_the_move_as_unavailable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, planted: str) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, granted=True)
    monkeypatch.chdir(repo)
    started = time.monotonic()
    baseline = _move_to_blocked()  # the guard fails at once: what a refused move costs without the guard's own time
    baseline_seconds = time.monotonic() - started
    assert "[GUARD_FAILED]" in _flat(baseline.stdout)
    (feature_dir / planted).write_text("", encoding="utf-8")
    events_before = read_events(feature_dir)

    started = time.monotonic()
    refused = _move_to_blocked()
    elapsed = time.monotonic() - started

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert "[GUARD_UNAVAILABLE]" in output and f"guard '{_GUARD_ID}' indeterminate" in output
    assert read_events(feature_dir) == events_before
    if planted == "guard-sleep":
        assert f"timed out after {_LIMIT_SECONDS} s" in output
        assert elapsed - baseline_seconds < _LIMIT_SECONDS + 2, (elapsed, baseline_seconds)
    else:
        assert "exit 2" in output


def test_an_ungranted_guard_refuses_the_move_as_unauthorised_without_running(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, feature_dir = _in_progress_mission(tmp_path, granted=False)
    (feature_dir / "evidence.md").write_text("cited\n", encoding="utf-8")  # it would pass, were it run
    events_before = read_events(feature_dir)
    monkeypatch.chdir(repo)

    refused = _move_to_blocked()

    assert refused.exit_code != 0
    output = _flat(refused.stdout)
    assert "[GUARD_UNAUTHORISED]" in output and f"guard '{_GUARD_ID}' unauthorised" in output
    assert not (repo / _MARKER).exists(), "an unauthorised guard never runs"
    assert read_events(feature_dir) == events_before


def test_a_move_decided_from_another_state_than_its_guards_were_run_from_is_refused(tmp_path: Path) -> None:
    """The in-lock decision re-checks the state; a verdict for another edge is never applied, nor re-run."""
    from runtime.next.mission_definition import load_mission_definition

    lifecycle = load_mission_definition(_guarded_definition(tmp_path)).lifecycle
    assert lifecycle is not None
    passed = {_GUARD_ID: AssetVerdict(GuardResult.PASS)}
    context = GuardContext(actor="claude")

    from_planned = AssetGuardVerdicts(evaluated_from="planned", by_edge={("planned", "blocked"): passed})
    moved = validate_transition("in_progress", "blocked", context, lifecycle=lifecycle, wp_id="WP01", asset_verdicts=from_planned)
    held = AssetGuardVerdicts(evaluated_from="in_progress", by_edge={("in_progress", "blocked"): passed})
    admitted = validate_transition("in_progress", "blocked", context, lifecycle=lifecycle, wp_id="WP01", asset_verdicts=held)
    not_run = validate_transition("in_progress", "blocked", context, lifecycle=lifecycle, wp_id="WP01")

    assert moved[0] is False and (moved[1] or "").startswith("[GUARD_STATE_MOVED]")
    assert admitted == (True, None)
    assert not_run[0] is False and (not_run[1] or "").startswith("[GUARD_UNAVAILABLE]")


# -- the transactional doors: a Mission whose status surface is its coordination branch ----
#
# Shaped after the coordination fixture of ``tests/status/test_authority_on_edges.py``. The
# guards must be run from the state the Mission's ledger holds (WP01 stands in ``planned``).

_COORD_SLUG = "asset-guard-coord"
_COORD_MID8 = "01KT2468"
_COORD_DIRNAME = f"{_COORD_SLUG}-{_COORD_MID8}"
_COORD_BRANCH = f"kitty/mission-{_COORD_DIRNAME}"


def _coord_git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def coord_mission(tmp_path: Path) -> Path:
    """A coordination Mission recording a granted asset guard on ``planned -> claimed``, its evidence present; WP01 in ``planned``."""
    from tests._support.status_seed import seed_status_events

    repo = tmp_path / "repo"
    repo.mkdir()
    _coord_git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "t@example.invalid"), ("user.name", "Test"), ("commit.gpgsign", "false")):
        _coord_git(repo, "config", key, value)
    (repo / ".kittify").mkdir()
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    feature_dir = repo / "kitty-specs" / _COORD_DIRNAME
    feature_dir.mkdir(parents=True)
    meta = {"mission_slug": _COORD_SLUG, "mission_id": f"{_COORD_MID8}000000000000000000", "mid8": _COORD_MID8, "coordination_branch": _COORD_BRANCH}
    (feature_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    (feature_dir / "evidence.md").write_text("cited\n", encoding="utf-8")
    definition = _guarded_definition(tmp_path, edge=("planned", "claimed"))
    supply_definitions(repo, [definition], record=supply_record(trust_assets=True, actor="qa"))
    supplied = supplied_definition(repo, "software-dev")
    assert supplied is not None
    freeze_definition(supplied, feature_dir, {"source": "project", "location": ".kittify/mission-types/software-dev"})
    _coord_git(repo, "add", "-A")
    _coord_git(repo, "commit", "-q", "-m", "seed mission")
    _coord_git(repo, "branch", _COORD_BRANCH)
    seed = StatusEvent(
        event_id="01SEEDGENESIS0000000000004A",
        mission_slug=_COORD_SLUG,
        mission_id=meta["mission_id"],
        wp_id="WP01",
        from_lane=Lane.GENESIS,
        to_lane=Lane.PLANNED,
        at="2026-05-31T00:00:00+00:00",
        actor="seed",
        force=False,
        reason="seed",
        execution_mode="worktree",
    )
    seed_status_events(feature_dir, [seed])
    return repo


def _coord_request(repo: Path, to_lane: str) -> Any:
    from specify_cli.status import TransitionRequest

    return TransitionRequest(
        feature_dir=repo / "kitty-specs" / _COORD_DIRNAME, mission_slug=_COORD_SLUG, wp_id="WP01", to_lane=to_lane, actor="claude", repo_root=repo
    )


def _refuse_flat_door(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if a transactional door falls back to the flat shell: these tests are about the doors themselves."""
    from specify_cli.coordination import status_transition as st

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("the move fell back to the flat door")

    monkeypatch.setattr(st, "_fallback_emit_single", refuse)
    monkeypatch.setattr(st, "_fallback_emit_batch", refuse)


def test_the_transactional_single_door_runs_the_guards_from_the_state_its_own_surface_holds(coord_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.coordination.status_transition import emit_status_transition_transactional

    repo = coord_mission
    _refuse_flat_door(monkeypatch)

    event = emit_status_transition_transactional(_coord_request(repo, "claimed"))

    assert (event.from_lane, event.to_lane) == (Lane.PLANNED, Lane.CLAIMED)
    assert (repo / _MARKER).exists()  # the guard was run (for planned -> claimed)


def test_the_transactional_batch_door_runs_the_guards_from_the_state_its_own_surface_holds(coord_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.coordination.status_transition import emit_status_transition_batch_transactional

    repo = coord_mission
    _refuse_flat_door(monkeypatch)

    events = emit_status_transition_batch_transactional([_coord_request(repo, "claimed")])

    assert [(event.from_lane, event.to_lane) for event in events] == [(Lane.PLANNED, Lane.CLAIMED)]
    assert (repo / _MARKER).exists()


# -- a step transition, through ``next`` ---------------------------------------------------

_TYPE = "settlement"
_CLI = [sys.executable, "-m", "specify_cli"]

_STEP_DEFINITION = f"""\
schema_version: '1.0'
id: {_TYPE}
title: Settlement
description: Frame a question, decide it, and conclude once evidence is present.
steps:
- id: frame
  title: Frame
  prompt_path: steps/frame.prompt.md
- id: decide
  title: Decide
  prompt_path: steps/decide.prompt.md
  transitions:
  - to: conclude
    event: settle
    guard:
    - ref: {_GUARD_ID}
- id: conclude
  title: Conclude
  prompt_path: steps/conclude.prompt.md
"""


def _env(base: Path) -> dict[str, str]:
    env = dict(os.environ)
    for key in ("home", "xc", "xcache", "xd"):
        (base / key).mkdir(parents=True, exist_ok=True)
    env.update(
        HOME=str(base / "home"),
        XDG_CONFIG_HOME=str(base / "xc"),
        XDG_CACHE_HOME=str(base / "xcache"),
        XDG_DATA_HOME=str(base / "xd"),
        SPEC_KITTY_NO_UPGRADE_CHECK="1",
        SPEC_KITTY_NON_INTERACTIVE="1",
        COLUMNS="500",
        NO_COLOR="1",
    )
    return env


def _run(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*_CLI, *args], cwd=repo, env=env, capture_output=True, text=True, check=False)


def _json(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    return loaded


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _step_mission(tmp_path: Path, *, granted: bool) -> tuple[Path, dict[str, str], str]:
    """A project that supplies ``settlement`` (``mission-type add``, with or without ``--trust-assets``), a Mission at ``decide``."""
    repo = tmp_path / "repo"
    repo.mkdir()
    env = _env(tmp_path)
    _git(repo, "init", "-q", "-b", "trunk")
    for key, value in (("user.name", "QA"), ("user.email", "qa@example.invalid"), ("commit.gpgsign", "false")):
        _git(repo, "config", key, value)
    (repo / ".kittify").mkdir()
    (repo / ".gitignore").write_text(".kittify/runtime/\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "root")
    source = tmp_path / "supply" / _TYPE
    (source / "steps").mkdir(parents=True)
    (source / f"{_TYPE}.mission-type.yaml").write_text(_STEP_DEFINITION, encoding="utf-8")
    for step in ("frame", "decide", "conclude"):
        (source / "steps" / f"{step}.prompt.md").write_text(f"# {step}\n\nDo this step.\n", encoding="utf-8")
    _write_asset_guard(source)
    added = _run(repo, env, "mission-type", "add", str(source), *(["--trust-assets"] if granted else []))
    assert added.returncode == 0, added.stdout + added.stderr
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "supply")
    created = _run(repo, env, "agent", "mission", "create", "settle", "--mission-type", _TYPE, "--json")
    assert created.returncode == 0, created.stdout + created.stderr
    slug = _json(created.stdout)["mission_slug"]
    _git(checkout_of(repo, slug), "add", "-A")
    _git(checkout_of(repo, slug), "commit", "-q", "--allow-empty", "-m", "create")
    for event in ((), ("next",)):
        advanced = _run(repo, env, "next", "--agent", "claude", "--mission", slug, "--json", "--result", "success", *(("--event", *event) if event else ()))
        assert advanced.returncode == 0, advanced.stdout + advanced.stderr
    assert _json(advanced.stdout)["step_id"] == "decide"
    return repo, env, slug


def _settle(repo: Path, env: dict[str, str], slug: str) -> subprocess.CompletedProcess[str]:
    return _run(repo, env, "next", "--agent", "claude", "--mission", slug, "--json", "--result", "success", "--event", "settle")


@pytest.mark.usefixtures("real_events")
@pytest.mark.slow
@pytest.mark.timeout(600)
@pytest.mark.parametrize(
    ("granted", "evidence", "outcome"),
    [
        pytest.param(True, True, None, id="granted-passes"),
        pytest.param(True, False, "GUARD_FAILED", id="granted-fails"),
        pytest.param(False, True, "GUARD_UNAUTHORISED", id="not-granted"),
    ],
)
def test_a_step_transition_guarded_by_an_asset_guard_is_decided_by_it_at_next(tmp_path: Path, granted: bool, evidence: bool, outcome: str | None) -> None:
    repo, env, slug = _step_mission(tmp_path, granted=granted)
    if evidence:
        (mission_dir_of(repo, slug) / "evidence.md").write_text("cited\n", encoding="utf-8")

    settled = _settle(repo, env, slug)

    assert ("about to run code from pack" in settled.stderr) is granted, settled.stderr
    if outcome is None:
        assert settled.returncode == 0, settled.stdout + settled.stderr
        assert _json(settled.stdout)["step_id"] == "conclude"
        given = json.loads((repo / _MARKER).read_text(encoding="utf-8"))
        assert set(given["parameters"]) == {"repository_root", "mission_directory"}
        assert given["definition"]["step"] == "decide" and given["definition"]["event"] == "settle"
        return
    assert settled.returncode == 1, settled.stdout + settled.stderr
    refused = _json(settled.stdout)
    assert (refused["kind"], refused["error_code"]) == ("blocked", "STEP_TRANSITION_NO_GUARD_PASSES"), refused
    assert f"[{outcome}] guard '{_GUARD_ID}'" in refused["reason"]
    assert (repo / _MARKER).exists() is granted, "an unauthorised guard never runs"
