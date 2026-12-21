"""Unfinished Missions that recorded no definition: ``upgrade`` names them and stops (FR-009).

Core 4.0.0 runs a Mission only from the definition recorded in it at create
(ADR-0007 I-1). A Mission an earlier release created carries no recorded
definition: once it is *finished* (its landing is recorded, or every work package
is ``done`` or ``canceled``) nothing needs one, and its history stays readable;
while it is *unfinished* it cannot be continued by this release. Such a Mission is
*in flight*, and an upgrade from an earlier release would strand it.

So a writing ``upgrade`` from a release before 4.0.0 stops while in-flight Missions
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

Scope limit: the Missions found are those the repository root checkout lists
(``kitty-specs/``, plus a default Mission's topic branch where a checkout holds
it). A Mission that lives only on a branch no checkout holds is not seen.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

__all__ = [
    "IN_FLIGHT_CHOICES",
    "IN_FLIGHT_SALVAGE",
    "IN_FLIGHT_WAIT",
    "RECORDED_DEFINITION_RELEASE",
    "UPGRADE_IN_FLIGHT_MISSIONS",
    "InFlightMission",
    "find_in_flight_missions",
    "in_flight_payload",
    "in_flight_stop_message",
    "stop_applies",
]

#: Refusal code of a writing ``upgrade`` that would strand in-flight Missions (NFR-003).
UPGRADE_IN_FLIGHT_MISSIONS = "UPGRADE_IN_FLIGHT_MISSIONS"

#: ``--in-flight wait``: stop and change nothing.
IN_FLIGHT_WAIT = "wait"
#: ``--in-flight salvage``: upgrade, then record a supplied definition per Mission.
IN_FLIGHT_SALVAGE = "salvage"
IN_FLIGHT_CHOICES: tuple[str, ...] = (IN_FLIGHT_WAIT, IN_FLIGHT_SALVAGE)

#: The first release that runs a Mission only from its recorded definition. A project
#: recorded at this version or later was already upgraded past the change, so the
#: earlier release that could finish its in-flight work is no longer the project's.
RECORDED_DEFINITION_RELEASE = Version("4.0.0")

_TERMINAL_LANES = frozenset({"done", "canceled"})


@dataclass(frozen=True)
class InFlightMission:
    """An unfinished Mission with no recorded definition, and why it is unfinished."""

    slug: str
    reason: str

    def to_json(self) -> dict[str, str]:
        return {"mission": self.slug, "reason": self.reason}


def stop_applies(current_version: str, target_version: str) -> bool:
    """Whether an upgrade from ``current_version`` to ``target_version`` crosses into recorded-definition-only execution.

    It crosses when the project is recorded below 4.0.0 and the run's target is 4.0.0 or
    later. An unparseable or unknown current version is treated as an earlier release,
    and an unparseable target as reaching it (the safe direction: the operator is asked
    rather than the work stranded).
    """
    return _below_release(current_version) and not _below_release(target_version)


def _below_release(version: str) -> bool:
    try:
        return Version(version) < RECORDED_DEFINITION_RELEASE
    except InvalidVersion:
        return version == "unknown" or not version


def find_in_flight_missions(repo_root: Path) -> tuple[InFlightMission, ...]:
    """The in-flight Missions of ``repo_root``, in slug order."""
    from specify_cli.context.mission_resolver import list_missions_for_selection

    found: list[InFlightMission] = []
    for listing in list_missions_for_selection(repo_root):
        primary_dir = _primary_dir(repo_root, listing.mission_slug)
        if _records_definition(primary_dir):
            continue
        reason = _unfinished_reason(repo_root, listing.mission_slug, primary_dir)
        if reason is not None:
            found.append(InFlightMission(listing.mission_slug, reason))
    return tuple(found)


def _primary_dir(repo_root: Path, slug: str) -> Path:
    """The directory holding ``slug``'s ``meta.json`` (a default Mission's topic-branch copy before it lands)."""
    from specify_cli.core.paths import MissionMetaReadError
    from specify_cli.status.read_surface import resolve_primary_partition_dir

    try:
        held = resolve_primary_partition_dir(repo_root, slug)
    except (MissionMetaReadError, OSError, ValueError):
        held = None
    return held if held is not None else repo_root / "kitty-specs" / slug


def _records_definition(primary_dir: Path) -> bool:
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME

    return (primary_dir / FROZEN_DEFINITION_DIRNAME).is_dir()


def _unfinished_reason(repo_root: Path, slug: str, primary_dir: Path) -> str | None:
    """``None`` for a finished Mission, else why it is unfinished."""
    from mission_runtime.landing import mission_has_landed

    if mission_has_landed(primary_dir):
        return None
    lanes = _work_package_lanes(repo_root, slug)
    if isinstance(lanes, str):
        return lanes
    if not lanes:
        return "no work packages, and its landing is not recorded"
    open_wps = sorted(wp for wp, lane in lanes.items() if lane not in _TERMINAL_LANES)
    if not open_wps:
        return None
    return f"{len(open_wps)} of {len(lanes)} work packages not done or canceled ({', '.join(open_wps)})"


def _work_package_lanes(repo_root: Path, slug: str) -> Mapping[str, str] | str:
    """Each work package's lane from the status read door, or why it could not be read."""
    from specify_cli.status.read_surface import materialize_status, resolve_status_read
    from specify_cli.status.store import StoreError

    try:
        snapshot = materialize_status(resolve_status_read(repo_root, slug))
    except (OSError, ValueError, RuntimeError, StoreError) as exc:
        return f"its status cannot be read ({exc})"
    return {wp: _lane(state) for wp, state in snapshot.work_packages.items()}


def _lane(state: Mapping[str, Any]) -> str:
    lane = state.get("lane")
    return str(lane) if lane is not None else ""


def in_flight_stop_message(missions: Iterable[InFlightMission]) -> str:
    """The stop text: the Missions by name, and the two choices."""
    lines = [
        f"{UPGRADE_IN_FLIGHT_MISSIONS}: these Missions are unfinished and record no Mission Type definition; "
        "this release runs a Mission only from its recorded definition, so upgrading would strand them:",
    ]
    lines.extend(f"  - {mission.slug}: {mission.reason}" for mission in missions)
    lines.extend(
        [
            "Nothing was changed. Choose one:",
            f"  spec-kitty upgrade --in-flight {IN_FLIGHT_WAIT}      stop here; finish these Missions with the release that created them, then upgrade",
            f"  spec-kitty upgrade --in-flight {IN_FLIGHT_SALVAGE}   "
            "upgrade now; then continue each Mission with `spec-kitty mission-type record <mission> <definition>`",
        ]
    )
    return "\n".join(lines)


def in_flight_payload(missions: Iterable[InFlightMission], *, choice: str | None) -> dict[str, object]:
    """The ``--json`` fields describing the in-flight Missions and the choice made."""
    return {"in_flight_missions": [mission.to_json() for mission in missions], "in_flight_choice": choice}
