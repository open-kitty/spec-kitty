"""A real repository for ``create_mission_core`` tests, and a read of its observable state.

:func:`build_repo` gives a provisioned repository (one commit on ``main``, an ``origin``
whose ``origin/HEAD`` names ``main``, the test charter and the pinned Mission Type
definitions committed) checked out on ``topic`` or on the branch asked for.
:func:`observe_state` reads what a create can change -- branches, worktrees, HEAD and
``git status`` per checkout, every Mission directory's ``meta.json`` and file tree, the
status-log event sequence and the commits each moved branch gained -- so a test can
assert that a refused create left the repository exactly as it found it
(``observe_state(...) == before``). It is a comparison of two live reads in one test,
never a stored reference.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from tests._factories import provision_test_charter
from tests._support.git_template import clone_template


PRIMARY_BRANCH = "main"
TOPIC_BRANCH = "topic"
_KITTY_SPECS = "kitty-specs"
_STATUS_LOG = "status.events.jsonl"
_DETACHED = "(detached)"


def git(cwd: Path, *args: str, check: bool = True) -> str:
    """Run ``git`` in *cwd* and return its stdout (raises on failure when *check*)."""
    completed = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)
    return completed.stdout


def write_protected_branches(repo: Path, branches: Sequence[str]) -> None:
    """Append ``protection.protected_branches: [...]`` to ``.kittify/config.yaml``.

    A frozen local copy of the protected-branches writer: a
    separate top-level YAML key after the provisioned
    ``mission_type_activations`` block.
    """
    config_path = repo / ".kittify" / "config.yaml"
    existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    protected_lines = "".join(f"    - {branch}\n" for branch in branches)
    config_path.write_text(existing + f"\nprotection:\n  protected_branches:\n{protected_lines}", encoding="utf-8")


def commit_kittify(repo: Path, message: str = "chore(fixture): provision charter") -> None:
    """Commit the ``.kittify/`` directory on the current branch."""
    git(repo, "add", ".kittify")
    git(repo, "commit", "-m", message)


def build_repo(
    tmp_root: Path,
    *,
    target: str = TOPIC_BRANCH,
    protected: Sequence[str] = (),
    origin_head: bool = True,
) -> Path:
    """A provisioned repository at ``<tmp_root>/repo`` on branch *target*.

    ``clone_template`` gives one commit on ``main`` with an ``origin`` whose
    ``origin/HEAD`` names ``main``. The charter (plus *protected* as
    ``protection.protected_branches``) is committed on ``main``; then *target*
    is checked out (created from ``main``) when it is not ``main``.
    ``origin_head=False`` deletes ``refs/remotes/origin/HEAD``.
    """
    repo = clone_template(tmp_root / "repo")
    provision_test_charter(repo)
    if protected:
        write_protected_branches(repo, protected)
    commit_kittify(repo)
    if not origin_head:
        git(repo, "remote", "set-head", "origin", "--delete")
    if target != PRIMARY_BRANCH:
        git(repo, "checkout", "-b", target)
    return repo


def branch_tips(repo: Path) -> dict[str, str]:
    """``{branch: sha}`` for every local branch."""
    out = git(repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")
    return dict(line.split(" ", 1) for line in out.splitlines() if line)


def _worktrees(repo: Path) -> list[tuple[Path, str]]:
    """``(path, branch-or-'(detached)')`` per registered worktree, main checkout first."""
    entries: list[tuple[Path, str]] = []
    path: Path | None = None
    branch = _DETACHED
    for line in [*git(repo, "worktree", "list", "--porcelain").splitlines(), ""]:
        if line.startswith("worktree "):
            path = Path(line.removeprefix("worktree "))
            branch = _DETACHED
        elif line.startswith("branch "):
            branch = line.removeprefix("branch refs/heads/")
        elif not line and path is not None:
            entries.append((path, branch))
            path = None
    return entries[:1] + sorted(entries[1:])


def _head(checkout: Path) -> str:
    completed = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=checkout, capture_output=True, text=True, check=False)
    return completed.stdout.strip() if completed.returncode == 0 else _DETACHED


def _new_commits(repo: Path, base_tips: dict[str, str]) -> dict[str, list[dict[str, list[str]]]]:
    """Full messages (``%B`` lines) and changed paths of the commits each moved branch gained."""
    after = branch_tips(repo)
    known = sorted(set(base_tips.values()))
    moved: dict[str, list[dict[str, list[str]]]] = {}
    for branch, tip in sorted(after.items()):
        if base_tips.get(branch) == tip:
            continue
        shas = git(repo, "rev-list", "--reverse", tip, "--not", *known).split() if known else git(repo, "rev-list", "--reverse", tip).split()
        moved[branch] = [
            {
                "message": git(repo, "log", "-1", "--format=%B", sha).strip().splitlines(),
                "paths": sorted(git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha).split()),
            }
            for sha in shas
        ]
    return moved


def _tree(directory: Path) -> list[str]:
    """Sorted paths under *directory*; directories carry a trailing ``/``."""
    return sorted(f"{p.relative_to(directory).as_posix()}{'/' if p.is_dir() else ''}" for p in directory.rglob("*"))


def _read_meta(meta_path: Path) -> tuple[Any, list[str] | None]:
    try:
        parsed = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return meta_path.read_text(encoding="utf-8"), None
    return parsed, list(parsed) if isinstance(parsed, dict) else None


def _missions(checkout: Path, label: str) -> dict[str, dict[str, Any]]:
    specs = checkout / _KITTY_SPECS
    if not specs.is_dir():
        return {}
    missions: dict[str, dict[str, Any]] = {}
    for mission_dir in sorted(p for p in specs.iterdir() if p.is_dir()):
        record: dict[str, Any] = {"tree": _tree(mission_dir)}
        meta_path = mission_dir / "meta.json"
        if meta_path.is_file():
            record["meta"], record["meta_key_order"] = _read_meta(meta_path)
        missions[f"{label}/{_KITTY_SPECS}/{mission_dir.name}"] = record
    return missions


def _status_logs(checkout: Path, label: str) -> dict[str, list[str]]:
    specs = checkout / _KITTY_SPECS
    if not specs.is_dir():
        return {}
    logs: dict[str, list[str]] = {}
    for log in sorted(specs.rglob(_STATUS_LOG)):
        rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        logs[f"{label}/{log.relative_to(checkout).as_posix()}"] = [str(row.get("event_type") or f"lane:{row.get('to_lane')}") for row in rows]
    return logs


def observe_state(repo: Path, *, base_tips: dict[str, str]) -> dict[str, Any]:
    """The observable repository state, every checkout included."""
    worktrees = _worktrees(repo)
    labelled = [(os.path.relpath(path, repo.parent), path, branch) for path, branch in worktrees]
    state: dict[str, Any] = {
        "branches": sorted(branch_tips(repo)),
        "worktrees": [{"path": label, "branch": branch} for label, _path, branch in labelled],
        "head": {},
        "porcelain": {},
        "missions": {},
        "status_log": {},
        "new_commits": _new_commits(repo, base_tips),
    }
    for label, path, _branch in labelled:
        if not path.is_dir():
            continue
        state["head"][label] = _head(path)
        state["porcelain"][label] = sorted(git(path, "status", "--porcelain=v1", "--untracked-files=all").splitlines())
        state["missions"].update(_missions(path, label))
        state["status_log"].update(_status_logs(path, label))
    return state
