"""FR-044 / NFR-002 / NFR-005 / SC-009: the status exclusion of existing lane worktrees.

Mission ``lane-worktree-model-hardening-01M6QY1M`` WP10 (S6). Existing lane
worktrees, created before the one lane-checkout helper excluded the Mission's
status files, are brought in line through that helper's one exclusion
authority. Per worktree the outcome is exactly one of ``excluded``,
``flagged_redundant``, ``refused_lane_only_events``, ``skipped_mid_operation``
and ``already_excluded``. An event id held only by a lane copy is reported and
the worktree is left untouched: an event is never dropped (C-009).
``spec-kitty doctor sparse-checkout --fix`` is the command that applies it.

Portable on Linux and Windows (NFR-008): git's own commands, ``pathlib`` paths,
no symlinks, no case-sensitivity assumptions.

Outcomes are compared by value.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from specify_cli.lanes.models import ExecutionLane, LanesManifest
from specify_cli.lanes.persistence import write_lanes_json
from specify_cli.lanes.lane_status_exclusion import (
    LaneCheckoutMigrationItem,
    lane_checkouts_lacking_exclusion,
    migrate_lane_checkouts,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_MISSION = "s6mig-01M6QY1M"
_MISSION_ID = "01M6QY1MAAAAAAAAAAAAAAAAAA"
_EVENTS = "status.events.jsonl"
_SNAPSHOT = "status.json"


@pytest.fixture(autouse=True)
def _confine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout


def _row(event_id: str) -> str:
    return json.dumps(
        {
            "actor": "claude",
            "at": "2026-11-06T12:00:00+00:00",
            "event_id": event_id,
            "evidence": None,
            "execution_mode": "worktree",
            "mission_slug": _MISSION,
            "force": False,
            "from_lane": "planned",
            "reason": None,
            "review_ref": None,
            "to_lane": "claimed",
            "wp_id": "WP01",
        },
        sort_keys=True,
    )


def _project(tmp_path: Path, lanes: tuple[str, ...] = ("lane-a",), *, legacy: bool = False) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / ".kittify").mkdir()
    (repo / ".kittify" / "metadata.yaml").write_text("spec_kitty:\n  version: 4.0.0rc8\n", encoding="utf-8")
    mission_dir = repo / "kitty-specs" / _MISSION
    mission_dir.mkdir(parents=True)
    meta = {"mission_slug": _MISSION, "mission_id": _MISSION_ID, "topology": "lanes", "target_branch": "main", "mission_type": "software-dev"}
    if legacy:
        del meta["topology"]  # no coordination_branch, no stored topology, not flattened: genuinely pre-SSOT
    (mission_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (mission_dir / _EVENTS).write_text(_row("01M6QY1MEVENT0000000000001") + "\n", encoding="utf-8")
    (mission_dir / _SNAPSHOT).write_text("{}\n", encoding="utf-8")
    write_lanes_json(
        mission_dir,
        LanesManifest(
            version=1,
            mission_slug=_MISSION,
            mission_id=_MISSION_ID,
            mission_branch=f"kitty/mission-{_MISSION}",
            target_branch="main",
            lanes=[ExecutionLane(lane_id=lane, wp_ids=("WP01",), write_scope=(), predicted_surfaces=(), depends_on_lanes=(), parallel_group=0) for lane in lanes],
            computed_at="2026-11-06T12:00:00+00:00",
            computed_from="test",
        ),
    )
    (repo / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed")
    for lane in lanes:
        _git(repo, "worktree", "add", "-q", "-b", f"kitty/mission-{_MISSION}-{lane}", str(repo / ".worktrees" / f"{_MISSION}-{lane}"), "main")
    return repo


def _lane(repo: Path, lane: str = "lane-a") -> Path:
    return repo / ".worktrees" / f"{_MISSION}-{lane}"


def _copy(repo: Path, lane: str = "lane-a") -> Path:
    return _lane(repo, lane) / "kitty-specs" / _MISSION / _EVENTS


def _surface_append(repo: Path, event_id: str) -> None:
    with (repo / "kitty-specs" / _MISSION / _EVENTS).open("a", encoding="utf-8") as handle:
        handle.write(_row(event_id) + "\n")


def _lane_append(repo: Path, event_id: str, lane: str = "lane-a") -> None:
    with _copy(repo, lane).open("a", encoding="utf-8") as handle:
        handle.write(_row(event_id) + "\n")


def _only(repo: Path) -> LaneCheckoutMigrationItem:
    items = migrate_lane_checkouts(repo, dry_run=False)
    assert len(items) == 1, items
    return items[0]


def _lacking(repo: Path) -> bool:
    """Whether some existing lane worktree still lacks the exclusion (nothing is written)."""
    return bool(lane_checkouts_lacking_exclusion(repo, fix=False))


def _sparse_on(worktree: Path) -> bool:
    out = subprocess.run(["git", "-C", str(worktree), "config", "--get", "core.sparseCheckout"], capture_output=True, text=True, check=False).stdout
    return out.strip() == "true"


def _fingerprint(repo: Path) -> dict[str, str]:
    """Hash every file of both checkouts, every ref and every sparse configuration."""
    digest: dict[str, str] = {}
    for root in (repo, _lane(repo)):
        for path in sorted(root.rglob("*")):
            if path.is_file() and ".git" not in path.relative_to(root).parts[:1]:
                digest[str(path)] = path.read_bytes().hex()
    digest["refs"] = _git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    for worktree in (repo, _lane(repo)):
        sparse = Path(_git(worktree, "rev-parse", "--path-format=absolute", "--git-path", "info/sparse-checkout").strip())
        digest[f"sparse:{worktree}"] = sparse.read_text(encoding="utf-8") if sparse.exists() else "<absent>"
        digest[f"sparse-config:{worktree}"] = str(_sparse_on(worktree))
    return digest


def test_excludes_clean_lane_worktree(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    assert _lacking(repo)

    item = _only(repo)

    assert item.outcome == "excluded"
    assert item.lane_id == "lane-a"
    assert _sparse_on(_lane(repo))
    assert not _copy(repo).exists(), "a clean copy leaves the disk"
    assert not _lacking(repo)


def test_flags_redundant_dirty_copy(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    _surface_append(repo, "01M6QY1MEVENT0000000000002")
    _lane_append(repo, "01M6QY1MEVENT0000000000002")

    item = _only(repo)

    assert item.outcome == "flagged_redundant"
    assert item.event_ids_only_in_lane == ()
    assert _sparse_on(_lane(repo))
    assert _copy(repo).exists(), "git keeps a locally modified status file on disk"


def test_refuses_lane_only_event_ids_untouched(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    _lane_append(repo, "01M6QY1MLANEONLY0000000001")
    before = _fingerprint(repo)

    item = _only(repo)

    assert item.outcome == "refused_lane_only_events"
    assert item.event_ids_only_in_lane == ("01M6QY1MLANEONLY0000000001",)
    assert _fingerprint(repo) == before, "a refused worktree is left byte-for-byte untouched"
    assert "01M6QY1MLANEONLY0000000001" in item.render()


def test_skips_mid_rebase(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    lane = _lane(repo)
    (lane / "conflict.txt").write_text("lane\n", encoding="utf-8")
    _git(lane, "add", "conflict.txt")
    _git(lane, "commit", "-q", "-m", "lane side")
    (repo / "conflict.txt").write_text("main\n", encoding="utf-8")
    _git(repo, "add", "conflict.txt")
    _git(repo, "commit", "-q", "-m", "main side")
    subprocess.run(["git", "-C", str(lane), "rebase", "main"], capture_output=True, text=True, check=False)
    before = _fingerprint(repo)

    item = _only(repo)

    assert item.outcome == "skipped_mid_operation"
    assert _fingerprint(repo) == before
    subprocess.run(["git", "-C", str(lane), "rebase", "--abort"], capture_output=True, check=False)


def test_second_run_changes_nothing(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    _surface_append(repo, "01M6QY1MEVENT0000000000003")
    _lane_append(repo, "01M6QY1MEVENT0000000000003")
    migrate_lane_checkouts(repo, dry_run=False)
    after_first = _fingerprint(repo)

    second = migrate_lane_checkouts(repo, dry_run=False)

    assert [item.outcome for item in second] == ["already_excluded"]
    assert _fingerprint(repo) == after_first, "a second run changes 0 files, refs and sparse configurations"


def test_no_event_lost(tmp_path: Path) -> None:
    """NFR-002: every pre-existing event id is on the resolved surface or in the report."""
    repo = _project(tmp_path, lanes=("lane-a", "lane-b"))
    _surface_append(repo, "01M6QY1MEVENT0000000000004")
    _lane_append(repo, "01M6QY1MEVENT0000000000004", "lane-a")
    _lane_append(repo, "01M6QY1MLANEONLY0000000002", "lane-b")
    seen: set[str] = set()
    for lane in ("lane-a", "lane-b"):
        seen |= {json.loads(line)["event_id"] for line in _copy(repo, lane).read_text(encoding="utf-8").splitlines() if line.strip()}

    items = migrate_lane_checkouts(repo, dry_run=False)

    surface = {json.loads(line)["event_id"] for line in (repo / "kitty-specs" / _MISSION / _EVENTS).read_text(encoding="utf-8").splitlines() if line.strip()}
    reported = {event_id for item in items for event_id in item.event_ids_only_in_lane}
    assert seen <= surface | reported, seen - surface - reported
    assert _copy(repo, "lane-b").exists(), "the lane-only copy stays on disk"


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    before = _fingerprint(repo)

    items = migrate_lane_checkouts(repo, dry_run=True)

    assert [item.outcome for item in items] == ["excluded"], "a dry run says what it would do"
    assert _fingerprint(repo) == before


def test_not_a_git_repository_is_not_applicable(tmp_path: Path) -> None:
    project = tmp_path / "plain"
    (project / ".kittify").mkdir(parents=True)
    assert migrate_lane_checkouts(project, dry_run=False) == ()


def test_doctor_names_lanes_lacking_the_exclusion_with_a_remedy(tmp_path: Path) -> None:
    """B2: a lane left unexcluded is reported by ``doctor sparse-checkout``, with its remedy."""
    from specify_cli.cli.commands._sparse_checkout_doctor import LANE_STATUS_NOT_EXCLUDED, find_lanes_lacking_exclusion

    repo = _project(tmp_path, lanes=("lane-a", "lane-b"))
    _lane_append(repo, "01M6QY1MLANEONLY0000000005", "lane-b")

    findings = {finding.lane_id: finding for finding in find_lanes_lacking_exclusion(repo, fix=False)}

    assert set(findings) == {"lane-a", "lane-b"}
    assert all(finding.code == LANE_STATUS_NOT_EXCLUDED for finding in findings.values())
    assert "01M6QY1MLANEONLY0000000005" in findings["lane-b"].detail
    assert "doctor sparse-checkout --fix" in findings["lane-b"].remedy and "spec-kitty upgrade" not in findings["lane-b"].remedy
    assert "doctor sparse-checkout --fix" in findings["lane-a"].remedy
    assert not _sparse_on(_lane(repo, "lane-a")), "a report changes nothing"


def test_doctor_fix_excludes_safe_lanes_and_keeps_reporting_the_refused_one(tmp_path: Path) -> None:
    from specify_cli.cli.commands._sparse_checkout_doctor import find_lanes_lacking_exclusion

    repo = _project(tmp_path, lanes=("lane-a", "lane-b"))
    _lane_append(repo, "01M6QY1MLANEONLY0000000006", "lane-b")
    before = _copy(repo, "lane-b").read_bytes()

    remaining = find_lanes_lacking_exclusion(repo, fix=True)

    assert [finding.lane_id for finding in remaining] == ["lane-b"]
    assert _sparse_on(_lane(repo, "lane-a"))
    assert _copy(repo, "lane-b").read_bytes() == before
    assert find_lanes_lacking_exclusion(repo, fix=False) == remaining


# ---------------------------------------------------------------------------
# #7276 adversarial-review follow-ups: an operator's own sparse patterns, and a
# lane whose exclusion fails, are never silently expanded or recorded as done.
# ---------------------------------------------------------------------------


def _sparse_file(worktree: Path) -> Path:
    raw = Path(_git(worktree, "rev-parse", "--git-path", "info/sparse-checkout").strip())
    return raw if raw.is_absolute() else worktree / raw


def test_non_cone_sparse_lane_keeps_its_patterns_and_gains_the_exclusion(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    lane = _lane(repo)
    _git(lane, "sparse-checkout", "set", "--no-cone", "/kitty-specs/", "/.gitignore")
    assert not (lane / ".kittify").exists()

    item = _only(repo)

    assert item.outcome.value == "excluded"
    lines = _sparse_file(lane).read_text(encoding="utf-8").splitlines()
    assert "/kitty-specs/" in lines and "/.gitignore" in lines and "/*" not in lines
    assert not _copy(repo).exists()
    assert not (lane / ".kittify").exists()  # the operator's restriction is not expanded
    assert _only(repo).outcome.value == "already_excluded"


def test_cone_mode_lane_is_refused_untouched_and_stays_reported(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    lane = _lane(repo)
    _git(lane, "sparse-checkout", "set", "--cone", "kitty-specs")
    before = _sparse_file(lane).read_text(encoding="utf-8")

    item = _only(repo)

    assert item.outcome.value == "refused_sparse_cone"
    assert _sparse_file(lane).read_text(encoding="utf-8") == before
    assert _lacking(repo)


def test_a_lane_whose_exclusion_fails_is_reported_as_failed_and_the_others_are_excluded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from specify_cli.lanes import lane_checkout

    repo = _project(tmp_path, lanes=("lane-a", "lane-b"))
    real = lane_checkout.exclude_lane_status_files

    def _fail_on_a(checkout: Path, mission_dir_name: str) -> None:
        if checkout.name.endswith("lane-a"):
            raise lane_checkout.LaneCheckoutError("git sparse-checkout reapply failed: boom")
        real(checkout, mission_dir_name)

    monkeypatch.setattr(lane_checkout, "exclude_lane_status_files", _fail_on_a)
    items = {item.lane_id: item for item in migrate_lane_checkouts(repo, dry_run=False)}

    assert items["lane-a"].outcome == "failed" and "boom" in items["lane-a"].reason
    assert items["lane-b"].outcome == "excluded"
    assert not _copy(repo, "lane-b").exists()
    assert _copy(repo, "lane-a").exists()


def test_leaves_a_genuinely_legacy_mission_lane_unexcluded(tmp_path: Path) -> None:
    """A legacy Mission keeps writing status into its lane checkout; the exclusion would fail its commit."""
    repo = _project(tmp_path, legacy=True)

    item = _only(repo)

    assert item.outcome == "skipped_legacy_mission"
    assert not _sparse_on(_lane(repo))
    assert _copy(repo).exists(), "the legacy lane keeps its status files on disk"
    assert not _lacking(repo)


def test_still_excludes_a_stored_topology_mission_lane(tmp_path: Path) -> None:
    repo = _project(tmp_path)

    assert _only(repo).outcome == "excluded"


def test_unreadable_lane_worktree_is_failed_not_excluded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A git failure while probing the copy must not read as clean: it would hide lane-only events (C-009)."""
    import kernel.git as kernel_git

    repo = _project(tmp_path)

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise kernel_git.GitCommandError(argv=("status",), cwd=tmp_path, returncode=128, stderr="fatal: unreadable")

    monkeypatch.setattr(kernel_git, "status_entries", _boom)

    item = _only(repo)

    assert item.outcome == "failed"
    assert "unreadable" in item.reason
    assert not _sparse_on(_lane(repo)), "an unreadable lane is not excluded"
    assert _lacking(repo), "it stays reported"
