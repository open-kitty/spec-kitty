"""``agent tasks discontinue``: an operator stops a work package's work, or takes it up again.

The act is recorded in the Mission's ledger and moves nothing
(:func:`specify_cli.coordination.operator_act.record_discontinuation`).
"""

from __future__ import annotations

import typer

from mission_runtime import ActionContextError, MissionArtifactKind, placement_seam
from specify_cli.coordination.operator_act import record_discontinuation
from specify_cli.core.errors import StructuredError
from specify_cli.status import build_system_actor

__all__ = ["discontinue_work_package"]


def discontinue_work_package(wp_id: str, *, reason: str, mission: str | None, actor: str, resume: bool, json_output: bool) -> None:
    """Record the act and report it; a refusal records nothing and exits 1."""
    from specify_cli.cli.commands._work_package_door import require_work_package_lifecycle
    from specify_cli.cli.commands.agent import tasks as _tasks

    try:
        repo_root = _tasks.locate_project_root()
        if repo_root is None:
            _tasks._output_error(json_output, "Could not locate project root")
            raise typer.Exit(1)
        mission_slug = _tasks._find_mission_slug(explicit_mission=mission, json_output=json_output, repo_root=repo_root)
        mission_dir = placement_seam(repo_root, mission_slug).read_dir(MissionArtifactKind.WORK_PACKAGE_TASK)
        require_work_package_lifecycle(mission_dir, "agent tasks discontinue")
        decision = record_discontinuation(
            repo_root=repo_root,
            feature_dir=mission_dir,
            mission_slug=mission_slug,
            wp_id=wp_id,
            reason=reason,
            actor=build_system_actor(actor),
            resume=resume,
        )
    except (StructuredError, ActionContextError) as refusal:
        code = refusal.error_code if isinstance(refusal, StructuredError) else refusal.code
        _tasks._output_error(json_output, str(refusal) if str(refusal).startswith("[") else f"[{code}] {refusal}")
        raise typer.Exit(1) from None
    done = f"{wp_id}'s work goes on" if resume else f"{wp_id} is discontinued: nobody is handed its work, and consolidate refuses work of it still live on a branch"
    _tasks._output_result(
        json_output,
        {"result": "success", "task_id": wp_id, "discontinued": not resume, "reason": reason.strip(), "authority": decision.to_output()},
        f"[green]✓[/green] {done} ({decision.line()})",
    )
