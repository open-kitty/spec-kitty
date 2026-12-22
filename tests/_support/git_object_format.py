"""Real repositories in either git object format, SHA-1 or SHA-256 (#8342).

Parametrize a test with ``OBJECT_FORMATS``; a SHA-256 case skips only when
this git cannot create a SHA-256 repository.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

OBJECT_FORMATS = ("sha1", "sha256")


def git(repo: Path, *args: str) -> str:
    """``git -C repo args...``, stripped stdout; a failure raises."""
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def init_repo(path: Path, object_format: str) -> Path:
    """A fresh repository at *path* in *object_format*, on ``main``, with no commit yet."""
    path.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["git", "init", "-q", "-b", "main", f"--object-format={object_format}", str(path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        if object_format != "sha1":
            pytest.skip(f"git cannot create a {object_format} repository: {result.stderr.strip()}")
        raise AssertionError(result.stderr)
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    return path


def commit_files(repo: Path, files: dict[str, str], message: str) -> str:
    """Write *files*, commit them, and return the new commit id."""
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        git(repo, "add", rel)
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")
