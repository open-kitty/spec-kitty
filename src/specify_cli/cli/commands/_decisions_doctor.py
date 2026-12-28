"""``doctor decisions`` sibling — event-log reconciler for the Decision Moment
index (T012, mission local-write-safety-01M2ZPZD WP03, FR-004/FR-005).

Per the doctor per-subcommand-module convention (``_mission_state_doctor.py``
/ ``_review_cycle_reconcile_doctor.py``, #4813 soft-gated extraction SHAPE):
the ``decisions`` ``@app.command`` shell in ``doctor.py`` stays a thin
delegator; all diagnose/repair logic lives here.

Diagnoses (default, read-only) or repairs (``--repair``) divergence between
``decisions/index.json`` and the Mission's decision rows, as the Events read
service serves them (:func:`specify_cli.status.mission_rows.mission_history`),
via the SAME canonical ``rows -> IndexEntry`` fold the forward write path
(``decisions/service.py``) shares
(:mod:`specify_cli.decisions.index_fold`) — see
``kitty-specs/local-write-safety-01M2ZPZD/contracts/decisions-doctor.md``
("Single fold, no second reducer"). ``--repair`` runs under the SAME sidecar
lock the write path uses (T010, I8), so a concurrent open/resolve cannot race
a repair.

Repair never invents an entry absent from the ledger, and never drops a
ledger-backed entry: :func:`_rebuild_index_from_log` rebuilds the ENTIRE index
from every ``decision_point_id`` group the ledger holds, via
:func:`~specify_cli.decisions.index_fold.fold_rows` — nothing in this
module hand-interprets a decision row. A Mission the service holds no ledger
for has nothing to reconcile against: it is reported as such and never
repaired (every index entry would otherwise read as orphaned).

Review-feedback-2 (cycle 2, operator-directed fold-in): two follow-ups on the
otherwise-approved substance above.

- **Fold A** — the log-derived fold cannot faithfully reconstruct a
  slot_key-origin decision (the wire only carries one collapsed ``step_id``
  field, a schema gap of the Events contract —
  see :func:`_is_unrecoverable_slot_key_origin`). ``--repair`` now detects
  that case from the PRE-repair on-disk entry and refuses to rewrite its
  attribution rather than silently mis-attributing it, warning loudly
  instead (:func:`_emit_lossy_attribution_warning`).
- **Fold B** — :func:`_repair` re-reads the ledger AND the current index
  itself, INSIDE the sidecar lock, rather than rebuilding from
  ``_diagnose``'s pre-lock snapshot — closing the window in which a
  concurrent open/resolve landing between the diagnose read and the lock
  acquisition would be silently dropped.

- **Fold C** (#470 dead-symbol gate + robustness) — :func:`fold_rows`
  raises :class:`~specify_cli.decisions.index_fold.FoldError` when a
  decision's rows violate the fold's invariants (no opening, openings that
  differ, or a closing row the reopen rule disallows). :func:`_rebuild_index_from_log`
  catches it per decision_id: it keeps the PRE-repair on-disk entry
  unchanged if one exists, drops the decision_id from the rebuilt index if it
  does not, and records the decision_id in the returned malformed-fold list.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import typer

from kernel.clock import datetime, parse_iso

from specify_cli.decisions import fork as _fork
from specify_cli.decisions import index_fold as _index_fold
from specify_cli.decisions import store as _store
from specify_cli.decisions import lock as _lock
from specify_cli.decisions.models import DecisionError, DecisionIndex, IndexEntry
from specify_cli.decisions.service import _ledger_dir, _resolve_mission_id

from ._doctor_shared import _json_error, console

__all__ = [
    "run_decisions_reconciliation",
]

#: A decision's rows grouped by ``decision_point_id`` (typed rows, record order), or ``None`` when the
#: service holds no ledger for the Mission.
_Grouped = dict[str, list[Any]]

#: The read refusal for a Mission the Events service holds no ledger for (``CoreReadCode.LEDGER_NOT_FOUND``).
_LEDGER_NOT_FOUND = "MISSION_LEDGER_NOT_FOUND"


@dataclass
class DecisionsReconciliationReport:
    """One mission's decisions-index/event-log reconciliation result."""

    mission_slug: str
    log_decision_ids: list[str] = field(default_factory=list)
    index_decision_ids: list[str] = field(default_factory=list)
    missing_from_index: list[str] = field(default_factory=list)
    orphaned_in_index: list[str] = field(default_factory=list)
    repaired: bool = False
    #: Fold A (review-feedback-2, cycle 2): decision_ids ``--repair`` found
    #: PRE-repair evidence of a slot_key origin for (``step_id is None and
    #: slot_key is not None``) and therefore REFUSED to rewrite from the log
    #: -- the wire cannot faithfully reconstruct that distinction (see
    #: ``_rebuild_index_from_log``). Empty on every non-repair run.
    lossy_attribution: list[str] = field(default_factory=list)
    #: Fold C (#470 dead-symbol gate + robustness): decision_ids whose
    #: grouped event envelopes raised ``index_fold.FoldError`` -- a
    #: malformed event-log group, not a programmer error. #4919:
    #: unlike Fold A/lossy_attribution, this is now populated on EVERY run
    #: (read-only diagnose included, not just ``--repair``) -- :func:`_diagnose`
    #: runs the canonical fold itself so a genuinely unfoldable decision is
    #: reported (``clean: false``) even when no repair is requested.
    malformed_folds: list[str] = field(default_factory=list)
    #: #4919: decision_ids present in BOTH the log and the
    #: index whose event-log-folded status disagrees with the index's
    #: on-disk status -- a stale index entry that a clean id-set comparison
    #: alone would miss (e.g. the index still says ``deferred`` after a
    #: ``resolve`` landed in the log). Each item is
    #: ``{"decision_id", "index_status", "folded_status"}``. Empty on a
    #: healthy corpus.
    status_mismatch: list[dict[str, str]] = field(default_factory=list)
    #: WP17 (FR-009c, #5023): where the decision ledger lives (PRIMARY,
    #: coordination only, both), computed only when ``repo_root`` is supplied to
    #: ``_diagnose`` together with its human-readable reconcile steps.
    ledger: _fork.LedgerHomeFinding | None = field(default=None, repr=False)
    reconcile_steps: list[str] = field(default_factory=list)
    #: WP17 finding codes (``DECISION_LEDGER_ONLY_ON_COORDINATION``), additive
    #: to the existing per-field report shape.
    findings: list[str] = field(default_factory=list)
    #: WP17: ``--repair`` copied a coordination-only ledger into the PRIMARY
    #: ledger dir (additive, no commit -- FR-009b).
    ledger_copied: bool = False
    #: The Events service holds no ledger for the Mission (a Mission whose decisions
    #: were recorded only in a local file before Events 13): nothing is reconciled
    #: and ``--repair`` writes nothing.
    ledger_absent: bool = False
    #: Index entries the served ledger does not account for that were opened before the ledger's
    #: first row (decisions recorded only in a local file before Events 13, on a Mission whose
    #: ledger began later). Reported, never judged orphaned, and kept by ``--repair``.
    pre_ledger: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        base = not self.missing_from_index and not self.orphaned_in_index and not self.malformed_folds and not self.status_mismatch
        return base and not self.findings


@dataclass(frozen=True)
class _Ledger:
    """The Mission's decision rows as served, grouped by decision, and when its ledger began."""

    grouped: _Grouped
    #: The ``at`` of the ledger's first served row (any row type); ``None`` when it serves none.
    started_at: datetime | None


def _read_decision_rows(repo_root: Path, mission_slug: str) -> _Ledger | None:
    """The Mission's ledger from the Events read service: its decision rows by decision, and its start.

    ``None`` when the service holds no ledger for the Mission (``MISSION_LEDGER_NOT_FOUND``); any
    other refusal propagates, named by the read client. The whole history is read once, so the
    ledger's first row (whatever its type) dates its start.
    """
    from specify_cli.core.errors import StructuredError
    from specify_cli.status import mission_history

    mission_id = _resolve_mission_id(repo_root, mission_slug)
    try:
        history = mission_history(repo_root, mission_id)
    except StructuredError as exc:
        if getattr(exc, "code", None) == _LEDGER_NOT_FOUND:
            return None
        raise
    first = next((served.row.actual_instance for served in history.rows if served.row.actual_instance is not None), None)
    return _Ledger(_index_fold.group_decision_rows(history.rows), parse_iso(first.at) if first is not None else None)


def _predates_ledger(entry: IndexEntry, ledger: _Ledger) -> bool:
    """True when *entry* was opened before the ledger began (or the ledger serves no row to date it).

    Such an entry cannot be judged by the ledger's absence of it: its decision was recorded before
    the ledger existed. Only an entry opened within the ledger's lifetime and absent from it is orphaned.
    """
    return ledger.started_at is None or entry.created_at < ledger.started_at


def _unaccounted(index: DecisionIndex, ledger: _Ledger) -> tuple[list[str], list[str]]:
    """The index entries the ledger has no rows for, split into ``(orphaned, pre_ledger)``."""
    orphaned: list[str] = []
    pre_ledger: list[str] = []
    for entry in index.entries:
        if entry.decision_id in ledger.grouped:
            continue
        (pre_ledger if _predates_ledger(entry, ledger) else orphaned).append(entry.decision_id)
    return sorted(orphaned), sorted(pre_ledger)


def _is_unrecoverable_slot_key_origin(entry: IndexEntry) -> bool:
    """True when *entry* is PRE-repair on-disk evidence of a slot_key origin.

    Fold A (review-feedback-2, cycle 2): the opening row only ever carries a
    single collapsed ``step_id`` field -- ``decisions/emit.py`` writes
    ``entry.step_id if entry.step_id is not None else entry.slot_key`` onto
    it before emission. Folding such a decision's events therefore
    reconstructs ``step_id=<the original slot_key value>, slot_key=None`` --
    silently different from the original. The ONLY place that distinction
    still survives is a pre-repair on-disk ``IndexEntry`` that was built by
    the forward write path (which preserves the caller's own step_id/slot_key
    split losslessly, see ``index_fold.build_opened_entry``) -- this entry's
    ``step_id is None and slot_key is not None`` is exactly that surviving
    evidence.
    # Follow-up: the real fix belongs in the Events contract (carry step_id
    # AND slot_key distinctly on the wire). Once fixed there, this
    # refuse-to-rewrite path can be dropped for an unconditional rebuild.
    """
    return entry.step_id is None and entry.slot_key is not None


#: ``IndexEntry`` fields the log cannot reproduce faithfully, so they are
#: never evidence that an on-disk entry disagrees with the fold:
#: ``summary_json`` is never emitted; ``slot_key`` is collapsed into the
#: wire's single ``step_id``; ``rationale`` and ``resolved_by`` are
#: normalised on emission (``None`` -> ``"no rationale"`` / the acting
#: actor, ``decisions/emit.py``).
_NOT_WIRE_FAITHFUL_FIELDS: frozenset[str] = frozenset({"summary_json", "slot_key", "rationale", "resolved_by"})


def _agrees_on_wire(existing: IndexEntry, folded: IndexEntry) -> bool:
    """True when *existing* matches *folded* on every wire-faithful field."""
    excluded = set(_NOT_WIRE_FAITHFUL_FIELDS)
    if _is_unrecoverable_slot_key_origin(existing):
        excluded.add("step_id")
    existing_wire: dict[str, Any] = existing.model_dump(exclude=excluded)
    folded_wire: dict[str, Any] = folded.model_dump(exclude=excluded)
    return existing_wire == folded_wire


def _reconcile_entry(existing: IndexEntry | None, folded: IndexEntry) -> IndexEntry:
    """The entry ``--repair`` writes for one log-backed decision (#4919).

    - No PRE-repair entry: the fold stands.
    - The PRE-repair entry agrees with the fold on every wire-faithful field
      (:func:`_agrees_on_wire`): it is kept VERBATIM -- a repair triggered by
      some other decision must not rewrite a healthy entry.
    - Otherwise (e.g. a stale status): the wire fields come from the fold,
      while the fields the wire never carries are carried from the PRE-repair
      entry -- ``summary_json`` always, and the ``step_id``/``slot_key``
      attribution for an unrecoverable slot_key-origin entry
      (:func:`_is_unrecoverable_slot_key_origin`) or a ``slot_key`` beside an
      agreeing ``step_id``.

    Before this, the rebuild wrote every entry straight from the fold, so a
    repair of ONE stale status erased every other decision's
    ``summary_json`` (widen-review provenance) and exited 0.
    """
    if existing is None:
        return folded
    if _agrees_on_wire(existing, folded):
        return existing
    carried: dict[str, Any] = {"summary_json": existing.summary_json}
    if _is_unrecoverable_slot_key_origin(existing):
        carried["step_id"] = existing.step_id
        carried["slot_key"] = existing.slot_key
    elif existing.step_id == folded.step_id:
        carried["slot_key"] = existing.slot_key
    return folded.model_copy(update=carried)


def _rebuild_index_from_log(
    current: DecisionIndex,
    grouped: _Grouped,
) -> tuple[DecisionIndex, list[str], list[str]]:
    """Rebuild the FULL index from the log via the T008 canonical fold.

    Every folded entry goes through :func:`_reconcile_entry`: a PRE-repair entry that already agrees with the fold on the wire is
    kept verbatim; a disagreeing one takes the wire fields from the fold and
    carries the fields the wire never holds -- ``summary_json``
    (widen-review provenance) and the step_id/slot_key attribution
    split -- from the PRE-repair entry. Before this, a repair triggered by
    ONE stale status rebuilt every entry from the log and erased every other
    decision's ``summary_json``, exit 0.

    Fold A (review-feedback-2, cycle 2): for each
    decision_id, if *current* (the PRE-repair on-disk index) already holds
    an entry that is unrecoverable slot_key-origin evidence
    (:func:`_is_unrecoverable_slot_key_origin`), its attribution
    (``step_id``/``slot_key``) is KEPT from that entry -- the log cannot
    prove it, so it is never silently fabricated -- while its status and
    terminal fields, which ARE on the wire, still come from the fold (a
    stale status is repaired). The decision_id is recorded in the returned
    refused-list so the caller can warn loudly. A decision with NO
    pre-repair on-disk copy at all cannot be checked this way (the same
    undetectable case the module docstring documents) and folds from the
    log as before.

    Fold C (#470 dead-symbol gate + robustness): if folding a decision_id's
    event group instead raises ``index_fold.FoldError`` (a malformed group
    -- see the module docstring), that one decision_id is isolated from the
    rest of the run: its PRE-repair on-disk entry is kept unchanged if one
    exists (same shape as Fold A), or it is simply omitted from the rebuilt
    index if there is no pre-repair copy to fall back to. Either way the
    decision_id is recorded in the returned malformed-list so the caller can
    report the condition cleanly -- a malformed group for ONE decision must
    never crash the fold for every other, cleanly-folding decision in the
    same run.

    ``mission_id`` is taken from the rebuilt entries themselves (every
    opened event carries it) rather than re-reading ``meta.json`` — the log
    alone is authoritative here. Falls back to *current*'s ``mission_id``
    only for the degenerate empty-log case.
    """
    current_by_id = {e.decision_id: e for e in current.entries}
    lossy_ids: list[str] = []
    malformed_ids: list[str] = []
    rebuilt_entries: list[IndexEntry] = []
    for decision_id, events in sorted(grouped.items()):
        existing = current_by_id.get(decision_id)
        try:
            folded = _index_fold.fold_rows(events)
        except _index_fold.FoldError:
            malformed_ids.append(decision_id)
            if existing is not None:
                rebuilt_entries.append(existing)
            continue
        if existing is not None and _is_unrecoverable_slot_key_origin(existing):
            lossy_ids.append(decision_id)
        rebuilt_entries.append(_reconcile_entry(existing, folded))
    mission_id = rebuilt_entries[0].mission_id if rebuilt_entries else current.mission_id
    return DecisionIndex(mission_id=mission_id, entries=tuple(rebuilt_entries)), lossy_ids, malformed_ids


def _fold_diagnostics(
    grouped: _Grouped,
    index_by_id: dict[str, IndexEntry],
) -> tuple[list[str], list[dict[str, str]]]:
    """Run the canonical fold over every ledger-backed decision_id and report
    what the id-set comparison alone cannot see (#4919):

    - ``malformed_folds``: decision_ids whose rows raise ``index_fold.FoldError``
      -- reported on EVERY run, not just ``--repair``.
    - ``status_mismatch``: decision_ids present in BOTH the ledger and the
      index whose folded status disagrees with the on-disk index status (a
      stale entry).
    """
    malformed_ids: list[str] = []
    status_mismatch: list[dict[str, str]] = []
    for decision_id in sorted(grouped):
        existing = index_by_id.get(decision_id)
        try:
            folded = _index_fold.fold_rows(grouped[decision_id])
        except _index_fold.FoldError:
            malformed_ids.append(decision_id)
            continue
        if existing is not None and existing.status != folded.status:
            status_mismatch.append(
                {
                    "decision_id": decision_id,
                    "index_status": existing.status.value,
                    "folded_status": folded.status.value,
                }
            )
    return malformed_ids, status_mismatch


def _diagnose(
    repo_root: Path,
    ledger_dir: Path,
    mission_slug: str,
    *,
    ledger_home: bool = True,
) -> tuple[DecisionsReconciliationReport, _Grouped]:
    """Diagnose ledger/index divergence.

    The rows come from the Events read service; ``ledger_dir`` (PRIMARY/
    ``DECISION_LEDGER``) holds the index (#4966 AC-D2). Beyond the id-set
    comparison (missing/orphaned) this runs the canonical fold per decision_id
    (:func:`_fold_diagnostics`), so an unfoldable decision or a stale index
    status is caught by the read-only path too.

    WP17 (FR-009c, #5023): with *ledger_home* (the default) it also reports
    where the decision ledger lives and records
    ``DECISION_LEDGER_ONLY_ON_COORDINATION``.
    """
    ledger_rows = _read_decision_rows(repo_root, mission_slug)
    grouped: _Grouped = ledger_rows.grouped if ledger_rows is not None else {}
    index = _store.load_index(ledger_dir)
    log_ids = set(grouped)
    index_ids = {e.decision_id for e in index.entries}
    index_by_id = {e.decision_id: e for e in index.entries}

    malformed_ids, status_mismatch = _fold_diagnostics(grouped, index_by_id)
    orphaned, pre_ledger = _unaccounted(index, ledger_rows) if ledger_rows is not None else ([], [])

    findings: list[str] = []
    ledger: _fork.LedgerHomeFinding | None = None
    reconcile_steps: list[str] = []
    if ledger_home:
        ledger, steps = _fork.coordination_ledger_report(repo_root, mission_slug)
        reconcile_steps = list(steps)
        if _fork.ledger_is_coordination_only(ledger):
            findings.append("DECISION_LEDGER_ONLY_ON_COORDINATION")

    report = DecisionsReconciliationReport(
        mission_slug=mission_slug,
        log_decision_ids=sorted(log_ids),
        index_decision_ids=sorted(index_ids),
        missing_from_index=sorted(log_ids - index_ids),
        # A Mission with no ledger has nothing to back any entry: no entry is judged orphaned.
        orphaned_in_index=orphaned,
        malformed_folds=sorted(malformed_ids),
        status_mismatch=status_mismatch,
        ledger=ledger,
        reconcile_steps=reconcile_steps,
        findings=findings,
        ledger_absent=ledger_rows is None,
        pre_ledger=pre_ledger,
    )
    return report, grouped


def _repair(
    repo_root: Path,
    ledger_dir: Path,
    mission_slug: str,
) -> tuple[list[str], list[str]] | None:
    """Rebuild ``index.json`` from a FRESH in-lock read of the ledger, under the
    sidecar lock (I8: the SAME lock the write path uses, T010) — a concurrent
    open/resolve cannot race a repair, and a repair cannot race a concurrent
    open/resolve.

    Fold B (review-feedback-2, cycle 2): ``_diagnose``'s reads run BEFORE this
    lock is acquired, so this re-reads BOTH the ledger and the current index
    INSIDE the lock rather than accepting either as a pre-lock argument.

    Returns ``(lossy_ids, malformed_ids)``, or ``None`` when the service holds
    no ledger for the Mission (nothing is saved).
    """
    with _lock.decisions_lock(_lock.lock_path(ledger_dir), timeout_s=_lock.ACQUIRE_TIMEOUT_S, mission_slug=mission_slug, decision_id=None):
        ledger_rows = _read_decision_rows(repo_root, mission_slug)
        if ledger_rows is None:
            return None
        current = _store.load_index(ledger_dir)
        rebuilt, lossy_ids, malformed_ids = _rebuild_index_from_log(current, ledger_rows.grouped)
        _store.save_index(ledger_dir, _keep_pre_ledger_entries(current, rebuilt, ledger_rows))
        return lossy_ids, malformed_ids


def _keep_pre_ledger_entries(current: DecisionIndex, rebuilt: DecisionIndex, ledger: _Ledger) -> DecisionIndex:
    """*rebuilt* plus every *current* entry the ledger cannot account for that predates it.

    A rebuild sourced from the ledger alone would drop a decision recorded before the ledger began;
    such an entry is never removed (only one opened within the ledger's lifetime is an orphan).
    """
    rebuilt_ids = {entry.decision_id for entry in rebuilt.entries}
    kept = [
        entry for entry in current.entries if entry.decision_id not in rebuilt_ids and entry.decision_id not in ledger.grouped and _predates_ledger(entry, ledger)
    ]
    if not kept:
        return rebuilt
    return DecisionIndex(mission_id=rebuilt.mission_id or current.mission_id, entries=(*rebuilt.entries, *kept))


def _copy_coordination_only_ledger(repo_root: Path, mission_slug: str, ledger_dir: Path) -> None:
    """FR-009c / contract rule 4: additive-only copy of a coordination-only ledger.

    Reads ``decisions/index.json`` + ``DM-*.md`` from the COORDINATION
    BRANCH TIP (never the worktree -- the branch is what teardown destroys;
    T092 step 3) and copies them into the PRIMARY ledger dir, under the SAME
    sidecar lock the write path and ``_repair`` use. Index entries are
    merged with the single shared :func:`union_decision_index
    <specify_cli.consolidation.drivers.union_decision_index>` (P-M6 -- no
    second union). Never overwrites an existing PRIMARY entry/file. Creates
    NO commit (FR-009b): the existing PRIMARY committers (``spec-commit`` /
    ``accept``) commit the copy.
    """
    from specify_cli.consolidation.drivers import union_decision_index

    index_document, dm_contents = _fork.read_coordination_ledger_raw(repo_root, mission_slug)
    with _lock.decisions_lock(_lock.lock_path(ledger_dir), timeout_s=_lock.ACQUIRE_TIMEOUT_S, mission_slug=mission_slug, decision_id=None):
        if index_document is not None:
            current_raw = _store.load_index(ledger_dir).model_dump(mode="json")
            merged_raw = union_decision_index(current_raw, index_document)
            merged = DecisionIndex.model_validate(merged_raw)
            _store.save_index(ledger_dir, merged)
        decisions_path = _store.decisions_dir(ledger_dir)
        decisions_path.mkdir(parents=True, exist_ok=True)
        for name, content in dm_contents.items():
            dest = decisions_path / name
            if not dest.exists():
                dest.write_text(content, encoding="utf-8")


def _emit_lossy_attribution_warning(report: DecisionsReconciliationReport) -> None:
    """Fold A (review-feedback-2, cycle 2): warn loudly when ``--repair``
    refused to rewrite a decision's attribution rather than fabricate it."""
    if not report.lossy_attribution:
        return
    console.print(
        f"  [red]refused to rewrite[/red] ({len(report.lossy_attribution)}) decision(s) with "
        "unrecoverable slot_key attribution -- the opening row only carries a single collapsed "
        "step_id field, so a slot_key-origin decision cannot be faithfully "
        f"rebuilt from the ledger alone; kept pre-repair attribution unchanged: {', '.join(report.lossy_attribution)}"
    )


def _malformed_fold_remedy_text(report: DecisionsReconciliationReport) -> str | None:
    """#4919: the ONE remedy
    sentence for a malformed-fold refusal -- "left in place" plus how to
    inspect the decision further. Shared by :func:`_emit_malformed_fold_warning`
    (human mode, embedded in the printed line) and :func:`_emit_json` (its own
    ``remedy`` field) so both surfaces carry identical remedy text, never two
    independently-worded copies. ``None`` when there is nothing to remedy."""
    if not report.malformed_folds:
        return None
    return (
        "left in place: the pre-repair index entry is kept unchanged where one existed, "
        "otherwise the decision_id stays out of the index (never invented). Inspect with "
        f"'spec-kitty agent decision list --mission {report.mission_slug}' and the Mission's decision rows "
        "(the Events read service's Mission history)."
    )


def _emit_malformed_fold_warning(report: DecisionsReconciliationReport) -> None:
    """Fold C (#470 dead-symbol gate + robustness) / #4919:
    report -- rather than crash on -- a decision_id whose event group could
    not be folded. Names each id and appends the shared remedy text
    ("left in place" plus how to inspect further)."""
    remedy = _malformed_fold_remedy_text(report)
    if remedy is None:
        return
    console.print(
        f"  [red]could not fold[/red] ({len(report.malformed_folds)}) decision(s) from their ledger rows -- "
        "the decision rows for these decision_ids do not satisfy the canonical fold's "
        f"invariants (index_fold.FoldError); {remedy} Affected: {', '.join(report.malformed_folds)}"
    )


def _emit_status_mismatch_warning(report: DecisionsReconciliationReport) -> None:
    """#4919: report a stale index status -- the id set
    agrees with the log, but the recorded status does not (e.g. the index
    still says ``deferred`` after a ``resolve`` landed in the log)."""
    if not report.status_mismatch:
        return
    detail = ", ".join(f"{item['decision_id']} (index={item['index_status']}, log={item['folded_status']})" for item in report.status_mismatch)
    console.print(f"  [red]stale status[/red] ({len(report.status_mismatch)}) index entry disagrees with the folded ledger: {detail}")


def _ledger_finding_to_json(ledger: _fork.LedgerHomeFinding) -> dict[str, object]:
    return {
        "state": ledger.state,
        "entries_only_on_coordination": list(ledger.entries_only_on_coordination),
        "dm_files_only_on_coordination": list(ledger.dm_files_only_on_coordination),
    }


def _emit_ledger_home_human(report: DecisionsReconciliationReport) -> None:
    """WP17: print the ledger home when it is coordination-only, then the
    human-readable (never executed) reconcile steps."""
    if report.ledger is not None and _fork.ledger_is_coordination_only(report.ledger):
        console.print(
            f"  [red]decisions ledger[/red]: only on the coordination branch "
            f"({len(report.ledger.entries_only_on_coordination)} entr(ies), "
            f"{len(report.ledger.dm_files_only_on_coordination)} DM file(s))"
        )
    for step in report.reconcile_steps:
        console.print(f"  [yellow]reconcile:[/yellow] {step}")


def _emit_human(report: DecisionsReconciliationReport) -> None:
    if report.ledger_absent:
        console.print(f"[yellow]no ledger[/yellow]: {report.mission_slug} -- the Events service holds no ledger for this Mission, so nothing is reconciled.")
    elif report.clean:
        suffix = " (repaired)" if report.repaired else ""
        console.print(f"[green]ok[/green]: {report.mission_slug} -- decisions index matches the ledger ({len(report.log_decision_ids)} decision(s)){suffix}.")
    else:
        console.print(f"[yellow]diverged[/yellow]: {report.mission_slug}")
        if report.missing_from_index:
            console.print(f"  missing from index ({len(report.missing_from_index)}): {', '.join(report.missing_from_index)}")
        if report.orphaned_in_index:
            console.print(f"  orphaned in index, no backing row ({len(report.orphaned_in_index)}): {', '.join(report.orphaned_in_index)}")
    if report.pre_ledger:
        console.print(
            f"  [cyan]kept[/cyan] ({len(report.pre_ledger)}) index entr(ies) opened before the Mission's ledger began; "
            f"the ledger cannot account for them, so they are reported and never removed: {', '.join(report.pre_ledger)}"
        )
    _emit_ledger_home_human(report)
    if report.ledger_copied:
        console.print(
            f"  [green]copied[/green] decisions ledger from the coordination branch -- commit with "
            f'`spec-kitty spec-commit -m "..." kitty-specs/{report.mission_slug}/decisions/` (or '
            "`spec-kitty accept`); no commit was created."
        )
    _emit_lossy_attribution_warning(report)
    _emit_malformed_fold_warning(report)
    _emit_status_mismatch_warning(report)


def _emit_json(report: DecisionsReconciliationReport) -> None:
    """#4919: when
    ``malformed_folds`` is non-empty, the single JSON document carries a
    ``remedy`` field (:func:`_malformed_fold_remedy_text`) -- the SAME
    "left in place" + inspection-pointer text the human-mode warning prints
    -- so a ``--json`` refusal is not silently poorer than the human one.

    WP17: ``ledger`` and ``reconcile_steps`` are present when the ledger home
    was computed. ``ledger_absent`` says the Events service holds no ledger
    for the Mission.
    """
    payload: dict[str, object] = {
        "mission_slug": report.mission_slug,
        "clean": report.clean,
        "log_decision_ids": report.log_decision_ids,
        "index_decision_ids": report.index_decision_ids,
        "missing_from_index": report.missing_from_index,
        "orphaned_in_index": report.orphaned_in_index,
        "repaired": report.repaired,
        "lossy_attribution": report.lossy_attribution,
        "malformed_folds": report.malformed_folds,
        "status_mismatch": report.status_mismatch,
        "ledger_absent": report.ledger_absent,
        "pre_ledger": report.pre_ledger,
        "remedy": _malformed_fold_remedy_text(report),
        "findings": report.findings,
        "ledger_copied": report.ledger_copied,
    }
    if report.ledger is not None:
        payload["ledger"] = _ledger_finding_to_json(report.ledger)
        payload["reconcile_steps"] = list(report.reconcile_steps)
    console.print_json(json.dumps(payload, indent=2))


#: Appended to the lock refusal when ``--repair`` already rebuilt the index under
#: an earlier hold and only the coordination-only ledger copy then timed out, so
#: the operator is not told the rebuild was lost (#6763 review).
_INDEX_REBUILT_NOTE = (
    " The index rebuild finished under an earlier hold and was saved; only the coordination-only ledger copy was skipped, so retry to complete it."
)


def _run_repair_phases(
    report: DecisionsReconciliationReport,
    ledger_dir: Path,
    *,
    repo_root: Path,
    mission_slug: str,
    progress: dict[str, bool],
) -> tuple[list[str], list[str], bool]:
    """Run ``--repair``'s two locked phases; return ``(lossy, malformed, ledger_copied)``.

    When the in-lock read finds no ledger for the Mission, the index is not
    rebuilt (nothing would back any entry); the coordination-only ledger copy
    still runs.

    Each phase takes the decisions lock through ``decisions/lock.py`` and may
    raise its refusal. ``progress["index_rebuilt"]`` turns true once the first
    phase has saved, so the caller can say so if the second phase is refused.
    """
    repaired = _repair(repo_root, ledger_dir, mission_slug)
    lossy_ids, malformed_ids = repaired if repaired is not None else ([], [])
    progress["index_rebuilt"] = repaired is not None
    ledger_only_coord = report.ledger is not None and _fork.ledger_is_coordination_only(report.ledger)
    if ledger_only_coord:
        # FR-009c / contract rule 4: additive-only copy of a coordination-only ledger.
        _copy_coordination_only_ledger(repo_root, mission_slug, ledger_dir)
    return lossy_ids, malformed_ids, ledger_only_coord


def _emit_report(report: DecisionsReconciliationReport, json_output: bool) -> None:
    """Emit the ONE report document in the requested mode."""
    if json_output:
        _emit_json(report)
    else:
        _emit_human(report)


def _emit_lock_refusal(exc: DecisionError, json_output: bool, *, index_rebuilt: bool) -> None:
    """Render the decisions-lock refusal as this family's ONE document (#6763).

    It lands BEFORE any report is emitted, so ``--json`` callers get exactly one
    C2 document and human callers exactly one error line, in the same
    ``Error: [CODE] message`` shape the owned-refusal path uses (#5445).
    """
    message = str(exc) + (_INDEX_REBUILT_NOTE if index_rebuilt else "")
    if json_output:
        console.emit_json(_json_error(exc.code.value, message))
    else:
        console.print(f"[red]Error:[/red] [{exc.code.value}] {message}")


def run_decisions_reconciliation(
    repo_root: Path,
    mission: str,
    *,
    json_output: bool,
    repair: bool,
) -> None:
    """Entry point for ``doctor decisions`` (T012,
    ``contracts/decisions-doctor.md``).

    Diagnose (default): read-only report of ledger/index divergence —
    decisions in the Mission's ledger (the Events read service) missing from
    the index, index entries with no backing row, a decision_id whose rows
    cannot be folded at all (``malformed_folds``), and an index entry whose
    status disagrees with the folded rows (``status_mismatch``). A Mission the
    service holds no ledger for is reported as such (``ledger_absent``) and
    nothing is judged. Always exits 0, even when the report is not clean
    (report-only, matching the ``doctor review-cycle-reconcile`` precedent).

    ``--repair``: rebuild ``index.json`` from the ledger via the canonical
    fold, under the sidecar lock. A no-op (no write) when the ledger and index
    already agree. #4919: repair never drops a decision it cannot
    fold -- a malformed decision's pre-repair index entry is left unchanged
    (or stays absent if it never had one) and named in ``malformed_folds``.
    When any decision remains malformed after a repair attempt, the command
    reports it (exactly one report — human or JSON, never a second document)
    and then exits **1**; it exits 0 only when every decision the repair
    touched folds cleanly.

    #6763: a decisions-lock wait that times out is a REFUSAL, not a report.
    Both acquisitions (the ``--repair`` rebuild and the additive
    coordination-only ledger copy) go through
    :func:`specify_cli.decisions.lock.decisions_lock`, whose timeout is the
    one decisions-lock refusal (``DecisionError(LOCK_TIMEOUT)``). That error is rendered as this family's
    C2 envelope (``{"ok": false, "error": {...}}`` under ``--json``, a Rich
    ``Error:`` line otherwise) and the command exits 1. Nothing is written by
    the refused hold, whose critical section never ran; when the index rebuild
    was already saved under an earlier hold and only the coordination-only
    ledger copy was refused, the error says so (``_INDEX_REBUILT_NOTE``).
    Never a raw ``LockAcquireTimeout``
    traceback, and never a partial report followed by an error document.
    """
    # Function-local (H2/I-6 precedent, ``_review_cycle_reconcile_doctor.py``):
    # avoids a doctor <-> selector-resolution module-load cycle.
    from specify_cli.cli.selector_resolution import (
        resolve_mission_dir_with_bare_modern_fold,
    )

    mission_root = resolve_mission_dir_with_bare_modern_fold(mission, repo_root, json_mode=json_output)
    mission_slug = mission_root.name
    ledger_dir = _ledger_dir(repo_root, mission_slug)

    report, _grouped = _diagnose(repo_root, ledger_dir, mission_slug)

    if repair and not report.clean:
        progress: dict[str, bool] = {"index_rebuilt": False}
        try:
            lossy_ids, malformed_ids, ledger_only_coord = _run_repair_phases(report, ledger_dir, repo_root=repo_root, mission_slug=mission_slug, progress=progress)
        except DecisionError as exc:
            # #6763: only the decisions-lock refusal is this command's refusal;
            # any other DecisionError is not ours to reinterpret, so it keeps
            # propagating unchanged.
            if not _lock.is_lock_timeout(exc):
                raise
            _emit_lock_refusal(exc, json_output, index_rebuilt=progress["index_rebuilt"])
            raise typer.Exit(1) from exc
        report, _grouped = _diagnose(repo_root, ledger_dir, mission_slug)
        report.repaired = True
        report.lossy_attribution = sorted(lossy_ids)
        report.malformed_folds = sorted(malformed_ids)
        report.ledger_copied = ledger_only_coord

    _emit_report(report, json_output)

    # #4919: --repair exits non-zero when it could not reconcile every
    # decision (a malformed decision that remains after the rebuild attempt).
    # The read-only diagnose path (repair=False) always exits 0 (report-only).
    if repair and report.malformed_folds:
        raise typer.Exit(1)

    raise typer.Exit(0)
