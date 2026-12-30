"""Test-only seeding of a Mission's work-package status: the one seed seam.

Tests that need work-package status to exist before the behaviour under test runs seed it here. The rows
are recorded with the real Events write service, because a test that seeds a status reads it back, and only
the services fold one (Operator ruling, 28 Dec 2026). The first seed of a test therefore replaces the
default stand-in ledger with the real pinned services for the rest of that test, in process and for CLI
children (:func:`tests._support.default_ledger.use_real_services`).

Entry points, by what the test holds:

* :func:`start_ledger` starts the ledger of a Mission that has no work-package status yet, as Mission create does.
* :func:`seed_status_events` / :func:`seed_status_event` take ``StatusEvent`` objects.
* :func:`seed_status_rows` takes raw rows in Core's vocabulary (``StatusEvent`` / ``InnerStateChanged`` dicts).

The service mints every ``event_id`` and serves the rows in the order they were recorded, not by ``at``. The
ledger is append-only: a fixture seeds its final rows once and never rewrites them.

A Mission directory whose ``meta.json`` names no ``mission_id`` gets one, as every Mission Core creates has.
A row names the Mission's recorded definition, or a fixture definition when none is recorded.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from ulid import ULID

from specify_cli.status.models import InnerStateChanged, StatusEvent
from tests._support.default_ledger import use_empty_services, use_real_services

__all__ = ["edit_status_rows", "replace_status_rows", "seed_status_event", "seed_status_events", "seed_status_rows", "start_ledger", "status_rows"]

_MAX_UNITS = 64


def start_ledger(feature_dir: Path) -> str:
    """Record ``MissionCreated`` with the real services: the Mission has a ledger and no work packages. Returns its ``mission_id``."""
    from specify_cli.status.mission_rows import MissionRowType, mission_row, record_mission_rows
    from specify_cli.status.row_definition import DefinitionMarkerKind, mission_row_definition

    use_real_services()
    mission_id = _mission_id(feature_dir)
    row = mission_row(
        MissionRowType.MISSION_CREATED,
        mission_id=mission_id,
        at="2026-01-01T00:00:00+00:00",
        definition=mission_row_definition(None, marker=DefinitionMarkerKind.UNGOVERNED),
        payload={
            "friendly_name": feature_dir.name,
            "mission_number": None,
            "mission_slug": feature_dir.name,
            "mission_type": "software-dev",
            "purpose_context": "A fixture Mission.",
            "purpose_tldr": "Fixture.",
            "target_branch": "main",
            "wp_count": 0,
        },
    )
    record_mission_rows(feature_dir, mission_id, [row], actor="fixture", idempotency_key=str(ULID()))
    return mission_id


def seed_status_events(feature_dir: Path, events: Iterable[StatusEvent | InnerStateChanged], *, record_definition: bool = True) -> None:
    """Record *events*, in order, in the Mission's ledger.

    A Mission with Work Package status has Work Packages, so it records the lifecycle its moves are decided by
    (FR-005): when ``feature_dir`` records no definition, the pinned software-dev is recorded first. A status
    surface inside a worktree (``.worktrees/``) records none: the definition is the PRIMARY Mission's.
    ``record_definition=False`` leaves a Mission as an earlier release did, with no recorded definition.
    """
    rows = list(events)
    if not rows:
        return
    use_real_services()
    if record_definition:
        _record_lifecycle_unless_worktree(feature_dir)
    mission_id = _mission_id(feature_dir)
    rows = _from_the_first_move(feature_dir, mission_id, rows)
    units: list[list[Any]] = []
    for row in rows:
        if isinstance(row, StatusEvent):
            units.append([row])
        elif units and len(units[-1]) == 1 and units[-1][0].wp_id == row.wp_id:
            units[-1].append(row)
        else:
            _record_units(feature_dir, mission_id, units)
            units = []
            _record_annotation(feature_dir, mission_id, row)
    _record_units(feature_dir, mission_id, units)


def _record_lifecycle_unless_worktree(feature_dir: Path) -> None:
    from tests._support.mission_definition import ensure_recorded_lifecycle

    if ".worktrees" not in feature_dir.parts:
        ensure_recorded_lifecycle(feature_dir)


def seed_status_event(feature_dir: Path, event: StatusEvent) -> None:
    """Record one *event* in the Mission's ledger."""
    seed_status_events(feature_dir, [event])


def seed_status_rows(feature_dir: Path, rows: Iterable[Mapping[str, Any]], *, record_definition: bool = True) -> None:
    """Record *rows*, each a ``StatusEvent`` or ``InnerStateChanged`` in dict form, in the Mission's ledger."""
    seed_status_events(feature_dir, [_event(row) for row in rows], record_definition=record_definition)


def status_rows(feature_dir: Path) -> list[dict[str, Any]]:
    """The Mission's recorded transitions and annotations in dict form, in the order the ledger received them."""
    from specify_cli.status.store import read_event_stream

    stream = read_event_stream(feature_dir)
    return [row.to_dict() for row in sorted((*stream.transitions, *stream.annotations), key=lambda row: str(row.event_id))]


def recorded_facts(feature_dir: Path, fact_type: str | None = None) -> list[dict[str, Any]]:
    """The operational facts the Mission's ledger serves, each ``{wp_id, at, actor, **payload}``, in record order."""
    from specify_cli.status.served_status import served_rows

    rows = [row for row in served_rows(feature_dir) if row["kind"] == "operational_fact"]
    facts = [{"wp_id": row["wp_id"], "at": row["at"], "actor": row["actor"], **row["payload"]} for row in rows]
    return [fact for fact in facts if fact_type in (None, fact["fact_type"])]


def replace_status_rows(feature_dir: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    """Give the test a new ledger that holds exactly *rows*; whatever it recorded before is gone, for every Mission.

    A ledger is append-only, so a fixture that needs a history recorded differently (an approval without its
    stamp, as an earlier release recorded it) records that history from the start.
    """
    use_real_services()
    use_empty_services()
    seed_status_rows(feature_dir, rows)


def edit_status_rows(feature_dir: Path, edit: Callable[[dict[str, Any]], dict[str, Any] | None]) -> None:
    """Record the Mission's history again with *edit* applied to each status row (``None`` keeps the row).

    The rows of its run (``next``'s progression) are recorded again as they were.
    """
    from runtime.next.progression_record import recorded_run_rows
    from specify_cli.status import MissionRowType, record_mission_events

    original = status_rows(feature_dir)
    edited = [edit(dict(row)) or row for row in original]
    if edited == original:
        return
    repo_root = feature_dir.parent.parent
    run = recorded_run_rows(repo_root, feature_dir.name, mission_id=_mission_id(feature_dir))
    replace_status_rows(feature_dir, edited)
    if run:
        record_mission_events(feature_dir, repo_root, [(MissionRowType(kind), payload) for kind, payload in run], actor="fixture")


#: What a fixture's row need not say (the service mints the event id; the mission slug is the Mission's own).
_ROW_DEFAULTS: Mapping[str, Any] = {
    "event_id": "minted by the service",
    "mission_slug": "",
    "from_lane": None,
    "at": "2026-01-01T00:00:00+00:00",
    "actor": "test",
    "force": False,
    "execution_mode": "worktree",
}


def _event(row: Mapping[str, Any]) -> StatusEvent | InnerStateChanged:
    row = {**row, "at": _utc(str(row["at"]))} if "at" in row else row
    if "delta" in row:
        return InnerStateChanged.from_dict(dict(row))
    if "wp_id" in row and "to_lane" in row:
        row = {**_ROW_DEFAULTS, **row}
        row["from_lane"] = row["from_lane"] or "genesis"  # a ledger serves the first move with no state before it
    return StatusEvent.from_dict(dict(row))


def _from_the_first_move(feature_dir: Path, mission_id: str, rows: list[Any]) -> list[Any]:
    """*rows*, with the move into its first state put before a work package's rows that start in the middle.

    A ledger holds every work package from its first move (``from_lane: null``); a fixture may state only the
    part of the history it is about.
    """
    from specify_cli.status.read_client import StatusReadRefused
    from specify_cli.status.ledger_services import read_seam

    try:
        held = {str(state.wp_id) for state in read_seam(feature_dir).mission_overview(mission_id).work_packages or ()}
    except StatusReadRefused:
        held = set()
    complete: list[Any] = []
    for row in rows:
        if isinstance(row, StatusEvent) and row.wp_id not in held and str(row.from_lane) != "genesis":
            complete.append(
                replace(
                    row,
                    from_lane="genesis",
                    to_lane=row.from_lane,
                    force=False,
                    reason=None,
                    evidence=None,
                    review_ref=None,
                    review_result=None,
                    policy_metadata=None,
                )
            )
        if isinstance(row, StatusEvent):
            held.add(row.wp_id)
        complete.append(row)
    return complete


def _utc(at: str) -> str:
    """*at* with the offset the contract writes (``+00:00``); fixtures often write ``Z``."""
    return at.removesuffix("Z") + "+00:00" if at.endswith("Z") else at


def _record_units(feature_dir: Path, mission_id: str, units: list[list[Any]]) -> None:
    from openkitty_events_mission_write_client import TransitionBatch

    from runtime.next.event_bridge import WorkPackageTransition
    from specify_cli.events.service_bridge import transition_unit
    from specify_cli.status.ledger_services import write_seam

    definition = _definition(feature_dir)
    sent = [
        transition_unit(
            WorkPackageTransition(
                write_location=feature_dir, rows=(replace(first, mission_id=mission_id, at=_utc(first.at)), *(replace(row, at=_utc(row.at)) for row in rest))
            ),
            definition=definition,
        )[1]
        for first, *rest in units
    ]
    for start in range(0, len(sent), _MAX_UNITS):
        write_seam(feature_dir).record_transition_batch(mission_id, TransitionBatch(units=sent[start : start + _MAX_UNITS]), idempotency_key=str(ULID()))


def _record_annotation(feature_dir: Path, mission_id: str, row: InnerStateChanged) -> None:
    from specify_cli.events.service_bridge import annotation_row
    from specify_cli.status.ledger_services import write_seam

    sent = annotation_row(replace(row, at=_utc(row.at)), mission_id=mission_id)
    if sent is not None:
        write_seam(feature_dir).record_annotation(mission_id, sent, idempotency_key=str(ULID()))


def _mission_id(feature_dir: Path) -> str:
    from specify_cli.status import mission_home

    path = mission_home(feature_dir, "meta.json") / "meta.json"
    if not path.exists():
        path = feature_dir / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"mission_slug": feature_dir.name}
    if not meta.get("mission_id"):
        meta["mission_id"] = str(ULID())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(meta["mission_id"])


def _definition(feature_dir: Path) -> Any:
    from openkitty_events_mission_write_client import DefinitionReference

    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, frozen_definition
    from specify_cli.status import mission_home, work_package_row_definition

    recorded = frozen_definition(mission_home(feature_dir, FROZEN_DEFINITION_DIRNAME))
    if recorded is not None and recorded.lifecycle is not None:
        return work_package_row_definition(recorded)
    return DefinitionReference(definition_ref="software-dev", lifecycle_id="software-dev", revision="sha256:" + "0" * 64)
