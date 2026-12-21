"""The warmup environment's events revision comes from the lock, never a stale constant.

The warmup composite used to advertise (and put in its cache key) a
``pinned-events-rev`` default that had drifted from the lock: it said ``10.4.6``
while ``uv.lock`` (and ``pyproject.toml``) required ``spec-kitty-events>=11.3.0,<12``.
``uv sync --frozen`` installs the *locked* version whatever the input says, so the
input was a second authority that lied — and a venv cache hit said nothing about
which revision the environment actually held.

``scripts/ci/warmup_events_rev.py`` is now the one resolver: ``pr`` mode reads the
version ``uv.lock`` locks (the single authority a frozen sync follows), ``full`` mode
resolves the newest release the project's declared index and requirement allow (the
upstream-drift signal). Full mode follows ``pyproject.toml``'s ``[[tool.uv.index]]``
and dependency range, not a fixed host: asking PyPI resolved 11.5.0 after
spec-kitty-events moved to core's release index and reddened every nightly warm-up
(#8398). The script is
stdlib-only so it runs before uv or the project environment exist; the tests load it
by file path, the way ``tests/ci/test_sync_services.py`` loads its script.
"""

from __future__ import annotations

import importlib.util
import io
import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

pytestmark = pytest.mark.fast

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT_PATH = _REPO / "scripts" / "ci" / "warmup_events_rev.py"
_LOCK_PATH = _REPO / "uv.lock"


def _load_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("warmup_events_rev", _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def resolver() -> Iterator[ModuleType]:
    with pytest.MonkeyPatch.context() as patch:
        yield _load_module(patch)


def _lock(directory: Path, *versions: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    packages = "".join(f'[[package]]\nname = "spec-kitty-events"\nversion = "{version}"\n\n' for version in versions)
    path = directory / "uv.lock"
    path.write_text(f"version = 1\nrevision = 3\n\n{packages}", encoding="utf-8")
    return path


def _no_pypi(_url: str) -> str | None:
    raise AssertionError("pr mode must not consult an index")


def _locked_events_version() -> str:
    """Independent oracle: the version the real uv.lock records (no resolver code involved)."""
    lock = tomllib.loads(_LOCK_PATH.read_text(encoding="utf-8"))
    versions = [entry["version"] for entry in lock["package"] if entry.get("name") == "spec-kitty-events"]
    assert len(versions) == 1, versions
    return str(versions[0])


# --------------------------------------------------------------------------- #
# pr mode: uv.lock is the authority
# --------------------------------------------------------------------------- #


def test_pr_revision_is_the_locked_version(resolver: ModuleType) -> None:
    assert resolver.resolve("pr", lock_path=_LOCK_PATH, fetch=_no_pypi) == _locked_events_version()


def test_pr_revision_follows_the_lock_not_a_constant(resolver: ModuleType, tmp_path: Path) -> None:
    """Lock invalidation: a different lock means a different (cache-key) revision."""
    older = resolver.resolve("pr", lock_path=_lock(tmp_path / "older", "11.3.0"), fetch=_no_pypi)
    newer = resolver.resolve("pr", lock_path=_lock(tmp_path / "newer", "11.4.0"), fetch=_no_pypi)

    assert (older, newer) == ("11.3.0", "11.4.0")


def test_the_script_carries_no_hardcoded_events_revision() -> None:
    source = _SCRIPT_PATH.read_text(encoding="utf-8")
    assert "10.4.6" not in source, "the stale 10.4.6 authority must not survive anywhere in the resolver"
    assert re.search(r"uv\.lock|lock_path", source), "pr mode must read the lock"


def test_pr_revision_refuses_a_lock_without_the_events_package(resolver: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "uv.lock"
    path.write_text('version = 1\n\n[[package]]\nname = "something-else"\nversion = "1.0.0"\n', encoding="utf-8")

    with pytest.raises(resolver.EventsRevError) as raised:
        resolver.resolve("pr", lock_path=path, fetch=_no_pypi)

    assert raised.value.code == "WARMUP_EVENTS_UNLOCKED"
    assert "spec-kitty-events" in str(raised.value)


def test_pr_revision_refuses_an_ambiguous_lock(resolver: ModuleType, tmp_path: Path) -> None:
    with pytest.raises(resolver.EventsRevError) as raised:
        resolver.resolve("pr", lock_path=_lock(tmp_path, "11.3.0", "11.4.0"), fetch=_no_pypi)

    assert raised.value.code == "WARMUP_EVENTS_INVALID"
    assert "11.3.0" in str(raised.value) and "11.4.0" in str(raised.value)


@pytest.mark.parametrize("version", ["", "../../etc/passwd", "11.3.0 11.4.0", "latest"])
def test_pr_revision_refuses_a_value_that_is_not_a_version(resolver: ModuleType, tmp_path: Path, version: str) -> None:
    with pytest.raises(resolver.EventsRevError) as raised:
        resolver.resolve("pr", lock_path=_lock(tmp_path, version), fetch=_no_pypi)

    assert raised.value.code == "WARMUP_EVENTS_INVALID"


def test_a_missing_lock_fails_closed_with_the_remedy(resolver: ModuleType, tmp_path: Path) -> None:
    with pytest.raises(resolver.EventsRevError) as raised:
        resolver.resolve("pr", lock_path=tmp_path / "absent.lock", fetch=_no_pypi)

    assert raised.value.code == "WARMUP_EVENTS_UNLOCKED"
    assert "absent.lock" in str(raised.value)


# --------------------------------------------------------------------------- #
# full mode: the declared index and requirement decide, the lock is ignored
# --------------------------------------------------------------------------- #

_RELEASE_INDEX = "https://open-kitty.github.io/spec-kitty/simple/"
_PYPI = "https://pypi.org/simple/"


def _pyproject(directory: Path, requirement: str = "spec-kitty-events>=12.0.0,<13", indexes: str = "") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "pyproject.toml"
    path.write_text(f'[project]\nname = "demo"\ndependencies = ["rich>=13", "{requirement}"]\n\n{indexes}', encoding="utf-8")
    return path


_RELEASE_INDEX_TABLE = f'[[tool.uv.index]]\nname = "spec-kitty-release"\nurl = "{_RELEASE_INDEX}"\n'


def _page(*filenames: str, yanked: tuple[str, ...] = ()) -> str:
    links = [f'<a href="https://example.invalid/{name}#sha256=00">{name}</a><br>' for name in filenames]
    links += [f'<a href="https://example.invalid/{name}" data-yanked="">{name}</a><br>' for name in yanked]
    return "<html><body>" + "".join(links) + "</body></html>"


def _pages(listing: dict[str, str | None]) -> Any:
    seen: list[str] = []

    def fetch(url: str) -> str | None:
        seen.append(url)
        return listing.get(url)

    fetch.seen = seen  # type: ignore[attr-defined]  # test spy: the URLs asked, in order
    return fetch


def test_full_mode_reads_the_index_pyproject_declares_not_pypi(resolver: ModuleType, tmp_path: Path) -> None:
    """#8398: PyPI's newest (11.5.0) is outside the range; the declared release index serves 12.x."""
    fetch = _pages(
        {
            f"{_RELEASE_INDEX}spec-kitty-events/": _page("spec_kitty_events-12.0.0-py3-none-any.whl", "spec_kitty_events-12.0.0.tar.gz"),
            f"{_PYPI}spec-kitty-events/": _page("spec_kitty_events-11.5.0-py3-none-any.whl"),
        }
    )
    pyproject = _pyproject(tmp_path, indexes=_RELEASE_INDEX_TABLE)

    assert resolver.resolve("full", lock_path=tmp_path / "absent.lock", pyproject_path=pyproject, fetch=fetch) == "12.0.0"
    assert fetch.seen == [f"{_RELEASE_INDEX}spec-kitty-events/"], "the first index that lists the project is the only one consulted (uv first-index)"


def test_full_mode_against_the_repository_pyproject_asks_the_release_index_first(resolver: ModuleType) -> None:
    fetch = _pages({f"{_RELEASE_INDEX}spec-kitty-events/": _page("spec_kitty_events-12.3.1-py3-none-any.whl")})

    assert resolver.resolve("full", pyproject_path=_REPO / "pyproject.toml", fetch=fetch) == "12.3.1"
    assert fetch.seen[0] == f"{_RELEASE_INDEX}spec-kitty-events/"


def test_full_mode_picks_the_newest_final_release_the_requirement_allows(resolver: ModuleType, tmp_path: Path) -> None:
    page = _page(
        "spec_kitty_events-12.0.0-py3-none-any.whl",
        "spec_kitty_events-12.10.0-py3-none-any.whl",
        "spec_kitty_events-12.9.4.tar.gz",
        "spec_kitty_events-12.11.0rc1-py3-none-any.whl",
        "spec_kitty_events-13.0.0-py3-none-any.whl",
        "other_package-99.0.0-py3-none-any.whl",
        yanked=("spec_kitty_events-12.12.0-py3-none-any.whl",),
    )
    fetch = _pages({f"{_RELEASE_INDEX}spec-kitty-events/": page})

    resolved = resolver.resolve("full", pyproject_path=_pyproject(tmp_path, indexes=_RELEASE_INDEX_TABLE), fetch=fetch)

    assert resolved == "12.10.0", "numeric ordering, inside >=12,<13, finals only, yanked files ignored"


def test_full_mode_falls_through_to_pypi_only_when_the_declared_index_lacks_the_project(resolver: ModuleType, tmp_path: Path) -> None:
    fetch = _pages({f"{_RELEASE_INDEX}spec-kitty-events/": None, f"{_PYPI}spec-kitty-events/": _page("spec_kitty_events-12.1.0.tar.gz")})

    assert resolver.resolve("full", pyproject_path=_pyproject(tmp_path, indexes=_RELEASE_INDEX_TABLE), fetch=fetch) == "12.1.0"
    assert fetch.seen == [f"{_RELEASE_INDEX}spec-kitty-events/", f"{_PYPI}spec-kitty-events/"]


def test_a_default_index_replaces_pypi_and_an_explicit_one_is_skipped(resolver: ModuleType, tmp_path: Path) -> None:
    indexes = (
        '[[tool.uv.index]]\nname = "pinned"\nurl = "https://pinned.invalid/simple"\nexplicit = true\n\n'
        '[[tool.uv.index]]\nname = "mirror"\nurl = "https://mirror.invalid/simple"\ndefault = true\n'
    )
    fetch = _pages({"https://mirror.invalid/simple/spec-kitty-events/": _page("spec_kitty_events-12.2.0.tar.gz")})

    assert resolver.resolve("full", pyproject_path=_pyproject(tmp_path, indexes=indexes), fetch=fetch) == "12.2.0"
    assert fetch.seen == ["https://mirror.invalid/simple/spec-kitty-events/"]


def test_full_mode_refuses_when_the_first_listing_index_has_nothing_in_range(resolver: ModuleType, tmp_path: Path) -> None:
    """The #8398 shape: an index whose releases the requirement excludes is a refusal, not 11.5.0."""
    fetch = _pages({f"{_PYPI}spec-kitty-events/": _page("spec_kitty_events-11.5.0-py3-none-any.whl")})

    with pytest.raises(resolver.EventsRevError) as raised:
        resolver.resolve("full", pyproject_path=_pyproject(tmp_path), fetch=fetch)

    assert raised.value.code == "WARMUP_EVENTS_LOOKUP_FAILED"
    assert fetch.seen == [f"{_PYPI}spec-kitty-events/"]


def test_full_mode_refuses_when_no_index_lists_the_project(resolver: ModuleType, tmp_path: Path) -> None:
    with pytest.raises(resolver.EventsRevError, match="WARMUP_EVENTS_LOOKUP_FAILED"):
        resolver.resolve("full", pyproject_path=_pyproject(tmp_path, indexes=_RELEASE_INDEX_TABLE), fetch=_pages({}))


@pytest.mark.parametrize("requirement", ["spec-kitty-events~=12.0", "spec-kitty-events==12.*"])
def test_full_mode_refuses_a_specifier_it_cannot_evaluate(resolver: ModuleType, tmp_path: Path, requirement: str) -> None:
    with pytest.raises(resolver.EventsRevError, match="WARMUP_EVENTS_INVALID"):
        resolver.resolve("full", pyproject_path=_pyproject(tmp_path, requirement=requirement), fetch=_pages({}))


def test_full_mode_refuses_a_pyproject_that_does_not_require_the_package(resolver: ModuleType, tmp_path: Path) -> None:
    with pytest.raises(resolver.EventsRevError, match="WARMUP_EVENTS_INVALID"):
        resolver.resolve("full", pyproject_path=_pyproject(tmp_path, requirement="other>=1"), fetch=_pages({}))


def test_full_mode_fetch_is_bounded_and_treats_404_as_not_listed(resolver: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def response(request: Any, *, timeout: int) -> io.BytesIO:
        assert timeout == 30
        if request.full_url.startswith(_RELEASE_INDEX):
            raise resolver.urllib.error.HTTPError(request.full_url, 404, "Not Found", None, None)
        return io.BytesIO(_page("spec_kitty_events-12.0.1-py3-none-any.whl").encode())

    monkeypatch.setattr(resolver.urllib.request, "urlopen", response)
    assert resolver.resolve("full", pyproject_path=_pyproject(tmp_path, indexes=_RELEASE_INDEX_TABLE)) == "12.0.1"


@pytest.mark.parametrize("failure", ["oserror", "http500"])
def test_full_mode_transport_failures_are_coded_refusals(resolver: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: str) -> None:
    def response(request: Any, *, timeout: int) -> io.BytesIO:
        assert timeout == 30
        if failure == "oserror":
            raise OSError("test transport failure")
        raise resolver.urllib.error.HTTPError(request.full_url, 500, "boom", None, None)

    monkeypatch.setattr(resolver.urllib.request, "urlopen", response)
    with pytest.raises(resolver.EventsRevError, match="WARMUP_EVENTS_LOOKUP_FAILED"):
        resolver.resolve("full", pyproject_path=_pyproject(tmp_path, indexes=_RELEASE_INDEX_TABLE))


def test_malformed_toml_is_a_coded_refusal(resolver: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "uv.lock"
    path.write_text("invalid =", encoding="utf-8")
    with pytest.raises(resolver.EventsRevError, match="WARMUP_EVENTS_INVALID"):
        resolver.locked_version(path)


def test_an_unknown_mode_is_refused(resolver: ModuleType) -> None:
    with pytest.raises(resolver.EventsRevError) as raised:
        resolver.resolve("nightly", lock_path=_LOCK_PATH, fetch=_no_pypi)

    assert raised.value.code == "WARMUP_MODE_INVALID"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def test_cli_prints_only_the_revision(resolver: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    assert resolver.main(["--mode", "pr", "--lock", str(_LOCK_PATH)]) == 0
    assert capsys.readouterr().out.strip() == _locked_events_version()


def test_cli_reports_a_stable_code_on_a_missing_lock(resolver: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert resolver.main(["--mode", "pr", "--lock", str(tmp_path / "absent.lock")]) == 1
    assert "WARMUP_EVENTS_UNLOCKED" in capsys.readouterr().err


def test_cli_rejects_an_unknown_mode(resolver: ModuleType) -> None:
    with pytest.raises(SystemExit) as raised:
        resolver.main(["--mode", "nightly"])

    assert raised.value.code == 2


def test_the_script_imports_only_the_standard_library() -> None:
    """It runs on the bare runner interpreter, before uv installs anything."""
    source = _SCRIPT_PATH.read_text(encoding="utf-8")
    project_imports = set(re.findall(r"^(?:from|import)\s+(specify_cli|charter|runtime|mission_runtime|glossary|doctrine|kernel)\b", source, re.MULTILINE))
    assert project_imports == set(), project_imports
