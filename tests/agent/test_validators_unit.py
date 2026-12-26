"""Unit tests for mission validators (citations, paths, etc.)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from specify_cli.validators.paths import (
    PathValidationError,
    PathValidationResult,
    artifact_tokens_for_mission,
    suggest_directory_creation,
    validate_mission_paths,
)


pytestmark = [pytest.mark.unit, pytest.mark.fast]


class _MissionStub:
    """Minimal mission-like object for path validator tests."""

    def __init__(
        self,
        name: str,
        paths: dict[str, str],
        *,
        required_artifacts: tuple[str, ...] = (),
        optional_artifacts: tuple[str, ...] = (),
        domain: str | None = None,
    ) -> None:
        self.name = name
        # The recorded definition's id (``RecordedMission.domain``), which names the
        # per-type remap in the failure guidance when the caller passes no mission type.
        self.domain = domain
        self.config = SimpleNamespace(
            paths=paths,
            artifacts=SimpleNamespace(
                required=list(required_artifacts),
                optional=list(optional_artifacts),
            ),
        )


def test_validate_paths_all_exist(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    mission = _MissionStub("Software Dev Kitty", {"workspace": "src/", "tests": "tests/"})
    result = validate_mission_paths(mission, tmp_path, strict=False)

    assert result.is_valid
    assert result.existing_paths == ["src/", "tests/"]
    assert not result.warnings


def test_validate_paths_warns_when_missing(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    mission = _MissionStub("Software Dev Kitty", {"workspace": "src/", "tests": "tests/"})

    result = validate_mission_paths(mission, tmp_path, strict=False)

    assert not result.is_valid
    assert result.missing_paths == ["tests/"]
    assert any("tests/" in warning for warning in result.warnings)
    # #7512: ``tests`` is a remappable build-layout key, so no ``mkdir -p`` is
    # suggested for it -- an empty directory would only silence the check.
    assert result.remappable_missing_keys == ["tests"]
    assert result.suggestions == []


def test_validate_paths_research_prefix_keeps_mkdir_hint(tmp_path: Path) -> None:
    """``path_prefix`` (research) paths are Mission output: mkdir hint, no remap (#7512)."""
    mission = _MissionStub("Research Kitty", {"workspace": "src/", "data": "data/"})

    result = validate_mission_paths(mission, tmp_path, strict=False, path_prefix="docs/research/001")

    assert result.remappable_missing_keys == []
    assert any("mkdir -p docs/research/001/src/ docs/research/001/data/" in line for line in result.suggestions)


def test_validate_paths_strict_mode_raises(tmp_path: Path) -> None:
    mission = _MissionStub("Software Dev Kitty", {"workspace": "src/"})

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(mission, tmp_path, strict=True)

    assert excinfo.value.result.missing_paths == ["src/"]
    assert "Path Convention Errors" in excinfo.value.result.format_errors()


def test_override_remaps_workspace_to_apps(tmp_path: Path) -> None:
    """#3016: a project path_conventions override remaps the declared source root so a non-``src`` repo
    (Django ``apps/``) validates without fabricating ``src/`` and without ``--lenient``."""
    (tmp_path / "apps").mkdir()
    mission = _MissionStub("Software Dev Kitty", {"workspace": "src/", "tests": "apps/"})

    result = validate_mission_paths(mission, tmp_path, strict=False, path_overrides={"workspace": "apps/", "tests": "apps/"})

    assert result.is_valid
    assert "apps/" in result.existing_paths
    assert not any("src/" in warning for warning in result.warnings)


def test_override_declared_but_absent_still_blocks(tmp_path: Path) -> None:
    """SC-006 (non-fakeable discriminator): an override changes WHICH directory is expected, not WHETHER
    it is enforced — a declared-but-absent ``apps/`` still blocks under strict mode."""
    mission = _MissionStub("Software Dev Kitty", {"workspace": "src/"})

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(mission, tmp_path, strict=True, path_overrides={"workspace": "apps/"})

    assert excinfo.value.result.missing_paths == ["apps/"]


def test_override_only_remaps_declared_keys(tmp_path: Path) -> None:
    """C-010 remap-only: an override for a key the mission does not declare adds no new required path."""
    (tmp_path / "src").mkdir()
    mission = _MissionStub("Software Dev Kitty", {"workspace": "src/"})

    result = validate_mission_paths(mission, tmp_path, strict=False, path_overrides={"workspace": "src/", "data": "datadir/"})

    assert result.is_valid
    assert result.missing_paths == []


def test_mission_artifact_path_resolves_against_feature_dir(tmp_path: Path) -> None:
    """A declared path that is also a mission artifact (e.g. ``contracts/``) is
    resolved against the mission's feature_dir, while build paths (``src/``) stay
    at the repo root (#2115). No repo-root fallback for the artifact path.
    """
    repo_root = tmp_path / "repo"
    (repo_root / "src").mkdir(parents=True)  # build path → repo root
    feature_dir = repo_root / "kitty-specs" / "010-feature"
    (feature_dir / "contracts").mkdir(parents=True)  # mission artifact → feature_dir
    # NOTE: contracts/ deliberately does NOT exist at repo_root.

    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    result = validate_mission_paths(mission, repo_root, strict=False, feature_dir=feature_dir)

    assert result.is_valid, result.warnings
    assert set(result.existing_paths) == {"src/", "contracts/"}
    assert not result.missing_paths


def test_mission_artifact_path_without_feature_dir_misses_at_repo_root(
    tmp_path: Path,
) -> None:
    """Non-vacuity / documents the pre-#2115 bug: with no feature_dir, ``contracts/``
    (a mission artifact under the feature dir) is wrongly sought at the repo root
    and reported missing — the false positive the fix removes by passing feature_dir.
    """
    repo_root = tmp_path / "repo"
    (repo_root / "src").mkdir(parents=True)
    feature_dir = repo_root / "kitty-specs" / "010-feature"
    (feature_dir / "contracts").mkdir(parents=True)

    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    # Pre-fix call shape (no feature_dir) — contracts/ resolves at repo_root → missing.
    result = validate_mission_paths(mission, repo_root, strict=False)

    assert result.missing_paths == ["contracts/"]


def test_artifact_tokens_for_mission_defensive_fallback_when_artifacts_missing() -> None:
    """``artifact_tokens_for_mission`` is explicitly defensive (see its own
    docstring): a recorded definition always carries ``artifacts``, but a
    partial mock/config that omits it entirely must fall back to "no artifact
    paths" (empty set) via the ``getattr`` chain, not raise ``AttributeError`` —
    the same fallback ``validate_mission_paths`` already applies elsewhere.
    """
    mission = SimpleNamespace(config=SimpleNamespace())  # no `artifacts` attribute at all

    assert artifact_tokens_for_mission(mission) == set()


def test_non_artifact_path_stays_repo_root_even_with_feature_dir(tmp_path: Path) -> None:
    """A declared path that is NOT a mission artifact (``tests/``) resolves against
    the repo root even when feature_dir is supplied — build paths are repo-relative.
    """
    repo_root = tmp_path / "repo"
    (repo_root / "tests").mkdir(parents=True)  # exists at repo root
    feature_dir = repo_root / "kitty-specs" / "010-feature"
    (feature_dir / "tests").mkdir(parents=True)  # decoy under feature_dir

    mission = _MissionStub("Software Dev Kitty", {"tests": "tests/"})

    result = validate_mission_paths(mission, repo_root, strict=False, feature_dir=feature_dir)

    # tests/ is not a mission artifact → repo-root resolution; present there → valid.
    assert result.is_valid
    assert result.existing_paths == ["tests/"]


def test_missing_artifact_tagged_path_reports_resolved_feature_relative_location(
    tmp_path: Path,
) -> None:
    """Case A (WP01 T003): a missing, mission-artifact-tagged path (``contracts/``)
    must be reported — in ``missing_paths``, ``suggestions``, AND ``warnings`` — as
    the resolved ``feature_dir``-relative location that was actually tested, not the
    bare declared token (#3085a). ``missing_artifact_tokens`` must carry the
    real feature_dir-relative token for this branch.
    """
    project_root = tmp_path / "repo"
    project_root.mkdir(parents=True)
    (project_root / "src").mkdir()
    feature_dir = project_root / "kitty-specs" / "some-slug"
    feature_dir.mkdir(parents=True)
    # NOTE: contracts/ deliberately absent under feature_dir.

    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    result = validate_mission_paths(mission, project_root, strict=False, feature_dir=feature_dir)

    resolved = "kitty-specs/some-slug/contracts/"
    bare_token = "contracts/"

    assert result.missing_paths == [resolved]
    assert bare_token not in result.missing_paths

    assert any(resolved in suggestion for suggestion in result.suggestions)
    # The old (buggy) suggestion named the bare token alone — assert that
    # exact wrong-directory remedy is gone, not merely that a substring match
    # happens to appear (the fixed resolved string legitimately ends with the
    # bare token as a path segment: ".../contracts/").
    assert f"mkdir -p {bare_token}" not in result.suggestions

    assert any(resolved in warning for warning in result.warnings)
    assert not any(bare_token in warning and resolved not in warning for warning in result.warnings)

    # T002: the field carries the real feature_dir-relative token (stripped).
    assert result.missing_artifact_tokens == ["contracts"]


def test_missing_build_path_stays_project_root_relative_unchanged(
    tmp_path: Path,
) -> None:
    """Case B (WP01 T004): a missing, NON-artifact-tagged build/repo-root path
    (``tests/``) must keep reporting the exact same project_root-relative string as
    before this fix — a regression guard that the artifact-tagged branch's namespace
    change (Case A) does not leak into the build/repo-root branch.
    """
    project_root = tmp_path / "repo"
    project_root.mkdir(parents=True)
    feature_dir = project_root / "kitty-specs" / "some-slug"
    feature_dir.mkdir(parents=True)
    # NOTE: tests/ deliberately absent at project_root.

    mission = _MissionStub("Software Dev Kitty", {"tests": "tests/"})

    result = validate_mission_paths(mission, project_root, strict=False, feature_dir=feature_dir)

    expected = "tests/"  # unchanged pre-WP1 value for this branch/fixture

    assert result.missing_paths == [expected]
    assert any(expected in warning for warning in result.warnings)

    # A non-artifact build/repo-root path is never a declared mission
    # artifact, so it can never survive the sole consumer's artifact_tokens
    # membership filter (summary_core.evaluate_path_conventions) — the
    # build/repo-root branch stays out of missing_artifact_tokens entirely.
    assert result.missing_artifact_tokens == []


def test_merge_site_ignores_deliverables_override_even_when_passed_directly(
    tmp_path: Path,
) -> None:
    """Defense-in-depth (adversarial squad fix #3): the reader already strips an artifact-routed
    ``deliverables`` override, but ``_remap_declared_paths``/``validate_mission_paths`` must ALSO ignore
    one, in case a future caller constructs ``path_overrides`` some other way. Routing must not flip.
    """
    repo_root = tmp_path / "repo"
    feature_dir = repo_root / "kitty-specs" / "010-feature"
    (feature_dir / "contracts").mkdir(parents=True)
    (repo_root / "src").mkdir(parents=True)

    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    result = validate_mission_paths(
        mission,
        repo_root,
        strict=False,
        feature_dir=feature_dir,
        path_overrides={"deliverables": "somewhere-else/"},
    )

    assert result.is_valid, result.warnings
    assert result.required_paths["deliverables"] == "contracts/"
    assert "somewhere-else/" not in result.required_paths.values()


def test_override_value_colliding_with_artifact_token_is_dropped(tmp_path: Path) -> None:
    """Adversarial squad fix #4: an override VALUE that collides with a mission artifact token (e.g.
    ``workspace`` -> ``"contracts"``) must be dropped (with a warning), not silently applied — applying
    it would flip ``workspace``'s routing onto ``feature_dir`` and let the real artifact directory
    spuriously satisfy a check that should test the project's actual workspace location.
    """
    repo_root = tmp_path / "repo"
    feature_dir = repo_root / "kitty-specs" / "010-feature"
    (feature_dir / "contracts").mkdir(parents=True)
    # NOTE: src/ deliberately absent at repo_root — if the override were honored, "contracts" would
    # resolve under feature_dir (which exists) and the workspace check would wrongly pass.

    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    with pytest.warns(UserWarning, match="workspace"):
        result = validate_mission_paths(
            mission,
            repo_root,
            strict=False,
            feature_dir=feature_dir,
            path_overrides={"workspace": "contracts"},
        )

    assert result.required_paths["workspace"] == "src/"
    assert "src/" in result.missing_paths


def test_suggest_directory_creation_handles_files_and_dirs() -> None:
    suggestions = suggest_directory_creation(["src/", "tests/", "README.md", "scripts"])
    joined = "Create directories in one go" in suggestions[0]
    assert joined
    assert any("touch README.md" in suggestion for suggestion in suggestions)
    assert any("mkdir -p scripts" in suggestion for suggestion in suggestions)


def test_path_validation_result_formatters() -> None:
    result = PathValidationResult(
        mission_name="Research Kitty",
        required_paths={"workspace": "research/"},
        existing_paths=[],
        missing_paths=["research/"],
        warnings=["Research Kitty expects workspace path: research/ (not found)"],
        suggestions=["mkdir -p research/"],
    )

    warnings_text = result.format_warnings()
    errors_text = result.format_errors()

    assert "Path Convention Warnings" in warnings_text
    assert "Suggestions" in warnings_text
    assert "Path Convention Errors" in errors_text
    assert "Research Kitty" in errors_text


def test_format_errors_names_lenient_before_mkdir_and_drops_unconditional_claim() -> None:
    """FR-004/FR-005/AC4 (#3730): the strict-mode failure text must not assert an
    unconditional "required" claim that ``accept --lenient`` immediately disproves,
    and must name ``--lenient`` as a remedy *before* any ``mkdir -p`` suggestion so
    an operator reads the honest escape hatch first.
    """
    result = PathValidationResult(
        mission_name="Software Dev Kitty",
        required_paths={"workspace": "src/"},
        existing_paths=[],
        missing_paths=["src/"],
        warnings=["Software Dev Kitty expects workspace path: src/ (not found)"],
        suggestions=["mkdir -p src/"],
    )

    output = result.format_errors()

    assert "--lenient" in output
    assert "mkdir -p" in output
    assert output.index("--lenient") < output.index("mkdir -p")
    assert "are required by the active mission" not in output


def _go_style_repo(tmp_path: Path) -> Path:
    """A repo with a real layout but no ``src/``, ``tests/`` or ``docs/`` (#6633)."""
    repo_root = tmp_path / "repo"
    (repo_root / "internal").mkdir(parents=True)
    (repo_root / "kitty-specs" / "010-mission").mkdir(parents=True)
    return repo_root


def _software_dev_stub(domain: str | None = None) -> _MissionStub:
    return _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "tests": "tests/", "documentation": "docs/"},
        optional_artifacts=("contracts/",),
        domain=domain,
    )


def test_strict_failure_names_project_path_conventions_and_drop_route(tmp_path: Path) -> None:
    """#6633: the strict failure text must name the honest project-level levers
    #3016 (``project.path_conventions`` remap) and #4088 (mission-type override)
    for a repo whose layout is not ``src/``/``tests/``/``docs/`` -- with the exact
    missing keys in a copy-pasteable example. #7512: every missing key here is
    remappable, so the text carries no ``mkdir -p`` at all; the #3783 ordering
    contract (``--lenient`` before ``mkdir -p``) is pinned on an artifact path in
    ``test_strict_failure_keeps_mkdir_for_artifact_path_after_lenient_and_remap``.
    """
    repo_root = _go_style_repo(tmp_path)
    feature_dir = repo_root / "kitty-specs" / "010-mission"
    mission = _software_dev_stub("software-dev")

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(mission, repo_root, strict=True, feature_dir=feature_dir)

    output = str(excinfo.value)

    # The remap lever is named with its config file (FR-001).
    assert "project.path_conventions" in output
    assert ".kittify/config.yaml" in output
    # The example lists EXACTLY the missing remappable keys -- key names, not a
    # version-fragile literal snapshot of the whole text.
    for key in ("workspace", "tests", "documentation"):
        assert f"{key}:" in output
    # The former drop lever (a mission.yaml copy under .kittify/overrides/) is not
    # offered: the override tier is retired (Operator ruling (b)).
    assert ".kittify/overrides" not in output
    # The #3783 lever survives the addition (FR-003).
    assert "--lenient" in output
    # #7512: no fake-green remedy for a build-layout path.
    assert "mkdir -p" not in output
    assert "Required Actions" not in output


def _software_dev_stub_with_contracts() -> _MissionStub:
    return _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )


def test_strict_failure_keeps_mkdir_for_artifact_path_after_lenient_and_remap(tmp_path: Path) -> None:
    """#7512 + the #3783 ordering contract: with a build-layout path (``src/``)
    AND a mission-artifact path (``contracts/``) missing, only the artifact path
    gets a ``mkdir -p`` remedy, and it still reads after ``--lenient`` and the
    ``project.path_conventions`` remap.

    #7566 (deliberate re-pin): the per-type remap is now the FIRST remedy, then
    the narrow path-convention waiver, then ``--lenient``; ``mkdir -p`` stays
    last, so the #3783 contract (``--lenient`` before ``mkdir -p``) still holds."""
    repo_root = _go_style_repo(tmp_path)
    feature_dir = repo_root / "kitty-specs" / "010-mission"

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub_with_contracts(), repo_root, strict=True, feature_dir=feature_dir)

    result = excinfo.value.result
    output = str(excinfo.value)

    # Both paths are still reported missing: the blocking decision is unchanged.
    assert result.missing_paths == ["src/", "kitty-specs/010-mission/contracts/"]
    assert result.suggestions == ["mkdir -p kitty-specs/010-mission/contracts/"]
    assert "mkdir -p src/" not in output
    assert "Create directories in one go" not in output
    assert output.index("project.path_conventions") < output.index("--waive-path-conventions") < output.index("--lenient") < output.index("mkdir -p")


def test_lenient_warning_names_remap_and_drops_mkdir_for_build_paths(tmp_path: Path) -> None:
    """#7512: the ``--lenient`` warning text follows the same rule as the strict
    text -- the ``project.path_conventions`` remap for build-layout keys, no
    ``mkdir -p`` for them."""
    repo_root = _go_style_repo(tmp_path)
    feature_dir = repo_root / "kitty-specs" / "010-mission"

    result = validate_mission_paths(_software_dev_stub("software-dev"), repo_root, strict=False, feature_dir=feature_dir)
    output = result.format_warnings()

    assert result.missing_paths == ["src/", "tests/", "docs/"]
    assert "project.path_conventions" in output
    for key in ("workspace", "tests", "documentation"):
        assert f"      {key}: <real-directory>/" in output
    assert ".kittify/overrides" not in output
    assert "mkdir -p" not in output
    assert "Suggestions:" not in output


def test_path_conventions_example_lists_only_actually_missing_keys(tmp_path: Path) -> None:
    """#6633: a satisfied convention must not appear in the copy-pasteable
    ``project.path_conventions`` example (partial-missing scenario)."""
    repo_root = _go_style_repo(tmp_path)
    (repo_root / "docs").mkdir()  # only src/ and tests/ are missing now
    feature_dir = repo_root / "kitty-specs" / "010-mission"
    mission = _software_dev_stub()

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(mission, repo_root, strict=True, feature_dir=feature_dir)

    output = str(excinfo.value)

    assert "workspace:" in output
    assert "tests:" in output
    assert "documentation:" not in output


def test_artifact_routed_missing_key_gets_no_path_conventions_hint(tmp_path: Path) -> None:
    """#6633/C-002: ``deliverables`` is artifact-routed and excluded from the
    ``project.path_conventions`` vocabulary -- when it is the ONLY missing path,
    the failure text must not suggest the remap (the #5298 waiver governs it)."""
    repo_root = tmp_path / "repo"
    (repo_root / "src").mkdir(parents=True)
    feature_dir = repo_root / "kitty-specs" / "010-mission"
    feature_dir.mkdir(parents=True)
    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(mission, repo_root, strict=True, feature_dir=feature_dir)

    output = str(excinfo.value)

    assert "contracts" in output  # the missing artifact is still reported
    assert "project.path_conventions" not in output
    assert ".kittify/overrides/missions/" not in output
    # #7512: an artifact path is not remappable, so its mkdir remedy stays.
    assert "mkdir -p kitty-specs/010-mission/contracts/" in output


def test_waived_artifact_path_is_not_required(tmp_path: Path) -> None:
    """#5298: a waived mission-artifact token (``contracts``) is skipped."""
    repo_root = tmp_path / "repo"
    (repo_root / "src").mkdir(parents=True)
    feature_dir = repo_root / "kitty-specs" / "010-mission"
    feature_dir.mkdir(parents=True)
    mission = _MissionStub(
        "Software Dev Kitty",
        {"workspace": "src/", "deliverables": "contracts/"},
        optional_artifacts=("contracts/",),
    )

    result = validate_mission_paths(mission, repo_root, strict=False, feature_dir=feature_dir, waived_artifact_tokens=frozenset({"contracts"}))

    assert result.is_valid, result.warnings
    assert result.existing_paths == ["src/"]


def test_a_build_path_is_never_waived(tmp_path: Path) -> None:
    """#5298: only ARTIFACT-tagged paths can be waived -- a build path whose token
    happens to be in the waived set is still required at the repo root."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    feature_dir = repo_root / "kitty-specs" / "010-mission"
    feature_dir.mkdir(parents=True)
    mission = _MissionStub("Software Dev Kitty", {"tests": "tests/"}, optional_artifacts=("contracts/",))

    result = validate_mission_paths(mission, repo_root, strict=False, feature_dir=feature_dir, waived_artifact_tokens=frozenset({"tests"}))

    assert result.missing_paths == ["tests/"]


# ---------------------------------------------------------------------------
# #7566 / #7748 (Mission path-conventions-per-type-01M7VRQM, WP02): the remedy
# text leads with the per-type remap for the failing mission type, names the
# narrow waivers before ``--lenient``, demotes the mission.yaml copy to a last
# resort, and offers ``mkdir -p`` only for real deliverables.
# ---------------------------------------------------------------------------


def test_first_remedy_is_the_per_type_remap_for_the_failing_type(tmp_path: Path) -> None:
    repo_root = _go_style_repo(tmp_path)
    feature_dir = repo_root / "kitty-specs" / "010-mission"

    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub(), repo_root, strict=True, feature_dir=feature_dir, mission_type="software-dev")

    output = str(excinfo.value)
    remedies = output.split("(not found)")[-1]
    assert remedies.lstrip().startswith("If this project's real layout differs")
    assert "  project:\n    path_conventions:\n      software-dev:\n        workspace: <real-directory>/" in output
    assert output.index("software-dev:") < output.index("--waive-path-conventions") < output.index("--lenient")


def test_explicit_mission_type_wins_over_the_recorded_definition_id(tmp_path: Path) -> None:
    repo_root = _go_style_repo(tmp_path)
    mission = _software_dev_stub("software-dev")

    result = validate_mission_paths(mission, repo_root, feature_dir=repo_root / "kitty-specs" / "010-mission", mission_type="docs-audit")

    assert result.mission_type == "docs-audit"
    assert "      docs-audit:" in result.format_errors()


def test_failure_names_both_narrow_waivers_before_lenient(tmp_path: Path) -> None:
    repo_root = _go_style_repo(tmp_path)
    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub(), repo_root, strict=True, feature_dir=repo_root / "kitty-specs" / "010-mission")
    output = str(excinfo.value)
    assert '`accept --waive-path-conventions --waive-reason "<why>"`' in output
    assert '"path_conventions": "waived"' in output
    assert "metadata validation strict" in output
    assert output.index("--waive-path-conventions") < output.index("--lenient")


def test_no_remedy_sends_the_operator_to_the_retired_override_tier(tmp_path: Path) -> None:
    """Ruling (b): Core reads nothing under .kittify/overrides/, so neither text offers a copy there."""
    repo_root = _go_style_repo(tmp_path)
    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub(), repo_root, strict=True, feature_dir=repo_root / "kitty-specs" / "010-mission", mission_type="software-dev")
    strict = str(excinfo.value)
    advisory = excinfo.value.result.format_warnings()

    for output in (strict, advisory):
        assert "project.path_conventions" in output
        assert ".kittify/overrides" not in output
        assert "mission.yaml" not in output


def test_missing_contracts_names_the_contracts_none_waiver_beside_mkdir(tmp_path: Path) -> None:
    repo_root = _go_style_repo(tmp_path)
    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub_with_contracts(), repo_root, strict=True, feature_dir=repo_root / "kitty-specs" / "010-mission")
    output = str(excinfo.value)
    assert "mkdir -p kitty-specs/010-mission/contracts/" in output
    assert '"contracts": "none"' in output
    assert output.index("mkdir -p") < output.index('"contracts": "none"')


def test_a_missing_mission_artifact_alone_is_not_offered_the_path_waiver(tmp_path: Path) -> None:
    """#7791: the path-convention waivers cannot clear a missing contracts/, so the text names only the routes that can."""
    repo_root = _go_style_repo(tmp_path)
    (repo_root / "src").mkdir()
    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub_with_contracts(), repo_root, strict=True, feature_dir=repo_root / "kitty-specs" / "010-mission")
    output = str(excinfo.value)
    assert "--waive-path-conventions" not in output
    assert '"path_conventions": "waived"' not in output
    assert output.index("--lenient") < output.index("mkdir -p") < output.index('"contracts": "none"')


def test_the_path_waiver_beside_a_missing_mission_artifact_states_its_limit(tmp_path: Path) -> None:
    """#7791: with src/ missing as well, the waiver is offered and says that it does not cover contracts/."""
    repo_root = _go_style_repo(tmp_path)
    with pytest.raises(PathValidationError) as excinfo:
        validate_mission_paths(_software_dev_stub_with_contracts(), repo_root, strict=True, feature_dir=repo_root / "kitty-specs" / "010-mission")
    output = str(excinfo.value)
    assert output.index("--waive-path-conventions") < output.index("not the missing Mission artifacts: contracts.") < output.index("--lenient")


def _missing(paths: list[str], artifact_tokens: list[str]) -> PathValidationResult:
    notes = [f"expects {path}" for path in paths]
    return PathValidationResult(mission_name="Software Dev Kitty", required_paths={}, missing_paths=paths, missing_artifact_tokens=artifact_tokens, warnings=notes)


@pytest.mark.parametrize(
    ("paths", "artifact_tokens", "layout_missing"),
    [([], [], False), (["src/"], [], True), (["contracts/"], ["contracts"], False), (["src/", "contracts/"], ["contracts"], True)],
    ids=["nothing", "layout", "artifact", "both"],
)
def test_layout_missing_is_true_only_for_a_missing_layout_path(paths: list[str], artifact_tokens: list[str], layout_missing: bool) -> None:
    """#7791: the one answer both the guidance and the accept seam use."""
    assert _missing(paths, artifact_tokens).layout_missing is layout_missing


def test_the_waiver_limit_names_each_missing_artifact_once() -> None:
    """#7791: two declared paths routed to one artifact name it once."""
    output = _missing(["src/", "a/contracts/", "b/contracts/"], ["contracts", "contracts"]).format_errors()
    assert "not the missing Mission artifacts: contracts." in output


def test_advisory_text_carries_the_per_type_remap_but_no_waiver_lines(tmp_path: Path) -> None:
    repo_root = _go_style_repo(tmp_path)
    result = validate_mission_paths(_software_dev_stub(), repo_root, feature_dir=repo_root / "kitty-specs" / "010-mission", mission_type="software-dev")
    output = result.format_warnings()
    assert "      software-dev:" in output
    assert "--waive-path-conventions" not in output
    assert "--lenient" not in output
    assert ".kittify/overrides" not in output
