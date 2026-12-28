"""WP07 (#5965 / #5966): tool-owned tree deletions in init and utils.

(The runtime merge site went with ``specify_cli.runtime.merge``, deleted in Mission
core-consumes-only-01MA3P9W, WP02: Core bundles no package assets to merge.)

Per site group: the normal path still deletes, and a planted ``.git`` makes
``remove_tool_owned_tree`` refuse, so the tree is kept and the refusal is reported.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from kernel.tree_removal import ToolOwnedPathUnproven
from specify_cli.cli.commands.init import _discard_failed_project_scaffold
from specify_cli.core.utils import safe_remove

pytestmark = pytest.mark.fast


def _tree(root: Path, plant_git: bool) -> Path:
    root.mkdir(parents=True)
    (root / "a.md").write_text("x")
    if plant_git:
        (root / ".git").mkdir()
    return root


def test_init_discards_scaffold_it_created(tmp_path: Path) -> None:
    project = _tree(tmp_path / "proj", False)
    _discard_failed_project_scaffold(project, here=False)
    assert not project.exists()


def test_init_scaffold_discard_noop_for_here(tmp_path: Path) -> None:
    project = _tree(tmp_path / "proj", False)
    _discard_failed_project_scaffold(project, here=True)
    assert project.exists()


def test_safe_remove_defaults_tool_root_and_refuses_checkout(tmp_path: Path) -> None:
    assert safe_remove(_tree(tmp_path / "t", False)) is True
    assert safe_remove(tmp_path / "t") is False
    checkout = _tree(tmp_path / "c", True)
    with pytest.raises(ToolOwnedPathUnproven):
        safe_remove(checkout)
    with pytest.raises(ToolOwnedPathUnproven):
        safe_remove(_tree(tmp_path / "o" / "x", False), tool_root=tmp_path / "other")
    assert checkout.exists()
