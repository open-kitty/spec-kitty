"""Commands run in a linked worktree leave the repository root checkout alone, or say what they did to it.

* #8864: ``mission-type add`` names the checkout it writes to, and supplies an owned
  checkout when asked, so an owned create finds the definition.
* #8866: ``agent mission create`` refuses a linked worktree before any git operation on
  the repository root checkout, and names the command that works there.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import _get_app
from tests._support.mission_definition import PINNED_DEFINITIONS

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_SUPPLIED = Path(".kittify") / "mission-types" / "software-dev"
_DEFINITION = PINNED_DEFINITIONS / "software-dev"
_PACK_ROOT = Path(__file__).resolve().parents[1] / "next" / "fixtures" / "lifecycles" / "foundation"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


@pytest.fixture
def root_and_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """An initialised project on ``main`` and a linked worktree on ``work1``, the current directory."""
    root, worktree = tmp_path / "root", tmp_path / "wt1"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false")):
        _git(root, "config", key, value)
    (root / ".kittify").mkdir()
    (root / ".kittify" / "config.yaml").write_text("agents:\n  available: [codex]\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "seed")
    _git(root, "worktree", "add", "-qb", "work1", str(worktree))
    monkeypatch.delenv("SPECIFY_REPO_ROOT", raising=False)
    monkeypatch.chdir(worktree)
    return root, worktree


def _run(*args: str) -> tuple[int, str]:
    result = CliRunner().invoke(_get_app(), list(args), catch_exceptions=False)
    return result.exit_code, result.output


def _create(slug: str, *extra: str) -> tuple[int, str]:
    return _run(
        "agent", "mission", "create", slug,
        "--mission-type", "software-dev",
        "--friendly-name", "A Mission",
        "--purpose-tldr", "Show that the worktree works.",
        "--purpose-context", "This Mission shows that a linked worktree can hold a Mission of its own.",
        "--branch-strategy", "already-confirmed",
        *extra,
    )  # fmt: skip


def _flat(output: str) -> str:
    """Console output without the line breaks the terminal width puts in."""
    return "".join(output.split())


def _payload(output: str) -> dict[str, object]:
    payload: dict[str, object] = json.loads(output[output.index("{") :])
    return payload


def test_add_from_a_linked_worktree_says_it_wrote_to_the_root_checkout(root_and_worktree: tuple[Path, Path]) -> None:
    root, worktree = root_and_worktree

    exit_code, output = _run("mission-type", "add", str(_DEFINITION))

    assert exit_code == 0, output
    assert (root / _SUPPLIED).is_dir()
    assert not (worktree / _SUPPLIED).exists()
    assert str(root) in _flat(output)
    assert _flat(f"--owned-checkout {worktree}") in _flat(output)


def test_the_printed_supply_command_runs_as_printed(root_and_worktree: tuple[Path, Path]) -> None:
    """The pack-root form keeps the options without which it does not find the type or grant its assets."""
    root, worktree = root_and_worktree

    exit_code, output = _run("mission-type", "add", str(_PACK_ROOT), "--mission-type", "software-dev", "--trust-assets")
    assert exit_code == 0, output
    printed = next(line.strip() for line in output.splitlines() if line.strip().startswith("spec-kitty mission-type add"))

    # Once the root checkout holds the type, the refusal names that copy and prints the same command.
    exit_code, output = _run("mission-type", "add", str(_PACK_ROOT), "--mission-type", "software-dev", "--trust-assets")
    assert exit_code == 1, output
    assert f"Already in the repository root checkout: {root}" in output
    assert printed in output

    exit_code, output = _run(*shlex.split(printed)[1:], "--json")
    assert exit_code == 0, output
    payload = _payload(output)
    assert payload["checkout"] == str(worktree)
    assert payload["supplied"][0]["execution_granted"] is True  # type: ignore[index]


def test_add_in_the_only_initialised_checkout_does_not_call_it_the_root(root_and_worktree: tuple[Path, Path]) -> None:
    root, worktree = root_and_worktree
    _git(root, "rm", "-rq", ".kittify")

    exit_code, output = _run("mission-type", "add", str(_DEFINITION))

    assert exit_code == 0, output
    assert (worktree / _SUPPLIED).is_dir()
    assert "root checkout" not in output


def test_create_names_the_worktree_from_its_subdirectory_and_keeps_its_path_intact(root_and_worktree: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    root, _worktree = root_and_worktree
    nested = root / ".claude" / "worktrees" / "a [b] c"
    _git(root, "worktree", "add", "-qb", "nested", str(nested))
    (nested / "sub").mkdir()
    monkeypatch.chdir(nested / "sub")

    exit_code, output = _create("delta")

    assert exit_code == 1, output
    assert f"--owned-checkout '{nested}'" in output


def test_add_from_the_root_checkout_prints_no_worktree_notice(root_and_worktree: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    root, _worktree = root_and_worktree
    monkeypatch.chdir(root)

    exit_code, output = _run("mission-type", "add", str(_DEFINITION))

    assert exit_code == 0, output
    assert "--owned-checkout" not in output


def test_add_json_names_the_checkout(root_and_worktree: tuple[Path, Path]) -> None:
    root, worktree = root_and_worktree

    exit_code, output = _run("mission-type", "add", str(_DEFINITION), "--json")
    assert exit_code == 0, output
    assert _payload(output)["checkout"] == str(root)

    exit_code, output = _run("mission-type", "add", str(_DEFINITION), "--json")
    assert exit_code == 1, output
    assert _payload(output)["checkout"] == str(root)

    exit_code, output = _run("mission-type", "add", str(_DEFINITION), "--owned-checkout", ".", "--json")
    assert exit_code == 0, output
    assert _payload(output)["checkout"] == str(worktree)


def test_a_definition_supplied_to_an_owned_checkout_is_the_one_its_create_reads(root_and_worktree: tuple[Path, Path]) -> None:
    """The refusal an owned create gives prints the command that clears it."""
    root, worktree = root_and_worktree
    owned = ("--owned-checkout", str(worktree), "--json")

    exit_code, output = _create("alpha", *owned)
    assert exit_code == 1, output
    refusal = _payload(output)
    assert refusal["error_code"] == "MISSION_DEFINITION_NOT_FOUND"
    assert f"spec-kitty mission-type add <path> --owned-checkout {worktree}" in str(refusal["error"])

    exit_code, output = _run("mission-type", "add", str(_DEFINITION), "--owned-checkout", str(worktree))
    assert exit_code == 0, output
    assert (worktree / _SUPPLIED).is_dir()
    assert _git(root, "status", "--porcelain") == ""

    exit_code, output = _create("alpha", *owned)
    assert exit_code == 0, output
    assert _git(root, "status", "--porcelain") == ""


def test_add_refuses_an_owned_checkout_that_is_the_repository_root(root_and_worktree: tuple[Path, Path]) -> None:
    root, _worktree = root_and_worktree

    exit_code, output = _run("mission-type", "add", str(_DEFINITION), "--owned-checkout", str(root), "--json")

    assert exit_code == 1, output
    assert _payload(output)["error"]["code"] == "OWNED_CHECKOUT_IS_REPOSITORY_ROOT"  # type: ignore[index]
    assert not (root / _SUPPLIED).exists()


@pytest.mark.parametrize("extra", [("--start-branch", "feat/x"), ("--topology", "lanes", "--target-branch", "other"), ()])
def test_create_refuses_a_linked_worktree_before_touching_the_root_checkout(root_and_worktree: tuple[Path, Path], extra: tuple[str, ...]) -> None:
    root, worktree = root_and_worktree
    _git(root, "branch", "other")
    reflog, branches = _git(root, "reflog"), _git(root, "branch", "--list")

    exit_code, output = _create("beta", *extra, "--json")

    assert _git(root, "reflog") == reflog
    assert _git(root, "branch", "--list") == branches
    assert exit_code == 1, output
    error = str(_payload(output)["error"])
    assert "Cannot create missions from inside a worktree" in error
    assert f"--owned-checkout {worktree}" in error


def test_create_from_a_lane_worktree_does_not_offer_it_as_an_owned_checkout(root_and_worktree: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """``--owned-checkout`` refuses a lane worktree, so the refusal must not advise it."""
    root, _worktree = root_and_worktree
    lane = root / ".worktrees" / "alpha-01MB9746-lane-a"
    _git(root, "worktree", "add", "-qb", "kitty/mission-alpha-01MB9746-lane-a", str(lane))
    monkeypatch.chdir(lane)

    exit_code, output = _create("gamma", "--json")

    assert exit_code == 1, output
    error = str(_payload(output)["error"])
    assert "Cannot create missions from inside a worktree" in error
    assert "--owned-checkout" not in error
