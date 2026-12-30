"""Deterministic mission-state repair helpers.

This module is the mutating counterpart to ``specify_cli.audit``.  The audit
package remains read-only; this module is only reached from
``doctor mission-state --fix``.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import logging
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from mission_runtime import MissionTopology

    from specify_cli.ownership.models import OwnershipManifest
    from specify_cli.status.dup_key_repair import ArtifactRepairPlan, DuplicateKeyFinding
    from specify_cli.status.wp_metadata import WPMetadata

from kernel.git import GitCommandError, status_entries
from kernel.locks import LockNotAcquired, SyncMachineFileLock, machine_file_lock
from specify_cli.context.mission_resolver import is_mission_dir, tracked_mission_paths
from specify_cli.core.atomic import atomic_write
from specify_cli.core.checkout_identity import (
    FailClosedRefusal,
    Intent,
    resolve_checkout_identity,
)
from specify_cli.core.paths import (
    WorkspaceRootNotFound,
    load_meta_fail_closed,
    resolve_canonical_root,
)
from specify_cli.mission_metadata import (
    _normalize_change_mode,
    load_meta_or_empty,
    validate_meta,
    write_meta,
)
from specify_cli.lanes.persistence import LANES_FILENAME
from specify_cli.meta_keys import MISSION_ID_KEY, MISSION_NUMBER_KEY
from specify_cli.status import ULID_PATTERN, mission_write_lock

logger = logging.getLogger(__name__)

MIGRATION_SCHEMA_VERSION = "1.0.0"

EVENTS_FILENAME = "status.events.jsonl"
STATUS_FILENAME = "status.json"
META_FILENAME = "meta.json"
# #4928: the mission-state repair audit trail (per-run manifest + verbatim
# quarantine of removed rows) lives at a git-TRACKED root so a repair record
# survives ``git clean``. The old home under ``.kittify/migrations/`` was
# gitignored by design (#2384: keep a repair from dirtying the tree / gating
# accept). That non-gating property is now preserved by classifying this root
# as self-bookkeeping churn (``coordination/coherence.py``), NOT by ignoring
# it — so the trail is both durable AND never blocks accept/merge.
MISSION_STATE_AUDIT_ROOT = Path(".kittify/mission-state-audit")

# ---------------------------------------------------------------------------
# Repair manifest file-classification policy (Mission 8, #930)
# ---------------------------------------------------------------------------

# Glob-style patterns describing which paths the repair walks and mutates.
_POLICY_TRACKED: tuple[str, ...] = (
    "kitty-specs/*/meta.json",
    ".kittify/mission-state-audit/*.json",
)
# Patterns the repair will repair only when present (no-op when absent).
_POLICY_OPTIONAL: tuple[str, ...] = ("kitty-specs/*/lanes.json",)
# Patterns the repair never touches.
_POLICY_IGNORED: tuple[str, ...] = (
    ".git/",
    ".worktrees/",
    "__pycache__/",
    "*.pyc",
)


def _build_policy() -> dict[str, list[str]]:
    """Return the manifest ``policy`` block with sorted, deterministic lists."""
    return {
        "tracked": sorted(_POLICY_TRACKED),
        "optional": sorted(_POLICY_OPTIONAL),
        "ignored": sorted(_POLICY_IGNORED),
    }


# ---------------------------------------------------------------------------
# Secret-scrub helper for repair manifest ``command_args`` (Mission 8, #930)
# ---------------------------------------------------------------------------

# Long-form CLI flags whose value can be a secret. The redaction logic
# accepts either ``--flag VALUE`` (two argv slots) or ``--flag=VALUE``
# (one argv slot). Matching is case-insensitive (compare via .lower()).
#
# NOTE: ``--client-id`` is intentionally NOT in this set. Client IDs are
# public identifiers (OAuth2 spec treats them as non-secret); the
# corresponding ``--client-secret`` belongs here instead.
_SECRET_FLAG_NAMES: frozenset[str] = frozenset(
    {
        "--token",
        "--auth",
        "--password",
        "--secret",
        "--api-key",
        "--bearer",
        # Expanded coverage (PR #1031 follow-up): real-world secret-flag
        # shapes that the original WP02 helper missed.
        "--access-token",
        "--refresh-token",
        "--id-token",
        "--client-secret",
        "--private-key",
        "--ssh-key",
        "--aws-secret-access-key",
        "--gh-token",
    }
)

# Regex set used to redact standalone argv items. Each pattern matches a
# string that is *probably* a secret on its own (i.e. without an explicit
# ``--flag`` carrier).
_GITHUB_TOKEN_RE = re.compile(r"^gh[pousr]_[A-Za-z0-9_]{34,}$")
_JWT_RE = re.compile(r"^[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}$")
_BEARER_RE = re.compile(r"^Bearer\s+\S{16,}$", re.IGNORECASE)

# Env-var-style argv item: ``NAME=VALUE`` where NAME is an UPPER_SNAKE
# identifier ending in a sensitive suffix (TOKEN / SECRET / KEY /
# PASSWORD / PASSPHRASE). Matches e.g. ``SPEC_KITTY_TOKEN=foo``,
# ``GITHUB_TOKEN=bar``, ``OPENAI_API_KEY=...``. The name is preserved
# so reviewers know what was passed; only the value is redacted.
_ENV_VAR_SECRET_RE = re.compile(r"^(?P<name>[A-Z][A-Z0-9_]*(?:TOKEN|SECRET|KEY|PASSWORD|PASSPHRASE))=(?P<value>.+)$")

_REDACTED = "<redacted>"


def _looks_like_slack_token(value: str) -> bool:
    """Return True for Slack token shapes without regex backtracking risk."""
    prefixes = ("xoxb-", "xoxp-", "xoxa-", "xoxr-", "xoxs-")
    if not value.startswith(prefixes):
        return False
    parts = value.split("-")
    if len(parts) < 3 or any(not part for part in parts):
        return False
    return all(all(ch.isalnum() for ch in part) for part in parts)


def _looks_like_authorization_header(value: str) -> bool:
    """Return True for ``Authorization: <value>`` headers in argv."""
    name, sep, remainder = value.partition(":")
    return sep == ":" and name.strip().lower() == "authorization" and bool(remainder.strip())


def _is_standalone_secret_item(value: str) -> bool:
    """Return True when *value* matches any standalone secret shape."""
    return (
        _GITHUB_TOKEN_RE.match(value) is not None
        or _looks_like_slack_token(value)
        or _JWT_RE.match(value) is not None
        or _looks_like_authorization_header(value)
        or _BEARER_RE.match(value) is not None
    )


def _scrub_secret_args(argv: Sequence[str]) -> list[str]:
    """Return a copy of *argv* with secret-bearing values replaced by ``<redacted>``.

    Behaviour (see Priivacy-ai/spec-kitty#930 and the PR #1031 follow-up):

    - For each sensitive long-form flag in ``_SECRET_FLAG_NAMES`` (matched
      case-insensitively), ``--flag VALUE`` becomes
      ``["--flag", "<redacted>"]`` and ``--flag=VALUE`` becomes
      ``"--flag=<redacted>"``. The flag name itself is preserved (in its
      original casing) so reviewers can still tell which option was passed.
    - Env-var-style argv items shaped like ``NAME=VALUE`` where NAME is an
      UPPER_SNAKE identifier ending in TOKEN / SECRET / KEY / PASSWORD /
      PASSPHRASE become ``"NAME=<redacted>"``. Non-secret env-style items
      like ``GITHUB_USERNAME=robert`` pass through unchanged.
    - Standalone argv items that match any pattern in
      ``_STANDALONE_SECRET_RES`` (GitHub tokens, Slack tokens, JWT-shaped
      strings, ``Authorization:`` headers, bare ``Bearer …`` tokens) are
      replaced wholesale.
    - Everything else passes through unchanged.

    The function is pure: same input list always returns an equal output
    list, with no side effects on logging or external state.
    """
    result: list[str] = []
    i = 0
    while i < len(argv):
        item = argv[i]
        # --flag=VALUE form (case-insensitive flag match)
        if "=" in item and item.startswith("--"):
            flag, _, _value = item.partition("=")
            if flag.lower() in _SECRET_FLAG_NAMES:
                result.append(f"{flag}={_REDACTED}")
                i += 1
                continue
        # --flag VALUE form (consumes the next argv slot)
        if item.startswith("--") and item.lower() in _SECRET_FLAG_NAMES and i + 1 < len(argv):
            result.append(item)
            result.append(_REDACTED)
            i += 2
            continue
        # Env-var-style ``NAME=VALUE`` with secret-shaped NAME
        env_match = _ENV_VAR_SECRET_RE.match(item)
        if env_match is not None:
            result.append(f"{env_match.group('name')}={_REDACTED}")
            i += 1
            continue
        # Standalone secret-shaped item
        if _is_standalone_secret_item(item):
            result.append(_REDACTED)
            i += 1
            continue
        result.append(item)
        i += 1
    return result


def _resolve_cli_version() -> str:
    """Return the installed ``spec-kitty-cli`` version, or ``"unknown"``."""
    try:
        return importlib.metadata.version("spec-kitty-cli")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


#: meta action: the Mission Type was taken from the definition recorded in the Mission.
MISSION_TYPE_FROM_RECORDED_DEFINITION_ACTION = "mission_type_from_recorded_definition"


#: What the repair tells the Operator about a Mission whose type no evidence establishes.
def mission_type_indeterminate_route(project_root: Path, mission: str = "<mission>") -> str:
    """The route for a Mission whose type no evidence establishes, with the record command the project accepts."""
    from specify_cli.core.governance_provider import record_command

    return (
        "its Mission Type cannot be determined: meta.json records no mission_type and no legacy `mission` field, "
        "and the Mission holds no readable recorded definition (mission-type/). It does not run until its type is known. "
        f"Record the definition it was planned under with `{record_command(project_root, mission, untyped=True)}`, "
        "or restore an unreadable mission-type/ from git; a later repair then takes the type from it"
    )


_MISSION_TYPE_EXEMPT = frozenset({"mission_type"})
META_LEGACY_ALIASES = frozenset({"feature_slug", "feature_number", "mission_key", "legacy_aggregate_id", "mission"})
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_MISSION_PREFIX_RE = re.compile(r"^(\d{3})-")
_MID8_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{8}$")


class MissionStateRepairError(RuntimeError):
    """Raised when mission-state repair cannot proceed safely."""


@dataclass(frozen=True)
class FileChange:
    """Digest evidence for a file touched by the repair."""

    path: str
    old_sha256: str | None
    new_sha256: str | None
    old_size: int | None
    new_size: int | None

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "old_sha256": self.old_sha256,
            "new_sha256": self.new_sha256,
            "old_size": self.old_size,
            "new_size": self.new_size,
        }


@dataclass
class MissionRepairResult:
    """Repair result for a single mission directory."""

    mission_slug: str
    mission_id: str | None
    status: Literal["updated", "unchanged", "error"]
    file_changes: list[FileChange] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
    meta_actions: list[str] = field(default_factory=list)
    # Afterimage R1: no evidence establishes the Mission's type; it was left untyped
    # (see mission_type_indeterminate_route).
    mission_type_indeterminate: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "mission_slug": self.mission_slug,
            "mission_id": self.mission_id,
            "status": self.status,
            "file_changes": [change.to_dict() for change in self.file_changes],
            "validation_errors": list(self.validation_errors),
            "meta_actions": list(self.meta_actions),
            "mission_type_indeterminate": self.mission_type_indeterminate,
        }


@dataclass
class RepairReport:
    """Top-level repair manifest.

    Mission 8 (Priivacy-ai/spec-kitty#930) added the ``cli_version``,
    ``command_args``, ``generated_ids``, and ``policy`` fields so a
    reviewer can explain a migration commit from the manifest alone.
    """

    run_id: str
    repo_head: str | None
    target_missions: list[str]
    manifest_path: str
    missions: list[MissionRepairResult]
    schema_version: str = MIGRATION_SCHEMA_VERSION
    cli_version: str = "unknown"
    command_args: list[str] = field(default_factory=list)
    generated_ids: list[str] = field(default_factory=list)
    policy: dict[str, list[str]] = field(default_factory=dict)
    # #5812: ``kitty-specs/`` children that are not Missions (only untracked or
    # gitignored residue). Reported, never repaired; non-blocking.
    residue_directories: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "repo_head": self.repo_head,
            "target_missions": list(self.target_missions),
            "manifest_path": self.manifest_path,
            "cli_version": self.cli_version,
            "command_args": list(self.command_args),
            "generated_ids": list(self.generated_ids),
            "policy": {key: list(value) for key, value in self.policy.items()},
            "summary": {
                "missions_total": len(self.missions),
                "missions_updated": sum(1 for m in self.missions if m.status == "updated"),
                "missions_unchanged": sum(1 for m in self.missions if m.status == "unchanged"),
                "missions_error": sum(1 for m in self.missions if m.status == "error"),
            },
            "residue_directories": list(self.residue_directories),
            "missions": [mission.to_dict() for mission in self.missions],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"


def deterministic_ulid(seed: bytes | str) -> str:
    """Return a deterministic 26-char Crockford identifier from *seed*."""
    raw = seed.encode("utf-8") if isinstance(seed, str) else seed
    value = int.from_bytes(hashlib.sha256(raw).digest()[:16], "big")  # noqa: TID251 - production raw SHA-256 owner
    chars: list[str] = []
    for _ in range(26):
        chars.append(_CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def _anchor_repair_root(repo_root: Path, *, scan_root: Path | None) -> Path:
    """Re-anchor the invocation root to the canonical PRIMARY main-checkout.

    ``doctor mission-state --fix`` is a repo-level canonicalization whose write
    target is the *primary* checkout's ``kitty-specs/<slug>`` — the durable
    per-mission status home for flattened / merged missions (those carrying no
    live ``coordination_branch``). When the CLI is invoked from inside a
    worktree (a coordination or lane worktree), the raw invocation root points
    at that worktree, so the repair would land there instead: it (a) leaves the
    primary Mission unrepaired,
    and (b) writes uncommitted changes into a possibly-stale coordination
    worktree — both symptoms of issue #2320.

    Route through the single canonical worktree-pointer parser
    (:func:`specify_cli.core.paths.resolve_canonical_root`) so repair always
    operates on the primary checkout regardless of CWD.

    ``scan_root`` (``--fixture-dir`` / packaged-fixtures mode) is a deliberate
    override that points discovery at an arbitrary directory tree; re-anchoring
    would drag the manifest root onto an enclosing real repo, so in
    that mode the resolved input is honored verbatim. When no enclosing git repo
    is found (ad-hoc test fixtures outside a git tree) the resolved input is also
    returned unchanged, preserving the prior no-git behavior.
    """
    if scan_root is not None:
        return repo_root.resolve()
    try:
        canonical: Path = resolve_canonical_root(repo_root)
    except WorkspaceRootNotFound:
        return repo_root.resolve()
    return canonical


# ---------------------------------------------------------------------------
# Checkout-identity reconciliation (WP04, FR-004; #3051/#3541)
#
# ``_anchor_repair_root`` above **deliberately** keeps the #2320 primary
# status-home: a ``--fix`` write always lands on the primary checkout's
# ``kitty-specs/<slug>`` regardless of CWD. That canonicalization is correct —
# but when it is triggered from a *foreign* lane worktree it must not happen
# **silently**. The squad surfaced the tension (#3129/#3051): the same
# collapse-to-primary is both the deliberate #2320 anchor AND, when unannounced,
# a defect. Resolution: preserve the primary target, add checkout-identity
# awareness so a foreign-lane ``--fix`` fails closed, and an ``--audit`` reports
# the honest invoking-checkout-vs-primary disagreement rather than a false-green
# produced by reading the redirected primary path at both ends.
# ---------------------------------------------------------------------------


class MissionStateWriteRefused(MissionStateRepairError):
    """Fail-closed refusal of a foreign-lane ``--fix`` canonicalization.

    Carries the WP01 :class:`FailClosedRefusal` value object (the single
    write-refusal seam). ``str(exc)`` is ``refusal.message()``, which names the
    primary ``canonical_target`` verbatim, so the operator sees exactly which
    checkout the invocation declined to canonicalize.
    """

    def __init__(self, refusal: FailClosedRefusal) -> None:
        super().__init__(refusal.message())
        self.refusal = refusal


def enforce_primary_write_ownership(cwd: Path, resolved_root: Path) -> None:
    """Fail closed when a foreign lane would silently canonicalize the primary.

    ``resolved_root`` is the already-re-anchored ``--fix`` write target (the
    #2320 primary). Consulting the WP01 guard with :data:`Intent.WRITE`:

    * When the guard's ``canonical_target`` differs from ``resolved_root`` the
      invocation is writing to a checkout it owns (or to an explicitly supplied
      root that is *not* this invocation's re-anchored primary) — proceed
      silently. This keeps owner ``--fix`` and explicit ``repo_root=`` callers
      (tests, fixtures) unaffected.
    * When ``canonical_target == resolved_root`` **and** the invoking checkout
      does not own it (a foreign lane worktree pointing at that primary), raise
      :class:`MissionStateWriteRefused` naming the primary — never a silent
      canonicalization.

    An owner invocation (``cwd`` *is* the primary) has ``is_owner`` true, so
    :meth:`CheckoutIdentity.write_refusal` returns ``None`` and this is a no-op.
    """
    identity = resolve_checkout_identity(cwd, Intent.WRITE)
    if identity.canonical_target != resolved_root:
        return
    refusal = identity.write_refusal()
    if refusal is not None:
        raise MissionStateWriteRefused(refusal)


@dataclass(frozen=True)
class CheckoutDisagreement:
    """One honest invoking-checkout-vs-primary mission-state mismatch.

    ``invoking_sha256`` / ``primary_sha256`` are the SHA-256 of the artifact in
    the invoking checkout and the primary respectively; ``None`` means the
    artifact is absent on that side. A row exists only when the two differ, so a
    populated list is exactly the disagreement an ``--audit`` from a foreign lane
    must surface instead of a false-green.
    """

    mission_slug: str
    artifact: str
    invoking_sha256: str | None
    primary_sha256: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "mission_slug": self.mission_slug,
            "artifact": self.artifact,
            "invoking_sha256": self.invoking_sha256,
            "primary_sha256": self.primary_sha256,
        }


_DISAGREEMENT_ARTIFACTS: tuple[str, ...] = (STATUS_FILENAME, EVENTS_FILENAME)


def _artifact_sha256(path: Path) -> str | None:
    """SHA-256 of ``path``'s bytes, or ``None`` when it is absent/unreadable."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return hashlib.sha256(data).hexdigest()  # noqa: TID251 - content-identity checksum only


def _compare_checkout_mission_state(invoking_root: Path, primary_root: Path, *, mission: str | None) -> list[CheckoutDisagreement]:
    """Return the honest per-artifact mismatches between two checkouts.

    Compares ``kitty-specs/<slug>/status.json`` and ``status.events.jsonl`` in
    the invoking checkout against the primary. A disagreement is recorded when
    the two sides' content SHA differs (including one side being absent).
    """
    invoking_specs = invoking_root / "kitty-specs"
    primary_specs = primary_root / "kitty-specs"
    slugs: set[str] = set()
    for specs_root in (invoking_specs, primary_specs):
        if specs_root.is_dir():
            slugs.update(p.name for p in specs_root.iterdir() if p.is_dir())
    if mission is not None:
        slugs &= {mission}

    disagreements: list[CheckoutDisagreement] = []
    for slug in sorted(slugs):
        for artifact in _DISAGREEMENT_ARTIFACTS:
            invoking_sha = _artifact_sha256(invoking_specs / slug / artifact)
            primary_sha = _artifact_sha256(primary_specs / slug / artifact)
            if invoking_sha != primary_sha:
                disagreements.append(
                    CheckoutDisagreement(
                        mission_slug=slug,
                        artifact=artifact,
                        invoking_sha256=invoking_sha,
                        primary_sha256=primary_sha,
                    )
                )
    return disagreements


def audit_invocation_disagreement(cwd: Path, resolved_root: Path, *, mission: str | None = None) -> list[CheckoutDisagreement]:
    """Report the invoking-checkout-vs-primary disagreement for ``--audit``.

    The false-green this removes: from a foreign lane the audit root is
    re-anchored to the primary, so the engine reads the primary at *both* ends
    and reports agreement. Here the invoking checkout is resolved **directly**
    from its own ``.git`` via the WP01 guard (:data:`Intent.PRIMARY_READ`, which
    never flips the target) and its own mission state is compared against the
    primary ``resolved_root``.

    Returns ``[]`` when the invoking checkout *is* the primary (``resolved_root``
    == ``invoking_root``) or when ``resolved_root`` is not this invocation's
    re-anchored primary (explicit-root / fixture callers) — there is no
    cross-checkout read to disagree about in those cases.
    """
    identity = resolve_checkout_identity(cwd, Intent.PRIMARY_READ)
    if identity.invoking_root == resolved_root:
        return []
    if identity.canonical_target != resolved_root:
        return []
    return _compare_checkout_mission_state(identity.invoking_root, resolved_root, mission=mission)


def repair_repo(
    repo_root: Path,
    *,
    scan_root: Path | None = None,
    mission: str | None = None,
    manifest_path: Path | None = None,
    allow_dirty: bool = False,
) -> RepairReport:
    """Canonicalize historical mission state on disk and write a manifest."""
    resolved_repo_root = _anchor_repair_root(repo_root, scan_root=scan_root)
    # Self-protecting guard (#3567 landing-pass coherence fold): every caller of
    # ``repair_repo`` -- including the CLI shell's ``_refuse_foreign_lane_fix`` (an
    # earlier, formatted duplicate of this same check) -- must fail
    # closed on a foreign-lane invocation instead of silently canonicalizing the
    # primary. No-ops for owner invocations and explicit-root-from-non-lane-cwd
    # callers (tests/fixtures); see ``enforce_primary_write_ownership``.
    enforce_primary_write_ownership(Path.cwd(), resolved_repo_root)
    mission_dirs, residue_dirs = _select_mission_dirs(resolved_repo_root, scan_root=scan_root, mission=mission)
    if not mission_dirs:
        raise MissionStateRepairError("No mission directories found to repair.")

    run_id = _compute_run_id(resolved_repo_root, mission_dirs)
    manifest_rel = manifest_path or MISSION_STATE_AUDIT_ROOT / f"{run_id}.json"
    manifest_abs = _resolve_repo_relative(resolved_repo_root, manifest_rel)
    # #4928/FR-009: the audit root is the repair's own OUTPUT, now git-tracked.
    # It must NOT be in the dirty-path safety set — otherwise a prior run's
    # uncommitted trail makes the next --fix refuse (self-block). Only the
    # mission dirs (repair INPUTS) are safety-checked.
    relevant_paths = [_repo_relpath(resolved_repo_root, path) for path in mission_dirs]

    _assert_git_safe(resolved_repo_root, relevant_paths, allow_dirty=allow_dirty)
    with _git_lock(resolved_repo_root):
        results: list[MissionRepairResult] = []
        # Mission 8 (#930): collect every deterministic ID minted during
        # the run so the manifest can list them all under ``generated_ids``.
        generated_ids: list[str] = [run_id]
        for mission_dir in mission_dirs:
            results.append(
                _repair_mission(
                    resolved_repo_root,
                    mission_dir,
                    generated_ids=generated_ids,
                )
            )

        # Mission 8 (#930): scrub argv before persisting it into the manifest.
        try:
            raw_args = list(sys.argv[1:])
        except Exception:  # pragma: no cover - defensive
            raw_args = []
        command_args = _scrub_secret_args(raw_args)

        report = RepairReport(
            run_id=run_id,
            repo_head=_git_head(resolved_repo_root),
            target_missions=[p.name for p in mission_dirs],
            manifest_path=_repo_relpath(resolved_repo_root, manifest_abs),
            missions=results,
            cli_version=_resolve_cli_version(),
            command_args=command_args,
            generated_ids=sorted(set(generated_ids)),
            policy=_build_policy(),
            residue_directories=[p.name for p in residue_dirs],
        )
        atomic_write(manifest_abs, report.to_json(), mkdir=True)
        return report


# ---------------------------------------------------------------------------
# Duplicate-key artifact repair (FR-008, #3372)
#
# Legacy dual-key ``review_feedback`` artifacts (an empty ``''`` write followed
# by a real ``review-cycle://`` pointer) are invalid YAML that fails closed at
# the frontmatter boundary and trips an upgrade. This heals them BEFORE upgrade,
# reusing this module's ADR 2026-05-10-1 repair framework (git-safety preflight,
# run lock, ``atomic_write``, ``FileChange`` / ``RepairReport`` evidence). The
# detector is the raw-text scanner in ``specify_cli.status.dup_key_repair`` (the
# boundary cannot parse a dup-key file to detect it).
# ---------------------------------------------------------------------------

_DUP_KEY_MANIFEST_PREFIX = "dup-key-"
_DUP_KEY_POLICY_TRACKED: tuple[str, ...] = ("kitty-specs/**/*.md",)


def _build_dup_key_policy() -> dict[str, list[str]]:
    """Return the dup-key repair manifest ``policy`` block (deterministic)."""
    return {
        "tracked": sorted(_DUP_KEY_POLICY_TRACKED),
        "optional": [],
        "ignored": sorted(_POLICY_IGNORED),
    }


def _dup_key_scan_dir(resolved_repo_root: Path, scan_root: Path | None) -> Path:
    """Resolve the directory tree scanned for dual-key artifacts."""
    return (scan_root or resolved_repo_root / "kitty-specs").resolve()


def _plan_duplicate_key_batch(
    findings: Sequence[DuplicateKeyFinding],
) -> list[ArtifactRepairPlan]:
    """Plan + validate EVERY affected artifact before any write (NFR-004).

    One un-repairable artifact raises ``DuplicateKeyRepairError`` here, before
    the caller has mutated a single file — the batch-atomic abort.
    """
    from specify_cli.status import plan_artifact_repair

    plans: list[ArtifactRepairPlan] = []
    seen: set[Path] = set()
    for finding in findings:
        if finding.path in seen:
            continue
        seen.add(finding.path)
        plan = plan_artifact_repair(finding.path, finding.path.read_text(encoding="utf-8"))
        if plan is not None:
            plans.append(plan)
    return plans


def _dup_key_mission_slug(scan_dir: Path, path: Path) -> str:
    """Best-effort mission slug for report grouping (first path segment)."""
    try:
        rel = path.resolve().relative_to(scan_dir)
    except ValueError:
        return path.parent.name
    return rel.parts[0] if len(rel.parts) > 1 else path.name


def _compute_dup_key_run_id(repo_root: Path, plans: Sequence[ArtifactRepairPlan]) -> str:
    """Deterministic run id derived from the repaired-content set."""
    payload = "spec-kitty:dup-key-repair:v1\n"
    for plan in sorted(plans, key=lambda item: str(item.path)):
        payload += _repo_relpath(repo_root, plan.path) + "\0" + plan.repaired_text + "\0"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]  # noqa: TID251 - production raw SHA-256 owner


def _write_duplicate_key_plans(repo_root: Path, plans: Sequence[ArtifactRepairPlan]) -> list[FileChange]:
    """Write every validated plan atomically, returning digest evidence."""
    changes: list[FileChange] = []
    for plan in plans:
        before = _file_fingerprint(plan.path)
        atomic_write(plan.path, plan.repaired_text)
        after = _file_fingerprint(plan.path)
        if before != after:
            changes.append(_file_change(repo_root, plan.path, before, after))
    return changes


def _safe_argv() -> list[str]:
    try:
        return list(sys.argv[1:])
    except Exception:  # pragma: no cover - defensive
        return []


def _build_dup_key_report(
    repo_root: Path,
    scan_dir: Path,
    run_id: str,
    plans: Sequence[ArtifactRepairPlan],
    file_changes: Sequence[FileChange],
    manifest_abs: Path,
) -> RepairReport:
    """Assemble the shared :class:`RepairReport` grouped by mission slug."""
    changes_by_path = {change.path: change for change in file_changes}
    grouped: dict[str, MissionRepairResult] = {}
    for plan in plans:
        slug = _dup_key_mission_slug(scan_dir, plan.path)
        result = grouped.setdefault(
            slug,
            MissionRepairResult(mission_slug=slug, mission_id=None, status="unchanged"),
        )
        change = changes_by_path.get(_repo_relpath(repo_root, plan.path))
        if change is not None:
            result.file_changes.append(change)
            result.status = "updated"
    return RepairReport(
        run_id=run_id,
        repo_head=_git_head(repo_root),
        target_missions=sorted(grouped),
        manifest_path=_repo_relpath(repo_root, manifest_abs),
        missions=[grouped[slug] for slug in sorted(grouped)],
        cli_version=_resolve_cli_version(),
        command_args=_scrub_secret_args(_safe_argv()),
        generated_ids=[run_id],
        policy=_build_dup_key_policy(),
    )


def repair_duplicate_key_artifacts(
    repo_root: Path,
    *,
    scan_root: Path | None = None,
    manifest_path: Path | None = None,
    allow_dirty: bool = False,
) -> RepairReport:
    """Heal legacy dual-key ``review_feedback`` artifacts (FR-008, #3372).

    BATCH-ATOMIC (NFR-004): every artifact's repair is planned and validated
    before ANY file is written; a single un-repairable artifact raises
    ``DuplicateKeyRepairError`` and the corpus is left untouched. NON-DESTRUCTIVE
    (NFR-002): the keep-last-non-empty policy preserves the recorded pointer.
    Opt-in — reached only from ``doctor mission-state --fix`` (``doctor`` itself
    is unconditionally SAFE).
    """
    from specify_cli.status import detect_duplicate_key_artifacts

    resolved_repo_root = _anchor_repair_root(repo_root, scan_root=scan_root)
    scan_dir = _dup_key_scan_dir(resolved_repo_root, scan_root)

    # Detect + plan + validate the entire batch BEFORE taking the lock or
    # writing anything (NFR-004 batch-atomicity). Any un-repairable artifact
    # raises out of the planner here, so nothing on disk is touched.
    plans = _plan_duplicate_key_batch(detect_duplicate_key_artifacts(scan_dir))
    run_id = _compute_dup_key_run_id(resolved_repo_root, plans)
    manifest_rel = manifest_path or MISSION_STATE_AUDIT_ROOT / f"{_DUP_KEY_MANIFEST_PREFIX}{run_id}.json"
    manifest_abs = _resolve_repo_relative(resolved_repo_root, manifest_rel)

    rel_paths = [_repo_relpath(resolved_repo_root, plan.path) for plan in plans]
    # #4928/FR-009: drop the audit root (repair output) from the dirty-path
    # check set (see repair_repo). Only the plan targets (inputs) are checked.
    _assert_git_safe(resolved_repo_root, rel_paths, allow_dirty=allow_dirty)
    with _git_lock(resolved_repo_root):
        file_changes = _write_duplicate_key_plans(resolved_repo_root, plans)
        report = _build_dup_key_report(resolved_repo_root, scan_dir, run_id, plans, file_changes, manifest_abs)
        if file_changes:
            atomic_write(manifest_abs, report.to_json(), mkdir=True)
        return report


# ---------------------------------------------------------------------------
# Canonical-state RECOVERY: lanes.json rebuild (#4758, WP03)
#
# ``doctor mission-state --fix`` is the one documented recovery action for
# the #4758 wedge (execution has begun but ``lanes.json`` is absent -- see
# ``specify_cli.lanes.persistence.is_execution_wedged``, the single shared
# predicate this repair reuses rather than re-deriving). ``agent mission
# repair`` is NOT this home: its ``shas is None`` early return short-circuits
# every non-coordinated topology, which is exactly where the wedge lives.
# This block reuses WP01's pure ``compute_and_write_lanes`` core -- no
# fourth authority (C-001/C-002) -- and never rewrites an existing
# ``lanes.json`` (#3311).
# ---------------------------------------------------------------------------

LANES_REBUILT_ACTION = "lanes_rebuilt_from_event_log"
#: #7210: reported beside :data:`LANES_REBUILT_ACTION` when no planning base could be derived from
#: git, so the rebuilt ``lanes.json`` records the live target tip (an empty evidence window for work
#: already committed there).
LANES_REBUILT_WITH_TARGET_TIP_ACTION = "lanes_rebuilt_pin_is_target_tip"
#: #7297 item 6: reported beside :data:`LANES_REBUILT_ACTION` when no planning base could be derived
#: AND the tip could not be captured, so the rebuilt ``lanes.json`` records no pin at all.
LANES_REBUILT_PIN_UNSET_ACTION = "lanes_rebuilt_pin_unset"
LANES_REBUILD_SKIPPED_NO_WP_FILES_ACTION = "lanes_rebuild_skipped_no_wp_files"
LANES_REBUILD_SKIPPED_NO_OWNED_FILES_ACTION = "lanes_rebuild_skipped_no_owned_files"
# #5100 IC-02 / T012: the rebuild refused because the mission is stamped
# ``topology=single_branch`` but its lanes.json (or the event log this
# rebuild would derive one from) has a code lane -- Invariant T-1's
# violation. Reported as a FINDING (this action string), never a crash: the
# remedy is the re-stamp migration/CLI, not this repair.
LANES_REBUILD_SKIPPED_TOPOLOGY_UNMIGRATED_ACTION = "lanes_rebuild_skipped_topology_unmigrated"


def _execution_has_begun(mission_dir: Path) -> bool:
    """Whether any work package ever moved past ``planned`` (:func:`any_work_package_left_planned`).

    A Mission the services hold no ledger for has not begun; every other refused read raises, so the
    Mission is reported as an error instead of being read as healthy.
    """
    from specify_cli.lanes.persistence import any_work_package_left_planned
    from specify_cli.status import CoreReadCode, StatusReadRefused, read_event_stream

    try:
        transitions = read_event_stream(mission_dir).transitions
    except StatusReadRefused as refusal:
        if refusal.code is not CoreReadCode.LEDGER_NOT_FOUND:
            raise
        return False
    began: bool = any_work_package_left_planned(transitions)
    return began


def _gather_wp_frontmatter_for_lanes_rebuild(
    tasks_dir: Path,
) -> tuple[dict[str, WPMetadata], dict[str, str]]:
    """Read every WP file's frontmatter + body from *tasks_dir* (#4758, WP03).

    Mirrors ``tasks_finalize._gather_wp_frontmatter_and_bodies``'s WP
    discovery (``tasks_dir.glob("WP*.md")``, unreadable files skipped) --
    that helper is nested inside its own module's command-phase function
    specifically so it stays outside the module's compat-surface census
    (see that module's docstring) and cannot be imported from here.
    """
    from specify_cli.cli.commands.agent.tasks_finalize_validation import (
        _is_wp_id,
        _wp_id_from_file,
    )
    from specify_cli.status import WPMetadata as _WPMetadata
    from specify_cli.status import read_wp_frontmatter

    frontmatters: dict[str, _WPMetadata] = {}
    bodies: dict[str, str] = {}
    if not tasks_dir.is_dir():
        return frontmatters, bodies
    for wp_file in sorted(tasks_dir.glob("WP*.md")):
        wp_id = _wp_id_from_file(wp_file)
        if not _is_wp_id(wp_id):
            continue
        try:
            meta, body = read_wp_frontmatter(wp_file)
        except Exception as exc:  # noqa: BLE001 - degrade, don't block repair
            logger.debug("Skipping unreadable WP frontmatter for lanes rebuild: %s (%s)", wp_file, exc)
            continue
        frontmatters[wp_id] = meta
        bodies[wp_id] = body
    return frontmatters, bodies


def _rebuild_lanes_if_wedged(
    repo_root: Path,
    mission_dir: Path,
    *,
    mission_slug: str,
    mission_id: str | None,
    target_branch: str,
    meta: Mapping[str, Any],
) -> tuple[str, ...]:
    """Rebuild ``lanes.json`` from the task files when the #4758 wedge holds.

    Three outcomes, mirroring ``tasks_finalize._finalize_lanes``'s own
    three-outcome shape:

    1. ``lanes.json`` already exists -- the #3311 guard: never rewrite
       existing lanes. Silent no-op (returns ``()``).
    2. ``lanes.json`` absent but the shared wedge predicate
       (:func:`specify_cli.lanes.persistence.is_execution_wedged`) does
       NOT hold (a fresh/never-finalized mission, or execution genuinely
       has not begun) -- also nothing to repair here. Silent no-op.
    3. ``lanes.json`` absent AND the mission is wedged -- rebuild it via
       WP01's pure :func:`~specify_cli.lanes.compute_and_persist.compute_and_write_lanes`
       core. ``planning_commit_sha`` is the base ``finalize-tasks`` derives for a
       pin-less ``lanes.json`` (#7210): the target-branch commit before the
       Mission's ``tasks/WP*.md`` first appeared on its first-parent line
       (:func:`_rebuilt_planning_commit`). When none can be derived it falls back
       to the live ``target_branch`` tip (best-effort, ``None`` only on a git
       failure) and reports :data:`LANES_REBUILT_WITH_TARGET_TIP_ACTION` too. A recorded ``None`` is NOT universally
       tolerated by downstream consumers: ``tasks_move_task.py``'s
       ``_mt_resolve_owned_review_base`` hard-raises
       ``OWNED_REVIEW_BASE_INVALID`` when ``lanes.json`` has no
       ``planning_commit_sha``, which would otherwise strand a recovered
       mission reviewed via ``--owned-checkout``. Recording the captured
       tip here is what makes the recovered mission's rebuilt manifest
       admit that review path too.

       When no WP declares ownership (``owned_files``/``execution_mode``)
       -- an ownerless mission -- there is nothing meaningful to
       lane-compute; this is reported via a distinct skip action rather
       than silently doing nothing, so an operator can tell "nothing to
       rebuild" apart from "already healthy".

    Raises:
        MissionStateRepairError: the mission IS wedged and the rebuild
            cannot proceed safely (a literal-path ``owned_files`` entry
            matches zero files). No ``lanes.json`` is written -- this is
            the fail-closed path: never a partial rebuild that masks a
            corrupt/inconsistent WP ownership declaration.
    """
    from mission_runtime import MissionTopology

    from specify_cli.lanes.persistence import is_execution_wedged, lanes_json_lock, read_lanes_json
    from specify_cli.migration.backfill_topology import topology_from_meta
    from specify_cli.ownership.frontmatter_source import (
        InMemoryFrontmatterSource,
        resolve_wp_manifests,
    )

    if read_lanes_json(mission_dir) is not None:
        return ()  # #3311 guard -- never rewrite existing lanes.
    # Derived from the ALREADY-loaded `meta` (#5100 M3), see the note below.
    topology = topology_from_meta(meta, mission_dir)
    if topology is not MissionTopology.LANES:
        # Only a ``lanes`` Mission is expected to carry ``lanes.json`` in this
        # checkout: a coordination Mission keeps it on the coordination branch
        # and a ``single_branch`` Mission has no lanes. Recreating it for them
        # dirtied healthy history and drove the fail-closed lane-glob errors on
        # historical Missions (#5811).
        return ()

    if not is_execution_wedged(execution_has_begun=_execution_has_begun(mission_dir), lanes_present=False):
        return ()

    wp_frontmatters, wp_bodies = _gather_wp_frontmatter_for_lanes_rebuild(mission_dir / "tasks")
    if not wp_frontmatters:
        return (LANES_REBUILD_SKIPPED_NO_WP_FILES_ACTION,)

    wp_manifests = resolve_wp_manifests(InMemoryFrontmatterSource(wp_frontmatters))
    if not wp_manifests:
        return (LANES_REBUILD_SKIPPED_NO_OWNED_FILES_ACTION,)

    # #5974: the cheap checks above stay unlocked. On the rebuild path alone, the "still absent"
    # re-check and the write are ONE ``lanes_json_lock`` hold, so a manifest another process
    # created since the first check is never overwritten. The caller runs outside any Mission hold.
    with lanes_json_lock(mission_dir):
        if read_lanes_json(mission_dir) is not None:
            return ()  # #3311 guard, re-checked under the lock.
        return _write_rebuilt_lanes(
            repo_root,
            mission_dir,
            mission_slug=mission_slug,
            mission_id=mission_id,
            target_branch=target_branch,
            meta=meta,
            topology=topology,
            wp_frontmatters=wp_frontmatters,
            wp_bodies=wp_bodies,
            wp_manifests=wp_manifests,
        )


def _write_rebuilt_lanes(
    repo_root: Path,
    mission_dir: Path,
    *,
    mission_slug: str,
    mission_id: str | None,
    target_branch: str,
    meta: Mapping[str, Any],
    topology: MissionTopology,
    wp_frontmatters: dict[str, WPMetadata],
    wp_bodies: dict[str, str],
    wp_manifests: dict[str, OwnershipManifest],
) -> tuple[str, ...]:
    """Compute and write the rebuilt ``lanes.json``; the caller holds ``lanes_json_lock`` (#5974).

    Returns the actions recorded for the outcome (see :func:`_rebuild_lanes_if_wedged`):
    :data:`LANES_REBUILT_WITH_TARGET_TIP_ACTION` follows :data:`LANES_REBUILT_ACTION` when no
    planning base could be derived and the live target tip was recorded instead (#7210).
    """
    from mission_runtime import TopologyManifestMismatch

    from specify_cli.lanes.compute_and_persist import (
        LaneGlobValidationError,
        compute_and_write_lanes,
    )

    wp_dependencies = {wp_id: list(fm.dependencies) for wp_id, fm in wp_frontmatters.items()}
    planning_commit_sha, derived = _rebuilt_planning_commit(repo_root, mission_slug, target_branch, meta=meta)
    # #5100 M3 (review cycle-1 nit 3, extended for consistency across all
    # three callers): derived from the ALREADY-loaded `meta` this repair's
    # canonicalization already produced (`_canonicalize_meta`, tolerant by
    # construction), never a second, stricter meta.json read. Read-only
    # (C-003): the fail-closed writer check now lives inside
    # compute_and_write_lanes itself (WP05); this caller's own "lanes.json
    # absent" precondition (checked above) means it can only ever reach this
    # call with `previous_lanes is None`, so that check is a structural
    # no-op here -- the `except TopologyManifestMismatch` below is retained
    # as a defensive, never-triggered-in-practice safety net.
    raw_mission_branch = meta.get("mission_branch")
    resolved_mission_branch = raw_mission_branch if isinstance(raw_mission_branch, str) else None

    try:
        compute_and_write_lanes(
            mission_dir,
            repo_root,
            mission_slug,
            wp_manifests,
            wp_dependencies,
            wp_frontmatters,
            wp_bodies,
            target_branch,
            planning_commit_sha=planning_commit_sha,
            mission_id=mission_id,
            topology=topology,
            mission_branch=resolved_mission_branch,
            planning_commit_derived=derived,
        )
    except LaneGlobValidationError as exc:
        raise MissionStateRepairError(
            f"Cannot rebuild lanes.json for mission {mission_slug!r}: literal-path "
            "owned_files entries match zero files in the repository "
            f"({'; '.join(exc.result.errors)}). Fix the paths in the WP frontmatter, "
            "then re-run 'spec-kitty doctor mission-state --fix'."
        ) from exc
    except TopologyManifestMismatch:
        # #5100 T012: a violation of Invariant T-1 (data-model.md) is a
        # FINDING, not a crash -- this repair is not the remedy (the re-stamp
        # migration / CLI is), so it reports and returns cleanly rather than
        # letting the typed mismatch propagate as an unhandled repair error.
        return (LANES_REBUILD_SKIPPED_TOPOLOGY_UNMIGRATED_ACTION,)
    if derived:
        return (LANES_REBUILT_ACTION,)
    if planning_commit_sha is None:
        return (LANES_REBUILT_ACTION, LANES_REBUILT_PIN_UNSET_ACTION)
    return (LANES_REBUILT_ACTION, LANES_REBUILT_WITH_TARGET_TIP_ACTION)


def _rebuilt_planning_commit(repo_root: Path, mission_slug: str, target_branch: str, *, meta: Mapping[str, Any] | None = None) -> tuple[str | None, bool]:
    """The planning commit a rebuilt ``lanes.json`` records, and whether it was derived (#7210).

    The same base ``finalize-tasks`` derives for a pin-less ``lanes.json``
    (:func:`specify_cli.lanes.planning_base.resolve_finalize_planning_base`), on the same branch
    line: a ``single_branch`` Mission's mission branch, where its tasks live (#7297 item 2,
    :func:`specify_cli.lanes.planning_base.pin_branch_line`). When none can be derived, today's
    behaviour stands: that line's live tip (``None`` only on a git failure).
    """
    from specify_cli.core.vcs.git import capture_branch_tip
    from specify_cli.lanes.planning_base import pin_branch_line, resolve_finalize_planning_base

    pin_line = pin_branch_line(meta or {}, target_branch)
    derived = resolve_finalize_planning_base(repo_root, pin_line, mission_slug)
    if derived is not None:
        return derived, True
    tip: str | None = capture_branch_tip(repo_root, pin_line)
    return tip, False


@dataclass
class _RepairState:
    """Mutable accumulator threaded through the ``_repair_mission`` phases.

    Holds everything the final (or error-path) :class:`MissionRepairResult`
    reports, so a later phase that raises still reports what earlier phases
    already changed on disk (report-fidelity, #4780).
    """

    mission_slug: str
    mission_id: str | None = None
    file_changes: list[FileChange] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
    meta_actions: tuple[str, ...] = ()
    # Afterimage R1: no evidence establishes the Mission's type; it was left untyped.
    mission_type_indeterminate: bool = False

    def record_change(self, repo_root: Path, path: Path, before: tuple[str | None, int | None]) -> None:
        """Append a :class:`FileChange` when *path*'s fingerprint moved off *before*."""
        after = _file_fingerprint(path)
        if before != after:
            self.file_changes.append(_file_change(repo_root, path, before, after))

    def result(self, status: Literal["updated", "unchanged", "error"] | None = None) -> MissionRepairResult:
        if status is None:
            status = "updated" if self.file_changes else "unchanged"
        return MissionRepairResult(
            mission_slug=self.mission_slug,
            mission_id=self.mission_id,
            status=status,
            file_changes=self.file_changes,
            validation_errors=self.validation_errors,
            meta_actions=list(self.meta_actions),
            mission_type_indeterminate=self.mission_type_indeterminate,
        )


def _repair_meta_phase(
    repo_root: Path,
    mission_dir: Path,
    state: _RepairState,
    *,
    generated_ids: list[str] | None,
) -> dict[str, Any]:
    """Canonicalize and persist ``meta.json``; return the canonical meta."""
    # The canonicalizing read, the fingerprint and the whole-file replace share one hold of the
    # Mission write lock, so a concurrent meta.json writer is never overwritten by a stale copy.
    with mission_write_lock(mission_dir, repo_root=repo_root, fallback_to_dir_name=True):
        meta, state.meta_actions = _canonicalize_meta(mission_dir, generated_ids=generated_ids)
        state.mission_slug = str(meta.get("mission_slug") or state.mission_slug)
        state.mission_id = str(meta.get("mission_id") or "")
        before_meta = _file_fingerprint(mission_dir / META_FILENAME)
        state.mission_type_indeterminate = mission_type_indeterminate(meta)
        if state.meta_actions:
            # The canonicalization validated every other field; only the type may be absent.
            write_meta(mission_dir, meta, validate=not state.mission_type_indeterminate)
    state.record_change(repo_root, mission_dir / META_FILENAME, before_meta)
    return meta


def _repair_lanes_phase(
    repo_root: Path,
    mission_dir: Path,
    meta: Mapping[str, Any],
    state: _RepairState,
) -> None:
    """#4758 WP03: canonical-state RECOVERY of a wedged ``lanes.json``."""
    lanes_path = mission_dir / LANES_FILENAME
    before_lanes = _file_fingerprint(lanes_path)
    lanes_actions = _rebuild_lanes_if_wedged(
        repo_root,
        mission_dir,
        mission_slug=state.mission_slug,
        mission_id=state.mission_id or None,
        target_branch=str(meta.get("target_branch") or "main"),
        meta=meta,
    )
    if LANES_REBUILT_ACTION in lanes_actions:
        # Only this repair's own write is its change (#5974): a manifest another process created
        # concurrently is reported as nothing.
        state.record_change(repo_root, lanes_path, before_lanes)
    state.meta_actions = (*state.meta_actions, *lanes_actions)


def _repair_mission(
    repo_root: Path,
    mission_dir: Path,
    *,
    generated_ids: list[str] | None = None,
) -> MissionRepairResult:
    """Repair a single mission directory.

    When *generated_ids* is supplied, every deterministic ULID minted
    during the repair is appended for inclusion in the top-level manifest
    (Mission 8, Priivacy-ai/spec-kitty#930).
    """
    # The state is bound before the try so the except path can still report
    # what was applied and persisted before a later step raised -- an error
    # result must not silently drop the record of what repair already
    # changed on disk (report-fidelity, #4780).
    state = _RepairState(mission_slug=mission_dir.name)
    try:
        meta = _repair_meta_phase(repo_root, mission_dir, state, generated_ids=generated_ids)
        # Outside the Mission write lock: the lanes lock is never awaited while a Mission lock is held.
        _repair_lanes_phase(repo_root, mission_dir, meta, state)
        return state.result()
    except Exception as exc:
        state.validation_errors.append(str(exc))
        return state.result("error")


def _tracked_mission_id_for_repair(feature_dir: Path) -> tuple[str | None, str | None]:
    """``(mission_id, refusal_notice)`` git holds for *feature_dir* (#6833).

    When the worktree copy of ``meta.json`` has lost its ``mission_id`` (or the
    whole file), the tracked copy's identity is reused rather than minted --
    minting would fork the Mission's history under a second identity -- and a
    tracked copy git cannot give back is a REFUSAL notice, never a mint. One
    authority: delegates to ``backfill_identity._tracked_mission_id``.
    """
    from specify_cli.migration.backfill_identity import _tracked_mission_id

    tracked: tuple[str | None, str | None] = _tracked_mission_id(feature_dir)
    return tracked


def _canonicalize_meta(
    mission_dir: Path,
    *,
    generated_ids: list[str] | None = None,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    loaded = load_meta_fail_closed(mission_dir)
    meta = dict(loaded or {})
    actions: list[str] = []
    mission_slug = str(meta.get("mission_slug") or meta.get("slug") or meta.get("feature_slug") or mission_dir.name)
    meta["mission_slug"] = mission_slug
    meta.setdefault("slug", mission_slug)
    meta.setdefault("friendly_name", mission_slug)
    # Afterimage R1: the type comes from the Mission's own evidence (its ``mission_type``, the
    # legacy ``mission`` field, or the definition recorded in it at create); none is invented.
    # A Mission with no such evidence is repaired otherwise and left untyped (reported).
    recorded_type = meta.get("mission_type") or meta.get("mission")
    if not recorded_type:
        recorded_type = _recorded_definition_type(mission_dir)
        if recorded_type:
            actions.append(MISSION_TYPE_FROM_RECORDED_DEFINITION_ACTION)
    if recorded_type:
        meta["mission_type"] = str(recorded_type)
    meta.setdefault("target_branch", "main")
    if not meta.get("created_at"):
        meta["created_at"] = "1970-01-01T00:00:00+00:00"
        actions.append("created_at_defaulted")

    # #5471: ``mission_number`` is consolidation bookkeeping (assigned at landing, ``null`` before),
    # and readers take an assigned number as evidence that the Mission landed. A repair keeps a
    # recorded number and never invents one: neither the legacy create-time ``feature_number`` nor
    # the slug prefix says the Mission was consolidated. Display derives the prefix from the slug.
    meta[MISSION_NUMBER_KEY] = _coerce_mission_number(meta.get("mission_number"))

    existing_id = meta.get("mission_id")
    if not isinstance(existing_id, str) or not ULID_PATTERN.match(existing_id):
        # #6833: the worktree copy lost its mission_id (or the whole file).
        # Before minting a fresh deterministic ULID -- which would fork the
        # Mission's history under a second identity -- ask git for the id the
        # tracked copy holds, exactly as ``backfill_identity`` does. A tracked
        # copy git cannot give back is a refusal, never a mint.
        tracked_id, tracked_refusal = _tracked_mission_id_for_repair(mission_dir)
        if tracked_refusal is not None:
            raise ValueError(tracked_refusal)
        # Only a canonical ULID is reused; a legacy non-ULID tracked id is
        # re-minted deterministically, as the repair did before (operator ruling).
        if tracked_id is not None and ULID_PATTERN.match(tracked_id):
            meta[MISSION_ID_KEY] = tracked_id
            actions.append("mission_id_kept_from_tracked_meta")
        else:
            minted = deterministic_ulid(_mission_seed(mission_dir, meta))
            meta[MISSION_ID_KEY] = minted
            if generated_ids is not None:
                generated_ids.append(minted)
            actions.append("mission_id_deterministically_backfilled")

    for key in sorted(META_LEGACY_ALIASES):
        if key in meta:
            meta.pop(key, None)
            actions.append(f"removed_meta_key:{key}")

    # FR-001/002/003, FR-011: heal a legacy/malformed ``change_mode`` (anything
    # other than ``"bulk_edit"``) to ABSENT before validation, so ``--fix``
    # repairs the mission instead of aborting on it. Recorded conditionally —
    # mirroring ``removed_meta_key:{key}`` -- so a re-run is a no-op (NFR-002).
    # The dropped value is captured in the action tag itself (fidelity, #4780),
    # the same way ``removed_meta_key:{key}`` names the specific key it dropped.
    dropped_change_mode = _normalize_change_mode(meta)
    if dropped_change_mode is not None:
        actions.append(f"normalized_change_mode:{dropped_change_mode}")

    errors = validate_meta(meta, exempt=_MISSION_TYPE_EXEMPT if mission_type_indeterminate(meta) else frozenset())
    if errors:
        raise ValueError(f"Invalid canonical meta.json for {mission_dir.name}: {'; '.join(errors)}")
    return meta, tuple(actions)


def mission_type_indeterminate(meta: Mapping[str, Any]) -> bool:
    """True when a canonicalized ``meta`` carries no Mission Type (no evidence established one)."""
    return not meta.get("mission_type")


def _recorded_definition_type(mission_dir: Path) -> str | None:
    """The id of the definition recorded in the Mission at create, or ``None``.

    That copy is what the Mission runs from, so its id is authoritative evidence of
    the Mission's type. A copy that cannot be read establishes nothing.
    """
    from runtime.next.mission_definition import MissionDefinitionError, frozen_definition

    try:
        definition = frozen_definition(mission_dir)
    except (MissionDefinitionError, OSError):
        return None
    return definition.id if definition is not None else None


# ---------------------------------------------------------------------------
# Per-rule pure functions for _canonicalize_status_row
# Tactics: chain-of-responsibility-rule-pipeline (Transformer flavor),
#          refactoring-extract-first-order-concept
# ---------------------------------------------------------------------------


def _select_mission_dirs(repo_root: Path, *, scan_root: Path | None, mission: str | None) -> tuple[list[Path], list[Path]]:
    """Return ``(mission_dirs, residue_dirs)`` for the repair selection.

    WP03 owns the selection rule (WP02 owned the rest of this file and has
    landed in this lane). Without ``mission=``, the default ``kitty-specs/``
    tree is filtered through :func:`is_mission_dir` (#5812): a directory holding
    only untracked or gitignored residue is returned as residue and never
    repaired. A custom ``scan_root`` (fixtures) keeps every directory. An
    explicit ``mission=`` is a deliberate operator act and keeps matching by
    handle, but a match with no Mission artifact at all (no ``spec.md`` or
    ``meta.json`` on disk) is refused: identity is never minted into a
    directory that holds no Mission.
    """
    root = (scan_root or repo_root / "kitty-specs").resolve()
    if not root.exists():
        return [], []
    all_dirs = sorted(path for path in root.iterdir() if path.is_dir())
    if mission is None:
        if scan_root is not None:
            return all_dirs, []
        tracked = tracked_mission_paths(repo_root)
        flags = [(path, is_mission_dir(path, repo_root=repo_root, tracked=tracked)) for path in all_dirs]
        return [path for path, real in flags if real], [path for path, real in flags if not real]
    matches = [path for path in all_dirs if _mission_handle_matches(path, mission)]
    if not matches:
        raise MissionStateRepairError(f"Mission not found: {mission!r}")
    if len(matches) > 1:
        candidates = ", ".join(path.name for path in matches)
        raise MissionStateRepairError(f"Ambiguous mission handle {mission!r}: {candidates}")
    if not any((matches[0] / name).exists() for name in ("spec.md", "meta.json")):
        raise MissionStateRepairError(f"{matches[0].name!r} holds no Mission artifact (no spec.md or meta.json); refusing to create one.")
    return matches, []


def _mission_handle_matches(path: Path, handle: str) -> bool:
    if path.name == handle:
        return True
    prefix = _MISSION_PREFIX_RE.match(path.name)
    if prefix and prefix.group(1) == handle:
        return True
    stripped = path.name[4:] if prefix else path.name
    if stripped == handle:
        return True
    meta = load_meta_or_empty(path)
    mission_id = meta.get("mission_id")
    if isinstance(mission_id, str):
        if mission_id == handle:
            return True
        if _MID8_RE.match(handle) and mission_id.startswith(handle):
            return True
    return False


def _mission_seed(mission_dir: Path, meta: Mapping[str, Any]) -> str:
    stable_meta = {
        "mission_slug": meta.get("mission_slug") or mission_dir.name,
        "slug": meta.get("slug"),
        "friendly_name": meta.get("friendly_name"),
        "created_at": meta.get("created_at"),
        "target_branch": meta.get("target_branch"),
        "mission_type": meta.get("mission_type"),
    }
    return json.dumps(stable_meta, sort_keys=True, default=str)


def _coerce_mission_number(value: object) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise ValueError(f"mission_number must be int or null, got bool {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        if stripped.isdigit():
            return int(stripped.lstrip("0") or "0")
    raise ValueError(f"mission_number must be int or numeric string, got {value!r}")


def _compute_run_id(repo_root: Path, mission_dirs: Sequence[Path]) -> str:
    digest = hashlib.sha256()  # noqa: TID251 - production raw SHA-256 owner
    digest.update(b"spec-kitty:mission-state:v1\n")
    for mission_dir in mission_dirs:
        for name in (META_FILENAME, LANES_FILENAME):
            path = mission_dir / name
            rel = _repo_relpath(repo_root, path)
            digest.update(rel.encode("utf-8") + b"\0")
            if path.exists():
                digest.update(path.read_bytes())
            else:
                digest.update(b"<missing>")
            digest.update(b"\0")
    return digest.hexdigest()[:16]


def _file_fingerprint(path: Path) -> tuple[str | None, int | None]:
    if not path.exists():
        return None, None
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)  # noqa: TID251 - production raw SHA-256 owner


def _file_change(
    repo_root: Path,
    path: Path,
    old: tuple[str | None, int | None],
    new: tuple[str | None, int | None],
) -> FileChange:
    return FileChange(
        path=_repo_relpath(repo_root, path),
        old_sha256=old[0],
        new_sha256=new[0],
        old_size=old[1],
        new_size=new[1],
    )


def _repo_relpath(repo_root: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(path)


def _resolve_repo_relative(repo_root: Path, path: Path) -> Path:
    if path.is_absolute():
        return path
    return repo_root / path


def _git_head(repo_root: Path) -> str | None:
    result = _git(repo_root, "rev-parse", "HEAD", check=False)
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _assert_git_safe(repo_root: Path, rel_paths: Sequence[str], *, allow_dirty: bool) -> None:
    if allow_dirty or not _is_git_repo(repo_root):
        return
    dirty: list[str] = []
    for worktree in _git_worktrees(repo_root):
        if not worktree.exists():
            # A stale ("prunable") registration whose directory is gone has no
            # working tree to be dirty; it must not abort the repair.
            continue
        # Guard (FR-013): a failed ``git status`` must not read as "clean"
        # before files are rewritten, so it refuses (cleanly) instead.
        try:
            entries = status_entries(worktree, pathspecs=rel_paths, untracked=None)
        except GitCommandError as exc:
            raise MissionStateRepairError(f"Refusing mission-state repair: could not read git status of {worktree}: {exc}") from exc
        if entries:
            dirty.append(f"{worktree}: " + "; ".join(entry.display() for entry in entries))
    if dirty:
        raise MissionStateRepairError(
            "Refusing mission-state repair with dirty relevant paths. Commit/stash them first or pass --allow-dirty.\n" + "\n".join(dirty)
        )


def _is_git_repo(repo_root: Path) -> bool:
    return _git(repo_root, "rev-parse", "--is-inside-work-tree", check=False).returncode == 0


def _git_worktrees(repo_root: Path) -> list[Path]:
    result = _git(repo_root, "worktree", "list", "--porcelain", check=False)
    if result.returncode != 0:
        return [repo_root]
    worktrees: list[Path] = []
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            worktrees.append(Path(line.removeprefix("worktree ")))
    return worktrees or [repo_root]


class _git_lock:
    """Guard mission-state repair mutual exclusion via ``kernel.locks`` (#4811).

    Retired the hand-rolled ``os.open(O_CREAT | O_EXCL | O_WRONLY)`` primitive
    (a latent FR-010 lock-primitive-ban violation) in favour of the canonical
    :func:`kernel.locks.machine_file_lock`, which inherits WP01's
    ``O_NOFOLLOW`` symlink-safety (a planted symlink at the lock path raises
    ``NoFollowPathError`` instead of being followed and truncated).

    **Behavior-preservation note (semantic-change risk, T017):** the
    hand-rolled lock was *exclusive-create* -- a second concurrent acquirer
    failed because the lock file already existed, and a leftover file from a
    crashed holder blocked every future acquire forever (no process actually
    held it, yet it looked identical to real contention). ``machine_file_lock``
    is *truncate-and-reuse with an advisory OS lock*: presence of the file is
    not contention, only another process actively holding the OS-level lock
    is. The two effective properties this call site relies on are preserved
    exactly:

    - **Single non-blocking attempt** (``blocking=False``, the default) --
      a concurrent repair already holding the lock is refused immediately,
      never waited out, matching the predecessor's synchronous "fail fast"
      contract. :class:`~kernel.locks.LockNotAcquired` on contention is
      translated to the same :class:`MissionStateRepairError` every caller
      already catches, with the same message shape.
    - **Scope-bound, non-re-entrant** -- the OS lock is held only for the
      ``with`` block's duration and released (truncated, never unlinked) on
      exit, so a second *sequential* (non-nested) acquisition on the same
      path after the first releases succeeds, exactly as the predecessor's
      create-then-unlink cycle did.

    A no-op when ``repo_root`` is not (or not yet discoverable as) a git
    repository, matching the predecessor's silent skip.
    """

    def __init__(self, repo_root: Path) -> None:
        self._repo_root = repo_root
        self._path: Path | None = None
        self._lock: SyncMachineFileLock | None = None

    def __enter__(self) -> None:
        if not _is_git_repo(self._repo_root):
            return
        result = _git(self._repo_root, "rev-parse", "--git-common-dir", check=False)
        if result.returncode != 0:
            return
        common = Path(result.stdout.strip())
        if not common.is_absolute():
            common = self._repo_root / common
        common.mkdir(parents=True, exist_ok=True)
        self._path = common / "spec-kitty-mission-state.lock"
        lock = machine_file_lock(self._path, blocking=False)
        try:
            lock.__enter__()
        except LockNotAcquired as exc:
            raise MissionStateRepairError(f"Another mission-state repair appears to be running: {self._path}") from exc
        self._lock = lock

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if self._lock is not None:
            self._lock.__exit__(None, None, None)
            self._lock = None


def _git(repo_root: Path, *args: str, check: bool) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        check=check,
        text=True,
        capture_output=True,
    )


__all__ = [
    # MIGRATION_SCHEMA_VERSION, RepairReport,
    # deterministic_ulid: demoted — migration-internal; no cross-module
    # src/ from-import callers (WP01 harden-dead-symbol-gate-01KW0RJR).
    # The former sanctioned cross-module surface, migration/envelope_seam.py
    # (#2262/#2884), re-exported a shared subset of these internals under
    # public names for the import-history pipeline. That pipeline was deleted
    # with the sync transport (issue #5) and the seam itself was pruned as
    # dead collateral (issue #116); any new cross-module consumer of these
    # internals would need a fresh seam, not a direct import.
    "CheckoutDisagreement",
    "MissionStateRepairError",
    "MissionStateWriteRefused",
    "audit_invocation_disagreement",
    "enforce_primary_write_ownership",
    "repair_duplicate_key_artifacts",
    "repair_repo",
]
