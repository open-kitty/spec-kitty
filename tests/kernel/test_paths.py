"""Tests for kernel.paths — cross-platform path primitives.

Covers the forward-slash tree-path seams and the parity between the runtime
STATE root and the user-global home under ``SPEC_KITTY_HOME``. The kernel
duplicates of ``get_kittify_home`` and ``render_runtime_path`` and the
built-in-pack-root resolution (``get_package_asset_root``) were deleted with
the pack machinery (Mission core-consumes-only-01MA3P9W, FR-002); the surviving
``get_kittify_home`` is covered by ``tests/runtime/test_home_unit.py`` and
``render_runtime_path`` by ``tests/paths/test_render_runtime_path.py``.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from kernel.paths import posix_tree_path, repo_tree_path, to_posix
from specify_cli.runtime.home import get_kittify_home

pytestmark = pytest.mark.fast


# ---------------------------------------------------------------------------
# T005 (mission spec-kitty-home-isolation): SPEC_KITTY_HOME precedence flows
# into specify_cli.paths.get_runtime_root().base with the SAME walrus-falsy
# idiom as specify_cli.runtime.home.get_kittify_home(). The two canonical home helpers must
# agree under the env override so the runtime state root and the asset home stay
# unified (FR-005 / C-002, FR-011, FR-012).
# ---------------------------------------------------------------------------


class TestRuntimeRootSpecKittyHomeParity:
    """get_runtime_root().base honors SPEC_KITTY_HOME exactly like get_kittify_home."""

    def test_runtime_root_base_matches_env(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """A non-empty SPEC_KITTY_HOME becomes get_runtime_root().base verbatim."""
        from specify_cli.paths import get_runtime_root

        custom = str(tmp_path / "custom-home")
        monkeypatch.setenv("SPEC_KITTY_HOME", custom)
        assert get_runtime_root().base == Path(custom)

    def test_runtime_root_and_kittify_home_agree_under_env(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Under SPEC_KITTY_HOME both helpers resolve to the same path."""
        from specify_cli.paths import get_runtime_root

        custom = str(tmp_path / "shared-home")
        monkeypatch.setenv("SPEC_KITTY_HOME", custom)
        assert get_runtime_root().base == get_kittify_home()

    def test_empty_env_falls_through_for_runtime_root(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Empty SPEC_KITTY_HOME is falsy ⇒ POSIX ``~/.spec-kitty`` default."""
        from specify_cli.paths import get_runtime_root, windows_paths

        monkeypatch.setenv("SPEC_KITTY_HOME", "")
        monkeypatch.setattr(windows_paths, "_current_platform", lambda: "linux")
        assert get_runtime_root().base == Path.home() / ".spec-kitty"


# ---------------------------------------------------------------------------
# Forward-slash normalization seams: to_posix / posix_tree_path / repo_tree_path
# (#2836 — git HEAD:<path> / ls-files require forward slashes; the single
# behaviour-agnostic separator seam lives here in kernel).
# ---------------------------------------------------------------------------


class TestToPosix:
    """``to_posix`` normalizes Path and str inputs to forward slashes."""

    def test_purepath_uses_as_posix(self) -> None:
        assert to_posix(PurePosixPath("kitty-specs", "m", "spec.md")) == "kitty-specs/m/spec.md"

    def test_path_input(self) -> None:
        assert to_posix(Path("a") / "b" / "c.md") == "a/b/c.md"

    def test_str_with_backslashes_is_normalized(self) -> None:
        assert to_posix("a\\b\\c.md") == "a/b/c.md"

    def test_str_already_posix_is_unchanged(self) -> None:
        assert to_posix("a/b/c.md") == "a/b/c.md"


class TestPosixTreePath:
    """``posix_tree_path`` joins parts as a forward-slashed git tree path."""

    def test_multi_component(self) -> None:
        assert posix_tree_path(("kitty-specs", "slug", "spec.md")) == "kitty-specs/slug/spec.md"

    def test_single_component(self) -> None:
        assert posix_tree_path(("spec.md",)) == "spec.md"

    def test_empty_parts_returns_empty_string(self) -> None:
        # exercises the ``if parts else ""`` branch
        assert posix_tree_path(()) == ""

    def test_witnesses_windows_backslash_regression(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Substituting PureWindowsPath proves a reverted ``str(Path(*parts))``
        form would reintroduce backslashes; the PurePosixPath fix is immune."""
        monkeypatch.setattr("kernel.paths.Path", PureWindowsPath)
        assert posix_tree_path(("kitty-specs", "slug", "spec.md")) == "kitty-specs/slug/spec.md"
        assert "\\" not in posix_tree_path(("a", "b", "spec.md"))


class TestRepoTreePath:
    """``repo_tree_path`` resolves (git_cwd, forward-slashed tree path)."""

    def test_primary_checkout(self, tmp_path: Path) -> None:
        spec = tmp_path / "kitty-specs" / "slug" / "spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("x", encoding="utf-8")
        git_cwd, tree_path = repo_tree_path(spec, tmp_path)
        assert git_cwd == tmp_path.resolve()
        assert tree_path == "kitty-specs/slug/spec.md"

    def test_linked_worktree_strips_worktree_prefix(self, tmp_path: Path) -> None:
        wt = tmp_path / ".worktrees" / "my-wt"
        spec = wt / "kitty-specs" / "slug" / "spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text("x", encoding="utf-8")
        git_cwd, tree_path = repo_tree_path(spec, tmp_path)
        assert git_cwd == wt.resolve()
        assert tree_path == "kitty-specs/slug/spec.md"

    def test_file_outside_repo_raises_value_error(self, tmp_path: Path) -> None:
        outside = tmp_path.parent / "elsewhere" / "spec.md"
        with pytest.raises(ValueError):
            repo_tree_path(outside, tmp_path / "repo")
