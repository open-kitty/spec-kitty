"""The consolidation entry preflight names the Events services' storage (T089).

``consolidate`` advances the repository root checkout with ``reset --hard``. A ledger the write
service appended to in a committed ``kitty-events/`` would be reverted by that reset, losing rows the
service already acknowledged, so a tracked change there is refused by name before anything moves;
an untracked storage folder survives the reset and passes.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from specify_cli.consolidation.entry_preflight import _pre_mutation_safety_preflight, _refuse_uncommitted_service_storage
from specify_cli.git.destructive_guard import MERGE_UNSAFE_PRIMARY_DIRTY, DestructiveOpRefused
from tests.consolidation._divergent_shapes import shape_mismatched_mid8

pytestmark = [pytest.mark.fast]

_LEDGER = "kitty-events/01M5Z6N54A59R5FVKJRAGZNTVK/status.events.jsonl"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "commit.gpgsign", "false")
    (root / "README.md").write_text("x\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "seed")
    return root


def _write_ledger(repo: Path, body: str) -> None:
    path = repo / _LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_an_appended_committed_ledger_is_refused_with_the_commit_remedy(repo: Path) -> None:
    _write_ledger(repo, '{"event_id": "01M5Z7A1B2C3D4E5F6G7H8J9KM"}\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "ledgers")
    with (repo / _LEDGER).open("a", encoding="utf-8") as handle:
        handle.write('{"event_id": "01M5Z7A1B2C3D4E5F6G7H8J9KN"}\n')

    with pytest.raises(DestructiveOpRefused) as excinfo:
        _refuse_uncommitted_service_storage(repo)

    assert excinfo.value.error_code == MERGE_UNSAFE_PRIMARY_DIRTY
    assert "kitty-events/" in str(excinfo.value)
    assert (repo / _LEDGER).read_text(encoding="utf-8").count("\n") == 2  # nothing was touched


def test_an_untracked_storage_folder_and_other_dirt_are_left_to_the_ordinary_guard(repo: Path) -> None:
    _write_ledger(repo, "{}\n")
    (repo / "README.md").write_text("changed\n", encoding="utf-8")  # the residue-aware guard's concern, not this one

    _refuse_uncommitted_service_storage(repo)  # no refusal


def test_the_entry_preflight_says_to_commit_the_ledger(tmp_path: Path) -> None:
    """The ordinary dirty-checkout refusal would also offer to stash or revert it, which drops acknowledged rows."""
    mission = shape_mismatched_mid8(tmp_path)
    root = mission.repo_root
    _git(root, "checkout", "-q", mission.manifest.target_branch)
    _write_ledger(root, "{}\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "ledgers")

    def preflight() -> None:
        _pre_mutation_safety_preflight(
            root,
            mission.manifest.mission_slug,
            mission.manifest.target_branch,
            mission.manifest,
            mission.feature_dir,
            remove_worktree=True,
            teardown_coordination=False,
        )

    preflight()  # a committed ledger with nothing new goes on
    _write_ledger(root, "{}\n{}\n")

    with pytest.raises(DestructiveOpRefused, match="commit the Events services' storage folder"):
        preflight()
