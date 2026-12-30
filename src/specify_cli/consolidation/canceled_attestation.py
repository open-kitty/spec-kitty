"""Operator-attested override for an unresolvable mixed lane (FR-012, #5046).

A mixed-lane REFUSE from attribution evidence (a missing stamp, a window that
never closed, a rewritten history, a contested commit, a commit outside every
window) can never clear on its own: the event log is append-only, so the
evidence cannot appear later. ``spec-kitty consolidate
--attest-canceled-superseded <WP> --attest-reason "<text>"`` lets the operator
state, after checking by hand, that the canceled WP's content is absent or
superseded. The gate then lifts that WP's attribution-evidence REFUSEs and
exempts the lane commits up to the attestation's own ``lane_head`` stamp from
the closed-world check (operator decision
``01M3NR7QRXJBZXQR1B91XKY3JQ``).

**Record shape.** The attestation is an operator's act about the work package
(:mod:`specify_cli.coordination.operator_act`): an annotation in the Mission's ledger with the
operator's reason, the authority it was made under, the branch head at that moment, and
``policy_metadata[ATTESTATION_KEY] = CANCELED_SUPERSEDED``. It moves nothing: the work package keeps
its state and the reason it ended there.

The gate reads it back from the same history it reads for attribution
(:func:`attestation_stamps`); the latest attestation of a WP wins, so each re-attestation advances
the stamp. An attestation is valid only until the WP moves again (reopened, or ended again): it
covered the work the operator checked. Migration-synthesized events
(``specify_cli.status.models.is_migration_actor``, FR-011) never void it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from specify_cli.coordination.operator_act import authorise, record_operator_act, standing_acts
from specify_cli.status import LANE_HEAD_KEY, InnerStateChanged, StatusEvent, build_system_actor

from .wp_attribution import UnattributableReason

if TYPE_CHECKING:
    from specify_cli.core.authority import AuthorityDecision

#: ``policy_metadata`` key of the attestation marker.
ATTESTATION_KEY = "attestation"
#: ``policy_metadata[ATTESTATION_KEY]`` value: the canceled WP's content is
#: absent or superseded, verified by hand by the operator.
CANCELED_SUPERSEDED = "canceled_superseded"
#: The CLI flags, named in every REFUSE message that the override can lift.
ATTEST_FLAG = "--attest-canceled-superseded"
ATTEST_REASON_FLAG = "--attest-reason"
#: Attribution-evidence reasons an attestation lifts (FR-012). The evidence can
#: never appear later, so only the operator can resolve them. NOT here:
#: ``EVENTS_UNREADABLE`` / ``SPINE_UNREADABLE`` (infrastructure — repair, never
#: override), ``CANCELED_LANE_CONTENT`` (a fully-canceled lane's inherited
#: commits: no anchor may exempt them, #5569) and ``COMMIT_OUTSIDE_WINDOWS``: for the closed world the
#: attestation is bounded in time instead — its ``lane_head`` stamp becomes an
#: anchor, so only commits made up to the attestation are exempt. The
#: verify-time "merged with an independent change" REFUSE is lifted in
#: ``reconciliation`` by WP id; a canceled-content FAIL never is.
#:
#: This set is also the authority for a fully-canceled DEPENDENCY lane (#5613):
#: ``NO_STAMP`` being listed is what lets an attestation lift the up-front
#: refusal of an unstamped canceled WP whose commits an approved lane carries.
#: It lifts that refusal only, per attested WP. No commit of the lane becomes
#: approved authorship through it, so content still live on the carrying lane
#: FAILs with ``CANCELED_REACHABLE_VIA_DEPENDENCY`` exactly as for a stamped WP.
OVERRIDABLE_REASONS: frozenset[UnattributableReason] = frozenset(
    {
        UnattributableReason.NO_STAMP,
        UnattributableReason.OPEN_WINDOW,
        UnattributableReason.STAMP_NOT_ANCESTOR_OF_LANE_TIP,
        UnattributableReason.CONTESTED_COMMIT,
    }
)


class AttestationError(ValueError):
    """An attestation request that cannot be recorded (operator-facing message)."""


def attestation_stamps(events: Sequence[StatusEvent], annotations: Sequence[InnerStateChanged]) -> dict[str, str | None]:
    """Still-valid attestations: WP id -> its ``lane_head`` stamp.

    The stamp (the lane head when the attestation was recorded) bounds the closed-world exemption in
    time: only lane commits reachable from it are covered; a straggler committed afterwards is still
    checked. ``None`` when no stamp could be taken: then nothing is exempted from the closed world.
    """
    acts = standing_acts(events, annotations, ATTESTATION_KEY, CANCELED_SUPERSEDED)
    stamps = {wp_id: (act.policy_metadata or {}).get(LANE_HEAD_KEY) for wp_id, act in acts.items()}
    return {wp_id: stamp if isinstance(stamp, str) and stamp else None for wp_id, stamp in stamps.items()}


def validate_attestation_request(
    wp_ids: Iterable[str],
    reason: str | None,
    *,
    acceptably_canceled: frozenset[str],
) -> tuple[str, ...]:
    """Return the de-duplicated WP ids to attest, or raise :class:`AttestationError`.

    The reason is required and non-blank; every WP must have ended without landing, by an
    operator's decision (``done_bookkeeping.acceptably_canceled_wp_ids``) — an attestation
    for any other WP would override nothing and is refused.
    """
    requested = tuple(dict.fromkeys(wp_ids))
    if not requested:
        return ()
    if not (reason and reason.strip()):
        raise AttestationError(f'{ATTEST_FLAG} requires {ATTEST_REASON_FLAG} "<why the canceled content is absent or superseded>".')
    not_canceled = [wp_id for wp_id in requested if wp_id not in acceptably_canceled]
    if not_canceled:
        raise AttestationError(
            f"{ATTEST_FLAG} applies only to a work package that an operator ended without landing; not one: {', '.join(not_canceled)}. Nothing was recorded."
        )
    return requested


def authorise_attestations(wp_ids: Sequence[str], actor: str, repo_root: Path) -> tuple[AuthorityDecision, ...]:
    """The authority each attestation is made under; refused by name (``AUTHORITY_NOT_HELD``) before any is recorded."""
    return authorise([f"the attestation that {wp_id}'s work is absent or superseded" for wp_id in wp_ids], build_system_actor(actor), repo_root)


def record_canceled_superseded_attestation(
    *,
    repo_root: Path,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str,
    reason: str,
    decision: AuthorityDecision,
) -> InnerStateChanged:
    """Record ONE attestation for *wp_id*, made under *decision*; *feature_dir* is the meta-bearing mission directory."""
    return record_operator_act(
        repo_root=repo_root,
        feature_dir=feature_dir,
        mission_slug=mission_slug,
        wp_id=wp_id,
        reason=reason,
        marker={ATTESTATION_KEY: CANCELED_SUPERSEDED},
        decision=decision,
    )


def dry_run_attestation_notice(
    attested_wps: Sequence[str],
    *,
    dry_run: bool,
    json_output: bool,
    flag: str = ATTEST_FLAG,
    unevaluated: str = "mixed-lane attribution",
) -> str | None:
    """The ``consolidate --dry-run`` notice that an attestation flag was not applied (FR-012, #5653).

    A dry run records nothing and its forecast does not evaluate *unevaluated* (mixed-lane
    attribution for ``--attest-canceled-superseded``), so the operator is told instead of
    the flag being dropped silently. ``None`` when there is nothing to say: no attestation,
    a real run (which records it), or ``--json`` output (kept machine-clean).
    """
    if not (dry_run and attested_wps) or json_output:
        return None
    return f"{flag} is not applied with --dry-run: nothing is recorded, and the forecast does not evaluate {unevaluated}."


__all__ = [
    "ATTESTATION_KEY",
    "ATTEST_FLAG",
    "ATTEST_REASON_FLAG",
    "OVERRIDABLE_REASONS",
    "AttestationError",
    "attestation_stamps",
    "authorise_attestations",
    "dry_run_attestation_notice",
    "record_canceled_superseded_attestation",
    "validate_attestation_request",
]
