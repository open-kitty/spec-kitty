"""Requirement kinds as Mission Types declare them, for tests (#8389, Charter ADR-0092).

Core holds no requirement kind of its own: a Mission's kinds come only from the
``requirement_kinds`` its recorded definition declares. These are the
declarations of Open Packs v0.3.0's six Mission Types, read from the vendored
definitions (``tests/_support/mission_definition.py`` names the overlay that
carries them), plus one unfamiliar definition with prefixes no Open Packs type
uses, so a test can pass the kinds a real Mission would have.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from runtime.next.mission_definition import RequirementKind
from specify_cli.requirement_mapping.kinds import RequirementKinds

__all__ = [
    "CAVE_DEV_KINDS",
    "DOCUMENTATION_KINDS",
    "PLAN_KINDS",
    "QA_KINDS",
    "QUALIFICATION_SET",
    "RESEARCH_KINDS",
    "SOFTWARE_DEV_KINDS",
    "SOFTWARE_DEV_PREFIXES",
    "UNFAMILIAR_KINDS",
    "declare",
    "unfamiliar_definition",
    "with_requirement_kinds",
]


def declare(*kinds: tuple[str, str]) -> RequirementKinds:
    """Requirement kinds from ``(prefix, coverage)`` pairs, in declared order."""
    return RequirementKinds(tuple(RequirementKind(prefix=prefix, term=f"term:test/{prefix.lower()}", coverage=coverage) for prefix, coverage in kinds))


def _declared_by(mission_type: str) -> RequirementKinds:
    """The kinds the vendored definition of ``mission_type`` declares (Open Packs v0.3.0's list, verbatim)."""
    from tests._support.mission_definition import PINNED_DEFINITIONS

    data = yaml.safe_load((PINNED_DEFINITIONS / mission_type / f"{mission_type}.mission-type.yaml").read_text(encoding="utf-8"))
    return RequirementKinds(tuple(RequirementKind(**entry) for entry in data.get("requirement_kinds", [])))


SOFTWARE_DEV_KINDS = _declared_by("software-dev")
CAVE_DEV_KINDS = _declared_by("cave-dev")
QA_KINDS = _declared_by("qa")
RESEARCH_KINDS = _declared_by("research")
DOCUMENTATION_KINDS = _declared_by("documentation")
PLAN_KINDS = _declared_by("plan")
#: A definition Core has never seen, with prefixes of its own.
UNFAMILIAR_KINDS = declare(("RISK", "gated"), ("OBS", "reported"))

#: The software-dev prefix set, for tests of the grammar itself.
SOFTWARE_DEV_PREFIXES = SOFTWARE_DEV_KINDS.prefixes

#: Open Packs v0.3.0's six Mission Types plus the unfamiliar one, by id.
QUALIFICATION_SET: dict[str, RequirementKinds] = {
    "software-dev": SOFTWARE_DEV_KINDS,
    "cave-dev": CAVE_DEV_KINDS,
    "qa": QA_KINDS,
    "research": RESEARCH_KINDS,
    "documentation": DOCUMENTATION_KINDS,
    "plan": PLAN_KINDS,
    "field-survey": UNFAMILIAR_KINDS,
}


def with_requirement_kinds(directory: Path, kinds: RequirementKinds) -> Path:
    """Make the definition in ``directory`` declare exactly ``kinds`` (no key when it declares none)."""
    (path,) = directory.glob("*.mission-type.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data.pop("requirement_kinds", None)
    if not kinds.is_empty:
        data["requirement_kinds"] = kinds.as_payload()
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return directory


def unfamiliar_definition(directory: Path) -> Path:
    """The unfamiliar ``field-survey`` definition, declaring :data:`UNFAMILIAR_KINDS`."""
    from tests._support.mission_definition import write_unfamiliar_definition

    return with_requirement_kinds(write_unfamiliar_definition(directory), UNFAMILIAR_KINDS)
