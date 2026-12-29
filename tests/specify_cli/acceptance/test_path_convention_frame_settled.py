"""The path-convention message frame for a Mission held by a linked worktree (#7602, FR-010).

After settlement a default Mission's PRIMARY partition lives in the coordination worktree
(``.worktrees/<slug>-coord``), so ``accept`` validates ``contracts/`` there. A miss used to be
rendered relative to the project root -- ``.worktrees/<slug>-coord/kitty-specs/<slug>/contracts/`` --
which names the right file in the wrong frame. An artifact-tagged miss is now named relative to the
checkout that holds it (``kitty-specs/<slug>/contracts/``) together with that checkout, because a bare
``kitty-specs/<slug>/contracts/`` read from the repository root checkout would name a different,
untested directory (#3085a). Build paths (``src/``, ``tests/``) keep the project-relative frame.

The artifact-miss cases and the end-to-end case (C-007) are retired 2026-12-28 (operator ruling;
``tests/architectural/data/removed_tests.json``): Open Packs v0.6.0 declares ``contracts/`` as no
deliverable. The surviving guarantee, a declared deliverable blocks acceptance while missing, is
``test_declared_deliverable_blocks_accept.py``; the frame rule itself stays covered by ``TestMissFrame``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.acceptance.recorded_conventions import recorded_mission
from specify_cli.validators.paths import validate_mission_paths
from tests.specify_cli.cli.commands.agent.test_finalize_topology_settlement import (
    git,
)
from tests._support.mission_definition import pinned_with_outputs, record_mission_type

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SLUG = "099-path-frame"
_COORD = f".worktrees/{_SLUG}-coord"


def _repo_with_linked_holder(tmp_path: Path) -> tuple[Path, Path]:
    """A repository whose Mission (without ``contracts/``) is also checked out in a linked worktree.

    Returns ``(project_root, holder)``; ``holder`` is the real ``git worktree add`` checkout.
    """
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", ".")
    git(root, "config", "user.email", "test@test.com")
    git(root, "config", "user.name", "Test")
    git(root, "branch", "-M", "main")
    (root / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
    (root / ".kittify").mkdir()
    for build_dir in ("src", "tests", "docs"):
        (root / build_dir).mkdir()
        (root / build_dir / ".gitkeep").write_text("", encoding="utf-8")
    mission_dir = root / "kitty-specs" / _SLUG
    (mission_dir / "tasks").mkdir(parents=True)
    (mission_dir / "tasks" / ".gitkeep").write_text("", encoding="utf-8")
    meta = {"mission_slug": _SLUG, "slug": _SLUG, "mission_type": "software-dev", "target_branch": "main"}
    (mission_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    record_mission_type(
        mission_dir, source=pinned_with_outputs(tmp_path / "definition", "software-dev", ("contracts/",))
    )  # FR-003; the artifact under test is declared
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    holder = root / _COORD
    git(root, "worktree", "add", "-q", "-b", f"kitty/mission-{_SLUG}", str(holder))
    return root, holder


def test_build_path_miss_keeps_the_project_frame(tmp_path: Path) -> None:
    """Only artifact-tagged misses change: a missing ``src/`` stays project-relative."""
    root, holder = _repo_with_linked_holder(tmp_path)
    (root / "src" / ".gitkeep").unlink()
    (root / "src").rmdir()
    feature_dir = holder / "kitty-specs" / _SLUG
    mission = recorded_mission(feature_dir)

    result = validate_mission_paths(mission, root, feature_dir=feature_dir)

    assert "src/" in result.missing_paths
    assert "path: src/ (not found)" in result.format_warnings()


def _miss_frame(full_path: Path, project_root: Path, relative_path: str, holding_checkout: Path | None) -> tuple[str, Path | None]:
    from specify_cli.validators import paths

    frame: tuple[str, Path | None] = paths._miss_frame(full_path, project_root, relative_path, holding_checkout)
    return frame


class TestMissFrame:
    """The frame helper: the holding checkout is named only when it is not the project root."""

    def test_holder_frame(self, tmp_path: Path) -> None:
        root, holder = _repo_with_linked_holder(tmp_path)
        full_path = holder / "kitty-specs" / _SLUG / "contracts"

        assert _miss_frame(full_path, root, "contracts/", holder) == (
            f"kitty-specs/{_SLUG}/contracts/",
            holder.resolve(),
        )

    def test_root_frame_when_the_holder_is_the_project_root(self, tmp_path: Path) -> None:
        root, _holder = _repo_with_linked_holder(tmp_path)
        feature_dir = root / "kitty-specs" / _SLUG

        assert _miss_frame(feature_dir / "contracts", root, "contracts/", root) == (f"kitty-specs/{_SLUG}/contracts/", None)

    def test_build_path_is_never_reframed(self, tmp_path: Path) -> None:
        root, _holder = _repo_with_linked_holder(tmp_path)

        assert _miss_frame(root / "src", root, "src/", None) == ("src/", None)

    def test_nested_project_root_keeps_its_project_frame(self, tmp_path: Path) -> None:
        """A project root nested in a checkout, Mission under it: rendered exactly as before (no reframe)."""
        checkout = tmp_path / "monorepo"
        (checkout / ".git").mkdir(parents=True)
        project_root = checkout / "service"
        feature_dir = project_root / "kitty-specs" / _SLUG
        feature_dir.mkdir(parents=True)

        assert _miss_frame(feature_dir / "contracts", project_root, "contracts/", checkout) == (f"kitty-specs/{_SLUG}/contracts/", None)

    def test_outside_every_checkout_falls_back_to_the_absolute_path(self, tmp_path: Path) -> None:
        root, _holder = _repo_with_linked_holder(tmp_path)
        loose = tmp_path / "elsewhere" / "kitty-specs" / _SLUG
        loose.mkdir(parents=True)

        assert _miss_frame(loose / "contracts", root, "contracts/", root) == (f"{loose / 'contracts'}/", None)
