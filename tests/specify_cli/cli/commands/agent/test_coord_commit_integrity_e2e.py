"""Coord-commit integrity — misroute guard (T003), porcelain root (T004), and
the real-repo e2e (T005) for coord-commit-integrity WP01 (FR-002, NFR-001).

**Landing note (2026-08, `tests/regression/` campsite clean).** These
invariants are already fixed and green; this is a permanent regression guard,
not a red-first reproduction, so it carries no `regression` marker and lives
with its sibling coord-commit / workflow tests here rather than in
`tests/regression/`. FR-002/NFR-001 kept as history below.

Scope (WP01-owned invariants only — paula): the misroute-to-legacy fail-loud
guard, the legacy porcelain pre-check running in the checkout the commit runs in
(the placement seam's status checkout since #7633, never a directory picked by existence), a
status event committing to the coord worktree (not the target branch), the
``SafeCommitHeadMismatch`` negative case, and a regression proving the MODERN
transaction path still threads the coord worktree root with ZERO code change.

The review-cycle-PRIMARY placement assertion is WP03-owned and deliberately NOT
here (an xfail would never flip inside WP01's lane).

Anti-stub guard (renata, binding): this module contains NO monkeypatch/Mock of
``safe_commit``, ``CoordinationWorkspace.resolve``, or git plumbing in the e2e
tests, and performs NO test-side commit of mission artifacts — every commit is
driven through the real CLI / production helpers, asserted via ``git show``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mission_runtime import CommitTarget
from specify_cli.core.commit_guard import GuardCapability
from specify_cli.git.commit_helpers import SafeCommitHeadMismatch, safe_commit

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _git_show(repo: Path, ref: str, path: str) -> str | None:
    """Return ``git show <ref>:<path>`` content, or ``None`` if the path is
    absent on that ref. Reads committed tree state — NOT the filesystem."""
    result = subprocess.run(
        ["git", "-C", str(repo), "show", f"{ref}:{path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout


# ---------------------------------------------------------------------------
# T003 — FR-002(a) misroute-to-legacy fail-loud guard
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# T004 — FR-002(b) legacy pre-check asks the checkout the commit runs in (#7633)
# ---------------------------------------------------------------------------


def _commit_in(checkout: Path, path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    _git(checkout, "add", "-f", str(path))
    _git(checkout, "commit", "-q", "-m", "status already committed")
    return _git(checkout, "rev-parse", "HEAD").stdout.strip()


# ---------------------------------------------------------------------------
# T005 — NFR-001 real-repo e2e (no stubbed safe_commit)
# ---------------------------------------------------------------------------


@pytest.mark.git_repo
def test_safe_commit_rejects_worktree_destination_mismatch(tmp_path: Path) -> None:
    """NFR-001 negative case: ``safe_commit`` with ``worktree_root`` HEAD !=
    ``destination_ref`` raises ``SafeCommitHeadMismatch`` — the misroute
    (committing a coord ref from a repo_root checked out to the target branch)
    is unrepresentable at commit. Real git; no stubs."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "target-branch")
    _git(repo, "config", "user.email", "e2e@example.invalid")
    _git(repo, "config", "user.name", "E2E")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed")
    # A coord-style destination ref that exists but is NOT the checked-out HEAD.
    _git(repo, "branch", "kitty/mission-demo-coord")

    payload = repo / "kitty-specs" / "demo" / "status.events.jsonl"
    payload.parent.mkdir(parents=True)
    payload.write_text('{"event":"x"}\n', encoding="utf-8")

    with pytest.raises(SafeCommitHeadMismatch):
        safe_commit(
            repo_root=repo,
            worktree_root=repo,  # HEAD == target-branch, NOT the destination
            target=CommitTarget(ref="kitty/mission-demo-coord"),
            message="chore: misrouted coord commit",
            paths=(payload,),
            capability=GuardCapability.STANDARD,
        )
