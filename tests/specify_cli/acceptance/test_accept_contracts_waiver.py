"""Strict accept honours an explicit meta.json "no contracts" waiver (#5298).

The meta.json declaration ``"contracts": "none"`` with a non-empty
``contracts_rationale`` waives a ``contracts`` deliverable. The end-to-end cases on the
pinned software-dev definition are retired 2026-12-28 (operator ruling;
``tests/architectural/data/removed_tests.json``): Open Packs v0.6.0 declares ``contracts/``
as a non-blocking evidence output and no deliverable, so there is nothing for the waiver to
clear there. What stays: the waiver is never applied where the validator cannot apply it (a
``contracts/`` path that is no mission artifact, research's prefix mode). The reader's
decision table is ``tests/core/test_contracts_waiver_reader.py``; a declared deliverable
blocking while missing is ``test_declared_deliverable_blocks_accept.py``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests._support.mission_definition import pinned_with_outputs, record_mission_type


pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "nightly-drift-reds-01M43DRV"
_RATIONALE = "Test-drift remediation; this Mission defines no interfaces."


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo_root, check=True, capture_output=True)


def _no_contracts_repo(
    tmp_path: Path,
    *,
    waiver: dict[str, object] | None,
    build_dirs: tuple[str, ...] = ("src", "tests", "docs"),
) -> Path:
    """A software-dev-shaped repo whose Mission has no ``contracts/``."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    _git(repo_root, "init", "-q", ".")
    _git(repo_root, "config", "user.email", "test@test.com")
    _git(repo_root, "config", "user.name", "Test")
    _git(repo_root, "branch", "-M", "main")

    (repo_root / ".kittify").mkdir()
    for build_dir in build_dirs:
        path = repo_root / build_dir
        path.mkdir()
        (path / ".gitkeep").write_text("")

    feature_dir = repo_root / "kitty-specs" / _SLUG
    (feature_dir / "tasks").mkdir(parents=True)
    meta: dict[str, object] = {
        "mission_number": "099",
        "slug": _SLUG,
        "mission_slug": _SLUG,
        "mission_id": "01M43DRVZZZZZZZZZZZZZZZZZZ",
        "mid8": "01M43DRV",
        "friendly_name": "Nightly drift reds",
        "mission_type": "software-dev",
        "target_branch": "main",
        "created_at": "2026-10-04T00:00:00Z",
        **(waiver or {}),
    }
    (feature_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    for fname in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / fname).write_text(f"# {fname}\nDone.\n")

    # FR-003: the Mission records its definition; the base packaged software-dev declared
    # ``contracts/`` both as a deliverables path and as an optional artifact.
    record_mission_type(feature_dir, source=pinned_with_outputs(tmp_path / "definition", "software-dev", ("contracts/",)))
    _git(repo_root, "add", "-A")
    _git(repo_root, "commit", "-qm", "init")
    return repo_root


def test_a_contracts_path_that_is_not_a_mission_artifact_is_never_waived(tmp_path: Path) -> None:
    """The notice appears only where the validator can actually waive the path.

    A custom Mission that declares ``contracts/`` as a path convention but NOT
    as a mission artifact resolves it at the repository root like a build path;
    the waiver cannot apply there, so accept must neither skip it nor claim to.
    """
    from types import SimpleNamespace

    from specify_cli.acceptance.summary_core import evaluate_path_conventions

    repo_root = _no_contracts_repo(tmp_path, waiver={"contracts": "none", "contracts_rationale": _RATIONALE})
    feature_dir = repo_root / "kitty-specs" / _SLUG
    custom = SimpleNamespace(
        name="custom",
        domain="software-dev",
        config=SimpleNamespace(
            paths={"deliverables": "contracts/"},
            artifacts=SimpleNamespace(required=["spec.md"], optional=[]),
        ),
    )

    violations, warning, tokens = evaluate_path_conventions(custom, repo_root, feature_dir, feature_dir, strict_metadata=True)

    assert tokens == frozenset()
    assert "expects deliverables path" in "\n".join(violations)
    # #7566: the remedy text now names the path-conventions waiver, so pin the
    # contracts notice itself rather than the bare word "waived".
    assert "contracts/ requirement waived" not in "\n".join(violations) + (warning or "")


def test_research_prefix_mode_reads_no_waiver(tmp_path: Path) -> None:
    """Research's ``path_prefix`` mode never resolves mission artifacts, so the
    waiver is not consulted there (the validator could not apply it)."""
    from types import SimpleNamespace

    from specify_cli.acceptance.summary_core import evaluate_path_conventions

    repo_root = _no_contracts_repo(tmp_path, waiver={"contracts": "none", "contracts_rationale": _RATIONALE})
    feature_dir = repo_root / "kitty-specs" / _SLUG
    research = SimpleNamespace(
        name="research",
        domain="research",
        config=SimpleNamespace(
            paths={"deliverables": "contracts/"},
            artifacts=SimpleNamespace(required=["spec.md"], optional=["contracts/"]),
        ),
    )

    violations, warning, tokens = evaluate_path_conventions(research, repo_root, feature_dir, feature_dir, strict_metadata=True)

    assert tokens == frozenset()
    # #7566: the remedy text now names the path-conventions waiver, so pin the
    # contracts notice itself rather than the bare word "waived".
    assert "contracts/ requirement waived" not in "\n".join(violations) + (warning or "")
