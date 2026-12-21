"""Tests for kernel.paths.get_runtime_state_root (WP01 T001).

The stdlib-safe runtime STATE root primitive, kept separate from
``specify_cli.runtime.home.get_kittify_home`` (the ``.kittify`` home). The
packs-root default that used to share this file was deleted with the pack
machinery (Mission core-consumes-only-01MA3P9W, FR-002).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from kernel.paths import get_runtime_state_root
from specify_cli.runtime.home import get_kittify_home

pytestmark = pytest.mark.fast


class TestGetRuntimeStateRoot:
    """T001: stdlib-safe state-root primitive, distinct from get_kittify_home."""

    def test_env_override_used_verbatim(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        override = tmp_path / "custom-state-root"
        monkeypatch.setenv("SPEC_KITTY_HOME", str(override))
        assert get_runtime_state_root() == override

    def test_posix_default_is_dot_spec_kitty_under_home(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("SPEC_KITTY_HOME", raising=False)
        monkeypatch.setattr("kernel.paths.is_windows", lambda: False)
        assert get_runtime_state_root() == Path.home() / ".spec-kitty"

    def test_distinct_from_kittify_home_by_directory_name(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The state root and the .kittify asset home are separate roots — never collapsed."""
        monkeypatch.delenv("SPEC_KITTY_HOME", raising=False)
        monkeypatch.setattr("kernel.paths.is_windows", lambda: False)
        assert get_runtime_state_root().name == ".spec-kitty"
        assert get_kittify_home().name == ".kittify"
        assert get_runtime_state_root() != get_kittify_home()

    def test_windows_uses_platformdirs_non_roaming(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import platformdirs

        monkeypatch.delenv("SPEC_KITTY_HOME", raising=False)
        monkeypatch.setattr("kernel.paths.is_windows", lambda: True)
        monkeypatch.setattr(
            platformdirs,
            "user_data_dir",
            lambda *_a, **_kw: r"C:\Users\test\AppData\Local\spec-kitty",
        )
        result = get_runtime_state_root()
        assert result == Path(r"C:\Users\test\AppData\Local\spec-kitty")

    def test_pure_no_directory_created(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Purity: calling this must not create the directory on disk."""
        target = tmp_path / "not-yet-created"
        monkeypatch.setenv("SPEC_KITTY_HOME", str(target))
        get_runtime_state_root()
        assert not target.exists()
