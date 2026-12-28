"""Consolidation executes the ``land`` action of the edges it traverses (Charter ADR-0096; Operator ruling, 28 Dec 2026).

The Mission records the pinned Open Packs software-dev, whose ``approved -> done`` edge
carries ``executor_action: land``. Consolidation is the incorporation boundary: each
Work Package's move along that edge is taken by the one incorporation the run performed,
and every land outcome names it (one landing, not several). Outside consolidation the
same edge is refused (``tests/status/test_transition_action_execution.py``).

Driven through ``spec-kitty consolidate`` on a commit-to-target ``single_branch`` Mission
(the shared ``single_branch_window_support`` harness), in-process.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from specify_cli.status import read_status_events, resolve_status_read
from specify_cli.status.transition_action_executor import ACTIONS_RECORD_KEY
from tests.consolidation.characterization_support import _ensure_bootstrapped_home
from tests.consolidation.test_commit_to_target_stamp_characterization import consolidate
from tests.integration.single_branch_window_support import TARGET, Mission, build_and_approve, build_template, cli_env, tip

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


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
    incorporations = []
    for wp_id, event in landed.items():
        assert str(event.from_lane) == "approved", wp_id
        (outcome,) = (event.policy_metadata or {})[ACTIONS_RECORD_KEY]
        assert (outcome["kind"], outcome["operand"], outcome["result"]) == ("executor_action", "land", "succeeded"), wp_id
        incorporations.append(outcome["incorporation"])
    assert incorporations[0] == incorporations[1], "several land actions executed through one incorporation are one landing"
    assert incorporations[0]["target"] == TARGET
    revision = incorporations[0]["content_revision"]
    on_target = subprocess.run(["git", "merge-base", "--is-ancestor", revision, TARGET], cwd=mission.repo, check=False).returncode == 0
    assert on_target, f"the incorporated revision {revision} is on {TARGET} ({tip(mission, TARGET)})"
