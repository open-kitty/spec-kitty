"""WP06 (#5965 / #5966): tool-owned tree deletions reach ``remove_tool_owned_tree``.

Per module group: the normal delete still happens, and a planted ``.git``
directory makes the run-time guard refuse (proving the helper is wired in).
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

from kernel.tree_removal import ToolOwnedPathUnproven
from specify_cli.template import asset_generator, manager

pytestmark = pytest.mark.fast

_REPO_SRC = Path(__file__).resolve().parents[3] / "src"


def _tree(root: Path) -> Path:
    root.mkdir(parents=True)
    (root / "a.txt").write_text("x", encoding="utf-8")
    return root


def _plant_git(root: Path) -> None:
    (root / ".git").mkdir()


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _init_clone(root: Path) -> Path:
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.org")
    _git(root, "config", "user.name", "t")
    (root / "f.txt").write_text("1", encoding="utf-8")
    _git(root, "add", "f.txt")
    _git(root, "commit", "-q", "-m", "init")
    return root


# --- charter_packs: snapshot ---------------------------------------------






# --- charter_packs: template_render ---------------------------------------












# --- skills/catalog --------------------------------------------------------








# --- template ----------------------------------------------------------------


def test_copy_package_tree_replaces_regenerable_destination(tmp_path: Path) -> None:
    resource = _tree(tmp_path / "res")
    dest = _tree(tmp_path / "dest")
    (dest / "stale.txt").write_text("old", encoding="utf-8")
    manager.copy_package_tree(resource, dest)
    assert not (dest / "stale.txt").exists()
    assert (dest / "a.txt").read_text(encoding="utf-8") == "x"


def test_copy_package_tree_refuses_git_checkout_destination(tmp_path: Path) -> None:
    resource = _tree(tmp_path / "res")
    dest = _tree(tmp_path / "dest")
    _plant_git(dest)
    with pytest.raises(ToolOwnedPathUnproven):
        manager.copy_package_tree(resource, dest)
    assert (dest / ".git").exists()


def test_prepare_command_templates_replaces_merged_dir(tmp_path: Path) -> None:
    base = _tree(tmp_path / "base")
    (base / "x.md").write_text("base", encoding="utf-8")
    mission = tmp_path / "m1" / "templates"
    mission.mkdir(parents=True)
    merged = asset_generator.prepare_command_templates(base, mission)
    (merged / "leftover.txt").write_text("old", encoding="utf-8")
    again = asset_generator.prepare_command_templates(base, mission)
    assert again == merged and not (again / "leftover.txt").exists()


def test_prepare_command_templates_refuses_git_merged_dir(tmp_path: Path) -> None:
    base = _tree(tmp_path / "base")
    mission = tmp_path / "m1" / "templates"
    mission.mkdir(parents=True)
    merged = asset_generator.prepare_command_templates(base, mission)
    _plant_git(merged)
    with pytest.raises(ToolOwnedPathUnproven):
        asset_generator.prepare_command_templates(base, mission)


# --- runtime bridge + charter pack assembler ----------------------------------




@pytest.mark.parametrize(
    "relative",
    [
        "runtime/next/runtime_bridge_query.py",
        "runtime/next/runtime_bridge_io.py",
    ],
)
def test_runtime_and_charter_modules_use_kernel_helper_not_bare_rmtree(relative: str) -> None:
    tree = ast.parse((_REPO_SRC / relative).read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "rmtree"]
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert calls == []
    assert "remove_tool_owned_tree" in names
