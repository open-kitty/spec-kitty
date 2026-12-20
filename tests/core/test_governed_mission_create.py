"""A governed project creates a Mission from the definition its Charter supplies.

The create runs for real in a temporary repository; only the Charter client is the
test double of ``test_charter_provider`` (the client is consumed, not owned). What
is verified is the success path end to end inside Core: the Mission runs from the
definition Charter supplied, and records where it came from at the revision it was
read at.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from mission_runtime import MissionTopology
from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, PROVENANCE_FILE, frozen_definition
from specify_cli.core import charter_provider as cp
from specify_cli.core.governance_provider import POINTER_PATH
from specify_cli.core.mission_creation import create_mission_core
from tests.core.test_charter_provider import _install, _Service

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


@pytest.fixture
def governed_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    (repo / ".kittify" / "charter").mkdir(parents=True)
    (repo / "kitty-specs").mkdir()
    (repo / POINTER_PATH).write_text(json.dumps({"activation_id": "proj", "revision": "r1"}), encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "qa@example.invalid")
    _git(repo, "config", "user.name", "QA")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "govern through Charter")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    return repo


def test_a_governed_create_runs_from_and_records_the_supplied_definition(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Service())

    created = create_mission_core(
        governed_repo,
        "demo",
        mission="checks",
        topology=MissionTopology.SINGLE_BRANCH,
        friendly_name="Demo",
        purpose_tldr="Deliver the demo cleanly for the team.",
        purpose_context="This mission delivers the demo so product and engineering share one clear outcome.",
    )

    definition = frozen_definition(created.feature_dir)
    assert definition is not None
    assert [step.id for step in definition.steps] == ["specify", "plan"]
    assert definition.step("plan") is not None and definition.step("plan").prompt == "PROMPT-plan"
    recorded = yaml.safe_load((created.feature_dir / FROZEN_DEFINITION_DIRNAME / PROVENANCE_FILE).read_text(encoding="utf-8"))
    assert recorded == {
        "id": "checks",
        "sha256": definition.digest,
        "source": "charter",
        "activation": "proj",
        "revision": "sha256:listed",
        "governance_fingerprint": "fp-listed",
        "source_fingerprint": "sha256:source",
        "pack": "foundation",
    }
    assert (created.feature_dir / "spec.md").read_text(encoding="utf-8") == "# Spec\n"
