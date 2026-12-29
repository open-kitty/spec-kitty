"""Read-only finder of a decision ledger committed only on the coordination branch.

Mission ``coord-artifact-single-home-01M3V4BE`` WP17 (FR-009c/FR-011;
``contracts/doctor-decisions-fork-report.md``). The ONE place that knows how
to compare the PRIMARY and COORDINATION copies of a Mission's decision ledger
(``decisions/index.json`` + ``decisions/DM-*.md``) -- shared by ``doctor
decisions``, coordination teardown and the consolidation preflight (NFR-004
single authority; DIRECTIVE_044).

The decision ROWS are not compared here: they are written to, and served by,
the Events services, one ledger per Mission, so there is no second local copy
of them to diverge (the stream comparison of WP17 left with the local log).

READ-ONLY by construction (FR-016 US4.1 control): this module never calls
``write_dir``, ``CoordinationWorkspace.resolve``/``teardown``, or any
decisions append primitive -- only :meth:`PlacementSeam.read_dir`,
:func:`~specify_cli.missions._read_path_resolver.coord_feature_dir` (pure path
composition, no filesystem touch) and ``git show``/``git ls-tree``. The
coordination side of the ledger comparison always reads the branch tip
(never the worktree copy, which may be stale and is not what teardown
destroys -- contract rule 4 / T092).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from kernel.git import GitCommandError, GitPath, tree_entry, tree_paths
from kernel.git.read_cache import cached_ref_read

from mission_runtime import MissionArtifactKind, placement_seam

from specify_cli.core.constants import KITTY_SPECS_DIR
from specify_cli.core.git_ops import run_command
from specify_cli.lanes.branch_naming import coord_mission_dir_name
from specify_cli.missions._read_path_resolver import coord_feature_dir, read_primary_meta

__all__ = [
    "LedgerHomeFinding",
    "LedgerProbeError",
    "coordination_ledger_report",
    "coordination_only_ledger",
    "ledger_is_coordination_only",
    "read_coordination_ledger_raw",
]

LedgerState = Literal["primary", "coordination_only", "both", "absent"]


class LedgerProbeError(RuntimeError):
    """The coordination-side ledger could not be READ (as opposed to being absent).

    A ref that does not resolve at all (the coordination branch is already gone), and
    a resolvable ref whose ``decisions/`` directory or ``index.json`` is simply not
    in the tree, are genuine absence and are NOT this error: there is no ledger left
    to protect. A resolvable ref whose listing or ``git show`` then fails is: reporting
    it as an empty ledger would let a teardown destroy the only copy. Only the
    tolerant ``doctor decisions`` report (:func:`coordination_ledger_report`) catches
    it; the teardown and consolidation guards let it propagate so they refuse.
    """

    def __init__(self, ref: str, detail: str) -> None:
        self.ref = ref
        self.detail = detail
        super().__init__(f"could not read the decisions ledger on coordination ref {ref!r}: {detail}")


@dataclass(frozen=True)
class LedgerHomeFinding:
    """Where the decision ledger (``decisions/index.json`` + ``DM-*.md``) lives."""

    state: LedgerState
    entries_only_on_coordination: tuple[str, ...]
    dm_files_only_on_coordination: tuple[str, ...]


@dataclass(frozen=True)
class _CoordSide:
    """Resolved coordination-surface addressing for one Mission (private)."""

    mission_dir: Path
    branch: str
    mission_subdir: str


# ---------------------------------------------------------------------------
# Meta helpers
# ---------------------------------------------------------------------------


def _meta_str(meta: Mapping[str, object], key: str) -> str:
    value = meta.get(key)
    return value.strip() if isinstance(value, str) else ""


def _resolve_coord_side(
    repo_root: Path,
    meta: Mapping[str, object],
    declares_coordination: bool,
    primary_dir_name: str,
) -> _CoordSide | None:
    """Resolve the coordination surface, or ``None`` when there is none to compare.

    Mirrors ``_resolve_coord_worktree_for_preflight``'s defensive gate: an
    undeclared ``coordination_branch`` (legacy mission, non-coordination
    topology, or ``COORD_BRANCH_UNDECLARED_AND_ABSENT`` -- "no coordination
    home exists") or an absent ``mid8`` both mean there is no coordination
    surface to compare against, so the ledger degrades to PRIMARY-only
    (``absent`` / ``primary``), never ``coordination_only``.
    """
    if not declares_coordination:
        return None
    mid8 = _meta_str(meta, "mid8")
    branch = _meta_str(meta, "coordination_branch")
    if not mid8 or not branch:
        return None
    # Pure path composition (no filesystem touch, never materializes a
    # worktree) through the ONE coordination mission-dir composer.
    mission_dir = coord_feature_dir(repo_root, primary_dir_name, mid8)
    mission_subdir = coord_mission_dir_name(primary_dir_name, mid8=mid8)
    return _CoordSide(mission_dir=mission_dir, branch=branch, mission_subdir=mission_subdir)


# ---------------------------------------------------------------------------
# Ledger home (coordination side always reads the branch tip -- T092 step 3)
# ---------------------------------------------------------------------------


def _index_entry_ids_from_text(text: str) -> set[str]:
    if not text.strip():
        return set()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return set()
    if not isinstance(data, dict):
        return set()
    entries = data.get("entries")
    if not isinstance(entries, list):
        return set()
    ids: set[str] = set()
    for entry in entries:
        if isinstance(entry, dict) and "decision_id" in entry:
            ids.add(str(entry["decision_id"]))
    return ids


def _is_dm_file(name: str) -> bool:
    """True for a Decision Moment ledger file basename (``DM-<id>.md``)."""
    return name.startswith("DM-") and name.endswith(".md")


def _dm_file_names(names: Iterable[str]) -> set[str]:
    return {name for name in names if _is_dm_file(name)}


def _coordination_ref_resolves(repo_root: Path, ref: str) -> bool:
    """Whether *ref* names a commit: ``False`` is genuine absence, not a failed probe.

    ``git rev-parse --verify --quiet`` exits 1 when the ref does not resolve; any
    other non-zero exit (a broken repository, ...) means the probe itself failed
    and raises :class:`LedgerProbeError`.
    """

    def probe() -> tuple[int, str]:
        ret, _out, err = run_command(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            capture=True,
            check_return=False,
            cwd=repo_root,
        )
        return int(ret), err

    # #7848: a definite answer is read once per state of the ref (any ref, for a short name);
    # a failed probe is asked again.
    ret, err = cached_ref_read(repo_root, ref, "coordination-ref-resolves", probe, store_if=lambda answer: answer[0] in (0, 1))
    if ret == 0:
        return True
    if ret == 1:
        return False
    raise LedgerProbeError(ref, f"git rev-parse failed: {err.strip()}")


def _child_names_at_ref(repo_root: Path, ref: str, tree_relpath: str) -> list[str]:
    """Names of the files directly under *tree_relpath* at *ref*.

    A *ref* that does not resolve, or a resolvable *ref* whose *tree_relpath* is
    absent (``ls-tree`` exits 0 with empty output), is genuine absence, returned as
    ``[]``. A listing that fails on a resolvable ref raises :class:`LedgerProbeError`.
    """
    if not _coordination_ref_resolves(repo_root, ref):
        return []
    depth = len(GitPath.parse(tree_relpath).parts)
    try:
        paths = tree_paths(repo_root, ref, pathspecs=(tree_relpath,))
    except GitCommandError as exc:
        raise LedgerProbeError(ref, f"git ls-tree {tree_relpath} failed: {exc}") from exc
    return sorted(path.parts[-1] for path in paths if len(path.parts) == depth + 1)


def _text_at_ref(repo_root: Path, ref: str, relpath: str) -> str | None:
    """The text of *relpath* at *ref*, ``None`` when the ref or that path is absent.

    Distinguishes absence (``None``: the ref does not resolve, or the tree lacks the
    path) from a failed probe (:class:`LedgerProbeError`): the tree entry of a
    resolvable ref is looked up first, so only a path the tree genuinely lacks reads
    as absent, and a ``git show`` that then fails is an error rather than an empty file.
    """
    if not _coordination_ref_resolves(repo_root, ref):
        return None
    try:
        entry = tree_entry(repo_root, ref, relpath)
    except GitCommandError as exc:
        raise LedgerProbeError(ref, f"git ls-tree {relpath} failed: {exc}") from exc
    if entry is None:
        return None
    ret, out, err = run_command(["git", "show", f"{ref}:{relpath}"], capture=True, check_return=False, cwd=repo_root)
    if ret != 0:
        raise LedgerProbeError(ref, f"git show {relpath} failed: {err.strip()}")
    text: str = out
    return text


def _ledger_contents_worktree(mission_dir: Path) -> tuple[set[str], set[str]]:
    """The PRIMARY side: read ``decisions/`` directly off the repository-root checkout."""
    decisions_path = mission_dir / "decisions"
    index_file = decisions_path / "index.json"
    entries = _index_entry_ids_from_text(index_file.read_text(encoding="utf-8")) if index_file.exists() else set()
    dm_files = _dm_file_names(p.name for p in decisions_path.glob("DM-*.md")) if decisions_path.exists() else set()
    return entries, dm_files


def _ledger_contents_ref(repo_root: Path, ref: str, mission_subdir: str) -> tuple[set[str], set[str]]:
    """The COORDINATION side: always the branch tip (the worktree copy may be stale, and the
    branch is what teardown destroys -- contract rule 4 / T092 step 3).

    Raises :class:`LedgerProbeError` when a resolvable branch tip cannot be read; a
    missing branch, or a missing ``decisions/`` directory or ``index.json`` on a
    readable tip, is empty.
    """
    index_text = _text_at_ref(repo_root, ref, f"{KITTY_SPECS_DIR}/{mission_subdir}/decisions/index.json")
    entries = _index_entry_ids_from_text(index_text) if index_text is not None else set()

    tree_relpath = f"{KITTY_SPECS_DIR}/{mission_subdir}/decisions"
    return entries, _dm_file_names(_child_names_at_ref(repo_root, ref, tree_relpath))


def _classify_ledger(
    primary_entries: set[str],
    primary_dm: set[str],
    coord_entries: set[str],
    coord_dm: set[str],
) -> LedgerHomeFinding:
    primary_has = bool(primary_entries or primary_dm)
    coord_has = bool(coord_entries or coord_dm)
    state: LedgerState
    if not primary_has and not coord_has:
        state = "absent"
    elif coord_has and not primary_has:
        state = "coordination_only"
    elif primary_has and not coord_has:
        state = "primary"
    else:
        state = "both"

    return LedgerHomeFinding(
        state=state,
        entries_only_on_coordination=tuple(sorted(coord_entries - primary_entries)),
        dm_files_only_on_coordination=tuple(sorted(coord_dm - primary_dm)),
    )


def coordination_only_ledger(repo_root: Path, mission_slug: str) -> LedgerHomeFinding:
    """Detect a pre-fix Mission whose ledger was committed only on the coordination branch.

    FR-009c: the bookkeeping-projection teardown path excludes PRIMARY kinds,
    so such a ledger would otherwise be silently lost at teardown.

    Raises:
        LedgerProbeError: an existing coordination branch tip could not be read. Callers
            that gate a destroy (teardown, consolidation) must not catch it.
    """
    meta, declares_coordination = read_primary_meta(repo_root, mission_slug)
    primary_dir: Path = placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    primary_entries, primary_dm = _ledger_contents_worktree(primary_dir)

    coord_info = _resolve_coord_side(repo_root, meta, declares_coordination, primary_dir.name)
    coord_entries: set[str] = set()
    coord_dm: set[str] = set()
    if coord_info is not None:
        coord_entries, coord_dm = _ledger_contents_ref(repo_root, coord_info.branch, coord_info.mission_subdir)
    return _classify_ledger(primary_entries, primary_dm, coord_entries, coord_dm)


def _primary_only_ledger(repo_root: Path, mission_slug: str) -> LedgerHomeFinding:
    """The ledger verdict from the PRIMARY side alone (no coordination read)."""
    primary_dir: Path = placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    primary_entries, primary_dm = _ledger_contents_worktree(primary_dir)
    return _classify_ledger(primary_entries, primary_dm, set(), set())


def ledger_is_coordination_only(ledger: LedgerHomeFinding) -> bool:
    """Contract rule 4/6: ``coordination_only``, or ``both`` with coordination-only residue."""
    return ledger.state == "coordination_only" or (ledger.state == "both" and bool(ledger.entries_only_on_coordination or ledger.dm_files_only_on_coordination))


def _ledger_reconcile_steps(
    ledger: LedgerHomeFinding,
    mission_slug: str,
    primary_dir_name: str,
    coord_info: _CoordSide | None,
) -> tuple[str, ...]:
    if not ledger_is_coordination_only(ledger):
        return ()
    branch_note = f" (branch {coord_info.branch!r})" if coord_info is not None else ""
    return (
        f"decisions ledger exists only on the coordination branch{branch_note} for {mission_slug}: run "
        f"`spec-kitty doctor decisions --mission {mission_slug} --repair` to copy decisions/index.json "
        f"entries and DM-*.md files into the PRIMARY ledger (kitty-specs/{primary_dir_name}/decisions/); "
        'it creates no commit -- commit the copy yourself with `spec-kitty spec-commit -m "..." '
        f"kitty-specs/{primary_dir_name}/decisions/` or `spec-kitty accept`.",
    )


def read_coordination_ledger_raw(repo_root: Path, mission_slug: str) -> tuple[dict[str, object] | None, dict[str, str]]:
    """Read the coordination branch's ledger documents verbatim, for an additive repair copy.

    Returns ``(index_document, dm_file_contents)`` -- the parsed
    ``decisions/index.json`` (``None`` when absent/malformed/not a dict) and
    a mapping of ``DM-<id>.md`` basename to its raw text content, both read
    from the coordination branch TIP (never the worktree -- T092 step 3).
    ``(None, {})`` when there is no coordination surface to read (contract
    rule 4 / ``doctor decisions --repair``'s coordination-only-ledger copy).
    """
    meta, declares_coordination = read_primary_meta(repo_root, mission_slug)
    primary_dir: Path = placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    coord_info = _resolve_coord_side(repo_root, meta, declares_coordination, primary_dir.name)
    if coord_info is None:
        return None, {}

    index_relpath = f"{KITTY_SPECS_DIR}/{coord_info.mission_subdir}/decisions/index.json"
    ret, out, _err = run_command(["git", "show", f"{coord_info.branch}:{index_relpath}"], capture=True, check_return=False, cwd=repo_root)
    index_document: dict[str, object] | None = None
    if ret == 0:
        try:
            parsed = json.loads(out)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            index_document = parsed

    tree_relpath = f"{KITTY_SPECS_DIR}/{coord_info.mission_subdir}/decisions"
    dm_contents: dict[str, str] = {}
    for name in _child_names_at_ref(repo_root, coord_info.branch, tree_relpath):
        if not _is_dm_file(name):
            continue
        file_relpath = f"{tree_relpath}/{name}"
        ret3, out3, _err3 = run_command(["git", "show", f"{coord_info.branch}:{file_relpath}"], capture=True, check_return=False, cwd=repo_root)
        if ret3 == 0:
            dm_contents[name] = out3
    return index_document, dm_contents


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def coordination_ledger_report(repo_root: Path, mission_slug: str) -> tuple[LedgerHomeFinding, tuple[str, ...]]:
    """Where the decision ledger lives, with the human-readable reconcile steps (``doctor decisions``).

    Read-only. ``doctor decisions`` is a report, so it tolerates an unreadable
    coordination ledger: the PRIMARY-side verdict is returned with a step that
    says so. The destroy guards call :func:`coordination_only_ledger` directly
    and let :class:`LedgerProbeError` propagate.
    """
    meta, declares_coordination = read_primary_meta(repo_root, mission_slug)
    primary_dir: Path = placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.PRIMARY_METADATA)
    coord_info = _resolve_coord_side(repo_root, meta, declares_coordination, primary_dir.name)
    steps: list[str] = []
    try:
        ledger = coordination_only_ledger(repo_root, mission_slug)
    except LedgerProbeError as exc:
        ledger = _primary_only_ledger(repo_root, mission_slug)
        steps.append(f"the coordination ledger could not be read, so only the PRIMARY ledger is reported: {exc}")
    steps.extend(_ledger_reconcile_steps(ledger, mission_slug, primary_dir.name, coord_info))
    return ledger, tuple(steps)
