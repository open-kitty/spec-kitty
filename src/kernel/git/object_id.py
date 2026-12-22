"""Git object ids in the repository's own object format: SHA-1 or SHA-256 (#8342).

The one owner of what an object id looks like and of the two ids every
repository has without storing them: the null id (all zeros) and the empty
tree. Both depend on the object format, so they are asked of the repository,
never written as a literal: a SHA-1 literal makes git refuse the command in a
``git init --object-format=sha256`` repository.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from kernel.git.runner import run_git

__all__ = ["empty_tree", "is_null_object_id", "is_object_id", "null_object_id"]

#: A full SHA-1 or SHA-256 object id, as git prints it.
_OBJECT_ID_RE = re.compile(r"\A(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")

#: Hex digits of a full object id, per ``git rev-parse --show-object-format``.
_HEX_LENGTH = {"sha1": 40, "sha256": 64}


def is_object_id(text: str) -> bool:
    """A full, lowercase SHA-1 or SHA-256 object id (never a ref name, an abbreviation or ``^id``).

    Judged by shape alone: in a SHA-256 repository git would read a 40-hex string as an
    abbreviation. Callers pass ids git itself printed, which are full ids of the repository's
    own object format.
    """
    return _OBJECT_ID_RE.match(text) is not None


def is_null_object_id(text: str) -> bool:
    """Whether *text* is the null object id of either format (``update-ref``'s "the ref must not exist")."""
    return is_object_id(text) and text.strip("0") == ""


def null_object_id(repo: Path, *, env: Mapping[str, str] | None = None) -> str:
    """The null object id in *repo*'s object format (40 or 64 zeros).

    Raises:
        GitCommandError: git could not report the object format.
        ValueError: git reported an object format this module does not know.
    """
    object_format = run_git(repo, "rev-parse", "--show-object-format", env=env).stdout.decode("ascii", "replace").strip()
    length = _HEX_LENGTH.get(object_format)
    if length is None:
        raise ValueError(f"unknown git object format {object_format!r} in {repo}")
    return "0" * length


def empty_tree(repo: Path, *, env: Mapping[str, str] | None = None) -> str:
    """The empty tree's id in *repo*'s object format (``git hash-object -t tree /dev/null``; nothing is written).

    The base a root commit's changes are read against.

    Raises:
        GitCommandError: git could not hash the empty tree.
    """
    return run_git(repo, "hash-object", "-t", "tree", "/dev/null", env=env).stdout.decode("ascii", "replace").strip()
