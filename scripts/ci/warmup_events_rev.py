#!/usr/bin/env python3
"""Resolve the Events revision the warmup environment must carry.

Core installs two clients spec-kitty-events generates from its ledger contracts and releases
together (:data:`EVENTS_PACKAGES`), so one version names both; two different ones are refused.

``.github/actions/warmup`` builds one editable test environment per run and keys its
dependency cache on the revision it resolved. That revision used to be an input with
an explicit default, which drifted from ``uv.lock`` and became a
second authority that lied: ``uv sync --frozen`` installs the locked version whatever
the input said, so the cache key advertised an environment nobody built. This script
is the one resolver instead:

* ``pr``: the version ``uv.lock`` locks. The lock is *the* authority a frozen sync
  follows, so a lock bump (and only a lock bump) changes the key.
* ``full``: the newest final release the project's own requirement allows, read from
  the package index uv resolves it from. Full mode exists to notice upstream drift;
  resolving it from the lock would make it a no-op.

Full mode follows the resolution configuration ``pyproject.toml`` declares rather than
a fixed host (#8398). Events releases on GitHub only and core's release
index serves it (ADR 2026-04-25-1 Amendment 2026-12-17). The candidate indexes are
the ``[[tool.uv.index]]`` entries in declaration order, then PyPI unless an index is marked
``default`` (``explicit`` indexes serve only pinned sources, of which core has none), and
the first index that lists the package is the only one consulted: uv's default
``first-index`` strategy. Among that index's non-yanked final releases the newest that
satisfies the ``[project].dependencies`` specifier of both clients wins, the same answer ``uv lock
--upgrade-package`` gives the nightly ``events-latest`` lane.

It prints exactly the version to stdout and a stable ``WARMUP_*`` code on stderr,
exiting 1 on refusal (2 for an unknown mode, argparse's own contract). It imports
only the standard library so it runs on the bare runner interpreter, before uv or
the project environment exist.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

EVENTS_PACKAGES = ("openkitty-events-mission-status-client", "openkitty-events-mission-write-client")
PYPI_SIMPLE_URL = "https://pypi.org/simple/"

WARMUP_MODE_INVALID = "WARMUP_MODE_INVALID"
WARMUP_EVENTS_UNLOCKED = "WARMUP_EVENTS_UNLOCKED"
WARMUP_EVENTS_INVALID = "WARMUP_EVENTS_INVALID"
WARMUP_EVENTS_LOOKUP_FAILED = "WARMUP_EVENTS_LOOKUP_FAILED"

_MODES = ("pr", "full")
# A PEP 440-ish release identifier: it becomes `uv sync --upgrade-package <pkg>==<rev>`
# and part of a cache key, so anything else (empty, whitespace, a path, a range) is refused.
_VERSION_RE = re.compile(r"[0-9][0-9A-Za-z.+-]*")
_DEFAULT_LOCK = Path("uv.lock")
_DEFAULT_PYPROJECT = Path("pyproject.toml")
# A final release (no pre, post, dev or local segment): the only kind full mode installs.
_FINAL_RE = re.compile(r"[0-9]+(?:\.[0-9]+)*")
_REQUIREMENT_NAME_RE = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)")
_SPECIFIER_RE = re.compile(r"\s*(>=|<=|==|!=|>|<)\s*([0-9]+(?:\.[0-9]+)*)\s*")
_ANCHOR_RE = re.compile(r"<a\b([^>]*)>([^<]*)</a>", re.IGNORECASE)
_ARCHIVE_SUFFIXES = (".whl", ".tar.gz", ".zip")

# fetch(url) -> the PEP 503 page body, or None when the index does not list the project (HTTP 404).
Fetcher = Callable[[str], str | None]


class EventsRevError(RuntimeError):
    """One refusal: a stable ``WARMUP_*`` code and a message naming the source."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code} {message}")
        self.code = code


def _version(value: Any, source: str, code: str, package: str) -> str:
    """*value* as a usable revision of *package*, or a coded refusal naming *source*."""
    if not isinstance(value, str) or not _VERSION_RE.fullmatch(value):
        raise EventsRevError(code, f"{source} does not record a usable {package} version: {value!r}")
    return value


def locked_version(lock_path: Path, package: str) -> str:
    """The version *lock_path* locks for *package* — the one a frozen sync installs."""
    path = Path(lock_path)
    try:
        lock = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise EventsRevError(WARMUP_EVENTS_UNLOCKED, f"cannot read {path}: {exc}; run `uv lock` in the checkout") from exc
    except tomllib.TOMLDecodeError as exc:
        raise EventsRevError(WARMUP_EVENTS_INVALID, f"{path} is not valid TOML: {exc}") from exc

    entries = [entry for entry in lock.get("package", []) if isinstance(entry, dict) and entry.get("name") == package]
    if not entries:
        raise EventsRevError(
            WARMUP_EVENTS_UNLOCKED,
            f"{path} locks no {package}; pr mode has no revision to install (run `uv lock` in the checkout)",
        )
    versions = {_version(entry.get("version"), str(path), WARMUP_EVENTS_INVALID, package) for entry in entries}
    if len(versions) > 1:
        names = ", ".join(sorted(versions))
        raise EventsRevError(WARMUP_EVENTS_INVALID, f"{path} locks {package} at more than one version ({names}); the warmup environment cannot name one revision")
    return versions.pop()


def _normalize(name: str) -> str:
    """PEP 503 project-name normalisation."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _read_pyproject(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise EventsRevError(WARMUP_EVENTS_INVALID, f"cannot read {path}: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise EventsRevError(WARMUP_EVENTS_INVALID, f"{path} is not valid TOML: {exc}") from exc


def candidate_indexes(pyproject: dict[str, Any]) -> list[str]:
    """The simple-API base URLs uv consults, in its priority order."""
    declared = pyproject.get("tool", {}).get("uv", {}).get("index", [])
    if not isinstance(declared, list):
        raise EventsRevError(WARMUP_EVENTS_INVALID, "[[tool.uv.index]] is not an array of tables")
    urls: list[str] = []
    default: str | None = None
    for entry in declared:
        if not isinstance(entry, dict) or not isinstance(entry.get("url"), str):
            raise EventsRevError(WARMUP_EVENTS_INVALID, f"a [[tool.uv.index]] entry has no url: {entry!r}")
        if entry.get("explicit") is True:
            continue  # serves only packages pinned to it through [tool.uv.sources]
        if entry.get("default") is True:
            default = entry["url"]
            continue
        urls.append(entry["url"])
    urls.append(default if default is not None else PYPI_SIMPLE_URL)
    return [url if url.endswith("/") else f"{url}/" for url in urls]


def requirement_specifiers(pyproject: dict[str, Any], package: str) -> list[tuple[str, tuple[int, ...]]]:
    """The version bounds ``[project].dependencies`` declares for *package*."""
    for requirement in pyproject.get("project", {}).get("dependencies", []):
        match = _REQUIREMENT_NAME_RE.fullmatch(str(requirement).split(";", 1)[0])
        if match is None or _normalize(match.group(1)) != _normalize(package):
            continue
        specifiers: list[tuple[str, tuple[int, ...]]] = []
        for clause in filter(None, (part.strip() for part in match.group(2).split(","))):
            spec = _SPECIFIER_RE.fullmatch(clause)
            if spec is None:
                raise EventsRevError(WARMUP_EVENTS_INVALID, f"pyproject.toml requires {package} with {clause!r}, which this resolver cannot evaluate")
            specifiers.append((spec.group(1), _release(spec.group(2))))
        return specifiers
    raise EventsRevError(WARMUP_EVENTS_INVALID, f"pyproject.toml [project].dependencies does not require {package}")


def _release(version: str) -> tuple[int, ...]:
    parts = [int(part) for part in version.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _satisfies(version: tuple[int, ...], specifiers: Sequence[tuple[str, tuple[int, ...]]]) -> bool:
    checks: dict[str, Callable[[tuple[int, ...], tuple[int, ...]], bool]] = {
        ">=": lambda v, b: v >= b,
        "<=": lambda v, b: v <= b,
        ">": lambda v, b: v > b,
        "<": lambda v, b: v < b,
        "==": lambda v, b: v == b,
        "!=": lambda v, b: v != b,
    }
    return all(checks[op](version, bound) for op, bound in specifiers)


def listed_final_versions(page: str, package: str) -> set[str]:
    """Final-release versions a PEP 503 project page offers, yanked files left out."""
    prefix = _normalize(package)
    versions: set[str] = set()
    for attributes, text in _ANCHOR_RE.findall(page):
        if "data-yanked" in attributes:
            continue
        filename = text.strip()
        suffix = next((s for s in _ARCHIVE_SUFFIXES if filename.endswith(s)), None)
        if suffix is None:
            continue
        stem = filename[: -len(suffix)]
        name, sep, rest = stem.partition("-") if suffix == ".whl" else stem.rpartition("-")
        version = rest.split("-", 1)[0] if suffix == ".whl" else rest
        if sep and _normalize(name) == prefix and _FINAL_RE.fullmatch(version):
            versions.add(version)
    return versions


def _fetch_index_page(url: str) -> str | None:
    request = urllib.request.Request(url, headers={"Accept": "text/html"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return str(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise EventsRevError(WARMUP_EVENTS_LOOKUP_FAILED, f"cannot read {url}: {exc}") from exc
    except (OSError, ValueError) as exc:
        raise EventsRevError(WARMUP_EVENTS_LOOKUP_FAILED, f"cannot read {url}: {exc}") from exc


def allowed_versions(pyproject: dict[str, Any], package: str, reader: Fetcher) -> set[str]:
    """The final releases of *package* that the project's index and requirement allow (never empty)."""
    specifiers = requirement_specifiers(pyproject, package)
    for index in candidate_indexes(pyproject):
        url = f"{index}{_normalize(package)}/"
        page = reader(url)
        if page is None:
            continue  # not on this index; uv moves on to the next one
        allowed = {v for v in listed_final_versions(page, package) if _satisfies(_release(v), specifiers)}
        if not allowed:
            # first-index: uv does not fall through once an index lists the project.
            raise EventsRevError(WARMUP_EVENTS_LOOKUP_FAILED, f"{url} lists no final {package} release that pyproject.toml allows")
        return allowed
    raise EventsRevError(WARMUP_EVENTS_LOOKUP_FAILED, f"no index pyproject.toml declares lists {package}")


def locked_revision(lock_path: Path = _DEFAULT_LOCK) -> str:
    """The one version *lock_path* locks both clients at."""
    locked = {package: locked_version(lock_path, package) for package in EVENTS_PACKAGES}
    if len(set(locked.values())) > 1:
        names = ", ".join(f"{package} {version}" for package, version in locked.items())
        raise EventsRevError(WARMUP_EVENTS_INVALID, f"{lock_path} locks the Events clients at different versions ({names}); they are released together")
    return next(iter(locked.values()))


def latest_allowed_revision(pyproject_path: Path = _DEFAULT_PYPROJECT, *, fetch: Fetcher | None = None) -> str:
    """The newest final release both clients have that the project's index and requirement allow."""
    pyproject = _read_pyproject(pyproject_path)
    reader = _fetch_index_page if fetch is None else fetch
    shared = set.intersection(*(allowed_versions(pyproject, package, reader) for package in EVENTS_PACKAGES))
    if not shared:
        raise EventsRevError(WARMUP_EVENTS_LOOKUP_FAILED, f"no release pyproject.toml allows carries both {' and '.join(EVENTS_PACKAGES)}")
    return max(shared, key=_release)


def resolve(
    mode: str,
    *,
    lock_path: Path = _DEFAULT_LOCK,
    pyproject_path: Path = _DEFAULT_PYPROJECT,
    fetch: Fetcher | None = None,
) -> str:
    """The revision *mode* requires: the lock's version for ``pr``, the newest allowed release for ``full``."""
    if mode == "pr":
        return locked_revision(lock_path)
    if mode == "full":
        return latest_allowed_revision(pyproject_path, fetch=fetch)
    raise EventsRevError(WARMUP_MODE_INVALID, f"unknown warmup mode {mode!r} (expected one of: {', '.join(_MODES)})")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="warmup_events_rev", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", required=True, choices=_MODES, help="pr: the version uv.lock pins; full: the newest release the declared index allows")
    parser.add_argument("--lock", default=str(_DEFAULT_LOCK), help="path to uv.lock (relative to the working directory)")
    parser.add_argument("--pyproject", default=str(_DEFAULT_PYPROJECT), help="path to pyproject.toml (relative to the working directory)")
    args = parser.parse_args(argv)
    try:
        print(resolve(args.mode, lock_path=Path(args.lock), pyproject_path=Path(args.pyproject)))
    except EventsRevError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
