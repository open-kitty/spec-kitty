"""``spec-kitty agent profile show``: the agent profile the governance provider puts in force (FR-020).

A thin read through the provider seam: the profile in force under the project's
Charter activation, "no provider established" (``CHARTER_PROVIDER_NOT_ESTABLISHED``),
or the provider's named unavailability. Core keeps no profile store, lists and
browses nothing, and never shows a local profile in place of the provider's
(Operator ruling (a), 20 December 2026).
"""

from __future__ import annotations

import json
from typing import Annotated

import typer

from specify_cli.cli.console import console
from specify_cli.core.governance_provider import (
    NOT_ESTABLISHED_CODE,
    NotEstablished,
    ProfileAnswered,
    ProfileRead,
    ProviderRefused,
    Unavailable,
    situation,
    read_profile,
)
from specify_cli.task_utils import find_repo_root

__all__ = ["app", "show"]

app = typer.Typer(name="profile", help="The agent profile the project's governance provider puts in force", no_args_is_help=True)

_NOT_ESTABLISHED_MESSAGE = (
    "No governance provider is established for this project (no .kittify/charter/charter-service.json). "
    "spec-kitty holds no agent profiles of its own to show in its place."
)
#: The profile fields the human view leads with, when the provider serves them.
_SUMMARY_FIELDS = ("name", "role", "purpose")


@app.callback()
def _profile_group() -> None:
    """The agent profile the project's governance provider puts in force."""


def _failure(read: ProfileRead) -> tuple[str, str] | None:
    """``(code, message)`` for every outcome but a served profile."""
    if isinstance(read, NotEstablished):
        return NOT_ESTABLISHED_CODE, _NOT_ESTABLISHED_MESSAGE
    if isinstance(read, Unavailable):
        return read.code.value, (
            f"This project is governed through Charter activation {read.activation}, and {situation(read)} ({read.code.value}: {read.detail}). "
            "No local profile is shown in its place."
        )
    if isinstance(read, ProviderRefused):
        return read.code, f"Charter activation {read.activation} refused: {read.detail}"
    return None


def _emit_json(read: ProfileRead, failure: tuple[str, str] | None) -> None:
    if failure is not None:
        print(json.dumps({"result": "error", "success": False, "code": failure[0], "text": failure[1]}, indent=2))
        return
    assert isinstance(read, ProfileAnswered)
    payload = {
        "result": "success",
        "success": True,
        "activation": read.activation,
        "revision": read.revision,
        "governance_fingerprint": read.governance_fingerprint,
        "profile_id": read.profile_id,
        "profile": dict(read.profile),
    }
    print(json.dumps(payload, indent=2, default=str))


def _emit_human(read: ProfileAnswered) -> None:
    console.print(f"Agent profile {read.profile_id} (Charter activation {read.activation}, revision {read.revision})", markup=False)
    for key in _SUMMARY_FIELDS:
        if key in read.profile:
            console.print(f"  {key}: {read.profile[key]}", markup=False)
    console.print(json.dumps(dict(read.profile), indent=2, default=str), markup=False)


@app.command()
def show(
    profile_id: Annotated[str, typer.Argument(help="The agent profile id, as the provider names it.")],
    json_output: Annotated[bool, typer.Option("--json", help="Output JSON.")] = False,
) -> None:
    """Show the agent profile PROFILE_ID in force under the project's Charter activation.

    Without an established provider this says so and exits non-zero
    (CHARTER_PROVIDER_NOT_ESTABLISHED); an unavailable or refusing provider is
    reported with its code. Nothing local is shown in any case.
    """
    read = read_profile(find_repo_root(), profile_id)
    failure = _failure(read)
    if json_output:
        _emit_json(read, failure)
    elif failure is not None:
        console.print(f"Error ({failure[0]}): {failure[1]}", markup=False)
    else:
        assert isinstance(read, ProfileAnswered)
        _emit_human(read)
    if failure is not None:
        raise typer.Exit(code=1)
