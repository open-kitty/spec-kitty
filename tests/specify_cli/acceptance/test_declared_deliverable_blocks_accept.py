"""A deliverable the recorded definition declares blocks strict acceptance while it is missing.

The surviving guarantee of the retired contracts / path-convention matrix (operator ruling
2026-12-28, #8630). Open Packs v0.6.0's software-dev
declares ``contracts/`` only as a non-blocking evidence output and no
``path_conventions.deliverables``, so the fixture records the pinned definition with that one
deliverable declared and drives the real ``accept`` command. The paired control adds the
deliverable and nothing else. Both fixtures have other, unrelated failed checks (no work
packages), so the test reads the path-convention check itself.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import app as root_app
from tests._support.mission_definition import pinned_with_outputs, record_mission_type
from tests._support.status_seed import start_ledger

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "declared-deliverable-01MAZZZZ"


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo_root, check=True, capture_output=True)


def _repo(tmp_path: Path, *, with_deliverable: bool) -> Path:
    repo_root = tmp_path / "repo"
    repo_root.mkdir(parents=True)
    _git(repo_root, "init", "-q", "-b", "main", ".")
    _git(repo_root, "config", "user.email", "test@test.com")
    _git(repo_root, "config", "user.name", "Test")
    (repo_root / ".kittify").mkdir()
    for build_dir in ("src", "tests", "docs"):
        (repo_root / build_dir).mkdir()
        (repo_root / build_dir / ".gitkeep").write_text("")
    feature_dir = repo_root / "kitty-specs" / _SLUG
    (feature_dir / "tasks").mkdir(parents=True)
    meta = {
        "mission_slug": _SLUG,
        "slug": _SLUG,
        "mission_id": "01MAZZZZZZZZZZZZZZZZZZZZZZ",
        "mid8": "01MAZZZZ",
        "friendly_name": "Declared deliverable",
        "mission_type": "software-dev",
        "target_branch": "main",
        "created_at": "2026-12-28T00:00:00Z",
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / name).write_text(f"# {name}\nDone.\n")
    if with_deliverable:
        (feature_dir / "contracts").mkdir()
        (feature_dir / "contracts" / "api.yaml").write_text("openapi: 3.0.0\n")
    definition = pinned_with_outputs(tmp_path / "definition", "software-dev", (), deliverables="contracts/")
    record_mission_type(feature_dir, source=definition)
    start_ledger(feature_dir)
    _git(repo_root, "add", "-A")
    _git(repo_root, "commit", "-qm", "init")
    return repo_root


def _accept(repo_root: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    monkeypatch.chdir(repo_root)
    result = CliRunner().invoke(root_app, ["accept", "--mission", _SLUG, "--json", "--diagnose"])
    assert result.exit_code == 0, result.output
    payload: dict[str, object] = json.loads(result.output)
    return payload


def _path_failures(payload: dict[str, object]) -> list[str]:
    """The failed acceptance checks of the path conventions: what blocks ``accept`` on them."""
    failed = payload["failed_checks"]
    assert isinstance(failed, list)
    return [str(check["detail"]) for check in failed if check["check"] == "path_violations"]


def test_a_declared_deliverable_blocks_acceptance_while_it_is_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing = _accept(_repo(tmp_path / "missing", with_deliverable=False), monkeypatch)
    present = _accept(_repo(tmp_path / "present", with_deliverable=True), monkeypatch)

    (failure,) = _path_failures(missing)
    assert f"expects deliverables path: kitty-specs/{_SLUG}/contracts/ (not found)" in failure
    assert missing["ok"] is False
    assert _path_failures(present) == []
