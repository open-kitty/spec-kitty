"""Step guards follow the steps a recorded definition declares (FR-014, WP07).

Operator rulings, 20 December 2026: "Key guards on step ids" and "Declared
blocking outputs". A guard applies because the Mission's definition declares its
step, never because of the Mission Type id; a step with no guard of its own
checks the blocking outputs its definition declares for it and passes when there
are none.

On the base revision (09c76ee62f) the guards were looked up by Mission Type id
(``runtime_bridge_cores._GUARD_TABLES``): research and documentation refused any
step without a guard ("No guard registered for research action: accept"), a
supplied type with a new id got none of software-dev's guards, and software-dev
passed any unguarded step whatever it declared.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from runtime.next.runtime_bridge_cores import evaluate_guards
from runtime.next.runtime_bridge_io import gather_artifact_presence
from tests._support.mission_definition import pinned_as, record_mission_type, write_definition

pytestmark = [pytest.mark.unit]

_SOFTWARE_DEV_STEPS = ("discovery", "specify", "plan", "tasks", "tasks_outline", "tasks-outline", "tasks_packages", "tasks_finalize", "accept", "charter")


def _mission(tmp_path: Path, name: str, mission_type: str, *, source: Path | None = None) -> Path:
    feature_dir = tmp_path / name / "kitty-specs" / f"{name}-mission"
    feature_dir.mkdir(parents=True)
    record_mission_type(feature_dir, mission_type, source=source)
    return feature_dir


def _guards(feature_dir: Path, mission_type: str, step_id: str) -> list[str]:
    return evaluate_guards(gather_artifact_presence(feature_dir, mission_family=mission_type, step_id=step_id))


@pytest.mark.parametrize(
    ("mission_type", "step_id"),
    [("research", "accept"), ("research", "retrospect"), ("documentation", "retrospect"), ("documentation", "accept")],
)
def test_a_step_without_a_guard_or_declared_blocking_outputs_is_not_refused(tmp_path: Path, mission_type: str, step_id: str) -> None:
    feature_dir = _mission(tmp_path, mission_type, mission_type)

    assert _guards(feature_dir, mission_type, step_id) == []


def _with_blocking_output(directory: Path) -> Path:
    write_definition(directory, "acme-review", ("draft", "check"))
    path = directory / "acme-review.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["steps"][1]["expected_output_artifacts"] = [
        {"artifact_key": "evidence.check", "artifact_class": "evidence", "path_pattern": "check-report.md", "blocking": True}
    ]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return directory


def test_a_step_without_a_guard_is_refused_until_its_declared_blocking_output_exists(tmp_path: Path) -> None:
    feature_dir = _mission(tmp_path, "acme", "acme-review", source=_with_blocking_output(tmp_path / "definitions" / "acme-review"))

    assert _guards(feature_dir, "acme-review", "check") == ["Required artifact missing: check-report.md"]
    assert _guards(feature_dir, "acme-review", "draft") == []  # declares no blocking output

    (feature_dir / "check-report.md").write_text("# checked\n", encoding="utf-8")
    assert _guards(feature_dir, "acme-review", "check") == []


@pytest.mark.parametrize("step_id", _SOFTWARE_DEV_STEPS)
def test_a_new_id_declaring_software_devs_steps_gets_identical_guards(tmp_path: Path, step_id: str) -> None:
    software_dev = _mission(tmp_path, "sd", "software-dev")
    new_id = _mission(tmp_path, "new", "my-dev", source=pinned_as(tmp_path / "definitions" / "my-dev", "software-dev", as_id="my-dev"))

    assert _guards(new_id, "my-dev", step_id) == _guards(software_dev, "software-dev", step_id)


def test_software_devs_own_guards_are_unchanged(tmp_path: Path) -> None:
    feature_dir = _mission(tmp_path, "sd", "software-dev")

    assert _guards(feature_dir, "software-dev", "specify") == ["Required artifact missing: spec.md"]
    assert _guards(feature_dir, "software-dev", "plan") == ["Required artifact missing: plan.md"]
    assert _guards(feature_dir, "software-dev", "tasks_outline") == ["Required artifact missing: wps.yaml"]


def test_a_hyphenated_step_id_names_the_same_guard_as_the_underscored_one(tmp_path: Path) -> None:
    feature_dir = _mission(tmp_path, "sd", "software-dev")

    for hyphenated in ("tasks-outline", "tasks-packages", "tasks-finalize"):
        underscored = hyphenated.replace("-", "_")
        assert _guards(feature_dir, "software-dev", hyphenated) == _guards(feature_dir, "software-dev", underscored) != []
