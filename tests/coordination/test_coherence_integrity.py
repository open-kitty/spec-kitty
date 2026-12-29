"""The coordination-domain file classifiers (``coordination.coherence``).

* **#4978 (FR-009 / C-3 / D8)** — ``is_coord_residue_churn`` classifies against the Mission's STORED
  topology: a coordination-kind artifact is coordination residue ONLY under a coordination-routed
  topology; on a lanes/single_branch Mission it is real work, never residue to be ``reset --hard``ed.
* **#5651** — ``is_coordination_kind_file`` is the one predicate for "is this a coordination-kind file".

Import ``specify_cli.status`` before any coordination submodule to mirror the production import order
and avoid the ``coordination -> transaction -> status`` init-order cycle.
"""

from __future__ import annotations

import pytest

import specify_cli.status  # noqa: F401  # import-order guard (see module docstring)
from mission_runtime import MissionTopology
from specify_cli.coordination.coherence import is_coord_residue_churn, is_coordination_kind_file, is_toolchain_generated_churn

pytestmark = [pytest.mark.unit, pytest.mark.fast]

MISSION_SLUG = "terminus-coherence-integ-01KXTM60"


# ---------------------------------------------------------------------------
# #4978 — topology-aware residue classification
# ---------------------------------------------------------------------------

# Coord-partition-KIND planning artifacts: residue ONLY under a coord topology.
#
# RE-PIN (coord-artifact-single-home-01M3V4BE WP12, FR-009, #5023): the ledger
# basename (formerly ``decisions/DM-<ulid>.md``) is REMOVED from this tuple.
# The decision ledger is no longer a COORD-partition kind -- it is PRIMARY and
# therefore never coordination residue under ANY topology (see
# ``test_decision_ledger_is_never_residue_under_any_topology`` below, the
# ``test_primary_kind_artifact_is_never_residue_under_any_topology`` sibling).
_COORD_KIND_ARTIFACTS = (
    "issue-matrix.md",
    "status.events.jsonl",
    "traces/tracer.md",
)


def _rel(basename: str) -> str:
    return f"kitty-specs/{MISSION_SLUG}/{basename}"


@pytest.mark.parametrize("basename", _COORD_KIND_ARTIFACTS)
def test_coord_kind_artifact_is_not_residue_under_lanes_or_single_branch(basename: str) -> None:
    """On a lanes/single_branch mission a coord-partition-KIND planning artifact is
    NOT coordination residue — so the merge dirty gate never ``reset --hard``s it."""
    path = _rel(basename)
    assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG, topology=MissionTopology.LANES) is False
    assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG, topology=MissionTopology.SINGLE_BRANCH) is False


@pytest.mark.parametrize("basename", _COORD_KIND_ARTIFACTS)
def test_coord_kind_artifact_is_residue_under_coord_topologies(basename: str) -> None:
    """Under a coord-routing topology the same artifact IS coordination residue —
    the pre-#4978 behaviour is preserved for genuine coord missions."""
    path = _rel(basename)
    assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG, topology=MissionTopology.COORD) is True
    assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG, topology=MissionTopology.LANES_WITH_COORD) is True


@pytest.mark.parametrize("basename", _COORD_KIND_ARTIFACTS)
def test_topology_default_is_explicit_backward_compatible_coord(basename: str) -> None:
    """The ``topology`` default is an EXPLICIT, overridable COORD projection — it
    keeps every pre-C-3 (inherently coord-context) caller's behaviour unchanged."""
    path = _rel(basename)
    assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG) is True


def test_primary_kind_artifact_is_never_residue_under_any_topology() -> None:
    """A PRIMARY-partition artifact (spec.md) is never coordination residue — a
    control proving the fix flips ONLY the coord-less topology cells."""
    path = _rel("spec.md")
    for topology in MissionTopology:
        assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG, topology=topology) is False
    assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG) is False


def test_decision_ledger_is_never_residue_under_any_topology() -> None:
    """RE-PIN (coord-artifact-single-home-01M3V4BE WP12, FR-009, #5023): the
    decision ledger -- formerly in ``_COORD_KIND_ARTIFACTS`` (residue only
    under a coord topology) -- is now a PRIMARY-partition artifact and is
    therefore NEVER coordination residue, under any topology, mirroring
    ``test_primary_kind_artifact_is_never_residue_under_any_topology`` above."""
    for basename in ("decisions/index.json", "decisions/DM-01KXTM60000000000000000000.md"):
        path = _rel(basename)
        for topology in MissionTopology:
            assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG, topology=topology) is False
        assert is_coord_residue_churn(path, mission_slug=MISSION_SLUG) is False


def test_toolchain_union_threads_topology_into_residue_leg() -> None:
    """``is_toolchain_generated_churn`` forwards the stored topology to its
    coord-residue leg: issue-matrix churn is toolchain-generated under COORD but
    real work under LANES; self-bookkeeping (meta.json) stays topology-independent."""
    issue_matrix = _rel("issue-matrix.md")
    assert is_toolchain_generated_churn(issue_matrix, mission_slug=MISSION_SLUG, topology=MissionTopology.COORD) is True
    assert is_toolchain_generated_churn(issue_matrix, mission_slug=MISSION_SLUG, topology=MissionTopology.LANES) is False
    # meta.json is self-bookkeeping churn regardless of topology (control leg).
    meta = _rel("meta.json")
    assert is_toolchain_generated_churn(meta, topology=MissionTopology.COORD) is True
    assert is_toolchain_generated_churn(meta, topology=MissionTopology.LANES) is True


# ---------------------------------------------------------------------------
# is_coordination_kind_file: the ONE "is this a coordination-kind file" predicate (#5651)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "relpath",
    [
        "status.events.jsonl",
        "status.json",
        "decisions.events.jsonl",
        "acceptance-matrix.json",
        "issue-matrix.json",
        "issue-matrix.md",
        "traces/mission-trace.md",
        "traces/a/b/c.md",
        "tasks/WP01-x/review-cycle-1.md",
    ],
)
def test_is_coordination_kind_file_accepts_every_coordination_kind(relpath: str) -> None:
    assert is_coordination_kind_file(relpath)


@pytest.mark.parametrize(
    "relpath",
    [
        "spec.md",
        "plan.md",
        "tasks.md",
        "meta.json",
        "lanes.json",
        "research.md",
        "quickstart.md",
        "retrospective.yaml",
        "analysis-report.md",
        "tasks/WP01.md",
        "tasks/WP01-x/baseline-tests.json",
        "decisions/index.json",
        "contracts/api.md",
        "checklists/review.md",
        "notes.md",
        "src/x.py",
        "sub/status.json",
        "",
    ],
)
def test_is_coordination_kind_file_rejects_primary_kinds_and_unclassified_files(relpath: str) -> None:
    assert not is_coordination_kind_file(relpath)
