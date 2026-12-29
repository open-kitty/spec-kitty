"""Shared coordination-routed Mission fixtures (FR-016 / C-005).

Each builder makes its documented shape through the **production create path**
(``create_mission_core`` / ``spec-kitty agent mission create``) or, where that path does not
produce the shape, by explicit git steps, and checks the shape with the production probe before
returning (fail loud, never silently). Work-package status is in none of these shapes: it lives in
the Mission's ledger (seed it with ``tests._support.status_seed``).

Public API
----------
- :func:`make_coord_mission` -- production create path, both coordination topologies, three ``via``
  variants (``core`` / ``cli_topology`` / ``cli_pr_bound``), optional ``materialized=True`` for a
  MATERIALIZED coordination surface. ``topology`` is always explicit: a create without
  ``--topology`` is a provisional ``single_branch`` with no coordination branch (S7 #7282, ADR
  2026-11-06-3), so it never yields a coordination Mission.
- :func:`make_prefix_coord_mission` -- a coordination branch that carries **no Mission directory**
  (no coordination artifact was committed yet), with an absent or empty coordination worktree, or
  with the branch deleted or on a remote only.
- :func:`make_fork_fixture` -- decision records of an earlier release on the coordination branch.
- Pure git-plumbing probes: :func:`event_ids`, :func:`lamports`, :func:`commits_touching`,
  :func:`coord_tree_has`, :func:`index_entry_ids`.

Caller contract: every builder clones a **fresh** git repo under the ``tmp_path`` it is given (via
``tests._support.git_template.clone_template``). Two builder calls must never share the same
``tmp_path`` -- pass distinct subdirectories when a single test needs more than one Mission.
"""

from __future__ import annotations

import contextlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from unittest.mock import patch

import ulid as _ulid_mod
from spec_kitty_events.mission_next import (
    DECISION_INPUT_REQUESTED,
    DecisionInputRequestedPayload,
    RuntimeActorIdentity,
)
from typer.testing import CliRunner

from kernel.clock import now_utc, now_utc_iso
from mission_runtime import MissionTopology
from specify_cli.cli.commands.agent.mission import app as _mission_app
from specify_cli.coordination.workspace import CoordinationWorkspace
from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.mission_creation import create_mission_core
from specify_cli.decisions import store as decision_store
from specify_cli.decisions.models import DecisionStatus, IndexEntry, OriginFlow
from specify_cli.missions._read_path_resolver import CoordState, probe_coord_state
from tests._support.stored_rows import store_rows
from tests._factories import provision_test_charter
from tests._support.git_template import clone_template
from tests._support.served_rows import state_created_ledger

# Explicitly re-annotated: ``specify_cli.*`` is configured ``follow_imports =
# "skip"`` for narrow-file mypy --strict runs (pyproject.toml), which collapses
# the imported constant to ``Any``. A bare ``Path / KITTY_SPECS_DIR`` would
# therefore make every property below return ``Any`` under ``--strict``
# (``no-any-return``); this one annotated re-binding narrows it back to ``str``.
_KITTY_SPECS_DIR: str = KITTY_SPECS_DIR

__all__ = [
    "COORD_TOPOLOGIES",
    "CoordMission",
    "ForkFixture",
    "coord_tree_has",
    "commits_touching",
    "event_ids",
    "index_entry_ids",
    "lamports",
    "make_coord_mission",
    "make_fork_fixture",
    "make_prefix_coord_mission",
]

#: Both coordination topologies, for ``pytest.mark.parametrize``.
COORD_TOPOLOGIES: tuple[MissionTopology, ...] = (
    MissionTopology.COORD,
    MissionTopology.LANES_WITH_COORD,
)

_TOPIC_BRANCH = "topic"
_PRIMARY_BRANCH = "main"
_DECISION_LOG_FILENAME = "decisions.events.jsonl"
_PrefixWorktree = Literal["absent", "empty"]
_ForkShape = Literal["both_committed", "ledger_only_on_coordination"]
#: A probe source is either a file on disk, or ``(repo, ref, relpath)`` read
#: via ``git show`` (for refs that have no checked-out worktree).
ProbeSource = Path | tuple[Path, str, str]


# ---------------------------------------------------------------------------
# Value objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CoordMission:
    """A coordination-routed Mission built through the production create path."""

    repo_root: Path
    mission_slug: str
    mid8: str
    mission_dir_name: str
    topology: MissionTopology
    target_branch: str
    coordination_branch: str
    coord_worktree_path: Path
    creation_base_sha: str

    @property
    def root_mission_dir(self) -> Path:
        """``<repo_root>/kitty-specs/<mission_dir_name>/``."""
        return self.repo_root / _KITTY_SPECS_DIR / self.mission_dir_name

    @property
    def coord_mission_dir(self) -> Path:
        """``<coord_worktree_path>/kitty-specs/<mission_dir_name>/``."""
        return self.coord_worktree_path / _KITTY_SPECS_DIR / self.mission_dir_name


@dataclass(frozen=True)
class ForkFixture(CoordMission):
    """A :class:`CoordMission` plus the decision ids each surface carries."""

    decision_ids_root: tuple[str, ...] = ()
    decision_ids_coord: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Small git helpers
# ---------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )


def _git_rev_parse(repo: Path, rev: str) -> str:
    return _git(repo, "rev-parse", rev).stdout.strip()


def _write_protected_branches(repo: Path, branches: tuple[str, ...]) -> None:
    """Append ``protection.protected_branches: [...]`` to ``.kittify/config.yaml``.

    Mirrors the shape ``ProtectionPolicy.resolve`` reads (see
    ``tests/git/test_protection_config_honoring.py``). Appended as a
    SEPARATE top-level YAML key after ``provision_test_charter``'s
    ``mission_type_activations`` block, which keeps both blocks valid YAML
    without needing a round-trip parse/merge.
    """
    config_path = repo / ".kittify" / "config.yaml"
    existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    protected_lines = "".join(f"    - {branch}\n" for branch in branches)
    block = f"\nprotection:\n  protected_branches:\n{protected_lines}"
    config_path.write_text(existing + block, encoding="utf-8")


def _init_repo_with_target(tmp_path: Path, *, target_branch: str, protected_primary: bool) -> Path:
    """Clone the fast git template, provision + commit the charter, and check out *target_branch*.

    ``protected_primary=True`` always protects the **Primary Branch**
    (``main``) -- not ``target_branch`` -- regardless of ``via`` (M2: the
    parameter name says "primary", and WP06's US1.4 needs the Primary Branch
    protected the same way for every create path).
    """
    repo = clone_template(tmp_path / "repo")
    provision_test_charter(repo)
    if protected_primary:
        _write_protected_branches(repo, (_PRIMARY_BRANCH,))
    # L4: commit the provisioned charter rather than leaving it untracked, as
    # T008 asks ("provision the charter, commit"). Lands on `main` (before any
    # target-branch checkout below), since `.kittify/` is project-level, not
    # Mission-specific.
    _git(repo, "add", ".kittify")
    _git(repo, "commit", "-m", "chore(fixture): provision charter")
    if target_branch != _PRIMARY_BRANCH:
        _git(repo, "checkout", "-b", target_branch)
    return repo


def _set_up_bare_remote(repo: Path) -> None:
    """Push *repo*'s current ``origin`` history to a fresh bare remote and set ``origin/HEAD``.

    ``clone_template`` already configures an ``origin`` pointing at the
    process-local template cache, so this re-points ``origin`` (rather than
    adding a second remote) and sets ``origin/HEAD`` -- required for
    ``--pr-bound``'s default-topology resolution (CLAUDE.md "Create-time
    topology").
    """
    bare = repo.parent / f"{repo.name}-origin.git"
    subprocess.run(
        ["git", "init", "--bare", "-b", _PRIMARY_BRANCH, str(bare)],
        capture_output=True,
        text=True,
        check=True,
    )
    _git(repo, "remote", "set-url", "origin", str(bare))
    _git(repo, "push", "origin", _PRIMARY_BRANCH)
    _git(repo, "remote", "set-head", "origin", _PRIMARY_BRANCH)


# ---------------------------------------------------------------------------
# T008 -- production-path factory
# ---------------------------------------------------------------------------


def _require_topology_match(actual: str, expected: MissionTopology) -> None:
    if actual != expected.value:
        raise AssertionError(f"meta.json topology {actual!r} != requested {expected.value!r}")


def _coord_mission_from_meta(
    repo: Path,
    *,
    slug: str,
    meta: dict[str, object],
    topology: MissionTopology,
    creation_base_sha: str,
) -> CoordMission:
    """Build a :class:`CoordMission` from a create outcome's ``meta.json``, asserting *topology*."""
    # The Mission was really created: its MissionCreated went through the write seam. State that
    # for the stateless in-process stand-in, so its later lifecycle rows find the ledger (FR-004).
    state_created_ledger(str(meta["mission_id"]))
    topology_value = meta["topology"]
    if not isinstance(topology_value, str):
        raise AssertionError(f"meta.json topology is not a string: {topology_value!r}")
    _require_topology_match(topology_value, topology)

    coordination_branch = meta.get("coordination_branch")
    if not isinstance(coordination_branch, str):
        raise AssertionError("expected a coordination branch for a coord-routed topology")

    mid8 = meta["mid8"]
    mission_dir_name = meta["mission_slug"]
    target_branch = meta["target_branch"]
    if not (isinstance(mid8, str) and isinstance(mission_dir_name, str) and isinstance(target_branch, str)):
        raise AssertionError(f"unexpected meta.json field types: {meta!r}")

    worktree_path: Path = CoordinationWorkspace.worktree_path(repo, mission_dir_name, mid8)
    return CoordMission(
        repo_root=repo,
        mission_slug=slug,
        mid8=mid8,
        mission_dir_name=mission_dir_name,
        topology=topology,
        target_branch=target_branch,
        coordination_branch=coordination_branch,
        coord_worktree_path=worktree_path,
        creation_base_sha=creation_base_sha,
    )


def _make_coord_mission_via_core(tmp_path: Path, topology: MissionTopology, *, slug: str, protected_primary: bool) -> CoordMission:
    repo = _init_repo_with_target(tmp_path, target_branch=_TOPIC_BRANCH, protected_primary=protected_primary)
    creation_base_sha = _git_rev_parse(repo, _TOPIC_BRANCH)
    result = create_mission_core(
        repo,
        slug,
        topology=topology,
        target_branch=_TOPIC_BRANCH,
        allow_worktree_context=True,
        mission="software-dev",
    )
    meta: dict[str, object] = result.meta
    return _coord_mission_from_meta(repo, slug=slug, meta=meta, topology=topology, creation_base_sha=creation_base_sha)


def _first_json_line(output: str) -> dict[str, object]:
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            payload: dict[str, object] = json.loads(line)
        except json.JSONDecodeError:
            continue
        return payload
    raise AssertionError(f"No JSON payload in CLI output: {output!r}")


def _invoke_mission_create_cli(repo: Path, args: list[str]) -> dict[str, object]:
    runner = CliRunner()
    # The create's worktree guard reads the real process cwd: run it from the
    # fixture repository, not from the lane worktree pytest may be started in.
    with (
        contextlib.chdir(repo),
        patch("specify_cli.cli.commands.agent.mission.locate_project_root", return_value=repo),
    ):
        type_args = [] if "--mission-type" in args else ["--mission-type", "software-dev"]
        result = runner.invoke(_mission_app, ["create", *type_args, *args], input="")
    if result.exit_code != 0:
        raise AssertionError(f"mission create CLI failed (exit {result.exit_code}): {result.output}")
    return _first_json_line(result.output)


def _cli_create_args(slug: str, topology: MissionTopology, *extra: str) -> list[str]:
    """Build the ``agent mission create`` arg list (always with an explicit ``--topology``)."""
    return [
        slug,
        "--topology",
        topology.value,
        "--branch-strategy",
        "already-confirmed",
        "--json",
        *extra,
        "--friendly-name",
        f"{slug} fixture",
        "--purpose-tldr",
        f"Fixture mission for {slug}.",
        "--purpose-context",
        f"Fixture mission for {slug}, built by the coordination test factory.",
    ]


def _coord_mission_from_cli_payload(
    repo: Path,
    payload: dict[str, object],
    *,
    slug: str,
    topology: MissionTopology,
    creation_base_sha: str,
) -> CoordMission:
    meta_file = payload["meta_file"]
    if not isinstance(meta_file, str):
        raise AssertionError(f"CLI payload missing a string 'meta_file': {payload!r}")
    meta: dict[str, object] = json.loads(Path(meta_file).read_text(encoding="utf-8"))
    return _coord_mission_from_meta(repo, slug=slug, meta=meta, topology=topology, creation_base_sha=creation_base_sha)


def _make_coord_mission_via_cli_topology(tmp_path: Path, topology: MissionTopology, *, slug: str, protected_primary: bool) -> CoordMission:
    repo = _init_repo_with_target(tmp_path, target_branch=_TOPIC_BRANCH, protected_primary=protected_primary)
    creation_base_sha = _git_rev_parse(repo, _TOPIC_BRANCH)
    payload = _invoke_mission_create_cli(repo, _cli_create_args(slug, topology, "--target-branch", _TOPIC_BRANCH))
    return _coord_mission_from_cli_payload(repo, payload, slug=slug, topology=topology, creation_base_sha=creation_base_sha)


def _make_coord_mission_via_cli_pr_bound(tmp_path: Path, topology: MissionTopology, *, slug: str, protected_primary: bool) -> CoordMission:
    repo = _init_repo_with_target(tmp_path, target_branch=_PRIMARY_BRANCH, protected_primary=protected_primary)
    _set_up_bare_remote(repo)
    creation_base_sha = _git_rev_parse(repo, _PRIMARY_BRANCH)
    payload = _invoke_mission_create_cli(
        repo,
        _cli_create_args(slug, topology, "--pr-bound", "--start-branch", _TOPIC_BRANCH),
    )
    return _coord_mission_from_cli_payload(repo, payload, slug=slug, topology=topology, creation_base_sha=creation_base_sha)


def _materialize_coord_surface(coord: CoordMission) -> CoordMission:
    """Open the Mission directory in a real coordination worktree, and check the production probe reads MATERIALIZED.

    An actual ``git worktree add``, never a bare ``mkdir`` of the worktree path. The directory is empty until the
    Mission's first coordination artifact is written, so there is nothing to commit.
    """
    CoordinationWorkspace.resolve(coord.repo_root, coord.mission_dir_name, coord.mid8)
    coord.coord_mission_dir.mkdir(parents=True, exist_ok=True)

    state = probe_coord_state(
        coord.repo_root,
        coord.mission_dir_name,
        coord.mid8,
        coordination_branch=coord.coordination_branch,
    )
    if state is not CoordState.MATERIALIZED:
        raise AssertionError(f"materialized=True failed to reach MATERIALIZED (got {state})")
    return coord


def make_coord_mission(
    tmp_path: Path,
    topology: MissionTopology,
    *,
    via: Literal["core", "cli_topology", "cli_pr_bound"] = "core",
    slug: str = "demo",
    protected_primary: bool = False,
    materialized: bool = False,
) -> CoordMission:
    """Create a coordination-routed Mission through the production create path.

    ``via``:
      - ``"core"`` (default): ``create_mission_core`` on a fresh ``topic`` branch.
      - ``"cli_topology"``: ``spec-kitty agent mission create --topology <t>``
        on a fresh ``topic`` branch.
      - ``"cli_pr_bound"``: ``spec-kitty agent mission create --pr-bound
        --start-branch topic`` from ``main``, with a bare ``origin`` and
        ``origin/HEAD`` set (required for default-topology resolution).

    ``topology``: the coordination topology, passed explicitly on every ``via``. A
    create without ``--topology`` no longer yields a coord Mission (S7 #7282, ADR
    2026-11-06-3: it is a provisional ``single_branch``); that default is covered by
    ``test_mission_create_provisional_topology.py``.

    ``protected_primary=True`` configures the Primary Branch (``main``) as
    protected (``protection.protected_branches``) -- the SAME meaning for
    every ``via`` (M2), for WP06's US1.4 test.

    ``materialized=True`` also opens the Mission directory in the coordination worktree. Without it the
    coordination state is whatever create leaves: a test that needs a specific one asserts it with
    :func:`~specify_cli.missions._read_path_resolver.probe_coord_state`, or uses
    :func:`make_prefix_coord_mission`.
    """
    if via == "core":
        coord = _make_coord_mission_via_core(tmp_path, topology, slug=slug, protected_primary=protected_primary)
    elif via == "cli_topology":
        coord = _make_coord_mission_via_cli_topology(tmp_path, topology, slug=slug, protected_primary=protected_primary)
    elif via == "cli_pr_bound":
        coord = _make_coord_mission_via_cli_pr_bound(tmp_path, topology, slug=slug, protected_primary=protected_primary)
    else:
        raise ValueError(f"Unknown via={via!r}")
    if materialized:
        coord = _materialize_coord_surface(coord)
    return coord


# ---------------------------------------------------------------------------
# A coordination branch without the Mission directory
# ---------------------------------------------------------------------------


def _mission_dir_relpath(coord: CoordMission) -> str:
    return f"{_KITTY_SPECS_DIR}/{coord.mission_dir_name}"


def _read_mission_id(coord: CoordMission) -> str:
    meta: dict[str, object] = json.loads((coord.root_mission_dir / "meta.json").read_text(encoding="utf-8"))
    mission_id = meta["mission_id"]
    if not isinstance(mission_id, str):
        raise AssertionError(f"meta.json missing a string mission_id: {meta!r}")
    return mission_id


def _take_mission_off_coordination(coord: CoordMission) -> None:
    """Remove the coordination worktree and put the coordination branch back where create cut it."""
    if coord.coord_worktree_path.exists():
        _git(coord.repo_root, "worktree", "remove", "--force", str(coord.coord_worktree_path))
    _git(coord.repo_root, "worktree", "prune")
    _git(coord.repo_root, "update-ref", f"refs/heads/{coord.coordination_branch}", coord.creation_base_sha)


def _convert_branch_to_remote_only(coord: CoordMission) -> None:
    """Push the coordination branch to a bare remote, then delete the local head.

    #4970: the branch stays reachable only via ``refs/remotes/<remote>/...``.
    """
    remote_dir = coord.repo_root.parent / f"{coord.repo_root.name}-coord-remote.git"
    subprocess.run(
        ["git", "init", "--bare", "-b", _PRIMARY_BRANCH, str(remote_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    _git(coord.repo_root, "remote", "add", "coord-remote", str(remote_dir))
    _git(coord.repo_root, "push", "coord-remote", coord.coordination_branch)
    _git(coord.repo_root, "fetch", "coord-remote", coord.coordination_branch)
    _git(coord.repo_root, "branch", "-D", coord.coordination_branch)


def _expected_prefix_state(*, worktree: _PrefixWorktree, remote_only: bool, branch_deleted: bool) -> CoordState:
    if branch_deleted:
        return CoordState.DELETED
    if remote_only:
        return CoordState.UNMATERIALIZED
    if worktree == "empty":
        return CoordState.EMPTY
    return CoordState.UNMATERIALIZED


def _assert_prefix_shape(
    coord: CoordMission,
    *,
    worktree: _PrefixWorktree,
    remote_only: bool,
    branch_deleted: bool,
) -> None:
    expected = _expected_prefix_state(worktree=worktree, remote_only=remote_only, branch_deleted=branch_deleted)
    actual = probe_coord_state(
        coord.repo_root,
        coord.mission_dir_name,
        coord.mid8,
        coordination_branch=coord.coordination_branch,
    )
    if actual is not expected:
        raise AssertionError(
            f"make_prefix_coord_mission built {actual} but expected {expected} (worktree={worktree!r}, remote_only={remote_only}, branch_deleted={branch_deleted})"
        )
    if not branch_deleted and coord_tree_has(coord.repo_root, coord.coordination_branch, _mission_dir_relpath(coord)):
        raise AssertionError("coordination branch unexpectedly contains the mission dir")


def make_prefix_coord_mission(
    tmp_path: Path,
    topology: MissionTopology,
    *,
    worktree: _PrefixWorktree = "empty",
    remote_only: bool = False,
    branch_deleted: bool = False,
) -> CoordMission:
    """Build a Mission whose coordination branch carries no Mission directory, checked with the production probe.

    The planning artifacts are committed on the target branch, so a checkout of that branch carries the Mission.

    ``worktree="empty"`` (default) materializes the coordination worktree (its Mission dir stays absent ->
    ``EMPTY``). ``worktree="absent"`` leaves no worktree (-> ``UNMATERIALIZED``). ``remote_only=True`` and
    ``branch_deleted=True`` override the worktree variant (a deleted/remote-only branch cannot have a
    materialized worktree).
    """
    coord = _make_coord_mission_via_core(tmp_path, topology, slug="prefix", protected_primary=False)
    _take_mission_off_coordination(coord)
    _commit_root_mission_dir(coord, f"chore({coord.mission_dir_name}): fixture planning artifacts")
    if remote_only:
        _convert_branch_to_remote_only(coord)
    elif branch_deleted:
        _git(coord.repo_root, "branch", "-D", coord.coordination_branch)
    elif worktree == "empty":
        CoordinationWorkspace.resolve(coord.repo_root, coord.mission_dir_name, coord.mid8)
    _assert_prefix_shape(coord, worktree=worktree, remote_only=remote_only, branch_deleted=branch_deleted)
    return coord


# ---------------------------------------------------------------------------
# Decision records of an earlier release
# ---------------------------------------------------------------------------


def _to_fork_fixture(
    coord: CoordMission,
    *,
    decision_ids_root: tuple[str, ...] = (),
    decision_ids_coord: tuple[str, ...] = (),
) -> ForkFixture:
    return ForkFixture(
        repo_root=coord.repo_root,
        mission_slug=coord.mission_slug,
        mid8=coord.mid8,
        mission_dir_name=coord.mission_dir_name,
        topology=coord.topology,
        target_branch=coord.target_branch,
        coordination_branch=coord.coordination_branch,
        coord_worktree_path=coord.coord_worktree_path,
        creation_base_sha=coord.creation_base_sha,
        decision_ids_root=decision_ids_root,
        decision_ids_coord=decision_ids_coord,
    )


def _decision_input_requested_row(*, decision_id: str, mission_id: str, mission_slug: str, input_key: str, question: str, actor: str) -> dict[str, object]:
    """Build a production-shaped ``DecisionInputRequested`` row (the ``decisions.events.jsonl`` stream).

    Mirrors ``specify_cli.events.decision_log.DecisionGitLog``'s wire shape
    (same payload model, same envelope keys), written directly to an explicit
    path instead of through that class's commit-triggering machinery.
    """
    actor_identity = RuntimeActorIdentity(
        actor_id=actor,
        actor_type="human",
        display_name="",
        provider=None,
        model=None,
        tool=None,
    )
    payload = DecisionInputRequestedPayload(
        run_id=decision_id,
        decision_id=decision_id,
        step_id=input_key,
        question=question,
        options=(),
        input_key=input_key,
        actor=actor_identity,
        mission_id=mission_id,
        mission_slug=mission_slug,
    )
    return {
        "at": now_utc_iso(),
        "event_id": str(_ulid_mod.ULID()),
        "event_type": DECISION_INPUT_REQUESTED,
        "mission_id": mission_id,
        "payload": payload.model_dump(mode="json"),
    }


def _commit_root_mission_dir(coord: CoordMission, message: str) -> None:
    """Commit the root checkout's Mission directory on the branch it has checked out, when anything in it changed."""
    rel = str(coord.root_mission_dir.relative_to(coord.repo_root))
    if not _git(coord.repo_root, "status", "--porcelain", "--", rel).stdout.strip():
        return
    _git(coord.repo_root, "add", "-A", rel)
    _git(coord.repo_root, "commit", "-m", message)


def _commit_coord_events(coord: CoordMission, message: str) -> None:
    rel = coord.coord_mission_dir.relative_to(coord.coord_worktree_path)
    _git(coord.coord_worktree_path, "add", "-A", str(rel))
    _git(coord.coord_worktree_path, "commit", "-m", message)


def _seed_ledger_only_fixture(coord: CoordMission) -> str:
    """Write the decision ledger directly onto the coordination branch (pre-fix #3928).

    Uses the production ``decisions.store`` read/write primitives, pointed
    explicitly at the coordination worktree's Mission dir -- never through
    ``placement_seam``, which (post #4966 AC-D2) routes the ledger to the
    PRIMARY partition and cannot produce this placement any more.
    """
    CoordinationWorkspace.resolve(coord.repo_root, coord.mission_dir_name, coord.mid8)
    coord_dir = coord.coord_mission_dir
    coord_dir.mkdir(parents=True, exist_ok=True)
    mission_id = _read_mission_id(coord)

    entry = IndexEntry(
        decision_id=str(_ulid_mod.ULID()),
        origin_flow=OriginFlow.SPECIFY,
        slot_key="ledger-only-slot",
        input_key="ledger-only-key",
        question="Ledger-only fixture question?",
        status=DecisionStatus.OPEN,
        created_at=now_utc(),
        mission_id=mission_id,
        mission_slug=coord.mission_dir_name,
    )
    decision_store.append_entry(coord_dir, entry)
    decision_store.write_artifact(coord_dir, entry)
    _commit_coord_events(coord, f"chore({coord.mission_dir_name}): ledger-only fixture")
    decision_id: str = entry.decision_id
    return decision_id


def _fork_fixture_both_committed(tmp_path: Path, topology: MissionTopology) -> ForkFixture:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="absent")
    mission_id = _read_mission_id(coord)
    CoordinationWorkspace.resolve(coord.repo_root, coord.mission_dir_name, coord.mid8)
    ids: dict[str, str] = {}
    for side, mission_dir in (("root", coord.root_mission_dir), ("coord", coord.coord_mission_dir)):
        ids[side] = str(_ulid_mod.ULID())
        row = _decision_input_requested_row(
            decision_id=ids[side],
            mission_id=mission_id,
            mission_slug=coord.mission_dir_name,
            input_key=f"{side}-slot",
            question=f"{side} decision?",
            actor=f"fixture-{side}",
        )
        store_rows(mission_dir / _DECISION_LOG_FILENAME, [row])
    _commit_root_mission_dir(coord, f"chore({coord.mission_dir_name}): fixture root decision")
    _commit_coord_events(coord, f"chore({coord.mission_dir_name}): fixture coord decision")
    return _to_fork_fixture(coord, decision_ids_root=(ids["root"],), decision_ids_coord=(ids["coord"],))


def _fork_fixture_ledger_only(tmp_path: Path, topology: MissionTopology) -> ForkFixture:
    coord = make_prefix_coord_mission(tmp_path, topology, worktree="absent")
    decision_id = _seed_ledger_only_fixture(coord)
    return _to_fork_fixture(coord, decision_ids_coord=(decision_id,))


def make_fork_fixture(
    tmp_path: Path,
    shape: _ForkShape,
    topology: MissionTopology = MissionTopology.COORD,
) -> ForkFixture:
    """Build a Mission whose coordination branch carries decision records an earlier release put there.

    - ``"both_committed"``: ``decisions.events.jsonl`` holds one row on the target branch and a
      different one on the coordination branch, each committed.
    - ``"ledger_only_on_coordination"``: ``decisions/index.json`` + ``decisions/DM-<id>.md`` committed
      only on the coordination branch (the #3928 placement), absent from the root checkout.
    """
    if shape == "both_committed":
        return _fork_fixture_both_committed(tmp_path, topology)
    if shape == "ledger_only_on_coordination":
        return _fork_fixture_ledger_only(tmp_path, topology)
    raise ValueError(f"Unknown fork fixture shape: {shape!r}")


# ---------------------------------------------------------------------------
# T010 -- pure probes
# ---------------------------------------------------------------------------


def _read_source(source: ProbeSource) -> str:
    """Return the text content a probe source names, or ``""`` when absent."""
    if isinstance(source, Path):
        return source.read_text(encoding="utf-8") if source.exists() else ""
    repo, ref, relpath = source
    result = subprocess.run(
        ["git", "-C", str(repo), "show", f"{ref}:{relpath}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 else ""


def _jsonl_rows(content: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in content.splitlines() if line.strip()]


def event_ids(source: ProbeSource) -> tuple[str, ...]:
    """Return the ``event_id`` of every row in a JSONL event log."""
    return tuple(str(row["event_id"]) for row in _jsonl_rows(_read_source(source)))


def _row_lamport(row: dict[str, object]) -> int | None:
    """Extract a row's logical clock, tolerating its absence (brownfield CORRECTION).

    Status rows may carry ``lamport_clock`` (lifecycle envelope); decision
    rows may carry ``event_lamport`` under ``payload``; ``MissionCreated``
    and plain lane-transition rows carry neither.
    """
    if "lamport_clock" in row:
        value = row["lamport_clock"]
        return int(value) if isinstance(value, int) else None
    payload = row.get("payload")
    if isinstance(payload, dict) and "event_lamport" in payload:
        value = payload["event_lamport"]
        return int(value) if isinstance(value, int) else None
    return None


def lamports(source: ProbeSource) -> tuple[int | None, ...]:
    """Return each row's logical clock (``None`` where the row carries none)."""
    return tuple(_row_lamport(row) for row in _jsonl_rows(_read_source(source)))


def commits_touching(repo: Path, rev_range: str, relpath: str) -> list[str]:
    """Return the commit SHAs in *rev_range* that touched *relpath*, newest first."""
    result = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=%H", rev_range, "--", relpath],
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line]


def coord_tree_has(repo: Path, branch: str, relpath: str) -> bool:
    """Return whether *branch*'s tree contains *relpath* (file or directory)."""
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", branch, "--", relpath],
        capture_output=True,
        text=True,
        check=False,
    )
    return bool(result.stdout.strip())


def index_entry_ids(source: ProbeSource) -> set[str]:
    """Return every ``decision_id`` in a ``decisions/index.json`` document."""
    content = _read_source(source)
    if not content.strip():
        return set()
    data = json.loads(content)
    return {str(entry["decision_id"]) for entry in data.get("entries", [])}
