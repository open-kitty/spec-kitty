"""An authored ``owned_files: []`` is the author's declaration; finalize-tasks never overwrites it and never invents it.

An empty list declares that the work package owes no implementation (Operator ruling, 28 Dec 2026), so
finalize-tasks infers paths only when the key is absent (FR-015 of
``test-stabilization-and-debt-pass-01KSF9HJ``), and no frontmatter writer may put the ``[]`` default
of an absent key on disk, where it would read as that declaration.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.cli.commands.agent import mission_finalize_bootstrap as bootstrap
from specify_cli.frontmatter import write_frontmatter
from specify_cli.status import OwnedFilesDeclaration, owned_files_declaration, read_authored_wp_frontmatter

pytestmark = [pytest.mark.fast]

_BODY = "# WP01\n\nTouches src/foo.py and nothing else. The owned_files: [] convention is explained here.\n"


def _wp(tmp_path: Path, owned_line: str) -> Path:
    path = tmp_path / "WP01-x.md"
    path.write_text(f"---\nwork_package_id: WP01\ntitle: X\n{owned_line}---\n{_BODY}", encoding="utf-8")
    return path


def _infer(path: Path) -> dict[str, object]:
    metadata, _body = read_authored_wp_frontmatter(path)
    changed: dict[str, object] = {}
    bootstrap._apply_ownership_inference(metadata.builder(), metadata, path.read_text(encoding="utf-8"), "001-m", changed)
    return changed


@pytest.mark.parametrize("owned_line", ["owned_files: []\n", "owned_files:  [  ]\n", "owned_files: []  # a decision, no files\n"])
def test_an_authored_empty_list_is_not_inferred_over(tmp_path: Path, owned_line: str) -> None:
    assert "owned_files" not in _infer(_wp(tmp_path, owned_line))


def test_an_absent_key_is_inferred_from_the_body(tmp_path: Path) -> None:
    assert _infer(_wp(tmp_path, ""))["owned_files"] == ["src/foo.py"]


@pytest.mark.parametrize(
    ("owned_line", "expected"),
    [("", OwnedFilesDeclaration.ABSENT), ("owned_files: []\n", OwnedFilesDeclaration.DECLARED_NONE)],
)
def test_a_rewritten_work_package_keeps_its_declaration(tmp_path: Path, owned_line: str, expected: OwnedFilesDeclaration) -> None:
    path = _wp(tmp_path, owned_line)
    metadata, body = read_authored_wp_frontmatter(path)

    write_frontmatter(path, metadata.builder().set(dependencies=["WP02"]).build().update(title="Y").to_frontmatter(), body)

    rewritten, _ = read_authored_wp_frontmatter(path)
    assert (rewritten.title, rewritten.dependencies) == ("Y", ["WP02"])
    assert owned_files_declaration(rewritten) is expected
