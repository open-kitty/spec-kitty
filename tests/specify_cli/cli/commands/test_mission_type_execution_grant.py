"""Execution of pack code is granted in the project, never by where the pack came from (FR-007).

Verified at the public entry points: ``mission-type add [--trust-assets]``, ``init
--mission-type <path> [--trust-assets]``, ``mission-type grant <pack> --revision <rev>``
and ``agent mission create`` (``create_mission_core``) in a project governed through
Charter, whose client is the test double of ``tests/core/test_charter_provider.py``.

* A local supply records a grant only with ``--trust-assets``, scoped to its pack and the
  digest supplied, and the Mission created from it records that grant with its copy.
* A Charter-served definition is granted only by a project grant for its pack at its
  revision. The activation alone grants nothing, and a grant for another revision does
  not cover it.
* The assets a served guard runs are fetched into the Mission's copy; one Charter cannot
  serve is left out, and the definition is still recorded.
"""

from __future__ import annotations

import json
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
import yaml
from openkitty_charter_client.models.asset import Asset
from typer.testing import CliRunner

from mission_runtime import MissionTopology
from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, PROVENANCE_FILE, SUPPLIED_DEFINITIONS_DIR, frozen_definition
from specify_cli import _get_app
from specify_cli.core import charter_provider as cp
from specify_cli.core.execution_grants import BY_PROJECT_GRANT, BY_SUPPLY_FLAG, GRANTS_FILE, recorded_grant
from specify_cli.core.governance_provider import POINTER_PATH, GovernanceRefusal, served_definition
from specify_cli.core.mission_creation import create_mission_core
from tests._support.mission_layout import mission_dir_of
from tests.core.test_charter_provider import _ApiException, _client_module, _served_entry, _served_foundation, _served_guard, _Service
from tests.integration.test_explicit_supply_journey import _Project, _supplied_copy
from tests.next.test_asset_carriage import _GUARD, ASSET_ID, ENTRY, PACK_NAME, SIDECAR, build_pack

_CREATE = {
    "mission": "checks",
    "topology": MissionTopology.SINGLE_BRANCH,
    "friendly_name": "Demo",
    "purpose_tldr": "Deliver the demo cleanly for the team.",
    "purpose_context": "This mission delivers the demo so product and engineering share one clear outcome.",
}
_PAYLOAD = b'print(\'{"verdict": "pass"}\')\n'


#: CLI children here reach the Events services: the recording stub answers them.
pytestmark = [pytest.mark.usefixtures("stubbed_events")]


def _cli(*args: str) -> Any:
    return CliRunner().invoke(_get_app(), list(args), catch_exceptions=False)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


# -- local supply: --trust-assets ---------------------------------------------


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    (root / ".kittify").mkdir(parents=True)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(root))
    monkeypatch.chdir(root)
    return root


def _supply_record(project: Path) -> dict[str, Any]:
    path = project / SUPPLIED_DEFINITIONS_DIR / "software-dev" / PROVENANCE_FILE
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


@pytest.mark.fast
def test_mission_type_add_with_trust_assets_records_a_grant_for_the_pack_and_revision(project: Path, tmp_path: Path) -> None:
    result = _cli("mission-type", "add", str(build_pack(tmp_path)), "--mission-type", "software-dev", "--trust-assets", "--json")

    assert result.exit_code == 0, result.output
    supplied = json.loads(result.output[result.output.index("{") :])["supplied"][0]
    grant = _supply_record(project)["execution_grant"]
    assert grant["granted"] is True and grant["by"] == BY_SUPPLY_FLAG
    assert grant["scope"] == {"pack": PACK_NAME, "revision": f"sha256:{supplied['digest']}"}
    assert supplied["execution_granted"] is True


@pytest.mark.fast
def test_mission_type_add_without_trust_assets_records_no_grant(project: Path, tmp_path: Path) -> None:
    result = _cli("mission-type", "add", str(build_pack(tmp_path)), "--mission-type", "software-dev", "--json")

    assert result.exit_code == 0, result.output
    assert "execution_grant" not in _supply_record(project)
    assert (project / SUPPLIED_DEFINITIONS_DIR / "software-dev" / "assets" / ENTRY).is_file()  # carried, not granted


@pytest.mark.fast
def test_mission_type_add_refuses_a_pack_missing_a_named_asset(project: Path, tmp_path: Path) -> None:
    result = _cli("mission-type", "add", str(build_pack(tmp_path, with_asset=False)), "--mission-type", "software-dev", "--trust-assets", "--json")

    assert result.exit_code == 1
    error = json.loads(result.output[result.output.index("{") :])["error"]
    assert error["code"] == "GUARD_ASSET_MISSING" and ASSET_ID in error["message"]
    assert not (project / SUPPLIED_DEFINITIONS_DIR / "software-dev").exists()


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.non_sandbox
@pytest.mark.parametrize("trust", [True, False])
def test_init_records_a_grant_only_with_trust_assets(tmp_path: Path, trust: bool) -> None:
    project = _Project(tmp_path)
    source = _supplied_copy(tmp_path)

    project.ok("init", "--non-interactive", "--ai", "claude", "--mission-type", str(source), *(["--trust-assets"] if trust else []))
    record = _supply_record(project.root)

    if trust:
        assert record["execution_grant"]["scope"] == {"pack": "software-dev", "revision": f"sha256:{record['sha256']}"}
    else:
        assert "execution_grant" not in record


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.non_sandbox
def test_a_mission_created_from_a_trusted_supply_records_the_grant_with_its_copy(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    project.ok("init", "--non-interactive", "--ai", "claude", "--mission-type", str(_supplied_copy(tmp_path)), "--trust-assets")
    assert not project.git("status", "--porcelain"), "init commits the supply record with the definition"

    out = project.ok("agent", "mission", "create", "demo", "--mission-type", "software-dev", "--json")
    created = json.JSONDecoder().raw_decode(out[out.index("{") :])[0]

    recorded = frozen_definition(mission_dir_of(project.root, str(created["mission_slug"])))
    assert recorded is not None
    grant = recorded_grant(recorded)
    assert grant is not None and (grant.pack, grant.by) == ("software-dev", BY_SUPPLY_FLAG)


# -- Charter-served packs: a project grant ------------------------------------


class _AssetsApi:
    """The pack asset reads: one executable asset, unless ``fault`` names how a read fails or what it serves instead."""

    fault: str | None = None

    def __init__(self, client: object) -> None:
        pass

    @staticmethod
    def _answer(data: Any) -> Any:
        return types.SimpleNamespace(headers={"Charter-Source-Fingerprint": "sha256:source"}, data=data, raw_data=b'{"asset": {}}')

    def get_pack_asset_with_http_info(self, pack: str, asset_id: str, _request_timeout: object) -> Any:
        if self.fault == "asset_no_answer":
            raise _ApiException(status=503, body="down")
        executable = {"runtime": "python", "minVersion": "3.11", "entry": ENTRY, "args": []}
        served = {"id": asset_id, "mime": "text/x-python", "path": ENTRY}
        asset = Asset.from_dict(served if self.fault == "no_executable" else {**served, "executable": executable})
        return self._answer(types.SimpleNamespace(asset=asset))

    def get_pack_asset_payload_with_http_info(self, pack: str, asset_id: str, _request_timeout: object) -> Any:
        if self.fault == "payload_refused":
            raise _ApiException(status=404, body=json.dumps({"code": "artifact_not_found", "detail": "no payload"}))
        return self._answer(_PAYLOAD)


def _install_served(monkeypatch: pytest.MonkeyPatch, *, fault: str | None = None) -> None:
    """Charter serves the foundation lifecycle with one asset guard on ``in_progress -> for_review``."""
    served = _served_foundation()
    for transition in served["lifecycle"].transitions:
        if (transition.var_from, transition.to) == ("in_progress", "for_review"):
            transition.guards.append(_served_entry("evidence-cited"))
    served["guards"].append(_served_guard(dict(_GUARD)))
    module = _client_module(_Service(**served))
    module.AssetsApi = type("AssetsApi", (_AssetsApi,), {"fault": fault})  # type: ignore[attr-defined]  # the stub is a bare ModuleType, whose attributes mypy does not know
    monkeypatch.setitem(sys.modules, "openkitty_charter_client", module)


@pytest.fixture
def governed_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    (repo / ".kittify" / "charter").mkdir(parents=True)
    (repo / "kitty-specs").mkdir()
    (repo / POINTER_PATH).write_text(json.dumps({"activation_id": "proj", "revision": "r1"}), encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "qa@example.invalid")
    _git(repo, "config", "user.name", "QA")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "govern through Charter")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(repo))
    monkeypatch.setenv(cp.URL_ENV, "http://127.0.0.1:18080")
    return repo


def _served_revision(repo: Path) -> str:
    served = served_definition(repo, "checks", operation="test")
    assert served is not None
    return f"sha256:{served.definition.digest}"


def _grant(pack: str, revision: str) -> None:
    result = _cli("mission-type", "grant", pack, "--revision", revision, "--reason", "reviewed the guard", "--json")
    assert result.exit_code == 0, result.output
    _git(Path.cwd(), "add", "-A")
    _git(Path.cwd(), "commit", "-qm", "grant")


@pytest.mark.integration
@pytest.mark.git_repo
def test_the_activation_alone_grants_nothing(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_served(monkeypatch)

    created = create_mission_core(governed_repo, "demo", **_CREATE)

    recorded = frozen_definition(created.feature_dir)
    assert recorded is not None and recorded_grant(recorded) is None
    assert recorded.provenance["source"] == "charter"  # served by Charter, still not granted
    copy = created.feature_dir / FROZEN_DEFINITION_DIRNAME / "assets"
    assert (copy / ENTRY).read_bytes() == _PAYLOAD and (copy / SIDECAR).is_file()  # fetched under the digest, not granted


@pytest.mark.integration
@pytest.mark.git_repo
def test_a_project_grant_for_the_served_revision_is_recorded_with_the_copy(governed_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_served(monkeypatch)
    revision = _served_revision(governed_repo)
    _grant("foundation", revision)

    created = create_mission_core(governed_repo, "demo", **_CREATE)

    recorded = frozen_definition(created.feature_dir)
    assert recorded is not None
    grant = recorded_grant(recorded)
    assert grant is not None
    assert (grant.pack, grant.revision, grant.by, grant.reason) == ("foundation", revision, BY_PROJECT_GRANT, "reviewed the guard")
    assert (governed_repo / GRANTS_FILE).is_file()


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize(("pack", "other_revision"), [("foundation", True), ("another-pack", False)])
def test_a_grant_for_another_revision_or_pack_does_not_cover_the_served_definition(
    governed_repo: Path, monkeypatch: pytest.MonkeyPatch, pack: str, other_revision: bool
) -> None:
    _install_served(monkeypatch)
    revision = "sha256:" + "a" * 64 if other_revision else _served_revision(governed_repo)
    _grant(pack, revision)

    created = create_mission_core(governed_repo, "demo", **_CREATE)

    recorded = frozen_definition(created.feature_dir)
    assert recorded is not None and recorded_grant(recorded) is None


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("no_executable", cp.GUARD_ASSET_UNAVAILABLE),
        ("payload_refused", "CHARTER_ARTIFACT_NOT_FOUND"),
        ("asset_no_answer", cp.UnavailableCode.NO_ANSWER.value),
    ],
)
def test_an_asset_charter_cannot_serve_refuses_the_create_by_name_and_writes_nothing(
    governed_repo: Path, monkeypatch: pytest.MonkeyPatch, fault: str, code: str
) -> None:
    # FR-006: a missing asset refuses; a copy recorded without it would hold a guard that never runs. An asset that
    # cannot run as served is the definition's fault; a refused read is Charter's refusal; no answer is "ask again".
    _install_served(monkeypatch, fault=fault)
    head = subprocess.run(["git", "-C", str(governed_repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout

    with pytest.raises(GovernanceRefusal) as refused:
        create_mission_core(governed_repo, "demo", **_CREATE)

    assert refused.value.error_code == code
    assert "'evidence-cited'" in str(refused.value) and "Nothing was changed" in str(refused.value)
    assert not any((governed_repo / "kitty-specs").iterdir())
    probes = (("status", "--porcelain"), ("branch", "--format=%(refname:short)"), ("rev-parse", "HEAD"))
    git_state = [subprocess.run(["git", "-C", str(governed_repo), *args], capture_output=True, text=True, check=True).stdout for args in probes]
    assert git_state == ["", "main\n", head]


@pytest.mark.fast
def test_grant_refuses_a_revision_that_is_not_a_definition_digest(project: Path) -> None:
    result = _cli("mission-type", "grant", "foundation", "--revision", "r1", "--json")

    assert result.exit_code == 1
    assert json.loads(result.output[result.output.index("{") :])["error"]["code"] == "EXECUTION_GRANT_INVALID"
    assert not (project / GRANTS_FILE).exists()


@pytest.mark.fast
def test_grant_help_says_it_grants_in_this_project_only(project: Path) -> None:
    result = _cli("mission-type", "grant", "--help")

    assert "THIS project only" in " ".join(result.output.split())
