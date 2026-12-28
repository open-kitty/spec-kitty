"""The release index generator (scripts/release/build_simple_index.py, ADR 2026-12-15-1).

Offline: the Releases API payload and checksum files are fixtures, and "the index" is served
on loopback. What is verified is the index's contract with installers and with the release:
PEP 503 pages pip resolves, links carrying the checksum the release recorded (and pip enforcing
it), and no file whose digest disagrees with the release's checksum file.
"""

from __future__ import annotations

import hashlib
import io
import importlib.util
import subprocess
import sys
import threading
import zipfile
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.fast

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release" / "build_simple_index.py"
_CLI = "spec_kitty_cli-4.0.0rc9-py3-none-any.whl"
_SDIST = "spec_kitty_cli-4.0.0rc9.tar.gz"
_SERVICES = "spec_kitty_services-4.0.0rc9-py3-none-manylinux_2_39_x86_64.whl"
_A, _B, _C = "a" * 64, "b" * 64, "c" * 64
_DOWNLOAD = "https://github.com/open-kitty/spec-kitty/releases/download/v4.0.0rc9/"


@pytest.fixture(scope="module")
def index() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("build_simple_index", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Registered for the dataclasses the script defines, and removed again after the module.
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
        yield module


def _asset(name: str, digest: str | None = None) -> dict[str, object]:
    asset: dict[str, object] = {"name": name, "browser_download_url": _DOWNLOAD + name}
    if digest is not None:
        asset["digest"] = f"sha256:{digest}"
    return asset


_SUMS = {
    _DOWNLOAD + "SHA256SUMS.txt": f"{_A}  dist/{_CLI}\n{_B}  dist/{_SDIST}\n",
    _DOWNLOAD + "SHA256SUMS-services.txt": f"{_C}  dist-services/{_SERVICES}\n",
}


def _release(*assets: dict[str, object], draft: bool = False) -> dict[str, object]:
    sums = [_asset("SHA256SUMS.txt"), _asset("SHA256SUMS-services.txt")]
    return {"tag_name": "v4.0.0rc9", "draft": draft, "assets": [*assets, *sums, _asset("sbom.cdx.json")]}


def _serve(root: Path) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def test_every_released_distribution_is_listed_with_the_checksum_its_release_recorded(index: ModuleType) -> None:
    release = _release(_asset(_CLI, _A), _asset(_SDIST), _asset(_SERVICES, _C))
    pages = index.render(index.collect_files([release], _SUMS.__getitem__).files)

    cli = index.listed_digests(pages["spec-kitty-cli/index.html"], "https://open-kitty.github.io/spec-kitty/simple/spec-kitty-cli/")
    services = index.listed_digests(pages["spec-kitty-services/index.html"], "https://open-kitty.github.io/spec-kitty/simple/spec-kitty-services/")
    assert cli == {_CLI: _A, _SDIST: _B}
    assert services == {_SERVICES: _C}
    assert _DOWNLOAD + _CLI in pages["spec-kitty-cli/index.html"]
    assert 'href="spec-kitty-cli/"' in pages["index.html"]


def test_a_file_whose_digest_disagrees_with_the_checksum_file_is_never_listed(index: ModuleType) -> None:
    release = _release(_asset(_CLI, "d" * 64), _asset(_SDIST, _B))
    collected = index.collect_files([release], _SUMS.__getitem__)
    assert [item.filename for item in collected.files] == [_SDIST]
    assert len(collected.rejected) == 1
    assert _CLI in collected.rejected[0]


def test_drafts_and_files_without_a_checksum_are_not_listed(index: ModuleType) -> None:
    unsummed = "spec_kitty_cli-4.0.0rc9-py2-none-any.whl"
    draft = _release(_asset(_CLI, _A), draft=True)
    published = _release(_asset(unsummed))
    assert index.collect_files([draft, published], _SUMS.__getitem__).files == []


def _minimal_wheel() -> bytes:
    buffer = io.BytesIO()
    info = "spec_kitty_cli-4.0.0rc9.dist-info"
    with zipfile.ZipFile(buffer, "w") as wheel:
        wheel.writestr(f"{info}/METADATA", "Metadata-Version: 2.1\nName: spec-kitty-cli\nVersion: 4.0.0rc9\n")
        wheel.writestr(f"{info}/WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        wheel.writestr(f"{info}/RECORD", "")
    return buffer.getvalue()


@pytest.mark.parametrize("tamper", [False, True], ids=["checksum-matches", "bytes-differ"])
def test_pip_downloads_through_the_index_only_the_bytes_the_release_recorded(index: ModuleType, tmp_path: Path, tamper: bool) -> None:
    payload = _minimal_wheel()
    server, base = _serve(tmp_path)
    try:
        (tmp_path / "download").mkdir()
        (tmp_path / "download" / _CLI).write_bytes(payload + (b"tampered" if tamper else b""))
        digest = hashlib.sha256(payload).hexdigest()  # noqa: TID251 -- the file-integrity digest pip checks (PEP 503 #sha256)
        release = {
            "tag_name": "v4.0.0rc9",
            "assets": [
                {"name": _CLI, "browser_download_url": f"{base}/download/{_CLI}"},
                {"name": "SHA256SUMS.txt", "browser_download_url": "sums"},
            ],
        }
        collected = index.collect_files([release], {"sums": f"{digest}  dist/{_CLI}\n"}.__getitem__)
        index.write_index(index.render(collected.files), tmp_path / "simple")

        command = [sys.executable, "-m", "pip", "download", "--no-deps", "--no-cache-dir", "--disable-pip-version-check"]
        command += ["--dest", str(tmp_path / "dl"), "--index-url", f"{base}/simple/", "spec-kitty-cli==4.0.0rc9"]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    finally:
        server.shutdown()

    if tamper:
        assert result.returncode != 0
        assert "HASH" in (result.stdout + result.stderr).upper()
    else:
        assert result.returncode == 0, result.stderr
        assert (tmp_path / "dl" / _CLI).read_bytes() == payload


@pytest.fixture
def live_index(index: ModuleType, tmp_path: Path) -> Iterator[str]:
    root = tmp_path / "site"
    release = _release(_asset(_CLI, _A), _asset(_SDIST, _B), _asset(_SERVICES, _C))
    index.write_index(index.render(index.collect_files([release], _SUMS.__getitem__).files), root / "simple")
    server, base = _serve(root)
    try:
        yield f"{base}/simple/"
    finally:
        server.shutdown()


def _sums_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "SHA256SUMS.txt"
    path.write_text(text, encoding="utf-8")
    return path


def _check(index: ModuleType, url: str, sums: Path, timeout: str) -> int:
    return int(index.main(["check", "--index-url", url, "--project", "spec-kitty-cli", "--sums", str(sums), "--timeout", timeout, "--interval", "0"]))


def test_check_passes_when_the_index_lists_the_build(index: ModuleType, live_index: str, tmp_path: Path) -> None:
    assert _check(index, live_index, _sums_file(tmp_path, f"{_A}  dist/{_CLI}\n{_B}  dist/{_SDIST}\n"), "0") == 0


def test_check_fails_at_once_when_the_index_lists_other_bytes(index: ModuleType, live_index: str, tmp_path: Path) -> None:
    # A long timeout: the failure must not wait for it.
    assert _check(index, live_index, _sums_file(tmp_path, f"{'e' * 64}  dist/{_CLI}\n"), "600") == 1


def test_check_gives_up_when_the_version_never_appears(index: ModuleType, live_index: str, tmp_path: Path) -> None:
    assert _check(index, live_index, _sums_file(tmp_path, f"{_A}  dist/spec_kitty_cli-9.9.9-py3-none-any.whl\n"), "0") == 1


def test_build_refuses_an_index_without_the_cli(index: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An API answer with no releases must fail the deploy, never publish an empty /simple/."""
    monkeypatch.setattr(index, "fetch_releases", lambda _repository, _token: [])
    out = tmp_path / "simple"
    assert index.main(["build", "--repository", "open-kitty/spec-kitty", "--out", str(out)]) == 1
    assert not out.exists()


_EVENTS = "spec_kitty_events-12.0.0-py3-none-any.whl"
_EVENTS_SDIST = "spec_kitty_events-12.0.0.tar.gz"
_EVENTS_DOWNLOAD = "https://github.com/open-kitty/spec-kitty-events/releases/download/v12.0.0/"
_D, _E = "d" * 64, "e" * 64


def _events_release(*extra: str) -> dict[str, object]:
    """An Events release as its repository publishes it: one checksum file named ``SHA256SUMS``."""
    names = [_EVENTS, _EVENTS_SDIST, *extra, "SHA256SUMS"]
    return {"tag_name": "v12.0.0", "draft": False, "assets": [{"name": n, "browser_download_url": _EVENTS_DOWNLOAD + n} for n in names]}


_EVENTS_SUMS = {_EVENTS_DOWNLOAD + "SHA256SUMS": f"{_D}  {_EVENTS}\n{_E}  {_EVENTS_SDIST}\n{_A}  {_CLI}\n"}


def test_the_events_release_is_listed_and_can_supply_only_its_own_project(index: ModuleType) -> None:
    """spec-kitty-events comes from its own releases; that repository can never place a CLI file."""
    collected = index.collect_files([_events_release(_CLI)], _EVENTS_SUMS.__getitem__, ("spec-kitty-events",))
    pages = index.render(collected.files)

    events = index.listed_digests(pages["spec-kitty-events/index.html"], "https://open-kitty.github.io/spec-kitty/simple/spec-kitty-events/")
    assert events == {_EVENTS: _D, _EVENTS_SDIST: _E}
    assert _EVENTS_DOWNLOAD + _EVENTS in pages["spec-kitty-events/index.html"]
    assert index.listed_digests(pages["spec-kitty-cli/index.html"], "https://example.invalid/") == {}
    assert "spec-kitty-events/" in pages["index.html"]


_STATUS_CLIENT = "openkitty_events_mission_status_client-13.0.0rc1-py3-none-any.whl"
_WRITE_CLIENT = "openkitty_events_mission_write_client-13.0.0rc1-py3-none-any.whl"
_LAUNCH_CLIENT = "openkitty_events_service_launch_client-13.0.0rc1-py3-none-any.whl"
_EVENTS13_DOWNLOAD = "https://github.com/open-kitty/spec-kitty-events/releases/download/v13.0.0-rc.1/"
_S, _W, _L = "1" * 64, "2" * 64, "3" * 64


def _events13_release() -> dict[str, object]:
    """An Events 13 release as published: services, jars, contract archives, three client wheels, a ``.sha256`` per asset and ``SHA256SUMS``."""
    files = [_STATUS_CLIENT, _WRITE_CLIENT, _LAUNCH_CLIENT, "command-cli-13.0.0-rc.1.jar", "contract-bundles-13.0.0-rc.1.tar.gz"]
    names = [*files, *(f"{name}.sha256" for name in files), "SHA256SUMS"]
    return {"tag_name": "v13.0.0-rc.1", "draft": False, "assets": [{"name": n, "browser_download_url": _EVENTS13_DOWNLOAD + n} for n in names]}


_EVENTS13_SUMS = {
    _EVENTS13_DOWNLOAD + "SHA256SUMS": f"{_S}  {_STATUS_CLIENT}\n{_W}  {_WRITE_CLIENT}\n{_L}  {_LAUNCH_CLIENT}\n{_A}  command-cli-13.0.0-rc.1.jar\n",
    **{_EVENTS13_DOWNLOAD + f"{name}.sha256": f"{digest}  {name}\n" for name, digest in ((_STATUS_CLIENT, _S), (_WRITE_CLIENT, _W), (_LAUNCH_CLIENT, _L))},
}
_EVENTS_PROJECTS = ("spec-kitty-events", "openkitty-events-mission-status-client", "openkitty-events-mission-write-client")


def test_the_events_13_release_serves_the_two_ledger_clients_and_not_the_launch_client(index: ModuleType) -> None:
    """Core depends on the two generated ledger clients; its launch client is its own, so the third wheel is never served."""
    assert index.EXTERNAL_SOURCES["open-kitty/spec-kitty-events"] == _EVENTS_PROJECTS
    collected = index.collect_files([_events_release(), _events13_release()], {**_EVENTS_SUMS, **_EVENTS13_SUMS}.__getitem__, _EVENTS_PROJECTS)
    pages = index.render(collected.files)

    base = "https://open-kitty.github.io/spec-kitty/simple/"
    status = index.listed_digests(pages["openkitty-events-mission-status-client/index.html"], base + "openkitty-events-mission-status-client/")
    write = index.listed_digests(pages["openkitty-events-mission-write-client/index.html"], base + "openkitty-events-mission-write-client/")
    assert status == {_STATUS_CLIENT: _S}
    assert write == {_WRITE_CLIENT: _W}
    assert _EVENTS13_DOWNLOAD + _WRITE_CLIENT in pages["openkitty-events-mission-write-client/index.html"]
    assert "openkitty-events-service-launch-client/index.html" not in pages
    # The 12.x package stays served for the Core releases that resolve it.
    assert index.listed_digests(pages["spec-kitty-events/index.html"], base + "spec-kitty-events/") == {_EVENTS: _D, _EVENTS_SDIST: _E}


def test_a_ledger_client_whose_github_digest_disagrees_is_never_listed(index: ModuleType) -> None:
    release = _events13_release()
    next(a for a in release["assets"] if a["name"] == _WRITE_CLIENT)["digest"] = "sha256:" + _A  # type: ignore[index]

    collected = index.collect_files([release], _EVENTS13_SUMS.__getitem__, _EVENTS_PROJECTS)

    assert {f.filename for f in collected.files} == {_STATUS_CLIENT}
    assert len(collected.rejected) == 1 and _WRITE_CLIENT in collected.rejected[0]


_CHARTER = "openkitty_charter_client-0.2.0rc5-py3-none-any.whl"
_CHARTER_JAR = "charter-client-0.2.0-rc.5.jar"
_CHARTER_DOWNLOAD = "https://github.com/open-kitty/spec-kitty-charter/releases/download/contract-charter-v0.2.0-rc.5/"
_F = "f" * 64


def _charter_release(*extra: str) -> dict[str, object]:
    """A contract release as Charter publishes it: a ``<file>.sha256`` beside each file, jars included."""
    names = [_CHARTER, f"{_CHARTER}.sha256", _CHARTER_JAR, f"{_CHARTER_JAR}.sha256", "charter-openapi.yaml", "charter-openapi.yaml.sha256", *extra]
    return {
        "tag_name": "contract-charter-v0.2.0-rc.5",
        "draft": False,
        "assets": [{"name": n, "browser_download_url": _CHARTER_DOWNLOAD + n} for n in names],
    }


# Only the client's checksum is served: reading any other .sha256 of the release is an error.
_CHARTER_SUMS = {_CHARTER_DOWNLOAD + f"{_CHARTER}.sha256": f"{_F}  {_CHARTER}\n"}


def test_the_charter_client_is_listed_from_its_per_file_checksum(index: ModuleType) -> None:
    """Charter records a checksum beside each file; only the client's is read, and only the client is listed."""
    collected = index.collect_files([_charter_release(_CLI, f"{_CLI}.sha256")], _CHARTER_SUMS.__getitem__, ("openkitty-charter-client",))
    pages = index.render(collected.files)

    page = pages["openkitty-charter-client/index.html"]
    assert index.listed_digests(page, "https://open-kitty.github.io/spec-kitty/simple/openkitty-charter-client/") == {_CHARTER: _F}
    assert _CHARTER_DOWNLOAD + _CHARTER in page
    assert index.listed_digests(pages["spec-kitty-cli/index.html"], "https://example.invalid/") == {}
    assert "openkitty-charter-client/" in pages["index.html"]


def test_a_charter_client_whose_digest_disagrees_is_never_listed(index: ModuleType) -> None:
    release = _charter_release()
    next(a for a in release["assets"] if a["name"] == _CHARTER)["digest"] = "sha256:" + _A  # type: ignore[index]

    collected = index.collect_files([release], _CHARTER_SUMS.__getitem__, ("openkitty-charter-client",))

    assert collected.files == []
    assert len(collected.rejected) == 1 and _CHARTER in collected.rejected[0]


def test_build_lists_core_and_events_releases_and_refuses_an_index_without_events(index: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The deployed index must serve the CLI's Events dependency, or the CLI would not install."""
    sums = {**_SUMS, **_EVENTS_SUMS, **_EVENTS13_SUMS, **_CHARTER_SUMS}
    monkeypatch.setattr(index, "_load_sums", sums.__getitem__)
    core = [_release(_asset(_CLI, _A), _asset(_SDIST), _asset(_SERVICES, _C))]
    by_repository = {
        "open-kitty/spec-kitty": core,
        "open-kitty/spec-kitty-events": [_events_release(), _events13_release()],
        "open-kitty/spec-kitty-charter": [_charter_release()],
    }
    monkeypatch.setattr(index, "fetch_releases", lambda repository, _token: by_repository[repository])
    out = tmp_path / "simple"
    assert index.main(["build", "--repository", "open-kitty/spec-kitty", "--out", str(out)]) == 0
    assert _EVENTS in (out / "spec-kitty-events" / "index.html").read_text(encoding="utf-8")
    assert _CLI in (out / "spec-kitty-cli" / "index.html").read_text(encoding="utf-8")
    assert _CHARTER in (out / "openkitty-charter-client" / "index.html").read_text(encoding="utf-8")

    by_repository["open-kitty/spec-kitty-events"] = []
    refused = tmp_path / "refused"
    assert index.main(["build", "--repository", "open-kitty/spec-kitty", "--out", str(refused)]) == 1
    assert not refused.exists()


def test_build_refuses_an_index_without_the_charter_client(index: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The CLI's charter extra would otherwise not install from the index."""
    monkeypatch.setattr(index, "_load_sums", {**_SUMS, **_EVENTS_SUMS, **_EVENTS13_SUMS}.__getitem__)
    by_repository = {
        "open-kitty/spec-kitty": [_release(_asset(_CLI, _A), _asset(_SDIST), _asset(_SERVICES, _C))],
        "open-kitty/spec-kitty-events": [_events_release(), _events13_release()],
        "open-kitty/spec-kitty-charter": [],
    }
    monkeypatch.setattr(index, "fetch_releases", lambda repository, _token: by_repository[repository])
    out = tmp_path / "refused"

    assert index.main(["build", "--repository", "open-kitty/spec-kitty", "--out", str(out)]) == 1
    assert not out.exists()


def _releases_by_repository() -> dict[str, list[dict[str, object]]]:
    return {
        "open-kitty/spec-kitty": [_release(_asset(_CLI, _A), _asset(_SDIST), _asset(_SERVICES, _C))],
        "open-kitty/spec-kitty-events": [_events_release(), _events13_release()],
        "open-kitty/spec-kitty-charter": [],
    }


@pytest.fixture
def deployed(index: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, dict[str, list[dict[str, object]]]]]:
    """A live index deployed before Charter's client release, and the releases the API answers with."""
    monkeypatch.setattr(index, "_load_sums", {**_SUMS, **_EVENTS_SUMS, **_EVENTS13_SUMS, **_CHARTER_SUMS}.__getitem__)
    by_repository = _releases_by_repository()
    monkeypatch.setattr(index, "fetch_releases", lambda repository, _token: by_repository[repository])
    by_repository["open-kitty/spec-kitty-charter"] = [_charter_release()]
    assert index.main(["build", "--repository", "open-kitty/spec-kitty", "--out", str(tmp_path / "site" / "simple")]) == 0
    server, base = _serve(tmp_path / "site")
    try:
        yield f"{base}/simple/", by_repository
    finally:
        server.shutdown()


def _stale(index: ModuleType, url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[int, str]:
    output = tmp_path / "github-output"
    output.write_text("", encoding="utf-8")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    code = int(index.main(["stale", "--repository", "open-kitty/spec-kitty", "--index-url", url]))
    return code, output.read_text(encoding="utf-8")


def test_stale_says_current_when_the_live_index_lists_exactly_the_released_files(
    index: ModuleType, deployed: tuple[str, dict[str, list[dict[str, object]]]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url, _ = deployed
    assert _stale(index, url, tmp_path, monkeypatch) == (0, "stale=false\n")


def test_stale_flags_a_release_another_repository_published_after_the_deploy(
    index: ModuleType, deployed: tuple[str, dict[str, list[dict[str, object]]]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Charter or Events release does not redeploy this site: the refresh must see it."""
    url, by_repository = deployed
    newer = "openkitty_charter_client-0.2.0rc6-py3-none-any.whl"
    release = _charter_release(newer, f"{newer}.sha256")
    by_repository["open-kitty/spec-kitty-charter"] = [release]
    sums = {**_SUMS, **_EVENTS_SUMS, **_EVENTS13_SUMS, **_CHARTER_SUMS, _CHARTER_DOWNLOAD + f"{newer}.sha256": f"{_A}  {newer}\n"}
    monkeypatch.setattr(index, "_load_sums", sums.__getitem__)

    assert index.stale_projects(url, index.collect_files([release], index._load_sums, ("openkitty-charter-client",)).files) != {}
    assert _stale(index, url, tmp_path, monkeypatch) == (0, "stale=true\n")


def test_stale_flags_a_file_no_longer_released_and_an_unreadable_page(index: ModuleType, deployed: tuple[str, dict[str, list[dict[str, object]]]]) -> None:
    url, _ = deployed
    listed = index.collect_files([_charter_release()], _CHARTER_SUMS.__getitem__, ("openkitty-charter-client",)).files
    stale = index.stale_projects(url, listed)
    # Without the CLI and Events files, their pages list files the releases no longer give.
    assert any("no longer released" in reason for reason in stale["spec-kitty-cli"])
    assert "openkitty-charter-client" not in stale

    def unreadable(_url: str) -> bytes:
        raise OSError("connection refused")

    assert set(index.stale_projects(url, listed, unreadable)) == set(index.PROJECTS)


def test_stale_refuses_like_build_when_the_releases_give_no_cli(index: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed API answer must not look like a stale index and trigger a deploy that then refuses."""
    monkeypatch.setattr(index, "fetch_releases", lambda _repository, _token: [])
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    assert index.main(["stale", "--repository", "open-kitty/spec-kitty", "--index-url", "http://127.0.0.1:9/simple/"]) == 1
    assert not (tmp_path / "out").exists()
