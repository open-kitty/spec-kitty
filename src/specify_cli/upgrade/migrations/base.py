"""Base migration class for Spec Kitty upgrade system."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar


class ClaudeignorePathError(Exception):
    """Raised when ``.claudeignore`` is a symlink instead of a regular file.

    ``Path.read_text()`` / ``Path.write_text()`` both follow symlinks, so a
    ``.claudeignore`` replaced with a symlink would let a migration read or
    clobber whatever path it points to (issue #627, sibling of
    ``GitignorePathError``'s fix for the same class of bug in ``.gitignore``,
    #582/#618). Defined here rather than in the migration module itself so
    its identity survives ``auto_discover_migrations()``'s
    ``importlib.reload()`` of ``m_*.py`` modules -- ``base.py`` is the one
    migration-package module that reload deliberately skips (see the
    docstring in ``auto_discover_migrations()``), which is exactly why
    :class:`MigrationResult` and :class:`PartialWrite` live here too.
    """


class MigrationStateUnreadableError(Exception):
    """Raised when a migration cannot read the project state it must evaluate.

    ``detect()`` returning ``False`` means "project already in target state";
    the runner records that as a skip and may then stamp the project version
    past the migration, after which it is never re-considered. A migration
    whose input (e.g. a malformed ``charter.yaml``) cannot be parsed has not
    proven that, so it raises this instead and the runner records a FAILURE
    and leaves the version untouched -- the same fail-closed contract as
    ``GitignorePathError``. Lives in ``base.py`` so its identity survives the
    ``importlib.reload()`` in ``auto_discover_migrations()``.
    """


@dataclass(frozen=True)
class PartialWrite:
    """A single file a migration persisted before a non-atomic abort (FR-005).

    A migration that walks a corpus mission-by-mission (e.g. the runtime-state
    backfill) is intentionally *not* transactional across missions — there is no
    cross-mission rollback primitive — so an abort mid-walk leaves the missions
    already processed on disk. This record is the machine-readable account of
    one such write: the mission it belongs to and the absolute path written, so
    an operator (or a caller) can enumerate the on-disk residue instead of
    guessing at it. See :attr:`MigrationResult.partial_writes`.
    """

    mission: str
    path: str


@dataclass
class MigrationResult:
    """Result of a migration operation."""

    success: bool
    changes_made: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    manual_review_required: bool = False
    preserved_paths: list[str] = field(default_factory=list)
    #: The declared detect-input predecessors a DRY RUN used to predict this verdict
    #: (#6552): the migrations whose writes make ``detect()`` select this migration, and
    #: which the same run reported (or predicted) applied before it. Empty for every
    #: direct verdict, so a consumer can tell a prediction from a detection. Set only
    #: under ``dry_run``; a real run decides from the tree itself.
    predicted_after: tuple[str, ...] = ()
    #: Files already persisted when a non-atomic migration aborted mid-walk
    #: (FR-005). Empty on a clean run; populated on abort so the partial write is
    #: never silent. Each entry names one mission and one absolute file path.
    partial_writes: list[PartialWrite] = field(default_factory=list)


class BaseMigration(ABC):
    """Base class for all migrations.

    Migrations should:
    1. Be idempotent (safe to run multiple times)
    2. Check preconditions before applying
    3. Report what changes were made
    4. Handle dry-run mode
    """

    # Migration identifier (e.g., "0.6.5_commands_rename")
    # Format: {version}_{short_description}
    migration_id: str = ""

    # Human-readable description
    description: str = ""

    # Target version this migration brings project to
    target_version: str = ""

    # Whether the migration should also run inside `.worktrees/*` checkouts
    # when the upgrade runner is invoked with include_worktrees=True.
    runs_on_worktrees: bool = True

    #: The migration resolves the canonical repo root
    #: (``kernel.repo_root.resolve_canonical_repo_root``), directly or through
    #: ``charter.activation.*``, which raises ``NotInsideRepositoryError`` for a
    #: project outside any git repository (#6539). A migration author who calls
    #: it sets this True; the runner (and the ``upgrade --dry-run --verbose``
    #: preview) then skips the migration BEFORE ``detect()`` when the project is
    #: not inside a repository, records nothing in the ledger, and selects it
    #: again on a run inside one. An executed audit
    #: (``test_requires_git_repository_audit``) fails for a caller that omits it.
    requires_git_repository: ClassVar[bool] = False

    #: The migration's effect lives OUTSIDE version control -- clone-local state
    #: such as ``.git/info/exclude``, ``git config --local`` or ``.git/hooks``.
    #: The tracked, pushed ``metadata.yaml`` ledger records one clone's local
    #: state yet propagates to every clone, so a recorded ledger is NOT
    #: authoritative for these: a pulled clone that lacks the effect would
    #: otherwise skip the migration forever (#6233). When True,
    #: the skip decision went to this checkout's own ``detect()`` instead of
    #: trusting the ledger. The default
    #: is False, so a TRACKED-effect migration stays recorded-once-and-skipped.
    #: Requires an idempotent ``apply()`` (reselection re-applies it): see
    #: ADR ``2026-07-07-1`` and the ``test_clone_local_migration_idempotent``
    #: gate.
    clone_local_effect: ClassVar[bool] = False

    #: The ``migration_id`` of the shipped migration this one replaces, when this
    #: migration is a *successor* that re-implements the same repair (#6669,
    #: #6688). While that predecessor's recorded outcome does not prove the
    #: repair ran (no ``success`` record and no pending adoption that will write
    #: one), this migration's own record does not settle it: first adoption can
    #: stamp a ``success`` for an id whose predecessor recorded ``failed`` or
    #: ``skipped``, and retrying is exactly what the predecessor itself would do
    #: (ADR ``2026-10-17-1`` §3). :meth:`detect` stays the idempotency guard, so
    #: a repair that genuinely completed is re-evaluated, never re-applied. The
    #: cost is one ``detect()`` per run for as long as the predecessor is not
    #: ``success`` — including a predecessor whose own ``skipped`` was a real
    #: "not applicable" — which is the same re-evaluation a ``skipped`` successor
    #: already gets. Nothing is written and nothing re-applies: no Mission file
    #: changes, and a held ``success`` is never downgraded to ``skipped``. The
    #: default is empty, which leaves every ordinary migration's settlement and
    #: reselection untouched.
    predecessor_id: ClassVar[str] = ""

    #: The stable drift key (ADR ``2026-10-17-1`` §4). Empty by default, in which
    #: case the ledger falls back to :attr:`migration_id`. Declare an explicit
    #: ``identity`` only when a migration's drift should be tracked under a name
    #: that outlives a rename of its ``migration_id``. The WP01 ledger reaches it
    #: by defensive ``getattr``, so it works whether or not a subclass sets it.
    identity: ClassVar[str] = ""

    #: The source files whose bytes define this migration's ``content_hash``
    #: (ADR ``2026-10-17-1`` §4). Empty (the default) means "the migration's own
    #: defining module file"; a non-empty tuple names module-relative or absolute
    #: files whose sorted-concatenated bytes are hashed (deterministic regardless
    #: of declaration order). Audit-only: a hash mismatch is surfaced read-only
    #: and never re-selects or re-applies the migration.
    content_hash_sources: ClassVar[tuple[str, ...]] = ()

    #: The migration ids whose application, EARLIER IN THE SAME RUN, changes state
    #: this migration's :meth:`detect` reads (#6552). A dry run applies nothing, so
    #: every ``detect()`` would otherwise answer for the pre-run tree and report a
    #: migration the real run applies as ``not needed``. With this declaration the
    #: runner reports the dependent as applied once a declared predecessor has been
    #: reported applied in the same dry run, which is the verdict the real run reaches.
    #:
    #: The declaration asserts that the predecessor's write LANDS in every project where
    #: both migrations apply. A predecessor whose ``apply()`` conditions the write it is
    #: being trusted for (for example a clone-local git-config write skipped outside a
    #: repository) makes a prediction possible where the real run would skip.
    #:
    #: It is DETECT-INPUT metadata, never an execution-order authority:
    #: ``order_manifest.txt`` owns order (ADR ``2026-10-17-1`` §2), this declaration
    #: reorders nothing, and a real run never consults it (there the predecessor has
    #: already written, so ``detect()`` answers for itself). An id that is not in this
    #: run's selection, or is unknown to the registry, changes nothing. Leave it empty
    #: unless ``detect()`` genuinely reads the predecessor's write; an empty declaration
    #: keeps the honest ``not needed on the current tree`` dry-run wording. A migration
    #: already shipped in a release declares its predecessors in ``runner.SEQUENCED_AFTER``
    #: instead, so its module stays byte-identical (DIRECTIVE_044).
    sequenced_after: ClassVar[tuple[str, ...]] = ()

    #: The migration adopts the ledger: it records other migrations as settled
    #: when it applies (ADR ``2026-10-17-1`` §6, Amendment 2026-10-20). Selection
    #: never caps it at the run's requested target (an upgrade to an older
    #: target must still adopt, or its own records would hide the adoption for
    #: good), and while it is unsettled, selection treats the ids
    #: :meth:`adoption_settled_ids` returns as already settled, so a preview or
    #: dry run lists what the real run will apply (#6431).
    ledger_adoption: ClassVar[bool] = False

    def adoption_settled_ids(self, project_path: Path) -> frozenset[str]:  # noqa: ARG002 -- hook; the default settles nothing
        """The migration ids this ledger-adoption migration will record as ``success`` when it applies."""
        return frozenset()

    @abstractmethod
    def detect(self, project_path: Path) -> bool:
        """Detect if this migration is needed based on project state.

        Returns True if the project has the OLD state that needs migration.
        This is used for heuristic detection when metadata is missing.

        Args:
            project_path: Root of the project (.kittify parent)

        Returns:
            True if migration is needed
        """

    @abstractmethod
    def can_apply(self, project_path: Path) -> tuple[bool, str]:
        """Check if migration can be safely applied.

        Args:
            project_path: Root of the project

        Returns:
            (can_apply, reason) - True if safe, False with explanation if not
        """

    @abstractmethod
    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:
        """Apply the migration.

        Args:
            project_path: Root of the project (.kittify parent)
            dry_run: If True, only simulate changes

        Returns:
            MigrationResult with details of what was changed
        """


class SupersededMigration(BaseMigration):
    """A migration kept only as a recorded no-op so upgrade history stays meaningful.

    Its module, class and ``migration_id`` stay registered, but ``detect()``
    is always False, so the runner records it as ``skipped / "Not
    applicable"`` and never applies it. ``superseded_by`` names what replaced it.
    """

    superseded_by: ClassVar[str] = ""

    def detect(self, project_path: Path) -> bool:  # noqa: ARG002 -- superseded: never needed, whatever the project holds
        return False

    def can_apply(self, project_path: Path) -> tuple[bool, str]:  # noqa: ARG002 -- superseded: refused for every project
        return False, self.superseded_by

    def apply(self, project_path: Path, dry_run: bool = False) -> MigrationResult:  # noqa: ARG002 -- superseded: a no-op for every project
        return MigrationResult(success=True, warnings=[self.superseded_by])
