"""The ``implementation-ready`` guard's owned-file input, read before the move is decided (FR-024, FR-025).

``status.emit._infer_owned_change`` feeds the guard over the recorded work window
(``wp_evidence.owned_change_verdict``) and never falls back to the incumbent "any prior event"
reading. The ownership declaration is parsed once (``status.owned_files_declaration``): an authored
``owned_files: []`` declares that the work package owes no implementation, an omitted key declares
nothing (Operator ruling, 28 Dec 2026; Open Packs #553). The CLI paths are
``tests/status/test_owned_files_declaration_at_the_move.py`` and, for an owned checkout,
``tests/integration/test_p0_repro_5458_owned_in_review_hollow_wp.py``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from specify_cli.consolidation import wp_evidence
from specify_cli.lanes.models import LanesManifest
from specify_cli.status import OwnedFilesDeclaration, WPMetadata, owned_files_declaration
from specify_cli.status import emit as status_emit

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "fx"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "QA")
    _git(repo, "config", "user.email", "qa@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "seed")
    return repo, _git(repo, "rev-parse", "HEAD")


def _manifest(pin: str | None) -> LanesManifest:
    return LanesManifest.from_dict(
        {
            "version": 1,
            "mission_slug": _SLUG,
            "mission_id": "01FX0000000000000000000000",
            "mission_branch": f"kitty/mission-{_SLUG}",
            "target_branch": "main",
            "lanes": [],
            "computed_at": "2026-12-28T00:00:00+00:00",
            "computed_from": "test",
            "planning_commit_sha": pin,
        }
    )


def _mission(repo: Path, owned_files_line: str | None) -> Path:
    """A Mission directory with WP01's task file; *owned_files_line* is written verbatim (``None``: the key is absent)."""
    feature_dir = repo / "kitty-specs" / _SLUG
    (feature_dir / "tasks").mkdir(parents=True)
    owned = f"{owned_files_line}\n" if owned_files_line is not None else ""
    frontmatter = f"work_package_id: WP01\ntitle: WP01\ndependencies: []\n{owned}subtasks: []\n"
    (feature_dir / "tasks" / "WP01-x.md").write_text(f"---\n{frontmatter}---\n# WP01\n", encoding="utf-8")
    return feature_dir


@pytest.mark.parametrize(
    ("frontmatter", "expected"),
    [
        pytest.param({"owned_files": ["src/**"]}, OwnedFilesDeclaration.DECLARED_PATHS, id="paths"),
        pytest.param({"owned_files": []}, OwnedFilesDeclaration.DECLARED_NONE, id="authored_empty"),
        pytest.param({}, OwnedFilesDeclaration.ABSENT, id="absent"),
    ],
)
def test_the_declaration_is_read_once_from_the_authored_frontmatter(frontmatter: dict[str, object], expected: OwnedFilesDeclaration) -> None:
    metadata = WPMetadata.model_validate({"work_package_id": "WP01", "title": "WP01", **frontmatter})

    assert owned_files_declaration(metadata) is expected
    assert (metadata.owned_files == []) is (expected is not OwnedFilesDeclaration.DECLARED_PATHS)


def test_an_authored_empty_list_owes_no_implementation_and_passes(tmp_path: Path) -> None:
    repo, _pin = _repo(tmp_path)
    feature_dir = _mission(repo, "owned_files: []")

    evidence = status_emit._infer_owned_change(feature_dir=feature_dir, mission_slug=_SLUG, wp_id="WP01", repo_root=repo)

    assert evidence.code is None
    assert "owes no implementation" in evidence.detail


def test_an_absent_key_declares_nothing_and_is_judged_on_its_window(tmp_path: Path) -> None:
    """No lanes.json, so no work window: indeterminate, never the incumbent fallback and never "owes none"."""
    repo, _pin = _repo(tmp_path)
    feature_dir = _mission(repo, None)

    evidence = status_emit._infer_owned_change(feature_dir=feature_dir, mission_slug=_SLUG, wp_id="WP01", repo_root=repo)

    assert evidence.code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE


def test_a_corrupt_lanes_json_is_indeterminate(tmp_path: Path) -> None:
    repo, _pin = _repo(tmp_path)
    feature_dir = _mission(repo, "owned_files:\n  - src/**")
    (feature_dir / "lanes.json").write_text("{not json", encoding="utf-8")

    evidence = status_emit._infer_owned_change(feature_dir=feature_dir, mission_slug=_SLUG, wp_id="WP01", repo_root=repo)

    assert evidence.code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE


def test_a_work_package_in_no_lane_has_no_window(tmp_path: Path) -> None:
    repo, pin = _repo(tmp_path)
    feature_dir = _mission(repo, "owned_files:\n  - src/**")
    (feature_dir / "lanes.json").write_text(json.dumps(_manifest(pin).to_dict()), encoding="utf-8")

    evidence = status_emit._infer_owned_change(feature_dir=feature_dir, mission_slug=_SLUG, wp_id="WP01", repo_root=repo)

    assert evidence.code == wp_evidence.EVIDENCE_WINDOW_UNCOMPUTABLE
    assert "no lanes.json entry" in evidence.detail


def test_unreadable_ownership_is_indeterminate(tmp_path: Path) -> None:
    repo, _pin = _repo(tmp_path)
    feature_dir = repo / "kitty-specs" / _SLUG
    feature_dir.mkdir(parents=True)

    evidence = status_emit._infer_owned_change(feature_dir=feature_dir, mission_slug=_SLUG, wp_id="WP01", repo_root=repo)

    assert evidence.code == wp_evidence.OWNERSHIP_UNRESOLVED
    assert "WP01's owned_files cannot be read" in evidence.detail
