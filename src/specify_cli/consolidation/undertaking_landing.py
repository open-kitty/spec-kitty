"""Landing a Mission whose recorded definition iterates no work packages.

The work-package consolidation pipeline attributes every landed change to an
approved work package, through lanes, approval stamps and review windows. A
Mission whose Mission Type declares no work packages (Open Packs' ``research``
and ``documentation``, project-defined types like them) has none of these, so
that pipeline refuses all of its content. The Architect's ruling of 23 December
2026 (Crossroads Undertaking II, C) says what admits its landing instead:

    Landing is admissible when the undertaking has fulfilled its applicable
    requirements, been accepted, and satisfied any authorisation conditions
    governing integration or publication. For undertakings without work
    packages, derive these conditions from the applicable recorded definition.
    [...] Preserve the relationship between the accepted content and the content
    actually integrated. Retain work-package approval bounds where applicable.

So a landing here requires, each refused with its own code:

* **fulfilment and authorisation** (``UNDERTAKING_NOT_FULFILLED``): the Mission's
  committed progression record shows its run reached the definition's ``end``.
  The definition admits ``end`` only through the transitions it declares, so a
  type whose end is an authorised decision (research: ``authorize-publication``
  on ``approve``) cannot reach it without that decision;
* **acceptance** (``ACCEPTANCE_NOT_RECORDED``): ``spec-kitty accept`` recorded it,
  with the commit it accepted (``accept_commit``);
* **accepted content is the content landed** (``ACCEPTED_CONTENT_CHANGED``): every
  commit on the Mission branch after ``accept_commit`` changes only the Mission's
  own bookkeeping (its ``mission-events.jsonl``, and in its ``meta.json`` only the
  keys ``spec-kitty accept`` writes), so the tree integrated is the tree accepted;
* the target's record of the Mission, if it holds one, is one the Mission branch's
  continues (``PROGRESSION_HISTORY_DIVERGED``);
* a clean merge into the target (``LANDING_CONFLICT``), whose copy of the Mission's
  own files is the accepted copy, under the same bookkeeping allowance
  (``ACCEPTED_CONTENT_CHANGED``; Operator ruling of 24 December 2026, "Refuse it":
  a target that changed them after the acceptance would land content nobody accepted).

The landing is one merge commit of the target and the Mission branch, plus one
commit stamping ``merged_at`` / ``merged_commit`` in the Mission's ``meta.json``,
built without touching any checkout and moved onto the target by
compare-and-swap (:func:`specify_cli.git.ref_advance.advance_branch_ref`), which
refuses a dirty checkout of the target and resyncs a clean one. Nothing about a
work-package Mission changes: it never takes this route.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kernel.clock import now_utc_iso
from kernel.meta_decode import MetaDecodeError, decode_meta
from specify_cli.mission_metadata import load_meta_strict

__all__ = [
    "UndertakingLandingRefused",
    "land_undertaking",
    "lands_without_work_packages",
]

_LANES_FILE = "lanes.json"


class UndertakingLandingRefused(RuntimeError):
    """A landing condition does not hold; nothing was changed."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class UndertakingLandingReport:
    """What a landing did (or, in a dry run, would do)."""

    mission_slug: str
    mission_branch: str
    target_branch: str
    accept_commit: str
    landed_commit: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mission_slug": self.mission_slug,
            "mission_branch": self.mission_branch,
            "target_branch": self.target_branch,
            "accept_commit": self.accept_commit,
            "landed_commit": self.landed_commit,
            "notes": list(self.notes),
        }


def _git(repo: Path, *args: str, env: dict[str, str] | None = None, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False, env=env, input=stdin)


def _mission_dir(repo_root: Path, mission_slug: str) -> Path:
    """The directory holding the Mission's ``meta.json`` and recorded definition, through the placement seam."""
    from mission_runtime import MissionArtifactKind, read_dir_for

    return read_dir_for(repo_root, mission_slug, kind=MissionArtifactKind.PRIMARY_METADATA)


def lands_without_work_packages(repo_root: Path, mission_slug: str) -> bool:
    """Whether ``mission_slug`` takes this route: its recorded definition iterates no work packages.

    It also has no work-package task file and no ``lanes.json``; a Mission with any
    of these keeps the work-package pipeline and its approval bounds.
    """
    from runtime.next.mission_definition import MissionDefinitionError, frozen_definition

    mission_dir = _mission_dir(repo_root, mission_slug)
    try:
        definition = frozen_definition(mission_dir)
    except MissionDefinitionError:
        return False
    if definition is None or definition.code_producing():
        return False
    if (mission_dir / _LANES_FILE).exists():
        return False
    return next((mission_dir / "tasks").glob("WP*.md"), None) is None


def _read_meta(repo_root: Path, ref: str, mission_slug: str) -> dict[str, Any]:
    shown = _git(repo_root, "show", f"{ref}:kitty-specs/{mission_slug}/meta.json")
    if shown.returncode != 0:
        raise UndertakingLandingRefused("MISSION_META_UNREADABLE", f"kitty-specs/{mission_slug}/meta.json cannot be read on {ref!r}: {shown.stderr.strip()}")
    try:
        decoded = decode_meta(shown.stdout, on_malformed="raise")
    except MetaDecodeError as exc:
        raise UndertakingLandingRefused("MISSION_META_UNREADABLE", f"kitty-specs/{mission_slug}/meta.json on {ref!r} cannot be read: {exc}") from exc
    if decoded is None:
        raise UndertakingLandingRefused("MISSION_META_UNREADABLE", f"kitty-specs/{mission_slug}/meta.json on {ref!r} is empty")
    return decoded


def _tip(repo_root: Path, branch: str) -> str:
    resolved = _git(repo_root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}^{{commit}}")
    if resolved.returncode != 0:
        raise UndertakingLandingRefused("LANDING_BRANCH_MISSING", f"branch {branch!r} does not exist")
    return resolved.stdout.strip()


_Rows = list[tuple[str, dict[str, Any]]]


def _run_rows_at(repo_root: Path, ref: str, mission_slug: str, mission_id: str | None, *, where: str) -> _Rows:
    """The latest run's progression rows of the Mission's record at ``ref`` (empty when it holds none).

    A record that is malformed or holds two runs proves nothing; it is refused with
    its own code, never guessed at.
    """
    from runtime.next._internal_runtime import RecordedHistoryError
    from runtime.next.progression_record import run_rows_from_log
    from specify_cli.mission_v1.events import MISSION_EVENTS_FILE

    shown = _git(repo_root, "show", f"{ref}:kitty-specs/{mission_slug}/{MISSION_EVENTS_FILE}")
    try:
        return run_rows_from_log(shown.stdout, mission_slug, mission_id=mission_id) if shown.returncode == 0 else []
    except RecordedHistoryError as exc:
        raise UndertakingLandingRefused(exc.error_code, f"{mission_slug}'s recorded progression on {where} cannot be read: {exc}") from exc


def _check_fulfilled(repo_root: Path, mission_slug: str, mission_id: str | None, mission_branch: str) -> _Rows:
    """The record committed on the Mission branch shows its latest run reached ``end``; its rows are returned."""
    from spec_kitty_events.mission_next import MISSION_RUN_COMPLETED

    rows = _run_rows_at(repo_root, mission_branch, mission_slug, mission_id, where=repr(mission_branch))
    if not any(event_type == MISSION_RUN_COMPLETED for event_type, _payload in rows):
        raise UndertakingLandingRefused(
            "UNDERTAKING_NOT_FULFILLED",
            f"{mission_slug}'s recorded progression does not reach its definition's end; "
            "run `spec-kitty next` until it does (a step that ends on a decision needs that decision's event).",
        )
    return rows


def _check_target_record_agrees(repo_root: Path, mission_slug: str, mission_id: str | None, target_branch: str, target_tip: str, rows: _Rows) -> None:
    """The target holds no record of the Mission, or one this branch's record continues (``PROGRESSION_HISTORY_DIVERGED``).

    A target that carries rows of the Mission's run that the Mission branch does not
    (another clone advanced the same run, or started another, and landed its record)
    cannot be merged into one history: the record's merge driver refuses both sides
    advancing one run, and unions two runs into a record that proves nothing. It is
    refused by name, before any merge, never as a raw conflict.
    """
    held = _run_rows_at(repo_root, target_tip, mission_slug, mission_id, where=repr(target_branch))
    if not held or held == rows[: len(held)]:
        return
    run_id = str(rows[0][1].get("run_id")) if rows else "?"
    held_run = str(held[0][1].get("run_id"))
    if held_run != run_id:
        what = f"records run {held_run} of {mission_slug}, while {{branch}} records run {run_id}"
    else:
        first = next((index for index, row in enumerate(held) if index >= len(rows) or row != rows[index]), len(held))
        what = f"records run {run_id} of {mission_slug} differently from {{branch}}, from its row {first + 1} on"
    raise UndertakingLandingRefused(
        "PROGRESSION_HISTORY_DIVERGED",
        f"{target_branch!r} {what.format(branch='the Mission branch')}: another clone advanced the Mission and landed its record. "
        f"Nothing was changed. Reconcile the record on the Mission branch: merge {target_branch!r} into it, keep one history of "
        f"run {run_id} in mission-events.jsonl, commit, run `spec-kitty next` to the end and accept the Mission again, then land.",
    )


def _check_accepted_content_unchanged(repo_root: Path, mission_slug: str, accept_commit: str, mission_branch: str) -> None:
    """The tree that lands is the tree accepted: nothing but the Mission's bookkeeping differs since ``accept_commit``.

    The bookkeeping is the Mission's ``mission-events.jsonl`` and, in its ``meta.json``,
    the keys acceptance writes (:data:`_ACCEPTANCE_META_KEYS`); any other key that
    differs is a change to the accepted content.

    Compared as the net difference between the accepted commit and the Mission
    branch's tip, which is what a landing integrates: a change made and undone
    again after the acceptance lands nothing, and is not refused.
    """
    from kernel.git.listing import changed_paths

    if _git(repo_root, "merge-base", "--is-ancestor", accept_commit, mission_branch).returncode != 0:
        raise UndertakingLandingRefused(
            "ACCEPTED_CONTENT_CHANGED", f"the accepted commit {accept_commit[:12]} is not on {mission_branch!r}; accept the Mission again"
        )
    meta_path = f"kitty-specs/{mission_slug}/meta.json"
    allowed = {meta_path, f"kitty-specs/{mission_slug}/mission-events.jsonl"}
    paths = {str(path) for path in changed_paths(repo_root, accept_commit, mission_branch)}
    changed = sorted(paths - allowed)
    if meta_path in paths:
        changed.extend(_meta_changed_beyond_acceptance(repo_root, mission_slug, accept_commit, mission_branch))
    if changed:
        raise UndertakingLandingRefused(
            "ACCEPTED_CONTENT_CHANGED",
            f"{mission_branch!r} changed after its acceptance at {accept_commit[:12]}: {', '.join(changed)}. "
            "Accept the Mission again so what lands is what was accepted.",
        )


#: The ``meta.json`` keys ``spec-kitty accept`` writes (``record_acceptance``, and the status
#: cutover it stamps): the only keys that may differ from the accepted commit's copy.
_ACCEPTANCE_META_KEYS = frozenset({"accepted_at", "accepted_by", "acceptance_mode", "accepted_from_commit", "accept_commit", "acceptance_history", "status_phase"})
_ABSENT = object()


def _meta_changed_beyond_acceptance(repo_root: Path, mission_slug: str, accept_commit: str, ref: str) -> list[str]:
    """``meta.json`` keys other than the acceptance's own that differ between ``accept_commit`` and ``ref``, named as paths."""
    before = _read_meta(repo_root, accept_commit, mission_slug)
    after = _read_meta(repo_root, ref, mission_slug)
    keys = sorted(key for key in (set(before) | set(after)) - _ACCEPTANCE_META_KEYS if before.get(key, _ABSENT) != after.get(key, _ABSENT))
    return [f"kitty-specs/{mission_slug}/meta.json ({key})" for key in keys]


def _merged_tree(repo_root: Path, target_tip: str, mission_tip: str) -> str:
    """The tree of merging the Mission branch into the target, written without touching any checkout."""
    from kernel.git import GitCommandError, merge_tree

    try:
        merged = merge_tree(repo_root, target_tip, mission_tip)
    except GitCommandError as exc:
        raise UndertakingLandingRefused("LANDING_FAILED", f"the merge into the target could not be computed: {exc}") from exc
    if merged.conflicted:
        detail = ", ".join(dict.fromkeys(str(path) for path in merged.conflicted))
        raise UndertakingLandingRefused(
            "LANDING_CONFLICT", f"the Mission branch does not merge cleanly into the target; conflicting: {detail}. Nothing was changed."
        )
    return merged.tree


def _check_merged_content_is_accepted(repo_root: Path, mission_slug: str, accept_commit: str, tree: str, target_branch: str) -> None:
    """The merge result's copy of the Mission's own files is the accepted copy (Operator ruling, 24 Dec 2026: "Refuse it").

    The branch-tip check proves the Mission branch adds nothing unaccepted; this one
    proves the merge does not either: a target that cleanly changed the Mission's
    files after the acceptance would otherwise land content nobody accepted. The same
    bookkeeping allowance holds: in ``meta.json`` only the acceptance's keys may
    differ. The record is not compared here: :func:`_check_target_record_agrees`
    has already refused a target whose record the Mission branch's does not continue.
    """
    from kernel.git.listing import changed_paths

    prefix = f"kitty-specs/{mission_slug}/"
    meta_path, log_path = f"{prefix}meta.json", f"{prefix}mission-events.jsonl"
    paths = {str(path) for path in changed_paths(repo_root, accept_commit, tree, pathspecs=(prefix,))}
    changed = sorted(paths - {meta_path, log_path})
    if meta_path in paths:
        changed.extend(_meta_changed_beyond_acceptance(repo_root, mission_slug, accept_commit, tree))
    if changed:
        raise UndertakingLandingRefused(
            "ACCEPTED_CONTENT_CHANGED",
            f"merging into {target_branch!r} changes the Mission's own files from what was accepted at {accept_commit[:12]}: "
            f"{', '.join(changed)}. {target_branch!r} changed them after the acceptance; merge {target_branch!r} into the "
            "Mission branch, accept the Mission again so what lands is what was accepted, then land. Nothing was changed.",
        )


def _merge_commit(repo_root: Path, tree: str, target_tip: str, mission_tip: str, message: str) -> str:
    made = _git(repo_root, "commit-tree", tree, "-p", target_tip, "-p", mission_tip, "-m", message)
    if made.returncode != 0:
        raise UndertakingLandingRefused("LANDING_FAILED", made.stderr.strip())
    return made.stdout.strip()


def _stamp_commit(repo_root: Path, parent: str, mission_slug: str, merged_commit: str) -> str:
    """A commit on ``parent`` whose only change is ``merged_at`` / ``merged_commit`` in the Mission's meta.json."""
    meta_path = f"kitty-specs/{mission_slug}/meta.json"
    meta = _read_meta(repo_root, parent, mission_slug)
    meta["merged_at"] = now_utc_iso()
    meta["merged_commit"] = merged_commit
    blob = _git(repo_root, "hash-object", "-w", "--stdin", stdin=json.dumps(meta, indent=2, ensure_ascii=False) + "\n").stdout.strip()
    with tempfile.TemporaryDirectory(prefix="spec-kitty-landing-") as scratch:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(scratch) / "index"))
        for args in (("read-tree", parent), ("update-index", "--cacheinfo", f"100644,{blob},{meta_path}")):
            done = _git(repo_root, *args, env=env)
            if done.returncode != 0:
                raise UndertakingLandingRefused("LANDING_FAILED", done.stderr.strip())
        tree = _git(repo_root, "write-tree", env=env).stdout.strip()
    made = _git(repo_root, "commit-tree", tree, "-p", parent, "-m", f"Record the landing of {mission_slug}")
    if made.returncode != 0:
        raise UndertakingLandingRefused("LANDING_FAILED", made.stderr.strip())
    return made.stdout.strip()


def land_undertaking(repo_root: Path, mission_slug: str, target_branch: str, *, dry_run: bool = False) -> UndertakingLandingReport:
    """Land ``mission_slug`` onto ``target_branch`` if every condition holds (see the module docstring).

    Raises :class:`UndertakingLandingRefused` naming the condition that does not
    hold; nothing is changed then. ``dry_run`` checks every condition and changes
    nothing.
    """
    from specify_cli.git.ref_advance import RefAdvanceDirtyWorktreeError, RefAdvanceError, RefResyncError, advance_branch_ref

    head = _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    local_meta = load_meta_strict(_mission_dir(repo_root, mission_slug))
    mission_branch = str(local_meta.get("mission_branch") or head)
    # Asked first: a branch always holds its own tip, which would read as already landed.
    if mission_branch == target_branch:
        raise UndertakingLandingRefused("LANDING_NOTHING_TO_LAND", f"{mission_slug} was written on {target_branch!r} itself; there is no Mission branch to land")
    meta = _read_meta(repo_root, mission_branch, mission_slug)
    _refuse_if_already_landed(repo_root, mission_slug, mission_branch, target_branch, meta)
    rows = _check_fulfilled(repo_root, mission_slug, meta.get("mission_id"), mission_branch)
    accept_commit = str(meta.get("accept_commit") or "").strip()
    if not str(meta.get("accepted_at") or "").strip() or not accept_commit:
        raise UndertakingLandingRefused(
            "ACCEPTANCE_NOT_RECORDED", f"{mission_slug} has no recorded acceptance on {mission_branch!r}; run `spec-kitty accept --mission {mission_slug}`"
        )
    _check_accepted_content_unchanged(repo_root, mission_slug, accept_commit, mission_branch)

    report = UndertakingLandingReport(mission_slug=mission_slug, mission_branch=mission_branch, target_branch=target_branch, accept_commit=accept_commit)
    target_tip = _tip(repo_root, target_branch)
    mission_tip = _tip(repo_root, mission_branch)
    _check_target_record_agrees(repo_root, mission_slug, meta.get("mission_id"), target_branch, target_tip, rows)
    tree = _merged_tree(repo_root, target_tip, mission_tip)
    _check_merged_content_is_accepted(repo_root, mission_slug, accept_commit, tree, target_branch)
    merge = _merge_commit(repo_root, tree, target_tip, mission_tip, f"Land {mission_slug} ({mission_branch}, accepted at {accept_commit[:12]})")
    # Asked before the dry run answers, so a dry run that passes is a landing that proceeds.
    if head == mission_branch and _has_tracked_changes(repo_root):
        raise UndertakingLandingRefused(
            "LANDING_CHECKOUT_DIRTY",
            f"the repository root checkout (on {mission_branch!r}) has uncommitted changes; commit or stash them, then land again. Nothing was changed.",
        )
    if dry_run:
        report.notes.append("dry run: every landing condition holds; nothing was changed")
        return report
    stamped = _stamp_commit(repo_root, merge, mission_slug, merge)
    # The target moves first, by compare-and-swap; a checkout of the target elsewhere is
    # dirty-checked before it moves and resynced after. Only then does the repository root
    # checkout leave the Mission branch, so every failure is reported as what it is.
    try:
        advance_branch_ref(repo_root, target_branch, stamped, expected_old_sha=target_tip)
    except RefResyncError as exc:
        raise UndertakingLandingRefused(
            "LANDING_CHECKOUT_NOT_RESYNCED",
            f"{target_branch!r} now holds the landing ({stamped[:12]}), but a checkout of it could not be brought up to date: {exc}",
        ) from exc
    except (RefAdvanceError, RefAdvanceDirtyWorktreeError) as exc:
        raise UndertakingLandingRefused("LANDING_REFUSED", f"{target_branch!r} was not moved: {exc}. Nothing was changed.") from exc
    notes = [f"{target_branch} now at {stamped[:12]} (merge {merge[:12]}); {mission_branch} is kept"]
    if head == mission_branch:
        switched = _git(repo_root, "checkout", "-q", target_branch)
        if switched.returncode != 0:
            notes.append(f"the repository root checkout stays on {mission_branch!r}: {switched.stderr.strip()}")
    return UndertakingLandingReport(
        mission_slug=mission_slug,
        mission_branch=mission_branch,
        target_branch=target_branch,
        accept_commit=accept_commit,
        landed_commit=stamped,
        notes=notes,
    )


def _has_tracked_changes(repo_root: Path) -> bool:
    """Whether the checkout has uncommitted changes to tracked files (untracked files do not count)."""
    unstaged = _git(repo_root, "diff", "--quiet").returncode != 0
    staged = _git(repo_root, "diff", "--cached", "--quiet").returncode != 0
    return unstaged or staged


def _refuse_if_already_landed(repo_root: Path, mission_slug: str, mission_branch: str, target_branch: str, meta: dict[str, Any]) -> None:
    """A Mission lands once: refused when the target (or the branch) records its landing or already holds its tip."""
    target_meta: dict[str, Any] = {}
    try:
        target_meta = _read_meta(repo_root, target_branch, mission_slug)
    except UndertakingLandingRefused:
        target_meta = {}  # the target does not hold the Mission yet
    landed_at = str(target_meta.get("merged_at") or meta.get("merged_at") or "").strip()
    if landed_at:
        raise UndertakingLandingRefused("ALREADY_LANDED", f"{mission_slug} records a landing on {target_branch!r} at {landed_at}")
    mission_tip = _git(repo_root, "rev-parse", "--verify", "--quiet", f"refs/heads/{mission_branch}^{{commit}}").stdout.strip()
    if mission_tip and _git(repo_root, "merge-base", "--is-ancestor", mission_tip, f"refs/heads/{target_branch}").returncode == 0:
        raise UndertakingLandingRefused("ALREADY_LANDED", f"{target_branch!r} already holds {mission_branch!r} ({mission_tip[:12]})")
