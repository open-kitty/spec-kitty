"""Prompt generation for ``spec-kitty next``.

Independent from ``workflow.py``.  Generates prompt text for each action type,
writes it to a temp file, and returns ``(prompt_text, prompt_file_path)``.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mission_runtime import OwnedCheckout
    from specify_cli.status.wp_metadata import WPMetadata
    from specify_cli.workspace.context import ResolvedWorkspace

from pydantic import ValidationError
from mission_runtime import ActionContextError, OwnedRefusalCode
from runtime.next._tmp_namespace import prompt_tmp_dir, write_prompt_file
from runtime.next.lifecycle_definition import CLAIM_VERB
from runtime.next.mission_definition import MissionDefinitionNotFoundError, render_step_prompt
from specify_cli.core.commit_recipe import implementation_commit_step
from specify_cli.core import governance_provider
from specify_cli.core.governance_provider import NotEstablished
from specify_cli.core.subtask_recipe import mark_status_recipe
from specify_cli.review.antipattern_checklist import render_wp_review_antipattern_checklist
from specify_cli.review.context_block import describe_gap, render_review_context
from specify_cli.review.context_inputs import review_context_inputs
from specify_cli.review.wp_range import RangeStatus
from specify_cli.status import FrontmatterError, read_authored_wp_frontmatter
from specify_cli.workspace.context import MISSION_BRANCH_CHECKOUT_KIND, resolve_workspace_for_wp


def build_prompt(
    action: str,
    feature_dir: Path,
    mission_slug: str,
    wp_id: str | None,
    agent: str,
    repo_root: Path,
    mission_type: str,
    *,
    owned: OwnedCheckout | None = None,
) -> tuple[str, Path]:
    """Build a prompt for the given action.

    Returns ``(prompt_text, prompt_file_path)``.

    A prompt for a work package (``wp_id`` given) includes workspace paths, isolation
    rules, WP content and completion instructions (plan D5); any other step's prompt is
    its recorded definition's step prompt with a mission context header prepended.

    ``owned`` (owned-checkout-lifecycle-authority WP12, FR-008/FR-009/FR-010):
    when set, the WP file, workspace, governance, mission-type context and the
    prompt's own temp file all come from the owned checkout the fact validated,
    never from the repository root checkout ``repo_root`` names; on the lane-less
    owned arm, a review whose base cannot be proven raises ``ActionContextError``
    carrying ``OWNED_REVIEW_BASE_UNAVAILABLE``.
    """
    governance_root = owned.owned_root if owned is not None else repo_root
    if wp_id is not None:
        prompt_text = _build_wp_prompt(
            action,
            mission_slug,
            wp_id,
            agent,
            repo_root,
            mission_type,
            owned=owned,
            feature_dir=feature_dir,
        )
    else:
        prompt_text = _build_template_prompt(
            action,
            feature_dir,
            mission_slug,
            agent,
            governance_root,
            mission_type,
            definition_root=repo_root,
            owned=owned,
        )

    prompt_file = _write_to_temp(
        action,
        wp_id,
        prompt_text,
        agent=agent,
        mission_slug=mission_slug,
        repo_root=governance_root,
    )
    return prompt_text, prompt_file


def _build_template_prompt(
    action: str,
    feature_dir: Path,
    mission_slug: str,
    agent: str,
    repo_root: Path,
    mission_type: str,
    *,
    definition_root: Path,
    owned: OwnedCheckout | None = None,
) -> str:
    """Build a step prompt from the Mission's recorded definition, and from nothing else (FR-003).

    The definition is read from its definition home (``runtime_bridge_io.recorded_definition``),
    the one the run start and the guards read, not from ``feature_dir``: for a coordination
    topology ``feature_dir`` is the status surface, which holds no recorded definition.
    """
    from runtime.next.runtime_bridge_io import recorded_definition  # lazy: runtime_bridge_io imports this module's callers

    definition = recorded_definition(definition_root, mission_slug, owned)
    step = definition.step(action) if definition is not None else None
    if definition is None or step is None:
        raise MissionDefinitionNotFoundError(
            f"Mission {mission_slug!r} ({mission_type}) has no recorded definition declaring step {action!r}; no prompt is resolved from anywhere else."
        )
    sections = [_mission_context_header(mission_slug, feature_dir, agent)]
    governance = _governance_context(repo_root, action=action, mission_type=mission_type)
    if governance is not None:
        sections.append(governance)
    sections.append(render_step_prompt(definition, step))
    return "\n\n".join(sections)


def _build_wp_prompt(
    action: str,
    mission_slug: str,
    wp_id: str,
    agent: str,
    repo_root: Path,
    mission_type: str,
    *,
    owned: OwnedCheckout | None = None,
    feature_dir: Path | None = None,
) -> str:
    """The prompt of step ``action`` for one work package (plan D5).

    The verb lines (the claim, the isolation box, the review context, the completion
    block) follow the step's ``agent action`` verb (:meth:`MissionWork.verb`), never its
    id. A Mission whose definition records a lifecycle gets the step's authored prompt
    and Core's generic lines: the WP, its standing, and one command per move the step
    declares from that standing (:func:`_declared_move_lines`); Core's own review text
    is not added, the definition's review prompt carries it. A Mission recorded without
    one keeps the incumbent prompt (the legacy reading, deleted with S4's migration).
    """
    from runtime.next.decision import mission_work_for  # lazy: decision imports this module's callers

    governance_root = owned.owned_root if owned is not None else repo_root
    wp_file, wp_meta, wp_content = read_wp_task(_task_board_dir(repo_root, mission_slug, owned) / "tasks", wp_id, mission_slug)
    work = mission_work_for(repo_root, mission_slug, feature_dir, owned=owned)
    verb = work.verb(action)

    workspace = resolve_workspace_for_wp(repo_root, mission_slug, wp_id, owned=owned)
    workspace_path = workspace.worktree_path
    subtask_ids = [str(item) for item in wp_meta.subtasks if isinstance(item, str)]

    lines: list[str] = []
    lines.extend(_workspace_header_lines(action, wp_id, agent, mission_slug, mission_type, workspace, owned))
    governance = _governance_context(governance_root, action=action, mission_type=mission_type)
    if governance is not None:
        lines.append(governance)
    lines.append("")
    if verb == _CLAIM_VERB and owned is None:
        lines.extend(_claim_lines(wp_id, agent, mission_slug))
    lines.extend(_isolation_rule_lines(wp_id, verb))

    # Working directory
    lines.append("WORKING DIRECTORY:")
    lines.append(f"  cd {workspace_path}")
    if owned is not None:
        lines.append("  # Work for this WP happens in the owned checkout")
    elif workspace.resolution_kind == MISSION_BRANCH_CHECKOUT_KIND:
        lines.append(f"  # Planning-artifact work for this WP is committed on {workspace.planning_branch_label}, in this checkout")
    elif not workspace.lane_id:
        lines.append("  # Planning-artifact work for this WP happens in the repository root")
    lines.append("")

    if verb != _CLAIM_VERB:
        # The review range and the owned refusal are facts Core computes for every review-verb
        # step, recorded or not (Q9, #7403); the anti-pattern checklist is the incumbent's review
        # text, which a recorded definition's review prompt carries instead (plan D5).
        lines.extend(_review_command_lines(repo_root, mission_slug, wp_id, wp_meta, workspace, owned))
    if work.recorded:
        lines.extend(_authored_step_lines(repo_root, mission_slug, action, owned))
    elif verb != _CLAIM_VERB:
        lines.append(render_wp_review_antipattern_checklist())
        lines.append("")

    # WP content
    lines.append("=" * 78)
    lines.append("  WORK PACKAGE PROMPT BEGINS")
    lines.append("=" * 78)
    lines.append("")
    lines.append(wp_content)
    lines.append("")
    lines.append("=" * 78)
    lines.append("  WORK PACKAGE PROMPT ENDS")
    lines.append("=" * 78)
    lines.append("")

    if work.recorded:
        step = work.step(action)
        standing = _wp_standing(feature_dir, wp_id)
        moves = step.moves_from(standing) if step is not None and standing is not None else ()
        entry = step.entry_states() if step is not None else ()
        lines.extend(_declared_move_lines(action, wp_id, agent, mission_slug, standing, moves, entry, verb, owned))
    else:
        lines.extend(_completion_lines(verb, wp_id, mission_slug, subtask_ids, owned, workspace))
    return "\n".join(lines)


#: The ``agent action`` verb of the step that claims work packages (plan D5).
_CLAIM_VERB = CLAIM_VERB


def _authored_step_lines(repo_root: Path, mission_slug: str, step_id: str, owned: OwnedCheckout | None) -> list[str]:
    """The step's authored prompt, as its recorded definition renders it (plan D5)."""
    from runtime.next.runtime_bridge_io import recorded_definition  # lazy: runtime_bridge_io imports this module's callers

    definition = recorded_definition(repo_root, mission_slug, owned)
    step = definition.step(step_id) if definition is not None else None
    if definition is None or step is None:
        raise MissionDefinitionNotFoundError(f"Mission {mission_slug!r} has no recorded definition declaring step {step_id!r}; no prompt is resolved elsewhere.")
    return [render_step_prompt(definition, step), ""]


def _wp_standing(feature_dir: Path | None, wp_id: str) -> str | None:
    """The work package's current state on the status surface, or ``None`` when it cannot be read."""
    if feature_dir is None:
        return None
    from specify_cli.status import CanonicalStatusNotFoundError, get_wp_lane

    try:
        return str(get_wp_lane(feature_dir, wp_id))
    except (CanonicalStatusNotFoundError, OSError, ValueError):
        return None


def _declared_move_lines(
    step_id: str,
    wp_id: str,
    agent: str,
    mission_slug: str,
    standing: str | None,
    moves: tuple[tuple[str, str], ...],
    entry_states: tuple[str, ...],
    verb: str,
    owned: OwnedCheckout | None,
) -> list[str]:
    """Core's generic completion lines: the WP, its standing, one command per declared move from it (plan D5).

    A move out of one of the step's entry states (a claim, a start of review) is made
    through the step's ``agent action`` verb, which records what Core's own routes record
    there (the claim base the review window starts from, #8525; the review claim, the
    origin-freshness gate and the review range, #5780); every other move is a
    ``move-task``. A move that Core's integrity checks require review feedback on (plan
    D2: a rework or reset out of review) carries ``--review-feedback-file``. An owned
    mission's commands carry ``--owned-checkout <P>`` and stay ``move-task`` lines, since
    ``agent action implement`` refuses an owned checkout.
    """
    from runtime.next.runtime_bridge_cores import RESUME_COMMAND  # lazy: runtime_bridge_cores imports decision, which builds prompts

    suffix = f" --owned-checkout {shlex.quote(str(owned.owned_root))}" if owned is not None else ""
    lines = ["WHEN DONE:", _RUN_AS_WRITTEN_LINE, f"  {wp_id} stands in {standing or 'an unreadable state'}; step {step_id!r} declares these moves from it:"]
    if not moves:
        lines.append(f"  none. Inspect the board: spec-kitty agent tasks status --mission {mission_slug}{suffix}")
        return lines
    for source, target in moves:
        if source in entry_states and owned is None:
            lines.append("  " + RESUME_COMMAND.format(action=verb, wp_id=wp_id, agent=agent, mission_slug=mission_slug))
        elif _needs_review_feedback(source, target):
            lines.append(f"  spec-kitty agent tasks move-task {wp_id} --to {target} --review-feedback-file <feedback-file> --mission {mission_slug}{suffix}")
        else:
            lines.append(f"  spec-kitty agent tasks move-task {wp_id} --to {target} --mission {mission_slug}{suffix}")
    return lines


#: The state a rework resets a Work Package to; ``move-task`` records review feedback on every move into it.
_RESET_STATE = "planned"
_IN_REVIEW_STATE = "in_review"
_IN_PROGRESS_STATE = "in_progress"


def _needs_review_feedback(source: str, target: str) -> bool:
    """Whether ``move-task`` needs ``--review-feedback-file`` to make this move as printed.

    Core's own integrity checks, which plan D2 keeps for every lifecycle Mission and which
    are keyed on incumbent state names while only those are recordable (spec C-005): a move
    on a ``REVIEW_REF_REQUIRED_EDGES`` edge cites its review feedback, and ``move-task``
    records the feedback of a review rejection (``* -> planned``, ``in_review ->
    in_progress``, its ``is_review_rejection_edge``) from that file. S4/S5 re-home both as
    facts of the lifecycle.
    """
    from specify_cli.status import requires_review_ref

    return requires_review_ref(source, target) or target == _RESET_STATE or (source == _IN_REVIEW_STATE and target == _IN_PROGRESS_STATE)


def _workspace_header_lines(
    action: str,
    wp_id: str,
    agent: str,
    mission_slug: str,
    mission_type: str,
    workspace: ResolvedWorkspace,
    owned: OwnedCheckout | None,
) -> list[str]:
    """The banner plus the agent / mission / workspace identification block."""
    lines = [
        "=" * 80,
        f"{action.upper()}: {wp_id}",
        "=" * 80,
        "",
        f"Agent: {agent}",
        f"Mission: {mission_slug}",
        f"Mission Type: {mission_type}",
        f"Workspace: {workspace.worktree_path}",
    ]
    if workspace.resolution_kind == MISSION_BRANCH_CHECKOUT_KIND:
        lines.append(f"Workspace branch: {workspace.planning_branch_label}")
    if workspace.lane_id:
        shared = ", ".join(workspace.lane_wp_ids or [wp_id])
        lines.append(f"Workspace contract: lane {workspace.lane_id} shared by {shared}")
    elif owned is not None:
        lines.append("Workspace contract: owned checkout")
    else:
        lines.append("Workspace contract: repository root planning workspace")
    lines.append("")
    return lines


def _claim_lines(wp_id: str, agent: str, mission_slug: str) -> list[str]:
    """The claim step that opens the implement prompt (#8525).

    ``next`` previews the work package and claims nothing (``runtime.next.discovery``), so the
    performer claims it before any work is committed: the claim records the claim base the
    ``for_review`` gate counts from and opens the review window consolidate bounds the branch by.
    A commit made before it lies in no window. Re-running it on a claimed work package resumes.
    An owned checkout claims through its own route (``agent action implement`` refuses it).
    """
    from runtime.next.runtime_bridge_cores import RESUME_COMMAND  # lazy: runtime_bridge_cores imports decision, which builds prompts

    return [
        "BEFORE YOU START: claim the work package, before you commit anything for it:",
        _RUN_AS_WRITTEN_LINE,
        "  " + RESUME_COMMAND.format(action=_CLAIM_VERB, wp_id=wp_id, agent=agent, mission_slug=mission_slug),
        "  A commit made before the claim lies outside this work package's review window; on a single_branch Mission that lands a "
        "Mission branch, for_review and consolidate refuse it.",
        "",
    ]


def _isolation_rule_lines(wp_id: str, verb: str) -> list[str]:
    """The WORK PACKAGE ISOLATION RULES box; ``verb`` is the step's ``agent action`` verb."""
    return [
        "=" * 78,
        "  CRITICAL: WORK PACKAGE ISOLATION RULES",
        "=" * 78,
        f"  YOU ARE {'IMPLEMENTING' if verb == _CLAIM_VERB else 'REVIEWING'}: {wp_id}",
        "",
        "  DO:",
        f"    - Only modify status of {wp_id}",
        "    - Ignore git commits and status changes from other agents",
        "",
        "  DO NOT:",
        f"    - Change status of any WP other than {wp_id}",
        "    - React to or investigate other WPs' status changes",
        "=" * 78,
        "",
    ]


def _review_base_unavailable(wp_id: str, why: str) -> ActionContextError:
    """The typed refusal for an owned review whose scoped range cannot be determined (US3-AS5)."""
    return ActionContextError(
        OwnedRefusalCode.OWNED_REVIEW_BASE_UNAVAILABLE.value,
        f"cannot build a scoped review diff for {wp_id} in the owned checkout: {why}",
    )


def _review_command_lines(
    repo_root: Path,
    mission_slug: str,
    wp_id: str,
    wp_meta: WPMetadata,
    workspace: ResolvedWorkspace,
    owned: OwnedCheckout | None,
) -> list[str]:
    """The review-context block of a review-verb step, recorded lifecycle or not.

    One range authority on every topology: :func:`resolve_wp_review_range` gives the work
    package's range from its window open to its ``for_review`` submission, scoped to its
    ``owned_files``, and :func:`render_review_context` prints it with the cited requirements. A
    range that cannot be determined is printed as a notice and the review proceeds (FR-013). The
    lane-less owned arm (an owned checkout with no lane id, i.e. owned ``single_branch``) alone
    refuses with ``OWNED_REVIEW_BASE_UNAVAILABLE`` when its scoped range is unavailable or the
    work package declares no ``owned_files`` (operator rulings Q7 and Q9, the arm origin/main
    refused on): it never prints an unscoped whole-checkout diff (FR-010). An owned lane arm
    renders the block, its unavailable notice or unscoped line included, and proceeds.
    """
    owned_files = list(wp_meta.owned_files or [])
    refuses = owned is not None and not workspace.lane_id
    if refuses and not owned_files:
        raise _review_base_unavailable(wp_id, "the work package declares no owned_files")
    review_range, cited = review_context_inputs(
        repo_root,
        mission_slug,
        wp_id,
        owned_files=owned_files,
        requirement_refs=list(wp_meta.requirement_refs or []),
        owned=owned,
    )
    if refuses and review_range.status is RangeStatus.UNAVAILABLE:
        raise _review_base_unavailable(wp_id, f"the review range is unavailable: {describe_gap(review_range.gap)}")
    branch = owned.write_branch if owned is not None else workspace.branch_name
    lines: list[str] = render_review_context(review_range, cited, branch=branch)
    lines.append("")
    return lines


_RUN_AS_WRITTEN_LINE = (
    "  Run these commands as written (fill in only the <placeholders>) with the `spec-kitty` CLI that produced this prompt; no --help lookup is needed."
)


def _self_commit_branch(workspace: ResolvedWorkspace | None, owned: OwnedCheckout | None) -> str | None:
    """The write branch when ``move-task --to for_review`` will not commit this WP's work itself, else ``None``.

    Mirrors the no-auto-commit arm of ``_mt_commit_lane_deliverables``
    (``tasks_move_task.py``): a WP whose workspace is a shared checkout (the
    repository root checkout, or a default Mission's Mission-branch checkout,
    #7860: :attr:`ResolvedWorkspace.is_shared_checkout`) and that has a write
    branch. There the for_review gate refuses a WP with no implementation
    commit since claim. A lane worktree and an owned checkout are
    auto-committed; a WP with no write branch has no such gate.
    """
    if owned is not None or workspace is None or not workspace.is_shared_checkout:
        return None
    branch: str | None = workspace.branch_name
    return branch


def _completion_lines(
    verb: str,
    wp_id: str,
    mission_slug: str,
    subtask_ids: list[str],
    owned: OwnedCheckout | None = None,
    workspace: ResolvedWorkspace | None = None,
) -> list[str]:
    """The incumbent WHEN DONE completion-command block of a Mission recorded without a lifecycle.

    ``verb`` is the step's ``agent action`` verb. An owned mission's completion commands carry ``--owned-checkout <P>``: that
    is the supported owned lifecycle path, and a bare command would resolve the
    repository root checkout instead.

    An agent driven by ``spec-kitty next`` reads this block, not the claim
    output, so it carries the whole hand-off runbook (#7510): the commit step
    where ``move-task`` will not commit for the agent, and one line saying the
    commands need no ``--help`` lookup.
    """
    # Project the validated fact only where it becomes command text; no bare
    # owned root crosses into the shared renderer (owned-authority gate G5).
    suffix = f" --owned-checkout {shlex.quote(str(owned.owned_root))}" if owned is not None else ""
    lines = ["WHEN DONE:", _RUN_AS_WRITTEN_LINE]
    if verb == _CLAIM_VERB:
        commit_branch = _self_commit_branch(workspace, owned)
        if commit_branch is not None:
            # Same step, same wording, as the claim output's "After implementation, run".
            lines.append("  " + implementation_commit_step(wp_id, commit_branch))
        if subtask_ids:
            # Subtask ids are mission-scoped, so the recipe must name the work
            # package or `mark-status` refuses it when WPs reuse `T001..` (#7108).
            lines.append("  " + mark_status_recipe(subtask_ids, wp_id=wp_id, mission_slug=mission_slug) + suffix)
        else:
            lines.append("  No subtask completion command is needed; this work package declares no subtasks.")
        lines.append(f'  spec-kitty agent tasks move-task {wp_id} --to for_review --mission {mission_slug}{suffix} --note "Ready for review"')
    else:
        lines.append(f'  APPROVE: spec-kitty agent tasks move-task {wp_id} --to approved --mission {mission_slug}{suffix} --note "Review passed"')
        lines.append("           approved means review-passed; merge will later record done")
        lines.append(f"  REJECT:  spec-kitty agent tasks move-task {wp_id} --to planned --review-feedback-file <feedback-file> --mission {mission_slug}{suffix}")
    return lines


def _task_board_dir(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None) -> Path:
    """Where the WP task files live: the fact's mission directory when owned.

    The WP task board is a PRIMARY-partition artifact, which for an owned
    mission is the owned checkout itself, so the owned arm reads the fact
    directly and consults no resolver.
    """
    if owned is not None:
        return owned.mission_dir
    from mission_runtime import MissionArtifactKind, mission_context_for

    return mission_context_for(repo_root, mission_slug).artifact(MissionArtifactKind.WORK_PACKAGE_TASK).read_dir


def _mission_context_header(mission_slug: str, feature_dir: Path, agent: str) -> str:
    """Build a mission context header for template prompts."""
    lines = [
        "=" * 80,
        f"Mission: {mission_slug}",
        f"Agent: {agent}",
        f"Mission directory: {feature_dir}",
        "=" * 80,
    ]
    return "\n".join(lines)


#: What the analyze step's prompt says when no provider is established (Operator
#: ruling, round 6): Core checked no governance alignment. It claims nothing about
#: governance an agent may consult elsewhere (Charter directly, native guidance).
ANALYZE_NOT_ESTABLISHED_LINE = "No provider established: no governance alignment checked."
_ANALYZE_STEP = "analyze"


def _governance_context(repo_root: Path, action: str | None = None, mission_type: str | None = None) -> str | None:
    """The governance section of a prompt: the established provider's answer, or none.

    The step-scoped answer: asked for the Mission's type and the step's action,
    before the step is handed on. A refusal, or unavailability the project does
    not state ``report`` for, raises :class:`GovernanceRefusal`, so the step is not
    handed on and the caller reports it with its code. Within ``next`` this is the
    answer the advance was gated on (one consultation per operation). Nothing
    local is consulted in its place; with no provider established the prompt
    carries no governance section, except the analyze step's one line.
    """
    from specify_cli.core.agent_config import load_agent_config  # noqa: PLC0415

    # The project's own configuration must be readable before work is handed on,
    # whoever provides governance: a corrupt config.yaml blocks the step loudly.
    load_agent_config(repo_root)
    operation = f"the {action or 'next'} step's prompt"
    # Through the provider module, the one seam a provider answer comes from.
    guidance = governance_provider.preflight(repo_root, mission_type=mission_type, action=action, operation=operation, outcome="The step was not handed on.")
    if isinstance(guidance, NotEstablished) and action == _ANALYZE_STEP:
        return ANALYZE_NOT_ESTABLISHED_LINE
    section: str | None = governance_provider.render(guidance)
    return section


def read_wp_task(tasks_dir: Path, wp_id: str, mission_slug: str) -> tuple[Path, WPMetadata, str]:
    """Load the exact WP file, authored metadata, and body from its task surface."""
    expected_file = tasks_dir / f"{wp_id}.md"
    recovery = (
        f"Restore or regenerate the primary task for {wp_id} at {expected_file} "
        f"(or a titled {wp_id} file under {tasks_dir}), then rerun `spec-kitty next --mission {mission_slug}`. "
        f"If {wp_id} was removed on purpose, move it to canceled instead: "
        f"`spec-kitty agent tasks move-task {wp_id} --to canceled --mission {mission_slug}`."
    )
    if not tasks_dir.is_dir():
        raise FileNotFoundError(f"Canonical WORK_PACKAGE_TASK directory for {wp_id} is missing at {tasks_dir}; expected {expected_file}. {recovery}")

    wp_file = next(
        (path for path in sorted(tasks_dir.glob("WP*.md")) if path.stem == wp_id or path.stem.startswith(f"{wp_id}-")),
        None,
    )
    if wp_file is None:
        raise FileNotFoundError(f"Canonical WORK_PACKAGE_TASK file for {wp_id} is missing at {expected_file}. {recovery}")

    try:
        wp_meta, _ = read_authored_wp_frontmatter(wp_file)
        if wp_meta.work_package_id != wp_id:
            raise ValueError(
                f"Canonical WORK_PACKAGE_TASK file {wp_file} declares work_package_id "
                f"{wp_meta.work_package_id}; expected {wp_id}, found {wp_meta.work_package_id}. {recovery}"
            )
        wp_content = wp_file.read_text(encoding="utf-8")
    except (FrontmatterError, OSError, UnicodeError, ValidationError) as exc:
        raise ValueError(f"Could not read canonical WORK_PACKAGE_TASK file {wp_file}: {exc}. {recovery}") from exc
    return wp_file, wp_meta, wp_content


def _write_to_temp(
    action: str,
    wp_id: str | None,
    content: str,
    *,
    agent: str = "unknown",
    mission_slug: str = "unknown",
    repo_root: Path,
) -> Path:
    """Write prompt content to a temp file.

    Filenames include agent and feature to avoid collisions when multiple
    agents or features run concurrently. The file is rooted under the
    shared, per-repo, sweepable namespace (WP02 / FR-003) rather than the
    flat ``tempfile.gettempdir()`` root, so WP01's session reaper can find
    and remove it.
    """
    wp_suffix = f"-{wp_id}" if wp_id else ""
    filename = f"spec-kitty-next-{agent}-{mission_slug}-{action}{wp_suffix}.md"
    prompt_path = prompt_tmp_dir(repo_root) / filename
    write_prompt_file(prompt_path, content)
    return prompt_path
