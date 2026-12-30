"""Consolidation executes the ``land`` action of the edges it traverses (Charter ADR-0096; Operator ruling, 28 Dec 2026).

The Mission records the pinned Open Packs software-dev, whose ``approved -> done`` edge
carries ``executor_action: land``. Consolidation is the incorporation boundary: each
Work Package's move along that edge is taken by the one incorporation the run performed,
and every landing fact names it (one landing, not several). Outside consolidation the
same edge is refused (``tests/status/test_transition_action_execution.py``).

Driven through ``spec-kitty consolidate`` on a commit-to-target ``single_branch`` Mission
(the shared ``single_branch_window_support`` harness), in-process.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from specify_cli.status import read_status_events, resolve_status_read
from tests._meta_write_support import record_fixture_acceptance
from tests._support.status_seed import recorded_facts
from tests.consolidation.characterization_support import _ensure_bootstrapped_home
from tests.consolidation.test_commit_to_target_stamp_characterization import consolidate
from tests.integration.single_branch_window_support import TARGET, Mission, build_and_approve, build_template, cli_env, tip

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo]


@pytest.fixture
def mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mission:
    source, slug = build_template(tmp_path / "template", commit_to_target=True)
    repo = tmp_path / "repo"
    shutil.copytree(source, repo, symlinks=True)
    monkeypatch.chdir(repo)
    for key, value in cli_env(tmp_path).items():
        if key.startswith(("HOME", "XDG_", "SPEC_KITTY_")):
            monkeypatch.setenv(key, value)
    for leaked in ("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "SPEC_KITTY_NO_NAG", "SPEC_KITTY_NON_INTERACTIVE"):
        monkeypatch.delenv(leaked, raising=False)
    _ensure_bootstrapped_home(tmp_path / "home")
    return Mission(repo, slug, tmp_path)


def test_one_consolidation_executes_every_land_action_it_traverses_as_one_incorporation(mission: Mission) -> None:
    build_and_approve(mission, "WP01")
    build_and_approve(mission, "WP02")

    rc, out = consolidate(mission)

    assert rc == 0, out
    events = read_status_events(resolve_status_read(mission.repo, mission.slug))
    landed = {event.wp_id: event for event in events if str(event.to_lane) == "done"}
    assert set(landed) == {"WP01", "WP02"}, out
    feature_dir = mission.repo / "kitty-specs" / mission.slug
    landings = {fact.pop("wp_id"): fact for fact in recorded_facts(feature_dir, "landing")}
    assert set(landings) == {"WP01", "WP02"}
    assert landings["WP01"] == landings["WP02"], "several land actions executed through one incorporation are one landing"
    assert landings["WP01"]["target"] == TARGET
    outcomes = {fact["wp_id"]: fact for fact in recorded_facts(feature_dir, "progression_outcome")}
    for wp_id, event in landed.items():
        assert str(event.from_lane) == "approved", wp_id
        assert (outcomes[wp_id]["result"], outcomes[wp_id]["lane_event_id"]) == ("taken", event.event_id)
        assert outcomes[wp_id]["attempt_id"] == landings[wp_id]["consolidation_id"]
    revision = landings["WP01"]["content_revision"]
    on_target = subprocess.run(["git", "merge-base", "--is-ancestor", revision, TARGET], cwd=mission.repo, check=False).returncode == 0
    assert on_target, f"the incorporated revision {revision} is on {TARGET} ({tip(mission, TARGET)})"


_LAND_ALONE = [{"executor_action": "land"}]


def _emit_before_land(transitions: list[dict[str, Any]]) -> None:
    (landing,) = [transition for transition in transitions if transition.get("on_transition") == _LAND_ALONE]
    landing["on_transition"] = [{"emit": {"namespace": "com.acme", "type": "work.landed.v1"}}, *_LAND_ALONE]


def _emit_a_joined_identifier_after_land(transitions: list[dict[str, Any]]) -> None:
    (landing,) = [transition for transition in transitions if transition.get("on_transition") == _LAND_ALONE]
    landing["on_transition"] = [*_LAND_ALONE, {"emit": "com.acme.work.landed.v1"}]


def _emit_instead_of_land(transitions: list[dict[str, Any]]) -> None:
    (landing,) = [transition for transition in transitions if transition.get("on_transition") == _LAND_ALONE]
    landing["on_transition"] = [{"emit": "com.acme.work.completed.v1"}]


def _land_on_two_edges(transitions: list[dict[str, Any]]) -> None:
    (blocking,) = [transition for transition in transitions if transition["to"] == "blocked"]
    blocking["on_transition"] = _LAND_ALONE


def _land_into_another_state(transitions: list[dict[str, Any]]) -> None:
    (landing,) = [transition for transition in transitions if transition.get("on_transition") == _LAND_ALONE]
    del landing["on_transition"]
    _land_on_two_edges(transitions)


@pytest.mark.parametrize(
    ("redefine", "named"),
    [
        (_emit_before_land, "List land first"),
        (_emit_a_joined_identifier_after_land, "com.acme.work.landed.v1"),
        (_land_on_two_edges, "more than one transition"),
    ],
)
def test_a_land_edge_this_core_cannot_complete_is_refused_before_anything_lands(
    mission: Mission, tmp_path: Path, redefine: Callable[[list[dict[str, Any]]], None], named: str
) -> None:
    build_and_approve(mission, "WP01")
    build_and_approve(mission, "WP02")
    _redefine_transitions(mission, tmp_path, redefine)
    record_fixture_acceptance(mission.repo, mission.slug)  # what `consolidate` below records first, committed on the target
    target_before = tip(mission, TARGET)

    rc, out = consolidate(mission)

    assert rc != 0, out
    flat = " ".join(out.split())
    assert "TRANSITION_ACTION_NOT_EXECUTABLE" in flat and named in flat, out
    assert "Nothing was consolidated" in flat and "Recording merged work packages" not in out, "refused before the landing, not rolled back after it"
    assert tip(mission, TARGET) == target_before, "nothing landed"
    events = read_status_events(resolve_status_read(mission.repo, mission.slug))
    assert not [event for event in events if str(event.to_lane) == "done"], out


def test_a_lifecycle_that_declares_no_land_is_refused_before_anything_lands(mission: Mission, tmp_path: Path) -> None:
    """Incorporation needs ``land`` (Operator ruling, 30 Dec 2026): nothing else says how accepted work is incorporated."""
    build_and_approve(mission, "WP01")
    build_and_approve(mission, "WP02")
    _redefine_transitions(mission, tmp_path, _emit_instead_of_land)
    record_fixture_acceptance(mission.repo, mission.slug)
    target_before = tip(mission, TARGET)

    rc, out = consolidate(mission)

    assert rc != 0, out
    assert "LANDING_NOT_DECLARED" in out, out
    assert tip(mission, TARGET) == target_before, "nothing landed"


def test_a_land_edge_may_enter_any_state(mission: Mission, tmp_path: Path) -> None:
    """The author names the state a landing enters; no state name decides that a work package landed."""
    build_and_approve(mission, "WP01")
    build_and_approve(mission, "WP02")
    _redefine_transitions(mission, tmp_path, _land_into_another_state)
    record_fixture_acceptance(mission.repo, mission.slug)

    rc, out = consolidate(mission)

    assert rc == 0, out
    events = read_status_events(resolve_status_read(mission.repo, mission.slug))
    last = {event.wp_id: str(event.to_lane) for event in events}
    assert last == {"WP01": "blocked", "WP02": "blocked"}, out
    assert {fact["wp_id"] for fact in recorded_facts(mission.repo / "kitty-specs" / mission.slug, "landing")} == {"WP01", "WP02"}


def _redefine_transitions(m: Mission, scratch: Path, redefine: Callable[[list[dict[str, Any]]], None]) -> None:
    """Re-record the Mission's definition with its lifecycle's transitions changed by *redefine*, and commit it."""
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, freeze_definition, load_mission_definition

    recorded = m.repo / "kitty-specs" / m.slug / FROZEN_DEFINITION_DIRNAME
    copy = scratch / "redefined" / "software-dev"
    shutil.copytree(recorded, copy)
    lifecycle_path = next((copy / "lifecycles").glob("*.lifecycle.yaml"))
    lifecycle = yaml.safe_load(lifecycle_path.read_text(encoding="utf-8"))
    redefine(lifecycle["transitions"])
    lifecycle_path.write_text(yaml.safe_dump(lifecycle, sort_keys=False), encoding="utf-8")
    provenance = yaml.safe_load((copy / "provenance.yaml").read_text(encoding="utf-8"))
    (copy / "provenance.yaml").unlink()
    shutil.rmtree(recorded)
    freeze_definition(load_mission_definition(copy), recorded.parent, {k: v for k, v in provenance.items() if k not in ("id", "sha256")})
    subprocess.run(["git", "add", "-A"], cwd=m.repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", "redefine the lifecycle", "--no-verify"], cwd=m.repo, check=True, capture_output=True)
