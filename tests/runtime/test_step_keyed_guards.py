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

import dataclasses
from pathlib import Path

import pytest
import yaml

from runtime.next.runtime_bridge_cores import GUARD_COVERS, evaluate_guards, guard_step_key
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


def _wp_driven(feature_dir: Path, mission_type: str, step_id: str) -> list[str]:
    """``implement``/``review`` of a run that declares the work-package steps, all WPs ready."""
    snapshot = gather_artifact_presence(feature_dir, mission_family=mission_type, step_id=step_id)
    return evaluate_guards(dataclasses.replace(snapshot, wp_driven=True, wp_advance_ready=True))


def test_declared_blocking_outputs_of_a_work_package_review_are_checked(tmp_path: Path) -> None:
    """Review cycle 1, finding 2: a step's own guard and its declared blocking outputs both
    apply. The pinned qa ``review`` declares two blocking outputs; with every work package
    approved it still waits for them (as on the base revision), then passes."""
    feature_dir = _mission(tmp_path, "qa", "qa")

    assert _wp_driven(feature_dir, "qa", "review") == [
        "Required artifact missing: qa-traceability.yaml",
        "Required artifact missing: test-report.md",
    ]

    (feature_dir / "qa-traceability.yaml").write_text("trace: []\n", encoding="utf-8")
    (feature_dir / "test-report.md").write_text("# Tests\n", encoding="utf-8")
    assert _wp_driven(feature_dir, "qa", "review") == []


_PINNED_SOFTWARE_DEV_STEPS = (
    "discovery",
    "specify",
    "plan",
    "tasks",
    "analyze",
    "implement",
    "review",
    "accept",
    "charter",
    "tasks-finalize",
    "tasks-outline",
    "tasks-packages",
    "retrospect",
)


@pytest.mark.parametrize("step_id", _PINNED_SOFTWARE_DEV_STEPS)
def test_software_devs_declared_outputs_add_nothing_its_guards_do_not_already_check(tmp_path: Path, step_id: str) -> None:
    """Every blocking output the pinned software-dev declares is one its step's own guard
    already checks, so the additive declared-outputs check changes no software-dev result."""
    feature_dir = _mission(tmp_path, "sd", "software-dev")
    snapshot = gather_artifact_presence(feature_dir, mission_family="software-dev", step_id=step_id)

    assert snapshot.blocking_artifact_names is not None
    assert snapshot.blocking_artifact_names <= GUARD_COVERS.get(guard_step_key(step_id), frozenset()), step_id
