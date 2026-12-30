"""CLI guard facts and the WP-advance guard of the runtime bridge (#2560).

Mission ``runtime-bridge-query-seam-01M490EQ`` moved this cluster out of
``runtime_bridge.py`` verbatim, so the io and composition seams can read it
without reaching back into the bridge:

* the planning-surface guard facts ``runtime_bridge_io.gather_artifact_presence``
  reads (``_check_requirement_mapping_ready``,
  ``_check_bare_prose_requirements_ready``, ``_occurrence_gate_failures``,
  ``_has_raw_dependencies_field``) with their helpers
  (``_load_wps_manifest_findings``, ``_log_requirement_extraction_warnings``,
  ``_log_requirement_extraction_warnings_safely``); the ``spec.md`` /
  ``tasks.md`` file names are read from ``runtime_bridge_cores``;
* the step-completion guard ``_should_advance_wp_step`` (with ``_wp_blocks_step``):
  a step's declared ``completes_when`` (plan D4), which the bridge's CLI guards, its
  dependency gate and the composition seam's composed-action guard consult.

``_check_cli_guards`` stays in the bridge: it composes these facts with io's
artifact-presence fact port for the advance path.

Import rule (pinned by ``tests/runtime/test_runtime_bridge_query_seam_layout.py``):
this module imports ``runtime_bridge_cores`` and ``runtime_bridge_decision_mapping``
and never the bridge, io, composition or the engine adapter, so io and
composition import it at their top level.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from mission_runtime import OwnedCheckout
from runtime.next import runtime_bridge_cores as _cores
from runtime.next import runtime_bridge_decision_mapping as _mapping
from runtime.next.decision import mission_work_at, mission_work_for
from specify_cli.status import Lane, is_discontinued

if TYPE_CHECKING:
    from runtime.next.board_status import BoardStatus
    from runtime.next.lifecycle_definition import MissionWork, StepWork
    from specify_cli.requirement_mapping import RequirementKinds

logger = logging.getLogger(__name__)


def _should_advance_wp_step(
    step_id: str,
    feature_dir: Path,
    *,
    repo_root: Path | None = None,
    mission_slug: str | None = None,
    owned: OwnedCheckout | None = None,
    iterates_work_packages: bool = False,
    work: MissionWork | None = None,
    board: BoardStatus | None = None,
) -> bool:
    """Whether every work package stands in a state ``step_id``'s ``completes_when`` names (plan D4).

    The step comes from ``work`` (the Mission's :class:`MissionWork`; read from its
    recorded definition when not given). A step that declares no ``completes_when``
    gets no rule from Core (D4): it advances. A step's guarded transition is judged
    separately, by the engine when the transition is chosen (WP05).

    ``iterates_work_packages``: the Mission's recorded definition declares the
    work-package steps. A step that moves work packages with none to iterate is never
    advanced (#8454 A4): its issue handed out no action, so a success would record a
    step completed that no performer was given. A step that moves none passes.

    Reads each WP through WP01's :func:`committed_authority.wp_ending` — a single
    status reduction per WP that yields lane AND operator-provenance in one
    read (C-004), fronted by the same explicit fail-loud event-log gate
    ``get_wp_lane`` used (C-003/D6): a genuinely-absent committed status log
    still raises ``CanonicalStatusNotFoundError`` here, never a silent
    ``False``.

    ``board`` is the advancing decision's one status read (#7539): the lanes come from it, so a
    coordination Mission whose worktree lacks the log is judged by the committed branch
    (#7507). A board without a log keeps the fail-loud path read.

    FR-009 (#3884): when the caller opts in by supplying ``repo_root`` (no
    separate flag, mirroring the #3704 precedent), the ``tasks/`` directory
    this function reads is anchored via ``mission_runtime.placement_seam``'s
    PRIMARY-partition resolution for ``MissionArtifactKind.WORK_PACKAGE_TASK``
    instead of the raw ``feature_dir`` -- a coord-topology mission's
    coordination-worktree ``feature_dir`` never receives ``tasks/WP*.md``
    (a PRIMARY-partition artifact). Any coord-less topology sees no behavior
    change: the anchor resolves to the same directory for both. May raise
    ``MissionSelectorAmbiguous`` for a genuinely ambiguous ``mission_slug``
    handle -- caught at this function's one real call site
    (``_dn_dependency_gate``, FR-010).
    """
    anchor_dir = feature_dir
    if repo_root is not None:
        from mission_runtime import MissionArtifactKind, placement_seam

        # Fail closed on a missing handle rather than silently falling back to
        # ``feature_dir.name`` (#3981): a caller that anchors (``repo_root=``)
        # must name the mission explicitly (C-009).
        if mission_slug is None:
            raise ValueError("_should_advance_wp_step: mission_slug is required when repo_root is supplied (anchoring); feature_dir.name is not a mission handle.")
        anchor_dir = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
    if work is None and repo_root is not None and mission_slug is not None:
        work = mission_work_for(repo_root, mission_slug, anchor_dir, owned=owned)
    elif work is None:
        work = mission_work_at(anchor_dir)
    step = work.step(step_id)
    if step is None or step.completes_when is None:
        return True  # D4: Core adds no completion rule of its own
    moves = step.moves_work_packages

    tasks_dir = anchor_dir / "tasks"
    # A file-based WP count cannot distinguish an empty pre-finalize board
    # from finalized lane state whose canonical task file disappeared. Keep
    # the run in its WP step so the board selector can emit the canonical
    # task-read error instead of advancing through composition.
    anchored = moves and repo_root is not None and mission_slug is not None
    if anchored and _mapping._wp_task_surface_error(anchor_dir, feature_dir, str(mission_slug), board=board) is not None:
        return False

    wp_files = sorted(tasks_dir.glob(_mapping.TASKS_GLOB)) if tasks_dir.is_dir() else []
    if not wp_files:
        return not (moves and iterates_work_packages)  # no WPs to iterate over

    from runtime.next import committed_authority

    for wp_file in wp_files:
        wp_match = re.match(r"(WP\d+)", wp_file.stem)
        wp_id = wp_match.group(1) if wp_match else wp_file.stem
        if board is None:
            ending = committed_authority.wp_ending(feature_dir, wp_id)
            lane, stopped = ending.lane, ending.discontinued
        else:
            lane, stopped = board.lanes.get(wp_id, Lane.UNINITIALIZED), is_discontinued(board.wp_states.get(wp_id))
        # Work an operator discontinued keeps its lane for good, so no step waits for it.
        if not stopped and _wp_blocks_step(step, lane):
            return False

    return True


def _wp_blocks_step(step: StepWork, state: object) -> bool:
    """Whether a WP standing in ``state`` keeps ``step`` from being left (plan D4).

    It does unless the state is one the step's ``completes_when`` names
    (:meth:`StepWork.holds`). An unknown lane, ``uninitialized`` and ``genesis`` are
    never named, so a WP never lifecycled past creation is pending work (FR-004, #3884).
    ``state`` is a lane or a WP state object carrying one (``.lane``). A step that
    declares no ``completes_when`` is blocked by nothing.
    """
    lane = getattr(state, "lane", state)
    return not step.holds(str(lane))


def _occurrence_gate_failures(feature_dir: Path) -> list[str]:
    """Bulk-edit occurrence-map gate errors (empty when not bulk_edit or map is valid).

    Reuses the existing ``ensure_occurrence_classification_ready`` enforcement
    (C-001: no new validation logic). Self-conditions on stored ``change_mode``
    (C-003), so it is safe to call unconditionally at the tasks_finalize
    boundary — non-bulk-edit missions and valid-admissible bulk-edit missions
    both return an empty list.
    """
    from specify_cli.bulk_edit.gate import ensure_occurrence_classification_ready

    return list(ensure_occurrence_classification_ready(feature_dir).errors)


def _log_requirement_extraction_warnings(feature_dir: Path, warnings: list[str]) -> None:
    """#3394 F1 advisory, folded into this path's diagnostics too.

    :func:`specify_cli.requirement_mapping.find_undeclared_requirement_citations`
    was originally wired into ``finalize-tasks``/``map-requirements`` only;
    this path (``spec-kitty next``'s requirement-mapping preflight) got
    nothing, so an operator whose spec.md cites requirement-shaped tokens in
    an undeclared shape had no "why" surfaced here. Logged (never appended to
    the returned failures list), so it stays purely advisory: a log line,
    never a guard failure.
    """
    for warning in warnings:
        logger.warning("[%s] %s", feature_dir.name, warning)


def _log_requirement_extraction_warnings_safely(feature_dir: Path, spec_content: str, kinds: RequirementKinds) -> None:
    """Compute and log the #3394 F1 advisory without ever gating on it.

    #3394 focused-review F3 (severity 2): the advisory call used to sit
    directly inside ``_check_requirement_mapping_ready``'s broad
    ``except Exception``, which exists to fail-closed on genuine extraction
    crashes (``parse_requirement_ids_from_spec_md``, the WPs manifest load,
    the tasks.md ref parse). That means an exception raised by the advisory
    *computation* itself -- not its content, which is never appended to the
    returned failures -- would propagate to that handler and turn into a
    "Requirement mapping preflight failed" gate failure, contradicting the
    "advisory can never gate" property. ``find_undeclared_requirement_
    citations`` is pure regex/string-splitting with no I/O and currently has
    no failure mode, so this was near-zero practical risk -- but true by
    luck of the function, not by construction. This wrapper makes it true by
    construction: any exception here is swallowed and logged at DEBUG, never
    re-raised, so it cannot reach the enclosing fail-closed handler. Scoped
    to this one call; the surrounding broad ``except Exception`` is
    untouched and still fail-closed for the other three extraction calls.
    """
    try:
        from specify_cli.requirement_mapping import find_undeclared_requirement_citations

        _log_requirement_extraction_warnings(feature_dir, find_undeclared_requirement_citations(spec_content, kinds=kinds))
    except Exception:
        logger.debug(
            "[%s] Requirement-citation advisory computation failed; skipping (non-blocking)",
            feature_dir.name,
            exc_info=True,
        )


def _load_wps_manifest_findings(feature_dir: Path) -> tuple[object | None, list[str] | None]:
    """Load ``wps.yaml`` via :func:`load_wps_manifest`, translating a corrupt
    manifest into a findings-list entry instead of a raw traceback.

    Mission cli-error-surface-seam WP07/#4746 (T026): pre-fix, a corrupt
    ``wps.yaml`` (or any of the three OTHER operations sharing
    :func:`_check_requirement_mapping_ready`'s ``try`` block) collapsed into
    the SAME indistinguishable generic string via that function's broad
    ``except Exception``. Catching :class:`WpsManifestReadError` narrowly
    here — before it can reach that broad catch — gives the corrupt-manifest
    case its own typed, actionable message while leaving the broad catch's
    fail-closed behavior for the other three operations completely
    unchanged (see the companion assertion in
    ``tests/specify_cli/test_audit_tail_readers.py``).

    This is a gather-only internal preflight, not a CLI command boundary
    (see :func:`_check_requirement_mapping_ready`'s docstring) — so a
    corrupt manifest is reported as a finding string, never re-raised.

    Returns:
        ``(manifest, None)`` on success — ``manifest`` is ``None`` when
        ``wps.yaml`` is legitimately absent (D5, the legacy-mission case
        :func:`load_wps_manifest` itself resolves to ``None``). ``(None,
        [finding])`` when ``wps.yaml`` exists but is corrupt.
    """
    from specify_cli.core.wps_manifest import WpsManifestReadError, load_wps_manifest

    try:
        return load_wps_manifest(feature_dir), None
    except WpsManifestReadError as exc:
        return None, [f"Requirement mapping preflight failed: wps.yaml is corrupt: {exc}"]


def _check_requirement_mapping_ready(feature_dir: Path) -> list[str]:
    """Validate requirement coverage before issuing the finalize-tasks prompt.

    This intentionally mirrors ``agent mission finalize-tasks`` requirement
    source precedence: WP frontmatter is primary, and ``tasks.md`` is only a
    legacy fallback when no ``wps.yaml`` manifest is present.

    Gather-only shell (#2531 WP06, T023): reads spec.md/tasks.md/the WPs
    manifest and builds a :class:`runtime_bridge_cores.RequirementMappingFacts`
    bundle; the missing/unknown/unmapped decision itself (former CC~22 tail)
    now lives in the pure :func:`runtime_bridge_cores._evaluate_requirement_
    mapping` — the ``# noqa: C901`` this function used to carry is REMOVED,
    not relocated (FR-004/NFR-002).

    Also logs any :func:`specify_cli.requirement_mapping.
    find_undeclared_requirement_citations` advisory as a non-blocking
    diagnostic -- see :func:`_log_requirement_extraction_warnings_safely` for
    the full rationale, including why its computation is isolated from this
    function's own fail-closed ``except Exception`` below.

    WP07/#4746 (T026): the ``load_wps_manifest`` call below is routed
    through :func:`_load_wps_manifest_findings`, which catches the typed
    ``WpsManifestReadError`` (mission cli-error-surface-seam WP01/WP07)
    narrowly and returns its own findings entry -- so a corrupt manifest no
    longer masquerades behind the SAME generic
    "Requirement mapping preflight failed: {exc}" string this function's
    broad ``except Exception`` below still produces, unchanged, for the
    other three operations sharing this ``try`` block
    (``spec_md.read_text``, ``parse_requirement_ids_from_spec_md``,
    ``read_all_wp_raw_requirement_refs``, and the ``tasks_md.read_text`` prose
    fallback).
    """
    spec_md = feature_dir / _cores.SPEC_ARTIFACT
    if not spec_md.exists():
        return []

    tasks_dir = feature_dir / "tasks"
    if not tasks_dir.is_dir():
        return []

    try:
        from specify_cli.requirement_mapping import (
            RequirementKinds,
            grammar,
            parse_requirement_ids_from_spec_md,
            read_all_wp_raw_requirement_refs,
        )

        spec_content = spec_md.read_text(encoding="utf-8")
        kinds = RequirementKinds.for_mission(feature_dir)
        spec_ids = parse_requirement_ids_from_spec_md(spec_content, kinds=kinds)
        all_spec_requirement_ids = set(spec_ids["all"])
        gated_requirement_ids = set(spec_ids["gated"])
        if kinds.notice is not None:
            # Never silent: the readiness check passes a Mission with no kinds, and says why.
            logger.info("[%s] %s", feature_dir.name, kinds.notice)

        _log_requirement_extraction_warnings_safely(feature_dir, spec_content, kinds)

        wps_manifest, manifest_findings = _load_wps_manifest_findings(feature_dir)
        if manifest_findings is not None:
            return manifest_findings
        # WP04 (C-002): the WP01 unified RAW reader, not the normalising
        # one -- classification (FR-019) needs the raw authored tokens, the
        # same source ``mission_finalize.py``'s finalize classifies, so a
        # malformed or foreign-qualified ref does not silently vanish
        # before the injected grammar's verdict table ever sees it.
        wp_requirement_refs = read_all_wp_raw_requirement_refs(tasks_dir)

        if wps_manifest is None:
            tasks_md = feature_dir / _cores.TASKS_ARTIFACT
            if tasks_md.exists():
                tasks_md_refs = _cores._parse_requirement_refs_from_tasks_md(tasks_md.read_text(encoding="utf-8"), grammar=grammar, prefixes=kinds.prefixes)
                for wp_id, refs in tasks_md_refs.items():
                    if refs and not wp_requirement_refs.get(wp_id):
                        wp_requirement_refs[wp_id] = refs
    except Exception as exc:
        return [f"Requirement mapping preflight failed: {exc}"]

    wp_ids = tuple(sorted(wp_file.stem.split("-", 1)[0] for wp_file in tasks_dir.glob(_mapping.TASKS_GLOB)))
    facts = _cores.RequirementMappingFacts(
        spec_requirement_ids=frozenset(all_spec_requirement_ids),
        gated_requirement_ids=frozenset(gated_requirement_ids),
        wp_ids=wp_ids,
        wp_requirement_refs={wp_id: tuple(refs) for wp_id, refs in wp_requirement_refs.items()},
        feature_dir_name=feature_dir.name,
        grammar=grammar,
        prefixes=kinds.prefixes,
        requires_wp_citation=kinds.requires_wp_citation,
    )
    return _cores._evaluate_requirement_mapping(facts)


def _check_bare_prose_requirements_ready(feature_dir: Path) -> list[str]:
    """WP05 (#3396) T023 — gather-only residual for the bare-prose
    requirement signal (fact-port/pure-core split, mirroring
    ``_check_requirement_mapping_ready``).

    Deliberately independent of ``tasks_dir``/WP-file state (FR-002): reads
    ONLY spec.md, so the signal is available and populated in
    ``status_facts`` regardless of whether any WP file exists yet -- the
    guards (``runtime_bridge_cores.py``) read it BEFORE their own
    ``tasks_dir`` readiness checks, closing the exact dead-path shape the
    reverted ``3823f2b00`` left open.

    Fail-loud, textually separate from the advisory (Story 5 / FR-007 /
    FR-008): this does NOT route through
    ``_log_requirement_extraction_warnings_safely`` -- that wrapper's "never
    crash into a gate" contract is the opposite of this detector's "never
    silently report clean" contract. Any exception here becomes an explicit,
    non-empty, blocking failure via ``BareProseRequirementFacts.
    classification_error`` (NFR-002: silent-success prohibition) --
    mirroring ``_check_requirement_mapping_ready``'s own
    ``except Exception as exc: return [...]`` shape one function up, never
    a bare traceback and never downgraded to a log line.
    """
    spec_md = feature_dir / _cores.SPEC_ARTIFACT
    if not spec_md.exists():
        return []

    try:
        from specify_cli.requirement_mapping import RequirementKinds, find_bare_prose_requirement_ids

        spec_content = spec_md.read_text(encoding="utf-8")
        candidates = find_bare_prose_requirement_ids(spec_content, kinds=RequirementKinds.for_mission(feature_dir))
        facts = _cores.BareProseRequirementFacts(
            flagged={candidate.section_heading: tuple(candidate.ids) for candidate in candidates},
            classification_error=None,
        )
    except Exception as exc:
        facts = _cores.BareProseRequirementFacts(
            flagged={},
            classification_error=(
                f"Bare-prose requirement detection failed to classify {feature_dir.name}'s spec.md: "
                f"{exc!r} -- treating as blocking (never silently clean, NFR-002)."
            ),
        )
    return _cores._evaluate_bare_prose_requirements(facts)


def waits_on_reopened_work(work: MissionWork, step_ids: Iterable[str], task_board_dir: Path, board: BoardStatus) -> bool:
    """Whether a work package was reopened after the run passed the steps that move it.

    True when one of ``step_ids`` moves no work package itself but declares ``completes_when``,
    and that condition does not hold on ``board``. The advance and the query both decide by it.
    """
    waiting = (step for step in map(work.step, step_ids) if step is not None and not step.moves_work_packages and step.completes_when is not None)
    return any(not _should_advance_wp_step(step.id, task_board_dir, work=work, board=board) for step in waiting)


def _has_raw_dependencies_field(wp_file: Path) -> bool:
    """Check if WP file has an explicit 'dependencies' field in raw frontmatter.

    Reads raw text to avoid auto-injection by read_frontmatter(). Bytes that are not UTF-8
    do not hide the field; the readers that need the file's text name such a file.
    """
    try:
        text = wp_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if not text.startswith("---"):
        return False
    end = text.find("---", 3)
    if end == -1:
        return False
    for line in text[3:end].splitlines():
        stripped = line.strip()
        if stripped.startswith("dependencies:"):
            return True
    return False
