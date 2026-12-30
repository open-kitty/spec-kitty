"""FR-014 shared next-invocation lifecycle/event-log seam.

Mission ``design-phase-orchestrator-api-01M1HE6M``, WP02. Extracted (a pure,
behaviour-preserving move -- never a redesign, never duplicated logic) from
``specify_cli.cli.commands.next_cmd``'s formerly-private ``--answer``-path
helpers, per operator ruling SPEC-FRESH2-001
(``kitty-specs/design-phase-orchestrator-api-01M1HE6M/reviews/spec.ruling.md``)
and spec constraint C-005.

The ruling required that every caller reach the SAME three side effects
through one shared seam rather than through independently-maintained copies.
Its second caller, orchestrator-api's ``answer-decision`` verb, was retired
with the runtime decision-input mechanism (ruling (c), 20 December 2026); the
host CLI's ``next`` remains.

Placement (plan.md § (a), not re-derived here): top-level under
``src/runtime/next/``, a sibling of ``runtime_bridge.py`` and
``decision.py`` -- NOT under ``_internal_runtime/`` (reserved for
internalized former-``spec-kitty-runtime``-package DAG-engine re-exports;
that subpackage carries no ``lifecycle_record``/``issuance`` concept), and
not inlined into a caller's own command layer (which the operator ruling
rejected). ``runtime.next``
modules already freely import ``specify_cli.*`` domain modules
(``decision.py`` and ``runtime_bridge.py`` import
``specify_cli.mission_metadata``) -- this module's imports below follow that
same established precedent, per the charter's Internal Runtime Boundary
("Runtime code used by ``spec-kitty next`` ... should live inside this
repository" and may freely consume CLI-owned domain modules).

The lifecycle functions below were carried over from their former private,
inlined homes -- same parameters, same best-effort/fail-closed
``except Exception: return`` semantics. ``decision`` and ``repo_root`` are
typed ``object`` so callers need not import ``Decision``; attributes are read
with ``getattr`` and ``repo_root`` is coerced to a ``Path``.

The third side effect, a ``MissionNextInvoked`` row, is retired: the Events 13
contract has no variant for it (Operator ruling, Decision Moment
01MASGC7MC7G20RYWWD1AMAYW4). A run's progression goes to the Mission's ledger
(:mod:`runtime.next.progression_record`); what the end of a run writes beside it is
committed by the CLI (``specify_cli.cli.commands._end_of_run_commit``).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

# interim-locked-append: this refusal type retires with kernel.event_log_append at #6193.
from mission_runtime import MissionArtifactKind, OwnedCheckout, mission_context_for

from specify_cli.core.paths import MissionMetaReadError

if TYPE_CHECKING:
    from specify_cli.invocation.record import ProfileInvocationRecord

logger = logging.getLogger(__name__)

__all__ = [
    "pair_previous_lifecycle_record",
    "write_issuance_lifecycle_record",
]


def _store_root(repo_root_path: Path, owned: OwnedCheckout | None) -> Path:
    """Root discipline: the lifecycle record store lives at the owned
    checkout P for an owned mission (where it lives today), else at the
    caller's root."""
    return owned.owned_root if owned is not None else repo_root_path


def _latest_unpaired_started(agent: str, mission_slug: str, repo_root_path: Path, owned: OwnedCheckout | None) -> ProfileInvocationRecord | None:
    """The most recent unpaired ``started`` record of ``(agent, mission_id)``, or ``None``.

    Best-effort: a missing meta.json, a Mission with no minted ``mission_id`` or an empty
    store is ``None``, so new missions / first issuance behave naturally.
    """
    from specify_cli.invocation.lifecycle import find_latest_unpaired_started, read_lifecycle_records
    from specify_cli.mission_metadata import resolve_mission_identity

    # FR-004 (#2186): the lifecycle ``mission_id`` MUST be read from the PRIMARY
    # checkout. ``resolve_feature_dir_for_mission`` is topology-aware and selects
    # the STATUS-only ``-coord`` husk once one exists — which carries no meta.json
    # (a wrong-leg read raises or, with a stale husk meta, returns the wrong id).
    # Anchor identity on the topology-blind PRIMARY dir (handle folded first so a
    # bare mid8 / human slug resolves the durable ``<slug>-<mid8>`` home; an
    # ambiguous handle RAISES — no silent pick, C-003).
    # read-side-seam-primary-primitive-closure-01KYKMMT WP06 (T029): routed off
    # the retiring ``primary_feature_dir_for_mission`` wrapper onto the seam
    # directly — PRIMARY_METADATA, since the read is meta.json's ``mission_id``.
    # WP08 (T036): dropped the caller-side canonicalizer fold — redundant with
    # the seam's own internal fold for a PRIMARY-partition kind.
    try:
        # PRIMARY dir only: the fact's own mission dir (no coordination surface consulted).
        feature_dir = (
            owned.mission_dir if owned is not None else mission_context_for(repo_root_path, mission_slug).artifact(MissionArtifactKind.PRIMARY_METADATA).read_dir
        )
    except Exception:
        return None

    try:
        identity = resolve_mission_identity(feature_dir)
    except (FileNotFoundError, ValueError, TypeError, MissionMetaReadError):
        # MissionMetaReadError (landing-fold, PR #3155): resolve_mission_identity
        # now routes through load_meta_fail_closed, so a corrupt meta.json
        # raises the typed error here instead of a raw ValueError -- this
        # observability-only lookup must degrade the same way either case.
        return None
    # #2278: the lifecycle pairing key is a ``mission_id`` field — it MUST be a
    # canonical ULID, never a slug (same fail-closed contract as #2138/FR-004).
    # A legacy mission without a minted ``mission_id`` skips the observability
    # pairing rather than persisting a slug into a ULID-typed field. The
    # ``started`` write fails closed identically, so the two stay symmetric.
    mission_id = identity.mission_id
    if mission_id is None:
        return None

    records = read_lifecycle_records(_store_root(repo_root_path, owned))
    return find_latest_unpaired_started(records, agent=agent, mission_id=mission_id)


def pair_previous_lifecycle_record(
    agent: str,
    mission_slug: str,
    result: str,
    repo_root: object,
    *,
    owned: OwnedCheckout | None = None,
) -> None:
    """Write the paired ``completed`` / ``failed`` record for the prior issuance.

    Matches the most recent unpaired ``started`` for ``(agent, mission_id)``
    in the local lifecycle store and appends a partner record carrying the
    SAME ``canonical_action_id``. The id is propagated, never re-computed
    (FR-011 / contract: "no rewriting at completion time").

    Best-effort: a missing meta.json or empty store is silently a no-op so
    new missions / first issuance behave naturally.
    """
    from specify_cli.invocation.lifecycle import write_paired_completion
    from specify_cli.invocation.record import ProfileInvocationPhase

    repo_root_path = Path(str(repo_root)) if not isinstance(repo_root, Path) else repo_root
    started = _latest_unpaired_started(agent, mission_slug, repo_root_path, owned)
    if started is None:
        return

    if result == "success":
        phase: ProfileInvocationPhase = "completed"
        reason: str | None = None
    else:
        phase = "failed"
        reason = result  # "failed" or "blocked" — preserves caller intent

    try:
        write_paired_completion(
            _store_root(repo_root_path, owned),
            started=started,
            phase=phase,
            reason=reason,
        )
    except OSError as exc:
        # #6606: the lifecycle log is observability. A refused interim append
        # (a torn last line, a held lock, an EventLogAppendError) or any other
        # I/O error -- since #7003 also an unwritable `kitty-ops/lifecycle/`
        # directory -- is reported and `next` carries on, as the issuance write
        # below already does.
        logger.warning("Lifecycle completion not recorded: %s", exc)


def write_issuance_lifecycle_record(
    agent: str,
    mission_slug: str,
    repo_root: object,
    decision: object,
    *,
    owned: OwnedCheckout | None = None,
) -> None:
    """Write a ``started`` lifecycle record for the action just issued.

    The canonical action id is ``f"{decision.mission_state}::{decision.action}"``
    — the mission step + action that the runtime actually issued. This
    value is read once here and never re-derived at completion time.

    No-op when the decision did not issue a public action (e.g. terminal,
    blocked). Failures to write are swallowed: the
    lifecycle log is observability, not a hard runtime dependency.
    """
    from specify_cli.invocation.lifecycle import (
        make_canonical_action_id,
        write_started,
    )
    from specify_cli.mission_metadata import resolve_mission_identity

    action = getattr(decision, "action", None)
    mission_state = getattr(decision, "mission_state", None)
    kind = getattr(decision, "kind", None)
    if not action or not mission_state or kind != "step":
        return

    repo_root_path = Path(str(repo_root)) if not isinstance(repo_root, Path) else repo_root
    # FR-004 (#2186): same PRIMARY anchoring as the completion pairing above — the
    # ``started`` lifecycle record's ``mission_id`` must come from the PRIMARY
    # meta.json, never the coord husk (which lacks it or carries a stale id).
    # read-side-seam-primary-primitive-closure-01KYKMMT WP06 (T029): routed off
    # the retiring ``primary_feature_dir_for_mission`` wrapper onto the seam
    # directly — PRIMARY_METADATA, since the read is meta.json's ``mission_id``.
    # WP08 (T036): dropped the caller-side canonicalizer fold — redundant with
    # the seam's own internal fold for a PRIMARY-partition kind.
    try:
        # PRIMARY dir only: the fact's own mission dir (no coordination surface consulted).
        feature_dir = (
            owned.mission_dir if owned is not None else mission_context_for(repo_root_path, mission_slug).artifact(MissionArtifactKind.PRIMARY_METADATA).read_dir
        )
    except Exception:
        return

    try:
        identity = resolve_mission_identity(feature_dir)
    except (FileNotFoundError, ValueError, TypeError, MissionMetaReadError):
        # MissionMetaReadError (landing-fold, PR #3155): resolve_mission_identity
        # now routes through load_meta_fail_closed, so a corrupt meta.json
        # raises the typed error here instead of a raw ValueError -- this
        # observability-only lookup must degrade the same way either case.
        return
    # #2278: symmetric with the completion-pairing site above — the ``started``
    # record's ``mission_id`` field MUST be a canonical ULID, never a slug
    # (#2138/FR-004 fail-closed contract). Skip the observability record for a
    # legacy mission with no minted ``mission_id`` rather than persisting a slug.
    mission_id = identity.mission_id
    if mission_id is None:
        return

    try:
        canonical_id = make_canonical_action_id(mission_state, action)
    except ValueError:
        return

    try:
        write_started(
            _store_root(repo_root_path, owned),
            canonical_action_id=canonical_id,
            agent=agent,
            mission_id=mission_id,
            wp_id=getattr(decision, "wp_id", None),
        )
    except OSError:
        # Lifecycle log is observability; failures must not break `next`.
        return
