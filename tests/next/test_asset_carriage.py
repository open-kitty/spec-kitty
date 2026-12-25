"""A Mission's recorded definition carries the assets its guards run, under its fingerprint (FR-007).

Verified at the public entry points of the recorded definition (``supply_definitions``,
``supplied_definition``, ``freeze_definition``, ``frozen_definition``): a pack-root supply
copies into the definition the sidecar and entry of every asset a guard names, and nothing
else; a named asset the pack lacks refuses the supply by name; the Mission's copy carries
those files and the execution grant, and an edited asset byte or grant makes the record
unreadable.

This Core still refuses every ``asset:`` guard at load (``GUARD_ASSET_UNSUPPORTED``) until
WP04's load-time check (T017) replaces that refusal. Until then :func:`asset_guards_load`
stands in for it, accepting an asset reference and refusing nothing else differently; WP04
removes it.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from runtime.next import lifecycle_definition
from runtime.next.mission_definition import (
    FROZEN_DEFINITION_DIRNAME,
    PROVENANCE_FILE,
    SUPPLIED_DEFINITIONS_DIR,
    MissionDefinitionAlteredError,
    MissionDefinitionError,
    asset_reference,
    freeze_definition,
    frozen_definition,
    supplied_definition,
    supply_definitions,
)
from specify_cli.core.execution_grants import BY_SUPPLY_FLAG, recorded_grant, supply_record

pytestmark = pytest.mark.unit

FOUNDATION = Path(__file__).resolve().parent / "fixtures" / "lifecycles" / "foundation"
PACK_NAME = "checks-pack"
ASSET_ID = "evidence-cited-guard"
ENTRY = "evidence_cited_guard.py"
SIDECAR = f"{ENTRY}.asset.yaml"
_GUARD = {
    "schema_version": "1.0",
    "id": "evidence-cited",
    "title": "The evidence note cites a source",
    "interface": "guard/1",
    "implemented_by": f"asset:{ASSET_ID}",
    "limits": {"timeout_seconds": 30, "network": False},
    "on_indeterminate": "block",
}


@pytest.fixture
def asset_guards_load(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand-in for WP04 T017: an ``asset:`` guard loads; every other implementation is judged as before."""
    original = lifecycle_definition._check_implementation

    def accept_assets(implemented_by: str, named: str) -> None:
        if asset_reference(implemented_by) is None:
            original(implemented_by, named)

    monkeypatch.setattr(lifecycle_definition, "_check_implementation", accept_assets)


def build_pack(root: Path, *, with_asset: bool = True) -> Path:
    """The foundation pack, named ``checks-pack``, whose ``in_progress -> for_review`` edge also runs one asset guard.

    Its ``assets/`` holds that asset (sidecar and entry) and one asset no guard names.
    """
    pack = root / "pack"
    shutil.copytree(FOUNDATION, pack)
    (pack / "pack.yaml").write_text(yaml.safe_dump({"name": PACK_NAME}), encoding="utf-8")
    lifecycle = pack / "lifecycles" / "work-package.lifecycle.yaml"
    data = yaml.safe_load(lifecycle.read_text(encoding="utf-8"))
    edge = next(item for item in data["transitions"] if item["from"] == "in_progress" and item["to"] == "for_review")
    edge["guard"].append({"ref": "evidence-cited"})
    lifecycle.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    (pack / "guards" / "evidence-cited.guard.yaml").write_text(yaml.safe_dump(_GUARD, sort_keys=False), encoding="utf-8")
    assets = pack / "assets"
    assets.mkdir()
    if with_asset:
        sidecar = {"id": ASSET_ID, "mime": "text/x-python", "path": ENTRY, "executable": {"runtime": "python", "min_version": "3.11", "entry": ENTRY}}
        (assets / SIDECAR).write_text(yaml.safe_dump(sidecar, sort_keys=False), encoding="utf-8")
        (assets / ENTRY).write_text('print(\'{"verdict": "pass"}\')\n', encoding="utf-8")
    (assets / "unrelated.py.asset.yaml").write_text(yaml.safe_dump({"id": "unrelated", "mime": "text/x-python", "path": "unrelated.py"}), encoding="utf-8")
    (assets / "unrelated.py").write_text("print('not named')\n", encoding="utf-8")
    return pack


def _supply(project: Path, pack: Path, *, trust_assets: bool) -> None:
    supply_definitions(project, [pack], mission_type="software-dev", record=supply_record(trust_assets=trust_assets, actor="qa"))


@pytest.mark.usefixtures("asset_guards_load")
def test_a_pack_root_supply_carries_only_the_named_assets_under_the_fingerprint(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _supply(project, build_pack(tmp_path), trust_assets=False)

    supplied = supplied_definition(project, "software-dev")

    assert supplied is not None
    assert sorted(path for path in supplied.files if path.startswith("assets/")) == [f"assets/{ENTRY}", f"assets/{SIDECAR}"]
    assert not (project / SUPPLIED_DEFINITIONS_DIR / "software-dev" / "assets" / "unrelated.py").exists()
    assert supplied.execution_grant is None  # no --trust-assets, no grant


@pytest.mark.usefixtures("asset_guards_load")
def test_a_named_asset_the_pack_lacks_refuses_the_supply_by_name(tmp_path: Path) -> None:
    project = tmp_path / "project"

    with pytest.raises(MissionDefinitionError) as refused:
        _supply(project, build_pack(tmp_path, with_asset=False), trust_assets=True)

    assert refused.value.error_code == "GUARD_ASSET_MISSING"
    assert ASSET_ID in str(refused.value) and "'evidence-cited'" in str(refused.value)
    assert not (project / SUPPLIED_DEFINITIONS_DIR / "software-dev").exists()


@pytest.mark.usefixtures("asset_guards_load")
def test_a_directory_supply_missing_its_asset_is_refused(tmp_path: Path) -> None:
    # The type's directory supplied on its own must carry its assets itself.
    pack = build_pack(tmp_path, with_asset=False)
    directory = tmp_path / "supply" / "software-dev"
    shutil.copytree(pack / "missions" / "software-dev", directory)
    for part in ("lifecycles", "guards", "assets"):
        shutil.copytree(pack / part, directory / part)

    with pytest.raises(MissionDefinitionError) as refused:
        supply_definitions(tmp_path / "project", [directory])

    assert refused.value.error_code == "GUARD_ASSET_MISSING"


@pytest.mark.usefixtures("asset_guards_load")
def test_the_mission_copy_records_the_assets_and_the_supply_grant(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _supply(project, build_pack(tmp_path), trust_assets=True)
    supplied = supplied_definition(project, "software-dev")
    assert supplied is not None
    feature_dir = tmp_path / "kitty-specs" / "demo"

    freeze_definition(supplied, feature_dir, {"source": "project"})
    recorded = frozen_definition(feature_dir)

    assert recorded is not None
    assert (feature_dir / FROZEN_DEFINITION_DIRNAME / "assets" / ENTRY).read_bytes() == (tmp_path / "pack" / "assets" / ENTRY).read_bytes()
    grant = recorded_grant(recorded)
    assert grant is not None
    assert (grant.pack, grant.revision, grant.by, grant.actor) == (PACK_NAME, f"sha256:{supplied.digest}", BY_SUPPLY_FLAG, "qa")


@pytest.mark.usefixtures("asset_guards_load")
@pytest.mark.parametrize("tamper", ["asset", "grant", "grant_removed"])
def test_an_edited_asset_or_grant_makes_the_record_unreadable(tmp_path: Path, tamper: str) -> None:
    project = tmp_path / "project"
    _supply(project, build_pack(tmp_path), trust_assets=True)
    supplied = supplied_definition(project, "software-dev")
    assert supplied is not None
    feature_dir = tmp_path / "kitty-specs" / "demo"
    freeze_definition(supplied, feature_dir, {"source": "project"})
    assert frozen_definition(feature_dir) is not None  # the untouched record reads (positive control)
    record = feature_dir / FROZEN_DEFINITION_DIRNAME
    provenance = yaml.safe_load((record / PROVENANCE_FILE).read_text(encoding="utf-8"))
    if tamper == "asset":
        entry = record / "assets" / ENTRY
        entry.write_bytes(entry.read_bytes() + b"# one more byte\n")
    elif tamper == "grant":
        provenance["execution_grant"]["scope"]["revision"] = "sha256:" + "0" * 64
    else:
        del provenance["execution_grant"]
    if tamper != "asset":
        (record / PROVENANCE_FILE).write_text(yaml.safe_dump(provenance, sort_keys=False), encoding="utf-8")

    with pytest.raises(MissionDefinitionAlteredError):
        frozen_definition(feature_dir)


@pytest.mark.usefixtures("asset_guards_load")
def test_a_grant_carried_inside_a_supply_is_never_kept(tmp_path: Path) -> None:
    # Only Core writes the supply record: a pack cannot grant itself execution.
    pack = build_pack(tmp_path)
    carried = {"id": "software-dev", "execution_grant": {"granted": True, "scope": {"pack": PACK_NAME, "revision": "x"}, "by": BY_SUPPLY_FLAG}}
    (pack / "missions" / "software-dev" / PROVENANCE_FILE).write_text(yaml.safe_dump(carried), encoding="utf-8")
    project = tmp_path / "project"

    _supply(project, pack, trust_assets=False)

    supplied = supplied_definition(project, "software-dev")
    assert supplied is not None and supplied.execution_grant is None
    assert not (project / SUPPLIED_DEFINITIONS_DIR / "software-dev" / PROVENANCE_FILE).exists()


@pytest.mark.usefixtures("asset_guards_load")
def test_a_supply_grant_does_not_follow_edited_files(tmp_path: Path) -> None:
    # The supply grant names the digest it was given for; edited files are not granted.
    project = tmp_path / "project"
    _supply(project, build_pack(tmp_path), trust_assets=True)
    entry = project / SUPPLIED_DEFINITIONS_DIR / "software-dev" / "assets" / ENTRY
    entry.write_text("print('changed')\n", encoding="utf-8")

    supplied = supplied_definition(project, "software-dev")

    assert supplied is not None and supplied.execution_grant is None
