"""Core runtime types and YAML mission-template loading."""

# Internalized from spec-kitty-runtime 0.4.3 as part of
# `shared-package-boundary-cutover-01KQ22DS` (mission). See
# `runtime-standalone-package-retirement-01KQ20Z8` for the upstream
# public-API inventory.
from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

# ``specify_cli`` sits above ``runtime`` in the layer stack (runtime <-
# specify_cli), so importing ``specify_cli.core.*`` here is allowed and
# matches sibling modules (e.g. ``planner.py`` imports
# ``specify_cli.core.constants``). The runtime/CLI-presentation boundary
# forbids ``specify_cli.cli`` imports and retains ``specify_cli.next`` in its
# forbidden prefixes as a belt-and-suspenders guard: that re-export shim was
# deleted by mission unshim-wave2-01KWMCAX (canonical home ``runtime.next``),
# so the prefix also blocks any re-created package.
from specify_cli.core.errors import StructuredError


class MissionRuntimeError(StructuredError):
    """Raised for runtime loading/planning errors.

    Subclasses carry a stable ``error_code`` (NFR-007, #1893) so consumers
    branch on the typed value / code rather than substring-matching the
    message text.
    """

    error_code: str = "MISSION_RUNTIME_ERROR"


class MissionTemplateHasNoStepsError(MissionRuntimeError):
    """Raised when a mission template defines no steps.

    Distinguished from generic malformed-template errors by ``error_code`` so
    the loader can classify it deterministically instead of matching the
    ``"has no steps"`` substring.
    """

    error_code = "MISSION_TEMPLATE_HAS_NO_STEPS"


# ---------------------------------------------------------------------------
# Context contract types (V1)
# ---------------------------------------------------------------------------


class ContextType(BaseModel):
    """Describes a single context type required, optional, or emitted by a step."""

    model_config = ConfigDict(frozen=True)

    type: str = Field(..., min_length=1, description="Context type name (e.g., 'feature_binding')")
    deterministic: bool = Field(default=True, description="True if this context resolves deterministically (offline, local-first)")
    cardinality: Literal["one", "many"] = Field(default="one", description="Expected binding count: 'one' for single binding, 'many' for multiple")
    validation: dict[str, Any] | None = Field(default=None, description="Validation rules like artifact_exists, path_exists, slug_format")
    resolver_ref: str | None = Field(default=None, description="Reference to custom resolver for unknown types")

    def validate_binding(self, value: Any) -> tuple[bool, str | None]:
        """Validate a bound value against this context type's rules.

        Delegates to the canonical ``engine.validate_binding`` implementation so
        that ``ContextType.validate_binding()`` and the engine-level
        ``validate_binding()`` always agree on outcomes.

        Args:
            value: The value to validate against validation rules

        Returns:
            (is_valid, error_message) - tuple where is_valid is True if validation passes,
            error_message is None on success or contains the error message on failure
        """
        # Avoid circular import at module level — engine imports schema.
        from runtime.next._internal_runtime.engine import validate_binding as _engine_validate

        return _engine_validate(value, self)


class StepContextContract(BaseModel):
    """Contract describing context bindings for a mission step."""

    model_config = ConfigDict(frozen=True)

    requires: list[ContextType] = Field(default_factory=list, description="Contexts that MUST resolve before step execution")
    optional: list[ContextType] = Field(default_factory=list, description="Contexts that may enrich step but are not blocking")
    emits: list[ContextType] = Field(default_factory=list, description="Contexts produced/updated on step completion")

    @field_validator("requires", "optional", "emits")
    @classmethod
    def validate_context_types(cls, v: list[ContextType]) -> list[ContextType]:
        """Schema-level validation of context types at parse-time.

        Enforces that unknown context types have a resolver_ref (or are registered builtins).
        """
        registry = ContextTypeRegistry()
        for ctx_type in v:
            # Check if the type is known (registered or has explicit resolver)
            if not registry.is_registered(ctx_type.type) and not ctx_type.resolver_ref:
                raise ValueError(f"Unknown context type '{ctx_type.type}' - must be registered in ContextTypeRegistry or have resolver_ref provided")
        return v


# ---------------------------------------------------------------------------
# Context Type Registry (V1 baseline)
# ---------------------------------------------------------------------------


class ContextTypeRegistry:
    """Registry of built-in and custom context types."""

    # V1 baseline context types
    _BUILTIN_TYPES = {
        "feature_binding": ContextType(type="feature_binding", deterministic=True, cardinality="one"),
        "spec_artifact": ContextType(type="spec_artifact", deterministic=True, cardinality="one", validation={"artifact_exists": True}),
        "plan_artifact": ContextType(type="plan_artifact", deterministic=True, cardinality="one", validation={"artifact_exists": True}),
        "tasks_artifact": ContextType(type="tasks_artifact", deterministic=True, cardinality="one", validation={"artifact_exists": True}),
        "wp_binding": ContextType(type="wp_binding", deterministic=True, cardinality="many"),
        "target_branch": ContextType(type="target_branch", deterministic=True, cardinality="one", validation={"slug_format": "[a-z0-9-]+"}),
        "contracts_dir": ContextType(type="contracts_dir", deterministic=True, cardinality="one", validation={"path_exists": True}),
        "research_artifact": ContextType(type="research_artifact", deterministic=True, cardinality="one", validation={"artifact_exists": True}),
    }

    def __init__(self, custom_types: dict[str, ContextType] | None = None):
        """Initialize registry with optional custom types."""
        self._types = deepcopy(self._BUILTIN_TYPES)
        if custom_types:
            self._types.update(custom_types)

    def is_registered(self, name: str) -> bool:
        """Check if a context type is registered."""
        return name in self._types


# ---------------------------------------------------------------------------
# Mission template types
# ---------------------------------------------------------------------------


class MissionMeta(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    version: str = Field(..., min_length=1)
    description: str = Field(default="")


#: The reserved terminal a Mission-level transition may go to (Charter ADR-0050 decision 11).
END = "end"
#: The event of a transition that states none (Charter ADR-0050: an absent event counts as ``next``);
#: an authored or reported ``next`` is that transition.
DEFAULT_EVENT = "next"


class PromptTransitionGuard(BaseModel):
    """A guard a step transition names, resolved from the recorded definition so the frozen run carries it whole.

    ``ref`` is the guard's bare id and ``implemented_by`` its implementation
    (``builtin:<name>``); ``config`` and ``blocking`` are the transition's entry, and
    ``on_indeterminate`` the guard definition's (``None``: not declared, which blocks).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: str = Field(..., min_length=1)
    implemented_by: str = Field(..., min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)
    blocking: bool = True
    on_indeterminate: str | None = None


class PromptTransition(BaseModel):
    """A Mission-level transition a step declares: to a step id or :data:`END`, on an event or on none, behind its guards.

    Closed (``extra="forbid"``): a key it does not carry, in a hand-edited frozen
    template, is refused rather than dropped, so the transition is never taken without it.
    ``guards`` is empty for an unguarded transition (every template frozen before
    guards existed); among the transitions on one event, exactly one whose guards
    pass is taken (``engine.select_transition``).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    to: str = Field(..., min_length=1)
    event: str | None = None
    guards: list[PromptTransitionGuard] = Field(default_factory=list)


class PromptStep(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    description: str = Field(default="")
    prompt: str | None = None
    prompt_template: str | None = None
    expected_output: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    agent_profile: str | None = Field(
        default=None,
        validation_alias=AliasChoices("agent-profile", "agent_profile"),
        serialization_alias="agent-profile",
        description="Profile id carried as this step's profile hint.",
    )
    contract_ref: str | None = Field(
        default=None,
        description="Optional ID of a step contract this step refers to (carried as authored).",
    )
    transitions: list[PromptTransition] | None = Field(
        default=None,
        min_length=1,
        description=(
            "The transitions the step declares; None when it declares none (see effective_transitions). "
            "An empty list is refused, as the definition loader refuses it, rather than read as the implicit transition."
        ),
    )


def effective_transitions(steps: Sequence[PromptStep], step_id: str) -> tuple[PromptTransition, ...]:
    """The transitions that leave ``step_id`` in ``steps``: those it declares, else the implicit one.

    A step that declares none goes to the next step of ``steps`` on no event, and the
    last step goes to :data:`END`. A template frozen before transitions existed has
    none declared, so it runs in its listed order, as it always did. An id not in
    ``steps`` has no transition.
    """
    ids = [step.id for step in steps]
    if step_id not in ids:
        return ()
    index = ids.index(step_id)
    declared = steps[index].transitions
    if declared:
        return tuple(declared)
    return (PromptTransition(to=ids[index + 1] if index + 1 < len(ids) else END),)


class MissionPolicySnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    strictness: Literal["off", "medium", "max"] = "medium"
    default_route: str = "same_llm_context"
    extras: dict[str, Any] = Field(default_factory=dict)


class MissionTemplate(BaseModel):
    model_config = ConfigDict(frozen=True)

    mission: MissionMeta
    steps: list[PromptStep] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Discovery types
# ---------------------------------------------------------------------------


class DiscoveredMission(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    path: str
    origin: str
    precedence_tier: str
    selected: bool = True


# ---------------------------------------------------------------------------
# Mission pack manifest types
# ---------------------------------------------------------------------------


class MissionPackMeta(BaseModel):
    """Pack-level metadata."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(..., min_length=1)
    version: str = Field(..., min_length=1)
    description: str = Field(default="")


class MissionPackEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str = Field(..., min_length=1)
    path: str = Field(..., min_length=1)


class MissionPackManifest(BaseModel):
    model_config = ConfigDict(frozen=True)

    pack: MissionPackMeta
    missions: list[MissionPackEntry] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Runtime context types
# ---------------------------------------------------------------------------


class StepContextBundle(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    mission_key: str
    step_id: str
    step_title: str
    step_description: str
    expected_output: str | None = None
    policy_snapshot: MissionPolicySnapshot
    actor_context: dict[str, Any] = Field(default_factory=dict)


class NextDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["step", "blocked", "terminal"]
    run_id: str
    mission_key: str
    step_id: str | None = None
    step_title: str | None = None
    prompt: str | None = None
    context: StepContextBundle | None = None
    reason: str | None = None
    #: A stable code for a refusal the planner names (``blocked``); ``None`` otherwise.
    error_code: str | None = None


class MissionRunSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    mission_key: str
    template_path: str  # resolved file path for drift detection
    template_hash: str  # SHA-256 of frozen YAML
    policy_snapshot: MissionPolicySnapshot = Field(default_factory=MissionPolicySnapshot)
    completed_steps: list[str] = Field(default_factory=list)
    issued_step_id: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    blocked_reason: str | None = None
    #: Where the run goes next, set when a completed step takes a transition: a step id
    #: (issued next, even one completed before: a declared back-edge) or :data:`END`.
    #: ``None`` in a run that has taken no transition yet, or one written before
    #: transitions existed; the planner then follows the listed order.
    position: str | None = None
    #: The declared events the issued step may be completed on, and the id of the
    #: decision that asks for one; ``None`` while no such step is issued.
    pending_decision_id: str | None = None

    # NEW — back-references to the concrete Mission (FR-024/FR-025)
    # Optional for backward-compat: existing on-disk state.json files load with None defaults.
    mission_id: str | None = None  # canonical ULID from meta.json
    mission_slug: str | None = None  # human-readable slug

    @property
    def untouched(self) -> bool:
        """True when the run has never advanced: no step completed, issued or blocked."""
        return not self.completed_steps and self.issued_step_id is None and self.blocked_reason is None


# ---------------------------------------------------------------------------
# Template loading
# ---------------------------------------------------------------------------


def load_mission_template_file(path: Path) -> MissionTemplate:
    """Load a mission template from a mission.yaml file."""
    if not path.exists():
        raise MissionRuntimeError(f"Mission template not found: {path}")

    with open(path, encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    if not isinstance(raw, dict):
        raise MissionRuntimeError(f"Mission template must be a mapping: {path}")

    # Allow lightweight shorthand with top-level key/name/version.
    if "mission" not in raw:
        mission_meta = {
            "key": raw.get("key") or raw.get("name") or path.parent.name,
            "name": raw.get("name") or path.parent.name,
            "version": str(raw.get("version", "1.0.0")),
            "description": raw.get("description", ""),
        }
        raw = {
            "mission": mission_meta,
            "steps": raw.get("steps", []),
        }

    template = MissionTemplate.model_validate(raw)
    if not template.steps:
        raise MissionTemplateHasNoStepsError(f"Mission template has no steps: {path}")
    return template
