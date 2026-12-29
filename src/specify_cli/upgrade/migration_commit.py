"""The upgrade-only part of the auto-commit: what the migration chain adds to the baseline commit.

The baseline-diff commit itself (the baseline, the commit set, the commit) lives in
:mod:`specify_cli.git.baseline_commit`, which ``spec-kitty init`` uses too. What stays
here serves only ``spec-kitty upgrade``'s migration run: the reasons a failed run or a
failed repair leaves its changes uncommitted, the wording for files a migration held
for manual review (#8191), and the worktree fan-out's commit gate.
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path

from kernel.paths import to_posix

from specify_cli.core.agent_config import get_auto_commit_default

FAILED_RUN_LEFT_UNCOMMITTED_WARNING = (
    "The upgrade failed, so its changes were left uncommitted — review them, then re-run `spec-kitty upgrade` or commit them yourself."
)

REPAIR_ERRORS_LEFT_UNCOMMITTED_WARNING = (
    "Activation or repair preparation reported errors, so the upgrade changes were left uncommitted — review them and commit them yourself."
)

# Format strings: the first MUST start with ``Skipped auto-commit`` (a documented
# substring of the held-files-and-no-commit message).
HELD_FOR_REVIEW_SKIPPED_COMMIT_WARNING = "Skipped auto-commit of {count} file(s) held for manual review: {paths}"

HELD_FOR_REVIEW_NOT_COMMITTED_WARNING = "Held for manual review (not committed): {paths}"

#: #8191: a migration may write a file and still ask for it to be reviewed (``.gitignore``
#: by ``4.0.0rc8_narrow_agent_gitignore``); when the commit carries it, say so.
HELD_FOR_REVIEW_COMMITTED_WARNING = "Changed by this upgrade and included in its commit; review them: {paths}"


def _checkout_relative(checkout: Path, path: str | Path) -> str:
    """*path* as the checkout-relative POSIX path a commit list holds (an absolute path under *checkout* is relativized)."""
    candidate = Path(path)
    if candidate.is_absolute():
        # Resolve the parent only: a held file that is itself a symlink keeps its own name, as git commits the link.
        with suppress(ValueError):
            candidate = (candidate.parent.resolve() / candidate.name).relative_to(checkout.resolve())
    return to_posix(candidate)


def held_for_review_warnings(
    checkout: Path,
    held_paths: Iterable[str | Path],
    *,
    committed: bool,
    committed_paths: Iterable[str],
) -> list[str]:
    """The warnings naming files a migration asked the operator to review, worded by what the commit did (#8191).

    The one rule for the main checkout and every upgraded worktree. Nothing committed:
    one "skipped auto-commit" line. A commit landed: held files it does not carry are
    "not committed", and held files it does carry (a migration wrote them and still asked
    for a review) are named as committed, never as held back.
    """
    held = sorted({_checkout_relative(checkout, path) for path in held_paths})
    if not held:
        return []
    if not committed:
        return [HELD_FOR_REVIEW_SKIPPED_COMMIT_WARNING.format(count=len(held), paths=", ".join(held))]
    in_commit = {to_posix(Path(path)) for path in committed_paths}
    kept_out = [path for path in held if path not in in_commit]
    carried = [path for path in held if path in in_commit]
    warnings = []
    if kept_out:
        warnings.append(HELD_FOR_REVIEW_NOT_COMMITTED_WARNING.format(paths=", ".join(kept_out)))
    if carried:
        warnings.append(HELD_FOR_REVIEW_COMMITTED_WARNING.format(paths=", ".join(carried)))
    return warnings


def should_auto_commit_for_worktree(repo_root: Path, *, dry_run: bool) -> bool:
    """Decide whether the **worktree fan-out** should auto-commit upgrade churn.

    Identical in shape to :func:`should_auto_commit` (D-10): neither consults
    the main checkout's manual-review state. Held files are named per worktree
    by the runner and never suppress that worktree's commit (#5443).
    """
    if dry_run:
        return False
    return bool(get_auto_commit_default(repo_root))
