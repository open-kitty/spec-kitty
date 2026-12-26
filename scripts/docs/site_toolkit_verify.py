"""Verify the installed git-pinned site dependencies against their pinned commits (ADR 2026-10-31-1, Amendments 2026-12-13 and 2026-12-26).

The doc-kitty toolkit is always checked. The Open Kitty theme package
(``@open-kitty/design``, Amendment 2026-12-26) is checked the same way whenever
``site/package.json`` names it in any dependency section (:data:`DEPENDENCY_SECTIONS`)
or it is installed under ``site/node_modules``; it then must be a commit pin too. It
fails closed: an installed theme that no section declares is refused, as is a package
declared in two sections with different specifiers, or with a specifier that is not a
string.

pnpm 10 fetches each ``github:`` pin of ``site/package.json`` as a codeload tarball,
which carries no integrity hash, so nothing at install time checks the bytes against
the pinned commit. This check restores that: it fetches the pinned commit with git
(git verifies every object it receives against its hash, so the commit's tree is
content-addressed) and requires every file pnpm installed to have exactly the git
blob id the commit records for it (under ``src/`` for the toolkit, at the repository
root for the theme package). A file the commit does not hold, or
holds with other content, fails the check. A published file that is missing is not
detected (an import of it then fails).

pnpm installs only the files a package's ``package.json`` publishes, so files of the
commit that are not installed are not an error. pnpm's bin links,
``node_modules/.bin/``, are skipped; anything else under the package's
``node_modules/`` must match the commit like any other file.

Run it after ``pnpm install --frozen-lockfile --ignore-scripts`` and before anything
executes toolkit code (``pnpm rebuild``, the frontmatter gate, the build): without
``--ignore-scripts`` a tampered tarball could run its own ``prepare`` script during the
install by naming itself after an allowed build. Standard library and ``git`` only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Final

__all__ = ["DEPENDENCY_SECTIONS", "DESIGN", "TOOLKIT", "Pin", "VerifyError", "main", "pinned_commit", "verify"]

_SITE_DIR: Final[Path] = Path(__file__).resolve().parents[2] / "site"
#: The ``package.json`` sections a dependency can be declared in; pnpm installs from each of them.
DEPENDENCY_SECTIONS: Final[tuple[str, ...]] = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")


@dataclass(frozen=True)
class Pin:
    """A git-pinned site dependency: its package name, the specifier shape and where to fetch it."""

    package: str
    spec: re.Pattern[str]
    repo_url: str


TOOLKIT: Final[Pin] = Pin(
    "@open-kitty/doc-toolkit",
    re.compile(r"^github:open-kitty/doc-kitty#(?P<sha>[0-9a-f]{40})&path:/(?P<path>[A-Za-z0-9._/-]+)$"),
    "https://github.com/open-kitty/doc-kitty.git",
)
DESIGN: Final[Pin] = Pin(
    "@open-kitty/design",
    re.compile(r"^github:open-kitty/open-kitty-design#(?P<sha>[0-9a-f]{40})$"),
    "https://github.com/open-kitty/open-kitty-design.git",
)
# Kept for the toolkit-only callers and messages.
_TOOLKIT: Final[str] = TOOLKIT.package
_REPO_URL: Final[str] = TOOLKIT.repo_url


class VerifyError(Exception):
    """The installed toolkit could not be shown to match its pinned commit."""


_ABSENT: Final = object()


def _declared(site_dir: Path, pin: Pin) -> object:
    """The specifier *pin* is declared with in any of the :data:`DEPENDENCY_SECTIONS`, or ``_ABSENT``.

    The value is returned as declared, so a non-string specifier fails the pin match rather than
    reading as undeclared. Two sections declaring it with different specifiers are refused.
    """
    manifest = json.loads((site_dir / "package.json").read_text(encoding="utf-8"))
    specs = []
    for section in DEPENDENCY_SECTIONS:
        entries = manifest.get(section)
        if isinstance(entries, dict) and pin.package in entries and entries[pin.package] not in specs:
            specs.append(entries[pin.package])
    if len(specs) > 1:
        raise VerifyError(f"{pin.package} is declared more than once in {site_dir / 'package.json'}, with different specifiers: {specs!r}")
    return specs[0] if specs else _ABSENT


def _installed(site_dir: Path, pin: Pin) -> bool:
    return (site_dir / "node_modules" / pin.package).exists()


def pinned_commit(site_dir: Path, pin: Pin = TOOLKIT) -> tuple[str, str]:
    """``(commit, subpath)`` of *pin* in ``<site_dir>/package.json`` (subpath ``""`` is the repository root)."""
    declared = _declared(site_dir, pin)
    spec = declared if isinstance(declared, str) else ""
    match = pin.spec.match(spec)
    if match is None:
        raise VerifyError(f"{pin.package} in {site_dir / 'package.json'} is not a 40-character commit pin: {None if declared is _ABSENT else declared!r}")
    return match["sha"], (match.groupdict().get("path") or "").strip("/")


def _git(args: list[str], cwd: Path, *, stdin: str | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, input=stdin, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise VerifyError(f"git {' '.join(args[:2])} failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout


def _commit_blobs(repo_url: str, commit: str, subpath: str, scratch: Path) -> dict[str, str]:
    """Blob id per path under *subpath* of *commit*, read from a verified git fetch."""
    _git(["init", "-q", "--bare"], scratch)
    _git(["fetch", "-q", "--depth", "1", repo_url, commit], scratch)
    fetched = _git(["rev-parse", "FETCH_HEAD"], scratch).strip()
    if fetched != commit:
        raise VerifyError(f"fetched {fetched}, not the pinned commit {commit}")
    listing = _git(["ls-tree", "-r", "-z", f"{commit}:{subpath}"], scratch)
    blobs: dict[str, str] = {}
    for entry in filter(None, listing.split("\0")):
        meta, path = entry.split("\t", 1)
        _mode, kind, blob = meta.split()
        if kind == "blob":
            blobs[path] = blob
    if not blobs:
        raise VerifyError(f"{commit}:{subpath} holds no files")
    return blobs


def _installed_files(package_dir: Path) -> list[str]:
    files = [
        path.relative_to(package_dir).as_posix()
        for path in package_dir.rglob("*")
        if (path.is_file() or path.is_symlink()) and path.relative_to(package_dir).parts[:2] != ("node_modules", ".bin")
    ]
    return sorted(files)


def _installed_blobs(package_dir: Path, files: list[str], scratch: Path) -> dict[str, str]:
    regular = [name for name in files if not (package_dir / name).is_symlink()]
    hashed = _git(["hash-object", "--no-filters", "--stdin-paths"], scratch, stdin="".join(f"{package_dir / name}\n" for name in regular))
    blobs = dict(zip(regular, hashed.split(), strict=True))
    for name in files:
        link = package_dir / name
        if link.is_symlink():
            # git stores a symlink as a blob of its target path.
            blobs[name] = _git(["hash-object", "--stdin"], scratch, stdin=str(link.readlink())).strip()
    return blobs


def verify(site_dir: Path = _SITE_DIR, *, repo_url: str | None = None, pin: Pin = TOOLKIT) -> int:
    """Return the number of installed files of *pin* verified; raise :class:`VerifyError` on any mismatch."""
    commit, subpath = pinned_commit(site_dir, pin)
    package = pin.package
    package_dir = (site_dir / "node_modules" / package).resolve()
    if not (package_dir / "package.json").is_file():
        raise VerifyError(f"{package} is not installed under {site_dir / 'node_modules'}; run pnpm install --frozen-lockfile first")
    files = _installed_files(package_dir)
    with tempfile.TemporaryDirectory(prefix="dockitty-verify-") as tmp:
        scratch = Path(tmp)
        expected = _commit_blobs(repo_url or pin.repo_url, commit, subpath, scratch)
        actual = _installed_blobs(package_dir, files, scratch)
    extra = [name for name in files if name not in expected]
    changed = [name for name in files if name in expected and actual[name] != expected[name]]
    if extra or changed:
        lines = [f"the installed {package} does not match {commit}:{subpath}:"]
        lines += [f"  not in the commit: {name}" for name in extra]
        lines += [f"  content differs:   {name}" for name in changed]
        raise VerifyError("\n".join(lines))
    return len(files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site-dir", type=Path, default=_SITE_DIR, help="the site project (default: site/)")
    parser.add_argument("--repo-url", default=_REPO_URL, help="where to fetch the toolkit's pinned commit (default: the doc-kitty repository)")
    parser.add_argument(
        "--design-repo-url", default=DESIGN.repo_url, help="where to fetch the theme package's pinned commit (default: the open-kitty-design repository)"
    )
    args = parser.parse_args(argv)
    for pin, url in ((TOOLKIT, args.repo_url), (DESIGN, args.design_repo_url)):
        try:
            if pin is DESIGN and _declared(args.site_dir, pin) is _ABSENT:
                if not _installed(args.site_dir, pin):
                    continue  # the site does not use the theme: nothing to verify
                raise VerifyError(
                    f"{pin.package} is installed under {args.site_dir / 'node_modules'} but no dependency section of "
                    f"{args.site_dir / 'package.json'} declares it, so its pinned commit is unknown and it cannot be verified"
                )
            count = verify(args.site_dir, repo_url=url, pin=pin)
        except VerifyError as error:
            print(f"site-toolkit-verify: {error}", file=sys.stderr)
            return 1
        commit, _ = pinned_commit(args.site_dir, pin)
        print(f"site-toolkit-verify: {count} installed files of {pin.package} match {commit}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
