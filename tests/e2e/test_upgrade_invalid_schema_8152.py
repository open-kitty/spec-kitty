"""#8152: the upgrade previews and the real run agree on invalid project metadata.

Operator ruling 2026-12-13 ("upgrade repairs, reported"): ``spec-kitty upgrade`` is the
repair route for a ``schema_version`` that is not a valid stamp. The real run migrates
and records the schema it supports, and says so. The previews report that upgrade, not a
corrupt-metadata refusal, and each of them (``--dry-run``, ``--dry-run --json`` and
``--plan-json``) names the stamp write. Establishing an absent stamp is reported apart
from replacing an invalid one. A ``metadata.yaml`` that is not valid YAML is refused with
exit 6 before any migration, and the previews report that refusal.

Before the fix, for ``schema_version: -5`` both JSON previews reported
``BLOCK_PROJECT_CORRUPT``/exit 6 while the real run migrated (exit 0) and overwrote the
value without a word. For unparseable YAML on a project with a migration ledger, both
previews reported the upgrade as ready, while the real run applied a migration and then
failed with a traceback.

Drives the real ``spec-kitty`` CLI by subprocess.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest


pytestmark = [pytest.mark.e2e, pytest.mark.git_repo]


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def _project(root: Path, metadata_text: str | None, *, ledger: bool = False) -> Path:
    """A committed project; ``None`` leaves ``.kittify/metadata.yaml`` out."""
    root.mkdir()
    _git(root, "init", "-q", "--initial-branch=main")
    _git(root, "config", "user.email", "e2e@example.com")
    _git(root, "config", "user.name", "E2E Test")
    kittify = root / ".kittify"
    kittify.mkdir()
    if metadata_text is not None:
        (kittify / "metadata.yaml").write_text(metadata_text, encoding="utf-8")
    if ledger:
        # A project a 4.x release upgraded records its migrations here; with no readable
        # version, the ledger is what lets it past the 3.2.7 floor.
        record = {"id": "4.0.0rc8_backfill_migration_ledger", "applied_at": "2026-12-01T00:00:00+00:00", "result": "success", "cli_version": "4.0.0rc8"}
        (kittify / "migration-ledger.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "project")
    return root


_NOT_UTF8 = b'spec_kitty:\n  version: "4.0.0rc8"\n  schema_version: 3\n  note: caf\xe9\n'


def _not_utf8_project(root: Path) -> Path:
    """A project a 4.x release upgraded whose ``metadata.yaml`` then gained a stray Latin-1 byte."""
    project = _project(root, 'spec_kitty:\n  version: "4.0.0rc8"\n  schema_version: 3\n', ledger=True)
    (project / ".kittify" / "metadata.yaml").write_bytes(_NOT_UTF8)
    _git(project, "commit", "-qam", "a Latin-1 byte")
    return project


def test_read_only_reports_still_run_on_unreadable_metadata(tmp_path: Path, run_cli) -> None:
    """Operator ruling 2026-12-14: unreadable metadata refuses what changes the project, not a report of it."""
    project = _not_utf8_project(tmp_path / "p")

    status = run_cli(project, "agent", "tasks", "status", "--mission", "none")
    ledger = run_cli(project, "migrate", "ledger")
    preview = run_cli(project, "migrate", "backfill-identity", "--dry-run")

    reported = status.stdout + status.stderr
    assert 'No mission found for handle "none"' in reported and "unreadable" not in reported, reported
    for surface, run in {"migrate ledger": ledger, "migrate backfill-identity --dry-run": preview}.items():
        assert run.returncode == 0, f"{surface}: {run.stdout}{run.stderr}"
    for run in (status, ledger, preview):
        assert "Traceback" not in run.stdout + run.stderr and "internal error" not in run.stdout + run.stderr, run.stdout + run.stderr
    assert _git(project, "status", "--porcelain", "--ignored") == "", "a report changed the checkout"
