"""Committed-authority module — the terminal verdict of a Mission that landed.

Mission next-committed-state-authority-01M1CA8W (issues #2947, #3780). Whether a work
package is finished is the Mission's recorded definition's to say
(:func:`~specify_cli.status.is_finished`).

Wording note on "committed": everywhere this module says "committed" (the
module name, the verdict docstrings) it
means the PRIMARY-surface (repo-root checkout) working tree — read via
``placement_seam(...).read_dir(MissionArtifactKind.PRIMARY_METADATA)`` — as
opposed to the (possibly stale) coordination checkout. It is deliberately
NOT a git-ref-level read (no commit SHA, no ``git show``): the current
on-disk state of the PRIMARY checkout is treated as authoritative because it
is the surface merge writes to and coordination checkouts are torn down
after (D9/D14). This is intentional and fail-safe (a missing/corrupt file on
that surface degrades rather than reading a stale ref), but a later reader
should not infer git-commit-level immutability from "committed" here.

Single-read contract (C-004): ``mission_terminal_verdict`` reads the served status
ONCE for the WHOLE mission and judges every WP from that one snapshot.

Primary-surface contract (D9/D14/BLOCKER-1, unified #3829 items 1+4):
``mission_terminal_verdict`` anchors BOTH reads —
the landed gate AND the committed status surface — on the ONE
sanctioned identity-seam dir (``runtime_bridge_identity.
_primary_runtime_feature_dir``), reading the meta from that dir through the
ONE fail-closed reader (:func:`specify_cli.core.paths.load_meta_fail_closed`
— the same reader :func:`read_primary_meta` routes through, FR-007/#3162) —
never a hand-composed primary path. Before #3829 the two reads used two
different resolvers (``read_primary_meta``'s compose-then-canonicalize
cascade for the meta, the seam's caller-canonicalization for the log), and
for a non-composed handle they could disagree — a merged mission addressed
by a bare human-slug handle read the ``mission_number`` from one dir and the
event log from another, yielding a ``"none"`` verdict that reopened the
#2947 fall-through. One resolver for both reads closes that by construction.
``primary_feature_dir_for_mission`` was deleted; manual path composition
trips ``tests/architectural/test_no_read_side_bypass.py``, which does not
sanction ``src/runtime/next/``.

Decline-on-unhandleable contract (#3829 item 1): a traversal-unsafe handle
(the path-guard ``UnsafePathSegmentError``) or an ambiguous selector
(``MissionSelectorAmbiguous``) makes the committed reads DECLINE (verdict
``"none"`` / lane ``None``) instead of raising — those handle-form errors
belong to the caller's own typed read path (``resolve_handle_to_read_path``
classifies them), which the #2947 short-circuit now falls through to instead
of pre-empting with a raw ``ValueError``.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from specify_cli.status import (
    cancelled_mission_refusal,
    has_event_log,
    is_finished,
    materialize_snapshot,
)

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout

#: The mission-terminal-verdict outcomes (FR-009): the Mission has landed
#: (``mission_runtime.mission_has_landed``, #7335) and every WP an acceptable ending
#: -> ``"terminal"``; landed and NOT every WP acceptable -> ``"blocked_conflict"``;
#: not landed (never merged, or reopened), OR the committed status log is genuinely absent
#: on the PRIMARY surface -> ``"none"`` (a genuinely-absent log is NOT a
#: conflict — C-003/D9).
TerminalVerdict = Literal["terminal", "blocked_conflict", "none"]


def primary_surface_dir(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None = None) -> Path:
    """The PRIMARY feature dir the committed-authority reads anchor on.

    Owned call: the PRIMARY-partition leg of the VALIDATED fact's own seam
    (``mission_context_for(..., owned=owned)`` -> P), never R -- the identity
    seam folds a worktree root to the main checkout, where a stale copy of the
    mission must not be consulted (FR-007). Non-owned: the identity-seam
    resolver, unchanged."""
    if owned is not None:
        # The PRIMARY-partition dir IS the fact's mission dir: read it straight off
        # the fact. (Building the whole context here would also resolve the
        # coordination surface and refuse a fresh, not-yet-materialised mission.)
        return owned.mission_dir
    from runtime.next.runtime_bridge_identity import _primary_runtime_feature_dir
    from specify_cli.missions._read_path_resolver import canonical_status_read_root

    # FR-002: a lane root re-anchors to the repository root (#6466).
    return _primary_runtime_feature_dir(canonical_status_read_root(repo_root), mission_slug)


def _committed_surface(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None = None) -> Path | None:
    """Resolve the committed PRIMARY surface through ONE resolver (#3829 items 1+4).

    Returns the identity-seam PRIMARY feature dir
    (:func:`runtime.next.runtime_bridge_identity._primary_runtime_feature_dir`)
    when the mission has LANDED — :func:`mission_runtime.mission_has_landed`, the
    reopen-aware ``merged_at`` signal the read door uses for ``CONSOLIDATED_TARGET``
    (#7335), after the ONE fail-closed
    :func:`specify_cli.core.paths.load_meta_fail_closed` reader has kept the
    corruption verdict — else ``None`` (not landed, reopened, or no primary meta).
    Both the landed gate and the status read anchor on this ONE dir, so a non-composed handle can
    never split them across two resolvers (#3829 item 4: before the
    unification, ``read_primary_meta``'s canonicalize cascade and the seam's
    caller-canonicalization disagreed for a bare human-slug handle, yielding
    ``"none"`` for a genuinely merged mission).

    A traversal-unsafe handle (``UnsafePathSegmentError``) or an ambiguous
    selector (``MissionSelectorAmbiguous``) likewise returns ``None`` — the
    DECLINE contract (#3829 item 1): those handle-form errors are classified
    by the caller's own typed read path (``resolve_handle_to_read_path``),
    which the #2947 short-circuit falls through to instead of pre-empting
    with a raw ``ValueError``. A corrupt/non-object meta still raises the
    typed :class:`~specify_cli.core.paths.MissionMetaReadError` — the same
    fail-loud contract :func:`read_primary_meta` had (never silently
    declined).
    """
    from specify_cli.core.paths import UnsafePathSegmentError, load_meta_fail_closed
    from mission_runtime import ActionContextError, MissionSelectorAmbiguous, mission_has_landed

    try:
        feature_dir = primary_surface_dir(repo_root, mission_slug, owned)
    except (UnsafePathSegmentError, MissionSelectorAmbiguous, ActionContextError):
        # ActionContextError: an owned seam refusal (e.g. an unmaterialized
        # coordination surface) is the caller's own typed classification to make
        # (``_dn_bootstrap`` maps it to a blocked decision); this pre-check declines.
        return None
    # The fail-closed reader keeps the corruption verdict (a corrupt meta raises); the landed
    # answer itself is the one signal the read door uses for CONSOLIDATED_TARGET (#7335):
    # ``mission_number`` survives a reopen, ``mission_has_landed`` does not.
    load_meta_fail_closed(feature_dir)
    if not mission_has_landed(feature_dir):
        return None
    return feature_dir


def cancelled_refusal(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None = None) -> str | None:
    """Why ``next`` goes no further on a Mission an operator cancelled, else ``None``; a handle the caller must classify declines."""
    from specify_cli.core.paths import UnsafePathSegmentError
    from mission_runtime import ActionContextError, MissionSelectorAmbiguous

    try:
        feature_dir = primary_surface_dir(repo_root, mission_slug, owned)
    except (UnsafePathSegmentError, MissionSelectorAmbiguous, ActionContextError):
        return None
    if not (feature_dir / "meta.json").is_file():
        return None
    refusal: str | None = cancelled_mission_refusal(feature_dir)
    return refusal


def mission_terminal_verdict(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None = None) -> TerminalVerdict:
    """Return the mission's committed-authority terminal verdict (IC-02).

    Anchors BOTH reads — the landed gate and the committed status
    surface — on the ONE identity-seam PRIMARY dir via
    :func:`_committed_surface` (#3829 item 4) — never the coordination
    checkout, and never a hand-composed primary path. Keys ONLY on the one
    landed signal (``mission_runtime.mission_has_landed``: the reopen-aware
    ``merged_at`` marker consolidation stamps, the read door's CONSOLIDATED_TARGET
    gate, #7335); never ``mission_number`` (a reopen keeps it), never
    ``merge-state.json`` / ``MERGE_HEAD`` (C-005). A genuinely-absent
    committed status log is ``"none"``, not a conflict (D9/C-003). A
    traversal-unsafe or ambiguous handle declines to ``"none"`` (#3829 item
    1) so the caller's own typed read path classifies it.

    "Committed" here means the PRIMARY checkout's current working tree, not
    a git ref (see the module docstring's wording note) -- both reads below
    are plain filesystem reads of that checkout as it stands right now.
    """
    feature_dir = _committed_surface(repo_root, mission_slug, owned)
    if feature_dir is None:
        return "none"

    if not has_event_log(feature_dir):
        return "none"

    snapshot = materialize_snapshot(feature_dir)
    if not snapshot.work_packages:
        return "none"

    return "terminal" if all(is_finished(row) for row in snapshot.work_packages.values()) else "blocked_conflict"
