"""CLI command: spec-kitty dispatch <request> [--profile <id>] [--json].

Opens and records a standalone Op, and returns synchronously (FR-015). Core
routes nothing, resolves no profile and loads no governance for the Op: a
``--profile`` the caller states is recorded as stated, marked
``profile_verified: false``. The caller closes the Op with
``spec-kitty profile-invocation complete``. It never spawns an LLM call.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated

import typer
from specify_cli.cli.console import console

from specify_cli.cli.commands._owned_checkout import (
    OP_RECORD_OWNED_CHECKOUT_HELP,
    owned_checkout_option,
    resolve_owned_op_record_root,
)
from specify_cli.cli.op_write_refusal import exit_op_write_refused
from specify_cli.invocation.errors import InvocationWriteError
from specify_cli.invocation.executor import InvocationPayload, ProfileInvocationExecutor
from specify_cli.invocation.modes import ModeOfWork, derive_mode
from specify_cli.invocation.op_custody import OpWriteRefused, resolve_op_record_root
from specify_cli.task_utils import find_repo_root


def _get_repo_root() -> Path:
    """Resolve the repository root using the project's canonical utility."""
    result: Path = find_repo_root()
    return result


def _build_executor(repo_root: Path, *, record_root: Path | None = None) -> ProfileInvocationExecutor:
    """Construct the executor; ``record_root`` is the checkout that owns the Op records (#6564)."""
    return ProfileInvocationExecutor(repo_root, record_root=record_root)


def _detect_actor() -> str:
    """Detect caller identity from environment variables."""
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude"
    if os.environ.get("CODEX_CLI"):
        return "codex"
    return "operator"


def _render_rich_payload(payload: InvocationPayload) -> None:
    """Console output for an opened Op."""
    if payload.profile_id is not None:
        console.print(f"[bold]Profile:[/bold] {payload.profile_id} [dim](recorded as stated, not verified)[/dim]")
    console.print(f"[bold]Action:[/bold] {payload.action}")
    console.print(f"[dim]Invocation ID:[/dim] {payload.invocation_id}")
    console.print("[dim]No governance was loaded for this Op.[/dim]")


def render_open_hint_task_execution(payload: InvocationPayload) -> None:
    """Open-Op close hint for standalone dispatch."""
    console.print("\n[bold]This Op is OPEN.[/bold] After completing the work, close it with the real outcome:")
    console.print(
        f"  [dim]spec-kitty profile-invocation complete "
        f"--invocation-id {payload.invocation_id} "
        f"--outcome <done|failed|abandoned> "
        f"\\[--evidence <file>] \\[--artifact <path>] \\[--commit <sha>][/dim]"
    )
    console.print("[dim]Unclosed Ops are reported by `spec-kitty doctor ops` and swept to 'abandoned' when stale.[/dim]")


def _dispatch_impl(
    request: str,
    profile_hint: str | None,
    mode: ModeOfWork,
    json_output: bool,
    *,
    executor: ProfileInvocationExecutor,
) -> None:
    """Open a standalone Op and emit either JSON or console output."""
    try:
        payload = executor.invoke(request, profile_hint=profile_hint, actor=_detect_actor(), mode_of_work=mode)
    except OpWriteRefused as e:
        exit_op_write_refused(e, json_output=json_output)
    except InvocationWriteError as e:
        typer.echo(json.dumps({"error": "write_failed", "message": str(e)}), err=True)
        raise typer.Exit(1) from e

    # The Op stays OPEN. The caller closes it via
    # `spec-kitty profile-invocation complete` with the real outcome.
    if json_output:
        typer.echo(json.dumps(payload.to_dict(), indent=2))
        return
    _render_rich_payload(payload)
    render_open_hint_task_execution(payload)


def dispatch(
    request: str = typer.Argument(..., help="Natural language request, recorded on the Op."),
    profile: str | None = typer.Option(
        None,
        "--profile",
        help="Optional profile ID, recorded as stated on the Op (profile_verified: false); not resolved.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Output JSON payload"),
    owned_checkout: Annotated[Path | None, owned_checkout_option(help=OP_RECORD_OWNED_CHECKOUT_HELP)] = None,
) -> None:
    """Open and record an Op for a request.

    The Op record carries the request and any stated --profile (recorded
    unverified). No routing and no governance loading take place. The caller
    closes the Op with `spec-kitty profile-invocation complete`.
    """
    repo_root = _get_repo_root()
    # An owned checkout keeps the record wherever the command runs from (#6682 follow-up).
    owned_record_root = resolve_owned_op_record_root(repo_root, owned_checkout, cwd=Path.cwd(), json_output=json_output)
    record_root = owned_record_root if owned_record_root is not None else resolve_op_record_root(repo_root)
    executor = _build_executor(repo_root, record_root=record_root)
    _dispatch_impl(
        request,
        profile,
        derive_mode("dispatch"),
        json_output,
        executor=executor,
    )
