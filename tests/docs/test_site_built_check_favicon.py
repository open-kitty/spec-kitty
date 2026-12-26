"""Acceptance tests for the built-site favicon check (ADR 2026-10-31-1, Amendment 2026-12-26).

``scripts/docs/site_built_check_favicon.py`` is a surface of the built-site check
(``site_built_check.py``). When the site declares the Open Kitty theme, the built site's
favicon must be the theme's shield: ``dk-theme-favicon.svg`` at the site root, byte for
byte the shield the theme installed, and every built page's icon link must name it. The
theme finds the toolkit through the build's working directory and only warns when it
cannot, so a build run outside ``site/`` falls back to Starlight's default favicon. A
clean fixture build passes; each mutant fails, naming the defect.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = [pytest.mark.unit, pytest.mark.fast]

BASE = "/spec-kitty"
SHIELD = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path d="M32 4 L58 14 L32 60 L6 14 Z"/></svg>\n'
OTHER_MARK = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="28"/></svg>\n'
THEME_ICON = f'<link rel="shortcut icon" href="{BASE}/dk-theme-favicon.svg" type="image/svg+xml"/>'
DEFAULT_ICON = f'<link rel="shortcut icon" href="{BASE}/favicon.svg" type="image/svg+xml"/>'


def _favicon() -> ModuleType:
    return importlib.import_module("scripts.docs.site_built_check_favicon")


def _built_check() -> ModuleType:
    return importlib.import_module("scripts.docs.site_built_check")


def _write(root: Path, rel: str, data: str | bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")


def _page(icon: str = THEME_ICON) -> str:
    return f"<!DOCTYPE html><html><head><title>A page</title>{icon}</head><body><p>Body</p></body></html>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A clean built theme site: ``site/`` declares and installs the theme, ``site/dist`` carries its shield."""
    site = tmp_path / "site"
    _write(site, "package.json", json.dumps({"dependencies": {"@open-kitty/design": "github:open-kitty/open-kitty-design#" + "a" * 40}}))
    _write(site, "node_modules/@open-kitty/design/assets/shield/open-kitty-shield.svg", SHIELD)
    dist = site / "dist"
    _write(dist, "index.html", _page())
    _write(dist, "guides/live/index.html", _page())
    _write(dist, "404.html", _page())
    _write(dist, "old/index.html", '<!doctype html><title>Redirecting to: /spec-kitty/</title><meta http-equiv="refresh" content="0;url=/spec-kitty/">')
    _write(dist, "dk-theme-favicon.svg", SHIELD)
    return dist


def _findings(dist: Path) -> list[str]:
    return [str(finding) for finding in _favicon().surface(dist, frozenset())]


def test_a_clean_build_has_no_finding(dist: Path) -> None:
    assert _findings(dist) == []


def _fall_back_to_the_default(dist: Path) -> None:
    """What a build run outside ``site/`` gives: the theme set no favicon, so Starlight links its default."""
    (dist / "dk-theme-favicon.svg").unlink()
    for rel in ("index.html", "guides/live/index.html", "404.html"):
        _write(dist, rel, _page(DEFAULT_ICON))


def test_a_build_that_fell_back_to_the_default_favicon_fails(dist: Path) -> None:
    _fall_back_to_the_default(dist)

    findings = _findings(dist)

    assert "favicon: / (dk-theme-favicon.svg: not built, so the theme set no favicon)" in findings
    assert f"favicon: /guides/live/ (guides/live/index.html: the icon link is {BASE}/favicon.svg, not {BASE}/dk-theme-favicon.svg)" in findings
    assert len(findings) == 4, findings


@pytest.mark.parametrize(
    ("mutate", "finding"),
    [
        (
            lambda dist: _write(dist, "dk-theme-favicon.svg", OTHER_MARK),
            "favicon: / (dk-theme-favicon.svg: not the Open Kitty shield the theme installed)",
        ),
        (
            lambda dist: _write(dist, "guides/live/index.html", _page("")),
            "favicon: /guides/live/ (guides/live/index.html: no icon link)",
        ),
        (
            lambda dist: _write(dist, "guides/live/index.html", _page(DEFAULT_ICON)),
            f"favicon: /guides/live/ (guides/live/index.html: the icon link is {BASE}/favicon.svg, not {BASE}/dk-theme-favicon.svg)",
        ),
        (
            lambda dist: (dist.parent / "node_modules/@open-kitty/design/assets/shield/open-kitty-shield.svg").unlink(),
            "favicon: missing (node_modules/@open-kitty/design/assets/shield/open-kitty-shield.svg: the theme's shield is not installed)",
        ),
    ],
    ids=["another-mark", "no-icon-link", "the-default-icon-link", "the-shield-not-installed"],
)
def test_every_mutant_is_reported(dist: Path, mutate: Callable[[Path], None], finding: str) -> None:
    mutate(dist)

    assert _findings(dist) == [finding]


@pytest.mark.parametrize("section", ["devDependencies", "optionalDependencies"])
def test_the_theme_is_seen_in_any_dependency_section(dist: Path, section: str) -> None:
    manifest_path = dist.parent / "package.json"
    manifest = json.loads(manifest_path.read_text())
    manifest[section] = manifest.pop("dependencies")
    manifest_path.write_text(json.dumps(manifest))
    _fall_back_to_the_default(dist)

    assert _findings(dist) != []


def test_a_site_without_the_theme_is_not_checked(dist: Path) -> None:
    (dist.parent / "package.json").write_text(json.dumps({"dependencies": {}}))
    _fall_back_to_the_default(dist)

    assert _findings(dist) == []


def test_the_registered_surface_runs_in_the_built_site_check(dist: Path) -> None:
    _fall_back_to_the_default(dist)

    findings = [str(finding) for finding in _built_check().check(dist, frozenset())]

    assert "favicon: / (dk-theme-favicon.svg: not built, so the theme set no favicon)" in findings
