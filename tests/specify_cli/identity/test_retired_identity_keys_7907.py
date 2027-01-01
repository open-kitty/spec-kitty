"""Removing the machine-derived keys from a config file the team also edits (#7907)."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.identity.project import drop_retired_identity_keys, ensure_identity

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def _config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_bytes(text.encode())
    return path


def test_only_the_retired_lines_go(tmp_path: Path) -> None:
    path = _config(tmp_path, "project:\r\n  node_id: 123\r\n  slug: 'demo'\r\n  build_id: b\r\n# ours\r\nnode_id: not under project\r\n")
    assert drop_retired_identity_keys(path, write=False) == (("node_id", "build_id"), ())
    assert b"build_id" in path.read_bytes()
    assert drop_retired_identity_keys(path) == (("node_id", "build_id"), ())
    assert path.read_bytes() == b"project:\r\n  slug: 'demo'\r\n# ours\r\nnode_id: not under project\r\n"
    assert drop_retired_identity_keys(path) == ((), ())


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("project: {uuid: u, node_id: n}\n", ("node_id",)),  # one line holds both
        ("project:\n  slug: s\n  node_id:\n    ours: kept\n", ("node_id",)),  # a container
        ("project:\n  slug: s\n  node_id: >-\n    folded\n    text\n", ("node_id",)),  # more than its own line
        ("base: &b\n  node_id: n\nproject:\n  <<: *b\n  slug: s\n", ()),  # merged in from another section
        ("project:\n  node_id: n\n  broken: [x\n", ()),
        ("- a list\n", ()),
        ("", ()),
    ],
)
def test_what_spec_kitty_did_not_write_is_left_alone_and_named(tmp_path: Path, text: str, kept: tuple[str, ...]) -> None:
    path = _config(tmp_path, text)
    assert drop_retired_identity_keys(path) == ((), kept)
    assert path.read_bytes() == text.encode()


def test_writing_the_identity_keeps_the_repository_uuid_and_keys_it_does_not_know(tmp_path: Path) -> None:
    """``project.uuid`` is the repository's external identifier (Operator, 1 January 2027): never replaced."""
    (tmp_path / ".kittify").mkdir()
    uuid = "8a4a7da6-a97c-4bb4-893a-b31664abfee4"
    path = _config(tmp_path / ".kittify", f"project:\n  uuid: {uuid}\n  # ours\n  path_conventions:\n    workspace: app\n  later_key: kept\n")

    ensure_identity(tmp_path)  # no slug yet, so the section is written

    written = path.read_text(encoding="utf-8")
    assert "slug: " in written
    for line in (f"  uuid: {uuid}\n", "  # ours\n", "  path_conventions:\n    workspace: app\n", "  later_key: kept\n"):
        assert line in written
