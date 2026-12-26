"""Execution grants: the project's recorded permission for a pack's code to run (FR-007).

Execution of pack code is granted in the project, never conferred by where the pack
came from (Operator ruling, 25 Dec 2026, Decision Moment 01MAQ8GM7J4SYNS2RZWYRC04YZ;
Architect ruling, 21 Dec 2026, section 3). A Charter activation alone grants nothing,
and no grant is ever inferred from a definition's ``source``. There are two ways in:

* ``by: supply_flag``: ``mission-type add <path> --trust-assets`` or ``init
  --mission-type <path> --trust-assets`` grants the definition it supplies, at the
  digest it is supplied with. The grant is written into the supply record beside the
  definition (``.kittify/mission-types/<id>/provenance.yaml``).
* ``by: project_grant``: ``mission-type grant <pack> --revision <rev>`` records a grant
  for a Charter-served pack at one revision in :data:`GRANTS_FILE`. A Mission created
  afterwards from a definition that pack serves at that revision records it; a later
  revision is not covered.

A grant's revision is the definition's digest in ``sha256:<hex>`` form (what
``mission-type show <id>`` prints as ``revision`` under ``definition``): the
definition's files, its fetched assets included, so a grant covers exactly the code it
was given for. The Mission's copy records the grant in its ``provenance.yaml`` under
the record's fingerprint (:func:`runtime.next.mission_definition.recorded_digest`).
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from kernel.atomic import atomic_write
from kernel.clock import now_utc_iso
from runtime.next.mission_definition import EXECUTION_GRANT_KEY, MissionDefinitionError

if TYPE_CHECKING:
    from runtime.next.mission_definition import MissionDefinition

#: The project's grants for Charter-served packs, one file (tracked with the project).
GRANTS_FILE = Path(".kittify") / "execution-grants.yaml"
#: How a grant was given.
BY_SUPPLY_FLAG = "supply_flag"
BY_PROJECT_GRANT = "project_grant"
_REVISION = re.compile(r"(?:sha256:)?([0-9a-f]{64})")


class ExecutionGrantError(MissionDefinitionError):
    """A grant that cannot be recorded or read: the store is unreadable, or the request is malformed."""

    error_code = "EXECUTION_GRANT_INVALID"


class ExecutionGrantsUnreadableError(ExecutionGrantError):
    error_code = "EXECUTION_GRANTS_UNREADABLE"


@dataclass(frozen=True)
class ExecutionGrant:
    """The project's permission for the code of ``pack`` at ``revision`` to run."""

    pack: str
    revision: str
    by: str
    at: str
    actor: str
    reason: str | None = None

    def to_record(self) -> dict[str, Any]:
        """The grant as a Mission's copy records it (``execution_grant`` in ``provenance.yaml``)."""
        record: dict[str, Any] = {"granted": True, "scope": {"pack": self.pack, "revision": self.revision}, "by": self.by, "at": self.at, "actor": self.actor}
        if self.reason:
            record["reason"] = self.reason
        return record

    @classmethod
    def from_record(cls, record: object) -> ExecutionGrant | None:
        """The grant ``record`` states; ``None`` for no grant, ``granted: false`` or a malformed record."""
        if not isinstance(record, Mapping) or record.get("granted") is not True:
            return None
        scope = record.get("scope")
        if not isinstance(scope, Mapping):
            return None
        fields = (scope.get("pack"), scope.get("revision"), record.get("by"), record.get("at"), record.get("actor"))
        if not all(isinstance(value, str) and value for value in fields):
            return None
        if record.get("by") not in (BY_SUPPLY_FLAG, BY_PROJECT_GRANT):
            return None
        reason = record.get("reason")
        pack, revision, by, at, actor = (str(value) for value in fields)
        return cls(pack, revision, by, at, actor, reason if isinstance(reason, str) and reason else None)

    def covers(self, pack: str, revision: str) -> bool:
        return self.pack == pack and self.revision == revision


def definition_revision(definition: MissionDefinition) -> str:
    """The revision a grant names for ``definition``: its digest, ``sha256:<hex>``."""
    return f"sha256:{definition.digest}"


def normalise_revision(text: str) -> str:
    """``text`` as a grant's revision (``sha256:<64 hex>``; the bare hex is accepted). Refuses anything else."""
    match = _REVISION.fullmatch(text.strip().lower())
    if match is None:
        raise ExecutionGrantError(f"{text!r} is not a definition revision; give the sha256:<64 hex digits> `spec-kitty mission-type show <id>` prints")
    return f"sha256:{match.group(1)}"


def recorded_grant(definition: MissionDefinition) -> ExecutionGrant | None:
    """The execution grant recorded with ``definition`` (a Mission's copy or a supply), ``None`` when none is.

    Whether the grant still belongs to these bytes is settled where it is read: a Mission's
    copy is refused when its grant or files changed (``frozen_definition``), and a supply
    record counts only while its digest names the supplied files (``supplied_definition``).
    """
    return ExecutionGrant.from_record(definition.execution_grant)


def supply_record(*, trust_assets: bool, actor: str) -> Any:
    """What ``mission-type add`` / ``init --mission-type`` record beside each supplied definition.

    With ``--trust-assets``: a grant scoped to the definition's pack and digest
    (``by: supply_flag``). Without it: nothing, so the definition records no grant.
    """

    def record(definition: MissionDefinition, pack: str) -> Mapping[str, object]:
        if not trust_assets:
            return {}
        grant = ExecutionGrant(pack, definition_revision(definition), BY_SUPPLY_FLAG, now_utc_iso(), actor)
        return {EXECUTION_GRANT_KEY: grant.to_record()}

    return record


# -- the project's grants for Charter-served packs ---------------------------


def project_grants(project_root: Path) -> tuple[ExecutionGrant, ...]:
    """Every grant recorded in :data:`GRANTS_FILE`; none when it is absent. An unreadable file is refused by name."""
    path = project_root / GRANTS_FILE
    if not path.exists():
        return ()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ExecutionGrantsUnreadableError(f"{GRANTS_FILE.as_posix()} cannot be read ({exc}); no execution grant is read from it") from exc
    entries = data.get("grants") if isinstance(data, Mapping) else None
    if data is not None and not isinstance(entries, list):
        raise ExecutionGrantsUnreadableError(f"{GRANTS_FILE.as_posix()} holds no 'grants' list; no execution grant is read from it")
    grants: list[ExecutionGrant] = []
    for index, entry in enumerate(entries or []):
        grant = ExecutionGrant.from_record(entry)
        if grant is None or grant.by != BY_PROJECT_GRANT:
            raise ExecutionGrantsUnreadableError(f"{GRANTS_FILE.as_posix()}: grants[{index}] is not a project grant; no execution grant is read from it")
        grants.append(grant)
    return tuple(grants)


def record_project_grant(project_root: Path, pack: str, revision: str, *, actor: str, reason: str | None = None) -> ExecutionGrant:
    """Record a grant for ``pack`` at ``revision`` in :data:`GRANTS_FILE`; a repeat replaces the earlier one for that scope."""
    if not pack.strip():
        raise ExecutionGrantError("name the pack to grant")
    grant = ExecutionGrant(pack.strip(), normalise_revision(revision), BY_PROJECT_GRANT, now_utc_iso(), actor, (reason or "").strip() or None)
    kept = [existing for existing in project_grants(project_root) if not existing.covers(grant.pack, grant.revision)]
    document = {"grants": [item.to_record() for item in (*kept, grant)]}
    atomic_write(project_root / GRANTS_FILE, yaml.safe_dump(document, sort_keys=False), mkdir=True)
    return grant


def with_project_grant(project_root: Path, definition: MissionDefinition, pack: str) -> MissionDefinition:
    """``definition`` (served by Charter from ``pack``) with the project's grant for its revision, when one is recorded.

    Nothing else grants it: the activation that served it does not.
    """
    revision = definition_revision(definition)
    grant = next((item for item in project_grants(project_root) if item.covers(pack, revision)), None)
    return dataclasses.replace(definition, execution_grant=grant.to_record()) if grant is not None else definition
