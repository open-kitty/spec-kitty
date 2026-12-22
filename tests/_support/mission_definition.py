"""Supply a test project with Mission Type definitions, explicitly (FR-003, T008).

Core defines no Mission Type: a project runs a Mission only from a definition it
supplies in ``.kittify/mission-types/<id>/`` (or that its provider supplies), and
the Mission records that definition at create. Shared test fixtures that create
Missions therefore place definitions first, the way an operator would.

The definitions are a pinned copy of every Mission Type Open Packs carries at
one revision (research R-07): ``packs/foundation/missions`` (software-dev,
research, plan), ``packs/writing/missions/documentation``, ``packs/qa/missions/qa``
and ``packs/cave-kitty/missions/cave-dev``. The revision is :data:`OPEN_PACKS_SHA`,
committed under ``tests/_support/fixtures/open_packs/<sha>/missions/<id>/``, one
directory per id. Pinning is a test-fixture fact, not a Core runtime pin: Core
fetches nothing.

One overlay on that revision: each ``<id>.mission-type.yaml`` also carries the
``requirement_kinds`` list Open Packs v0.3.0 (:data:`REQUIREMENT_KINDS_REVISION`)
declares for the same id, copied verbatim and appended (``plan`` declares none).
The pinned revision predates ``requirement_kinds``, and Core takes a Mission's
requirement kinds only from that declaration (#8389), so without it no fixture
Mission would have a requirement ID. Moving the pin to v0.3.0 or later retires
the overlay.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterable
from pathlib import Path

import yaml

#: The Open Packs revision the vendored definitions were copied from.
OPEN_PACKS_SHA = "138e91730d117bc327e4c5480bdf7327c2125193"
#: The Open Packs release whose ``requirement_kinds`` the vendored definitions carry (see the module docstring).
REQUIREMENT_KINDS_REVISION = "v0.3.0 (6b7b0b1bc4b39789d4b8057c716030d70adfa24a)"
#: The vendored definitions, one directory per Mission Type id.
PINNED_DEFINITIONS = Path(__file__).resolve().parent / "fixtures" / "open_packs" / OPEN_PACKS_SHA / "missions"
#: The foundation Mission Types, which shared fixtures supply to a test project.
PINNED_MISSION_TYPES: tuple[str, ...] = ("software-dev", "research", "plan")
#: Every Mission Type the pinned revision carries, whatever pack holds it (FR-013's positive control).
ALL_PINNED_MISSION_TYPES: tuple[str, ...] = (*PINNED_MISSION_TYPES, "documentation", "qa", "cave-dev")
#: Where a project supplies its definitions (``runtime.next.mission_definition.SUPPLIED_DEFINITIONS_DIR``).
_SUPPLIED = Path(".kittify") / "mission-types"

__all__ = [
    "ALL_PINNED_MISSION_TYPES",
    "REQUIREMENT_KINDS_REVISION",
    "OPEN_PACKS_SHA",
    "PINNED_DEFINITIONS",
    "PINNED_MISSION_TYPES",
    "pinned_as",
    "record_mission_type",
    "record_without_path_conventions",
    "pinned_with_outputs",
    "supply_mission_types",
    "UNFAMILIAR_MISSION_TYPE",
    "write_definition",
    "write_unfamiliar_definition",
]


def supply_mission_types(project: Path, mission_types: Iterable[str] = ("software-dev",)) -> tuple[Path, ...]:
    """Copy the pinned definitions of ``mission_types`` into ``project``'s supplied definitions.

    Idempotent: a definition already supplied is left as it is. Returns the
    supplied directories. An id the pinned revision does not carry is a test bug.
    """
    supplied: list[Path] = []
    for mission_type in mission_types:
        source = PINNED_DEFINITIONS / mission_type
        if not source.is_dir():
            raise ValueError(f"Open Packs {OPEN_PACKS_SHA[:12]} carries no {mission_type!r} definition")
        target = project / _SUPPLIED / mission_type
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, target)
        supplied.append(target)
    return tuple(supplied)


def write_definition(directory: Path, mission_type: str, step_ids: Iterable[str]) -> Path:
    """Write a minimal definition of ``mission_type`` whose steps run in ``step_ids`` order.

    Each step carries a one-line prompt and nothing else; returns ``directory``.
    """
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "steps").mkdir(exist_ok=True)
    lines = ["schema_version: '1.0'", f"id: {mission_type}", f"title: {mission_type}", "steps:"]
    for step_id in step_ids:
        (directory / "steps" / f"{step_id}.md").write_text(f"# {step_id}\n\nDo the {step_id} step.\n", encoding="utf-8")
        lines += [f"  - id: {step_id}", f"    title: {step_id}", f"    prompt_path: steps/{step_id}.md"]
    (directory / f"{mission_type}.mission-type.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return directory


def record_mission_type(feature_dir: Path, mission_type: str = "software-dev", *, source: Path | None = None) -> None:
    """Record a definition in ``feature_dir`` the way ``agent mission create`` does.

    ``source`` is a definition directory; by default the pinned copy of ``mission_type``.
    """
    from runtime.next.mission_definition import freeze_definition, load_mission_definition

    # The provenance ``agent mission create`` records for a project-supplied definition (#8334).
    provenance = {"source": "project", "location": f".kittify/mission-types/{mission_type}"}
    freeze_definition(load_mission_definition(source or PINNED_DEFINITIONS / mission_type), feature_dir, provenance)


def pinned_with_outputs(directory: Path, mission_type: str, optional: Iterable[str]) -> Path:
    """Copy the pinned ``mission_type`` into ``directory`` and declare ``optional`` as mission-level artifacts.

    For tests whose subject is how a declared artifact is treated (for example
    ``contracts/`` resolved on the Mission's surface): the base revision's packaged
    software-dev declared ``contracts/`` optional; the pinned Open Packs revision does
    not, so such a test declares the artifact it is about. Returns ``directory``.

    The gap is filed upstream as open-kitty/open-packs#436 (the pinned ``software-dev``
    definition declares no ``contracts/`` output). Once Core's pack pin moves past that
    fix, the tests using this helper switch to the real pinned definition
    (``supply_mission_types``) and this helper is removed.
    """
    shutil.copytree(PINNED_DEFINITIONS / mission_type, directory)
    path = directory / f"{mission_type}.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    outputs = data.setdefault("expected_output_artifacts", [])
    for pattern in optional:
        key = pattern.strip("/").replace("/", "-")
        outputs.append({"artifact_key": f"evidence.{key}", "artifact_class": "evidence", "path_pattern": pattern, "blocking": False})
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return directory


def pinned_as(directory: Path, mission_type: str, *, as_id: str, drop: Iterable[str] = ()) -> Path:
    """Copy the pinned ``mission_type`` into ``directory`` as the type ``as_id``, without the steps in ``drop``.

    For FR-014 tests: a capability follows the steps a definition declares, so a new
    id declaring the same steps must behave the same, and the same id without them
    must not. Returns ``directory``.
    """
    dropped = set(drop)
    shutil.copytree(PINNED_DEFINITIONS / mission_type, directory)
    source = directory / f"{mission_type}.mission-type.yaml"
    data = yaml.safe_load(source.read_text(encoding="utf-8"))
    data["id"] = as_id
    data["steps"] = [step for step in data["steps"] if step["id"] not in dropped]
    source.unlink()
    (directory / f"{as_id}.mission-type.yaml").write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return directory


#: The unfamiliar Mission Type: an id no Core rule names, with steps and outputs of its own.
UNFAMILIAR_MISSION_TYPE = "field-survey"

_UNFAMILIAR_SPEC_TEMPLATE = """\
# Survey Brief: [Survey name]

## Functional Requirements

- **FR-001**: [What the survey must establish]
"""

_UNFAMILIAR_PLAN_TEMPLATE = """\
# Survey Design: [Survey name]

## Sites

**Site Count**: [How many sites will be visited]
**Selection Rule**: [How sites are chosen]

## Instruments

| Instrument | Purpose |
|------------|---------|
| [Instrument name] | [What it measures] |
"""


def write_unfamiliar_definition(directory: Path) -> Path:
    """Write a contract-valid definition of :data:`UNFAMILIAR_MISSION_TYPE` into ``directory``.

    Not a renamed copy of an Open Packs definition: its own step ids (``brief``,
    ``design``, ``fieldwork``, ``report``), prompts, templates and declared outputs.
    ``design`` declares ``plan.md`` a blocking output scaffolded from its own
    template, so the plan judgement has a declared requirement to read. Returns
    ``directory``.
    """
    steps = directory / "steps"
    templates = directory / "templates"
    steps.mkdir(parents=True, exist_ok=True)
    templates.mkdir(parents=True, exist_ok=True)
    (templates / "brief.md").write_text(_UNFAMILIAR_SPEC_TEMPLATE, encoding="utf-8")
    (templates / "design.md").write_text(_UNFAMILIAR_PLAN_TEMPLATE, encoding="utf-8")
    outputs = {
        "brief": ("survey.brief", "spec.md", "templates/brief.md"),
        "design": ("survey.design", "plan.md", "templates/design.md"),
        "fieldwork": ("survey.observations", "observations.md", None),
        "report": ("survey.report", "report.md", None),
    }
    step_entries = []
    for step_id, (key, pattern, template) in outputs.items():
        (steps / f"{step_id}.prompt.md").write_text(f"# {step_id.title()}\n\nCarry out the survey's {step_id} step.\n", encoding="utf-8")
        artifact: dict[str, object] = {"artifact_key": key, "artifact_class": "output", "path_pattern": pattern, "blocking": True}
        if template is not None:
            artifact["template_path"] = template
        step_entries.append(
            {
                "id": step_id,
                "title": step_id.title(),
                "description": f"The survey's {step_id} step",
                "prompt_path": f"steps/{step_id}.prompt.md",
                "expected_output_artifacts": [artifact],
            }
        )
    data = {
        "schema_version": "1.0",
        "id": UNFAMILIAR_MISSION_TYPE,
        "title": "Field Survey",
        "description": "Plan, run and report a field survey",
        "steps": step_entries,
        # The requirement kind its spec template's rows use (#8389): Core knows no kind it does not declare.
        "requirement_kinds": [{"prefix": "FR", "term": "term:field-survey/survey-requirement", "coverage": "gated"}],
    }
    (directory / f"{UNFAMILIAR_MISSION_TYPE}.mission-type.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return directory


def record_without_path_conventions(feature_dir: Path, mission_type: str = "software-dev") -> None:
    """Record the pinned ``mission_type`` in ``feature_dir`` with its ``path_conventions`` removed.

    For fixtures whose subject is not path conventions and whose repository lays out
    no ``src/``, ``tests/`` or ``contracts/``: the Mission still records a real
    definition (acceptance refuses one without), and the layout checks the fixture
    does not model stay out of its verdict.
    """
    import tempfile

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        source = Path(staging) / mission_type
        shutil.copytree(PINNED_DEFINITIONS / mission_type, source)
        path = source / f"{mission_type}.mission-type.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        data.pop("path_conventions", None)
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        record_mission_type(feature_dir, mission_type, source=source)
