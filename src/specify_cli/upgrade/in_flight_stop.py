"""``upgrade`` names the unfinished Missions that recorded no definition, and stops (FR-009).

Which Missions those are is decided by :mod:`specify_cli.missions.unfinished`. This
module holds what only a writing ``spec-kitty upgrade`` does with the answer.

A writing ``upgrade`` from a release before 4.0.0rc10 stops while in-flight Missions
exist (:data:`UPGRADE_IN_FLIGHT_MISSIONS`), names them, and changes nothing until
the operator chooses (``--in-flight``):

* ``wait``: stop now and change nothing; finish the work with the release that
  made the Missions, then upgrade;
* ``salvage``: upgrade anyway, then start each Mission again. A definition can still be recorded into the
  old one (``spec-kitty mission-type record``, FR-010), but it has no Events ledger, so planning,
  decisions and reopening stay refused.

A project whose earlier Missions are all finished upgrades without asking.
"""

from __future__ import annotations

from collections.abc import Iterable

from packaging.version import InvalidVersion, Version

from specify_cli.missions.unfinished import InFlightMission

__all__ = [
    "IN_FLIGHT_CHOICES",
    "IN_FLIGHT_SALVAGE",
    "UPGRADE_IN_FLIGHT_MISSIONS",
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


def in_flight_stop_message(missions: Iterable[InFlightMission]) -> str:
    """The stop text: the Missions by name, and the two choices."""
    lines = [
        f"{UPGRADE_IN_FLIGHT_MISSIONS}: these Missions have outstanding work and record no Mission Type definition; "
        "this release refuses to plan a Mission an earlier release made, to record its decisions or to reopen it, "
        "so upgrading would strand them:",
    ]
    lines.extend(f"  - {mission.slug}: {mission.reason}" for mission in missions)
    lines.extend(
        [
            "This is an upgrade-safety check: approved, done and canceled work packages need no further work here. "
            "It does not judge whether a Mission was delivered.",
            "Nothing was changed. Choose one:",
            f"  spec-kitty upgrade --in-flight {_IN_FLIGHT_WAIT}      stop here; finish these Missions with the "
            "release that made them (3.2.7 if you use the stable release), then upgrade",
            f"  spec-kitty upgrade --in-flight {IN_FLIGHT_SALVAGE}   upgrade now, then start these Missions again with `spec-kitty agent mission create`",
        ]
    )
    return "\n".join(lines)


def in_flight_payload(missions: Iterable[InFlightMission], *, choice: str | None) -> dict[str, object]:
    """The ``--json`` fields describing the in-flight Missions and the choice made."""
    return {"in_flight_missions": [mission.to_json() for mission in missions], "in_flight_choice": choice}
