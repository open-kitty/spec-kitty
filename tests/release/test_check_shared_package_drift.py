from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent
from types import ModuleType

import pytest

pytestmark = [pytest.mark.integration]

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release" / "check_shared_package_drift.py"

#: Events' two generated ledger clients, which every fixture declares, locks and records beside spec-kitty-events.
CLIENTS = ("openkitty-events-mission-status-client", "openkitty-events-mission-write-client")
CLIENT_RANGE = ">=13.0.0rc1,<14"
CLIENT_VERSION = "13.0.0rc1"
EVENTS_TAG = "v13.0.0-rc.1"
#: Every shared package is served by core's release index with its release hash; the default fixtures say so.
FIXTURE_INDEX = "https://open-kitty.github.io/spec-kitty/simple/"
FIXTURE_SHA = "a" * 64


def write_pins(root: Path, *, write_tag: str = EVENTS_TAG, read_tag: str = EVENTS_TAG) -> None:
    """The two Events service pins (only their tag line matters to the lockstep check)."""
    pins = root / "pins"
    pins.mkdir(parents=True, exist_ok=True)
    for service, tag in (("write-service", write_tag), ("read-service", read_tag)):
        (pins / f"{service}.source.yaml").write_text(f"service: {service}\ntag: {tag}\n", encoding="utf-8")


def write_pyproject(path: Path, *, dependencies: list[str], overrides: list[str] | None = None, clients: bool = True) -> None:
    if clients:
        dependencies = [*dependencies, *(f"{client}{CLIENT_RANGE}" for client in CLIENTS)]
    override_block = ""
    if overrides is not None:
        lines = "\n".join(f'    "{entry}",' for entry in overrides)
        override_block = f"\n[tool.uv]\noverride-dependencies = [\n{lines}\n]\n"

    path.write_text(
        dedent(
            f"""
            [project]
            name = "example"
            version = "1.0.0"
            dependencies = [
            {chr(10).join(f'    "{dep}",' for dep in dependencies)}
            ]
            {override_block}
            """
        ).strip()
        + "\n",
        encoding="utf-8",
    )


def write_lockfile(path: Path, *, versions: dict[str, str], client_version: str = CLIENT_VERSION) -> None:
    versions = {**versions, **dict.fromkeys(CLIENTS, client_version)}
    path.write_text(
        "\n".join(
            [
                "version = 1",
                "revision = 3",
                'requires-python = ">=3.11"',
                "",
                *[
                    f'[[package]]\nname = "{name}"\nversion = "{version}"\nsource = {{ registry = "{FIXTURE_INDEX}" }}\n'
                    f'wheels = [\n    {{ url = "https://example.invalid/{name}.whl", hash = "sha256:{FIXTURE_SHA}" }},\n]\n'
                    for name, version in versions.items()
                ],
            ]
        ),
        encoding="utf-8",
    )


def write_manifest(
    path: Path,
    *,
    events_range: str = ">=4.0.0,<5.0.0",
    events_version: str = "4.0.0",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "release_train": "3.2.0",
                "authority": "test",
                "packages": [
                    {
                        "package": "spec-kitty-events",
                        "cli_range": events_range,
                        "locked_version": events_version,
                        "release_index": FIXTURE_INDEX,
                        "artifact_sha256": FIXTURE_SHA,
                    },
                    *(
                        {
                            "package": client,
                            "cli_range": CLIENT_RANGE,
                            "locked_version": CLIENT_VERSION,
                            "release_index": FIXTURE_INDEX,
                            "artifact_sha256": FIXTURE_SHA,
                        }
                        for client in CLIENTS
                    ),
                ],
                "retired_packages": [
                    {
                        "package": "spec-kitty-runtime",
                        "status": "retired-for-cli-release",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def run_check(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    manifest = tmp_path / ".kittify" / "release" / "shared-package-compatibility.json"
    if not manifest.exists():
        write_manifest(manifest)
    if not (tmp_path / "pins").exists():
        write_pins(tmp_path)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )


def load_script_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_shared_package_drift", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shared_package_drift_passes_with_aligned_sources(tmp_path: Path) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    runtime = tmp_path / "runtime.toml"

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events>=4.0.0,<5.0.0",
        ],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "4.0.0",
        },
    )
    write_pyproject(runtime, dependencies=["spec-kitty-events==3.3.0"])

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
        "--runtime-pyproject",
        str(runtime),
    )

    assert result.returncode == 0, result.stderr
    assert "Shared package drift check passed." in result.stdout


@pytest.mark.parametrize(
    "override", ["spec-kitty-events==3.2.0", "openkitty-events-mission-write-client==13.0.0rc1", "openkitty_events_mission_write_client==13.0.0rc1"]
)
def test_shared_package_drift_fails_when_override_remains(tmp_path: Path, override: str) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    runtime = tmp_path / "runtime.toml"

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events>=4.0.0,<5.0.0",
        ],
        overrides=[override],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "4.0.0",
        },
    )
    write_pyproject(runtime, dependencies=["spec-kitty-events==3.2.0"])

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
        "--runtime-pyproject",
        str(runtime),
    )

    assert result.returncode == 1
    assert "Emergency override still present" in result.stdout


def test_shared_package_drift_fails_when_runtime_dependency_remains(tmp_path: Path) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events>=4.0.0,<5.0.0",
            "spec-kitty-runtime==0.4.5",
        ],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "4.0.0",
        },
    )

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
    )

    assert result.returncode == 1
    assert "Retired runtime package must not be a CLI dependency" in result.stdout


def test_shared_package_drift_fails_when_cli_constraint_is_unbounded(tmp_path: Path) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events>=4.0.0",
        ],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "4.0.0",
        },
    )

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
    )

    assert result.returncode == 1
    assert "spec-kitty-events: dependency must use a bounded compatible range" in result.stderr


def test_shared_package_drift_fails_when_cli_range_does_not_match_manifest(
    tmp_path: Path,
) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    write_manifest(
        tmp_path / ".kittify" / "release" / "shared-package-compatibility.json",
        events_range=">=5.2.0,<6.0.0",
        events_version="5.2.0",
    )

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events>=4.0.0,<5.0.0",
        ],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "5.2.0",
        },
    )

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
    )

    assert result.returncode == 1
    assert "spec-kitty-events CLI range <5.0.0,>=4.0.0 does not match release authority <6.0.0,>=5.2.0" in result.stdout


def test_shared_package_drift_fails_when_lock_does_not_match_manifest(
    tmp_path: Path,
) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    write_manifest(
        tmp_path / ".kittify" / "release" / "shared-package-compatibility.json",
        events_version="4.0.1",
    )

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events>=4.0.0,<5.0.0",
        ],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "4.0.0",
        },
    )

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
    )

    assert result.returncode == 1
    assert "spec-kitty-events uv.lock version 4.0.0 does not match release authority 4.0.1" in result.stdout


def test_shared_package_drift_fails_on_cli_direct_reference(
    tmp_path: Path,
) -> None:
    """CLI shared dependencies must resolve from public index ranges."""
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    write_manifest(
        tmp_path / ".kittify" / "release" / "shared-package-compatibility.json",
        events_range=">=9,<10",
        events_version="9.1.4",
    )

    write_pyproject(
        cli,
        dependencies=[
            "spec-kitty-events @ git+https://github.com/spec-kitty/spec-kitty-events@9fe707345469aaaf5d232247724a0e6a08925645",
        ],
    )
    write_lockfile(
        lockfile,
        versions={
            "spec-kitty-events": "9.1.4",
        },
    )

    result = run_check(
        tmp_path,
        "--pyproject",
        str(cli),
        "--lockfile",
        str(lockfile),
    )

    assert result.returncode == 1
    assert "spec-kitty-events: direct references are forbidden" in result.stderr


def test_installed_version_guard_passes_when_installed_version_matches_lock() -> None:
    module = load_script_module()

    installed, issues = module.collect_installed_version_issues(
        {"spec-kitty-events": "4.1.0"},
        packages=("spec-kitty-events",),
        version_reader=lambda package: "4.1.0",
    )

    assert installed == {"spec-kitty-events": "4.1.0"}
    assert issues == []


def test_installed_version_guard_reports_mismatch_with_remediation() -> None:
    module = load_script_module()

    installed, issues = module.collect_installed_version_issues(
        {"spec-kitty-events": "4.1.0"},
        packages=("spec-kitty-events",),
        version_reader=lambda package: "4.0.0",
    )

    assert installed == {"spec-kitty-events": "4.0.0"}
    assert issues == [
        "spec-kitty-events installed version 4.0.0 does not match "
        "uv.lock version 4.1.0. "
        "Remediation: Run `uv sync --extra test --extra lint` before collecting release evidence."
    ]


def test_installed_version_guard_reports_missing_package_with_remediation() -> None:
    module = load_script_module()

    def missing_version(package: str) -> str:
        raise module.importlib.metadata.PackageNotFoundError(package)

    installed, issues = module.collect_installed_version_issues(
        {"spec-kitty-events": "4.1.0"},
        packages=("spec-kitty-events",),
        version_reader=missing_version,
    )

    assert installed == {}
    assert issues == [
        "spec-kitty-events is not installed in the active environment; "
        "uv.lock version is 4.1.0. "
        "Remediation: Run `uv sync --extra test --extra lint` before collecting release evidence."
    ]


_RELEASE_INDEX = "https://open-kitty.github.io/spec-kitty/simple/"
_EVENTS_WHEEL = "https://github.com/open-kitty/spec-kitty-events/releases/download/v12.0.0/spec_kitty_events-12.0.0-py3-none-any.whl"
_RELEASE_SHA = "b" * 64


def _release_index_fixture(tmp_path: Path, *, registry: str, wheel_hash: str) -> list[str]:
    """pyproject, lock and manifest for Events served by the release index (charter 1.12.0)."""
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    write_pyproject(cli, dependencies=["spec-kitty-events>=12.0.0,<13"])
    lockfile.write_text(
        'version = 1\nrevision = 3\nrequires-python = ">=3.11"\n\n'
        f'[[package]]\nname = "spec-kitty-events"\nversion = "12.0.0"\nsource = {{ registry = "{registry}" }}\n'
        f'wheels = [\n    {{ url = "{_EVENTS_WHEEL}", hash = "sha256:{wheel_hash}" }},\n]\n'
        + "".join(
            f'\n[[package]]\nname = "{client}"\nversion = "{CLIENT_VERSION}"\nsource = {{ registry = "{FIXTURE_INDEX}" }}\n'
            f'wheels = [\n    {{ url = "https://example.invalid/{client}.whl", hash = "sha256:{FIXTURE_SHA}" }},\n]\n'
            for client in CLIENTS
        ),
        encoding="utf-8",
    )
    manifest = tmp_path / ".kittify" / "release" / "shared-package-compatibility.json"
    write_manifest(manifest, events_range=">=12.0.0,<13", events_version="12.0.0")
    document = json.loads(manifest.read_text(encoding="utf-8"))
    document["packages"][0].update({"release_index": _RELEASE_INDEX, "artifact_sha256": _RELEASE_SHA})
    manifest.write_text(json.dumps(document), encoding="utf-8")
    return ["--pyproject", str(cli), "--lockfile", str(lockfile)]


def test_a_release_index_package_locked_from_the_index_with_the_release_hash_passes(tmp_path: Path) -> None:
    result = run_check(tmp_path, *_release_index_fixture(tmp_path, registry=_RELEASE_INDEX, wheel_hash=_RELEASE_SHA))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Shared package drift check passed." in result.stdout


@pytest.mark.parametrize(
    ("registry", "wheel_hash", "diagnostic"),
    [
        ("https://pypi.org/simple", _RELEASE_SHA, "is not the release index"),
        (_RELEASE_INDEX, "c" * 64, "do not match the release authority"),
    ],
    ids=["locked-from-pypi", "other-bytes"],
)
def test_a_release_index_package_locked_elsewhere_or_with_other_bytes_is_refused(tmp_path: Path, registry: str, wheel_hash: str, diagnostic: str) -> None:
    result = run_check(tmp_path, *_release_index_fixture(tmp_path, registry=registry, wheel_hash=wheel_hash))
    assert result.returncode == 1
    assert diagnostic in result.stdout


# -- Events' ledger clients move in lockstep with the Events service pins ---------------------------


def _aligned(tmp_path: Path, *, client_version: str = CLIENT_VERSION) -> list[str]:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    write_pyproject(cli, dependencies=["spec-kitty-events>=4.0.0,<5.0.0"])
    write_lockfile(lockfile, versions={"spec-kitty-events": "4.0.0"}, client_version=client_version)
    return ["--pyproject", str(cli), "--lockfile", str(lockfile)]


def test_clients_locked_at_the_release_the_service_pins_name_pass(tmp_path: Path) -> None:
    result = run_check(tmp_path, *_aligned(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"openkitty-events-mission-write-client{CLIENT_RANGE} (uv.lock {CLIENT_VERSION})" in result.stdout


def test_a_client_locked_at_another_release_than_the_service_pins_is_refused(tmp_path: Path) -> None:
    write_pins(tmp_path, write_tag="v13.0.0-rc.2", read_tag="v13.0.0-rc.2")
    result = run_check(tmp_path, *_aligned(tmp_path))
    assert result.returncode == 1
    assert "is not the Events release the service pins name (13.0.0rc2)" in result.stdout


def test_service_pins_of_two_releases_are_refused(tmp_path: Path) -> None:
    write_pins(tmp_path, read_tag="v13.0.0-rc.2")
    result = run_check(tmp_path, *_aligned(tmp_path))
    assert result.returncode == 1
    assert "the Events service pins name different releases" in result.stdout


def test_a_missing_service_pin_is_refused(tmp_path: Path) -> None:
    write_pins(tmp_path)
    (tmp_path / "pins" / "read-service.source.yaml").unlink()
    result = run_check(tmp_path, *_aligned(tmp_path))
    assert result.returncode == 1
    assert "pins/read-service.source.yaml names no readable Events release tag" in result.stdout


def test_an_undeclared_client_is_refused(tmp_path: Path) -> None:
    cli = tmp_path / "pyproject.toml"
    lockfile = tmp_path / "uv.lock"
    write_pyproject(cli, dependencies=["spec-kitty-events>=4.0.0,<5.0.0"], clients=False)
    write_lockfile(lockfile, versions={"spec-kitty-events": "4.0.0"})
    result = run_check(tmp_path, "--pyproject", str(cli), "--lockfile", str(lockfile))
    assert result.returncode != 0
    assert "openkitty-events-mission-status-client" in result.stdout + result.stderr


# -- a required client still gets every member check (planted control, from #8671) ------------------

_CLIENTS = ("openkitty-events-mission-status-client", "openkitty-events-mission-write-client")
_CLIENT_SHA = "d" * 64


_EVERYWHERE = frozenset({"pyproject", "lock", "manifest"})


def _clients_fixture(tmp_path: Path, *, client_hash: str = _CLIENT_SHA, named_in: frozenset[str] = _EVERYWHERE) -> list[str]:
    """Events served by the release index, plus both ledger clients in the places *named_in* lists (all: the Events 13 shape)."""
    args = _release_index_fixture(tmp_path, registry=_RELEASE_INDEX, wheel_hash=_RELEASE_SHA)
    cli, lockfile = tmp_path / "pyproject.toml", tmp_path / "uv.lock"
    write_pyproject(
        cli, dependencies=["spec-kitty-events>=12.0.0,<13", *([f"{c}>=13.0.0rc1,<14" for c in _CLIENTS] if "pyproject" in named_in else [])], clients=False
    )
    with lockfile.open("a", encoding="utf-8") as handle:
        for client in _CLIENTS if "lock" in named_in else ():
            handle.write(
                f'\n[[package]]\nname = "{client}"\nversion = "13.0.0rc1"\nsource = {{ registry = "{_RELEASE_INDEX}" }}\n'
                f'wheels = [\n    {{ url = "https://example.invalid/{client}.whl", hash = "sha256:{client_hash}" }},\n]\n'
            )
    manifest = tmp_path / ".kittify" / "release" / "shared-package-compatibility.json"
    document = json.loads(manifest.read_text(encoding="utf-8"))
    others = [entry for entry in document["packages"] if entry["package"] not in _CLIENTS]
    document["packages"] = others + [
        {"package": c, "cli_range": ">=13.0.0rc1,<14", "locked_version": "13.0.0rc1", "release_index": _RELEASE_INDEX, "artifact_sha256": _CLIENT_SHA}
        for c in (_CLIENTS if "manifest" in named_in else ())
    ]
    manifest.write_text(json.dumps(document), encoding="utf-8")
    return args


def test_a_ledger_client_locked_with_other_bytes_is_refused(tmp_path: Path) -> None:
    """Planted control: a present client gets the release-index hash check every member gets."""
    result = run_check(tmp_path, *_clients_fixture(tmp_path, client_hash="e" * 64))
    assert result.returncode == 1
    assert "openkitty-events-mission-status-client uv.lock wheel hashes" in result.stdout


@pytest.mark.parametrize("package", ["spec-kitty-events", *CLIENTS])
def test_a_manifest_entry_without_its_release_index_and_hash_is_refused(tmp_path: Path, package: str) -> None:
    """Landing review of #8671: an entry naming neither would let its lock's source and bytes go unchecked."""
    cli, lockfile = tmp_path / "pyproject.toml", tmp_path / "uv.lock"
    write_pyproject(cli, dependencies=["spec-kitty-events>=4.0.0,<5.0.0"])
    write_lockfile(lockfile, versions={"spec-kitty-events": "4.0.0"})
    manifest = tmp_path / ".kittify" / "release" / "shared-package-compatibility.json"
    write_manifest(manifest)
    document = json.loads(manifest.read_text(encoding="utf-8"))
    for entry in document["packages"]:
        if entry["package"] == package:
            del entry["release_index"], entry["artifact_sha256"]
    manifest.write_text(json.dumps(document), encoding="utf-8")

    result = run_check(tmp_path, "--pyproject", str(cli), "--lockfile", str(lockfile))
    assert result.returncode == 1
    assert f"{package}: manifest entry names no release_index and artifact_sha256" in result.stdout + result.stderr
