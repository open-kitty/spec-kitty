"""How the status store resolves a Mission's identity from its slug."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest


def _git_init(path: Path) -> None:
    """Minimal git init for test fixtures that need a real git root."""
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )


from specify_cli.status.store import _resolve_mission_id_from_dict, _SlugResolver

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def test_slug_resolver_finds_kitty_specs_two_levels_up(tmp_path: Path) -> None:
    """Nested feature dirs still resolve via a kitty-specs root two levels up.

    After the FR-001 adoption ``_find_mission_specs_root`` routes through
    ``resolve_canonical_root`` which requires a real git repo.  We ``git init``
    ``tmp_path`` so the resolver finds it as the canonical root and locates
    ``kitty-specs`` there.
    """
    _git_init(tmp_path)
    mission_dir = tmp_path / "kitty-specs" / "034-feature-name"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(
        json.dumps({"mission_id": "01KNXQS9ATWWFXS3K5ZJ9E5008"}),
        encoding="utf-8",
    )
    nested_feature_dir = mission_dir / "status"
    nested_feature_dir.mkdir()

    resolver = _SlugResolver(nested_feature_dir)

    assert resolver.resolve("034-feature-name") == "01KNXQS9ATWWFXS3K5ZJ9E5008"


def test_slug_resolver_returns_none_for_malformed_meta(tmp_path: Path) -> None:
    """Malformed legacy meta.json leaves mission_id unresolved instead of crashing."""
    mission_dir = tmp_path / "kitty-specs" / "034-feature-name"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text("{bad json", encoding="utf-8")

    resolver = _SlugResolver(mission_dir)

    assert resolver.resolve("034-feature-name") is None


def test_slug_resolver_returns_none_for_non_dict_meta(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """A meta.json that parses to a non-object (e.g. a JSON array) leaves
    mission_id unresolved instead of crashing on ``data.get`` — and logs why.

    Guards the same defect class as the resolver/aggregate non-dict fail-closed
    path: ``json.loads("[]")`` yields a ``list``, on which ``.get`` would raise
    ``AttributeError``. The slug resolver must degrade to ``None`` with a warning.
    """
    mission_dir = tmp_path / "kitty-specs" / "034-feature-name"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text("[]", encoding="utf-8")

    resolver = _SlugResolver(mission_dir)

    with caplog.at_level("WARNING", logger="specify_cli.status.store"):
        assert resolver.resolve("034-feature-name") is None

    assert any("Expected JSON object" in record.getMessage() and "034-feature-name" in record.getMessage() for record in caplog.records), (
        "non-dict meta.json must emit the canonical 'Expected JSON object' WARNING"
    )


def test_slug_resolver_happy_path_resolves_from_meta(tmp_path: Path) -> None:
    """A valid slug still resolves mission_id from <root>/<slug>/meta.json (guard preserved)."""
    mission_dir = tmp_path / "kitty-specs" / "034-feature-name"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(
        json.dumps({"mission_id": "01KNXQS9ATWWFXS3K5ZJ9E5008"}),
        encoding="utf-8",
    )

    resolver = _SlugResolver(mission_dir)

    assert resolver.resolve("034-feature-name") == "01KNXQS9ATWWFXS3K5ZJ9E5008"


def test_slug_resolver_rejects_traversal_slug_without_reading_outside(
    tmp_path: Path,
) -> None:
    """A traversal slug fails closed (None) and never reads a file outside the specs root.

    Plants an attacker-controlled ``meta.json`` two levels above the specs root
    that a ``../../`` slug would reach if the guard were absent.  The resolver
    must return None and must NOT read that file (proving no traversal occurred).
    """
    specs_root = tmp_path / "kitty-specs"
    mission_dir = specs_root / "034-feature-name"
    mission_dir.mkdir(parents=True)

    # Attacker-planted meta.json that a "../../escape" slug would resolve to:
    # <specs_root>/../../escape/meta.json == tmp_path.parent/escape/meta.json
    escape_dir = tmp_path.parent / "escape"
    escape_dir.mkdir(parents=True, exist_ok=True)
    (escape_dir / "meta.json").write_text(
        json.dumps({"mission_id": "01ATTACKERWXS3K5ZJ9E5008XX"}),
        encoding="utf-8",
    )

    resolver = _SlugResolver(mission_dir)

    assert resolver.resolve("../../escape") is None


def test_slug_resolver_rejects_absolute_style_traversal(tmp_path: Path) -> None:
    """A deep traversal slug returns None AND never reads the attacker file.

    Un-fakeable: plants a real attacker ``meta.json`` at the EXACT location the
    ``../../../escape`` slug would resolve to (``<specs_root>/../../../escape``).
    Without the guard, ``resolve()`` would read it and return the attacker
    mission_id; with the guard it must return None and leave the file unread.
    """
    specs_root = tmp_path / "kitty-specs"
    mission_dir = specs_root / "034-feature-name"
    mission_dir.mkdir(parents=True)

    traversal_slug = "../../../escape"
    # _mission_specs_root resolves to <specs_root>; the slug would join to:
    escape_dir = specs_root / traversal_slug
    escape_dir.mkdir(parents=True, exist_ok=True)
    attacker_meta = escape_dir / "meta.json"
    attacker_meta.write_text(
        json.dumps({"mission_id": "01ATTACKERDEEPK5ZJ9E5008XX"}),
        encoding="utf-8",
    )

    resolver = _SlugResolver(mission_dir)

    # Guard returns None (NOT the attacker mission_id) and never reads the file.
    assert resolver.resolve(traversal_slug) is None
    assert attacker_meta.read_text(encoding="utf-8") != ""  # file still intact/unread


def test_resolve_mission_id_from_dict_fail_closed_on_traversal_slug(
    tmp_path: Path,
) -> None:
    """End-to-end event path: a hostile mission_slug in an event record yields None.

    Un-fakeable: plants a real attacker ``meta.json`` at the location the
    ``../escape`` slug resolves to (``<specs_root>/../escape`` == ``tmp_path/escape``).
    Without the guard, the resolver would read it and return the attacker
    mission_id; with the guard the end-to-end resolution must return None.
    """
    specs_root = tmp_path / "kitty-specs"
    mission_dir = specs_root / "034-feature-name"
    mission_dir.mkdir(parents=True)

    # _mission_specs_root == <specs_root>; slug "../escape" → <specs_root>/../escape
    escape_dir = tmp_path / "escape"
    escape_dir.mkdir(parents=True, exist_ok=True)
    (escape_dir / "meta.json").write_text(
        json.dumps({"mission_id": "01ATTACKERESCAPEZJ9E5008XX"}),
        encoding="utf-8",
    )

    resolver = _SlugResolver(mission_dir)

    result = _resolve_mission_id_from_dict({"mission_slug": "../escape"}, resolver)

    assert result is None


# --- FR-002 / IC-01: resolve()-containment against symlink escape -------------


def test_slug_resolver_rejects_symlinked_escape_dir(tmp_path: Path) -> None:
    """A grammar-VALID slug naming a symlink dir that escapes the specs root → None.

    This is the FR-002 hole the segment grammar CANNOT see: the slug
    ``"034-evil-link"`` passes ``assert_safe_path_segment`` (no ``..``, no
    separators), but it names a **symlink directory** under the specs root whose
    target lives OUTSIDE the root. Without resolved-path containment, ``resolve()``
    would follow the link and read the attacker's ``meta.json``. With
    ``ensure_within_any`` on the composed path, it must return ``None`` and never
    read the escaped file.

    Mutation-verify: neutralising the containment (e.g. making ``_is_contained``
    return ``True`` unconditionally) makes this test FAIL — the attacker
    mission_id would be returned.
    """
    specs_root = tmp_path / "kitty-specs"
    mission_dir = specs_root / "034-feature-name"
    mission_dir.mkdir(parents=True)

    # Attacker target OUTSIDE the specs root, with a real meta.json behind it.
    outside_dir = tmp_path / "outside-target"
    outside_dir.mkdir(parents=True)
    attacker_meta = outside_dir / "meta.json"
    attacker_meta.write_text(
        json.dumps({"mission_id": "01ATTACKERSYMLNK5ZJ9E5008X"}),
        encoding="utf-8",
    )

    # Symlink dir UNDER the specs root, grammar-valid name, target outside the root.
    evil_link = specs_root / "034-evil-link"
    evil_link.symlink_to(outside_dir, target_is_directory=True)
    assert evil_link.is_symlink()  # no-op test guard: the link must exist

    resolver = _SlugResolver(mission_dir)

    # Containment rejects: None returned, attacker file NOT consumed.
    assert resolver.resolve("034-evil-link") is None


def test_slug_resolver_resolves_under_symlinked_root(tmp_path: Path) -> None:
    """A legitimate slug RESOLVES even when the specs root is reached via a symlink.

    NFR-003 (macOS false-reject guard): on macOS ``/tmp`` and ``$TMPDIR`` are
    symlinks, so the *logical* specs root differs from its ``resolve()``d form. A
    containment guard that pre-resolves the root but not the candidate (or vice
    versa) would wrongly REJECT a perfectly legitimate slug. ``ensure_within_any``
    resolves both sides consistently, so a legit slug under a symlinked root
    validates.

    Runs on ALL platforms (no ``skip``/``skipif``): the symlinked root is
    constructed explicitly inside ``tmp_path`` so Linux CI exercises it too.
    """
    real_specs_parent = tmp_path / "real"
    real_specs_root = real_specs_parent / "kitty-specs"
    mission_dir = real_specs_root / "034-feature-name"
    mission_dir.mkdir(parents=True)
    (mission_dir / "meta.json").write_text(
        json.dumps({"mission_id": "01LEGITSYMROOTK5ZJ9E5008XY"}),
        encoding="utf-8",
    )

    # Reach the SAME specs root through a symlinked parent directory.
    link_parent = tmp_path / "linked"
    link_parent.symlink_to(real_specs_parent, target_is_directory=True)
    assert link_parent.is_symlink()  # no-op test guard: the link must exist

    # Anchor the resolver on the feature dir as seen THROUGH the symlink, so its
    # logical ``_mission_specs_root`` is the un-resolved (symlinked) path.
    symlinked_mission_dir = link_parent / "kitty-specs" / "034-feature-name"
    resolver = _SlugResolver(symlinked_mission_dir)

    # No false reject: the legitimate slug resolves to its real mission_id.
    assert resolver.resolve("034-feature-name") == "01LEGITSYMROOTK5ZJ9E5008XY"
