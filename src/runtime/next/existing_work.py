"""Work a Mission already holds for a step that is about to be performed (#8538).

A Mission's position is the step its run stands at, and only a reported completion moves
it. The files in the Mission never do. They can still show that a step's work was done
without a completion being reported, for example when the Mission was planned without
``next``. The performer is then asked to check that work and confirm the step, instead of
doing it again (Architect, 29 December 2026: "distinguish confirming that a planning step's
requirements have been fulfilled from performing the planning work again").

Nothing here decides anything: the step is issued either way, its guards run when it is
confirmed, and the performer judges whether the work is good enough.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from runtime.next.mission_definition import DefinitionStep, ExpectedArtifact, MissionDefinition


@dataclass(frozen=True)
class ExistingWork:
    """The filled-in files that bear on a step nobody reported complete."""

    #: Path patterns, as the definition declares them.
    files: tuple[str, ...]
    #: True when the files are the step's own declared outputs; False when the step declares
    #: none and the files are outputs of later steps.
    own_outputs: bool


def existing_work(definition: MissionDefinition, step_id: str, read_dir: Callable[[str], Path]) -> ExistingWork | None:
    """The work the Mission already holds for ``step_id``; ``None`` when it shows none.

    A step that moves work packages has its own record of the work, so it is never asked
    about. A step with blocking outputs needs every one of them filled in. A step that
    declares none cannot be checked, but filled-in outputs of the steps after it show that
    the Mission went past it. ``read_dir`` gives the directory a declared path is read from.
    """
    step = definition.step(step_id)
    if step is None or step.work_package_moves:
        return None
    own = _blocking(step)
    if own:
        filled = _filled_in(definition, own, read_dir)
        return ExistingWork(filled, own_outputs=True) if len(filled) == len(own) else None
    ids = [candidate.id for candidate in definition.steps]
    if step_id not in ids:
        return None
    later = tuple(output for candidate in definition.steps[ids.index(step_id) + 1 :] for output in _blocking(candidate))
    filled = _filled_in(definition, later, read_dir)
    return ExistingWork(filled, own_outputs=False) if filled else None


def _blocking(step: DefinitionStep) -> tuple[ExpectedArtifact, ...]:
    return tuple(output for output in step.expected_outputs if output.blocking)


def _filled_in(definition: MissionDefinition, outputs: tuple[ExpectedArtifact, ...], read_dir: Callable[[str], Path]) -> tuple[str, ...]:
    """The patterns of ``outputs`` that match files, every one of them filled in."""
    from specify_cli.missions._substantive import describe_scaffold_gap  # lazy: it imports this package

    patterns: list[str] = []
    for output in outputs:
        files = [path for path in read_dir(output.path_pattern).glob(output.path_pattern) if path.is_file()]
        template = definition.root / output.template_path if output.template_path and definition.root is not None else None
        try:
            if files and all(describe_scaffold_gap(path, template) is None for path in files):
                patterns.append(output.path_pattern)
        except (OSError, UnicodeDecodeError):
            continue  # unreadable or not text: no evidence that it is filled in
    return tuple(patterns)


def confirmation_notice(work: ExistingWork, *, agent: str, mission_slug: str, declares_events: bool) -> str:
    """The section put at the top of the step's prompt when the Mission already holds work for it."""
    listed = ", ".join(f"`{name}`" for name in work.files)
    if work.own_outputs:
        found = f"This Mission already holds what this step must produce ({listed}), but nobody reported the step complete."
    else:
        found = f"Nobody reported this step complete, but the Mission already holds the output of later steps ({listed})."
    confirm = (
        'report it as described under "Completing this step" below'
        if declares_events
        else f"confirm the step with `spec-kitty next --agent {agent} --mission {mission_slug} --result success`"
    )
    return "\n".join(
        [
            "## Check before you start: this step may already be done",
            "",
            found,
            "",
            "- Check the existing work against the instructions below. Do not write it again.",
            f"- If it fulfils them, {confirm}.",
            "- If something is missing or wrong, do only that part, then confirm the step.",
        ]
    )


def unfinished_notice(work: ExistingWork, failures: Sequence[str]) -> str:
    """The section put at the top of a step whose work exists but whose own check does not pass yet."""
    return "\n".join(
        [
            "## Before you start: part of this step's work already exists",
            "",
            f"This Mission already holds {', '.join(f'`{name}`' for name in work.files)}. Keep that work and add only what is missing:",
            "",
            *(f"- {failure}" for failure in failures),
        ]
    )
