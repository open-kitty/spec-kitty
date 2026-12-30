"""Unit coverage for the single_branch evidence window the ``implementation-ready`` guard reads (#5939).

``single_branch_landing.single_branch_evidence_window`` and the owned-path matcher, over a tiny real
git repo. The interim accept/consolidate verdicts this module once pinned are retired (Operator
ruling, 28 Dec 2026).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests._support.standing import served_row
from specify_cli.consolidation import wp_evidence
from specify_cli.lanes.models import ExecutionLane, LanesManifest
from tests._support.status_seed import seed_status_rows

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "QA")
    _git(repo, "config", "user.email", "qa@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "seed")
    return repo


def _feature_dir(repo: Path, owned: str = "src/m1/**") -> Path:
    fd = repo / "kitty-specs" / "fx"
    (fd / "tasks").mkdir(parents=True)
    (fd / "tasks" / "WP01-m1.md").write_text(
        f"---\nwork_package_id: WP01\ntitle: WP01\ndependencies: []\nowned_files:\n  - {owned}\nsubtasks:\n  - T1\n---\n# WP01\n",
        encoding="utf-8",
    )
    return fd


def _manifest() -> LanesManifest:
    return LanesManifest(
        version=1,
        mission_slug="fx",
        mission_id=None,
        mission_branch="main",
        target_branch="main",
        lanes=[
            ExecutionLane(
                lane_id="lane-planning",
                wp_ids=["WP01"],
                write_scope=["src/m1/**"],
                predicted_surfaces=[],
                depends_on_lanes=[],
                parallel_group=0,
            )
        ],
        computed_at="now",
        computed_from="test",
    )


_APPROVED = {"WP01": served_row("approved")}


def _windowed(window: tuple[str, str] | None) -> LanesManifest:
    """The manifest whose single_branch evidence window is *window* (``None``: no planning commit)."""
    manifest = _manifest()
    if window is not None:
        manifest.planning_commit_sha, manifest.mission_branch = window
    return manifest


def _refuse(
    repo: Path,
    fd: Path,
    window: tuple[str, str] | None,
    *,
    is_single_branch: bool = True,
    work_packages: dict[str, dict[str, str]] = _APPROVED,
) -> str | None:
    report = wp_evidence.evaluate_evidence(repo, fd, _windowed(window), work_packages, (), events=list, is_single_branch=is_single_branch)
    return report.refusal


def _event(event_id: str, at: str, from_lane: str, to_lane: str, actor: str) -> dict[str, object]:
    return {
        "event_id": event_id,
        "at": at,
        "wp_id": "WP01",
        "from_lane": from_lane,
        "to_lane": to_lane,
        "actor": actor,
        "evidence": None,
        "execution_mode": "direct_repo",
        "feature_slug": "fx",
        "force": False,
        "reason": None,
        "review_ref": None,
    }


def _write_events(fd: Path, events: list[dict[str, object]]) -> None:
    """Write a minimal status.events.jsonl the role projections can read."""
    seed_status_rows(fd, events)


def test_mirrored_owned_match_stays_in_lockstep_with_cli_layer() -> None:
    """N3: the mirrored owned-files match must agree with the CLI-layer original so they can't drift."""
    from specify_cli.cli.commands.agent import tasks_move_task as mt
    from specify_cli.ownership.matching import matches_owned

    cases = [
        ("src/m1/deep/x.py", ("src/m1/**",)),
        ("src/m1/x.py", ("src/m1/**",)),
        ("src/m2/x.py", ("src/m1/**",)),
        ("a/b/c.py", ("a/b/*",)),
        ("./src/m1/y.py", ("src/m1/**",)),
    ]
    for path, patterns in cases:
        assert matches_owned(path, patterns) == mt._mt_matches_owned_file(path, patterns)


# ---------------------------------------------------------------------------
# #6324 review nit (#5): single_branch_evidence_window takes assume_single_branch
# to skip the redundant meta.json read when the caller already resolved topology.
# ---------------------------------------------------------------------------


def _write_single_branch_meta(feature_dir: Path) -> None:
    feature_dir.mkdir(parents=True, exist_ok=True)
    (feature_dir / "meta.json").write_text(
        json.dumps({"mission_slug": "fx", "topology": "single_branch"}),
        encoding="utf-8",
    )


def test_evidence_window_resolves_for_single_branch_meta(tmp_path: Path) -> None:
    from dataclasses import replace

    from specify_cli.lanes.single_branch_landing import is_single_branch_mission, single_branch_evidence_window

    repo = _repo(tmp_path)
    _write_single_branch_meta(repo / "kitty-specs" / "fx")
    base = _git(repo, "rev-parse", "HEAD")
    manifest = replace(_manifest(), planning_commit_sha=base)

    assert is_single_branch_mission(repo, manifest) is True
    assert single_branch_evidence_window(repo, manifest) == (base, "main")


def test_evidence_window_assume_single_branch_skips_topology_read(tmp_path: Path) -> None:
    """assume_single_branch=True computes the window without reading meta.json.

    No meta.json is written, so ``is_single_branch_mission`` is False and the DEFAULT
    path returns None; passing ``assume_single_branch=True`` (as a caller that already
    confirmed topology does) bypasses that read and returns the manifest window.
    """
    from dataclasses import replace

    from specify_cli.lanes.single_branch_landing import is_single_branch_mission, single_branch_evidence_window

    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    manifest = replace(_manifest(), planning_commit_sha=base)

    assert is_single_branch_mission(repo, manifest) is False  # no meta.json
    assert single_branch_evidence_window(repo, manifest) is None
    assert single_branch_evidence_window(repo, manifest, assume_single_branch=True) == (base, "main")


def test_evidence_window_none_without_planning_commit_even_when_assumed(tmp_path: Path) -> None:
    from specify_cli.lanes.single_branch_landing import single_branch_evidence_window

    repo = _repo(tmp_path)
    manifest = _manifest()  # planning_commit_sha defaults to None
    assert single_branch_evidence_window(repo, manifest, assume_single_branch=True) is None
