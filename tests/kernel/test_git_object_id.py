"""``kernel.git`` object ids follow the repository's object format, SHA-1 or SHA-256 (#8342)."""

from __future__ import annotations

from pathlib import Path

import pytest

from kernel.git import empty_tree, is_null_object_id, is_object_id, null_object_id
from tests._support.git_object_format import OBJECT_FORMATS, commit_files, git, init_repo

pytestmark = [pytest.mark.git_repo, pytest.mark.fast]


@pytest.mark.parametrize("object_format", OBJECT_FORMATS)
def test_the_null_id_creates_an_unborn_ref_in_either_format(tmp_path: Path, object_format: str) -> None:
    """``update-ref <ref> <new> <null>`` means "the ref must not exist yet"; git accepts only its own format's null id."""
    repo = init_repo(tmp_path / "repo", object_format)
    tip = commit_files(repo, {"a.txt": "a\n"}, "seed")

    null = null_object_id(repo)
    git(repo, "update-ref", "refs/heads/fresh", tip, null)

    assert git(repo, "rev-parse", "refs/heads/fresh") == tip
    assert is_null_object_id(null)
    assert len(null) == len(tip)


@pytest.mark.parametrize("object_format", OBJECT_FORMATS)
def test_the_empty_tree_is_the_base_of_a_root_commit(tmp_path: Path, object_format: str) -> None:
    repo = init_repo(tmp_path / "repo", object_format)
    root = commit_files(repo, {"a.txt": "a\n"}, "root")

    assert git(repo, "diff", "--name-only", empty_tree(repo), root) == "a.txt"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0" * 40, True),
        ("0" * 64, True),
        ("0" * 39, False),
        ("0" * 50, False),
        ("a" * 40, False),
        ("", False),
    ],
)
def test_a_null_id_is_a_full_all_zero_id_of_either_format(text: str, expected: bool) -> None:
    assert is_null_object_id(text) is expected


@pytest.mark.parametrize(("text", "expected"), [("a" * 40, True), ("a" * 64, True), ("a" * 50, False), ("A" * 40, False)])
def test_an_object_id_is_full_and_lowercase(text: str, expected: bool) -> None:
    assert is_object_id(text) is expected
