"""Fail-closed traversal tests for the mission-slug chokepoints.

``StatusSnapshot.mission_slug`` is copied verbatim from UNTRUSTED event-record
content (``StatusEvent.from_dict`` → ``reduce``), and ``meta.json``'s
``mission_slug`` is untrusted too. A crafted ``{"mission_slug": "../evil"}``
must never reach a path join. The two chokepoints are ``reducer.reduce`` and
``mission_metadata.resolve_mission_identity`` (both via
``core.paths.safe_mission_slug``), which downgrade an unsafe slug so a caller's
``slug or feature_dir.name`` fallback engages.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from specify_cli.core.paths import MissionMetaReadError
from specify_cli.status.lifecycle import _fallback_created_at, _last_merge_marker_at

pytestmark = pytest.mark.fast

# A traversal slug: one level up from whatever directory it is joined to.
_HOSTILE_SLUG = "../evil"
_FEATURE_NAME = "034-trusted-feature"


# --- FR-009 / IC-05: the meta.json slug is guarded at resolve_mission_identity ---

_META_HOSTILE_SLUG = "../evil"


def _seed_meta_only_hostile_feature_dir(tmp_path: Path) -> Path:
    """Mission directory whose ``meta.json`` slug is hostile."""
    feature_dir = tmp_path / "kitty-specs" / _FEATURE_NAME
    feature_dir.mkdir(parents=True)
    (feature_dir / "meta.json").write_text(
        json.dumps({"mission_slug": _META_HOSTILE_SLUG}),
        encoding="utf-8",
    )
    return feature_dir


def test_resolve_mission_identity_passes_through_legitimate_slug(tmp_path: Path) -> None:
    """A LEGITIMATE meta.json slug is returned UNCHANGED (not downgraded). FR-009.

    Un-fakeable pass-through guard: the chokepoint must not be a blanket downgrade
    to ``feature_dir.name`` — that would corrupt the display slug for every real
    mission. A valid slug survives ``safe_mission_slug`` verbatim.
    """
    from specify_cli.mission_metadata import resolve_mission_identity

    feature_dir = tmp_path / "kitty-specs" / _FEATURE_NAME
    feature_dir.mkdir(parents=True)
    legit_slug = "034-real-mission-name"
    (feature_dir / "meta.json").write_text(
        json.dumps({"mission_slug": legit_slug}),
        encoding="utf-8",
    )

    identity = resolve_mission_identity(feature_dir)

    assert identity.mission_slug == legit_slug
    # Explicitly NOT downgraded to the trusted directory name.
    assert identity.mission_slug != feature_dir.name


def test_resolve_mission_identity_downgrades_hostile_meta_slug(tmp_path: Path) -> None:
    """A hostile meta.json slug never comes back from the identity read. FR-009."""
    from specify_cli.mission_metadata import resolve_mission_identity

    feature_dir = _seed_meta_only_hostile_feature_dir(tmp_path)

    identity = resolve_mission_identity(feature_dir)

    assert identity.mission_slug != _META_HOSTILE_SLUG
    assert ".." not in (identity.mission_slug or "")


# ── lifecycle.py load_meta contract tests (FR-006b, WP09) ──────────────────
# _fallback_created_at and _last_merge_marker_at both use
# load_meta(feature_dir, allow_missing=True, on_malformed="raise").
# Observable contracts:
#   missing meta  → None (allow_missing absorbs to None, then ``or {}`` yields
#                   an empty dict, so the functions return None gracefully)
#   malformed meta → raises ValueError (on_malformed="raise" propagates)


class TestLifecycleMetaLoadContract:
    """Contract tests for lifecycle.py's load_meta(on_malformed='raise') sites.

    Observable return values per arm (CT4 — not call-graph assertions).
    """

    def test_fallback_created_at_missing_meta_returns_mtime(self, tmp_path: Path) -> None:
        """Missing meta.json: _fallback_created_at falls back to dir mtime (never raises).

        With allow_missing=True, load_meta returns None; ``None or {}`` yields {}.
        No ``created_at`` key in the empty dict, so the function falls through to
        ``feature_dir.stat().st_mtime`` and returns a datetime.
        """
        from kernel.clock import datetime

        feature_dir = tmp_path / "kitty-specs" / "099-wp09-lifecycle-contract"
        feature_dir.mkdir(parents=True)
        assert not (feature_dir / "meta.json").exists()

        # Falls back to mtime — always a datetime when the directory exists.
        result = _fallback_created_at(feature_dir)
        assert isinstance(result, datetime)

    def test_fallback_created_at_malformed_meta_raises(self, tmp_path: Path) -> None:
        """Malformed meta.json: _fallback_created_at raises MissionMetaReadError (FR-007 fail-closed)."""
        feature_dir = tmp_path / "kitty-specs" / "099-wp09-lifecycle-contract"
        feature_dir.mkdir(parents=True)
        (feature_dir / "meta.json").write_text("{bad json", encoding="utf-8")

        with pytest.raises(MissionMetaReadError, match="Malformed JSON"):
            _fallback_created_at(feature_dir)

    def test_last_merge_marker_at_missing_meta_returns_none(self, tmp_path: Path) -> None:
        """Missing meta.json: _last_merge_marker_at returns None without raising.

        With allow_missing=True, load_meta returns None; ``None or {}`` yields {}.
        No ``merged_at`` key in the empty dict so _parse_dt(None) returns None.
        """
        feature_dir = tmp_path / "kitty-specs" / "099-wp09-lifecycle-contract"
        feature_dir.mkdir(parents=True)
        assert not (feature_dir / "meta.json").exists()

        result = _last_merge_marker_at(feature_dir)
        assert result is None

    def test_last_merge_marker_at_malformed_meta_raises(self, tmp_path: Path) -> None:
        """Malformed meta.json: _last_merge_marker_at raises MissionMetaReadError (FR-007 fail-closed)."""
        feature_dir = tmp_path / "kitty-specs" / "099-wp09-lifecycle-contract"
        feature_dir.mkdir(parents=True)
        (feature_dir / "meta.json").write_text("{bad json", encoding="utf-8")

        with pytest.raises(MissionMetaReadError, match="Malformed JSON"):
            _last_merge_marker_at(feature_dir)
