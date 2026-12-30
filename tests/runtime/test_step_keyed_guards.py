"""A step's guards are what its recorded definition declares for it (FR-014, #8447, #8712).

``runtime_bridge_cores.evaluate_guards`` checks the step's ``completes_when`` over the
work packages and its blocking outputs, and nothing else: neither the step's id nor the
Mission Type's adds or removes a check. The same step under another name, or in another
Mission Type, is guarded the same way.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
import yaml

from runtime.next.runtime_bridge_cores import evaluate_guards
from runtime.next.runtime_bridge_io import gather_artifact_presence
from tests._support.mission_definition import pinned_as, record_mission_type, write_definition

pytestmark = [pytest.mark.unit]

_SOFTWARE_DEV_STEPS = ("discovery", "specify", "plan", "tasks", "analyze", "tasks-outline", "tasks-packages", "tasks-finalize", "accept", "charter")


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


def test_software_devs_steps_are_guarded_by_their_declared_outputs(tmp_path: Path) -> None:
    feature_dir = _mission(tmp_path, "sd", "software-dev")

    assert _guards(feature_dir, "software-dev", "specify") == ["Required artifact missing: spec.md"]
    assert _guards(feature_dir, "software-dev", "plan") == ["Required artifact missing: plan.md"]
    assert _guards(feature_dir, "software-dev", "tasks") == ["Required artifact missing: tasks.md", "Required artifact missing: tasks/WP*.md"]


@pytest.mark.parametrize("step_id", ["analyze", "tasks", "tasks_outline", "tasks-packages", "tasks_finalize", "implement", "review"])
def test_no_step_name_carries_a_check_of_its_own(tmp_path: Path, step_id: str) -> None:
    """A Mission Type may give its own step any of the names Core once checked by name; it declares nothing here, so nothing is checked."""
    source = write_definition(tmp_path / "definitions" / "acme-review", "acme-review", (step_id, "check"))
    feature_dir = _mission(tmp_path, "acme", "acme-review", source=source)

    assert _guards(feature_dir, "acme-review", step_id) == []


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


def test_research_gathering_passes_once_the_declared_source_register_exists(tmp_path: Path) -> None:
    """WP07 review cycle 2: the gathering guard checked a fixed ``source-register.csv`` that
    no recorded definition declares, so a research Mission recorded from the pinned
    definition could never pass gathering (it passed on base 09c76ee62f, whose packaged
    manifest named ``source-register.csv``). The register is now checked at the path the
    definition declares, ``research/source-register.csv``."""
    feature_dir = _mission(tmp_path, "research", "research")

    def _gathering() -> list[str]:
        snapshot = gather_artifact_presence(feature_dir, mission_family="research", step_id="gathering")
        return evaluate_guards(snapshot)

    assert _gathering() == ["Required artifact missing: research/source-register.csv"]
    (feature_dir / "research").mkdir(exist_ok=True)
    (feature_dir / "research" / "source-register.csv").write_text("id,url\n", encoding="utf-8")
    assert _gathering() == []
