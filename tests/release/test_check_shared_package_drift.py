from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = [pytest.mark.integration]

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release" / "check_shared_package_drift.py"

#: Events' two generated ledger clients: the shared packages the CLI consumes.
STATUS_CLIENT = "openkitty-events-mission-status-client"
WRITE_CLIENT = "openkitty-events-mission-write-client"
CLIENTS = (STATUS_CLIENT, WRITE_CLIENT)
CLIENT_RANGE = ">=13.0.0rc1,<14"
CLIENT_VERSION = "13.0.0rc1"
EVENTS_TAG = "v13.0.0-rc.1"
RELEASE_INDEX = "https://open-kitty.github.io/spec-kitty/simple/"
RELEASE_SHA = "a" * 64


def write_pins(root: Path, *, write_tag: str = EVENTS_TAG, read_tag: str = EVENTS_TAG) -> None:
    """The two Events service pins (only their tag line matters to the lockstep check)."""
    pins = root / "pins"
    pins.mkdir(parents=True, exist_ok=True)
    for service, tag in (("write-service", write_tag), ("read-service", read_tag)):
        (pins / f"{service}.source.yaml").write_text(f"service: {service}\ntag: {tag}\n", encoding="utf-8")


def write_pyproject(root: Path, *, dependencies: list[str], overrides: list[str] | None = None) -> None:
    text = f'[project]\nname = "example"\nversion = "1.0.0"\ndependencies = {json.dumps(dependencies)}\n'
    if overrides is not None:
        text += f"\n[tool.uv]\noverride-dependencies = {json.dumps(overrides)}\n"
    (root / "pyproject.toml").write_text(text, encoding="utf-8")


def write_lockfile(root: Path, *, versions: Mapping[str, str], registry: str = RELEASE_INDEX, wheel_hash: str = RELEASE_SHA) -> None:
    """*registry* and *wheel_hash* apply to the status client only; the write client is always locked correctly."""
    packages = "\n".join(
        f'[[package]]\nname = "{name}"\nversion = "{version}"\n'
        f'source = {{ registry = "{registry if name == STATUS_CLIENT else RELEASE_INDEX}" }}\n'
        f'wheels = [\n    {{ url = "https://example.invalid/{name}.whl", hash = "sha256:{wheel_hash if name == STATUS_CLIENT else RELEASE_SHA}" }},\n]\n'
        for name, version in versions.items()
    )
    (root / "uv.lock").write_text(f'version = 1\nrevision = 3\nrequires-python = ">=3.11"\n\n{packages}', encoding="utf-8")


def write_manifest(root: Path, *, status_client: Mapping[str, str | None] | None = None) -> None:
    """The release authority; *status_client* overrides (or, with ``None``, removes) keys of that client's entry."""
    entries = []
    for client in CLIENTS:
        entry: dict[str, str | None] = {
            "package": client,
            "cli_range": CLIENT_RANGE,
            "locked_version": CLIENT_VERSION,
            "release_index": RELEASE_INDEX,
            "artifact_sha256": RELEASE_SHA,
        }
        if client == STATUS_CLIENT:
            entry.update(status_client or {})
        entries.append({key: value for key, value in entry.items() if value is not None})
    path = root / ".kittify" / "release" / "shared-package-compatibility.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    retired = [{"package": name, "status": "retired-for-cli-release"} for name in ("spec-kitty-runtime", "spec-kitty-events")]
    path.write_text(json.dumps({"release_train": "4.0.0", "authority": "test", "packages": entries, "retired_packages": retired}), encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project whose pyproject, lock, manifest and service pins all agree."""
    write_pyproject(tmp_path, dependencies=[f"{client}{CLIENT_RANGE}" for client in CLIENTS])
    write_lockfile(tmp_path, versions=dict.fromkeys(CLIENTS, CLIENT_VERSION))
    write_manifest(tmp_path)
    write_pins(tmp_path)
    return tmp_path


def run_check(project: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT)], cwd=project, text=True, capture_output=True)


def assert_refused(project: Path, diagnostic: str) -> None:
    result = run_check(project)
    assert result.returncode != 0
    assert diagnostic in result.stdout + result.stderr


def load_script_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_shared_package_drift", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_aligned_sources_pass(project: Path) -> None:
    result = run_check(project)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Shared package drift check passed." in result.stdout
    assert f"{WRITE_CLIENT}{CLIENT_RANGE} (uv.lock {CLIENT_VERSION})" in result.stdout


@pytest.mark.parametrize("override", ["spec-kitty-events==3.2.0", f"{WRITE_CLIENT}==13.0.0rc1", "openkitty_events_mission_write_client==13.0.0rc1"])
def test_a_remaining_override_is_refused(project: Path, override: str) -> None:
    write_pyproject(project, dependencies=[f"{client}{CLIENT_RANGE}" for client in CLIENTS], overrides=[override])
    assert_refused(project, "Emergency override still present")


@pytest.mark.parametrize("retired", ["spec-kitty-runtime==0.4.5", "spec-kitty-events>=12.0.0,<13"])
def test_a_retired_package_dependency_is_refused(project: Path, retired: str) -> None:
    write_pyproject(project, dependencies=[*(f"{client}{CLIENT_RANGE}" for client in CLIENTS), retired])
    assert_refused(project, "Retired package must not be a CLI dependency")


@pytest.mark.parametrize(
    ("dependency", "diagnostic"),
    [
        (f"{STATUS_CLIENT}>=13.0.0rc1", "dependency must use a bounded compatible range"),
        (f"{STATUS_CLIENT} @ git+https://github.com/open-kitty/spec-kitty-events@{'0' * 40}", "direct references are forbidden"),
        (f"{STATUS_CLIENT}>=12.0.0,<14", "does not match release authority"),
    ],
    ids=["unbounded", "direct-reference", "other-range-than-the-manifest"],
)
def test_a_client_declared_otherwise_than_the_release_authority_says_is_refused(project: Path, dependency: str, diagnostic: str) -> None:
    write_pyproject(project, dependencies=[dependency, f"{WRITE_CLIENT}{CLIENT_RANGE}"])
    assert_refused(project, diagnostic)


def test_an_undeclared_client_is_refused(project: Path) -> None:
    write_pyproject(project, dependencies=[f"{WRITE_CLIENT}{CLIENT_RANGE}"])
    assert_refused(project, STATUS_CLIENT)


def test_a_lock_at_another_version_than_the_manifest_is_refused(project: Path) -> None:
    write_manifest(project, status_client={"locked_version": "13.0.0"})
    assert_refused(project, f"{STATUS_CLIENT} uv.lock version {CLIENT_VERSION} does not match release authority 13.0.0")


@pytest.mark.parametrize(
    ("registry", "wheel_hash", "diagnostic"),
    [
        ("https://pypi.org/simple", RELEASE_SHA, "is not the release index"),
        (RELEASE_INDEX, "c" * 64, "do not match the release authority"),
    ],
    ids=["locked-from-pypi", "other-bytes"],
)
def test_a_client_locked_elsewhere_or_with_other_bytes_is_refused(project: Path, registry: str, wheel_hash: str, diagnostic: str) -> None:
    write_lockfile(project, versions=dict.fromkeys(CLIENTS, CLIENT_VERSION), registry=registry, wheel_hash=wheel_hash)
    assert_refused(project, diagnostic)


def test_a_manifest_entry_without_its_release_index_and_hash_is_refused(project: Path) -> None:
    """Landing review of #8671: an entry naming neither would let its lock's source and bytes go unchecked."""
    write_manifest(project, status_client={"release_index": None, "artifact_sha256": None})
    assert_refused(project, f"{STATUS_CLIENT}: manifest entry names no release_index and artifact_sha256")


# -- the ledger clients move in lockstep with the Events service pins -------------------------------


def test_a_client_locked_at_another_release_than_the_service_pins_is_refused(project: Path) -> None:
    write_pins(project, write_tag="v13.0.0-rc.2", read_tag="v13.0.0-rc.2")
    assert_refused(project, "is not the Events release the service pins name (13.0.0rc2)")


def test_service_pins_of_two_releases_are_refused(project: Path) -> None:
    write_pins(project, read_tag="v13.0.0-rc.2")
    assert_refused(project, "the Events service pins name different releases")


def test_a_missing_service_pin_is_refused(project: Path) -> None:
    (project / "pins" / "read-service.source.yaml").unlink()
    assert_refused(project, "pins/read-service.source.yaml names no readable Events release tag")


# -- the installed environment matches the lock -----------------------------------------------------

_REMEDIATION = "Remediation: Run `uv sync --extra test --extra lint` before collecting release evidence."


@pytest.mark.parametrize(
    ("installed_version", "expected_issues"),
    [
        ("4.1.0", []),
        ("4.0.0", [f"{STATUS_CLIENT} installed version 4.0.0 does not match uv.lock version 4.1.0. {_REMEDIATION}"]),
        (None, [f"{STATUS_CLIENT} is not installed in the active environment; uv.lock version is 4.1.0. {_REMEDIATION}"]),
    ],
    ids=["match", "mismatch", "not-installed"],
)
def test_the_installed_version_is_compared_with_the_lock(installed_version: str | None, expected_issues: list[str]) -> None:
    module = load_script_module()

    def read_version(package: str) -> str:
        if installed_version is None:
            raise module.importlib.metadata.PackageNotFoundError(package)
        return installed_version

    installed, issues = module.collect_installed_version_issues({STATUS_CLIENT: "4.1.0"}, packages=(STATUS_CLIENT,), version_reader=read_version)

    assert installed == ({} if installed_version is None else {STATUS_CLIENT: installed_version})
    assert issues == expected_issues
