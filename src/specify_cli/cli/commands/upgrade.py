"""``spec-kitty upgrade``: bring a project to this release, or show how to upgrade the CLI.

The command has three jobs:

* ``--cli``: CLI upgrade guidance. Works outside a project and touches none.
* ``--agent-check`` / ``--agent-choice`` (hidden): the agent-host upgrade prompt.
* Project mode (the default inside a project, and ``--project``): the converging step
  ``spec-kitty init`` runs on an existing project
  (:func:`specify_cli.cli.commands.init.converge_existing_project`), followed by one
  commit of the files it changed. There is no migration chain behind it: the step
  decides from the project's files alone, keeps no record of having run, and a second
  run finds nothing to change (operator decision, 29 December 2026).

Project mode, in order:

1. Refuse before any write: a checkout under ``.worktrees/`` (``UPGRADE_IN_WORKTREE``),
   a Mission, lane or coordination branch (``UPGRADE_ON_MISSION_BRANCH``) and a writing
   run on a detached HEAD (``UPGRADE_ON_DETACHED_HEAD``), all exit 1; a project too new
   for this CLI (exit 5); unreadable metadata (exit 6); a project below the upgrade
   floor, one that records no version, or one recorded at a later release than this CLI
   (exit 1).
2. Converge the project. A file the user edited is kept and named; that is not a
   failure (exit 0). On the run that brings a project across from an earlier release,
   one notice says how many Missions that release created; it names none and stops nothing.
3. Commit what the step changed (see :func:`_commit_changes` for the rule). A commit git
   refuses is reported with git's reason and the files it left; managed files that still
   have uncommitted changes at the end are named.

``--dry-run`` writes nothing and says what a real run would change. ``--json`` prints
one small object (:func:`_payload`).

Exit codes:
  0  Done, nothing to do, or a completed ``--dry-run``
  1  A refusal of step 1 that has no code of its own, a step that could not finish, or a
     commit that could not put your staged changes back (``SAFE_COMMIT_RECOVERY_FAILED``)
  2  ``--cli`` with ``--project``; a hidden agent operation with a preview or guidance
  5  Project is too new for this CLI (not bypassable)
  6  Project metadata cannot be read

See also: docs/guides/how-to/installation/install-and-upgrade.md
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import typer
from rich.markup import escape

from kernel.clock import now_utc
from specify_cli.cli.click_context import current_click_context
from specify_cli.cli.console import console
from specify_cli.cli.helpers import show_banner
from specify_cli.core.constants import WORKTREES_DIR
from specify_cli.core.env import is_truthy
from specify_cli.core.version_compare import is_version_newer

if TYPE_CHECKING:
    from specify_cli.cli.commands.init import ConvergenceReport

#: The checkout is a worktree under ``.worktrees/``.
UPGRADE_IN_WORKTREE = "UPGRADE_IN_WORKTREE"
#: The checked-out branch is a Mission, lane or coordination branch.
UPGRADE_ON_MISSION_BRANCH = "UPGRADE_ON_MISSION_BRANCH"
#: HEAD is detached, so the upgrade commit would belong to no branch.
UPGRADE_ON_DETACHED_HEAD = "UPGRADE_ON_DETACHED_HEAD"
#: A step of the converging run could not finish.
UPGRADE_INCOMPLETE = "UPGRADE_INCOMPLETE"

_LEFT_UNCOMMITTED_BY_CONFIG = "Changes were left uncommitted (auto_commit is disabled in .kittify/config.yaml): review and commit them yourself."


def _run_cli_mode(
    *,
    json_output: bool,
    dry_run: bool,
    no_nag: bool,
    latest_version_provider: object = None,
) -> None:
    """Execute the --cli mode: emit CLI guidance without touching the project.

    Builds an Invocation with command_path=("upgrade",), calls compat.plan(),
    and either prints rendered_human (default) or renders_json (--json).

    This path is project-agnostic; it succeeds even outside any Spec Kitty
    project (FR-014).

    Args:
        json_output: When True, emit JSON instead of human text.
        dry_run: Passed through to exit-code logic (dry-run → always exit 0).
        no_nag: When True, set flag_no_nag in the Invocation.
        latest_version_provider: Optional override for tests.
    """
    from specify_cli.compat.planner import Invocation, is_ci_env, plan

    raw_args: tuple[str, ...] = ("--cli",)
    if dry_run:
        raw_args = raw_args + ("--dry-run",)

    # Keep the real environment for output policy; an explicit query can fetch
    # the version even when stdout is piped or CI is set.
    invocation = Invocation(
        command_path=("upgrade",),
        raw_args=raw_args,
        is_help=False,
        is_version=False,
        flag_no_nag=no_nag,
        env_ci=is_ci_env(),
        stdout_is_tty=sys.stdout.isatty(),
    )

    kwargs: dict[str, object] = {}
    if latest_version_provider is not None:
        kwargs["latest_version_provider"] = latest_version_provider

    result = plan(invocation, read_only=True, query_latest=True, **kwargs)  # type: ignore[arg-type]

    if json_output:
        exit_code = 0 if dry_run else result.exit_code
        payload = dict(result.rendered_json)
        print(json.dumps(payload, indent=2))
        raise typer.Exit(exit_code)

    if result.rendered_human:
        print(result.rendered_human)

    raise typer.Exit(0)


# ---------------------------------------------------------------------------
# Agent-host upgrade prompt helpers
# ---------------------------------------------------------------------------


def _agent_check_payload() -> dict[str, object]:
    """Return machine-readable upgrade readiness for agent prompt preambles."""
    from specify_cli.compat import (
        Invocation,
        NagCache,
        UpgradeConfig,
        build_upgrade_hint,
        detect_runtime,
        is_ci_env,
        plan as compat_plan,
    )
    from specify_cli.compat._detect.install_method import is_safe_for_auto_upgrade
    from specify_cli.readiness.upgrade_ux import (
        ENV_UPGRADE_DISABLED,
        is_currently_snoozed,
        needs_reset,
        resolve_effective_preference,
    )

    now = now_utc()
    invocation = Invocation(
        command_path=("upgrade",),
        raw_args=("--agent-check", "--json"),
        is_help=False,
        is_version=False,
        flag_no_nag=False,
        env_ci=is_ci_env(),
        stdout_is_tty=True,
    )
    result = compat_plan(invocation, now=now)
    cli_status = result.cli_status
    install_method = detect_runtime().install_method
    latest_version = cli_status.latest_version
    hint = build_upgrade_hint(install_method, target_version=latest_version)

    payload: dict[str, object] = {
        "schema_version": 1,
        "action": "none",
        "installed_version": cli_status.installed_version,
        "latest_version": cli_status.latest_version,
        "latest_source": cli_status.latest_source,
        "install_method": str(install_method),
        "upgrade_command": hint.command,
        "upgrade_note": hint.note,
        "reason": "up_to_date",
    }

    config = UpgradeConfig.load()
    if not config.nag_enabled:
        payload["reason"] = "nag_disabled"
        return payload

    if not is_version_newer(latest_version, cli_status.installed_version):
        return payload

    if is_truthy(os.environ.get(ENV_UPGRADE_DISABLED)):
        payload["reason"] = "upgrade_disabled"
        return payload

    cache = NagCache.default()
    existing = cache.read()
    remote_version_seen = existing.remote_version_seen if existing is not None else None
    reset_anchor = needs_reset(record_remote_version=remote_version_seen, current_latest=latest_version)
    snoozed_until = None if reset_anchor or existing is None else existing.snoozed_until
    persisted_never_ask = False if reset_anchor or existing is None else existing.never_ask
    persisted_always_upgrade = False if existing is None else existing.always_upgrade

    pref = resolve_effective_preference(
        persisted_never_ask=persisted_never_ask,
        persisted_always_upgrade=persisted_always_upgrade,
    )
    if pref.disabled:
        payload["reason"] = "upgrade_disabled"
        return payload
    if pref.never_ask:
        payload["reason"] = "never_ask"
        return payload
    if is_currently_snoozed(snoozed_until=snoozed_until, now=now):
        payload["reason"] = "snoozed"
        return payload

    safe = is_safe_for_auto_upgrade(install_method)
    if pref.always_upgrade:
        payload["action"] = "auto_upgrade" if safe and hint.command is not None else "guidance"
        payload["reason"] = "always_upgrade"
        return payload

    if hint.command is None:
        payload["action"] = "guidance"
        payload["reason"] = "manual_upgrade_required"
        return payload

    payload["action"] = "prompt"
    payload["reason"] = "upgrade_available"
    return payload


def _run_agent_check(*, json_output: bool) -> None:
    payload = _agent_check_payload()
    if json_output:
        print(json.dumps(payload, indent=2))
    elif payload.get("action") != "none":
        latest = payload.get("latest_version") or "unknown"
        installed = payload.get("installed_version") or "unknown"
        print(f"Spec Kitty upgrade available: {installed} -> {latest}")
    raise typer.Exit(0)


def _record_agent_choice(
    *,
    choice_raw: str,
    latest_version: str | None,
    json_output: bool,
) -> None:
    from specify_cli import __version__
    from specify_cli.compat import NagCache, NagCacheRecord
    from specify_cli.readiness.upgrade_ux import UpgradeChoice, apply_choice, needs_reset

    try:
        choice = UpgradeChoice(choice_raw)
    except ValueError:
        payload = {"status": "error", "error": "invalid_agent_choice", "choice": choice_raw}
        print(json.dumps(payload) if json_output else "Error: invalid agent choice")
        raise typer.Exit(2) from None

    if not latest_version:
        payload = {"status": "error", "error": "missing_agent_latest"}
        print(json.dumps(payload) if json_output else "Error: --agent-latest is required")
        raise typer.Exit(2)

    now = now_utc()
    cache = NagCache.default()
    existing = cache.read()
    reset_anchor = existing is not None and needs_reset(
        record_remote_version=existing.remote_version_seen,
        current_latest=latest_version,
    )
    record_kwargs: dict[str, object] = {
        "cli_version_key": __version__,
        "latest_version": latest_version,
        "latest_source": "pypi",
        "fetched_at": now,
        "last_shown_at": now,
        "remote_version_seen": None if reset_anchor or existing is None else existing.remote_version_seen,
        "snooze_step": None if reset_anchor or existing is None else existing.snooze_step,
        "snoozed_until": None if reset_anchor or existing is None else existing.snoozed_until,
        "always_upgrade": False if existing is None else existing.always_upgrade,
        "never_ask": False if reset_anchor or existing is None else existing.never_ask,
    }
    updated = apply_choice(record_kwargs, choice=choice, current_latest=latest_version, now=now)
    cache.write(NagCacheRecord(**updated))

    payload = {"status": "recorded", "choice": choice.value, "latest_version": latest_version}
    print(json.dumps(payload, indent=2) if json_output else f"Recorded {choice.value}")
    raise typer.Exit(0)


def _dispatch_agent_flags(
    *,
    agent_check: bool,
    agent_choice: str | None,
    agent_latest: str | None,
    json_output: bool,
) -> None:
    """T018: handle the ``--agent-check``/``--agent-choice`` mux.

    Every reachable branch here raises ``typer.Exit`` (via ``_run_agent_check``
    / ``_record_agent_choice`` / the mutual-exclusion error) — this function
    only returns normally when NEITHER flag was supplied, in which case the
    caller continues the normal upgrade flow. Pure extraction; behavior
    identical to the pre-extraction inline checks.
    """
    if agent_check and agent_choice is not None:
        console.print("[red]Error:[/red] --agent-check and --agent-choice are mutually exclusive.")
        raise typer.Exit(2)
    if agent_check:
        _run_agent_check(json_output=json_output)
        return
    if agent_choice is not None:
        _record_agent_choice(
            choice_raw=agent_choice,
            latest_version=agent_latest,
            json_output=json_output,
        )
        return


# ---------------------------------------------------------------------------
# T036 — helpers for project mode (skip CLI nag in output)
# ---------------------------------------------------------------------------


def _is_in_project(project_path: Path) -> bool:
    """Return True when *project_path* appears to be a Spec Kitty project."""
    return (project_path / ".kittify").exists() or (project_path / ".specify").exists()


def _guard_project_or_fallback_to_cli(
    project_path: Path,
    *,
    project: bool,
    json_output: bool,
    dry_run: bool,
    no_nag: bool,
) -> None:
    """T019: fail fast for ``--project`` outside a project, or fall back to
    ``--cli`` guidance for the default (bare) invocation.

    Pure extraction of the pre-refactor inline guard — detection semantics are
    unchanged (#3652 stays out of scope, C-001). Returns normally only when
    *project_path* is a real Spec Kitty project; every other path raises
    ``typer.Exit`` (directly, or via ``_run_cli_mode``, which always exits).
    """
    if _is_in_project(project_path):
        return

    if project:
        # --project was explicit; surface a clear "no project" error.
        if json_output:
            print(json.dumps({"error": "Not a Spec Kitty project", "case": "project_not_initialized"}))
        else:
            console.print("[red]Error:[/red] Not a Spec Kitty project.")
            console.print("[dim]Run 'spec-kitty init' to initialize a project.[/dim]")
            console.print("[dim]Tip: use 'spec-kitty upgrade --cli' for CLI guidance outside a project.[/dim]")
        raise typer.Exit(1)

    # Default mode (bare `spec-kitty upgrade` outside any project):
    # FR-014 says this should fall through to CLI guidance behavior rather
    # than erroring. Only error when --project is explicit.
    _run_cli_mode(json_output=json_output, dry_run=dry_run, no_nag=no_nag)


def _check_upgrade_intent_conflicts(*, json_output: bool) -> None:
    """Refuse an option combination the parser found contradictory, before any work (exit 2)."""
    current_context = current_click_context()
    intent = current_context.meta.get("upgrade_intent") if current_context is not None else None
    if intent is None or not intent.conflicts:
        return
    message = "\n".join(intent.conflicts)
    if json_output:
        from specify_cli.compat.planner import Invocation, plan

        payload = dict(
            plan(
                Invocation(
                    command_path=("upgrade",),
                    raw_args=("--cli", "--project"),
                    is_help=False,
                    is_version=False,
                    flag_no_nag=True,
                    env_ci=True,
                    stdout_is_tty=False,
                ),
                read_only=True,
                project_root_resolver=lambda _path: Path.cwd(),
            ).rendered_json
        )
        payload.update(decision="BLOCK_INCOMPATIBLE_FLAGS", case="none", exit_code=2, pending_migrations=[], rendered_human=message[:1024])
        print(json.dumps(payload))
    else:
        console.print(message, markup=False)
    raise typer.Exit(2)


# ---------------------------------------------------------------------------
# Project mode: the converging step, then one commit
# ---------------------------------------------------------------------------


@dataclass
class _CommitOutcome:
    """What the commit step did: the commit, its files, and why nothing was committed when nothing was."""

    sha: str | None = None
    paths: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: Set when the commit step failed in a way the user must act on (their staged work was moved).
    error_code: str | None = None
    errors: list[str] = field(default_factory=list)


def _payload(
    *,
    success: bool,
    dry_run: bool,
    version_before: str | None,
    version_after: str | None,
    report: ConvergenceReport | None = None,
    commit: _CommitOutcome | None = None,
    error_code: str | None = None,
    errors: tuple[str, ...] = (),
) -> dict[str, object]:
    """The one ``--json`` object of project mode, for a finished run and for a refusal alike.

    ``changed`` holds one line per change (on a dry run: per change a real run would
    make), ``kept`` one line per file kept because the user edited it, ``warnings``
    everything else to read, including why nothing was committed. ``earlier_release_missions``
    is the number of Missions an earlier release created, on the run that brings the project
    across (0 on every other run). ``commit`` is the SHA of the commit this run made, or ``null``.
    """
    commit = commit or _CommitOutcome()
    return {
        "success": success,
        "dry_run": dry_run,
        "version_before": version_before,
        "version_after": version_after,
        "changed": list(report.changed) if report else [],
        "kept": list(report.kept) if report else [],
        "warnings": [*(report.warnings if report else []), *commit.notes],
        "earlier_release_missions": report.earlier_release_missions if report else 0,
        "commit": commit.sha,
        "committed_paths": list(commit.paths),
        "error_code": error_code,
        "errors": list(errors),
    }


def _refuse(message: str, *, code: str | None, exit_code: int, json_output: bool, dry_run: bool, version: str | None, remedy: tuple[str, ...] = ()) -> NoReturn:
    """Print one refusal (nothing was changed) and exit."""
    if json_output:
        text = " ".join((message, *remedy))
        print(json.dumps(_payload(success=False, dry_run=dry_run, version_before=version, version_after=version, error_code=code, errors=(text,))))
    else:
        console.print(f"Error: {message}", markup=False, highlight=False, soft_wrap=True, style="red")
        for step in remedy:
            console.print(f"  {step}", markup=False, highlight=False, soft_wrap=True)
    raise typer.Exit(exit_code)


def _enclosing_worktrees_root(path: Path) -> Path | None:
    """The repository root checkout when *path* lies under its ``.worktrees/`` directory."""
    for ancestor in path.parents:
        if ancestor.name == WORKTREES_DIR and (ancestor.parent / ".git").exists():
            return ancestor.parent
    return None


def _git(project_path: Path, *args: str) -> str | None:
    """The trimmed output of one read-only git command, or ``None`` when it fails or git is missing."""
    try:
        result = subprocess.run(["git", *args], cwd=project_path, capture_output=True, text=True, check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _inside_work_tree(project_path: Path) -> bool:
    return _git(project_path, "rev-parse", "--is-inside-work-tree") == "true"


def _recorded_target_branch(project_path: Path, branch: str) -> str | None:
    """The ``target_branch`` the Mission of *branch* records in its ``meta.json``, when exactly one can be read.

    *branch* is a Mission, coordination or lane branch. The Mission is found among the
    ``kitty-specs/*/meta.json`` files of this checkout: one that names the branch
    (``mission_branch`` or ``coordination_branch``), or whose folder or slug is the one
    the branch name carries. ``None`` when no Mission matches, when the matches disagree,
    when a file cannot be read, or when the recorded target is itself a Mission branch:
    the caller then names the primary branch.
    """
    from specify_cli.context.mission_resolver import iter_kitty_specs_children
    from specify_cli.lanes.branch_naming import parse_mission_slug_from_branch
    from specify_cli.mission_metadata import load_meta_or_empty

    parsed = parse_mission_slug_from_branch(branch)
    if parsed is None:
        return None
    names = {parsed.slug} | ({f"{parsed.slug}-{parsed.mid8_token}"} if parsed.mid8_token else set())
    targets: set[str] = set()
    for mission_dir in iter_kitty_specs_children(project_path):
        try:
            meta = load_meta_or_empty(mission_dir)
        except OSError:
            continue
        names_the_branch = branch in (meta.get("mission_branch"), meta.get("coordination_branch"))
        if not names_the_branch and mission_dir.name not in names and meta.get("mission_slug") not in names:
            continue
        target = meta.get("target_branch")
        if isinstance(target, str) and target.strip():
            targets.add(target.strip())
    if len(targets) != 1:
        return None
    target = targets.pop()
    return None if target == branch or parse_mission_slug_from_branch(target) is not None else target


def _refuse_unusable_checkout(project_path: Path, *, dry_run: bool, json_output: bool, version: str | None) -> None:
    """Refuse a checkout the step must not write or commit in. Nothing has been changed when this exits.

    * **A worktree under ``.worktrees/``** gets its files from its branch; the per-clone
      files this step writes (skills, git settings) belong to the repository root checkout.
    * **A Mission, lane or coordination branch**: a commit a tool makes there sits outside
      every review of the Mission, and consolidation refuses such content. The recovery
      printed is the one consolidation accepts: upgrade on the branch the Mission lands on
      (the ``target_branch`` its ``meta.json`` records; the primary branch when that cannot
      be read), then merge it into the Mission branch. Consolidation exempts only commits
      the *target* reaches, so naming the primary branch for a Mission that targets another
      branch would leave the upgrade commit as Mission content. The recovery starts with
      "commit or stash your work": ``git merge`` refuses over a staged file the merge would
      write. The work packages' state is not read, so this holds whatever state the Mission
      is in.
    * **A detached HEAD** has no branch for the commit. A dry run writes nothing, so it
      runs there.
    """
    from specify_cli.core.git_ops import get_current_branch, resolve_primary_branch
    from specify_cli.lanes.branch_naming import parse_mission_slug_from_branch

    resolved = project_path.resolve()
    refuse = {"json_output": json_output, "dry_run": dry_run, "version": version, "exit_code": 1}
    root = _enclosing_worktrees_root(resolved)
    if root is not None:
        _refuse(
            f"{UPGRADE_IN_WORKTREE}: {resolved} is a worktree under {WORKTREES_DIR}/. Nothing was changed. "
            "`spec-kitty upgrade` writes a project's files once, in the repository root checkout:",
            code=UPGRADE_IN_WORKTREE,
            remedy=(f"cd {root}", "spec-kitty upgrade"),
            **refuse,
        )
    if not _inside_work_tree(resolved):
        return
    branch = get_current_branch(resolved)
    if branch is not None and parse_mission_slug_from_branch(branch) is not None:
        target = _recorded_target_branch(resolved, branch)
        where = f"{target}, the branch this Mission lands on"
        if target is None:
            where = "the primary branch"
            target = resolve_primary_branch(resolved, current_branch=branch, bias=False)
            if parse_mission_slug_from_branch(target) is not None:
                target = "<primary-branch>"  # the resolver's last resort is the current branch
        _refuse(
            f"{UPGRADE_ON_MISSION_BRANCH}: {branch} is a Mission branch, and a commit `spec-kitty upgrade` made here would sit outside "
            f"every review of that Mission. Nothing was changed. First commit or stash your work here (`git merge` stops when a staged "
            f"file is in its way). Then upgrade on {where}, and merge it into this branch "
            "(keep the merge free of edits of its own: resolve any conflict without changing content):",
            code=UPGRADE_ON_MISSION_BRANCH,
            remedy=(f"git switch {target}", "spec-kitty upgrade", f"git switch {branch}", f"git merge {target}"),
            **refuse,
        )
    if branch is None and not dry_run:
        _refuse(
            f"{UPGRADE_ON_DETACHED_HEAD}: HEAD is detached, so the commit of this upgrade would belong to no branch. "
            "Nothing was changed. Switch to a branch and run `spec-kitty upgrade` again (`spec-kitty upgrade --dry-run` still previews here).",
            code=UPGRADE_ON_DETACHED_HEAD,
            **refuse,
        )


def _refuse_ineligible_project(project_path: Path, *, dry_run: bool, json_output: bool, version: str | None) -> None:
    """Refuse, before any write, a project this CLI must not bring to its release.

    In this order: unreadable metadata (exit 6; such a file names no schema, so it cannot
    be the too-new case); then the one eligibility verdict
    (:func:`specify_cli.compat.floor.upgrade_eligibility_refusal`): a project schema newer
    than this CLI supports (``PROJECT_TOO_NEW``, exit 5; ``--yes`` and ``--force`` never
    bypass it, only a newer CLI fixes it), then below the floor, no recorded version, a
    recorded version that is not one, or one later than this CLI (exit 1).

    A project with no ``.kittify/config.yaml`` names no agent, so the step that follows
    touches no agent file there and still brings the git files and the recorded release
    to this release, as ``upgrade`` always did for such a project.
    """
    from specify_cli import __version__
    from specify_cli.compat.floor import PROJECT_TOO_NEW, upgrade_eligibility_refusal
    from specify_cli.migration.schema_version import metadata_parse_error

    refuse = {"json_output": json_output, "dry_run": dry_run, "version": version}
    reason = metadata_parse_error(project_path)
    if reason is not None:
        _refuse(
            f"BLOCK_PROJECT_CORRUPT: {reason}. Nothing was changed. Restore .kittify/metadata.yaml from the project's history "
            "(for example `git checkout HEAD -- .kittify/metadata.yaml`) or repair the YAML by hand, then run `spec-kitty upgrade` again.",
            code="BLOCK_PROJECT_CORRUPT",
            exit_code=6,
            **refuse,
        )
    refusal = upgrade_eligibility_refusal(project_path, version or "unknown", __version__)
    if refusal is not None and refusal.code == PROJECT_TOO_NEW:
        from specify_cli.compat._detect.runtime import detect_runtime
        from specify_cli.compat.upgrade_hint import build_upgrade_hint

        hint = build_upgrade_hint(detect_runtime().install_method)
        how = hint.command or hint.note or "install a newer spec-kitty-cli"
        _refuse(f"{refusal.message} Nothing was changed. Upgrade your CLI: {how}", code=PROJECT_TOO_NEW, exit_code=5, **refuse)
    if refusal is not None:
        _refuse(refusal.message, code=refusal.code, exit_code=1, **refuse)


def _render_recovery_failed(exc: Exception) -> str:
    """Say plainly whether the commit landed, where the user's staged work is and how to get it back (#4888)."""
    sha = getattr(exc, "commit_sha", None)
    stash = getattr(exc, "orphan_stash_ref", None)
    code = getattr(exc, "error_code", "SAFE_COMMIT_RECOVERY_FAILED")
    landed = f"Commit {sha} did land." if sha else "No commit landed."
    if stash:
        restore = (
            f" The changes you had staged before this run are in the git stash at {stash!r} and are no longer staged; "
            f"get them back with `git stash pop --index {stash}`."
        )
    else:
        restore = " Check `git status` and stage again anything that is missing before your next commit."
    return f"{code}: the project was upgraded, but committing the upgrade changes could not restore your staging: {exc}. {landed}{restore}"


#: Tracked files Spec Kitty manages at a fixed place: the three root files it writes, and its own folder.
_MANAGED_FILES = frozenset({".gitignore", ".gitattributes", "AGENTS.md"})
_MANAGED_FOLDER = ".kittify/"


def _managed_files_still_uncommitted(project_path: Path, already_named: set[str]) -> str | None:
    """The note naming managed files that have uncommitted changes when the run ends and that no other note names.

    An earlier run that could not finish, or whose commit failed, leaves such files
    changed; a later run does not change them again, so its commit rule (changed now,
    clean before the run) never picks them up. Without this note they stay uncommitted
    and unmentioned.
    """
    from specify_cli.git.baseline_commit import git_status_paths

    status = git_status_paths(project_path)
    if not status:
        return None
    left = sorted(path for path in status if path not in already_named and (path in _MANAGED_FILES or path.startswith(_MANAGED_FOLDER)))
    if not left:
        return None
    return (
        "These files Spec Kitty manages still have uncommitted changes, and this run did not commit them: "
        + ", ".join(left)
        + ". Review them and commit them yourself."
    )


#: Above this many files with uncommitted changes, they are not fingerprinted one by one.
_FINGERPRINT_LIMIT = 500


def _fingerprints(project_path: Path, baseline: set[str] | None) -> dict[str, str | None] | None:
    """A content hash of every file that has uncommitted changes before the run (``None`` for a path that is no plain file).

    They let the run name exactly the files it changed and could not commit. ``None``
    when there is no baseline or too many such files to hash.
    """
    import hashlib

    if baseline is None:
        return None
    ignored = getattr(baseline, "ignored", frozenset())
    paths = sorted(path for path in baseline if path not in ignored)
    if len(paths) > _FINGERPRINT_LIMIT:
        return None
    prints: dict[str, str | None] = {}
    for rel in paths:
        target = project_path / rel
        try:
            plain = target.is_file() and not target.is_symlink()
            # A before/after comparison of one file within this run, not the content hash of the dossier.
            prints[rel] = hashlib.sha256(target.read_bytes()).hexdigest() if plain else None  # noqa: TID251
        except OSError:
            prints[rel] = None
    return prints


def _changed_but_dirty_before(project_path: Path, baseline: set[str] | None, before: dict[str, str | None] | None) -> tuple[str | None, list[str]]:
    """The note naming files this run changed that already had uncommitted changes, so were not committed, and those files."""
    if before is None:
        dirty = len([path for path in (baseline or ()) if path not in getattr(baseline, "ignored", frozenset())])
        if not dirty:
            return None, []
        note = f"{dirty} files had uncommitted changes before this run; none of them was committed. If this run changed one, the change is in your working tree."
        return note, []
    from specify_cli.git.baseline_commit import git_status_paths

    after = _fingerprints(project_path, baseline) or {}
    # A file the run removed that git no longer lists (an untracked file, for example the
    # banner the retired dashboard left) leaves nothing to review or commit: do not name it.
    still_listed = git_status_paths(project_path)
    touched = sorted(path for path, digest in before.items() if after.get(path) != digest and (still_listed is None or path in still_listed))
    if not touched:
        return None, []
    note = (
        "This run changed these files, but they already had uncommitted changes before it, so they were not committed "
        "(your changes and this run's are both in the working tree; review and commit them yourself): " + ", ".join(touched)
    )
    return note, touched


def _commit_changes(
    project_path: Path,
    baseline: set[str] | None,
    *,
    version_before: str | None,
    version_after: str | None,
    dirty_before: dict[str, str | None] | None = None,
) -> _CommitOutcome:
    """Commit the files this run changed, in one commit on the checked-out branch.

    The commit holds exactly the paths git reports as changed now and did not report
    before the run (the baseline), through :func:`specify_cli.git.baseline_commit.commit_touched_checkout`.
    So it never holds: a file that already had uncommitted changes before the run (when
    the run changed such a file too, it is named and left in the working tree), a file
    git ignores or ignored before the run, or anything outside the project.

    Nothing is committed, and the reason is given, when: the project is not in a git
    repository (no reason is printed: there is nothing to commit to); ``auto_commit`` is
    disabled in ``.kittify/config.yaml``; or the git status could not be read before the
    run. A Mission branch never gets here (:func:`_refuse_unusable_checkout`). A protected
    branch is committed to, as before: the committer holds the one capability for this
    bookkeeping.
    """
    from specify_cli.git.baseline_commit import BASELINE_UNAVAILABLE_WARNING, prepare_upgrade_commit_files, should_auto_commit

    outcome = _CommitOutcome()
    if not _inside_work_tree(project_path):
        return outcome
    named: set[str] = set()
    if baseline is None:
        outcome.notes.append(BASELINE_UNAVAILABLE_WARNING)
    else:
        pending = [path.as_posix() for path in prepare_upgrade_commit_files(project_path, baseline)]
        left_dirty, touched = _changed_but_dirty_before(project_path, baseline, dirty_before)
        if left_dirty:
            outcome.notes.append(left_dirty)
            named.update(touched)
        if pending and not should_auto_commit(project_path, dry_run=False):
            outcome.notes.append(_LEFT_UNCOMMITTED_BY_CONFIG)
        elif pending:
            _commit_pending(project_path, baseline, pending, outcome, versions=(version_before or "unknown", version_after or "unknown"))
            named.update(outcome.paths if outcome.paths else pending)
    still_uncommitted = _managed_files_still_uncommitted(project_path, named)
    if still_uncommitted:
        outcome.notes.append(still_uncommitted)
    return outcome


def _commit_pending(project_path: Path, baseline: set[str], pending: list[str], outcome: _CommitOutcome, *, versions: tuple[str, str]) -> None:
    """Make the one commit of the *pending* files and record what happened in *outcome*.

    Three ways it can go wrong, kept apart. The commit helper could not put the user's
    staged work back (``SafeCommitRecoveryFailed``): an error with its own code, because
    the user must act to get that work back (#4888). Git or the commit door refused the
    commit: a note that carries the refusal's own words (git's stderr included) and names
    the files left in the working tree. A skip before the commit was tried: its note.
    """
    from specify_cli.git.baseline_commit import commit_touched_checkout
    from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed

    try:
        committed, paths, warning = commit_touched_checkout(project_path, baseline, *versions, raise_commit_failure=True)
    except SafeCommitRecoveryFailed as exc:
        outcome.error_code = exc.error_code
        outcome.errors.append(_render_recovery_failed(exc))
        outcome.sha = exc.commit_sha
        return
    except Exception as exc:  # every refusal of the commit is reported with its own reason, never as a traceback
        reason = " ".join(str(exc).split())
        outcome.notes.append(
            f"The files this upgrade changed could not be committed: {reason.rstrip('.')}. They are in your working tree; "
            "fix the cause, then review and commit them yourself: " + ", ".join(pending)
        )
        return
    if warning:
        outcome.notes.append(warning)
    if committed:
        outcome.paths = list(paths)
        outcome.sha = _git(project_path, "rev-parse", "HEAD")


def _converge(project_path: Path, *, dry_run: bool, json_output: bool) -> ConvergenceReport:
    """Run the step ``init`` runs on an existing project; under ``--json`` its printed lines are not shown.

    A writing run first refreshes Spec Kitty's own files in the home folder, the startup
    step every other command runs before it starts. ``upgrade`` skips that step at
    startup so that a refused project changes nothing; here the project has been
    admitted, and ``init`` reaches its converging step with the refresh already done.
    """
    from specify_cli.cli.commands.init import converge_existing_project

    def run() -> ConvergenceReport:
        if not dry_run:
            from specify_cli import _startup_owners
            from specify_cli.runtime.startup_assets import prepare_startup_assets

            prepare_startup_assets(_startup_owners(sys.argv))
        return converge_existing_project(project_path, dry_run=dry_run)

    if not json_output:
        return run()
    # The step prints as it goes; the JSON answer carries the same lines from the report.
    with contextlib.redirect_stdout(io.StringIO()):
        return run()


def _render_human(report: ConvergenceReport, commit: _CommitOutcome, *, dry_run: bool) -> None:
    """The closing lines of a finished run. The step printed its own lines as it went (a dry run prints them here)."""
    version = report.version_after or "an unrecorded version"
    if dry_run:
        if report.changed:
            console.print("A real run would make these changes:", style="bold")
            for line in report.changed:
                console.print(f"  • {line}", markup=False, highlight=False, soft_wrap=True)
        for line in (*report.kept, *report.warnings):
            console.print(line, style="yellow", markup=False, highlight=False, soft_wrap=True)
        console.print("Dry run: nothing was written and nothing was committed.", style="bold yellow")
        return
    for note in commit.notes:
        console.print(note, style="yellow", markup=False, highlight=False, soft_wrap=True)
    for error in commit.errors:
        console.print(f"Error: {error}", style="red", markup=False, highlight=False, soft_wrap=True)
    if commit.sha and commit.paths:
        console.print(f"Committed {len(commit.paths)} file(s) this upgrade changed ({commit.sha[:10]}).", style="cyan", markup=False, highlight=False)
    if not report.changed and not commit.paths:
        console.print(f"Project is already at Spec Kitty {version}; nothing to change.", style="green", markup=False, highlight=False)
    else:
        console.print(f"Project is at Spec Kitty {version}.", style="bold green", markup=False, highlight=False)


def _run_project_mode(project_path: Path, *, dry_run: bool, json_output: bool) -> None:
    """Project mode: refuse what must be refused, converge, commit, report (see the module docstring)."""
    from specify_cli.compat.floor import recorded_project_version
    from specify_cli.core.agent_config import AgentConfigError
    from specify_cli.git.baseline_commit import capture_upgrade_baseline

    version = recorded_project_version(project_path)
    _refuse_unusable_checkout(project_path, dry_run=dry_run, json_output=json_output, version=version)
    _refuse_ineligible_project(project_path, dry_run=dry_run, json_output=json_output, version=version)

    if not json_output:
        from specify_cli import __version__

        show_banner()
        console.print(f"[cyan]Project recorded at:[/cyan] {escape(version or 'unknown')}")
        console.print(f"[cyan]This release:[/cyan]        {escape(__version__)}")
        console.print()

    baseline = None if dry_run or not _inside_work_tree(project_path) else capture_upgrade_baseline(project_path)
    dirty_before = _fingerprints(project_path, baseline)
    try:
        report = _converge(project_path, dry_run=dry_run, json_output=json_output)
    except (OSError, ValueError, AgentConfigError) as exc:
        message = (
            f"{UPGRADE_INCOMPLETE}: {exc}. The release was not recorded and nothing was committed; what the run had already "
            "changed is in your working tree. Fix the cause and run `spec-kitty upgrade` again."
        )
        if json_output:
            failure = _payload(success=False, dry_run=dry_run, version_before=version, version_after=version, error_code=UPGRADE_INCOMPLETE, errors=(message,))
            print(json.dumps(failure))
        else:
            console.print(f"Error: {message}", style="red", markup=False, highlight=False, soft_wrap=True)
        raise typer.Exit(1) from exc

    commit = (
        _CommitOutcome()
        if dry_run
        else _commit_changes(project_path, baseline, version_before=report.version_before, version_after=report.version_after, dirty_before=dirty_before)
    )
    if json_output:
        answer = _payload(
            success=not commit.errors,
            dry_run=dry_run,
            version_before=report.version_before,
            version_after=report.version_after,
            report=report,
            commit=commit,
            error_code=commit.error_code,
            errors=tuple(commit.errors),
        )
        print(json.dumps(answer))
    else:
        _render_human(report, commit, dry_run=dry_run)
    if commit.errors:
        # The project is upgraded, but the user's staged work was moved: never exit 0 over that (#4888).
        raise typer.Exit(1)


def upgrade(
    dry_run: bool = typer.Option(False, "--dry-run", help="Say what would change; write nothing and commit nothing"),
    force: bool = typer.Option(False, "--force", help="Accepted so existing scripts keep working; upgrade asks no question"),
    json_output: bool = typer.Option(False, "--json", help="Output the result as JSON"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Accepted so existing scripts keep working; the output is the same"),
    cli: bool = typer.Option(False, "--cli", help="Restrict to CLI guidance only; works outside any project"),
    project: bool = typer.Option(False, "--project", help="Restrict to the current project; an error outside a project"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Accepted so existing scripts keep working; upgrade asks no question"),
    no_nag: bool = typer.Option(False, "--no-nag", help="Suppress upgrade-nag output explicitly"),
    agent_check: bool = typer.Option(False, "--agent-check", help="Emit agent-host upgrade prompt JSON", hidden=True),
    agent_choice: str | None = typer.Option(None, "--agent-choice", help="Record an agent-host upgrade choice", hidden=True),
    agent_latest: str | None = typer.Option(None, "--agent-latest", help="Latest version for --agent-choice", hidden=True),
) -> None:
    """Bring a Spec Kitty project to this release, or show how to upgrade the CLI.

    Inside a project this runs the same step as ``spec-kitty init`` on an existing
    project, then commits the files it changed: ``.gitignore`` and ``.gitattributes``
    are brought to what a fresh ``init`` writes, generated skills and agent files are
    refreshed, files earlier releases generated and this one does not are removed where
    Spec Kitty can prove it wrote them, and the release is recorded in
    ``.kittify/metadata.yaml``. A file you edited is kept and named. When the run brings
    the project across from an earlier release, one notice says how many Missions that
    release created: they are kept as an archive, and nothing is changed in them. A second
    run finds nothing to change and makes no commit.

    Nothing is committed when the project is not in a git repository or when
    ``auto_commit`` is disabled; the changes stay in the working tree and the reason is
    printed. Files that had uncommitted changes before the run are never committed. When
    git refuses the commit, its reason and the files left uncommitted are printed.

    ``--cli`` shows how to upgrade the CLI itself and works outside a project; outside a
    project the bare command does the same. ``--cli`` and ``--project`` together exit 2.

    **Exit codes**:
      0  Done, nothing to do, or a completed ``--dry-run``
      1  A refusal with nothing changed: a project below the upgrade floor
         (UPGRADE_FLOOR_REFUSED), one that records no version, one recorded at a later
         release than this CLI, a worktree under ``.worktrees/`` (UPGRADE_IN_WORKTREE),
         a Mission branch (UPGRADE_ON_MISSION_BRANCH; the recovery is printed), a
         detached HEAD (UPGRADE_ON_DETACHED_HEAD); a step that could not finish
         (UPGRADE_INCOMPLETE: the release is not recorded and nothing is committed); or
         an upgrade whose commit could not put your staged changes back
         (SAFE_COMMIT_RECOVERY_FAILED: the message says where they are)
      2  ``--cli`` with ``--project``
      5  Project is too new for this CLI (not bypassable)
      6  Project metadata cannot be read

    See also: ``docs/guides/how-to/installation/install-and-upgrade.md``

    Examples:
        spec-kitty upgrade              # Bring the project to this release and commit
        spec-kitty upgrade --dry-run    # Say what would change
        spec-kitty upgrade --json       # Machine-readable result
        spec-kitty upgrade --cli        # Show the CLI upgrade hint, no project needed
    """
    del force, verbose, yes  # accepted and unused: the run asks nothing and has one level of detail
    _check_upgrade_intent_conflicts(json_output=json_output)
    _dispatch_agent_flags(agent_check=agent_check, agent_choice=agent_choice, agent_latest=agent_latest, json_output=json_output)
    if cli and project:
        console.print("[red]Error:[/red] --cli and --project are mutually exclusive.")
        console.print("[dim]Use --cli for CLI guidance only, or --project for the current project only.[/dim]")
        raise typer.Exit(2)
    if cli:
        _run_cli_mode(json_output=json_output, dry_run=dry_run, no_nag=no_nag)
        return  # _run_cli_mode always raises typer.Exit
    project_path = Path.cwd()
    # Outside a project: --project is an error, the bare command falls back to CLI guidance.
    _guard_project_or_fallback_to_cli(project_path, project=project, json_output=json_output, dry_run=dry_run, no_nag=no_nag)
    _run_project_mode(project_path, dry_run=dry_run, json_output=json_output)


__all__ = ["upgrade"]
