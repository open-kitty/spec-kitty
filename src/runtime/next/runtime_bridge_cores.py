"""Pure cores for ``runtime.next.runtime_bridge`` (#2531 WP06).

**Zero-dependency leaf.** This module is the bottom of the decomposition's
import DAG (research.md §Seams / §Import DAG): it may import stdlib,
``Lane``/decision types, and nothing else — in particular NEVER
``runtime_bridge_io`` / ``runtime_bridge_engine`` / ``runtime_bridge_composition``
/ ``runtime_bridge_identity``, and never a top-level edge back to the thin
residual ``runtime_bridge`` (C-007). Every function here is pure: no
filesystem, no git, no ``meta.json`` reads. Two pure clusters live here:

1. **The guard evaluation** (FR-009) — ``evaluate_guards(snapshot) -> list[str]``
   over the ``ArtifactPresenceSnapshot`` fact-port ``gather_artifact_presence``
   (``runtime_bridge_io.py``) produces. The port gathers; this module decides, from
   what the recorded definition declares for the step (``completes_when`` and its
   blocking outputs), never from a step id or a Mission Type id.

**Structural typing, not an import, for the snapshot shape.** ``evaluate_guards``
takes ``_ArtifactPresenceSnapshotLike`` — a :class:`typing.Protocol` defined
here, satisfied structurally by ``runtime_bridge_io.ArtifactPresenceSnapshot``
without this module importing that class (which would violate the "cores
imports nothing but stdlib" invariant above). mypy checks the shape match
across modules with no runtime coupling either direction.

2. **The Decision-builder** (T025/T026, FR-011) — ``DecisionEnvelope`` +
   ``step_or_blocked(envelope, guard_failures, *, prompt_exists) -> Decision``
   collapse the 29 open-coded ``Decision(...)`` constructions (and the 4x
   ``_state_to_action -> _build_prompt_or_error -> step-or-blocked`` triad)
   that used to be scattered across ``runtime_bridge.py``'s public
   entries (``decide_next_via_runtime``, ``query_current_state`` and the
   ``_map_runtime_decision`` cluster).
   The blocked/query/terminal branch is pure; the step
   branch is **port-injected** via ``prompt_exists`` because
   ``Decision.__post_init__`` (``decision.py:129``) stats disk
   (``Path(prompt).is_file()``) for ``kind="step"`` — production passes
   ``Path.is_file``, unit tests pass an in-memory stub (data-model.md
   §DecisionEnvelope). Neither ``DecisionEnvelope`` nor ``step_or_blocked``
   ever stamps ``timestamp``/``run_id`` themselves — those
   are threaded through by the residual caller (NFR-003).

De-godding effort: https://github.com/Priivacy-ai/spec-kitty/issues/2531
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from runtime.next.decision import (
    ANALYSIS_CURRENCY_UNAVAILABLE,
    ANALYSIS_REPORT_MISSING,
    ANALYSIS_REPORT_STALE,
    Decision,
    DecisionKind,
    InvalidStepDecision,
)

# ---------------------------------------------------------------------------
# Local literal duplicates of runtime_bridge's module constants — avoids a
# circular top-level import back into runtime_bridge for five small string
# literals (``runtime_bridge`` imports THIS module at its own top level).
# Mirrors the "small local constant, no cross-module coupling" convention
# already used by the WP03/WP04/WP05 seams for their own leaf constants (see
# e.g. ``runtime_bridge_io.py``'s ``KITTIFY_DIR`` / ``MISSION_RUNTIME_YAML``).
# ---------------------------------------------------------------------------
MISSING_ARTIFACT_MESSAGE = "Required artifact missing: {name}"

# WP07 (FR-016): the report ``record-analysis`` writes. A step that declares it a
# blocking output is held until it is current; the io seam gathers the injected
# currency verdict and this module only decides over it.
ANALYSIS_REPORT = "analysis-report.md"
ANALYSIS_MISSING_MESSAGE = "Analysis report missing: analysis-report.md has not been recorded"
ANALYSIS_STALE_MESSAGE = "Analysis report is stale: {name}"
ANALYSIS_UNAVAILABLE_MESSAGE = "Analysis currency could not be evaluated: no analysis-currency check is available"


# ---------------------------------------------------------------------------
# T022 — ArtifactPresenceSnapshot consumer: pure evaluate_guards(snapshot)
# ---------------------------------------------------------------------------


class _ArtifactPresenceSnapshotLike(Protocol):
    """Structural shape ``evaluate_guards`` needs from the FR-009 fact-port
    snapshot (data-model.md §ArtifactPresenceSnapshot / ``runtime_bridge_io.
    ArtifactPresenceSnapshot``), without importing that class — cores.py
    stays a stdlib-only pure leaf (research.md §Import DAG: no
    ``runtime_bridge_io`` import here). Satisfied structurally; mypy checks
    the match across modules with no runtime coupling either direction.

    ``wp_advance_ready`` is populated by ``_check_cli_guards`` and
    ``_check_composed_action_guard`` (not by ``gather_artifact_presence``
    itself) from the ``runtime_bridge_guards._should_advance_wp_step`` I/O read,
    without adding a new gather concern to the WP05 port or its
    already-green test suite.

    ``blocking_artifact_names`` is what the recorded definition declares blocking for the
    step; ``None`` when the Mission recorded no definition. ``analysis_currency`` is
    gathered only for a step that declares ``analysis-report.md`` blocking.

    Declared via read-only ``@property`` getters (not plain attribute
    annotations) so this Protocol is satisfied by ``ArtifactPresenceSnapshot``
    -- a ``@dataclass(frozen=True)`` -- whose fields are read-only; a plain
    annotation declares a *settable* Protocol member and mypy correctly
    rejects a frozen dataclass instance against it.
    """

    @property
    def present_artifacts(self) -> frozenset[str]: ...

    @property
    def analysis_currency(self) -> Mapping[str, Any] | None: ...

    @property
    def step_id(self) -> str: ...

    @property
    def wp_advance_ready(self) -> bool | None: ...

    @property
    def blocking_artifact_names(self) -> frozenset[str] | None: ...

    @property
    def wp_completes_when(self) -> tuple[str, ...] | None: ...


#: The completion guard's failure (plan D4): it names the step and the states its ``completes_when`` declares.
WP_COMPLETION_PENDING_MESSAGE = "Not every work package stands in a state that completes step {step!r} ({states})"


def _evaluate_wp_completion_guard(snapshot: _ArtifactPresenceSnapshotLike) -> list[str]:
    """The step's ``completes_when`` does not hold for every work package (plan D4).

    ``wp_advance_ready`` is the gathered verdict; ``None`` (not gathered) and a step
    that declares no ``completes_when`` add no rule of Core's own.
    """
    if snapshot.wp_completes_when is None or snapshot.wp_advance_ready is None or snapshot.wp_advance_ready:
        return []
    return [WP_COMPLETION_PENDING_MESSAGE.format(step=snapshot.step_id, states=", ".join(snapshot.wp_completes_when))]


def evaluate_analysis_currency(fact: Mapping[str, Any] | None) -> list[str]:
    """Guard failures of a declared ``analysis-report.md`` over its gathered currency fact.

    ``fact`` is ``{"status": "current" | "missing" | "stale" | "unavailable",
    "stale_inputs": (...)}``. An absent or unrecognised fact fails closed as
    unavailable, never as current. A stale verdict yields one failure per stale
    input.
    """
    if fact is None:
        return [ANALYSIS_UNAVAILABLE_MESSAGE]
    status = fact.get("status")
    if status == "current":
        return []
    if status == "missing":
        return [ANALYSIS_MISSING_MESSAGE]
    if status == "stale":
        names = [str(name) for name in fact.get("stale_inputs", ())] or [ANALYSIS_REPORT]
        return [ANALYSIS_STALE_MESSAGE.format(name=name) for name in names]
    return [ANALYSIS_UNAVAILABLE_MESSAGE]


def analysis_error_code(guard_failures: Sequence[str]) -> str | None:
    """The ``error_code`` for analysis-report guard failures, ``None`` for any other failure."""
    stale_prefix = ANALYSIS_STALE_MESSAGE.format(name="")
    for failure in guard_failures:
        if failure == ANALYSIS_MISSING_MESSAGE:
            return ANALYSIS_REPORT_MISSING
        if failure.startswith(stale_prefix):
            return ANALYSIS_REPORT_STALE
        if failure == ANALYSIS_UNAVAILABLE_MESSAGE:
            return ANALYSIS_CURRENCY_UNAVAILABLE
    return None


def _declared_output_failures(snapshot: _ArtifactPresenceSnapshotLike) -> list[str]:
    """The blocking outputs the recorded definition declares for the step that do not hold yet.

    Each declared output has to exist. ``analysis-report.md`` also has to be current: Core
    records that report itself, against the artifacts it analysed, so its presence alone
    says nothing. The rule follows the declared output, whatever the step is called.
    """
    failures: list[str] = []
    for name in sorted(snapshot.blocking_artifact_names or frozenset()):
        if name == ANALYSIS_REPORT:
            failures.extend(evaluate_analysis_currency(snapshot.analysis_currency))
        elif name not in snapshot.present_artifacts:
            failures.append(MISSING_ARTIFACT_MESSAGE.format(name=name))
    return failures


def evaluate_guards(snapshot: _ArtifactPresenceSnapshotLike) -> list[str]:
    """The guard failures of ``snapshot.step_id``, from what its recorded definition declares.

    Two checks, in this order: the step's ``completes_when`` over the work packages, and its
    blocking outputs. A step that declares neither passes. Neither reads the step's id or the
    Mission Type's: a check a Mission Type needs is declared by its definition (the Architect's
    ruling of 22 December 2026). What a planning step's files have to contain (requirement
    mapping, dependencies, the bulk-edit occurrence map) is checked once, by
    ``agent mission finalize-tasks``, before any work package can be claimed.
    """
    return _evaluate_wp_completion_guard(snapshot) + _declared_output_failures(snapshot)


# ---------------------------------------------------------------------------
# T025/T026 — DecisionEnvelope + step_or_blocked (FR-011)
#
# Collapses the 29 open-coded ``Decision(...)`` constructions in
# ``runtime_bridge.py`` (blocked / step / query / terminal —
# data-model.md §DecisionEnvelope) plus the 4x
# ``_state_to_action -> _build_prompt_or_error -> step-or-blocked`` triad
# into one normalized-input value object + one materializer.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DecisionEnvelope:
    """Normalized inputs :func:`step_or_blocked` builds a :class:`Decision`
    from (data-model.md §DecisionEnvelope).

    Every field here mirrors a :class:`~runtime.next.decision.Decision`
    constructor argument of the same name, MINUS ``guard_failures`` (threaded
    as :func:`step_or_blocked`'s own second positional parameter — several
    call sites default it independently of the rest of the envelope) and
    MINUS ``is_query`` (derived from ``kind == DecisionKind.query``; every one
    of the 29 original sites set ``is_query`` 1:1 with that condition, never
    independently). ``timestamp``/``run_id`` are ordinary
    pass-through fields here — the caller/residual computes and threads their
    values (a single ``now = datetime.now(UTC).isoformat()`` per
    ``decide_next_via_runtime`` call, ``run_ref.run_id``, …); neither this dataclass nor :func:`step_or_blocked` ever mints
    a fresh one (NFR-003 — the builder must stay deterministic and testable
    without monkeypatching a clock or an ID generator).

    For ``kind == DecisionKind.step`` envelopes, ``reason`` carries the
    pre-computed fallback reason to use if ``prompt_file`` is ``None``
    (mirrors each of the 4 original triads' own ``prompt_error or
    "<site-default>"`` computation — the literal default differs by call
    site, e.g. ``"no_prompt_template"`` vs ``"prompt_file_not_resolvable"``,
    so the residual computes it, not this shared core). It is unused for the
    "prompt_file resolved but no longer exists on disk" branch, which always
    used the literal ``"prompt_file_not_resolvable"`` across all 4 original
    triads (verified against the pre-extraction source) — :func:`step_or_
    blocked` hard-codes that literal for that branch rather than depending on
    ``reason`` (see its docstring).
    """

    kind: str
    agent: str | None
    mission_slug: str
    mission: str
    mission_state: str
    timestamp: str
    action: str | None = None
    wp_id: str | None = None
    workspace_path: str | None = None
    prompt_file: str | None = None
    reason: str | None = None
    progress: dict[str, Any] | None = None
    origin: dict[str, Any] = field(default_factory=dict)
    run_id: str | None = None
    step_id: str | None = None
    preview_step: str | None = None
    # owned-checkout-lifecycle-authority WP11 (#4867, FR-012): the typed
    # OwnedRefusalCode a blocked owned-checkout decision carries. ``None``
    # for every non-owned envelope, so ``Decision.to_dict()`` stays
    # byte-identical for them.
    error_code: str | None = None
    # next-lifecycle-integrity (NFR-002): the additive ``next_command``, passed through to the Decision.
    next_command: str | None = None


def _non_step_decision(envelope: DecisionEnvelope, guard_failures: list[str]) -> Decision:
    """Pure materializer for every ``kind`` other than ``step``.

    Covers the ``blocked``, ``query`` and ``terminal`` sites uniformly: a straight
    field-for-field pass-through, no I/O, no branching on ``prompt_file``.
    """
    return Decision(
        kind=envelope.kind,
        agent=envelope.agent,
        mission_slug=envelope.mission_slug,
        mission=envelope.mission,
        mission_state=envelope.mission_state,
        timestamp=envelope.timestamp,
        action=envelope.action,
        wp_id=envelope.wp_id,
        workspace_path=envelope.workspace_path,
        prompt_file=envelope.prompt_file,
        reason=envelope.reason,
        guard_failures=guard_failures,
        progress=envelope.progress,
        origin=envelope.origin,
        run_id=envelope.run_id,
        step_id=envelope.step_id,
        is_query=envelope.kind == DecisionKind.query,
        preview_step=envelope.preview_step,
        error_code=envelope.error_code,
        next_command=envelope.next_command,
    )


def _step_decision(envelope: DecisionEnvelope, guard_failures: list[str]) -> Decision:
    """Materialize the ``kind="step"`` branch of a :class:`Decision`.

    Only called once ``step_or_blocked`` has already confirmed
    ``envelope.prompt_file`` resolves via the injected ``prompt_exists``
    predicate. ``Decision.__post_init__`` (``decision.py:129``) re-checks the
    same fact on disk (``Path(prompt).is_file()``); this defense-in-depth is
    intentional (it mirrors the pre-extraction try/except
    :class:`InvalidStepDecision` race guard verbatim — see
    :func:`step_or_blocked`), not redundant dead code to be removed.
    """
    return Decision(
        kind=DecisionKind.step,
        agent=envelope.agent,
        mission_slug=envelope.mission_slug,
        mission=envelope.mission,
        mission_state=envelope.mission_state,
        timestamp=envelope.timestamp,
        action=envelope.action,
        wp_id=envelope.wp_id,
        workspace_path=envelope.workspace_path,
        prompt_file=envelope.prompt_file,
        guard_failures=guard_failures,
        progress=envelope.progress,
        origin=envelope.origin,
        run_id=envelope.run_id,
        step_id=envelope.step_id,
        # WP07: a re-issued ``analyze`` step carries its typed refusal code.
        error_code=envelope.error_code,
        next_command=envelope.next_command,
    )


def _blocked_from_step_envelope(envelope: DecisionEnvelope, guard_failures: list[str], *, reason: str | None) -> Decision:
    """Materialize the ``kind="blocked"`` fallback of a ``kind="step"`` envelope."""
    return Decision(
        kind=DecisionKind.blocked,
        agent=envelope.agent,
        mission_slug=envelope.mission_slug,
        mission=envelope.mission,
        mission_state=envelope.mission_state,
        timestamp=envelope.timestamp,
        reason=reason,
        action=envelope.action,
        wp_id=envelope.wp_id,
        workspace_path=envelope.workspace_path,
        guard_failures=guard_failures,
        progress=envelope.progress,
        origin=envelope.origin,
        run_id=envelope.run_id,
        step_id=envelope.step_id,
        error_code=envelope.error_code,
        next_command=envelope.next_command,
    )


def step_or_blocked(
    envelope: DecisionEnvelope,
    guard_failures: list[str] | None,
    *,
    prompt_exists: Callable[[str], bool],
) -> Decision:
    """Materialize a :class:`Decision` from a :class:`DecisionEnvelope` (FR-011).

    The ``blocked``/``query``/``terminal`` branch is
    PURE (:func:`_non_step_decision` — no I/O, no branching). The ``step``
    branch is PORT-INJECTED: it calls ``prompt_exists`` (production passes
    ``Path.is_file``; unit tests pass an in-memory stub) instead of relying
    solely on ``Decision.__post_init__``'s own disk stat, so the decision of
    "does this WP/step have a usable prompt" is testable without touching a
    filesystem. This collapses the 4x pre-extraction triad exactly:

    1. ``prompt_file is None`` -> blocked, using ``envelope.reason`` (the
       residual's pre-computed ``prompt_error or "<site-default>"`` — see
       ``DecisionEnvelope.reason``'s docstring for why the literal default
       does not need to be reproduced here).
    2. ``prompt_file`` resolves via ``prompt_exists`` -> ``kind="step"``.
    3. ``prompt_file`` was truthy but ``Decision.__post_init__`` still raises
       :class:`InvalidStepDecision` (the file vanished between the
       ``prompt_exists`` check and construction — the original race guard) ->
       blocked, with the literal ``"prompt_file_not_resolvable"`` reason.
       Verified against all 4 pre-extraction triads: whenever the ORIGINAL
       code reached its own ``except InvalidStepDecision`` clause,
       ``prompt_file`` was already non-``None`` (so its own ``_build_prompt_
       or_error``-sourced error was always ``None`` there), meaning every one
       of the 4 sites' ``prompt_error or "prompt_file_not_resolvable"``
       always evaluated to the literal — never the ``prompt_error`` value.

    ``guard_failures`` normalizes ``None`` to ``[]`` here (several original
    call sites passed ``guard_failures or []``; others passed nothing at all,
    relying on ``Decision``'s own default-factory ``[]`` — both collapse to
    the same empty list here).
    """
    resolved_guard_failures = list(guard_failures) if guard_failures else []

    if envelope.kind != DecisionKind.step:
        return _non_step_decision(envelope, resolved_guard_failures)

    if envelope.prompt_file is not None and prompt_exists(envelope.prompt_file):
        try:
            return _step_decision(envelope, resolved_guard_failures)
        except InvalidStepDecision:
            pass  # file vanished between the prompt_exists check and
            # construction — fall through to the blocked branch below,
            # exactly like the pre-extraction try/except race guard.

    blocked_reason = envelope.reason if envelope.prompt_file is None else "prompt_file_not_resolvable"
    return _blocked_from_step_envelope(envelope, resolved_guard_failures, reason=blocked_reason)


# next-lifecycle-integrity FR-008 (contracts/next-envelope-additions.md): the command templates an
# advancing (``runtime_bridge``) or read-only (``runtime_bridge_query``) ``next`` names in
# ``next_command``. One owner, so query and advance name byte-identical commands. Flags verified
# against each command's ``--help``.
#: Why an accepted Mission whose run never advanced is over: query and advance say the same.
MISSION_ACCEPTED_REASON = "The Mission is accepted and no work package has moved since."
ADVANCE_COMMAND = "spec-kitty next --agent {agent} --mission {mission_slug} --result success"
ACCEPT_COMMAND = "spec-kitty accept --mission {mission_slug}"
CONSOLIDATE_COMMAND = "spec-kitty consolidate --mission {mission_slug}"
#: The resume command of a board step that waits on a WP (``agent action implement|review``).
RESUME_COMMAND = "spec-kitty agent action {action} {wp_id} --agent {agent} --mission {mission_slug}"
#: The ``LANES_MANIFEST_MISSING`` remedies: compute lanes before execution, rebuild them after.
FINALIZE_TASKS_COMMAND = "spec-kitty agent mission finalize-tasks --mission {mission_slug}"
REBUILD_LANES_COMMAND = "spec-kitty doctor mission-state --fix --mission {mission_slug}"
#: A query without an agent never invents an identity: the command carries this placeholder.
AGENT_PLACEHOLDER = "<agent>"
