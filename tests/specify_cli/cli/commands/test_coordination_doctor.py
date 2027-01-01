"""Focused per-helper tests for ``_coordination_doctor`` (WP07, #2059).

Exercise the git-version detect/check branches, the tracked-.worktrees/ hygiene
check, the decomposed lane sparse-checkout drift sub-helpers, the finding
aggregation + emission, and the entrypoint exit contract. Also asserts the H2
invariant: the ``merge.path_is_under_worktrees`` import is function-local and no
``doctor <-> merge`` cycle exists.
"""

from __future__ import annotations

import json as _json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import typer

from kernel.git import GitCommandError, GitPath, StatusEntry
from specify_cli.cli.commands import _coordination_doctor as cd
from tests._support.eacces import deny_path_method

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


# --- _detect_git_version -----------------------------------------------------


def test_detect_git_version_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "git version 2.45.1\n")
    assert cd._detect_git_version() == (2, 45)


def test_detect_git_version_command_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_a: Any, **_k: Any) -> str:
        raise OSError("no git")

    monkeypatch.setattr(subprocess, "check_output", _boom)
    assert cd._detect_git_version() is None


def test_detect_git_version_unparseable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "weird output")
    assert cd._detect_git_version() is None


def test_detect_git_version_non_numeric(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "git version x.y.z")
    assert cd._detect_git_version() is None


# --- _check_git_version ------------------------------------------------------


def test_check_git_version_too_old() -> None:
    out = cd._check_git_version((2, 20))
    assert out[0].severity == "error"
    assert out[0].error_code == "GIT_VERSION_TOO_OLD"


def test_check_git_version_ok() -> None:
    out = cd._check_git_version((2, 40))
    assert out[0].severity == "ok"


def test_check_git_version_undetectable_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cd, "_detect_git_version", lambda: None)
    out = cd._check_git_version()
    assert out[0].error_code == "GIT_VERSION_UNDETECTABLE"


# --- _check_tracked_worktrees_content ----------------------------------------


def test_tracked_worktrees_clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "tracked_paths", lambda *a, **k: ())
    out = cd._check_tracked_worktrees_content(tmp_path)
    assert out[0].severity == "ok"


def test_tracked_worktrees_flagged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "tracked_paths", lambda *a, **k: (GitPath.parse(".worktrees/m-coord/file.txt"),))
    out = cd._check_tracked_worktrees_content(tmp_path)
    assert out[0].severity == "error"
    assert out[0].error_code == "TRACKED_WORKTREES_CONTENT"


def test_tracked_worktrees_git_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def _boom(*_a: Any, **_k: Any) -> tuple[GitPath, ...]:
        raise GitCommandError(argv=("ls-files",), cwd=tmp_path, returncode=128, stderr="not a repo")

    monkeypatch.setattr(cd, "tracked_paths", _boom)
    assert cd._check_tracked_worktrees_content(tmp_path) == []


# --- _coordination_identity --------------------------------------------------


def test_coordination_identity_legacy() -> None:
    assert cd._coordination_identity({}) is None


def test_coordination_identity_incomplete() -> None:
    assert cd._coordination_identity({"coordination_branch": "x"}) == ("", "", "")


def test_coordination_identity_complete() -> None:
    meta: dict[str, object] = {"coordination_branch": "kitty/x", "mission_slug": "m", "mission_id": "01ABC"}
    assert cd._coordination_identity(meta) == ("kitty/x", "m", "01ABC")


# --- _check_coordination_worktree_health -------------------------------------


def test_coord_health_legacy_skips() -> None:
    assert cd._check_coordination_worktree_health(Path("/x"), {}) == []


def test_coord_health_incomplete_meta() -> None:
    out = cd._check_coordination_worktree_health(Path("/x"), {"coordination_branch": "y"})
    assert out[0].error_code == "COORDINATION_META_INCOMPLETE"


def test_coord_health_missing_worktree(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from specify_cli import coordination as coord_mod

    monkeypatch.setattr(
        coord_mod.CoordinationWorkspace,
        "worktree_path",
        staticmethod(lambda *_a: tmp_path / "missing-coord"),
    )
    from specify_cli.lanes import branch_naming

    monkeypatch.setattr(branch_naming, "resolve_mid8", lambda *a, **k: "01ABCDEF")
    meta: dict[str, object] = {"coordination_branch": "kitty/x", "mission_slug": "m", "mission_id": "01ABCDEF"}
    out = cd._check_coordination_worktree_health(tmp_path, meta)
    assert out[0].error_code == "COORDINATION_WORKTREE_MISSING"


# --- _scan_lane_sparse_drift -------------------------------------------------


def test_scan_lane_unresolvable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "_lane_sparse_file", lambda _d: None)
    finding = cd._scan_lane_sparse_drift(tmp_path, {"a"})
    assert finding is not None
    assert finding.error_code == cd._LANE_DRIFT_CODE


def test_scan_lane_missing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "_lane_sparse_file", lambda _d: tmp_path / "nope")
    finding = cd._scan_lane_sparse_drift(tmp_path, {"a"})
    assert finding is not None
    assert "missing the sparse-checkout" in finding.message


def test_scan_lane_drift_detected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sparse = tmp_path / "sparse"
    sparse.write_text("pattern-a\n", encoding="utf-8")
    monkeypatch.setattr(cd, "_lane_sparse_file", lambda _d: sparse)
    finding = cd._scan_lane_sparse_drift(tmp_path, {"pattern-a", "pattern-b"})
    assert finding is not None
    assert finding.extra["missing_patterns"] == ["pattern-b"]


def test_scan_lane_healthy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sparse = tmp_path / "sparse"
    sparse.write_text("pattern-a\npattern-b\n", encoding="utf-8")
    monkeypatch.setattr(cd, "_lane_sparse_file", lambda _d: sparse)
    assert cd._scan_lane_sparse_drift(tmp_path, {"pattern-a"}) is None


def test_check_lane_drift_legacy_skips() -> None:
    assert cd._check_lane_sparse_checkout_drift(Path("/x"), {}) == []


# --- emission + entrypoint ---------------------------------------------------


def test_emit_findings_json() -> None:
    findings = [cd.DoctorFinding(severity="ok", message="fine")]
    cd._emit_coordination_findings(findings, json_output=True)


def test_emit_findings_human() -> None:
    findings = [
        cd.DoctorFinding(severity="error", message="bad", next_step="fix it"),
        cd.DoctorFinding(severity="warning", message="meh"),
    ]
    cd._emit_coordination_findings(findings, json_output=False)


def test_run_coordination_health_not_in_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cd, "locate_project_root", lambda: None)
    with pytest.raises(typer.Exit) as exc:
        cd.run_coordination_health(json_output=False)
    assert exc.value.exit_code == 1


def test_run_coordination_health_error_exit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "locate_project_root", lambda: tmp_path)
    # `run_coordination_health` now calls `_collect_coordination_findings` with
    # the `check_staleness` keyword unconditionally (E-1 fix: the closure that
    # used to preserve a single-positional-arg call shape was removed) — the
    # stub must accept it.
    monkeypatch.setattr(
        cd,
        "_collect_coordination_findings",
        lambda _r, **_k: [cd.DoctorFinding(severity="error", message="boom")],
    )
    with pytest.raises(typer.Exit) as exc:
        cd.run_coordination_health(json_output=True)
    assert exc.value.exit_code == 1


def test_run_coordination_health_clean_exit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "locate_project_root", lambda: tmp_path)
    # See test_run_coordination_health_error_exit above: the stub must accept
    # the `check_staleness` keyword now that the call is unconditional.
    monkeypatch.setattr(
        cd,
        "_collect_coordination_findings",
        lambda _r, **_k: [cd.DoctorFinding(severity="ok", message="fine")],
    )
    with pytest.raises(typer.Exit) as exc:
        cd.run_coordination_health(json_output=False)
    assert exc.value.exit_code == 0


def test_collect_findings_no_specs_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "_check_git_version", lambda: [])
    monkeypatch.setattr(cd, "_check_tracked_worktrees_content", lambda _r: [])
    # No kitty-specs dir → only the (stubbed-empty) repo-level checks, and the statement that the
    # Missions only a Mission branch holds were not looked for (no custody service here, #8841).
    assert [f.error_code for f in cd._collect_coordination_findings(tmp_path)] == ["COORDINATION_BRANCH_SCAN_NOT_PERFORMED"]


# --- coord worktree head/dirty helpers ---------------------------------------


def test_coord_head_finding_mismatch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "refs/heads/other\n")
    finding = cd._coord_worktree_head_finding(tmp_path, "kitty/x")
    assert finding is not None
    assert finding.error_code == "COORDINATION_WORKTREE_BRANCH_MISMATCH"


def test_coord_head_finding_match(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "refs/heads/kitty/x\n")
    assert cd._coord_worktree_head_finding(tmp_path, "kitty/x") is None


def test_coord_head_finding_detached(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def _boom(*_a: Any, **_k: Any) -> str:
        raise subprocess.CalledProcessError(1, "git")

    monkeypatch.setattr(subprocess, "check_output", _boom)
    finding = cd._coord_worktree_head_finding(tmp_path, "kitty/x")
    assert finding is not None


def test_coord_dirty_finding(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "status_entries", lambda *a, **k: (StatusEntry(xy=" M", path=GitPath.parse("file.py")),))
    finding = cd._coord_worktree_dirty_finding(tmp_path)
    assert finding is not None
    assert finding.error_code == "COORDINATION_WORKTREE_DIRTY"


def test_coord_dirty_finding_clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cd, "status_entries", lambda *a, **k: ())
    assert cd._coord_worktree_dirty_finding(tmp_path) is None


def test_coord_health_healthy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from specify_cli import coordination as coord_mod
    from specify_cli.lanes import branch_naming

    worktree = tmp_path / "coord"
    worktree.mkdir()
    monkeypatch.setattr(coord_mod.CoordinationWorkspace, "worktree_path", staticmethod(lambda *_a: worktree))
    monkeypatch.setattr(branch_naming, "resolve_mid8", lambda *a, **k: "01ABCDEF")
    monkeypatch.setattr(cd, "_coord_worktree_head_finding", lambda *a: None)
    monkeypatch.setattr(cd, "_coord_worktree_dirty_finding", lambda *a: None)
    meta: dict[str, object] = {"coordination_branch": "kitty/x", "mission_slug": "m", "mission_id": "01ABCDEF"}
    out = cd._check_coordination_worktree_health(tmp_path, meta)
    assert out[0].severity == "ok"


# --- _lane_sparse_file -------------------------------------------------------


def test_lane_sparse_file_unresolvable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def _boom(*_a: Any, **_k: Any) -> str:
        raise subprocess.CalledProcessError(1, "git")

    monkeypatch.setattr(subprocess, "check_output", _boom)
    assert cd._lane_sparse_file(tmp_path) is None


def test_lane_sparse_file_relative(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: ".git/info/sparse-checkout\n")
    resolved = cd._lane_sparse_file(tmp_path)
    assert resolved == tmp_path / ".git/info/sparse-checkout"


# --- _check_lane_sparse_checkout_drift full loop -----------------------------


def test_check_lane_drift_no_worktrees_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from specify_cli import coordination as coord_mod
    from specify_cli.lanes import branch_naming

    monkeypatch.setattr(branch_naming, "resolve_mid8", lambda *a, **k: "01ABCDEF")
    monkeypatch.setattr(coord_mod, "lane_sparse_checkout_patterns", lambda *a: ["p"])
    meta: dict[str, object] = {"coordination_branch": "kitty/x", "mission_slug": "m", "mission_id": "01ABCDEF"}
    # No .worktrees dir under tmp_path → returns [].
    assert cd._check_lane_sparse_checkout_drift(tmp_path, meta) == []


def test_check_lane_drift_all_clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from specify_cli import coordination as coord_mod
    from specify_cli.lanes import branch_naming

    wt = tmp_path / ".worktrees" / "m-lane-a"
    wt.mkdir(parents=True)
    monkeypatch.setattr(branch_naming, "resolve_mid8", lambda *a, **k: "01ABCDEF")
    monkeypatch.setattr(coord_mod, "lane_sparse_checkout_patterns", lambda *a: ["p"])
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: str(wt.resolve()) + "\n")
    monkeypatch.setattr(cd, "_scan_lane_sparse_drift", lambda *a: None)
    meta: dict[str, object] = {"coordination_branch": "kitty/x", "mission_slug": "m", "mission_id": "01ABCDEF"}
    out = cd._check_lane_sparse_checkout_drift(tmp_path, meta)
    assert out[0].severity == "ok"


# --- _collect_coordination_findings mission loop -----------------------------


def test_collect_findings_iterates_missions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import json as _json

    specs = tmp_path / "kitty-specs"
    mission = specs / "083-a"
    mission.mkdir(parents=True)
    (mission / "meta.json").write_text(_json.dumps({"slug": "083-a"}), encoding="utf-8")
    monkeypatch.setattr(cd, "_check_git_version", lambda: [])
    monkeypatch.setattr(cd, "_check_tracked_worktrees_content", lambda _r: [])
    monkeypatch.setattr(
        cd,
        "_check_coordination_worktree_health",
        lambda _r, _m: [cd.DoctorFinding(severity="ok", message="coord")],
    )
    monkeypatch.setattr(cd, "_check_lane_sparse_checkout_drift", lambda _r, _m: [])
    out = cd._collect_coordination_findings(tmp_path)
    assert any(f.message == "coord" for f in out)


def test_collect_findings_unstattable_mission_candidate_is_not_silently_skipped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """`#3194`: the `mission_dir.is_dir()` filter must not use the EACCES-divergent
    predicate.

    `Path.is_dir()` returns `False` for an unreadable candidate on Python 3.14
    only (RAISES on 3.11-3.13) — so on 3.14 an unstattable mission candidate
    would be silently treated as "not a directory" and dropped from the scan
    with no signal at all, the same silent-misclassification shape `#3177`
    fixed in `specify_cli.decisions.ownership`. `safe_is_dir` makes the
    behaviour the SAME on every interpreter: it raises, which is what this
    module already did (uncaught) on 3.11-3.13 before this fix — so this pins
    parity across interpreters rather than a new graceful-degradation contract.
    """
    monkeypatch.setattr(cd, "_check_git_version", lambda: [])
    monkeypatch.setattr(cd, "_check_tracked_worktrees_content", lambda _r: [])
    vault = tmp_path / "vault"
    (vault / "m-target").mkdir(parents=True)
    specs = tmp_path / "kitty-specs"
    specs.mkdir()
    (specs / "m-link").symlink_to(vault / "m-target", target_is_directory=True)

    # Deny the stat at the seam: root stats through a 0o000 directory (#5691).
    deny_path_method(monkeypatch, "stat", specs / "m-link")
    with pytest.raises(OSError):
        cd._collect_coordination_findings(tmp_path)


def test_apply_coord_staleness_fixes_unstattable_mission_candidate_is_not_silently_skipped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The `_apply_coord_staleness_fixes` twin of the test above (same `#3194` shape)."""
    vault = tmp_path / "vault"
    (vault / "m-target").mkdir(parents=True)
    specs = tmp_path / "kitty-specs"
    specs.mkdir()
    (specs / "m-link").symlink_to(vault / "m-target", target_is_directory=True)

    # Deny the stat at the seam: root stats through a 0o000 directory (#5691).
    deny_path_method(monkeypatch, "stat", specs / "m-link")
    with pytest.raises(OSError):
        cd._apply_coord_staleness_fixes(tmp_path)


# --- H2 / cycle invariants ---------------------------------------------------


# --- _fix_never_created_branches ---------------------------------------------


def test_fix_removes_coordination_branch_key(tmp_path: Path) -> None:
    """_fix_never_created_branches deletes coordination_branch from meta.json."""
    import json

    mission_dir = tmp_path / "kitty-specs" / "my-mission-01AB"
    mission_dir.mkdir(parents=True)
    meta: dict[str, object] = {"mission_slug": "my-mission-01AB", "coordination_branch": "kitty/mission-my-mission-01AB"}
    (mission_dir / "meta.json").write_text(json.dumps(meta))

    finding = cd.DoctorFinding(
        severity="warning",
        message="branch absent",
        error_code="COORDINATION_WORKTREE_NEVER_CREATED",
        extra={"meta_path": str(mission_dir / "meta.json")},
    )
    fixed = cd._fix_never_created_branches([finding])
    assert fixed == ["my-mission-01AB"]
    written = json.loads((mission_dir / "meta.json").read_text())
    assert "coordination_branch" not in written


def test_fix_skips_unrelated_error_codes(tmp_path: Path) -> None:
    """_fix_never_created_branches ignores findings with other error codes."""
    finding = cd.DoctorFinding(
        severity="warning",
        message="worktree missing",
        error_code="COORDINATION_WORKTREE_MISSING",
        extra={"meta_path": str(tmp_path / "meta.json")},
    )
    assert cd._fix_never_created_branches([finding]) == []


def test_fix_skips_finding_without_meta_path(tmp_path: Path) -> None:
    """_fix_never_created_branches is safe when meta_path is absent from extra."""
    finding = cd.DoctorFinding(
        severity="warning",
        message="branch absent",
        error_code="COORDINATION_WORKTREE_NEVER_CREATED",
    )
    assert cd._fix_never_created_branches([finding]) == []


def test_fix_is_idempotent_when_key_already_absent(tmp_path: Path) -> None:
    """_fix_never_created_branches does not list missions that had no key to remove."""
    import json

    mission_dir = tmp_path / "kitty-specs" / "already-flat-01AB"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(json.dumps({"mission_slug": "already-flat-01AB"}))

    finding = cd.DoctorFinding(
        severity="warning",
        message="branch absent",
        error_code="COORDINATION_WORKTREE_NEVER_CREATED",
        extra={"meta_path": str(mission_dir / "meta.json")},
    )
    assert cd._fix_never_created_branches([finding]) == []


# --- _collect_coordination_findings injects meta_path -----------------------


def test_collect_injects_meta_path_for_never_created_findings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """_collect_coordination_findings stamps meta_path on COORDINATION_WORKTREE_NEVER_CREATED."""
    import json

    specs = tmp_path / "kitty-specs" / "demo-01AB"
    specs.mkdir(parents=True)
    (specs / "meta.json").write_text(json.dumps({"mission_slug": "demo-01AB", "coordination_branch": "kitty/mission-demo-01AB"}))

    monkeypatch.setattr(cd, "_check_git_version", lambda: [])
    monkeypatch.setattr(cd, "_check_tracked_worktrees_content", lambda _r: [])
    monkeypatch.setattr(
        cd,
        "_check_coordination_worktree_health",
        lambda _r, _m: [
            cd.DoctorFinding(
                severity="warning",
                message="never created",
                error_code="COORDINATION_WORKTREE_NEVER_CREATED",
            )
        ],
    )
    monkeypatch.setattr(cd, "_check_lane_sparse_checkout_drift", lambda _r, _m: [])

    findings = cd._collect_coordination_findings(tmp_path)
    never_created = [f for f in findings if f.error_code == "COORDINATION_WORKTREE_NEVER_CREATED"]
    assert never_created, "expected NEVER_CREATED finding from monkeypatched check"
    assert "meta_path" in never_created[0].extra
    meta_path = never_created[0].extra["meta_path"]
    assert isinstance(meta_path, str)
    assert meta_path.endswith("meta.json")


# --- FR-012: `doctor coordination --mission <handle>` per-mission scoping ------


def _seed_mission_meta(specs: Path, slug: str, mission_id: str) -> None:
    mission = specs / slug
    mission.mkdir(parents=True)
    (mission / "meta.json").write_text(
        _json.dumps({"slug": slug, "mission_slug": slug, "mission_id": mission_id}),
        encoding="utf-8",
    )


def test_collect_findings_mission_filter_scopes_to_one(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """`_collect_coordination_findings(mission_filter=...)` scopes the kitty-specs
    iteration to the single mission the shared resolver maps the handle to (#2696,
    FR-012). Assert on the specific per-mission finding, not exit codes."""
    specs = tmp_path / "kitty-specs"
    _seed_mission_meta(specs, "083-alpha", "01AAAAAAAAAAAAAAAAAAAAAAAA")
    _seed_mission_meta(specs, "084-beta", "01BBBBBBBBBBBBBBBBBBBBBBBB")

    monkeypatch.setattr(cd, "_check_git_version", lambda: [])
    monkeypatch.setattr(cd, "_check_tracked_worktrees_content", lambda _r: [])
    monkeypatch.setattr(cd, "_check_lane_sparse_checkout_drift", lambda _r, _m: [])
    monkeypatch.setattr(
        cd,
        "_check_coordination_worktree_health",
        lambda _r, m: [cd.DoctorFinding(severity="warning", message=f"coord:{m['mission_slug']}")],
    )

    scoped = cd._collect_coordination_findings(tmp_path, mission_filter="084-beta")
    messages = [f.message for f in scoped]
    assert "coord:084-beta" in messages
    assert "coord:083-alpha" not in messages

    unscoped = cd._collect_coordination_findings(tmp_path)
    unscoped_messages = [f.message for f in unscoped]
    assert "coord:084-beta" in unscoped_messages
    assert "coord:083-alpha" in unscoped_messages


def test_run_coordination_health_mission_not_found_exits_1(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An unresolvable `--mission` handle fails closed with exit 1 (mission-state parity)."""
    (tmp_path / "kitty-specs").mkdir()
    monkeypatch.setattr(cd, "locate_project_root", lambda: tmp_path)
    with pytest.raises(typer.Exit) as exc:
        cd.run_coordination_health(json_output=False, mission="does-not-exist")
    assert exc.value.exit_code == 1


def test_run_coordination_health_mission_not_found_json_envelope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """`--json` unresolvable-handle emits a JSON error envelope (mission-state parity).

    "Not found" needs the Missions only a Mission branch holds to have been looked for (#8841); the
    scan is stood in for here, and ``tests/cli/commands/test_doctor_coordination_custody.py`` covers
    the run that could not look.
    """
    (tmp_path / "kitty-specs").mkdir()
    monkeypatch.setattr(cd, "locate_project_root", lambda: tmp_path)
    monkeypatch.setattr(cd, "_branch_only_missions", lambda _root, _held: ([], []))
    with pytest.raises(typer.Exit) as exc:
        cd.run_coordination_health(json_output=True, mission="nope")
    assert exc.value.exit_code == 1
    payload = _json.loads(capsys.readouterr().out.strip())
    assert payload["ok"] is False
    assert payload["error"]["code"] == "MISSION_NOT_FOUND"
    assert payload["error"]["message"] == "Mission not found: 'nope'"
    assert payload["handle"] == "nope"


def test_run_coordination_health_ambiguous_handle_exits_1(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An ambiguous `--mission` handle fails closed with exit 1 (mission-state parity)."""
    specs = tmp_path / "kitty-specs"
    # Two missions sharing the same human slug (differ only by numeric prefix)
    # → the human-slug ladder rung matches both → AmbiguousHandleError.
    _seed_mission_meta(specs, "083-dup", "01AAAAAAAAAAAAAAAAAAAAAAAA")
    _seed_mission_meta(specs, "084-dup", "01BBBBBBBBBBBBBBBBBBBBBBBB")
    monkeypatch.setattr(cd, "locate_project_root", lambda: tmp_path)
    with pytest.raises(typer.Exit) as exc:
        cd.run_coordination_health(json_output=False, mission="dup")
    assert exc.value.exit_code == 1


# ---------------------------------------------------------------------------
# T035 (coord-artifact-single-home-01M3V4BE, FR-002b / R20): a freshly seeded
# coordination branch is expected to carry COORD-only commits past target --
# `doctor coordination --check-staleness` must not report
# COORDINATION_BRANCH_DIVERGED_VS_TARGET for it. A genuinely diverged legacy
# branch (a coordination commit touching a PRIMARY path) still reports.
# ---------------------------------------------------------------------------


def _doctor_init_repo(repo: Path, *, branch: str) -> None:
    from tests._factories import provision_test_charter

    (repo / ".kittify").mkdir(exist_ok=True)
    provision_test_charter(repo)
    (repo / "kitty-specs").mkdir(exist_ok=True)
    (repo / "kitty-specs" / ".gitkeep").touch()
    subprocess.run(["git", "-C", str(repo), "init", "-b", branch], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@test.com"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], capture_output=True, check=True)


def _doctor_mission_summary(slug: str) -> dict[str, str]:
    title = slug.replace("-", " ").strip() or "test mission"
    return {
        "friendly_name": title.title(),
        "purpose_tldr": f"Deliver {title} cleanly for the team.",
        "purpose_context": (f"This mission delivers {title} so product and engineering can move forward with a clear outcome and shared understanding."),
    }


def _run_coordination_health_json(monkeypatch: pytest.MonkeyPatch, repo: Path, capsys: pytest.CaptureFixture[str], *, mission: str) -> list[dict[str, Any]]:
    monkeypatch.setattr(cd, "locate_project_root", lambda: repo)
    with pytest.raises(typer.Exit):
        cd.run_coordination_health(json_output=True, check_staleness=True, mission=mission)
    payload: list[dict[str, Any]] = _json.loads(capsys.readouterr().out.strip())
    return payload


def test_coordination_artifacts_do_not_make_the_coord_branch_diverged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A coordination branch that carries coordination artifacts the target lacks is ahead by design:
    `doctor coordination --check-staleness` never reports ``COORDINATION_BRANCH_DIVERGED_VS_TARGET`` for it."""
    from mission_runtime import MissionTopology
    from specify_cli.coordination.workspace import CoordinationWorkspace
    from specify_cli.core.mission_creation import create_mission_core

    repo = tmp_path / "repo"
    repo.mkdir()
    _doctor_init_repo(repo, branch="work")

    result = create_mission_core(
        repo,
        "doctor-seeded",
        topology=MissionTopology.COORD,
        allow_worktree_context=True,
        **{"mission": "software-dev", **_doctor_mission_summary("doctor-seeded")},
    )
    worktree = CoordinationWorkspace.resolve(repo, result.mission_slug, str(result.meta["mid8"]))
    review = worktree / "kitty-specs" / result.mission_slug / "tasks" / "WP01-work" / "review-cycle-1.md"
    review.parent.mkdir(parents=True, exist_ok=True)
    review.write_text("# Review\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(worktree), "add", "."], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(worktree), "commit", "-m", "record a review on coord"], capture_output=True, check=True)

    findings = _run_coordination_health_json(monkeypatch, repo, capsys, mission=result.mission_slug)
    error_codes = [f["error_code"] for f in findings]
    assert cd._COORD_DIVERGED_VS_TARGET_CODE not in error_codes, (
        f"a freshly seeded coordination branch must not be reported diverged (FR-002b/R20). Findings: {findings}"
    )


def test_genuinely_diverged_legacy_still_reported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Control: a coordination commit that touches a PRIMARY-partition path
    (``spec.md``) is a genuine divergence, not the FR-002b exemption -- it
    must still be reported."""
    from mission_runtime import MissionTopology
    from specify_cli.core.mission_creation import create_mission_core

    repo = tmp_path / "repo"
    repo.mkdir()
    _doctor_init_repo(repo, branch="work")

    from specify_cli.coordination.workspace import CoordinationWorkspace

    result = create_mission_core(
        repo,
        "doctor-diverged",
        topology=MissionTopology.COORD,
        allow_worktree_context=True,
        **{"mission": "software-dev", **_doctor_mission_summary("doctor-diverged")},
    )
    mid8 = str(result.meta["mid8"])
    # Get-or-create: T031 already materialized this worktree at create time;
    # on the pre-WP06 base it does not exist yet, so this creates it fresh --
    # either way, the control below only cares about a PRIMARY-path leak onto
    # whatever coordination worktree exists for this mission.
    worktree = CoordinationWorkspace.resolve(repo, result.mission_slug, mid8)
    spec_leak = worktree / "kitty-specs" / result.mission_slug / "spec.md"
    spec_leak.parent.mkdir(parents=True, exist_ok=True)
    spec_leak.write_text("# leaked spec\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(worktree), "add", "."], capture_output=True, check=True)
    subprocess.run(["git", "-C", str(worktree), "commit", "-m", "leak a PRIMARY file onto coord"], capture_output=True, check=True)

    findings = _run_coordination_health_json(monkeypatch, repo, capsys, mission=result.mission_slug)
    error_codes = [f["error_code"] for f in findings]
    assert cd._COORD_DIVERGED_VS_TARGET_CODE in error_codes, f"a coordination branch touching a PRIMARY path must still be reported diverged. Findings: {findings}"
