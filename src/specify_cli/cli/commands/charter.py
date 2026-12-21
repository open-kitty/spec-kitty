"""``spec-kitty charter``: the thin guidance command (FR-012).

``charter context`` returns what the project's governance provider answers, the
provider's named unavailability, or "no provider established". It holds no
local governance material and never falls back to any: the incumbent charter
files a project may still carry are not read (ADR-0007; Wayfinder, Core consumes
only). It is one route to governance among others; an agent may also consult
Charter directly or use native guidance.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer

from specify_cli.cli.console import console
from specify_cli.core.governance_provider import (
    NOT_ESTABLISHED_CODE,
    Answered,
    Guidance,
    NotEstablished,
    NothingApplies,
    ProviderRefused,
    Unavailable,
    consult,
    render,
)
from specify_cli.task_utils import find_repo_root

__all__ = ["app", "context"]

app = typer.Typer(name="charter", help="Governance guidance from the project's governance provider", no_args_is_help=True)


@app.callback()
def _charter_group() -> None:
    """Governance guidance from the project's governance provider."""


_ACTION_REQUIRED_CODE = "CHARTER_CONTEXT_ACTION_REQUIRED"
_ACTION_REQUIRED_MESSAGE = "--action is required unless --include is provided."

_NOT_ESTABLISHED_MESSAGE = (
    "No governance provider is established for this project (no .kittify/charter/charter-service.json). spec-kitty holds no local governance to show in its place."
)


def _outcome(guidance: Guidance) -> tuple[str | None, str]:
    """``(error code or None, text)`` for one consultation result."""
    if isinstance(guidance, NotEstablished):
        return NOT_ESTABLISHED_CODE, _NOT_ESTABLISHED_MESSAGE
    text = render(guidance) or ""
    if isinstance(guidance, Unavailable):
        return guidance.code.value, text
    if isinstance(guidance, ProviderRefused):
        return guidance.code, text
    return None, text


def _emit(guidance: Guidance, *, json_output: bool) -> None:
    code, text = _outcome(guidance)
    if json_output:
        payload: dict[str, object] = {"result": "error" if code else "success", "success": code is None, "text": text}
        if code is not None:
            payload["code"] = code
        if isinstance(guidance, (Answered, NothingApplies)):
            payload["activation"] = guidance.activation
            payload["revision"] = guidance.revision
        print(json.dumps(payload, indent=2))
    elif code is not None:
        console.print(f"Error ({code}): {text}", markup=False)
    else:
        console.print(text, markup=False)
    if code is not None:
        raise typer.Exit(code=1)


@app.command()
def context(
    action: str | None = typer.Option(None, "--action", help="Workflow action (e.g. specify|plan|implement|review)"),
    include: list[str] | None = typer.Option(
        None,
        "--include",
        help="A single selector, e.g. directive:<id>; repeat to ask for several. Answered by the provider only.",
    ),
    mission_type: str | None = typer.Option(None, "--mission-type", help="Mission type the action belongs to."),
    json_output: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Show the governance the project's provider gives for an action.

    Without an established provider this says so and exits non-zero
    (CHARTER_PROVIDER_NOT_ESTABLISHED); an unavailable provider is reported with
    its code. Nothing local is shown in either case.
    """
    if action is None and not include:
        if json_output:
            print(json.dumps({"result": "error", "success": False, "text": _ACTION_REQUIRED_MESSAGE, "code": _ACTION_REQUIRED_CODE}, indent=2))
        else:
            console.print(f"Error: {_ACTION_REQUIRED_MESSAGE}", markup=False)
        raise typer.Exit(code=1)
    repo_root: Path = find_repo_root()
    _emit(consult(repo_root, mission_type=mission_type, action=action), json_output=json_output)
