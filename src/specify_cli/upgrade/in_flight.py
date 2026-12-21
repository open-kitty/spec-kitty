"""Unfinished Missions that recorded no definition: ``upgrade`` names them and stops (FR-009).

Core 4.0.0 runs a Mission only from the definition recorded in it at create
(ADR-0007 I-1). A Mission an earlier release created carries no recorded
definition: once no work of it is outstanding nothing needs one, and its history
stays readable; while work is outstanding it cannot be continued by this release.
Such a Mission is *in flight*, and an upgrade from an earlier release would strand it.

What counts as outstanding is an upgrade-safety judgement, not a judgement of
fulfilment or delivery (Operator answer, 21 December 2026):

* a Mission whose landing is recorded has none;
* an ``approved``, ``done`` or ``canceled`` work package needs no further
  implementation; any other lane (``planned``, ``claimed``, ``in_progress``,
  ``for_review``, ``in_review``, ``blocked``, or none) is unfinished activity;
* a Mission with no work packages has no implementation outstanding. It is in
  flight only when its runtime run shows unfinished activity (a step issued or
  blocked, or a declared step not completed) or cannot be read; with no run, or a
  completed one, nothing demonstrates unfinished work.

So a writing ``upgrade`` from a release before 4.0.0rc10 stops while in-flight Missions
exist (:data:`UPGRADE_IN_FLIGHT_MISSIONS`), names them, and changes nothing until
the operator chooses (``--in-flight``):

* ``wait``: stop now and change nothing; finish the work with the earlier release,
  then upgrade;
* ``salvage``: upgrade anyway, then continue each Mission by recording a definition
  the operator supplies for it (``spec-kitty mission-type record``, FR-010).

A project whose earlier Missions are all finished upgrades without asking. This
module only reads: the Mission list, each Mission's ``meta.json`` landing marker,
its status log through the status read door, and whether its recorded-definition
directory exists. A Mission whose status cannot be read is reported as in flight
(the safe direction: an unknown state is never read as finished).

Where Missions are found: the Missions the repository root checkout lists
(``kitty-specs/``, plus a default Mission's topic branch where a checkout holds it),
and every Mission that lives only on its own Mission branch (``refs/heads/kitty/mission-*``,
the topic branch an rc5+ ``agent mission create`` mints; lane branches excluded). A
branch Mission is read from the branch tip through git, never checked out: its
``meta.json``, whether its recorded-definition directory exists, and its status log
through the status read door's ``MISSION_BRANCH_REF`` surface. A branch whose Mission
cannot be read is reported as in flight.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

__all__ = [
    "IN_FLIGHT_CHOICES",
    "IN_FLIGHT_SALVAGE",
    "UPGRADE_IN_FLIGHT_MISSIONS",
    "InFlightMission",
    "branch_missions",
    "find_in_flight_missions",
    "in_flight_payload",
    "in_flight_stop_message",
    "stop_applies",
]

#: Refusal code of a writing ``upgrade`` that would strand in-flight Missions (NFR-003).
UPGRADE_IN_FLIGHT_MISSIONS = "UPGRADE_IN_FLIGHT_MISSIONS"

#: ``--in-flight wait``: stop and change nothing.
_IN_FLIGHT_WAIT = "wait"
#: ``--in-flight salvage``: upgrade, then record a supplied definition per Mission.
IN_FLIGHT_SALVAGE = "salvage"
IN_FLIGHT_CHOICES: tuple[str, ...] = (_IN_FLIGHT_WAIT, IN_FLIGHT_SALVAGE)

#: The first release that runs a Mission only from its recorded definition: the release
#: this change ships in (the working version stays 4.0.0rc10 until it is qualified,
#: Operator ruling 21 December 2026). A project recorded at this version or later was
#: already upgraded past the change, so the earlier release that could finish its
#: in-flight work is no longer the project's.
_RECORDED_DEFINITION_RELEASE = Version("4.0.0rc10")

#: Lanes whose work package needs no further implementation (not a delivery verdict).
_SETTLED_LANES = frozenset({"approved", "done", "canceled"})


@dataclass(frozen=True)
class InFlightMission:
    """An unfinished Mission with no recorded definition, and why it is unfinished."""

    slug: str
    reason: str

    def to_json(self) -> dict[str, str]:
        return {"mission": self.slug, "reason": self.reason}


def stop_applies(current_version: str, target_version: str) -> bool:
    """Whether an upgrade from ``current_version`` to ``target_version`` crosses into recorded-definition-only execution.

    It crosses when the project is recorded below 4.0.0rc10 and the run's target is
    4.0.0rc10 or later. An unparseable or unknown current version is treated as an earlier release,
    and an unparseable target as reaching it (the safe direction: the operator is asked
    rather than the work stranded).
    """
    return _below_release(current_version) and not _below_release(target_version)


def _below_release(version: str) -> bool:
    try:
        return Version(version) < _RECORDED_DEFINITION_RELEASE
    except InvalidVersion:
        return version == "unknown" or not version


def find_in_flight_missions(repo_root: Path) -> tuple[InFlightMission, ...]:
    """The in-flight Missions of ``repo_root``, in slug order: checkout-listed and branch-only."""
    from specify_cli.context.mission_resolver import list_missions_for_selection

    found: dict[str, InFlightMission] = {}
    listed: set[str] = set()
    for listing in list_missions_for_selection(repo_root):
        listed.add(listing.mission_slug)
        primary_dir = _primary_dir(repo_root, listing.mission_slug)
        if isinstance(primary_dir, str):
            found[listing.mission_slug] = InFlightMission(listing.mission_slug, primary_dir)
            continue
        if _records_definition(primary_dir):
            continue
        reason = _unfinished_reason(repo_root, listing.mission_slug, primary_dir)
        if reason is not None:
            found[listing.mission_slug] = InFlightMission(listing.mission_slug, reason)
    for mission in branch_missions(repo_root):
        if mission.slug in listed or mission.slug in found:
            continue
        reason = mission.unfinished_reason(repo_root)
        if reason is not None:
            found[mission.slug] = InFlightMission(mission.slug, f"{reason}; on branch {mission.branch}")
    return tuple(found[slug] for slug in sorted(found))


@dataclass(frozen=True)
class _BranchMission:
    """A Mission read from its own Mission branch (no checkout), with the facts the stop needs."""

    slug: str
    branch: str
    meta: Mapping[str, Any]
    records_definition: bool
    problem: str | None = None

    @property
    def ref(self) -> str:
        return f"refs/heads/{self.branch}"

    def matches(self, handle: str) -> bool:
        return handle in {self.slug, str(self.meta.get("mid8") or ""), str(self.meta.get("mission_id") or "")}

    def unfinished_reason(self, repo_root: Path) -> str | None:
        """``None`` when finished or recorded, else why it is unfinished (an unreadable branch is unfinished)."""
        if self.problem is not None:
            return self.problem
        if self.records_definition:
            return None
        from specify_cli.status import merge_marker_at

        if merge_marker_at(dict(self.meta)) is not None:
            return None
        return _lanes_reason(self._lanes(repo_root), repo_root, self.slug)

    def _lanes(self, repo_root: Path) -> Mapping[str, str] | str:
        from mission_runtime import MissionTopology, StatusReadPathNotFound

        from specify_cli.status import StatusReadSource, StatusReadSurface, StoreError, materialize_status

        try:
            topology = MissionTopology(str(self.meta.get("topology") or MissionTopology.SINGLE_BRANCH.value))
            surface = StatusReadSurface(
                topology=topology,
                source=StatusReadSource.MISSION_BRANCH_REF,
                mission_dir_name=self.slug,
                path=None,
                repo_root=repo_root,
                ref=self.ref,
            )
            snapshot = materialize_status(surface)
        except (OSError, ValueError, RuntimeError, StoreError, StatusReadPathNotFound) as exc:
            return f"its status on {self.branch} cannot be read ({exc})"
        return {wp: _lane(state) for wp, state in snapshot.work_packages.items()}


def branch_missions(repo_root: Path) -> tuple[_BranchMission, ...]:
    """Every Mission whose own Mission branch records it, read from the branch tips (no checkout)."""
    from kernel.git.runner import GitCommandError, run_git
    from specify_cli.lanes.branch_naming import mission_branch_ref_glob, mission_dir_of_branch

    try:
        listing = run_git(repo_root, "for-each-ref", "--format=%(refname)", mission_branch_ref_glob())
    except GitCommandError:
        return ()
    found: list[_BranchMission] = []
    for ref in listing.stdout.decode("utf-8", "replace").split():
        branch = ref.removeprefix("refs/heads/")
        mission_dir = mission_dir_of_branch(branch)
        if mission_dir is None:  # a lane branch
            continue
        found.extend(_missions_on(repo_root, branch, mission_dir))
    return tuple(found)


def _missions_on(repo_root: Path, branch: str, mission_dir: str) -> list[_BranchMission]:
    """The Missions on ``branch`` whose ``meta.json`` names ``branch`` as their Mission branch."""
    from kernel.git.listing import tree_paths
    from kernel.git.runner import GitCommandError, run_git
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, record_names_are_complete

    ref = f"refs/heads/{branch}"
    try:
        paths = tree_paths(repo_root, ref, pathspecs=("kitty-specs",))
    except GitCommandError as exc:
        return [_BranchMission(mission_dir, branch, {}, False, f"branch {branch} cannot be read ({exc})")]
    names = [str(path) for path in paths]
    slugs = sorted({path.parts[1] for path in paths if len(path.parts) == 3 and path.parts[2] == "meta.json"})
    found: list[_BranchMission] = []
    for slug in slugs:
        try:
            meta = json.loads(run_git(repo_root, "show", f"{ref}:kitty-specs/{slug}/meta.json").stdout)
        except (GitCommandError, ValueError) as exc:
            found.append(_BranchMission(slug, branch, {}, False, f"its meta.json on {branch} cannot be read ({exc})"))
            continue
        if not isinstance(meta, dict) or meta.get("mission_branch") != branch:
            continue
        recorded = record_names_are_complete(names, f"kitty-specs/{slug}/{FROZEN_DEFINITION_DIRNAME}/")
        found.append(_BranchMission(slug, branch, meta, recorded))
    return found


def _primary_dir(repo_root: Path, slug: str) -> Path | str:
    """The directory holding ``slug``'s ``meta.json``, or why it cannot be resolved.

    The placement seam's one PRIMARY read (a default Mission's topic-branch copy
    before it lands, #7546). A Mission it cannot resolve counts as in flight: an
    unknown state is never read as finished.
    """
    from mission_runtime import MissionArtifactKind, MissionSelectorAmbiguous, read_dir_for

    try:
        return read_dir_for(repo_root, slug, kind=MissionArtifactKind.PRIMARY_METADATA)
    except (RuntimeError, OSError, ValueError, MissionSelectorAmbiguous) as exc:
        return f"its Mission directory cannot be read ({exc})"


def _records_definition(primary_dir: Path) -> bool:
    """Whether the Mission holds a complete recorded definition (a partial ``mission-type/`` does not count)."""
    from runtime.next.mission_definition import record_is_complete

    return record_is_complete(primary_dir)


def _unfinished_reason(repo_root: Path, slug: str, primary_dir: Path) -> str | None:
    """``None`` for a finished Mission, else why it is unfinished."""
    from mission_runtime import mission_has_landed

    if mission_has_landed(primary_dir):
        return None
    return _lanes_reason(_work_package_lanes(repo_root, slug), repo_root, slug)


def _lanes_reason(lanes: Mapping[str, str] | str, repo_root: Path, slug: str) -> str | None:
    """Why a Mission with these work-package lanes has outstanding work, or ``None`` when it has none."""
    if isinstance(lanes, str):
        return lanes
    if not lanes:
        return _runtime_reason(repo_root, slug)
    open_wps = sorted(wp for wp, lane in lanes.items() if lane not in _SETTLED_LANES)
    if not open_wps:
        return None
    return f"{len(open_wps)} of {len(lanes)} work packages not approved, done or canceled ({', '.join(open_wps)})"


def _runtime_reason(repo_root: Path, slug: str) -> str | None:
    """Why a Mission with no work packages shows unfinished activity in its runtime run, or ``None``."""
    import yaml

    from runtime.next.runtime_bridge_io import read_runtime_acceptance_facts

    try:
        facts = read_runtime_acceptance_facts(repo_root, slug)
    except (OSError, ValueError, RuntimeError, yaml.YAMLError) as exc:
        return f"no work packages, and its runtime run cannot be read ({exc})"
    if facts is None:
        return None
    if facts.blocked_reason:
        return f"no work packages, and its runtime run is blocked ({facts.blocked_reason})"
    if facts.issued_step_id:
        return f"no work packages, and its runtime run has step {facts.issued_step_id!r} issued"
    remaining = [step for step in facts.step_ids if step not in set(facts.completed_step_ids)]
    if remaining:
        return f"no work packages, and its runtime run has steps not completed ({', '.join(remaining)})"
    return None


def _work_package_lanes(repo_root: Path, slug: str) -> Mapping[str, str] | str:
    """Each work package's lane from the status read door, or why it could not be read."""
    from mission_runtime import StatusReadPathNotFound
    from specify_cli.status import StoreError, materialize_status, resolve_status_read

    # The status read door refuses a Mission whose status surface is gone (for example
    # ``CoordinationBranchDeleted``); that Mission cannot be read, so it counts as in flight.
    try:
        snapshot = materialize_status(resolve_status_read(repo_root, slug))
    except (OSError, ValueError, RuntimeError, StoreError, StatusReadPathNotFound) as exc:
        return f"its status cannot be read ({exc})"
    return {wp: _lane(state) for wp, state in snapshot.work_packages.items()}


def _lane(state: Mapping[str, Any]) -> str:
    lane = state.get("lane")
    return str(lane) if lane is not None else ""


def in_flight_stop_message(missions: Iterable[InFlightMission]) -> str:
    """The stop text: the Missions by name, and the two choices."""
    lines = [
        f"{UPGRADE_IN_FLIGHT_MISSIONS}: these Missions have outstanding work and record no Mission Type definition; "
        "this release runs a Mission only from its recorded definition, so upgrading would strand them:",
    ]
    lines.extend(f"  - {mission.slug}: {mission.reason}" for mission in missions)
    lines.extend(
        [
            "This is an upgrade-safety check: approved, done and canceled work packages need no further work here. "
            "It does not judge whether a Mission was delivered.",
            "Nothing was changed. Choose one:",
            f"  spec-kitty upgrade --in-flight {_IN_FLIGHT_WAIT}      stop here; finish these Missions with the release that created them, then upgrade",
            f"  spec-kitty upgrade --in-flight {IN_FLIGHT_SALVAGE}   "
            "upgrade now; then continue each Mission with `spec-kitty mission-type record <mission> <definition>`",
        ]
    )
    return "\n".join(lines)


def in_flight_payload(missions: Iterable[InFlightMission], *, choice: str | None) -> dict[str, object]:
    """The ``--json`` fields describing the in-flight Missions and the choice made."""
    return {"in_flight_missions": [mission.to_json() for mission in missions], "in_flight_choice": choice}
