"""Consumer census builder guards (#6173, mission derived-consumer-census-01M4V5P5).

The census (``scripts/ci/consumer_census.py``) is the committed, regenerable map of
which test module consumes which fan-out ``src/**`` path (static import). These
tests pin:

* freshness — a rebuild reproduces the committed artifact;
* the historical #6166 lifecycle.py pin is recorded with static-import provenance
  (the two runtime pack pins left with the pack tree, core-consumes-only-01MA3P9W
  FR-002);
* module-set agnosticism (#6164 robustness) — every census module is a registry
  module, derived at build time, never hardcoded.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ci import consumer_census as cc
from scripts.ci.gate_selection import _registry_module_names

pytestmark = pytest.mark.fast

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def census() -> dict[str, object]:
    return cc.build_census()


def _consumes(census: dict[str, object], module: str) -> list[dict[str, str]]:
    modules = census["modules"]
    assert isinstance(modules, dict)
    entry = modules.get(module, {})
    return list(entry.get("consumes", [])) if isinstance(entry, dict) else []


def _find(census: dict[str, object], module: str, needle: str) -> dict[str, str] | None:
    for e in _consumes(census, module):
        if needle in e["path"]:
            return e
    return None


# ---------------------------------------------------------------------------
# Determinism / freshness (FR-004 / NFR-003)
# ---------------------------------------------------------------------------
def test_committed_census_matches_a_rebuild(census: dict[str, object]) -> None:
    """The committed artifact equals a fresh build (regenerate with ``--write``)."""
    committed = cc.load_census()
    assert committed == census, "committed .github/ci-consumer-census.json is stale — run `python scripts/ci/consumer_census.py --write`"


def test_cli_check_exit_code_wiring(census: dict[str, object], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``--check`` exits 0 on a fresh artifact and 1 on a stale one (the build is
    stubbed with the module fixture so this costs no rebuild)."""
    artifact = tmp_path / "census.json"
    monkeypatch.setattr(cc, "CENSUS_PATH", artifact)
    monkeypatch.setattr(cc, "build_census", lambda: census)
    artifact.write_text(cc._serialize(census), encoding="utf-8")
    assert cc.main(["--check"]) == 0
    artifact.write_text(cc._serialize(census) + " ", encoding="utf-8")
    assert cc.main(["--check"]) == 1


# ---------------------------------------------------------------------------
# The #6166 lifecycle.py pin is recorded with the right provenance
# ---------------------------------------------------------------------------
def test_agent_consumes_lifecycle_via_static_import(census: dict[str, object]) -> None:
    """``tests/agent`` imports ``cli/commands/lifecycle.py`` (a dynamic
    ``importlib.import_module`` string) — captured as a static import (#6161)."""
    entry = _find(census, "agent", "specify_cli/cli/commands/lifecycle.py")
    assert entry is not None, "census did not record agent consuming lifecycle.py"
    assert entry["provenance"] == "static-import"


# ---------------------------------------------------------------------------
# Module-set agnosticism (NFR-002): derived from the registry, never hardcoded.
# ---------------------------------------------------------------------------
def test_every_census_module_is_a_registry_module(census: dict[str, object]) -> None:
    modules = census["modules"]
    assert isinstance(modules, dict)
    registry = _registry_module_names()
    stray = set(modules) - set(registry)
    assert not stray, f"census names non-registry modules (not #6164-robust): {sorted(stray)}"


def test_census_is_non_empty_and_well_formed(census: dict[str, object]) -> None:
    assert census["schema_version"] == 1
    modules = census["modules"]
    assert isinstance(modules, dict) and modules
    for _module, data in modules.items():
        assert isinstance(data, dict) and data["consumes"]
        for entry in data["consumes"]:
            assert set(entry) == {"path", "provenance", "via"}
            assert entry["provenance"] == "static-import"
