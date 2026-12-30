"""Supply a test project with Mission Type definitions, explicitly (FR-003, T008).

Core defines no Mission Type: a project runs a Mission only from a definition it
supplies in ``.kittify/mission-types/<id>/`` (or that its provider supplies), and
the Mission records that definition at create. Shared test fixtures that create
Missions therefore place definitions first, the way an operator would.

The definitions come from the Open Packs release :data:`OPEN_PACKS_RELEASE`
(commit :data:`OPEN_PACKS_SHA`), vendored unmodified (``git archive``) in pack
layout under ``tests/_support/fixtures/open_packs/<sha>/packs/<pack>/``: only the
packs' ``pack.yaml``, the pinned ``missions/<id>/`` and what those reference
(``lifecycles/``, ``guards/``, ``assets/``). No vendored file is edited; the
release itself declares ``requirement_kinds`` and work-package lifecycles.
Pinning is a test-fixture fact, not a Core runtime pin: Core fetches nothing.

:data:`PINNED_DEFINITIONS` holds one standalone definition directory per pinned
Mission Type, staged from its pack root through Core's public supply route
(``read_supply(<pack root>, staging, mission_type=<id>)``, what
``mission-type add <pack root> --mission-type <id>`` runs), so a staged copy
carries the lifecycle, guards and assets it references. The staged tree is
content-addressed (the vendored files plus the staging code) and built once per
checkout, in the gitignored ``.pytest_cache``.

research-inquiry (:data:`SPECIMEN_MISSION_TYPE`) is vendored but not staged: it
is the specimen the matrix harness (``tests/_support/specimen_matrix.py``)
supplies from :data:`SPECIMEN_PACK_ROOT`, and a Core that cannot record its
lifecycle refuses it at supply.
"""

from __future__ import annotations

import contextlib
import functools
import os
import shutil
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import RecordedLifecycle

#: The Open Packs release the vendored definitions were copied from.
OPEN_PACKS_RELEASE = "v0.7.0"
#: The commit :data:`OPEN_PACKS_RELEASE` names.
OPEN_PACKS_SHA = "cbff59814dbc7cf802ced43aad3039815357fea9"
#: The vendored packs, one directory per pack, in Open Packs' own layout.
PINNED_PACKS = Path(__file__).resolve().parent / "fixtures" / "open_packs" / OPEN_PACKS_SHA / "packs"
#: The pack each pinned Mission Type is taken from, at :data:`OPEN_PACKS_RELEASE`.
PINNED_PACK_OF: Mapping[str, str] = {
    "software-dev": "foundation",
    "plan": "foundation",
    "research": "planning-analysis",
    "documentation": "writing",
    "qa": "quality-assurance",
    "cave-dev": "cave-kitty",
}
#: The foundation-route Mission Types, which shared fixtures supply to a test project.
PINNED_MISSION_TYPES: tuple[str, ...] = ("software-dev", "research", "plan")
#: Every Mission Type staged from the pin, whatever pack holds it (FR-013's positive control).
ALL_PINNED_MISSION_TYPES: tuple[str, ...] = (*PINNED_MISSION_TYPES, "documentation", "qa", "cave-dev")
#: The specimen Mission Type the matrix harness supplies (research R-8); vendored, not staged.
SPECIMEN_MISSION_TYPE = "research-inquiry"
#: The pack root the specimen is supplied from (``mission-type add <root> --mission-type research-inquiry``).
SPECIMEN_PACK_ROOT = PINNED_PACKS / "analysis-research"
#: Where a project supplies its definitions (``runtime.next.mission_definition.SUPPLIED_DEFINITIONS_DIR``).
_SUPPLIED = Path(".kittify") / "mission-types"
#: Where the staged definitions are kept: gitignored, per checkout.
_STAGED_CACHE = Path(__file__).resolve().parents[2] / ".pytest_cache" / "spec-kitty-pinned-definitions"


def _staging_key() -> str:
    """A digest of what the staged tree is made from: the vendored packs and Core's staging code."""
    import runtime.next.lifecycle_definition as lifecycle_module
    import runtime.next.mission_definition as definition_module

    from kernel.content_digest import sha256_digest

    parts = [path.relative_to(PINNED_PACKS).as_posix().encode() + b"\0" + path.read_bytes() for path in sorted(PINNED_PACKS.rglob("*")) if path.is_file()]
    parts += [Path(str(module.__file__)).read_bytes() for module in (definition_module, lifecycle_module)]
    return sha256_digest(b"\0".join(parts)).removeprefix("sha256:")[:24]


@functools.cache
def pinned_definitions() -> Path:
    """Stage every pinned Mission Type from its pack root through ``read_supply``; return the directory holding them.

    Built in a scratch directory beside the cache and renamed into place, so a
    concurrent worker either finds the finished tree or builds its own and
    discards it. A pinned definition this Core refuses raises: the pin is wrong
    for this Core, and no fixture should run on a partial set.
    """
    from runtime.next.mission_definition import read_supply

    target = _STAGED_CACHE / _staging_key()
    if target.is_dir():
        return target
    _STAGED_CACHE.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=".staging-", dir=_STAGED_CACHE))
    try:
        built = scratch / "definitions"
        built.mkdir()
        for mission_type, pack in PINNED_PACK_OF.items():
            with tempfile.TemporaryDirectory(prefix=".type-", dir=scratch) as staging:
                (definition,) = read_supply(PINNED_PACKS / pack, Path(staging), mission_type=mission_type)
                assert definition.root is not None  # a staged definition is read from a directory
                os.rename(definition.root, built / mission_type)
        with contextlib.suppress(OSError):  # another worker published the same key first
            os.rename(built, target)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return target


def __getattr__(name: str) -> Path:
    """``PINNED_DEFINITIONS``: the staged definitions, one standalone directory per Mission Type id.

    Staged on first use, not at import: a module that imports only this module's
    helpers (the root conftest does) must not load Core's runtime with it.
    """
    if name == "PINNED_DEFINITIONS":
        return pinned_definitions()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


#: ``PINNED_DEFINITIONS`` is also exported, through the module ``__getattr__`` below.
__all__ = [
    "EVIDENCE_GUARDS",
    "ALL_PINNED_MISSION_TYPES",
    "OPEN_PACKS_RELEASE",
    "OPEN_PACKS_SHA",
    "PINNED_MISSION_TYPES",
    "PINNED_PACKS",
    "PINNED_PACK_OF",
    "SPECIMEN_MISSION_TYPE",
    "SPECIMEN_PACK_ROOT",
    "SWAPPED_NAMES",
    "pinned_as",
    "pinned_definitions",
    "record_mission_type",
    "record_renamed",
    "record_without_lifecycle",
    "record_without_path_conventions",
    "strip_lifecycle",
    "pinned_with_outputs",
    "supply_mission_types",
    "UNFAMILIAR_MISSION_TYPE",
    "write_definition",
    "write_unfamiliar_definition",
]


def supply_mission_types(project: Path, mission_types: Iterable[str] = ("software-dev",)) -> tuple[Path, ...]:
    """Place the staged pinned definitions of ``mission_types`` in ``project``'s supplied definitions.

    The copies were staged through Core's supply route (:data:`PINNED_DEFINITIONS`),
    so each carries its lifecycle, guards and assets. Idempotent: a definition
    already supplied is left as it is. Returns the supplied directories. An id the
    pin does not stage is a test bug.
    """
    supplied: list[Path] = []
    for mission_type in mission_types:
        source = pinned_definitions() / mission_type
        if not source.is_dir():
            raise ValueError(f"Open Packs {OPEN_PACKS_RELEASE} ({OPEN_PACKS_SHA[:12]}) stages no {mission_type!r} definition")
        target = project / _SUPPLIED / mission_type
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, target)
        supplied.append(target)
    return tuple(supplied)


def write_definition(directory: Path, mission_type: str, step_ids: Iterable[str], *, work_packages: bool = False) -> Path:
    """Write a minimal definition of ``mission_type`` whose steps run in ``step_ids`` order.

    Each step carries a one-line prompt and nothing else; returns ``directory``. A definition
    without a ``work_package_lifecycle`` has no Work Packages, whatever its steps are called
    (FR-005). ``work_packages`` authors one: the foundation ``work-package`` lifecycle (with its
    guards), the requirement kinds its Work Packages refer to, and, on each step the pinned
    software-dev authors moves for, those moves and its ``completes_when``.
    """
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "steps").mkdir(exist_ok=True)
    step_ids = tuple(step_ids)
    data: dict[str, object] = {"schema_version": "1.0", "id": mission_type, "title": mission_type}
    authored: dict[str, dict[str, object]] = {}
    if work_packages:
        source = pinned_definitions() / "software-dev"
        pinned = yaml.safe_load((source / "software-dev.mission-type.yaml").read_text(encoding="utf-8"))
        data["work_package_lifecycle"] = pinned["work_package_lifecycle"]
        data["requirement_kinds"] = pinned["requirement_kinds"]
        authored = {step["id"]: step for step in pinned["steps"]}
        for owned in ("lifecycles", "guards"):
            shutil.copytree(source / owned, directory / owned, dirs_exist_ok=True)
    steps: list[dict[str, object]] = []
    for step_id in step_ids:
        (directory / "steps" / f"{step_id}.md").write_text(f"# {step_id}\n\nDo the {step_id} step.\n", encoding="utf-8")
        step: dict[str, object] = {"id": step_id, "title": step_id, "prompt_path": f"steps/{step_id}.md"}
        for key in _STEP_LIFECYCLE_KEYS:
            if key in authored.get(step_id, {}):
                step[key] = authored[step_id][key]
        steps.append(step)
    data["steps"] = steps
    (directory / f"{mission_type}.mission-type.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return directory


def record_mission_type(feature_dir: Path, mission_type: str = "software-dev", *, source: Path | None = None) -> None:
    """Record a definition in ``feature_dir`` the way ``agent mission create`` does.

    ``source`` is a definition directory; by default the pinned copy of ``mission_type``.
    """
    from runtime.next.mission_definition import freeze_definition, load_mission_definition

    # The provenance ``agent mission create`` records for a project-supplied definition (#8334).
    provenance = {"source": "project", "location": f".kittify/mission-types/{mission_type}"}
    freeze_definition(load_mission_definition(source or pinned_definitions() / mission_type), feature_dir, provenance)


#: The two guards of the foundation lifecycle that judge a hand-off or an approval on evidence outside the
#: move itself: a committed change in the work window, and the recorded actors. A fixture whose subject is
#: neither records its definition without them; ``tests/status/test_review_guards_at_the_move.py`` and
#: ``tests/status/guards/`` hold the guards themselves.
EVIDENCE_GUARDS = ("implementation-ready", "review-independent")


@functools.cache
def foundation_lifecycle(*, without: tuple[str, ...] = ()) -> RecordedLifecycle:
    """The foundation ``work-package`` lifecycle, as the pinned software-dev records it, less the guards *without* names.

    For tests that decide a move under a Mission's lifecycle without recording a
    Mission: Core holds no lifecycle of its own (FR-005).
    """
    import tempfile

    from runtime.next.mission_definition import load_mission_definition

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        source = Path(staging) / "software-dev"
        shutil.copytree(pinned_definitions() / "software-dev", source)
        lifecycle = load_mission_definition(without_guards(source, without)).lifecycle
    assert lifecycle is not None, "the pinned software-dev authors the foundation work-package lifecycle"
    return lifecycle


def ensure_recorded_lifecycle(feature_dir: Path, mission_type: str = "software-dev") -> None:
    """Record the pinned ``mission_type`` in ``feature_dir``, less its :data:`EVIDENCE_GUARDS`, unless it already records a definition.

    A Mission's Work Package moves are decided by the lifecycle its recorded definition
    authors, and one that records none has no Work Packages (FR-005). A fixture that moves
    Work Packages therefore records one; the pinned software-dev authors the foundation
    ``work-package`` lifecycle. The status history such a fixture writes by hand carries no work
    window and no reviewer role, the facts the two evidence guards judge, so they are left
    out. ``implementation-ready`` also carries the completed-subtasks check, so a test about
    that check, or about either guard, records the whole definition (:func:`record_mission_type`).
    """
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME

    if not (feature_dir / FROZEN_DEFINITION_DIRNAME).is_dir():
        feature_dir.mkdir(parents=True, exist_ok=True)
        record_mission_type(feature_dir, mission_type, source=_definition_without_evidence_guards(mission_type))


@functools.cache
def _definition_without_evidence_guards(mission_type: str) -> Path:
    """The staged pinned ``mission_type`` less :data:`EVIDENCE_GUARDS`, built once per process."""
    import atexit
    import tempfile

    staging = Path(tempfile.mkdtemp(prefix="definition-"))
    atexit.register(shutil.rmtree, staging, ignore_errors=True)
    source = staging / mission_type
    shutil.copytree(pinned_definitions() / mission_type, source)
    return without_guards(source, EVIDENCE_GUARDS, mission_type)


def record_with_edges(feature_dir: Path, *edges: tuple[str, str]) -> None:
    """Record the software-dev that :func:`ensure_recorded_lifecycle` records, with ``edges`` added, unguarded, to its lifecycle.

    For a guarantee that needs a move the foundation does not declare (force opens no edge,
    FR-009). A state an added edge leaves is no longer terminal, as the lifecycle requires.
    """
    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        definition = Path(staging) / "software-dev"
        shutil.copytree(_definition_without_evidence_guards("software-dev"), definition)
        (path,) = (definition / "lifecycles").glob("*.lifecycle.yaml")
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        data["transitions"].extend({"from": source, "to": target} for source, target in edges)
        for state in data["states"]:
            if state["id"] in {source for source, _target in edges}:
                state.pop("terminal", None)
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        record_mission_type(feature_dir, source=definition)


def record_dependency_states(feature_dir: Path, *satisfied_by: str) -> None:
    """Record the software-dev that :func:`ensure_recorded_lifecycle` records, its ``dependency-ready`` guard naming only *satisfied_by*."""
    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        definition = Path(staging) / "software-dev"
        shutil.copytree(_definition_without_evidence_guards("software-dev"), definition)
        (path,) = (definition / "lifecycles").glob("*.lifecycle.yaml")
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for transition in data["transitions"]:
            for entry in transition.get("guard", ()):
                if entry["ref"] == "dependency-ready":
                    entry["config"] = {"satisfied_by": list(satisfied_by)}
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        record_mission_type(feature_dir, source=definition)


#: Foundation states under one another's names: what is accepted is called ``blocked``, what landed ``approved``,
#: what is kept out of the landing ``done``, and what is on hold ``canceled``. Core still limits a lifecycle to its
#: own state names, so a permutation is the furthest a name can be from what the state means.
SWAPPED_NAMES: Mapping[str, str] = {"approved": "blocked", "done": "approved", "canceled": "done", "blocked": "canceled"}


def record_renamed(feature_dir: Path, names: Mapping[str, str] = SWAPPED_NAMES, *, declares_exclusion: bool = True, evidence_guards: bool = False) -> None:
    """Record the software-dev that :func:`ensure_recorded_lifecycle` records, its lifecycle states renamed by ``names``.

    The declarations stay on the states they are about: only the names move, in the lifecycle, its guards'
    configuration and the steps that refer to it. Without ``declares_exclusion`` no state says
    ``incorporation: excluded``, as in a definition older than the field. With ``evidence_guards`` the
    pinned definition's :data:`EVIDENCE_GUARDS` stay.
    """

    def renamed(value: object) -> object:
        if isinstance(value, dict):
            return {key: renamed(item) for key, item in value.items()}
        if isinstance(value, list):
            return [renamed(item) for item in value]
        return names.get(value, value) if isinstance(value, str) else value

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        definition = Path(staging) / "software-dev"
        shutil.copytree(pinned_definitions() / "software-dev" if evidence_guards else _definition_without_evidence_guards("software-dev"), definition)
        for path in (*(definition / "lifecycles").glob("*.lifecycle.yaml"), definition / "software-dev.mission-type.yaml"):
            data = renamed(yaml.safe_load(path.read_text(encoding="utf-8")))
            assert isinstance(data, dict)
            for state in () if declares_exclusion else data.get("states", ()):
                state.pop("incorporation", None)
            path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        record_mission_type(feature_dir, source=definition)


def record_without_land(feature_dir: Path) -> None:
    """Record, in place of any earlier record, the software-dev that :func:`ensure_recorded_lifecycle` records, with no ``land`` declared.

    For a guarantee about a ``done`` move a command makes itself: where the lifecycle declares
    ``land`` on that move, only ``consolidate`` makes it (#8538).
    """
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        definition = Path(staging) / "software-dev"
        shutil.copytree(_definition_without_evidence_guards("software-dev"), definition)
        (path,) = (definition / "lifecycles").glob("*.lifecycle.yaml")
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for transition in data["transitions"]:
            if transition.get("on_transition") == [{"executor_action": "land"}]:
                del transition["on_transition"]
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        shutil.rmtree(feature_dir / FROZEN_DEFINITION_DIRNAME, ignore_errors=True)
        record_mission_type(feature_dir, source=definition)


def pinned_with_outputs(directory: Path, mission_type: str, optional: Iterable[str], *, deliverables: str | None = None) -> Path:
    """Copy the pinned ``mission_type`` into ``directory`` and declare ``optional`` as mission-level artifacts.

    For tests whose subject is how a declared artifact is treated (for example
    ``contracts/`` resolved on the Mission's surface). A pattern the pinned definition
    already declares is not declared again (Open Packs v0.6.0's software-dev declares
    ``contracts/`` as a non-blocking evidence output, open-kitty/open-packs#436).

    *deliverables* also declares ``path_conventions.deliverables``, which the pinned
    definitions no longer do: a deliverable the recorded definition declares blocks
    strict acceptance while it is missing. Returns ``directory``.
    """
    shutil.copytree(pinned_definitions() / mission_type, directory)
    path = directory / f"{mission_type}.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    outputs = data.setdefault("expected_output_artifacts", [])
    declared = {str(output.get("path_pattern", "")) for output in outputs}
    for pattern in optional:
        if pattern in declared:
            continue
        key = pattern.strip("/").replace("/", "-")
        outputs.append({"artifact_key": f"evidence.{key}", "artifact_class": "evidence", "path_pattern": pattern, "blocking": False})
    if deliverables is not None:
        data.setdefault("path_conventions", {})["deliverables"] = deliverables
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return directory


def with_blocking_outputs(directory: Path, step_id: str, *patterns: str) -> Path:
    """Declare ``patterns`` blocking outputs of ``step_id`` in the definition under ``directory``; returns ``directory``."""
    path = next(directory.glob("*.mission-type.yaml"))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    step = next(step for step in data["steps"] if step["id"] == step_id)
    step.setdefault("expected_output_artifacts", []).extend(
        {"artifact_key": f"output.{step_id}.{index}", "artifact_class": "output", "path_pattern": pattern, "blocking": True}
        for index, pattern in enumerate(patterns)
    )
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return directory


def pinned_with_analysis_report(directory: Path) -> Path:
    """Copy the pinned software-dev into ``directory`` with ``analyze`` declaring ``analysis-report.md`` blocking.

    What open-kitty/open-packs#575 declares; the pinned release predates it, and Core checks
    the report only where a step declares it.
    """
    shutil.copytree(pinned_definitions() / "software-dev", directory)
    return with_blocking_outputs(directory, "analyze", "analysis-report.md")


def pinned_with_work_packages(directory: Path, mission_type: str) -> Path:
    """Copy the pinned ``mission_type`` into ``directory`` with the foundation work-package lifecycle added.

    For a Mission Type that has Work Packages and is not software-dev: the pinned ones other
    than software-dev declare no lifecycle, so their Missions have none (FR-005).
    Returns ``directory``.
    """
    shutil.copytree(pinned_definitions() / mission_type, directory)
    return with_work_packages(directory)


def with_work_packages(directory: Path) -> Path:
    """Declare the foundation work-package lifecycle in the definition at ``directory``; returns ``directory``."""
    source = pinned_definitions() / "software-dev"
    pinned = yaml.safe_load((source / "software-dev.mission-type.yaml").read_text(encoding="utf-8"))
    (path,) = directory.glob("*.mission-type.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["work_package_lifecycle"] = pinned["work_package_lifecycle"]
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    for owned in ("lifecycles", "guards"):
        shutil.copytree(source / owned, directory / owned, dirs_exist_ok=True)
    return directory


def pinned_as(directory: Path, mission_type: str, *, as_id: str, drop: Iterable[str] = ()) -> Path:
    """Copy the pinned ``mission_type`` into ``directory`` as the type ``as_id``, without the steps in ``drop``.

    For FR-014 tests: a capability follows the steps a definition declares, so a new
    id declaring the same steps must behave the same, and the same id without them
    must not. Returns ``directory``.
    """
    dropped = set(drop)
    shutil.copytree(pinned_definitions() / mission_type, directory)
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


def record_without_path_conventions(feature_dir: Path, mission_type: str = "software-dev", *, dropped_guards: Iterable[str] = ()) -> None:
    """Record the pinned ``mission_type`` in ``feature_dir`` with its ``path_conventions`` removed.

    For fixtures whose subject is not path conventions and whose repository lays out
    no ``src/``, ``tests/`` or ``contracts/``: the Mission still records a real
    definition (acceptance refuses one without), and the layout checks the fixture
    does not model stay out of its verdict. ``dropped_guards`` also removes those guards
    from its lifecycle (:func:`without_guards`).
    """
    import tempfile

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        source = Path(staging) / mission_type
        shutil.copytree(pinned_definitions() / mission_type, source)
        path = source / f"{mission_type}.mission-type.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        data.pop("path_conventions", None)
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        if dropped_guards:
            without_guards(source, dropped_guards, mission_type)
        record_mission_type(feature_dir, mission_type, source=source)


#: The keys a step declares Work Package moves with; meaningless without a lifecycle.
_STEP_LIFECYCLE_KEYS = ("work_package_moves", "completes_when")


def strip_lifecycle(directory: Path, mission_type: str = "software-dev") -> Path:
    """Remove ``directory``'s work-package lifecycle declaration, in place; returns ``directory``.

    What is left has no ``work_package_lifecycle``, no step ``work_package_moves`` or
    ``completes_when``, and no ``lifecycles/`` or ``guards/``: a definition whose Mission
    has no Work Packages, whatever its steps are called (FR-005).
    """
    path = directory / f"{mission_type}.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data.pop("work_package_lifecycle", None)
    for step in (*data.get("steps", []), *data.get("on_demand_steps", [])):
        for key in _STEP_LIFECYCLE_KEYS:
            step.pop(key, None)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    for owned in ("lifecycles", "guards", "assets"):
        shutil.rmtree(directory / owned, ignore_errors=True)
    return directory


def record_without_lifecycle(feature_dir: Path, mission_type: str = "software-dev") -> None:
    """Record the pinned ``mission_type`` in ``feature_dir`` without its lifecycle (:func:`strip_lifecycle`).

    Such a Mission has no Work Packages (FR-005).
    """
    import tempfile

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        source = Path(staging) / mission_type
        shutil.copytree(pinned_definitions() / mission_type, source)
        record_mission_type(feature_dir, mission_type, source=strip_lifecycle(source, mission_type))


def without_guards(directory: Path, guards: Iterable[str], mission_type: str = "software-dev") -> Path:
    """Remove *guards* from ``directory``'s work-package lifecycle, in place; returns ``directory``.

    What is left is the definition as an earlier Open Packs release recorded it, before those
    guards were declared (v0.5.0 named neither ``review-independent`` nor ``implementation-ready``
    on its approving edges): the interim checks FR-025 keeps for such a Mission are tested on it.
    """
    dropped = frozenset(guards)
    for path in (directory / "lifecycles").glob("*.lifecycle.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for transition in data.get("transitions", []):
            kept = [entry for entry in transition.get("guard", []) if entry.get("ref") not in dropped]
            if kept:
                transition["guard"] = kept
            else:
                transition.pop("guard", None)
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    for guard in dropped:
        (directory / "guards" / f"{guard}.guard.yaml").unlink(missing_ok=True)
    return directory


def record_without_guards(feature_dir: Path, guards: Iterable[str], mission_type: str = "software-dev") -> None:
    """Record the pinned ``mission_type`` in ``feature_dir`` with *guards* removed from its lifecycle (:func:`without_guards`)."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="definition-") as staging:
        source = Path(staging) / mission_type
        shutil.copytree(pinned_definitions() / mission_type, source)
        record_mission_type(feature_dir, mission_type, source=without_guards(source, guards, mission_type))
