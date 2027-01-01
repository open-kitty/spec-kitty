"""The executor's input: a Mission Type definition as Core requires it.

Core does not own Mission Type definitions (they are authored material, Open
Packs' to author and Charter's to offer and establish). Core owns what its
executor *requires* of a definition it is asked to run: an ordered set of steps,
what each expects and produces, who performs it, and the text the performer
receives. :class:`MissionDefinition` states that requirement.

The authored form is the packs contract's mission-type layout, one directory::

    <id>.mission-type.yaml
    steps/<step>.prompt.md, steps/<step>.guidelines.md
    templates/...
    lifecycles/<id>.lifecycle.yaml, guards/<id>.guard.yaml

:func:`load_mission_definition` reads exactly one such directory. It does no
discovery, no layering, no selection and no activation: what it is given is what
runs. Anything it cannot execute is refused with a named
:class:`MissionDefinitionError` code rather than skipped.

The reader is closed-world (FR-013): available means executed. A definition may
carry only the fields below; any other key, at the top level or on a step, is
refused with ``MISSION_DEFINITION_UNSUPPORTED_FIELD`` naming it, never ignored.
That includes the retired decision-input keys (``requires_inputs``,
``audit_steps``, ``raci``: ruling (c)).

* Executed, top level (:data:`DEFINITION_FIELDS`): ``schema_version``, ``id``,
  ``title``, ``description``, ``content``, ``steps``, ``on_demand_steps``,
  ``requires_substantive_spec``, ``path_conventions``,
  ``expected_output_artifacts`` (whose ``template_path`` entries name the templates)
  and ``work_package_lifecycle`` (``lifecycle`` and ``add_guards``, Charter
  ADR-0089): the Work Packages' lifecycle, read from the directory's own
  ``lifecycles/`` and ``guards/`` by :mod:`runtime.next.lifecycle_definition`, which
  also refuses by name what this Core cannot record or run
  (``GUARD_BUILTIN_UNKNOWN``, ``GUARD_ASSET_MALFORMED`` and the others it lists).
* Executed, per step (:data:`STEP_FIELDS`): ``id``, ``title``, ``description``,
  ``prompt_path``, ``guidelines_path``, ``role``, ``expected_input_artifacts``,
  ``expected_output_artifacts``, ``transitions``, ``work_package_moves`` (the edges
  of the lifecycle the step performs) and ``completes_when`` (the states every Work
  Package must stand in before the step is left). Both must name the lifecycle's
  edges and states.
* Executed, per transition (:data:`TRANSITION_FIELDS`): ``to``, ``event`` and
  ``guard``, the packs contract's Mission-level transition (Charter ADR-0050
  decision 8): a step is left for a declared step or the reserved ``end`` on a
  declared event, or on no event (the ``next`` the performer reports with a plain
  success; ``event: next`` states that same transition, Charter ADR-0050), behind
  its guards. A step that declares none goes to the next step in the list, and the
  last step to ``end``. A step transition may be guarded only by
  ``transition-context-complete`` or ``review-ref`` (``GUARD_NOT_APPLICABLE_TO_STEP``
  otherwise). Two transitions of one step on one event are a guard-selected branch
  and are read (#8524 removed the refusal of guards and of a repeated event); two
  *unguarded* transitions on one event are still refused, since no guard could ever
  choose between them. ``on_demand_steps`` declare no transitions (ADR-0050
  decision 11), and no step is named ``end``.
* Carried as written, per step (:data:`CARRIED_STEP_FIELDS`): ``substeps`` and
  ``model_tier`` (Charter ADR-0080's advisory cost tier, operator ruling 2026-12-24), kept
  as authored and not interpreted.
* Carried and checked, top level (:data:`CARRIED_DEFINITION_FIELDS`):
  ``requirement_kinds``, the requirement kinds the Mission Type declares (Charter
  ADR-0092), each with exactly ``prefix``, ``term`` and ``coverage``. The reader
  refuses an entry with another key, a prefix that is not 1 to 8 capital letters or
  repeats another's, or a coverage outside ``gated``, ``reported`` and ``untracked``.
  An absent list means the type declares none. They are the only requirement kinds
  Core knows (#8389): ``specify_cli.requirement_mapping.kinds.RequirementKinds``
  reads them from the Mission's recorded definition.
* Executed, per expected input or output artifact entry (:data:`ARTIFACT_FIELDS`):
  ``artifact_key``, ``path_pattern``, ``blocking``, ``artifact_class`` and
  ``template_path``.

Files in the directory that the definition does not name are not read, so a
provenance record beside a recorded definition (#8334's ``provenance.yaml``) is
accepted as it is. The capabilities the executor needs come only from what the
definition declares (FR-014): :meth:`MissionDefinition.code_producing` from the
steps that iterate work packages, ``requires_substantive_spec`` as declared.

A project receives definitions only by explicit supply (FR-004, D-1a):
:func:`supply_definitions` reads a directory or a ``.tar.gz`` / ``.zip`` archive
the operator names (:func:`read_supply`), validates every definition in it, and
moves it into ``.kittify/mission-types/<id>/``. A pack root may be named with the
Mission Type to take from it (plan D9): its ``missions/<id>/`` is staged with the
lifecycle and guards it references, from the pack's own ``lifecycles/`` and
``guards/``, so the supplied copy is self-contained. There is no default source, no
fetching, and an id already supplied is refused, never overwritten (FR-005).
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import zipfile
import zlib
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import IO, TYPE_CHECKING, Any

import yaml

from kernel.requirement_kind_vocabulary import REQUIREMENT_KIND_COVERAGES as _KIND_COVERAGES
from kernel.content_digest import sha256_digest
from kernel.requirement_kind_vocabulary import REQUIREMENT_PREFIX_PATTERN
from kernel.tree_removal import remove_tool_owned_tree

from runtime.next._internal_runtime.schema import (
    DEFAULT_EVENT,
    END,
    MissionMeta,
    MissionRuntimeError,
    MissionTemplate,
    PromptStep,
    PromptTransition,
    PromptTransitionGuard,
    effective_transitions,
)

if TYPE_CHECKING:
    from runtime.next.lifecycle_definition import AssetExecutableSpec, DefinitionResolver, GuardDefinition, GuardEntry, RecordedLifecycle

DEFINITION_SUFFIX = ".mission-type.yaml"
SUPPORTED_SCHEMA_MAJOR = "1"
#: Where a project supplies a definition explicitly: ``.kittify/mission-types/<id>/``.
SUPPLIED_DEFINITIONS_DIR = Path(".kittify") / "mission-types"
#: The copy a Mission runs from, frozen into its directory at create.
FROZEN_DEFINITION_DIRNAME = "mission-type"
#: The top-level keys the executor acts on; any other is refused (FR-013).
DEFINITION_FIELDS: frozenset[str] = frozenset(
    {
        "schema_version",
        "id",
        "title",
        "description",
        "content",
        "steps",
        "on_demand_steps",
        "requires_substantive_spec",
        "path_conventions",
        "expected_output_artifacts",
        "work_package_lifecycle",
    }
)
#: The step keys the executor acts on (FR-013).
STEP_FIELDS: frozenset[str] = frozenset(
    {
        "id",
        "title",
        "description",
        "prompt_path",
        "guidelines_path",
        "role",
        "expected_input_artifacts",
        "expected_output_artifacts",
        "transitions",
        "work_package_moves",
        "completes_when",
    }
)
#: The keys of a step's ``transitions`` entry the executor acts on.
TRANSITION_FIELDS: frozenset[str] = frozenset({"to", "event", "guard"})
#: The document the specify phase writes, in a definition that has one.
SPEC_DOCUMENT = "spec.md"
#: A transition's event token, as the packs contract states it.
_EVENT_TOKEN = re.compile(r"[a-z][a-z0-9_-]*")
#: The step keys carried as written and not interpreted (FR-013).
CARRIED_STEP_FIELDS: frozenset[str] = frozenset({"substeps", "model_tier"})
#: The top-level keys carried and checked here and acted on by the requirement-ID grammar's callers (#8389).
CARRIED_DEFINITION_FIELDS: frozenset[str] = frozenset({"requirement_kinds"})
#: The keys of a ``requirement_kinds`` entry, and the coverage values a kind may declare (Charter ADR-0092).
REQUIREMENT_KIND_FIELDS: frozenset[str] = frozenset({"prefix", "term", "coverage"})
REQUIREMENT_KIND_COVERAGES: frozenset[str] = _KIND_COVERAGES
_REQUIREMENT_PREFIX = re.compile(REQUIREMENT_PREFIX_PATTERN)
#: The keys of an ``expected_input_artifacts`` / ``expected_output_artifacts`` entry (FR-013).
ARTIFACT_FIELDS: frozenset[str] = frozenset({"artifact_key", "path_pattern", "blocking", "artifact_class", "template_path"})
#: Beside a recorded definition: where it came from (identity, revision, provenance).
PROVENANCE_FILE = "provenance.yaml"
#: Where a definition carries the assets its guards run: each asset's sidecar
#: (``<file>.asset.yaml``, naming the asset's ``id`` and its ``executable``) and the file
#: its ``executable.entry`` names, relative to this directory (Charter ADR-0054 decision 5).
ASSETS_DIRNAME = "assets"
ASSET_SIDECAR_SUFFIX = ".asset.yaml"
#: The provenance key of the project's execution grant. A recorded definition's
#: fingerprint covers it (:func:`recorded_digest`), so an edited grant makes the record unreadable.
EXECUTION_GRANT_KEY = "execution_grant"
#: An ``asset:`` reference (``asset:<id>`` or ``<pack>::asset:<id>``); group 1 is the asset id.
_ASSET_REFERENCE = re.compile(r"(?:[a-z0-9]+(?:-[a-z0-9]+)*::)?asset:([A-Za-z0-9_/.-]+)")


class MissionDefinitionError(MissionRuntimeError):
    """A mission-type definition the executor cannot run."""

    error_code = "MISSION_DEFINITION_INVALID"


class MissionDefinitionNotFoundError(MissionDefinitionError):
    error_code = "MISSION_DEFINITION_NOT_FOUND"


class MissionDefinitionMalformedError(MissionDefinitionError):
    error_code = "MISSION_DEFINITION_MALFORMED"


class MissionDefinitionSchemaUnsupportedError(MissionDefinitionError):
    error_code = "MISSION_DEFINITION_SCHEMA_UNSUPPORTED"


class MissionDefinitionReferenceError(MissionDefinitionError):
    """A file the definition names is absent or lies outside its directory."""

    error_code = "MISSION_DEFINITION_REFERENCE_INVALID"


class MissionDefinitionAssetMissingError(MissionDefinitionError):
    """A guard names an asset the definition (or the pack it is taken from) does not carry, or one that cannot run."""

    error_code = "GUARD_ASSET_MISSING"


class MissionDefinitionIdMismatchError(MissionDefinitionError):
    """A definition's id differs from the name of the directory that holds it."""

    error_code = "MISSION_DEFINITION_ID_MISMATCH"


class MissionDefinitionUnsupportedFieldError(MissionDefinitionError):
    """A definition carries a field the executor does not act on (FR-013); it is refused, not ignored."""

    error_code = "MISSION_DEFINITION_UNSUPPORTED_FIELD"


class MissionDefinitionDuplicateError(MissionDefinitionError):
    """A supplied id is already present; nothing was overwritten (FR-005)."""

    error_code = "MISSION_DEFINITION_DUPLICATE"


class MissionDefinitionSupplyUnsafeError(MissionDefinitionError):
    """A supply holds a member that could write outside its tree or is not a plain file or directory.

    Absolute and ``..`` member paths, symlinks, hard links, devices and FIFOs in an
    archive, and symlinks in a supplied directory that leave it (or name a directory).
    Also a project whose ``.kittify`` or ``.kittify/mission-types`` is a symlink, which
    would place the supply outside the project.
    """

    error_code = "MISSION_DEFINITION_SUPPLY_UNSAFE"


class MissionDefinitionAlteredError(MissionDefinitionError):
    """A Mission's recorded definition no longer matches the fingerprint recorded with it (Afterimage Q4).

    "Silent mutation must not be accepted as authorised change": an operation that runs
    from the recorded definition refuses. Inspection (``mission-type current``,
    ``agent status doctor``) still reads and reports it; the recovery is to restore
    the recorded files, and an authorised amendment records its own provenance.
    """

    error_code = "MISSION_DEFINITION_ALTERED"


@dataclass(frozen=True)
class ExpectedArtifact:
    artifact_key: str
    path_pattern: str
    blocking: bool = False
    artifact_class: str | None = None
    template_path: str | None = None


@dataclass(frozen=True)
class StepTransition:
    """A Mission-level transition a step declares: to a step or ``end``, on an event or on none, behind its guards."""

    to: str
    event: str | None = None
    #: The guards that choose this transition, in authored order; empty when it is unguarded.
    guards: tuple[GuardEntry, ...] = ()


@dataclass(frozen=True)
class DefinitionStep:
    id: str
    title: str
    description: str
    prompt: str
    role: str | None = None
    guidelines: str | None = None
    expected_inputs: tuple[ExpectedArtifact, ...] = ()
    expected_outputs: tuple[ExpectedArtifact, ...] = ()
    #: Authored substeps, kept as written. The executor does not interpret them.
    substeps: tuple[Mapping[str, Any], ...] = ()
    #: The Mission-level transitions the step declares, in authored order; empty when it
    #: declares none (it then goes to the next step, the last to ``end``).
    transitions: tuple[StepTransition, ...] = ()
    #: The lifecycle edges ``(from, to)`` the step performs on a Work Package, in authored order.
    work_package_moves: tuple[tuple[str, str], ...] = ()
    #: The states every Work Package must stand in before the step is left; ``None`` when it declares none.
    completes_when: tuple[str, ...] | None = None


@dataclass(frozen=True)
class RequirementKind:
    """One requirement kind a Mission Type declares: its ID prefix, the glossary term that defines it, its coverage."""

    prefix: str
    term: str
    coverage: str


@dataclass(frozen=True)
class MissionDefinition:
    id: str
    title: str
    description: str
    schema_version: str
    steps: tuple[DefinitionStep, ...]
    on_demand_steps: tuple[DefinitionStep, ...] = ()
    content: str = ""
    requires_substantive_spec: bool = False
    path_conventions: Mapping[str, str] = field(default_factory=dict)
    expected_outputs: tuple[ExpectedArtifact, ...] = ()
    #: The requirement kinds the type declares, in declared order; empty when it declares none.
    requirement_kinds: tuple[RequirementKind, ...] = ()
    #: Whether the definition carries a ``requirement_kinds`` key at all: False for one written
    #: before Charter rc.7 / Open Packs v0.3.0, whose spec ``setup-plan`` cannot judge (#8446).
    requirement_kinds_declared: bool = False
    #: The directory read, the files the definition names (relative, sorted),
    #: and the sha256 over them.
    root: Path | None = None
    files: tuple[str, ...] = ()
    digest: str = ""
    #: Where a recorded definition came from, as recorded at create; empty for one read from its source.
    provenance: Mapping[str, str] = field(default_factory=dict)
    #: The work-package lifecycle the definition declares, expanded; ``None`` when it declares none.
    lifecycle: RecordedLifecycle | None = None
    #: Every guard the lifecycle and the step transitions name, by bare id.
    guards: Mapping[str, GuardDefinition] = field(default_factory=dict)
    #: The project's execution grant recorded with this copy, as recorded; ``None`` when none is.
    #: Its meaning is :mod:`specify_cli.core.execution_grants`'; here it is carried and fingerprinted.
    execution_grant: Mapping[str, Any] | None = None

    def step(self, step_id: str) -> DefinitionStep | None:
        for candidate in (*self.steps, *self.on_demand_steps):
            if candidate.id == step_id:
                return candidate
        return None

    def artifact_patterns(self) -> frozenset[str]:
        """Every path pattern the definition expects, mission-level and per step."""
        patterns = {artifact.path_pattern for artifact in self.expected_outputs}
        for step in (*self.steps, *self.on_demand_steps):
            patterns.update(artifact.path_pattern for artifact in (*step.expected_inputs, *step.expected_outputs))
        return frozenset(patterns)

    def code_producing(self) -> bool:
        """True when the definition's Mission has Work Packages: it declares a work-package lifecycle (FR-005)."""
        return self.lifecycle is not None

    def artifact_name(self, artifact_key: str) -> str | None:
        """The path pattern the definition declares for ``artifact_key``, if it declares one."""
        declared = [*self.expected_outputs]
        for step in (*self.steps, *self.on_demand_steps):
            declared.extend((*step.expected_inputs, *step.expected_outputs))
        return next((artifact.path_pattern for artifact in declared if artifact.artifact_key == artifact_key), None)

    def transitions_from(self, step_id: str) -> tuple[StepTransition, ...]:
        """The transitions that leave ``step_id``: those it declares, else the implicit one.

        The implicit transition goes to the next step of ``steps`` on no event, and from
        the last step to :data:`END`. An on-demand step, or an unknown id, has none.
        """
        step = next((candidate for candidate in self.steps if candidate.id == step_id), None)
        if step is not None and step.transitions:
            return step.transitions
        return tuple(StepTransition(to=transition.to, event=transition.event) for transition in effective_transitions(self.to_template().steps, step_id))

    def blocking_outputs(self, step_id: str) -> frozenset[str]:
        """The path patterns ``step_id`` must have produced before the Mission moves on."""
        step = self.step(step_id)
        if step is None:
            return frozenset()
        return frozenset(artifact.path_pattern for artifact in step.expected_outputs if artifact.blocking)

    def requires_output(self, path_pattern: str) -> bool:
        """Whether some step declares ``path_pattern`` a blocking output."""
        return any(path_pattern in self.blocking_outputs(step.id) for step in (*self.steps, *self.on_demand_steps))

    def output_template(self, path_pattern: str) -> Path | None:
        """The template the definition names for the output ``path_pattern``, if it names one."""
        for step in self.steps:
            for artifact in step.expected_outputs:
                if artifact.path_pattern == path_pattern and artifact.template_path and self.root is not None:
                    return self.root / artifact.template_path
        return None

    def expects_spec(self) -> bool:
        """Whether the definition has a ``spec.md`` at all: nothing may scaffold, name or report one when it does not."""
        return SPEC_DOCUMENT in self.artifact_patterns()

    def spec_template(self) -> Path | None:
        """The template the definition names for ``spec.md``, if it names one."""
        return self.output_template(SPEC_DOCUMENT)

    def _prompt_transition(self, transition: StepTransition) -> PromptTransition:
        """A step transition as the run template carries it, each guard resolved against its definition."""
        guards = []
        for entry in transition.guards:
            definition = self.guards[entry.ref]
            guards.append(
                PromptTransitionGuard(
                    ref=entry.ref,
                    implemented_by=definition.implemented_by,
                    config=dict(entry.config),
                    blocking=entry.blocking,
                    on_indeterminate=definition.on_indeterminate or None,
                )
            )
        return PromptTransition(to=transition.to, event=transition.event, guards=guards)

    def to_template(self) -> MissionTemplate:
        """Project onto the engine's run template: the ordered steps, each after the last, with their transitions' guards."""
        steps: list[PromptStep] = []
        previous: str | None = None
        for step in self.steps:
            steps.append(
                PromptStep(
                    id=step.id,
                    title=step.title,
                    description=step.description,
                    prompt=step.prompt,
                    depends_on=[previous] if previous else [],
                    transitions=[self._prompt_transition(t) for t in step.transitions] if step.transitions else None,
                )
            )
            previous = step.id
        return MissionTemplate(
            mission=MissionMeta(
                key=self.id,
                name=self.title,
                version=self.schema_version,
                description=self.description,
            ),
            steps=steps,
        )


def definition_file(directory: Path) -> Path:
    """The single ``*.mission-type.yaml`` of ``directory``; refuses none or several."""
    if not directory.is_dir():
        raise MissionDefinitionNotFoundError(f"No mission-type directory at {directory}")
    found = sorted(directory.glob(f"*{DEFINITION_SUFFIX}"))
    if not found:
        raise MissionDefinitionNotFoundError(f"{directory} holds no *{DEFINITION_SUFFIX} file")
    if len(found) > 1:
        names = ", ".join(path.name for path in found)
        raise MissionDefinitionMalformedError(f"{directory} holds more than one definition: {names}")
    return found[0]


def _parse_yaml(text: str) -> Any:
    """The YAML document in ``text``, through libyaml where PyYAML was built with it: a definition is read on every status write."""
    if yaml.__with_libyaml__:
        return yaml.load(text, Loader=yaml.CSafeLoader)
    return yaml.safe_load(text)


def load_mission_definition(directory: Path) -> MissionDefinition:
    """Read and validate the one mission-type definition in ``directory``."""
    root = directory.resolve()
    path = definition_file(root)
    try:
        raw = _parse_yaml(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise MissionDefinitionMalformedError(f"{path} cannot be read: {exc}") from exc
    reader = _Reader(root, path)
    return reader.definition(reader.mapping(raw, "the definition"))


class _Reader:
    def __init__(self, root: Path, path: Path) -> None:
        self.root = root
        self.path = path
        self.named: set[Path] = {path}

    def fail(self, where: str, problem: str) -> MissionDefinitionMalformedError:
        return MissionDefinitionMalformedError(f"{self.path.name}: {where}: {problem}")

    def closed(self, data: Mapping[str, Any], accepted: frozenset[str], where: str) -> None:
        """Refuse every key of ``data`` outside ``accepted``, naming each (FR-013)."""
        unsupported = sorted(str(key) for key in data if key not in accepted)
        if unsupported:
            named = ", ".join(repr(key) for key in unsupported)
            raise MissionDefinitionUnsupportedFieldError(
                f"{self.path.name}: {where}: {named} is not a field this Core executes; the accepted fields are {', '.join(sorted(accepted))}"
            )

    def mapping(self, value: object, where: str) -> Mapping[str, Any]:
        if not isinstance(value, Mapping):
            raise self.fail(where, "must be a mapping")
        return value

    def text(self, data: Mapping[str, Any], key: str, where: str, *, required: bool = True) -> str:
        value = data.get(key)
        if value is None and not required:
            return ""
        if not isinstance(value, str) or (required and not value.strip()):
            raise self.fail(where, f"'{key}' must be a non-empty string")
        return value

    def items(self, data: Mapping[str, Any], key: str, where: str) -> list[Mapping[str, Any]]:
        value = data.get(key, [])
        if not isinstance(value, list):
            raise self.fail(where, f"'{key}' must be a list")
        return [self.mapping(item, f"{where}, {key}[{index}]") for index, item in enumerate(value)]

    def boolean(self, data: Mapping[str, Any], key: str, where: str) -> bool:
        value = data.get(key, False)
        if not isinstance(value, bool):
            raise self.fail(where, f"'{key}' must be true or false")
        return value

    def file(self, relative: str, where: str) -> Path:
        candidate = (self.root / relative).resolve()
        if not candidate.is_relative_to(self.root):
            raise MissionDefinitionReferenceError(f"{self.path.name}: {where}: {relative!r} lies outside {self.root}")
        if not candidate.is_file():
            raise MissionDefinitionReferenceError(f"{self.path.name}: {where}: {relative!r} does not exist")
        self.named.add(candidate)
        return candidate

    def read(self, relative: str, where: str) -> str:
        return self.file(relative, where).read_text(encoding="utf-8")

    def has_file(self, relative: str) -> bool:
        """Whether ``relative`` names a file inside the directory (nothing is recorded by asking)."""
        candidate = (self.root / relative).resolve()
        return candidate.is_relative_to(self.root) and candidate.is_file()

    def yaml_file(self, relative: str, where: str) -> object:
        """The YAML document at ``relative``, read through :meth:`file` so it is recorded and digested."""
        path = self.file(relative, where)
        try:
            return _parse_yaml(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise MissionDefinitionMalformedError(f"{self.path.name}: {where}: {relative} cannot be read: {exc}") from exc

    def artifacts(self, data: Mapping[str, Any], key: str, where: str) -> tuple[ExpectedArtifact, ...]:
        result: list[ExpectedArtifact] = []
        for index, item in enumerate(self.items(data, key, where)):
            at = f"{where}, {key}[{index}]"
            self.closed(item, ARTIFACT_FIELDS, at)
            template = item.get("template_path")
            if template is not None:
                self.file(self.text(item, "template_path", at), at)
            result.append(
                ExpectedArtifact(
                    artifact_key=self.text(item, "artifact_key", at),
                    path_pattern=self.text(item, "path_pattern", at),
                    blocking=self.boolean(item, "blocking", at),
                    artifact_class=item.get("artifact_class"),
                    template_path=template,
                )
            )
        return tuple(result)

    def requirement_kinds(self, data: Mapping[str, Any]) -> tuple[RequirementKind, ...]:
        kinds: list[RequirementKind] = []
        for index, item in enumerate(self.items(data, "requirement_kinds", "the definition")):
            at = f"requirement_kinds[{index}]"
            self.closed(item, REQUIREMENT_KIND_FIELDS, at)
            prefix = self.text(item, "prefix", at)
            if not _REQUIREMENT_PREFIX.fullmatch(prefix):
                raise self.fail(at, f"prefix {prefix!r} must be 1 to 8 capital letters")
            if any(kind.prefix == prefix for kind in kinds):
                raise self.fail(at, f"prefix {prefix!r} is declared twice")
            coverage = self.text(item, "coverage", at)
            if coverage not in REQUIREMENT_KIND_COVERAGES:
                raise self.fail(at, f"coverage {coverage!r} is not one this Core knows ({', '.join(sorted(REQUIREMENT_KIND_COVERAGES))})")
            kinds.append(RequirementKind(prefix=prefix, term=self.text(item, "term", at), coverage=coverage))
        return tuple(kinds)

    def step(self, data: Mapping[str, Any], where: str, resolver: DefinitionResolver) -> DefinitionStep:
        from runtime.next.lifecycle_definition import read_completes_when, read_work_package_moves  # imports this module

        step_id = self.text(data, "id", where)
        at = f"step {step_id!r}"
        self.closed(data, STEP_FIELDS | CARRIED_STEP_FIELDS, at)
        guidelines = data.get("guidelines_path")
        return DefinitionStep(
            id=step_id,
            title=self.text(data, "title", at),
            description=self.text(data, "description", at, required=False),
            prompt=self.read(self.text(data, "prompt_path", at), at),
            role=data.get("role"),
            guidelines=self.read(self.text(data, "guidelines_path", at), at) if guidelines is not None else None,
            expected_inputs=self.artifacts(data, "expected_input_artifacts", at),
            expected_outputs=self.artifacts(data, "expected_output_artifacts", at),
            substeps=tuple(self.items(data, "substeps", at)),
            transitions=self.transitions(data, at, step_id, resolver),
            work_package_moves=read_work_package_moves(self, data, at),
            completes_when=read_completes_when(self, data, at),
        )

    def transitions(self, data: Mapping[str, Any], where: str, step_id: str, resolver: DefinitionResolver) -> tuple[StepTransition, ...]:
        """The step's declared transitions, each checked on its own; targets are checked in :meth:`definition`.

        A guard and a repeated event are read (#8524 removed both refusals): two transitions
        on one event are a branch their guards choose. Two *unguarded* ones on one event are
        refused, since no guard could ever choose between them.
        """
        if "transitions" not in data:
            return ()
        entries = self.items(data, "transitions", where)
        if not entries:
            raise self.fail(where, "'transitions' is empty; leave it out for the implicit transition to the next step")
        result: list[StepTransition] = []
        for index, item in enumerate(entries):
            at = f"{where}, transitions[{index}]"
            self.closed(item, TRANSITION_FIELDS, at)
            event: str | None = None
            if "event" in item:
                raw = item["event"]
                if not isinstance(raw, str) or not _EVENT_TOKEN.fullmatch(raw):
                    raise self.fail(at, f"'event' must be a token of lower-case letters, digits, '_' and '-', starting with a letter; got {raw!r}")
                # An absent event counts as `next` (Charter ADR-0050), so the two spellings are one transition.
                event = None if raw == DEFAULT_EVENT else raw
            guards = resolver.step_guards(step_id, item["guard"], at) if "guard" in item else ()
            if not guards and any(existing.event == event and not existing.guards for existing in result):
                named = f"event {event!r}" if event else "no event"
                raise self.fail(at, f"a second unguarded transition on {named}: no guard could choose between them, so the choice would be arbitrary")
            result.append(StepTransition(to=self.text(item, "to", at), event=event, guards=guards))
        return tuple(result)

    def check_transitions(self, steps: tuple[DefinitionStep, ...], on_demand: tuple[DefinitionStep, ...]) -> None:
        """Refuse a transition to an undeclared step, a step named ``end``, and transitions on an on-demand step."""
        targets = {step.id for step in steps}
        for step in (*steps, *on_demand):
            if step.id == END:
                raise self.fail(f"step {step.id!r}", f"{END!r} is the reserved terminal and cannot name a step")
        for step in on_demand:
            if step.transitions:
                raise self.fail(f"step {step.id!r}", "an on-demand step declares no transitions: control returns to the step it was invoked from")
        for step in steps:
            for transition in step.transitions:
                if transition.to != END and transition.to not in targets:
                    raise self.fail(f"step {step.id!r}", f"a transition goes to {transition.to!r}, which is neither a step of 'steps' nor {END!r}")

    def definition(self, data: Mapping[str, Any]) -> MissionDefinition:
        schema = str(data.get("schema_version", ""))
        if schema.split(".")[0] != SUPPORTED_SCHEMA_MAJOR:
            raise MissionDefinitionSchemaUnsupportedError(
                f"{self.path.name}: schema_version {schema!r} is not supported (this Core reads {SUPPORTED_SCHEMA_MAJOR}.x)"
            )
        from runtime.next.lifecycle_definition import DefinitionResolver, check_step_declarations, steps_work  # imports this module

        self.closed(data, DEFINITION_FIELDS | CARRIED_DEFINITION_FIELDS, "the definition")
        mission_id = self.text(data, "id", "the definition")
        if self.path.name != f"{mission_id}{DEFINITION_SUFFIX}":
            raise self.fail("the definition", f"id {mission_id!r} does not match the file name")
        resolver = DefinitionResolver(self, self.path.name)
        lifecycle = resolver.lifecycle(data["work_package_lifecycle"]) if "work_package_lifecycle" in data else None
        steps = tuple(self.step(item, f"steps[{i}]", resolver) for i, item in enumerate(self.items(data, "steps", "the definition")))
        if not steps:
            raise self.fail("the definition", "declares no steps")
        on_demand = tuple(self.step(item, f"on_demand_steps[{i}]", resolver) for i, item in enumerate(self.items(data, "on_demand_steps", "the definition")))
        check_step_declarations(lifecycle, (*steps, *on_demand), self.path.name)
        if lifecycle is not None:
            lifecycle = replace(lifecycle, steps=steps_work(steps))
        seen: set[str] = set()
        for step in (*steps, *on_demand):
            if step.id in seen:
                raise self.fail("the definition", f"step id {step.id!r} is declared twice")
            seen.add(step.id)
        self.check_transitions(steps, on_demand)
        self.assets(resolver.guards)
        self.action_assets(lifecycle)
        conventions = self.mapping(data.get("path_conventions", {}), "path_conventions")
        return MissionDefinition(
            id=mission_id,
            title=self.text(data, "title", "the definition"),
            description=self.text(data, "description", "the definition", required=False),
            schema_version=schema,
            steps=steps,
            on_demand_steps=on_demand,
            content=self.text(data, "content", "the definition", required=False),
            requires_substantive_spec=self.boolean(data, "requires_substantive_spec", "the definition"),
            path_conventions={str(k): str(v) for k, v in conventions.items()},
            expected_outputs=self.artifacts(data, "expected_output_artifacts", "the definition"),
            requirement_kinds=self.requirement_kinds(data),
            requirement_kinds_declared="requirement_kinds" in data,
            root=self.root,
            files=tuple(sorted(named.relative_to(self.root).as_posix() for named in self.named)),
            digest=self._digest(),
            lifecycle=lifecycle,
            guards=dict(sorted(resolver.guards.items())),
        )

    def assets(self, guards: Mapping[str, GuardDefinition]) -> None:
        """Record the sidecar and entry of every asset a guard names and the directory carries, so the fingerprint covers what may run.

        An asset the directory does not carry is not refused here: a supply refuses it
        (:func:`uncarried_assets`). In a record that lacks one, its guard is reported unavailable at the move.
        """
        for guard_id, guard in sorted(guards.items()):
            asset_id = asset_reference(guard.implemented_by)
            if asset_id is None:
                continue
            try:
                sidecar, entry = asset_files(self.root / ASSETS_DIRNAME, asset_id)
            except MissionDefinitionAssetMissingError:
                continue
            # A carried asset this Core cannot run as declared is refused by name (GUARD_ASSET_MALFORMED).
            asset_executable(self.root / ASSETS_DIRNAME, asset_id, f"{self.path.name}: guard {guard_id!r} (asset {asset_id!r})")
            for relative in (sidecar, entry):
                self.file(f"{ASSETS_DIRNAME}/{relative}", f"guard {guard_id!r}")

    def action_assets(self, lifecycle: RecordedLifecycle | None) -> None:
        """Record the sidecar and entry of every asset a ``run`` action of *lifecycle* names and the directory carries.

        As for a guard's asset, so the fingerprint covers what a transition may run. One the
        directory does not carry is recorded without it; the executor reports that action
        not executable at the move (``transition_action_executor``). An asset of another
        pack (``<pack>::asset:<id>``) is not this directory's to carry.
        """
        if lifecycle is None:
            return
        named: set[str] = set()
        for edge in lifecycle.edges.values():
            for action in edge.actions:
                if action.kind == "run" and "::" not in action.operand and (asset_id := asset_reference(action.operand)) is not None:
                    named.add(asset_id)
        for asset_id in sorted(named):
            try:
                sidecar, entry = asset_files(self.root / ASSETS_DIRNAME, asset_id)
            except MissionDefinitionAssetMissingError:
                continue
            asset_executable(self.root / ASSETS_DIRNAME, asset_id, f"{self.path.name}: run action (asset {asset_id!r})")
            for relative in (sidecar, entry):
                self.file(f"{ASSETS_DIRNAME}/{relative}", f"run action asset {asset_id!r}")

    def _digest(self) -> str:
        hasher = hashlib.sha256()  # noqa: TID251 - content identity of the files the definition names
        for named in sorted(self.named):
            hasher.update(named.relative_to(self.root).as_posix().encode("utf-8") + b"\0")
            hasher.update(named.read_bytes() + b"\0")
        return hasher.hexdigest()


def asset_reference(implemented_by: str) -> str | None:
    """The asset id an ``asset:`` reference names (``asset:<id>``, ``<pack>::asset:<id>``); ``None`` for any other."""
    match = _ASSET_REFERENCE.fullmatch(implemented_by)
    return match.group(1) if match else None


def asset_files(assets_root: Path, asset_id: str) -> tuple[str, str]:
    """The sidecar and the entry of asset ``asset_id``, relative to ``assets_root`` (a definition's or a pack's ``assets/``).

    The sidecar is the ``*.asset.yaml`` whose ``id`` is ``asset_id`` (one without an ``id``
    is named by its file name); the entry is the file its ``executable.entry`` names,
    which must lie inside ``assets_root``. Refuses (``GUARD_ASSET_MISSING``) an asset no
    sidecar declares, one two sidecars declare, one that declares no entry, and an entry
    that is absent or lies outside.
    """
    where = f"{ASSETS_DIRNAME}/"
    sidecars = [path for path in sorted(assets_root.glob(f"*{ASSET_SIDECAR_SUFFIX}")) if _sidecar_id(path) == asset_id] if assets_root.is_dir() else []
    if not sidecars:
        raise MissionDefinitionAssetMissingError(f"asset {asset_id!r} is not carried: no {where}*{ASSET_SIDECAR_SUFFIX} declares that id")
    if len(sidecars) > 1:
        raise MissionDefinitionAssetMissingError(f"asset {asset_id!r} is declared by {len(sidecars)} sidecars ({', '.join(path.name for path in sidecars)})")
    sidecar = sidecars[0]
    executable = _lenient_yaml(sidecar).get("executable")
    entry = executable.get("entry") if isinstance(executable, Mapping) else None
    if not isinstance(entry, str) or not entry.strip():
        raise MissionDefinitionAssetMissingError(f"asset {asset_id!r} ({where}{sidecar.name}) declares no executable entry, so it cannot run")
    root = assets_root.resolve()
    candidate = (root / entry).resolve()
    if candidate == root or not candidate.is_relative_to(root):
        raise MissionDefinitionAssetMissingError(f"asset {asset_id!r}: its entry {entry!r} lies outside {where}")
    if not candidate.is_file():
        raise MissionDefinitionAssetMissingError(f"asset {asset_id!r}: its entry {where}{entry} is not carried")
    return sidecar.name, PurePosixPath(entry).as_posix()


def asset_executable(assets_root: Path, asset_id: str, named: str) -> AssetExecutableSpec:
    """The checked ``executable`` of asset ``asset_id`` in ``assets_root`` (:func:`asset_files` finds its sidecar).

    Raises ``GUARD_ASSET_MISSING`` when the asset is not carried and ``GUARD_ASSET_MALFORMED``
    when its ``executable`` cannot run as declared (``lifecycle_definition.read_asset_executable``).
    """
    from runtime.next.lifecycle_definition import read_asset_executable  # imports this module

    sidecar, _entry = asset_files(assets_root, asset_id)
    return read_asset_executable(_lenient_yaml(assets_root / sidecar), named)


def uncarried_assets(definition: MissionDefinition) -> list[str]:
    """Why each asset a guard of ``definition`` names is not carried in its directory; empty when every one is."""
    if definition.root is None:
        return []
    problems: list[str] = []
    for guard_id, guard in sorted(definition.guards.items()):
        asset_id = asset_reference(guard.implemented_by)
        if asset_id is None:
            continue
        try:
            asset_files(definition.root / ASSETS_DIRNAME, asset_id)
        except MissionDefinitionAssetMissingError as exc:
            problems.append(f"guard {guard_id!r}: {exc}")
    return problems


def _sidecar_id(sidecar: Path) -> str:
    declared = _lenient_yaml(sidecar).get("id")
    return declared if isinstance(declared, str) else sidecar.name.removesuffix(ASSET_SIDECAR_SUFFIX)


def recorded_digest(files_digest: str, grant: object) -> str:
    """The fingerprint a record carries: its files' digest, extended by its execution grant when one is recorded.

    ``provenance.yaml`` is not one of the definition's files, so the grant enters the
    digest input explicitly: a grant added, removed or edited after the record was
    written makes the record unreadable (:func:`frozen_definition`), as an edited file does.
    """
    if grant is None:
        return files_digest
    canonical = json.dumps(grant, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    payload = files_digest.encode("ascii") + b"\0" + EXECUTION_GRANT_KEY.encode("ascii") + b"\0" + canonical.encode("utf-8")
    return sha256_digest(payload).removeprefix("sha256:")


def supplied_definition(project_root: Path, mission_type: str) -> MissionDefinition | None:
    """The definition the project supplies for ``mission_type``, or ``None`` when it supplies none.

    A directory that is present but cannot be run is refused, never treated as absent.
    The execution grant recorded at supply (:func:`supply_definitions`) comes with it
    only while the supply record names these exact files (its ``sha256`` is the digest).
    """
    directory = project_root / SUPPLIED_DEFINITIONS_DIR / mission_type
    if not directory.exists():
        return None
    definition = _load_named(directory, mission_type)
    record = _lenient_yaml(directory / PROVENANCE_FILE)
    grant = record.get(EXECUTION_GRANT_KEY)
    if record.get("sha256") == definition.digest and isinstance(grant, Mapping):
        return dataclasses.replace(definition, execution_grant=grant)
    return definition


def _load_named(directory: Path, expected_id: str) -> MissionDefinition:
    """Load ``directory`` and refuse a definition whose id is not ``expected_id`` (its directory name)."""
    definition = load_mission_definition(directory)
    if definition.id != expected_id:
        raise MissionDefinitionIdMismatchError(f"{directory.name}/ defines Mission Type {definition.id!r}; a definition's id must equal its directory name")
    return definition


def freeze_definition(definition: MissionDefinition, feature_dir: Path, provenance: Mapping[str, object]) -> tuple[Path, ...]:
    """Record ``definition`` in ``feature_dir``: the files it names, where it came from, and its execution grant if any."""
    if definition.root is None:
        raise MissionDefinitionError("A definition with no directory cannot be frozen")
    target = feature_dir / FROZEN_DEFINITION_DIRNAME
    written: list[Path] = []
    for relative in definition.files:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((definition.root / relative).read_bytes())
        written.append(destination)
    # The grant comes only with the definition (supply record or project grant), never from ``provenance``.
    grant = definition.execution_grant
    record: dict[str, object] = {"id": definition.id, "sha256": recorded_digest(definition.digest, grant)}
    record.update((key, value) for key, value in provenance.items() if key != EXECUTION_GRANT_KEY)
    if grant is not None:
        record[EXECUTION_GRANT_KEY] = json.loads(json.dumps(grant))
    (target / PROVENANCE_FILE).write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
    written.append(target / PROVENANCE_FILE)
    return tuple(written)


def frozen_paths(definition: MissionDefinition, feature_dir: Path) -> tuple[Path, ...]:
    """The paths :func:`freeze_definition` would write, without writing them."""
    target = feature_dir / FROZEN_DEFINITION_DIRNAME
    return (*(target / relative for relative in definition.files), target / PROVENANCE_FILE)


def record_is_complete(feature_dir: Path) -> bool:
    """Whether ``feature_dir`` holds a complete recorded definition: one definition file and its provenance.

    A ``mission-type/`` directory a failed write left without either is not a record.
    """
    directory = feature_dir / FROZEN_DEFINITION_DIRNAME
    return (directory / PROVENANCE_FILE).is_file() and len(list(directory.glob(f"*{DEFINITION_SUFFIX}"))) == 1


def record_names_are_complete(names: Iterable[str], prefix: str) -> bool:
    """:func:`record_is_complete` over a listing of repository paths (a branch read through git).

    ``prefix`` is the record directory's path with a trailing slash, for example
    ``kitty-specs/<mission>/mission-type/``.
    """
    entries = [name.removeprefix(prefix) for name in names if name.startswith(prefix)]
    return PROVENANCE_FILE in entries and sum(1 for entry in entries if "/" not in entry and entry.endswith(DEFINITION_SUFFIX)) == 1


@dataclass(frozen=True)
class RecordedIntegrity:
    """How a recorded definition's files compare with the fingerprint recorded with them."""

    recorded_sha256: str
    current_sha256: str
    matches: bool


def _line_ending_digests(definition: MissionDefinition) -> set[str]:
    """The digest of ``definition`` with its files' line endings normalised to LF, and to CRLF.

    A checkout may convert line endings (``core.autocrlf``); that is not a change to the
    definition, so a record is compared in those forms as well as byte for byte.
    """
    if definition.root is None:
        return set()
    variants: set[str] = set()
    for ending in (b"\n", b"\r\n"):
        hasher = hashlib.sha256()  # noqa: TID251 - content identity of the files the definition names
        for named in sorted(definition.root / relative for relative in definition.files):  # the order of ``_digest``
            body = named.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", ending)
            hasher.update(named.relative_to(definition.root).as_posix().encode("utf-8") + b"\0")
            hasher.update(body + b"\0")
        variants.add(recorded_digest(hasher.hexdigest(), definition.execution_grant))
    return variants


def recorded_integrity(definition: MissionDefinition) -> RecordedIntegrity:
    """Compare a recorded definition (from :func:`frozen_definition`) with its recorded ``sha256``.

    A record with no fingerprint does not match: nothing establishes what was recorded.
    """
    recorded = definition.provenance.get("sha256", "")
    matches = bool(recorded) and (recorded == definition.digest or recorded in _line_ending_digests(definition))
    return RecordedIntegrity(recorded_sha256=recorded, current_sha256=definition.digest, matches=matches)


def frozen_definition(feature_dir: Path, *, verify: bool = True) -> MissionDefinition | None:
    """The definition a Mission was created with, or ``None`` for a Mission created without one.

    The recorded ``digest`` covers the files and the execution grant recorded with them
    (:func:`recorded_digest`). By default a record that no longer matches its recorded fingerprint is refused
    (:class:`MissionDefinitionAlteredError`, Afterimage Q4). ``verify=False`` is for
    inspection and recovery only: it returns the record as it is, so its state can be
    reported (:func:`recorded_integrity`).
    """
    directory = feature_dir / FROZEN_DEFINITION_DIRNAME
    if not directory.exists():
        return None
    definition = load_mission_definition(directory)
    try:
        recorded = _parse_yaml((directory / PROVENANCE_FILE).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        recorded = None
    recorded = recorded if isinstance(recorded, dict) else {}
    grant = recorded.get(EXECUTION_GRANT_KEY)
    definition = dataclasses.replace(
        definition,
        provenance={str(k): str(v) for k, v in recorded.items() if k != EXECUTION_GRANT_KEY},
        execution_grant=grant if isinstance(grant, Mapping) else None,
        digest=recorded_digest(definition.digest, grant),
    )
    if verify:
        integrity = recorded_integrity(definition)
        if not integrity.matches:
            raise MissionDefinitionAlteredError(altered_message(directory, integrity))
    return definition


def altered_message(directory: Path, integrity: RecordedIntegrity) -> str:
    """The refusal and report text for a record that no longer matches its fingerprint."""
    mission = directory.parent.name
    if not integrity.recorded_sha256:
        return (
            f"The recorded Mission Type definition in {directory} carries no fingerprint (no sha256 in its "
            f"provenance), so what was recorded cannot be established and it is not run. Inspect it with "
            f"`spec-kitty mission-type current --mission {mission}`, then restore {PROVENANCE_FILE} (or the whole "
            f"record) from git (`git log -- {directory}` names the commit that recorded it)."
        )
    return (
        f"The recorded Mission Type definition in {directory} no longer matches the fingerprint recorded with it "
        f"(recorded {integrity.recorded_sha256[:12]}, now {integrity.current_sha256[:12]}). A change made without an "
        f"authorised amendment is not run. Inspect it with `spec-kitty mission-type current --mission {mission}`, then "
        f"restore the recorded files from git (`git log -- {directory}` names the commit that recorded them)."
    )


def recorded_code_producing(feature_dir: Path) -> bool:
    """Whether the Mission in ``feature_dir`` is code-producing, per its recorded definition (FR-014).

    A Mission that recorded no definition has no answer: it is refused, never read
    as "not code-producing" (Operator ruling, round 5).

    Raises:
        MissionDefinitionNotFoundError: the Mission recorded no definition.
        MissionDefinitionError: the recorded definition cannot be read.
    """
    definition = frozen_definition(feature_dir)
    if definition is None:
        raise MissionDefinitionNotFoundError(
            f"MISSION_DEFINITION_NOT_FOUND: {feature_dir.name} records no mission-type definition "
            f"({feature_dir / FROZEN_DEFINITION_DIRNAME} is absent), so whether it produces code is unknown"
        )
    return definition.code_producing()


def recorded_iterates_no_work_packages(feature_dir: Path) -> bool:
    """Whether the Mission in ``feature_dir`` recorded a definition that iterates no work packages.

    ``False`` when it recorded none or the record cannot be read: such a Mission keeps
    the work-package reading (Crossroads Undertaking II, ruling C: "Retain work-package
    approval bounds where applicable").
    """
    try:
        definition = frozen_definition(feature_dir)
    except MissionDefinitionError:
        return False
    return definition is not None and not definition.code_producing()


def present_patterns(patterns: frozenset[str], directory: Path) -> frozenset[str]:
    """The patterns of ``patterns`` that match at least one file under ``directory``."""
    return frozenset(pattern for pattern in patterns if any(match.is_file() for match in directory.glob(pattern)))


def render_step_prompt(definition: MissionDefinition, step: DefinitionStep) -> str:
    """The text a performer receives for ``step``, naming the definition it came from."""
    parts = [
        f"Mission type: {definition.title} ({definition.id}), definition {definition.digest[:12]}",
        f"Step: {step.title} ({step.id})",
    ]
    if step.description:
        parts.append(step.description)
    parts.append(step.prompt.strip())
    if step.guidelines:
        parts.append("## Guidelines\n\n" + step.guidelines.strip())
    completion = _completion_section(definition, step)
    if completion:
        parts.append(completion)
    return "\n\n".join(parts) + "\n"


def _completion_section(definition: MissionDefinition, step: DefinitionStep) -> str:
    """How the performer completes ``step`` when it declares events; empty when it is left on no event only."""
    transitions = definition.transitions_from(step.id)
    evented = [transition for transition in transitions if transition.event]
    if not evented:
        return ""
    lines = [
        "## Completing this step",
        "",
        "This step is completed on one of the events its definition declares. Report it with `spec-kitty next --result success --event <event>`:",
        "",
    ]
    for transition in evented:
        target = "the end of the Mission" if transition.to == END else f"step `{transition.to}`"
        lines.append(f"- `{transition.event}`: goes to {target}")
    if any(transition.event is None for transition in transitions):
        plain = next(transition for transition in transitions if transition.event is None)
        target = "the end of the Mission" if plain.to == END else f"step `{plain.to}`"
        lines.append(f"- no event (`--result success` alone): goes to {target}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Explicit supply (FR-004, FR-005): a directory or archive the operator names
# ---------------------------------------------------------------------------

#: The archive forms a supply may take; anything else that is not a directory is refused.
SUPPLY_ARCHIVE_SUFFIXES: tuple[str, ...] = (".tar.gz", ".zip")
_STAGING_PREFIX = ".mission-type-supply-"


def read_supply(source: Path, staging: Path, *, mission_type: str | None = None) -> tuple[MissionDefinition, ...]:
    """Stage the supply ``source`` into the empty directory ``staging`` and validate every definition in it.

    ``source`` is one mission-type directory (its name is the id), or a
    ``.tar.gz`` / ``.zip`` archive whose top-level directories are mission-type
    directories. With ``mission_type``, ``source`` is a pack root instead, and only
    that type is staged, with what it references (:func:`_stage_pack_mission_type`).
    Nothing is read from the network. Every member is checked
    before it is written: an absolute or ``..`` path, a symlink, hard link,
    device or FIFO member, or a symlink in a directory that leaves it, is refused
    (:class:`MissionDefinitionSupplyUnsafeError`). The returned definitions are
    rooted in ``staging``; the caller moves them into place or discards them.
    """
    if mission_type is not None:
        _stage_pack_mission_type(source, staging, mission_type)
    elif source.is_dir():
        _stage_directory(source, staging / source.resolve().name)
    elif source.is_file() and source.name.endswith(".tar.gz"):
        _stage_archive(source, staging, _tar_members)
    elif source.is_file() and source.name.endswith(".zip"):
        _stage_archive(source, staging, _zip_members)
    elif not source.exists():
        raise MissionDefinitionNotFoundError(f"No Mission Type supply at {source}")
    else:
        raise MissionDefinitionMalformedError(f"{source} is neither a mission-type directory nor a {' / '.join(SUPPLY_ARCHIVE_SUFFIXES)} archive")
    return _staged_definitions(source, staging)


def _staged_definitions(source: Path, staging: Path) -> tuple[MissionDefinition, ...]:
    if any(staging.glob(f"*{DEFINITION_SUFFIX}")):
        raise MissionDefinitionMalformedError(f"{source}: a definition must sit in a directory named by its id, not at the archive's top level")
    directories = sorted(child for child in staging.iterdir() if child.is_dir())
    if not directories:
        raise MissionDefinitionNotFoundError(f"{source} holds no mission-type directory")
    return tuple(_load_staged(source, directory) for directory in directories)


def _load_staged(source: Path, directory: Path) -> MissionDefinition:
    """Load a staged definition; a refusal names the supply, never the staging copy it will delete."""
    try:
        definition = _load_named(directory, directory.name)
        missing = uncarried_assets(definition)
        if missing:
            raise MissionDefinitionAssetMissingError(f"{directory}: {'; '.join(missing)}; nothing was placed")
        return definition
    except MissionDefinitionError as exc:
        if not source.is_dir():
            label = f"{source}: {directory.name}/"
        elif source.resolve().name == directory.name:
            label = str(source)
        else:  # a pack root: the type was staged from its missions/<id>/
            label = str(source / PACK_MISSIONS_DIRNAME / directory.name)
        message = str(exc)
        for staged in {str(directory.resolve()), str(directory)}:
            message = message.replace(staged, label)
        raise type(exc)(message) from exc


def _unsafe(source: Path, member: str, problem: str) -> MissionDefinitionSupplyUnsafeError:
    return MissionDefinitionSupplyUnsafeError(f"{source}: {member!r} {problem}; nothing was placed")


# -- directory supply ---------------------------------------------------------


def _stage_directory(source: Path, target: Path) -> None:
    """Copy ``source`` to ``target`` as plain files and directories, refusing what could escape it."""
    root = source.resolve()
    target.mkdir()
    try:
        for current, dirnames, filenames in os.walk(root, onerror=_raise_walk_error, followlinks=False):
            here = Path(current)
            for name in sorted((*dirnames, *filenames)):
                _stage_directory_entry(source, root, here / name, target / (here / name).relative_to(root))
    except OSError as exc:
        raise MissionDefinitionMalformedError(f"{source} cannot be read: {exc}") from exc


def _raise_walk_error(error: OSError) -> None:
    raise error  # os.walk skips an unreadable directory silently unless told otherwise


def _stage_directory_entry(source: Path, root: Path, path: Path, destination: Path) -> None:
    mode = path.lstat().st_mode
    member = path.relative_to(root).as_posix()
    if stat.S_ISLNK(mode):
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            raise _unsafe(source, member, f"is a symlink that leaves the supplied directory (to {resolved})")
        if not resolved.is_file():
            raise _unsafe(source, member, "is a symlink to a directory; supply its contents as plain files")
        shutil.copyfile(resolved, destination)
    elif stat.S_ISDIR(mode):
        destination.mkdir()
    elif stat.S_ISREG(mode):
        shutil.copyfile(path, destination)
    else:
        raise _unsafe(source, member, "is not a plain file or directory (a device, FIFO or socket)")


# -- pack-root supply (plan D9) ------------------------------------------------

#: Where a pack keeps its Mission Types, relative to its root (the packs contract's layout).
PACK_MISSIONS_DIRNAME = "missions"


def _stage_pack_mission_type(pack_root: Path, staging: Path, mission_type: str) -> None:
    """Stage ``<pack_root>/missions/<mission_type>/`` with the lifecycle, guards and assets it references.

    The pack keeps a type's lifecycle and guards beside its ``missions/``, in
    ``lifecycles/`` and ``guards/``, and the assets its guards run in ``assets/``; they
    are copied into the staged directory, so the copy carries what it names. A referenced file the pack lacks is left for the
    loader to refuse by name. A file the type's own directory already carries is
    kept when it is identical to the pack's, and refused when it differs.
    """
    from runtime.next.lifecycle_definition import (  # imports this module
        GUARD_SUFFIX,
        GUARDS_DIRNAME,
        LIFECYCLE_SUFFIX,
        LIFECYCLES_DIRNAME,
    )

    if not pack_root.is_dir():
        raise MissionDefinitionNotFoundError(f"No pack root at {pack_root}")
    source = pack_root / PACK_MISSIONS_DIRNAME / mission_type
    if not source.is_dir():
        raise MissionDefinitionNotFoundError(f"{pack_root} holds no Mission Type {mission_type!r} (no {PACK_MISSIONS_DIRNAME}/{mission_type}/ directory)")
    target = staging / mission_type
    _stage_directory(source, target)
    lifecycle, guards = _pack_references(target / f"{mission_type}{DEFINITION_SUFFIX}", pack_root, LIFECYCLES_DIRNAME, LIFECYCLE_SUFFIX)
    wanted = [f"{LIFECYCLES_DIRNAME}/{lifecycle}{LIFECYCLE_SUFFIX}"] if lifecycle else []
    wanted.extend(f"{GUARDS_DIRNAME}/{guard}{GUARD_SUFFIX}" for guard in sorted(guards))
    root = pack_root.resolve()
    for relative in wanted:
        _stage_pack_file(pack_root, root, relative, target)
    _stage_pack_assets(pack_root, root, target / GUARDS_DIRNAME, target, GUARD_SUFFIX)
    if lifecycle:
        _stage_action_assets(pack_root, root, target / LIFECYCLES_DIRNAME / f"{lifecycle}{LIFECYCLE_SUFFIX}", target)


def _stage_pack_assets(pack_root: Path, root: Path, guards: Path, target: Path, guard_suffix: str) -> None:
    """Stage, from the pack's ``assets/``, the sidecar and entry of every asset a staged guard names, and nothing else.

    A named asset the pack does not carry is left for the supply to refuse by name once
    the definition has loaded (``GUARD_ASSET_MISSING``, :func:`uncarried_assets`), so a
    definition this Core cannot record is refused for that first.
    """
    for guard_file in sorted(guards.glob(f"*{guard_suffix}")) if guards.is_dir() else []:
        implemented_by = _lenient_yaml(guard_file).get("implemented_by")
        asset_id = asset_reference(implemented_by) if isinstance(implemented_by, str) else None
        if asset_id is None:
            continue
        try:
            files = asset_files(root / ASSETS_DIRNAME, asset_id)
        except MissionDefinitionAssetMissingError:
            continue
        for relative in files:
            _stage_pack_file(pack_root, root, f"{ASSETS_DIRNAME}/{relative}", target)


def _stage_action_assets(pack_root: Path, root: Path, lifecycle_file: Path, target: Path) -> None:
    """Stage, from the pack's ``assets/``, the sidecar and entry of every asset a ``run`` action of the staged lifecycle names.

    Read leniently, like the guards' assets: the loader refuses a malformed action by name,
    and an asset the pack does not carry is recorded without it (the executor reports the
    action not executable at the move).
    """
    transitions = _lenient_yaml(lifecycle_file).get("transitions") if lifecycle_file.is_file() else None
    named: set[str] = set()
    for transition in transitions if isinstance(transitions, list) else []:
        actions = transition.get("on_transition") if isinstance(transition, dict) else None
        for action in actions if isinstance(actions, list) else []:
            run = action.get("run") if isinstance(action, dict) else None
            asset = run.get("asset") if isinstance(run, dict) else None
            if isinstance(asset, str) and "::" not in asset and (asset_id := asset_reference(asset)) is not None:
                named.add(asset_id)
    for asset_id in sorted(named):
        try:
            files = asset_files(root / ASSETS_DIRNAME, asset_id)
        except MissionDefinitionAssetMissingError:
            continue
        for relative in files:
            _stage_pack_file(pack_root, root, f"{ASSETS_DIRNAME}/{relative}", target)


def _pack_references(definition: Path, pack_root: Path, lifecycles_dirname: str, lifecycle_suffix: str) -> tuple[str | None, set[str]]:
    """The bare lifecycle id and guard ids a staged definition references, read leniently.

    Anything malformed is left for the loader, which refuses it by name.
    """
    from runtime.next.lifecycle_definition import split_reference  # imports this module

    def bare(reference: object, kind: str) -> str | None:
        try:
            return split_reference(reference, kind)[1] if isinstance(reference, str) else None
        except MissionDefinitionMalformedError:
            return None

    data = _lenient_yaml(definition)
    declared = data.get("work_package_lifecycle")
    declared = declared if isinstance(declared, Mapping) else {}
    references = [entry.get("guard") for entry in _mappings(declared.get("add_guards"))]
    for step in (*_mappings(data.get("steps")), *_mappings(data.get("on_demand_steps"))):
        references.extend(transition.get("guard") for transition in _mappings(step.get("transitions")))
    lifecycle = bare(declared.get("lifecycle"), "lifecycle")
    if lifecycle:
        authored = _lenient_yaml(pack_root / lifecycles_dirname / f"{lifecycle}{lifecycle_suffix}")
        references.extend(transition.get("guard") for transition in _mappings(authored.get("transitions")))
    guards = {name for entries in references for entry in _mappings(entries) if (name := bare(entry.get("ref"), "guard"))}
    return lifecycle, guards


def _lenient_yaml(path: Path) -> Mapping[str, Any]:
    try:
        data = _parse_yaml(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return {}
    return data if isinstance(data, Mapping) else {}


def _mappings(value: object) -> list[Mapping[str, Any]]:
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def _stage_pack_file(pack_root: Path, root: Path, relative: str, target: Path) -> None:
    path = root / relative
    if not path.exists() and not path.is_symlink():
        return  # the loader refuses the unresolved reference by name
    destination = target / relative
    if destination.exists():
        if destination.read_bytes() != path.resolve().read_bytes():
            raise MissionDefinitionMalformedError(
                f"{pack_root}: the Mission Type's directory carries its own {relative}, which differs from the pack's; nothing was placed"
            )
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    _stage_directory_entry(pack_root, root, path, destination)


# -- archive supply -----------------------------------------------------------

#: An archive member as staging needs it: its name, its kind, and how to open its bytes.
_Member = tuple[str, str, Callable[[], IO[bytes]] | None]
_ARCHIVE_ERRORS = (tarfile.TarError, zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError)


def _stage_archive(source: Path, staging: Path, members: Callable[[Path], Generator[_Member]]) -> None:
    """Write each checked member of ``source`` under ``staging``; a refused member stops the read."""
    try:
        with contextlib.closing(members(source)) as entries:
            for name, kind, opener in entries:
                _stage_member(source, staging, name, kind, opener)
    except MissionDefinitionError:
        raise  # a refused member; MissionRuntimeError is a RuntimeError, which the clause below would rewrap
    except FileExistsError as exc:
        member = _archive_relative(staging, exc.filename)
        raise MissionDefinitionMalformedError(f"{source}: member {member!r} appears twice or collides with a directory") from exc
    except (OSError, *_ARCHIVE_ERRORS) as exc:
        raise MissionDefinitionMalformedError(f"{source} cannot be read as an archive: {exc}") from exc


def _archive_relative(staging: Path, staged: object) -> str:
    """The archive-relative name of the staged path ``staged`` (an ``OSError.filename``)."""
    path = Path(str(staged))
    return path.relative_to(staging).as_posix() if path.is_relative_to(staging) else path.name


def _stage_member(source: Path, staging: Path, name: str, kind: str, opener: Callable[[], IO[bytes]] | None) -> None:
    relative = _member_path(source, name)
    if kind not in ("file", "dir"):
        raise _unsafe(source, name, f"is a {kind} member; a supply holds only files and directories")
    if relative is None:
        return
    destination = staging.joinpath(*relative.parts)
    if opener is None:
        destination.mkdir(parents=True, exist_ok=True)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with opener() as data, destination.open("xb") as out:
        shutil.copyfileobj(data, out)


def _member_path(source: Path, name: str) -> PurePosixPath | None:
    """The member's path relative to the archive root; ``None`` for the root itself. Refuses escapes."""
    windows = PureWindowsPath(name)
    if PurePosixPath(name).is_absolute() or windows.is_absolute() or windows.drive or windows.root:
        raise _unsafe(source, name, "has an absolute path")
    parts = [part for part in windows.parts if part not in ("", ".")]
    if ".." in parts:
        raise _unsafe(source, name, "climbs out of the archive with '..'")
    return PurePosixPath(*parts) if parts else None


def _tar_kind(member: tarfile.TarInfo) -> str:
    if member.issym():
        return "symlink"
    if member.islnk():
        return "hard link"
    if member.ischr() or member.isblk():
        return "device"
    if member.isfifo():
        return "FIFO"
    return "dir" if member.isdir() else "file" if member.isfile() else "special"


def _tar_members(source: Path) -> Generator[_Member]:
    with tarfile.open(source, "r:gz") as archive:
        for member in archive.getmembers():
            kind = _tar_kind(member)
            opener = None if kind != "file" else _tar_opener(archive, member)
            yield member.name, kind, opener


def _tar_opener(archive: tarfile.TarFile, member: tarfile.TarInfo) -> Callable[[], IO[bytes]]:
    def open_member() -> IO[bytes]:
        data = archive.extractfile(member)
        if data is None:
            raise tarfile.TarError(f"{member.name} has no data")
        return data

    return open_member


_ZIP_KINDS = {stat.S_IFLNK: "symlink", stat.S_IFCHR: "device", stat.S_IFBLK: "device", stat.S_IFIFO: "FIFO", stat.S_IFSOCK: "socket"}


def _zip_members(source: Path) -> Generator[_Member]:
    """Zip members with the file type their Unix mode bits declare (zip has no hard links)."""
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            kind = _ZIP_KINDS.get(stat.S_IFMT(info.external_attr >> 16), "dir" if info.is_dir() else "file")
            opener = None if kind != "file" else (lambda info=info: archive.open(info))
            yield info.filename, kind, opener


# -- placement ----------------------------------------------------------------


def check_supply(sources: Sequence[Path], *, mission_type: str | None = None) -> tuple[MissionDefinition, ...]:
    """Validate ``sources`` as :func:`supply_definitions` would, writing nothing to the project.

    Refuses what :func:`read_supply` refuses and an id that two sources both supply.
    """
    with tempfile.TemporaryDirectory(prefix=_STAGING_PREFIX) as scratch:
        return _read_all(sources, Path(scratch), mission_type)


def _read_all(sources: Sequence[Path], staging: Path, mission_type: str | None = None) -> tuple[MissionDefinition, ...]:
    return tuple(definition for definition, _ in _read_sourced(sources, staging, mission_type))


def _read_sourced(sources: Sequence[Path], staging: Path, mission_type: str | None) -> list[tuple[MissionDefinition, str]]:
    """Every staged definition with the pack it is taken from (:func:`supplied_pack`)."""
    definitions: list[tuple[MissionDefinition, str]] = []
    for index, source in enumerate(sources):
        area = staging / str(index)
        area.mkdir()
        definitions.extend((definition, supplied_pack(source, mission_type, definition)) for definition in read_supply(source, area, mission_type=mission_type))
    seen: set[str] = set()
    for definition, _ in definitions:
        if definition.id in seen:
            raise MissionDefinitionDuplicateError(f"Mission Type {definition.id!r} is supplied twice in one request; nothing was placed")
        seen.add(definition.id)
    return definitions


def supplied_pack(source: Path, mission_type: str | None, definition: MissionDefinition) -> str:
    """The pack a supplied definition is taken from: a pack root's ``pack.yaml`` ``name`` (else its directory name), else the type's id."""
    if mission_type is None:
        return definition.id
    name = _lenient_yaml(source / "pack.yaml").get("name")
    return name if isinstance(name, str) and name.strip() else source.resolve().name


#: What a supply records beside each definition it places: given the definition and its pack (see :func:`supplied_pack`).
SupplyRecord = Callable[[MissionDefinition, str], Mapping[str, object]]


def supply_definitions(
    project_root: Path, sources: Sequence[Path], *, mission_type: str | None = None, record: SupplyRecord | None = None
) -> tuple[MissionDefinition, ...]:
    """Place the definitions in ``sources`` into ``project_root``'s ``.kittify/mission-types/<id>/``.

    With ``mission_type``, each source is a pack root and only that type is taken
    from it, with the lifecycle and guards it references (:func:`read_supply`).

    All or nothing: every source is staged in a temporary directory beside the
    destination and validated there; an id already supplied is refused
    (:class:`MissionDefinitionDuplicateError`) and left as it was; only then is
    each definition renamed into place. Any refusal leaves no partial tree.
    Returns the placed definitions, read from their new home.

    ``record`` says what Core records beside each placed definition, in its
    ``provenance.yaml`` with the digest it was recorded for (the execution grant of
    ``--trust-assets``, :mod:`specify_cli.core.execution_grants`). A ``provenance.yaml``
    the supply itself carries is never kept: only Core writes that record.
    """
    destination = project_root / SUPPLIED_DEFINITIONS_DIR
    _refuse_symlinked_destination(project_root, destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=_STAGING_PREFIX, dir=destination.parent))
    try:
        sourced = _read_sourced(sources, staging, mission_type)
        staged = tuple(definition for definition, _ in sourced)
        _refuse_present(staged, destination)
        for definition, pack in sourced:
            _write_supply_record(definition, record(definition, pack) if record is not None else {})
        destination.mkdir(exist_ok=True)
        _rename_into_place(staged, destination)
    finally:
        remove_tool_owned_tree(staging, tool_root=destination.parent, reason="Mission Type supply staging")
    return tuple(_load_named(destination / definition.id, definition.id) for definition in staged)


def _write_supply_record(definition: MissionDefinition, recorded: Mapping[str, object]) -> None:
    """Write Core's supply record beside a staged definition, or remove a carried one when there is nothing to record."""
    assert definition.root is not None  # staged definitions are read from a directory
    path = definition.root / PROVENANCE_FILE
    if path.is_symlink() or path.exists():
        path.unlink()
    if recorded:
        document = {"id": definition.id, "sha256": definition.digest, **json.loads(json.dumps(dict(recorded)))}
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def _refuse_symlinked_destination(project_root: Path, destination: Path) -> None:
    """Refuse when ``.kittify`` or ``.kittify/mission-types`` is a symlink: supply writes only inside the project."""
    for path in (destination.parent, destination):
        if path.is_symlink():
            relative = path.relative_to(project_root).as_posix()
            raise MissionDefinitionSupplyUnsafeError(
                f"{relative} is a symlink (to {os.readlink(path)}); a supply is written only inside the project, so replace it with a directory; nothing was placed"
            )


def _refuse_present(staged: Sequence[MissionDefinition], destination: Path) -> None:
    for definition in staged:
        existing = destination / definition.id
        if existing.exists() or existing.is_symlink():
            raise MissionDefinitionDuplicateError(
                f"Mission Type {definition.id!r} is already supplied at {(SUPPLIED_DEFINITIONS_DIR / definition.id).as_posix()}/; "
                "nothing was overwritten. Remove that directory first to supply a different definition."
            )


def _rename_into_place(staged: Sequence[MissionDefinition], destination: Path) -> None:
    placed: list[tuple[Path, Path]] = []
    try:
        for definition in staged:
            assert definition.root is not None  # staged definitions are read from a directory
            target = destination / definition.id
            os.rename(definition.root, target)
            placed.append((target, definition.root))
    except OSError:
        for target, origin in reversed(placed):
            os.rename(target, origin)
        raise
