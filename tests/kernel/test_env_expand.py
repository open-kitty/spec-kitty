"""Tests for kernel.env_expand — the single ${VAR}/$VAR + ~ expansion authority.

Covers C-EXP-2 from contracts/env-expander.md (WP01 T005). C-EXP-5 (no upward
import) is covered in
tests/architectural/test_kernel_no_charter_offering_import.py. The
default-injection policy (C-EXP-1, its only default was
``${SPEC_KITTY_PACKS_ROOT}``), the packs-root default (C-EXP-3) and the shared
detectors exported for the deleted org-pack config (C-EXP-4) went with the pack
machinery (Mission core-consumes-only-01MA3P9W, FR-002).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from kernel.env_expand import (
    UnresolvedEnvTokenError,
    expand_env_template,
    expand_raw_template,
)

pytestmark = pytest.mark.fast

_PACKS_ROOT_VAR = "SPEC_KITTY_PACKS_ROOT"


def _ensure_unset(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.delenv(name, raising=False)


class TestFailLoud:
    """C-EXP-2: a surviving token always raises; ${SPEC_KITTY_PACKS_ROOT} has no default any more."""

    def test_unset_packs_root_raises_naming_the_token(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _ensure_unset(monkeypatch, _PACKS_ROOT_VAR)
        with pytest.raises(UnresolvedEnvTokenError) as exc_info:
            expand_env_template("${SPEC_KITTY_PACKS_ROOT}/built-in/x")
        assert "SPEC_KITTY_PACKS_ROOT" in str(exc_info.value)
        assert exc_info.value.token == "${SPEC_KITTY_PACKS_ROOT}"
        assert exc_info.value.raw == "${SPEC_KITTY_PACKS_ROOT}/built-in/x"

    def test_unresolved_error_is_a_value_error(self) -> None:
        assert issubclass(UnresolvedEnvTokenError, ValueError)

    def test_no_token_present_returns_expanded_string_unchanged(
        self, tmp_path: Path
    ) -> None:
        raw = str(tmp_path / "plain" / "path")
        assert expand_env_template(raw) == raw

    def test_set_var_expands_without_raising(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(_PACKS_ROOT_VAR, str(tmp_path))
        result = expand_env_template("${SPEC_KITTY_PACKS_ROOT}/x")
        assert result == f"{tmp_path}/x"


class TestEnvironOverride:
    """The optional environ= mapping sources substitution instead of os.environ."""

    def test_custom_environ_used_instead_of_os_environ(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _ensure_unset(monkeypatch, "SPEC_KITTY_CUSTOM_HOME")
        result = expand_env_template(
            "${SPEC_KITTY_CUSTOM_HOME}/pack",
            environ={"SPEC_KITTY_CUSTOM_HOME": "/opt/acme"},
        )
        assert result == "/opt/acme/pack"

    def test_custom_environ_missing_token_still_raises(self) -> None:
        with pytest.raises(UnresolvedEnvTokenError):
            expand_env_template(
                "${SPEC_KITTY_CUSTOM_HOME}/pack", environ={}
            )

    def test_custom_environ_does_not_see_real_os_environ(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A var set in the real environment must NOT leak into a custom environ call."""
        monkeypatch.setenv("SPEC_KITTY_REAL_ONLY", "/should/not/be/used")
        with pytest.raises(UnresolvedEnvTokenError):
            expand_env_template(
                "${SPEC_KITTY_REAL_ONLY}/pack", environ={}
            )


class TestExpandRawTemplate:
    """The pure, non-raising transform underlying expand_env_template."""

    def test_never_raises_on_unresolved_token(self) -> None:
        result = expand_raw_template("${SPEC_KITTY_TOTALLY_UNSET_XYZ}/x")
        assert "SPEC_KITTY_TOTALLY_UNSET_XYZ" in result

    def test_tilde_expansion(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HOME", "/home/acme")
        assert expand_raw_template("~/pack") == "/home/acme/pack"

    def test_environ_mapping_substitutes(self) -> None:
        assert (
            expand_raw_template("${FOO}/x", environ={"FOO": "bar"}) == "bar/x"
        )

    def test_environ_mapping_leaves_unknown_token_verbatim(self) -> None:
        assert expand_raw_template("${FOO}/x", environ={}) == "${FOO}/x"
