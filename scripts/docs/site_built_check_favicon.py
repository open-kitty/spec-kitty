"""The ``favicon`` surface of the built-site check (ADR 2026-10-31-1, Amendment 2026-12-26).

When the site declares the Open Kitty theme (``@open-kitty/design``, in any dependency
section of ``package.json`` beside ``dist``), the built site's favicon must be the theme's
shield:

* ``dk-theme-favicon.svg`` is built at the site root (doc-kitty's ``lib/favicon.ts`` copies a
  theme favicon there);
* it is byte for byte the shield the theme installed,
  ``node_modules/@open-kitty/design/assets/shield/open-kitty-shield.svg`` (which
  ``site_toolkit_verify`` has checked against the theme's pinned commit);
* every built page links it as its icon (``<link rel="... icon" href="/spec-kitty/dk-theme-favicon.svg">``).

The theme finds the toolkit through the build's working directory and only warns when it
cannot, and doc-kitty only warns when a theme favicon does not resolve. Either way the build
passes with Starlight's default favicon link and no file behind it. A build run from outside
``site/`` gives exactly that, so this surface is what fails it. The comparison needs no
network: the shield is read from the installed theme.

A site that does not declare the theme is not checked. A redirect stub (#6933) is not a page
and is skipped. Standard library only (``html.parser``).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING, Final

from scripts.docs._dockitty_contract import redirect_stub_target
from scripts.docs.site_toolkit_verify import DEPENDENCY_SECTIONS, DESIGN

if TYPE_CHECKING:
    from scripts.docs.site_built_check import Finding

__all__ = ["FAVICON_FILE", "SHIELD", "SURFACE", "surface", "uses_theme"]

#: The surface name the findings carry (the key in ``site_built_check.SURFACES``).
SURFACE: Final[str] = "favicon"

#: Where doc-kitty emits a theme's favicon, relative to ``dist`` (``DK_FAVICON_BASENAME`` plus the shield's extension).
FAVICON_FILE: Final[str] = "dk-theme-favicon.svg"

#: The theme's shield, relative to the site project (the theme's ``assets.favicon``).
SHIELD: Final[str] = f"node_modules/{DESIGN.package}/assets/shield/open-kitty-shield.svg"

_HTML_SUFFIX: Final[str] = ".html"


class _IconLinks(HTMLParser):
    """The ``href`` of every ``<link>`` whose ``rel`` holds ``icon``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if tag == "link" and "icon" in values.get("rel", "").lower().split():
            self.hrefs.append(values.get("href", ""))


def uses_theme(site_dir: Path) -> bool:
    """Whether ``<site_dir>/package.json`` declares the Open Kitty theme in any dependency section."""
    manifest_path = site_dir / "package.json"
    if not manifest_path.is_file():
        return False
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return any(isinstance(manifest.get(section), dict) and DESIGN.package in manifest[section] for section in DEPENDENCY_SECTIONS)


def _route(rel: str) -> str:
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return f"/{rel.removesuffix('index.html')}"
    return f"/{rel.removesuffix(_HTML_SUFFIX)}/"


def surface(dist: Path, routes: frozenset[str]) -> Iterator[Finding]:
    """The registered surface: the built favicon is the theme's shield, and every page links it.

    *routes* (the unpublished routes) are the other surfaces' concern, not this one's.
    """
    from scripts.docs.site_built_check import SITE_BASE, Finding  # noqa: PLC0415  (site_built_check registers this surface; a top-level import is a cycle)

    del routes
    site_dir = dist.parent
    if not uses_theme(site_dir):
        return
    shield = site_dir / SHIELD
    built = dist / FAVICON_FILE
    if not shield.is_file():
        yield Finding(SURFACE, "missing", f"{SHIELD}: the theme's shield is not installed")
    elif not built.is_file():
        yield Finding(SURFACE, "/", f"{FAVICON_FILE}: not built, so the theme set no favicon")
    elif built.read_bytes() != shield.read_bytes():
        yield Finding(SURFACE, "/", f"{FAVICON_FILE}: not the Open Kitty shield the theme installed")
    href = f"{SITE_BASE}/{FAVICON_FILE}"
    for page in sorted(dist.rglob(f"*{_HTML_SUFFIX}")):
        html = page.read_text(encoding="utf-8", errors="replace")
        if redirect_stub_target(html) is not None:
            continue  # a redirect stub (#6933) is not a page
        rel = page.relative_to(dist).as_posix()
        links = _IconLinks()
        links.feed(html)
        links.close()
        if not links.hrefs:
            yield Finding(SURFACE, _route(rel), f"{rel}: no icon link")
        for other in (link for link in links.hrefs if link != href):
            yield Finding(SURFACE, _route(rel), f"{rel}: the icon link is {other}, not {href}")
