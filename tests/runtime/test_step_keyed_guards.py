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

from runtime.next.runtime_bridge_cores import GUARD_COVERS, evaluate_guards
from runtime.next.runtime_bridge_io import ArtifactPresenceSnapshot, gather_artifact_presence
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


_ALL_PRESENT = frozenset(
    {
        "spec.md",
        "plan.md",
        "research.md",
        "tasks.md",
        "wps.yaml",
        "tasks_wp_files",
        "tasks/WP*.md",
        "findings.md",
        "report.md",
        "gap-analysis.md",
        "audit-report.md",
        "release.md",
    }
)
_PASSING_FACTS = {
    "tasks_dir_is_dir": True,
    "wp_ids": (),
    "wp_lane_raw": {},
    "wp_dependencies_present": {},
    "wp_dependency_records": (),
    "requirement_mapping_failures": (),
    "bare_prose_requirement_failures": (),
    "occurrence_gate_failures": (),
    "source_documented_count": 5,
    "publication_approved": True,
    "has_generated_docs": True,
}


def _snapshot(step_id: str, *, legacy_step_id: str | None = None, absent: str | None = None, declared: frozenset[str] = frozenset()) -> ArtifactPresenceSnapshot:
    """Every fact a guard reads passes, except the one pattern named ``absent``."""
    present = set(_ALL_PRESENT)
    facts = dict(_PASSING_FACTS)
    if absent == "tasks/WP*.md":
        present -= {"tasks_wp_files", absent}
    elif absent == "docs/**/*.md":
        facts["has_generated_docs"] = False
    elif absent is not None:
        present.discard(absent)
    return ArtifactPresenceSnapshot(
        present_artifacts=frozenset(present),
        status_facts=facts,
        mission_family="acme",
        step_id=step_id,
        legacy_step_id=legacy_step_id,
        blocking_artifact_names=declared,
    )


_COVER_CASES = [(key, None, pattern) for key, patterns in GUARD_COVERS.items() for pattern in sorted(patterns)] + [
    ("tasks", legacy, pattern) for legacy in ("tasks_outline", "tasks_packages") for pattern in sorted(GUARD_COVERS[legacy])
]


@pytest.mark.parametrize(("step_id", "legacy_step_id", "pattern"), _COVER_CASES)
def test_each_covered_pattern_is_one_its_guard_checks(step_id: str, legacy_step_id: str | None, pattern: str) -> None:
    """A pattern in ``GUARD_COVERS`` is skipped by the declared-outputs check, so the step's
    own guard must fail when that pattern alone is absent, and pass when it is present
    (WP07 review cycle 2: a wrong cover entry would skip a declared output unchecked)."""
    assert evaluate_guards(_snapshot(step_id, legacy_step_id=legacy_step_id)) == []
    assert evaluate_guards(_snapshot(step_id, legacy_step_id=legacy_step_id, absent=pattern)) != []


@pytest.mark.parametrize(
    ("step_id", "legacy_step_id", "declared"),
    [
        ("tasks-outline", None, "tasks.md"),
        ("tasks-outline", None, "tasks/WP*.md"),
        ("tasks-packages", None, "tasks.md"),
        ("tasks-packages", None, "wps.yaml"),
        ("tasks-finalize", None, "wps.yaml"),
        ("tasks", None, "wps.yaml"),
        ("tasks", "tasks_outline", "tasks.md"),
        ("specify", None, "plan.md"),
    ],
)
def test_a_declared_output_its_guard_does_not_check_is_reported(step_id: str, legacy_step_id: str | None, declared: str) -> None:
    """The reviewer's probes: the step's own guard passes, the declared blocking output it
    does not check is absent, and it is reported (it was skipped unchecked before)."""
    snapshot = _snapshot(step_id, legacy_step_id=legacy_step_id, absent=declared, declared=frozenset({declared}))

    assert f"Required artifact missing: {declared}" in evaluate_guards(snapshot)


def test_research_gathering_passes_once_the_declared_source_register_exists(tmp_path: Path) -> None:
    """WP07 review cycle 2: the gathering guard checked a fixed ``source-register.csv`` that
    no recorded definition declares, so a research Mission recorded from the pinned
    definition could never pass gathering (it passed on base 09c76ee62f, whose packaged
    manifest named ``source-register.csv``). The register is now checked at the path the
    definition declares, ``research/source-register.csv``."""
    feature_dir = _mission(tmp_path, "research", "research")

    def _gathering() -> list[str]:
        snapshot = gather_artifact_presence(feature_dir, mission_family="research", step_id="gathering")
        return evaluate_guards(dataclasses.replace(snapshot, status_facts={**snapshot.status_facts, "source_documented_count": 3}))

    assert _gathering() == ["Required artifact missing: research/source-register.csv"]
    (feature_dir / "research").mkdir(exist_ok=True)
    (feature_dir / "research" / "source-register.csv").write_text("id,url\n", encoding="utf-8")
    assert _gathering() == []
