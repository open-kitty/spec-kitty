"""ProfileInvocationExecutor: opens, records and closes standalone Ops.

Record-only (FR-015): Core resolves no profile, routes no request and loads no
governance for an Op. A ``--profile`` the caller states is recorded as stated,
with ``profile_verified: false``; nothing checks it against a profile source,
because Core holds none without a governance provider.
"""

from __future__ import annotations

import dataclasses
import json as _json_mod
import logging
import subprocess as _subprocess
from pathlib import Path
from collections.abc import Sequence
from typing import Literal, TypedDict

import ulid as _ulid_mod  # matches codebase pattern: status/emit.py, core/mission_creation.py

from mission_runtime import CommitTarget
from specify_cli.core.commit_guard import GuardCapability
from kernel.clock import now_utc_iso
from specify_cli.git import safe_commit
from specify_cli.git.commit_attribution import InvalidCoAuthor, resolve_co_author_trailer
from specify_cli.git.commit_helpers import ProtectedBranchRefused, SafeCommitError, preflight_commit
from specify_cli.git.protection_policy import ProtectionConfigError
from specify_cli.invocation.errors import (
    AlreadyClosedError,
    InvalidModeForEvidenceError,
    InvocationError,
    UndeterminedModeForEvidenceError,
    UnsupportedEvidenceError,
)
from specify_cli.invocation.modes import ModeOfWork
from specify_cli.invocation.op_custody import (
    OP_WRITE_PROTECTED_BRANCH,
    OP_WRITE_PROTECTION_CONFIG_INVALID,
    OpWriteRefusal,
    OpWriteRefused,
)
from specify_cli.invocation.op_commit_policy import (
    LIFECYCLE_RECORDS,
    OP_RECORDS,
    OpCommitProbeError,
    PrimaryTracking,
    RecordKind,
    op_commit_skip_reason,
    probe_primary_tracking,
)
from specify_cli.invocation.record import OpCompletedEvent, OpStartedEvent, promote_to_evidence
from specify_cli.invocation.writer import (
    EVENTS_DIR,
    OP_CLOSURES_RELATIVE_PATH,
    InvocationWriter,
    append_op_closure,
    closed_invocation_ids,
    normalise_ref,
)

logger = logging.getLogger(__name__)

#: The action a standalone dispatch records. Core derives no action from the
#: request or from a profile: that would be routing, which Core does not do.
DISPATCH_ACTION = "dispatch"


class _OpCommitKwargs(TypedDict):
    repo_root: Path
    worktree_root: Path
    target: CommitTarget
    paths: tuple[Path, ...]
    capability: GuardCapability


#: Bound for the work-tree probe of the Op-record auto-commit (#6410).
_GIT_PROBE_TIMEOUT_SECONDS = 30
#: Stand-in record path for the pre-write admission probe (#6564): ULID-shaped,
#: so it is judged exactly like the record the command is about to write.
_ADMISSION_PROBE_RECORD = Path(EVENTS_DIR) / "00000000000000000000000000.jsonl"


@dataclasses.dataclass(frozen=True)
class OpCommitOutcome:
    """Result of one best-effort Op-record auto-commit (#4397).

    ``committed=False`` with a ``refusal`` carries the actionable reason (for
    example a protected-branch guard refusal) so callers can surface it — the
    doctor sweep reports it per entry and the CLI complete path prints it —
    instead of the outcome dying in a ``logger.warning``.
    """

    committed: bool
    refusal: str | None = None
    #: Why the commit was deliberately not attempted (#6410): the record path
    #: is gitignored, the primary branch tracks no Op records, or a git probe
    #: failed. Distinct from ``refusal``: nothing was refused, the record is
    #: simply kept on disk.
    skipped: str | None = None


def _new_ulid() -> str:
    """Generate a new ULID string using the codebase's existing ulid library.

    Matches the pattern in src/specify_cli/status/emit.py lines 80-84.
    Handles both python-ulid API variants gracefully.
    """
    try:
        # python-ulid >= 1.0 API: _ulid_mod.new().str
        new_fn = getattr(_ulid_mod, "new", None)
        if new_fn is not None:
            return str(new_fn().str)
    except Exception:  # noqa: BLE001
        pass
    # Fallback: construct ULID directly
    return str(_ulid_mod.ULID())


@dataclasses.dataclass(frozen=True)
class _UndeterminedMode:
    """A recorded ``mode_of_work`` that maps to no :class:`ModeOfWork`.

    The third state, and the whole point of this type: a started record can
    declare **no** mode (a pre-v2 record — the field did not exist yet) or a
    mode nobody can read (a hand-edited or corrupted ``kitty-ops`` line). Those
    are different facts and collapsing them into one ``None`` made the second
    inherit the first's permissive default (#3030). ``raw`` carries the value
    verbatim so the refusal can name what it could not read.
    """

    raw: object


def classify_mode_of_work(raw: object) -> ModeOfWork | None | _UndeterminedMode:
    """Classify a recorded ``mode_of_work`` into absent / known / undetermined.

    - ``None`` → **absent**. Pre-v2 records legitimately carry no
      ``mode_of_work``; its documented legacy default is ``task_execution``
      (see the WP05 migration ``m_3_3_0_op_record_schema_v2``, which backfills
      exactly that). Absence must keep
      meaning absence — refusing on it would strand every legacy Op.
    - a :class:`ModeOfWork` value → that mode.
    - anything else → :class:`_UndeterminedMode`. Note the empty string is
      absence (a field written blank), while ``0`` / ``False`` / a list / an
      object are malformation: the old ``if not raw`` test read all of them as
      absence, which is how a JSON ``false`` bought a legacy default.
    """
    if raw is None or (isinstance(raw, str) and raw == ""):
        return None
    if isinstance(raw, ModeOfWork):
        return raw
    if not isinstance(raw, str):
        return _UndeterminedMode(raw)
    try:
        return ModeOfWork(raw)
    except ValueError:
        return _UndeterminedMode(raw)


def mode_permits_evidence(mode: ModeOfWork | None | _UndeterminedMode) -> bool:
    """Whether *mode* may carry a Tier 2 evidence artifact (FR-009).

    The single classification both the advertised close contract and the
    enforced gate read, so the two cannot drift into offering a flag the
    executor then refuses.
    """
    if isinstance(mode, _UndeterminedMode):
        return False  # undetermined is not permission
    if mode is None:
        return True  # absent → documented legacy default (task_execution)
    return mode not in (ModeOfWork.ADVISORY, ModeOfWork.QUERY)


def build_close_contract(invocation_id: str, mode_of_work: str | None = None) -> dict[str, object]:
    """Machine-readable close contract for an open Op (contracts/cli-do-output.md).

    Emitted in every invocation JSON payload so orchestrators know exactly how
    to close the Op with the real outcome.  ``evidence_flag`` is omitted for
            non-evidence-eligible modes because ``profile-invocation complete`` refuses
    ``--evidence`` there (InvalidModeForEvidenceError, FR-009) — including when
    the recorded mode cannot be read at all, which the gate now refuses too.
    """
    contract: dict[str, object] = {
        "command": (f"spec-kitty profile-invocation complete --invocation-id {invocation_id} --outcome <done|failed|abandoned>"),
        "outcomes": ["done", "failed", "abandoned"],
        "evidence_flag": "--evidence",
        "artifact_flag": "--artifact",
        "commit_flag": "--commit",
    }
    if not mode_permits_evidence(classify_mode_of_work(mode_of_work)):
        del contract["evidence_flag"]
    return contract


@dataclasses.dataclass(frozen=True)
class InvocationPayload:
    """Ephemeral response returned to CLI callers for an opened Op."""

    invocation_id: str
    #: The profile the caller stated, or ``None``; never resolved.
    profile_id: str | None
    #: ``False`` when a stated profile was recorded unchecked; ``None`` when none was stated.
    profile_verified: bool | None
    action: str
    mode_of_work: str

    def to_dict(self) -> dict[str, object]:
        """The JSON payload (contracts/cli-surface.md, ``dispatch``).

        No governance is loaded for the Op, which ``governance_context_available``
        states explicitly so a consumer never mistakes its absence for "nothing
        applies".
        """
        return {
            "invocation_id": self.invocation_id,
            "profile_id": self.profile_id,
            "profile_verified": self.profile_verified,
            "action": self.action,
            "governance_context_available": False,
            "status": "open",
            "close_contract": build_close_contract(self.invocation_id, self.mode_of_work),
        }


class ProfileInvocationExecutor:
    """Single execution primitive for standalone Ops: open, record, close.

    Does NOT spawn any LLM call, resolve a profile, route a request or load
    governance. Returns synchronously.
    """

    def __init__(
        self,
        repo_root: Path,
        *,
        record_root: Path | None = None,
    ) -> None:
        self._repo_root = repo_root
        #: Checkout that owns the Op records this executor writes and commits
        #: (#6564). Defaults to the project root; the dispatch and complete
        #: commands pass the invoking checkout (``resolve_op_record_root``).
        self._record_root = record_root if record_root is not None else repo_root
        self._writer = InvocationWriter(self._record_root)
        #: Outcome of the most recent Op-record auto-commit performed by this
        #: executor (``None`` before the first close). Read by the doctor sweep
        #: and the CLI complete path to surface a refused commit (#4397).
        self.last_op_commit: OpCommitOutcome | None = None
        # Primary-branch Op-record tracking, decided once per executor (#6410,
        # NFR-001): one sweep closes many Ops and the answer cannot change
        # between them.
        self._primary_tracking: dict[str, PrimaryTracking] = {}
        # Lazily populated only for doctor-sweep closes. One executor serves an
        # entire stale sweep, so keep the append-only spine's membership set in
        # memory and extend it after each successful append instead of reparsing
        # the ever-growing spine once per Op (#4424).
        self._doctor_sweep_closed_ids: set[str] | None = None

    def invoke(
        self,
        request_text: str,
        profile_hint: str | None = None,
        actor: str = "unknown",
        mode_of_work: ModeOfWork | None = None,
        *,
        mission_id: str | None = None,
        wp_id: str | None = None,
    ) -> InvocationPayload:
        """Open an Op and write its started record; return the payload.

        ``profile_hint`` is recorded as stated with ``profile_verified=False``.
        """
        self.require_op_write_admitted(action="open the Op")
        invocation_id = _new_ulid()
        record = OpStartedEvent(
            invocation_id=invocation_id,
            profile_id=profile_hint or None,
            profile_verified=False if profile_hint else None,
            action=DISPATCH_ACTION,
            request_text=request_text,
            governance_context_available=False,
            actor=actor,
            started_at=now_utc_iso(),
            # mode_of_work is required in schema v2; default legacy callers to
            # task_execution (matches the WP05 migration default).
            mode_of_work=mode_of_work.value if mode_of_work else ModeOfWork.TASK_EXECUTION.value,
            mission_id=mission_id,
            wp_id=wp_id,
        )
        self._writer.write_started(record)  # raises InvocationWriteError → non-zero exit
        return InvocationPayload(
            invocation_id=invocation_id,
            profile_id=record.profile_id,
            profile_verified=record.profile_verified,
            action=record.action,
            mode_of_work=record.mode_of_work,
        )

    def complete_invocation(
        self,
        invocation_id: str,
        outcome: Literal["done", "failed", "abandoned"],
        evidence_ref: str | None = None,
        artifact_refs: list[str] | None = None,
        commit_sha: str | None = None,
        *,
        closed_by: Literal["agent", "doctor_sweep"],
        co_author: str | None = None,
    ) -> OpCompletedEvent:
        """Close an open invocation record.

        Wraps ``InvocationWriter.write_completed``; the completed record stays
        local to this checkout.

        ``outcome`` is required (schema v2): callers must be explicit; a missing
        outcome is a usage error at the CLI boundary, never silently "done".
        ``closed_by`` is keyword-only and default-free (FR-003 / C-001): every
        close records the closing actor explicitly — a default of "agent" would
        let the doctor sweep silently misattribute closes.

        Raises ``AlreadyClosedError`` if already closed (idempotent guard).
        Raises ``InvocationError`` if invocation_id is not found.
        Raises ``OpWriteRefused`` (an agent close only) before any write when the
        record root's branch could not take the commit (#6564).
        Raises ``InvocationWriteError`` on filesystem failure.
        Raises ``UnsupportedEvidenceError`` (a pre-write check; no JSONL line is
        written) if the evidence is not UTF-8 text (#5397).
        Raises ``InvalidModeForEvidenceError`` if evidence_ref is supplied on an
            non-evidence-eligible invocation (FR-009), or its
            ``UndeterminedModeForEvidenceError`` subclass when the record's
            ``mode_of_work`` cannot be read at all (#3030). This is a pre-write
            check — no JSONL lines are written if this error is raised.

        Recording surface (#4397): an agent close appends the ``completed``
        event (and its links) to the per-record file. That is legal also once
        the record's opening row has landed: the archive freeze admits
        prefix-preserving appends of a close and its links to a per-Op record
        (Operator ruling, #8528). A doctor-sweep close targets
        records that are pre-existing archive history — byte-frozen under the
        historical-preservation gate — so its closure is recorded on the
        append-only closure spine ``kitty-ops/op-closures.jsonl`` instead, and
        the per-record file is never touched. The sweep still closes through
        this executor (research R4): the spine append IS the canonical close
        path's write for the sweep caller.

        ``co_author`` (#7315) is the operator attribution trailer for the
        auto-commit made from this close, overriding the repository's
        ``commit.co_author``. An explicit value is validated BEFORE any write — a
        typo must not leave a half-closed Op — while an unusable *configured*
        value only refuses the commit (see ``_commit_op_record``): the trail is
        already durable by then, and a configuration defect must not cost it.
        """
        # #7315: an explicit attribution value is a usage assertion; validate it
        # before the first write.
        explicit_trailer = resolve_co_author_trailer(self._repo_root, explicit=co_author) if co_author is not None else None

        # Step 1: Read started event for mode enforcement (FR-009).
        started_mode = self._read_started_mode(invocation_id)

        # #6564: an agent close commits the record in the record root, so it
        # is admitted there before any write; the doctor sweep records on the
        # closure spine and is not judged here.
        if closed_by == "agent":
            self.require_op_write_admitted(action="close the Op")

        # Step 2: Enforce mode gate on evidence promotion BEFORE any write.
        # Scoped to the promotion: an Op whose mode cannot be read must still be
        # closable, or an unreadable field would strand the record forever.
        if evidence_ref is not None and not mode_permits_evidence(started_mode):
            if isinstance(started_mode, _UndeterminedMode):
                raise UndeterminedModeForEvidenceError(invocation_id, started_mode.raw)
            # mode_permits_evidence() only rejects ADVISORY / QUERY here; absence
            # (None) is permissive, so started_mode is a ModeOfWork by exhaustion.
            raise InvalidModeForEvidenceError(invocation_id, ModeOfWork(started_mode))

        # Both recording paths share the closure spine as an idempotency
        # authority. Without this guard, an agent close can append to a
        # byte-frozen record after the doctor sweep already closed it there.
        #
        # A doctor sweep closes many Ops through one executor; reading the
        # ever-growing spine per Op is quadratic (#4424). The sweep therefore
        # consults a per-executor snapshot read once here and extended after each
        # append (``_close_on_spine``). The snapshot is point-in-time: a closure
        # appended by another process mid-sweep is invisible to it, so a
        # duplicate spine line can be appended for an already-closed Op. That is
        # harmless — every closure consumer (``closed_invocation_ids``, this
        # guard) uses set membership and the sweep commits the spine once, so a
        # duplicate only inflates a *concurrent* sweep's reported ``swept`` count,
        # never corrupts state (#4467). An agent close is a single close, so it
        # reads the spine fresh.
        if closed_by == "doctor_sweep":
            if self._doctor_sweep_closed_ids is None:
                self._doctor_sweep_closed_ids = closed_invocation_ids(self._record_root)
            already_closed = invocation_id in self._doctor_sweep_closed_ids
        else:
            already_closed = invocation_id in closed_invocation_ids(self._record_root)
        if already_closed:
            raise AlreadyClosedError(invocation_id)

        # Step 2b (#5397): resolve and validate evidence content BEFORE the terminal
        # write. A read/encode failure after the close used to strand the Op closed
        # without its links and refuse every corrected retry as already_closed.
        evidence_content = self._resolve_evidence_content(invocation_id, evidence_ref) if evidence_ref is not None else None

        # Step 3: Append the completed event to its recording surface.
        # Agent closes append to the per-record file (the freeze admits it, #8528);
        # the doctor sweep records on the append-only closure spine because
        # its targets are pre-existing, byte-frozen archive records (#4397).
        completed = OpCompletedEvent(
            invocation_id=invocation_id,
            completed_at=now_utc_iso(),
            outcome=outcome,
            closed_by=closed_by,
            evidence_ref=evidence_ref,
        )
        if closed_by == "doctor_sweep":
            self._close_on_spine(completed)
        else:
            self._writer.write_completed(completed)

        # Step 4: Promote to Tier 2 evidence artifact if --evidence was supplied (existing behaviour).
        self._promote_evidence_if_requested(completed, evidence_content)

        # Step 5 (NEW): Append artifact_link events (FR-007).
        self._append_artifact_links(invocation_id, artifact_refs)

        # Step 6 (NEW): Append commit_link event (FR-007).
        self._append_commit_link(invocation_id, commit_sha)

        self._commit_op_record(invocation_id, closed_by=closed_by, explicit_trailer=explicit_trailer)
        return completed

    def _close_on_spine(self, completed: OpCompletedEvent) -> None:
        """Record a doctor-sweep closure on the append-only closure spine.

        The sweep's targets are pre-existing ``kitty-ops/`` records — byte-frozen
        archive history under the preservation gate — so the closure is appended
        to ``kitty-ops/op-closures.jsonl`` and the per-record file is never
        touched (#4397). Idempotent like ``write_completed``: raises
        ``AlreadyClosedError`` when the per-record file already carries a
        ``completed`` event (concurrent manual close) or the spine already
        carries a closure for this invocation.
        """
        invocation_id = completed.invocation_id
        path = self._writer.invocation_path(invocation_id)
        try:
            rows = [_json_mod.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except (OSError, _json_mod.JSONDecodeError) as exc:
            raise InvocationError(f"Invocation record is unreadable: {invocation_id}") from exc
        if any(isinstance(row, dict) and row.get("event") == "completed" for row in rows):
            raise AlreadyClosedError(invocation_id)
        # The spine-membership idempotency check already ran once, snapshot-backed,
        # in ``complete_invocation`` (the shared #4397 guard); re-reading the spine
        # here would restore the per-Op quadratic cost this fix removes (#4424).
        # Extend the snapshot so a later close in the same sweep sees this id.
        append_op_closure(self._record_root, completed)
        if self._doctor_sweep_closed_ids is not None:
            self._doctor_sweep_closed_ids.add(invocation_id)

    def _promote_evidence_if_requested(
        self,
        completed: OpCompletedEvent,
        evidence_content: str | None,
    ) -> None:
        if evidence_content is None:
            return
        evidence_base_dir = self._record_root / ".kittify" / "evidence"
        promote_to_evidence(completed, evidence_base_dir, evidence_content)

    def _resolve_evidence_content(self, invocation_id: str, evidence_ref: str) -> str:
        """Return the Tier 2 text for *evidence_ref*, or refuse it before any write (#5397)."""
        candidate_path = self._resolve_evidence_path(evidence_ref)
        if candidate_path is not None:
            try:
                return candidate_path.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise UnsupportedEvidenceError(invocation_id, evidence_ref, "the file is not UTF-8 text") from exc
            except OSError:
                return self._inline_evidence(invocation_id, evidence_ref)
        return self._inline_evidence(invocation_id, evidence_ref)

    @staticmethod
    def _inline_evidence(invocation_id: str, evidence_ref: str) -> str:
        """Use *evidence_ref* itself as evidence text, provided it is UTF-8-encodable."""
        try:
            evidence_ref.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise UnsupportedEvidenceError(invocation_id, "inline evidence text", "the text cannot be encoded as UTF-8") from exc
        return evidence_ref

    def _resolve_evidence_path(self, evidence_ref: str) -> Path | None:
        evidence_path = Path(evidence_ref)
        if evidence_path.is_absolute():
            return evidence_path

        repo_root = self._record_root.resolve()
        resolved_relative_path = (repo_root / evidence_path).resolve()
        if resolved_relative_path.is_relative_to(repo_root):
            return resolved_relative_path
        return None

    def _append_artifact_links(
        self,
        invocation_id: str,
        artifact_refs: list[str] | None,
    ) -> None:
        for raw_ref in artifact_refs or []:
            normalised = normalise_ref(raw_ref, self._record_root)
            self._writer.append_correlation_link(
                invocation_id,
                kind="artifact",
                ref=normalised,
            )

    def _append_commit_link(self, invocation_id: str, commit_sha: str | None) -> None:
        if commit_sha is None:
            return
        self._writer.append_correlation_link(invocation_id, sha=commit_sha)

    def _read_started_mode(self, invocation_id: str) -> ModeOfWork | None | _UndeterminedMode:
        """Read ``mode_of_work`` from the started event, keeping three states apart.

        ``None`` means the record carries no mode (a pre-mission record) and
        keeps its documented legacy default; :class:`_UndeterminedMode` means
        the record declares something no reader can map to a ``ModeOfWork``.
        The two used to collapse into one ``None`` that skipped FR-009
        enforcement entirely, so a single mangled string bought evidence
        promotion on an advisory or query Op (#3030).
        """
        path = self._writer.invocation_path(invocation_id)
        if not path.exists():
            raise InvocationError(f"Invocation record not found: {invocation_id}")
        first_line = path.read_text(encoding="utf-8").splitlines()[0]
        first = _json_mod.loads(first_line)
        return classify_mode_of_work(first.get("mode_of_work"))

    def _read_started_event(self, invocation_id: str) -> dict[str, object]:
        path = self._writer.invocation_path(invocation_id)
        try:
            first_line = path.read_text(encoding="utf-8").splitlines()[0]
            data = _json_mod.loads(first_line)
        except (IndexError, OSError, _json_mod.JSONDecodeError) as exc:
            raise InvocationError(f"Invalid invocation record: {invocation_id}") from exc
        if not isinstance(data, dict):
            raise InvocationError(f"Invalid invocation record: {invocation_id}")
        return data

    def _current_branch(self) -> str | None:
        if not self._inside_work_tree():
            return None

        symbolic = _subprocess.run(
            ["git", "-C", str(self._record_root), "symbolic-ref", "--quiet", "--short", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
        )
        if symbolic.returncode == 0:
            branch = symbolic.stdout.strip()
            if branch:
                return branch

        abbrev = _subprocess.run(
            ["git", "-C", str(self._record_root), "rev-parse", "--abbrev-ref", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
        )
        if abbrev.returncode == 0:
            branch = abbrev.stdout.strip()
            if branch and branch != "HEAD":
                return branch
        return None

    def _commit_op_record(
        self,
        invocation_id: str,
        *,
        closed_by: Literal["agent", "doctor_sweep"],
        explicit_trailer: str | None = None,
    ) -> OpCommitOutcome:
        """Best-effort git commit for one completed Op record.

        Agent closes commit the per-record file; a doctor-sweep close commits
        only the append-only closure spine — committing a modified pre-existing
        per-record file is exactly what the historical-preservation gate
        forbids (#4397).

        Returns the outcome instead of only logging (#4397): a refused or
        failed auto-commit stays best-effort (the event is already durably on
        disk) but is now visible and actionable through ``self.last_op_commit``
        — the doctor sweep reports it per entry and the CLI complete path
        prints it — rather than dying in a ``logger.warning``.

        ``explicit_trailer`` (#7315) is an already-validated ``Co-Authored-By:``
        line the caller passed for this close; when absent, the repository's
        ``commit.co_author`` is resolved here. A configured value that cannot be
        used refuses the commit (``refusal`` names the key) rather than
        committing unattributed.
        """
        try:
            started = self._read_started_event(invocation_id)
            profile_id = str(started.get("profile_id") or "unknown")
            action = str(started.get("action") or "unknown")
            if closed_by == "doctor_sweep":
                relative_path = OP_CLOSURES_RELATIVE_PATH
                message = f"op({profile_id}): {action} [{invocation_id[:8]}] (doctor sweep)"
            else:
                op_path = self._writer.invocation_path(invocation_id)
                relative_path = op_path.relative_to(self._record_root)
                message = f"op({profile_id}): {action} [{invocation_id[:8]}]"
        except Exception as exc:  # noqa: BLE001 - best-effort like the commit itself (#4397)
            logger.warning("Op record auto-commit failed for %s: %r", invocation_id, exc)
            return self._record_op_commit(OpCommitOutcome(committed=False, refusal=repr(exc)))
        return self._commit_record_paths(
            (relative_path,),
            message,
            kind=OP_RECORDS,
            label=invocation_id,
            explicit_trailer=explicit_trailer,
        )

    def commit_lifecycle_closures(self, paths: Sequence[Path]) -> OpCommitOutcome:
        """Commit the lifecycle records the doctor sweep wrote in this executor's checkout (#7346).

        The same best-effort commit as an Op close (:meth:`_commit_record_paths`):
        the #6410 skip rules judged for lifecycle records, a protected-branch
        refusal reported and never bypassed, the repository's co-author trailer.
        ``paths`` are the new ``kitty-ops/lifecycle/<ulid>.json`` files, all under
        this executor's record root.
        """
        relative = tuple(path.relative_to(self._record_root) if path.is_absolute() else path for path in paths)
        message = f"op(doctor): close {len(relative)} stale lifecycle record(s) (doctor sweep)"
        return self._commit_record_paths(relative, message, kind=LIFECYCLE_RECORDS, label="lifecycle closures")

    def _commit_record_paths(
        self,
        paths: tuple[Path, ...],
        message: str,
        *,
        kind: RecordKind,
        label: str,
        explicit_trailer: str | None = None,
    ) -> OpCommitOutcome:
        """The one best-effort commit of ``kitty-ops/`` records (#4397, #6410, #7346).

        Returns the outcome (also kept in ``last_op_commit``) instead of raising:
        the records are already durable on disk, so a skipped or refused commit
        is reported, never fatal.
        """
        try:
            current_branch = self._current_branch()
            if current_branch is None and not self._inside_work_tree():
                return self._record_op_commit(OpCommitOutcome(committed=False, refusal="not a git worktree"))

            # #6410: decide skip-or-commit before the branch check, so a
            # detached HEAD in a repository that keeps no such records skips
            # quietly instead of reporting a refusal.
            skip_reason = next(filter(None, (self._op_commit_skip_reason(path, kind) for path in paths)), None)
            if skip_reason is not None:
                return self._record_op_commit(OpCommitOutcome(committed=False, skipped=skip_reason))
            if current_branch is None:
                return self._record_op_commit(OpCommitOutcome(committed=False, refusal="detached HEAD"))
            trailer = explicit_trailer
            if trailer is None:
                try:
                    trailer = resolve_co_author_trailer(self._repo_root)
                except InvalidCoAuthor as exc:
                    # A configuration defect refuses the commit, visibly; the
                    # records are already durable and stay closed.
                    logger.info("Record auto-commit for %s refused: %s", label, exc)
                    return self._record_op_commit(OpCommitOutcome(committed=False, refusal=str(exc)))
            if trailer is not None:
                message = f"{message}\n\n{trailer}"

            safe_commit(
                **self._op_commit_kwargs(current_branch, *paths),
                message=message,
            )
            return self._record_op_commit(OpCommitOutcome(committed=True))
        except ProtectedBranchRefused as exc:
            # The guard's own message names the protected-branch override,
            # which agents must not use; report the refusal without it (#6410).
            refusal = f"protected branch {exc.destination_ref!r}"
            logger.info("Record auto-commit for %s refused: %s", label, refusal)
            return self._record_op_commit(OpCommitOutcome(committed=False, refusal=refusal))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Record auto-commit failed for %s: %r", label, exc)
            return self._record_op_commit(OpCommitOutcome(committed=False, refusal=repr(exc)))

    def _op_commit_kwargs(self, branch: str, *paths: Path) -> _OpCommitKwargs:
        """The commit arguments admission and the real auto-commit share (#6564).

        One builder, so the probe can never judge a different commit than the
        one that is attempted afterwards.
        """
        return _OpCommitKwargs(
            # The project root's protection policy applies as well as the
            # record checkout's: preflight_commit ORs the two.
            repo_root=self._repo_root,
            worktree_root=self._record_root,
            target=CommitTarget(ref=branch),
            paths=paths,
            # Op-record auto-commit targets the operator's CURRENT branch,
            # which can be protected main; STANDARD asserts no
            # protected-branch flow, so the guard refuses there and the
            # outcome carries the refusal (the Op record stays on disk,
            # uncommitted).
            capability=GuardCapability.STANDARD,
        )

    def require_op_write_admitted(self, *, action: str) -> None:
        """Raise :class:`OpWriteRefused` when no Op record may be written here (#6564)."""
        refusal = self.op_write_refusal()
        if refusal is not None:
            raise OpWriteRefused(refusal, self._record_root, action=action)

    def op_write_refusal(self) -> OpWriteRefusal | None:
        """Say why no Op record may be written here, before anything is (#6564).

        The Op record of a ``dispatch`` or agent close is committed on the
        branch checked out in the record root. Where that commit would be
        attempted and then refused by the protected-branch guard, writing the
        record first only strands an uncommitted file on a protected branch, so
        the caller refuses instead. The decision is the auto-commit's own:
        the #6410 skip rules first (a repository that keeps no Op records
        writes them locally, never commits), then the same ``preflight_commit``
        that ``safe_commit`` runs. Returns ``None`` when the write is admitted;
        any other commit problem (no worktree, detached HEAD) stays a
        post-write report, as before. A protection configuration that cannot
        be read refuses too: the guard cannot say the branch is unprotected.

        Admission is judged when the command runs: a branch switch between the
        open and the close is judged again at the close.
        """
        current_branch = self._current_branch()
        if current_branch is None:
            return None
        if self._op_commit_skip_reason(_ADMISSION_PROBE_RECORD) is not None:
            return None
        try:
            preflight_commit(
                **self._op_commit_kwargs(current_branch, _ADMISSION_PROBE_RECORD),
                message="op(admission probe)",
            )
        except ProtectedBranchRefused as exc:
            return OpWriteRefusal(OP_WRITE_PROTECTED_BRANCH, f"protected branch {exc.destination_ref!r}")
        except ProtectionConfigError as exc:
            return OpWriteRefusal(OP_WRITE_PROTECTION_CONFIG_INVALID, str(exc))
        except SafeCommitError as exc:
            logger.info("Op write admission probe could not judge the commit: %r", exc)
        return None

    def _inside_work_tree(self) -> bool:
        """True when the repository root is inside a git work tree."""
        inside = _subprocess.run(
            ["git", "-C", str(self._record_root), "rev-parse", "--is-inside-work-tree"],
            check=False,
            capture_output=True,
            text=True,
            timeout=_GIT_PROBE_TIMEOUT_SECONDS,
        )
        return inside.returncode == 0 and inside.stdout.strip() == "true"

    def _op_commit_skip_reason(self, relative_path: Path, kind: RecordKind = OP_RECORDS) -> str | None:
        """Decide whether the auto-commit is skipped (#6410); never raises.

        A git probe failure is a skip too: the commit is best-effort, so an
        undecidable question must not turn into an unwanted commit.
        """
        try:
            tracking = self._primary_tracking.get(kind.label)
            if tracking is None:
                tracking = self._primary_tracking[kind.label] = probe_primary_tracking(self._record_root, kind)
            # Typed local: under the isolated-file ``follow_imports = "skip"``
            # check the cross-module call is seen as ``Any``.
            reason: str | None = op_commit_skip_reason(self._record_root, relative_path, tracking=tracking)
            return reason
        except OpCommitProbeError as exc:
            subject = "the Op record" if kind is OP_RECORDS else f"the {kind.label}"
            return f"git probe failed while deciding whether to commit {subject}: {exc}"

    def _record_op_commit(self, outcome: OpCommitOutcome) -> OpCommitOutcome:
        """Store the latest auto-commit outcome for caller visibility (#4397)."""
        self.last_op_commit = outcome
        return outcome
