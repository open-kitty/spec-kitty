"""Unit tests for the internalized mission runtime's own modules.

Each section drives one module of ``runtime.next._internal_runtime`` (the emitter
seam, discovery and its precedence tiers, the planner's decision order, schema
validation, binding validation) with in-memory inputs: what it returns, and what it refuses.

Pure unit tests: no subprocess, no network, no wall-clock sensitivity.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from pydantic import ValidationError

from kernel.clock import now_utc, now_utc_iso
from runtime.next._internal_runtime.schema import load_mission_template_file
from runtime.next._internal_runtime import (
    MissionPolicySnapshot,
    MissionRunRef,
    NullEmitter,
    next_step,
    start_mission_run,
)
from runtime.next._internal_runtime import engine as engine_mod
from runtime.next._internal_runtime import events as events_mod
from runtime.next._internal_runtime import planner as planner_mod
from runtime.next._internal_runtime.engine import (
    validate_binding,
)
from runtime.next._internal_runtime.planner import plan_next
from runtime.next._internal_runtime.schema import (
    ContextType,
    ContextTypeRegistry,
    MissionMeta,
    MissionRunSnapshot,
    MissionRuntimeError,
    MissionTemplate,
    PromptStep,
    PromptTransition,
    StepContextContract,
)


# ---------------------------------------------------------------------------
# Helpers: build a writable mission template + project directory
# ---------------------------------------------------------------------------


pytestmark = [pytest.mark.unit, pytest.mark.fast]


def _write_simple_mission(root: Path, key: str = "cov-mission") -> Path:
    """Write a minimal mission template at ``<root>/<key>/mission.yaml``."""
    mission_dir = root / key
    mission_dir.mkdir(parents=True, exist_ok=True)
    mission_yaml = mission_dir / "mission.yaml"
    mission_yaml.write_text(
        yaml.safe_dump(
            {
                "mission": {
                    "key": key,
                    "name": "Coverage Mission",
                    "version": "1.0.0",
                },
                "steps": [
                    {
                        "id": "discover",
                        "title": "Discover",
                        "description": "Initial discovery step.",
                        "prompt": "Run discovery.",
                    },
                    {
                        "id": "specify",
                        "title": "Specify",
                        "depends_on": ["discover"],
                        "description": "Spec step.",
                        "prompt": "Write the spec.",
                    },
                ],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return mission_yaml


def _make_simple_template() -> MissionTemplate:
    return MissionTemplate(
        mission=MissionMeta(key="t", name="T", version="1.0.0"),
        steps=[
            PromptStep(id="s1", title="Step 1", prompt="Do 1."),
            PromptStep(id="s2", title="Step 2", depends_on=["s1"], prompt="Do 2."),
        ],
    )


# ---------------------------------------------------------------------------
# Runtime emitter seam: factory, registry, NullEmitter.for_mission
# (contracts/emitter-seam.md rules S1-S6, mission dead-port-disposition-01M1VRA2)
# ---------------------------------------------------------------------------

_SEAM_KWARGS: dict[str, str] = {"mission_slug": "m", "mission_type": "software-dev"}
_MISSION_ULID = "01KT3YBDABCDEFGHIJKLMNOP"


@pytest.fixture
def clean_emitter_factory() -> Any:
    """Guarantee no registered factory leaks into or out of a seam test (S4)."""
    events_mod.reset_runtime_emitter_factory()
    yield
    events_mod.reset_runtime_emitter_factory()


@pytest.mark.usefixtures("clean_emitter_factory")
def test_factory_returns_null_emitter_by_default(tmp_path: Path) -> None:
    # S1 + S5 degrade path (no meta.json -> mission_id None)
    result = events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert isinstance(result, NullEmitter)
    assert result.mission_slug == "m"
    assert result.mission_type == "software-dev"
    assert result.mission_id is None


@pytest.mark.usefixtures("clean_emitter_factory")
def test_factory_honors_registered_factory(tmp_path: Path) -> None:
    # S3: registered callable is invoked with the same keywords, return passed through
    sentinel = object()
    received: list[dict[str, Any]] = []

    def _factory(**kwargs: Any) -> Any:
        received.append(kwargs)
        return sentinel

    events_mod.register_runtime_emitter_factory(_factory)
    result = events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert result is sentinel
    assert received == [{"feature_dir": tmp_path, "mission_slug": "m", "mission_type": "software-dev"}]


@pytest.mark.usefixtures("clean_emitter_factory")
def test_factory_reset_restores_default(tmp_path: Path) -> None:
    # S4
    sentinel = object()
    events_mod.register_runtime_emitter_factory(lambda **_: sentinel)
    assert events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS) is sentinel

    events_mod.reset_runtime_emitter_factory()
    result = events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert isinstance(result, NullEmitter)


@pytest.mark.usefixtures("clean_emitter_factory")
@pytest.mark.parametrize(
    "gate_var",
    [
        "SPEC_KITTY_NO_MOMENT_HANDLERS",
        "SPEC_KITTY_SYNC_DISABLE",
        "SPEC_KITTY_SYNC_MINIMAL_IMPORT",  # deprecated alias, honored until post-launch (#3980)
    ],
)
@pytest.mark.parametrize("gate_value", ["1", "true", "yes"])
def test_factory_moment_handler_gate_wins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gate_var: str, gate_value: str) -> None:
    # S2: env gate read at call time; registered factory must not be called.
    # #3980: the seam consumes the canonical moment-handler gate, so its own
    # name, the kill switch, and the deprecated alias all disarm it.
    def _must_not_be_called(**_: Any) -> Any:
        raise AssertionError("must not be called")

    events_mod.register_runtime_emitter_factory(_must_not_be_called)
    monkeypatch.setenv(gate_var, gate_value)

    result = events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert isinstance(result, NullEmitter)
    assert result.mission_slug == "m"


@pytest.mark.usefixtures("clean_emitter_factory")
def test_factory_gate_off_value_does_not_shadow_registered_factory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # S2 complement: a falsy gate value leaves the registry in charge (S3)
    sentinel = object()
    events_mod.register_runtime_emitter_factory(lambda **_: sentinel)
    monkeypatch.setenv("SPEC_KITTY_SYNC_MINIMAL_IMPORT", "0")

    result = events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert result is sentinel


@pytest.mark.usefixtures("clean_emitter_factory")
def test_register_runtime_emitter_factory_same_object_twice_is_idempotent() -> None:
    """Re-registering the exact
    same factory object (e.g. a module re-import) is a no-op, not an error."""

    def _factory(**_: Any) -> Any:
        return object()

    events_mod.register_runtime_emitter_factory(_factory)
    events_mod.register_runtime_emitter_factory(_factory)  # must not raise


@pytest.mark.usefixtures("clean_emitter_factory")
def test_register_runtime_emitter_factory_classmethod_reregistration_is_idempotent() -> None:
    """Red-first regression: the module's own documented registration form is

        register_runtime_emitter_factory(MyProducer.for_mission)

    a *classmethod*. Every attribute access on a classmethod mints a fresh
    bound-method object (``MyProducer.for_mission is MyProducer.for_mission``
    is ``False``), so an identity (``is``) guard treats a benign re-import of
    the exact same producer as a conflicting registrant. This must be a
    no-op, exactly like re-registering the same plain-function object above.
    """

    class ZeitgeistRuntimeEmitterProducer:
        """Realistic producer shape: constructs the seam via a classmethod,
        mirroring the documented registration example at this module's
        registry-seam comment block."""

        def __init__(self, *, mission_slug: str, mission_type: str) -> None:
            self.mission_slug = mission_slug
            self.mission_type = mission_type

        @classmethod
        def for_mission(cls, *, feature_dir: Path, mission_slug: str, mission_type: str) -> ZeitgeistRuntimeEmitterProducer:
            del feature_dir
            return cls(mission_slug=mission_slug, mission_type=mission_type)

    # Sanity check on the premise: repeated attribute access on a classmethod
    # is never the same object.
    assert ZeitgeistRuntimeEmitterProducer.for_mission is not ZeitgeistRuntimeEmitterProducer.for_mission

    events_mod.register_runtime_emitter_factory(ZeitgeistRuntimeEmitterProducer.for_mission)
    # A second import tail re-running the same registration line must not raise.
    events_mod.register_runtime_emitter_factory(ZeitgeistRuntimeEmitterProducer.for_mission)


@pytest.mark.usefixtures("clean_emitter_factory")
def test_register_runtime_emitter_factory_rejects_a_conflicting_registrant() -> None:
    """Registering a *different* factory while one is already registered is
    almost always an accidental double-registration -- reject it."""

    def _first(**_: Any) -> Any:
        return object()

    def _second(**_: Any) -> Any:
        return object()

    events_mod.register_runtime_emitter_factory(_first)

    with pytest.raises(RuntimeError, match="already registered"):
        events_mod.register_runtime_emitter_factory(_second)


@pytest.mark.usefixtures("clean_emitter_factory")
def test_register_runtime_emitter_factory_rejects_a_conflicting_classmethod_registrant() -> None:
    """Guard against over-correction into last-writer-wins: a genuinely
    *different* producer's classmethod (different ``__module__``/
    ``__qualname__``) must still raise, even though both registrants are
    classmethod-bound methods rather than plain functions."""

    class FirstProducer:
        @classmethod
        def for_mission(cls, *, feature_dir: Path, mission_slug: str, mission_type: str) -> FirstProducer:
            del feature_dir, mission_slug, mission_type
            return cls()

    class SecondProducer:
        @classmethod
        def for_mission(cls, *, feature_dir: Path, mission_slug: str, mission_type: str) -> SecondProducer:
            del feature_dir, mission_slug, mission_type
            return cls()

    events_mod.register_runtime_emitter_factory(FirstProducer.for_mission)

    with pytest.raises(RuntimeError, match="already registered"):
        events_mod.register_runtime_emitter_factory(SecondProducer.for_mission)


@pytest.mark.usefixtures("clean_emitter_factory")
def test_register_runtime_emitter_factory_rejects_a_non_callable() -> None:
    with pytest.raises(TypeError, match="callable"):
        events_mod.register_runtime_emitter_factory(cast(Any, "not-a-callable"))


@pytest.mark.usefixtures("clean_emitter_factory")
def test_runtime_emitter_for_mission_degrades_to_null_when_factory_raises(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """A registered factory whose constructor raises must degrade to the
    null seam instead of propagating and killing the caller (e.g.
    ``spec-kitty next``); the failure is logged at WARNING, not silent."""

    def _raising_factory(**_: Any) -> Any:
        raise RuntimeError("producer constructor exploded")

    events_mod.register_runtime_emitter_factory(_raising_factory)

    with caplog.at_level("WARNING"):
        result = events_mod.runtime_emitter_for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert isinstance(result, NullEmitter)
    assert result.mission_slug == "m"
    assert any("registered factory" in record.message for record in caplog.records)


def test_for_mission_resolves_mission_id_from_meta(tmp_path: Path) -> None:
    # S5 success path
    (tmp_path / "meta.json").write_text('{"mission_id":"' + _MISSION_ULID + '"}', encoding="utf-8")

    emitter = NullEmitter.for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert emitter.mission_id == _MISSION_ULID
    assert emitter.mission_slug == "m"
    assert emitter.mission_type == "software-dev"
    assert emitter.correlation_id == ""


def test_for_mission_degrades_on_corrupt_meta(tmp_path: Path) -> None:
    # S5 degrade path: corrupt meta.json never raises out of the seam
    (tmp_path / "meta.json").write_text("{not json", encoding="utf-8")

    emitter = NullEmitter.for_mission(feature_dir=tmp_path, **_SEAM_KWARGS)

    assert emitter.mission_id is None
    assert emitter.mission_slug == "m"


def test_null_emitter_seed_and_emits_never_raise() -> None:
    # S6: every method is a no-op that tolerates arbitrary input
    emitter = NullEmitter()
    emit_methods = [name for name in dir(events_mod.RuntimeEventEmitter) if name.startswith("emit_")]
    # R-2: the Protocol is exactly four emit_* methods (eight until ruling (c) retired the
    # decision-input, significance and decision-timeout emitters).
    assert len(emit_methods) == 4

    emitter.seed_from_snapshot(object())
    for name in emit_methods:
        assert getattr(emitter, name)(object()) is None


def test_null_emitter_bare_constructor_unchanged() -> None:
    # Backwards compatibility for the NullEmitter() / NullEmitter("c") call sites
    bare = NullEmitter()
    assert bare.correlation_id == ""
    assert bare.mission_slug == ""
    assert bare.mission_type == ""
    assert bare.mission_id is None

    with_corr = NullEmitter("c")
    assert with_corr.correlation_id == "c"
    assert with_corr.mission_slug == ""
    assert with_corr.mission_type == ""
    assert with_corr.mission_id is None


def test_null_emitter_for_mission_not_on_protocol() -> None:
    # R-2: the Protocol stays at the eight emit_* methods; construction/seeding are
    # bridge-side concerns on the object the factory returns.
    protocol_names = set(vars(events_mod.RuntimeEventEmitter))
    assert "for_mission" not in protocol_names
    assert "seed_from_snapshot" not in protocol_names
    # R-7: ``for_mission`` is the only named constructor; no legacy alias exists.
    classmethods = {name for name, value in vars(NullEmitter).items() if isinstance(value, classmethod)}
    assert classmethods == {"for_mission"}


# ---------------------------------------------------------------------------
# discovery: full traversal of the precedence chain + warnings
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# discovery: org tier -- Walk A (WP04, FR-007/FR-008, mission
# up-org-template-fsm-01M06F9K). ``org_roots`` is a plain, already-resolved
# list on DiscoveryContext -- this module never calls resolve_org_roots
# itself; the production wiring sites (runtime_bridge_io.py,
# specify_cli/mission_loader/command.py) populate it via the lazy
# charter.drg facade before constructing the context (DEC-004).
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# planner.plan_next: each branch of the decision tree
# ---------------------------------------------------------------------------


def test_plan_next_blocked_takes_priority() -> None:
    template = _make_simple_template()
    snap = MissionRunSnapshot(
        run_id="r1",
        mission_key="t",
        template_path="x",
        template_hash="h",
        blocked_reason="manual block",
    )
    decision = plan_next(snap, template, MissionPolicySnapshot())
    assert decision.kind == "blocked"
    assert decision.reason == "manual block"


def test_plan_next_template_drift_blocks(tmp_path: Path) -> None:
    template = _make_simple_template()
    live = tmp_path / "mission.yaml"
    live.write_text("key: value\n", encoding="utf-8")
    snap = MissionRunSnapshot(
        run_id="r1",
        mission_key="t",
        template_path=str(live),
        template_hash="0" * 64,  # bogus hash -> drift
    )
    decision = plan_next(snap, template, MissionPolicySnapshot(), live_template_path=live)
    assert decision.kind == "blocked"
    assert "drift" in (decision.reason or "").lower() or "Template changed" in (decision.reason or "")


def test_plan_next_template_drift_skipped_when_live_missing(tmp_path: Path) -> None:
    template = _make_simple_template()
    live = tmp_path / "missing.yaml"
    snap = MissionRunSnapshot(
        run_id="r1",
        mission_key="t",
        template_path=str(live),
        template_hash="0" * 64,
    )
    decision = plan_next(snap, template, MissionPolicySnapshot(), live_template_path=live)
    # No drift error because live file doesn't exist
    assert decision.kind == "step"


def test_plan_next_terminal_when_all_steps_completed() -> None:
    template = _make_simple_template()
    snap = MissionRunSnapshot(
        run_id="r1",
        mission_key="t",
        template_path="x",
        template_hash="h",
        completed_steps=["s1", "s2"],
    )
    decision = plan_next(snap, template, MissionPolicySnapshot())
    assert decision.kind == "terminal"


def test_plan_next_blocks_when_dag_unschedulable() -> None:
    # Step s2 depends on s1, but s1 is the issued step (not yet completed).
    template = _make_simple_template()
    snap = MissionRunSnapshot(
        run_id="r1",
        mission_key="t",
        template_path="x",
        template_hash="h",
        issued_step_id="s1",
        completed_steps=[],
    )
    decision = plan_next(snap, template, MissionPolicySnapshot())
    # Both s1 (issued) and s2 (depends_on s1) are filtered out -> blocked.
    assert decision.kind == "blocked"
    assert "unmet dependencies" in (decision.reason or "").lower()


def test_plan_next_step_default_prompt_falls_back() -> None:
    # PromptStep without explicit prompt uses fallback prompt template.
    template = MissionTemplate(
        mission=MissionMeta(key="t", name="T", version="1.0.0"),
        steps=[PromptStep(id="s1", title="Title")],
    )
    snap = MissionRunSnapshot(
        run_id="r1",
        mission_key="t",
        template_path="x",
        template_hash="h",
    )
    decision = plan_next(snap, template, MissionPolicySnapshot())
    assert decision.kind == "step"
    assert "Title" in (decision.prompt or "")


# ---------------------------------------------------------------------------
# schema: ContextType / ContextTypeRegistry / load_mission_template_file edges
# ---------------------------------------------------------------------------


def test_context_type_registry_lists_builtins() -> None:
    reg = ContextTypeRegistry()
    assert reg.is_registered("feature_binding")
    assert not reg.is_registered("totally-made-up")


def test_step_context_contract_rejects_unknown_type_without_resolver() -> None:
    with pytest.raises(ValidationError):
        StepContextContract(requires=[ContextType(type="zzz_unknown_xyz")])


def test_load_mission_template_file_missing(tmp_path: Path) -> None:
    with pytest.raises(MissionRuntimeError, match="not found"):
        load_mission_template_file(tmp_path / "missing.yaml")


def test_load_mission_template_file_rejects_non_mapping(tmp_path: Path) -> None:
    bad = tmp_path / "mission.yaml"
    bad.write_text("- list\n- here\n", encoding="utf-8")
    with pytest.raises(MissionRuntimeError, match="must be a mapping"):
        load_mission_template_file(bad)


def test_load_mission_template_file_rejects_no_steps(tmp_path: Path) -> None:
    bad = tmp_path / "mission.yaml"
    bad.write_text(
        yaml.safe_dump({"mission": {"key": "x", "name": "X", "version": "1.0.0"}}),
        encoding="utf-8",
    )
    with pytest.raises(MissionRuntimeError, match="no steps"):
        load_mission_template_file(bad)


def test_load_mission_template_file_normalizes_shorthand(tmp_path: Path) -> None:
    bad = tmp_path / "mission.yaml"
    bad.write_text(
        yaml.safe_dump(
            {
                "name": "Shorthand",
                "version": "1.0.0",
                "steps": [{"id": "s", "title": "S", "prompt": "p"}],
            }
        ),
        encoding="utf-8",
    )
    template = load_mission_template_file(bad)
    assert template.mission.key == "Shorthand"


# ---------------------------------------------------------------------------
# engine: validate_binding + lifecycle integration
# ---------------------------------------------------------------------------


def test_validate_binding_artifact_exists_pass(tmp_path: Path) -> None:
    f = tmp_path / "spec.md"
    f.write_text("hi", encoding="utf-8")
    ctx = ContextType(type="spec_artifact", validation={"artifact_exists": True})
    ok, err = validate_binding(str(f), ctx)
    assert ok
    assert err is None


def test_validate_binding_artifact_exists_fail(tmp_path: Path) -> None:
    ctx = ContextType(type="spec_artifact", validation={"artifact_exists": True})
    ok, err = validate_binding(str(tmp_path / "missing.md"), ctx)
    assert not ok
    assert err is not None


def test_validate_binding_no_validation_rules_passes() -> None:
    ctx = ContextType(type="feature_binding")
    ok, err = validate_binding("anything", ctx)
    assert ok
    assert err is None


def test_validate_binding_path_exists_pass(tmp_path: Path) -> None:
    ctx = ContextType(type="feature_binding", validation={"path_exists": True})
    ok, err = validate_binding(str(tmp_path), ctx)
    assert ok


def test_validate_binding_path_exists_fail(tmp_path: Path) -> None:
    ctx = ContextType(type="feature_binding", validation={"path_exists": True})
    ok, err = validate_binding(str(tmp_path / "no-dir"), ctx)
    assert not ok


def test_validate_binding_slug_format_pass() -> None:
    ctx = ContextType(type="feature_binding", validation={"slug_format": r"[a-z0-9-]+"})
    ok, err = validate_binding("my-feature-01", ctx)
    assert ok


def test_validate_binding_slug_format_fail() -> None:
    ctx = ContextType(type="feature_binding", validation={"slug_format": r"[a-z0-9-]+"})
    ok, err = validate_binding("INVALID Slug!", ctx)
    assert not ok


def test_validate_binding_unknown_rule_returns_error() -> None:
    ctx = ContextType(type="feature_binding", validation={"made_up_rule": True})
    ok, err = validate_binding("x", ctx)
    assert not ok
    assert err is not None
    assert "Unknown validation rule" in err


def test_validate_binding_artifact_exists_disabled() -> None:
    ctx = ContextType(type="spec_artifact", validation={"artifact_exists": False})
    # Disabled rule -> always passes.
    ok, err = validate_binding("/no/such/path", ctx)
    assert ok


def test_start_mission_run_then_next_step_full_flow(tmp_path: Path) -> None:
    """Walk a real mission template from start to its first issued step."""
    yaml_path = _write_simple_mission(tmp_path / "missions")
    run_store = tmp_path / "runs"
    run_ref = start_mission_run(
        template=load_mission_template_file(yaml_path),
        template_path=str(yaml_path),
        inputs={},
        policy_snapshot=MissionPolicySnapshot(),
        run_store=run_store,
        emitter=NullEmitter(),
    )
    assert isinstance(run_ref, MissionRunRef)

    decision = next_step(run_ref, agent_id="cov-agent", emitter=NullEmitter())
    assert decision.kind == "step"
    assert decision.step_id == "discover"


def test_next_step_failed_result_blocks_run(tmp_path: Path) -> None:
    yaml_path = _write_simple_mission(tmp_path / "missions")
    run_store = tmp_path / "runs"
    run_ref = start_mission_run(
        template=load_mission_template_file(yaml_path),
        template_path=str(yaml_path),
        inputs={"topic": "x"},
        policy_snapshot=MissionPolicySnapshot(),
        run_store=run_store,
        emitter=NullEmitter(),
    )
    # Issue first step (success path).
    next_step(run_ref, agent_id="a", emitter=NullEmitter())
    # Mark current step as failed -> blocked.
    decision = next_step(run_ref, agent_id="a", result="failed", emitter=NullEmitter())
    assert decision.kind == "blocked"
    assert "failed" in (decision.reason or "").lower()


def test_next_step_blocked_result_blocks_run(tmp_path: Path) -> None:
    yaml_path = _write_simple_mission(tmp_path / "missions")
    run_store = tmp_path / "runs"
    run_ref = start_mission_run(
        template=load_mission_template_file(yaml_path),
        template_path=str(yaml_path),
        inputs={"topic": "x"},
        policy_snapshot=MissionPolicySnapshot(),
        run_store=run_store,
        emitter=NullEmitter(),
    )
    next_step(run_ref, agent_id="a", emitter=NullEmitter())
    decision = next_step(run_ref, agent_id="a", result="blocked", emitter=NullEmitter())
    assert decision.kind == "blocked"
    assert "blocked" in (decision.reason or "").lower()


@pytest.mark.parametrize(
    ("transitions", "left_on"),
    [
        (None, "it is left on: no event (a plain success)."),
        ([PromptTransition(to="s2", event="yes"), PromptTransition(to="end")], "it is left on: 'yes', or no event (a plain success)."),
    ],
    ids=["plain-only", "event-and-plain"],
)
def test_an_undeclared_event_names_how_the_step_is_left(transitions: list[PromptTransition] | None, left_on: str) -> None:
    # #8524: with only the plain transition, the refusal once read "the events it declares are: , or none".
    template = MissionTemplate(
        mission=MissionMeta(key="t", name="T", version="1.0.0"),
        steps=[PromptStep(id="s1", title="Step 1", prompt="Do 1.", transitions=transitions), PromptStep(id="s2", title="Step 2", prompt="Do 2.")],
    )

    with pytest.raises(engine_mod.TransitionEventNotDeclaredError) as refused:
        engine_mod.select_transition(template, "s1", "more_evidence")

    assert str(refused.value).endswith(left_on)
