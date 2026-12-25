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
from runtime.next.lifecycle_definition import LifecycleNotRecordableError
from runtime.next.mission_definition import MissionDefinitionIdMismatchError
from tests.core.test_charter_provider import _authored, _install, _lifecycle, _served_foundation, _Service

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


_CREATE = {
    "mission": "checks",
    "topology": MissionTopology.SINGLE_BRANCH,
    "friendly_name": "Demo",
    "purpose_tldr": "Deliver the demo cleanly for the team.",
    "purpose_context": "This mission delivers the demo so product and engineering share one clear outcome.",
}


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


def test_the_mission_runs_the_step_transitions_charter_put_in_force(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # #8524: the back-edge Charter serves is in the Mission's frozen copy, not dropped to a straight line.
    _install(monkeypatch, _Service(transitions={"plan": [_authored("specify", "more_evidence"), _authored("end")]}))

    created = create_mission_core(governed_repo, "demo", **_CREATE)

    definition = frozen_definition(created.feature_dir)
    assert definition is not None
    assert [(t.to, t.event) for t in definition.transitions_from("plan")] == [("specify", "more_evidence"), ("end", None)]


def test_a_served_lifecycle_core_cannot_record_refuses_the_create_by_name(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # FR-002, C-005: research-inquiry's states are outside what Events 12 records. The create refuses by name,
    # as for a locally supplied copy, and records no Mission that would run without its lifecycle.
    _install(monkeypatch, _Service(lifecycle=_lifecycle()))

    with pytest.raises(LifecycleNotRecordableError, match="'proposed'"):
        create_mission_core(governed_repo, "demo", **_CREATE)

    assert list((governed_repo / "kitty-specs").iterdir()) == []


def test_a_served_foundation_lifecycle_is_recorded_in_the_mission(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # FR-001: the Mission's frozen copy is self-contained, and its provenance names the pack the lifecycle came from.
    _install(monkeypatch, _Service(**_served_foundation()))

    created = create_mission_core(governed_repo, "demo", **_CREATE)

    definition = frozen_definition(created.feature_dir)
    assert definition is not None and definition.lifecycle is not None
    assert (definition.lifecycle.id, definition.lifecycle.initial) == ("work-package", "planned")
    frozen = created.feature_dir / FROZEN_DEFINITION_DIRNAME
    assert (frozen / "lifecycles" / "work-package.lifecycle.yaml").is_file()
    assert yaml.safe_load((frozen / PROVENANCE_FILE).read_text(encoding="utf-8"))["lifecycle_pack"] == "foundation"


def test_a_definition_served_under_another_id_refuses_the_create(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Afterimage R1, through the one governed-definition read (#8541): the Mission would record
    # the type it asked for while running another type's definition.
    _install(monkeypatch, _Service(served_id="research"))

    with pytest.raises(MissionDefinitionIdMismatchError, match="'research' for 'checks'"):
        create_mission_core(governed_repo, "demo", **_CREATE)

    assert list((governed_repo / "kitty-specs").iterdir()) == []
