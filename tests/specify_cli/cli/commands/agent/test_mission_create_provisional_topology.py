"""S7 create half (#7282, FR-051, FR-052, FR-058, FR-060): ``create`` without ``--topology``.

ADR ``2026-11-06-3`` Decision 1 and Decision 4: ``agent mission create`` with no
``--topology`` mints exactly one Mission topic branch, ``kitty/mission-<slug>-<mid8>``,
whatever the target's protection. It creates no lane, no lane or coordination worktree
and no coordination branch, checks the topic branch out in a worktree of the Mission's
own (#7909), and records the provisional representation in ``meta.json``:

- ``topology: single_branch``, ``mission_branch: <topic>``;
- ``topology_source: default``, ``topology_settled: false``.

An explicit ``--topology`` (``topology_source: explicit``) and ``--owned-checkout``
(``topology_source: owned_checkout``) behave as before. Every test drives the real
``agent mission create`` entry point on a real git repository; each refusal is paired
with an accepting control (tactic ``acceptance-criteria-non-vacuity``).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

SLUG = "probe"
_TOPIC_PATTERN = re.compile(r"^kitty/mission-probe-[0-9A-Za-z]{8}$")
#: An unprotected target: ``main`` exists (the true Primary Branch), and ``work`` is
#: neither the primary nor a configured protected branch.
_UNPROTECTED_TARGET = "work"
_PROTECTED_TARGET = "main"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()


def _repo(tmp_path: Path, *, standing_on: str = _PROTECTED_TARGET) -> Path:
    """A provisioned spec-kitty repository root on ``main``, then on *standing_on*."""
    from tests._factories import provision_test_charter

    root = tmp_path / "repository_root"
    root.mkdir()
    (root / ".kittify").mkdir()
    provision_test_charter(root)
    (root / "kitty-specs").mkdir()
    (root / "kitty-specs" / ".gitkeep").write_text("", encoding="utf-8")
    _git(root, "init", "-q", "-b", _PROTECTED_TARGET)
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "user.email", "test@example.invalid")
    _git(root, "config", "commit.gpgsign", "false")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "init")
    if standing_on != _PROTECTED_TARGET:
        _git(root, "checkout", "-q", "-b", standing_on)
    return root


def _invoke(repo_root: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> Any:
    from typer.testing import CliRunner

    from specify_cli.cli.commands.agent.mission import app

    monkeypatch.chdir(repo_root)
    return CliRunner().invoke(app, ["create", "--mission-type", "software-dev", *args, "--json"])


def _payload(output: str) -> dict[str, Any]:
    payload = json.loads(output.strip().splitlines()[-1])
    assert isinstance(payload, dict)
    return payload


def _branches(repo_root: Path) -> set[str]:
    return set(_git(repo_root, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines())


def _worktrees(repo_root: Path) -> list[str]:
    return [line for line in _git(repo_root, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]


def _meta(payload: dict[str, Any]) -> dict[str, Any]:
    meta = json.loads(Path(str(payload["meta_file"])).read_text(encoding="utf-8"))
    assert isinstance(meta, dict)
    return meta


def _commit_scaffold(repo_root: Path, payload: dict[str, Any]) -> None:
    """Commit the scaffolded spec, as ``/spec-kitty.specify`` would, so the checkout is clean."""
    held = Path(str(payload["mission_dir"]))
    _git(held, "add", ".")
    _git(held, "commit", "-qm", "spec")


def _stand_on_the_mission_branch(repo_root: Path, payload: dict[str, Any]) -> None:
    """The repository root checkout is on the Mission branch, as every Mission created up to 4.0.0 left it."""
    _git(repo_root, "worktree", "remove", str(Path(str(payload["mission_dir"])).parents[1]))
    _git(repo_root, "switch", "-q", str(payload["mission_branch"]))


# ---------------------------------------------------------------------------
# #7909: the summary names the branch the command started on
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("standing_on", "extra", "target"),
    [
        (_PROTECTED_TARGET, (), _PROTECTED_TARGET),
        (_UNPROTECTED_TARGET, (), _UNPROTECTED_TARGET),
        (_PROTECTED_TARGET, ("--start-branch", "feat/x"), "feat/x"),
        (_PROTECTED_TARGET, ("--topology", "lanes_with_coord", "--target-branch", "other"), "other"),
    ],
)
def test_branch_strategy_summary_names_the_branch_create_started_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, standing_on: str, extra: tuple[str, ...], target: str
) -> None:
    repo_root = _repo(tmp_path, standing_on=standing_on)
    _git(repo_root, "branch", "other")

    result = _invoke(repo_root, monkeypatch, SLUG, "--branch-strategy", "already-confirmed", *extra)

    assert result.exit_code == 0, result.output
    payload = _payload(result.output)
    now_on = _git(repo_root, "branch", "--show-current")
    assert payload["current_branch"] == now_on
    assert (now_on != standing_on) is bool(extra)  # only an explicit topology or start branch moves the caller's checkout
    for summary in (payload["branch_strategy_summary"], payload["branch_context"]["branch_strategy_summary"]):
        assert f"Current branch at workflow start: {standing_on}. " in summary
        assert (f"The checkout is now on: {now_on}. " in summary) is bool(extra)
        assert f"Completed changes must merge into {target}." in summary


def test_branch_strategy_summary_says_when_create_started_on_a_detached_head(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = _repo(tmp_path)
    _git(repo_root, "checkout", "-q", "--detach")

    result = _invoke(repo_root, monkeypatch, SLUG, "--branch-strategy", "already-confirmed", "--start-branch", "feat/x")

    assert result.exit_code == 0, result.output
    assert "Current branch at workflow start: (detached HEAD). The checkout is now on: feat/x. " in _payload(result.output)["branch_strategy_summary"]


# ---------------------------------------------------------------------------
# FR-051: one topic branch, nothing else, on both targets
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("target", [_PROTECTED_TARGET, _UNPROTECTED_TARGET], ids=["protected", "unprotected"])
def test_create_without_topology_mints_only_topic_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    repo_root = _repo(tmp_path, standing_on=target)
    branches_before = _branches(repo_root)
    worktrees_before = _worktrees(repo_root)

    result = _invoke(repo_root, monkeypatch, SLUG)

    assert result.exit_code == 0, result.output
    payload = _payload(result.output)
    new_branches = _branches(repo_root) - branches_before
    assert len(new_branches) == 1, new_branches
    (topic,) = new_branches
    assert _TOPIC_PATTERN.match(topic), topic
    own = repo_root / ".worktrees" / f"{payload['mission_slug']}-coord"
    assert _worktrees(repo_root) == [*worktrees_before, f"worktree {own}"]
    assert _git(own, "rev-parse", "--abbrev-ref", "HEAD") == topic
    assert _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD") == target
    assert _git(repo_root, "status", "--porcelain", "--", "kitty-specs") == ""

    meta = _meta(payload)
    assert meta["topology"] == "single_branch"
    assert meta["mission_branch"] == topic
    assert meta["target_branch"] == target
    assert meta["topology_source"] == "default"
    assert meta["topology_settled"] is False
    assert "coordination_branch" not in meta
    assert payload["coordination_branch"] is None


def test_explicit_topology_coord_still_creates_coord_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Positive control: an explicit coordination topology still mints its coordination branch."""
    repo_root = _repo(tmp_path)
    branches_before = _branches(repo_root)

    result = _invoke(repo_root, monkeypatch, SLUG, "--topology", "coord")

    assert result.exit_code == 0, result.output
    payload = _payload(result.output)
    meta = _meta(payload)
    assert meta["topology"] == "coord"
    assert meta["topology_source"] == "explicit"
    assert "topology_settled" not in meta
    assert "create_return_branch" not in meta
    coordination_branch = meta["coordination_branch"]
    assert coordination_branch in _branches(repo_root) - branches_before
    assert _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD") == _PROTECTED_TARGET


def test_owned_checkout_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-052: ``--owned-checkout`` stays a settled ``single_branch`` create in that checkout."""
    repo_root = _repo(tmp_path)
    owned = tmp_path / "owned"
    _git(repo_root, "worktree", "add", "-q", "-b", "owned-branch", str(owned))
    branches_before = _branches(repo_root)

    result = _invoke(repo_root, monkeypatch, SLUG, "--owned-checkout", str(owned))

    assert result.exit_code == 0, result.output
    payload = _payload(result.output)
    meta = _meta(payload)
    assert meta["topology"] == "single_branch"
    assert meta["topology_source"] == "owned_checkout"
    assert "topology_settled" not in meta
    assert "mission_branch" not in meta
    assert payload["topology_provisional"] is False
    assert _branches(repo_root) == branches_before
    assert _git(owned, "rev-parse", "--abbrev-ref", "HEAD") == "owned-branch"


# ---------------------------------------------------------------------------
# FR-060: --commit-to-target needs an explicit single_branch
# ---------------------------------------------------------------------------


def test_commit_to_target_still_requires_explicit_single_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = _repo(tmp_path)
    branches_before = _branches(repo_root)

    refused = _invoke(repo_root, monkeypatch, SLUG, "--commit-to-target")

    assert refused.exit_code == 1, refused.output
    assert "--topology single_branch" in _payload(refused.output)["error"]
    assert _branches(repo_root) == branches_before
    assert _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD") == _PROTECTED_TARGET

    accepted = _invoke(repo_root, monkeypatch, SLUG, "--topology", "single_branch", "--commit-to-target")

    assert accepted.exit_code == 0, accepted.output
    meta = _meta(_payload(accepted.output))
    assert meta["commit_to_target"] is True
    assert meta["topology_source"] == "explicit"
    assert "mission_branch" not in meta
    assert _branches(repo_root) == branches_before


# ---------------------------------------------------------------------------
# FR-058 create half: the JSON payload marks the provisional topology
# ---------------------------------------------------------------------------


def test_create_json_marks_provisional(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = _repo(tmp_path)

    default = _payload(_invoke(repo_root, monkeypatch, SLUG).output)

    assert default["topology"] == "single_branch"
    assert default["topology_source"] == "default"
    assert default["topology_provisional"] is True
    assert isinstance(default["mission_branch"], str)
    assert _TOPIC_PATTERN.match(default["mission_branch"])

    _commit_scaffold(repo_root, default)
    # An unprotected target: a lanes create on protected main refuses (#7632).
    _git(repo_root, "branch", "lanes-target", _PROTECTED_TARGET)
    explicit = _payload(_invoke(repo_root, monkeypatch, "other", "--topology", "lanes", "--target-branch", "lanes-target").output)

    assert explicit["topology"] == "lanes"
    assert explicit["topology_source"] == "explicit"
    assert explicit["topology_provisional"] is False


def test_create_lanes_on_protected_target_refuses_with_named_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#7632 (operator ruling 2026-11-13): refused before any write, with the code and both remedies."""
    repo_root = _repo(tmp_path)
    branches_before = _branches(repo_root)
    specs_before = sorted(p.name for p in (repo_root / "kitty-specs").glob("*"))

    result = _invoke(repo_root, monkeypatch, SLUG, "--topology", "lanes", "--target-branch", _PROTECTED_TARGET)

    assert result.exit_code != 0, result.output
    payload = _payload(result.output)
    assert payload["error_code"] == "LANES_PROTECTED_TARGET_REFUSED"
    assert "--target-branch" in payload["error"]
    assert "--topology lanes_with_coord" in payload["error"]
    assert _branches(repo_root) == branches_before
    assert sorted(p.name for p in (repo_root / "kitty-specs").glob("*")) == specs_before


# ---------------------------------------------------------------------------
# create_return_branch: only a create that moved the write checkout records one
# ---------------------------------------------------------------------------


def test_a_default_create_records_no_return_branch_and_moves_no_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = _repo(tmp_path)

    first = _payload(_invoke(repo_root, monkeypatch, SLUG).output)
    on_target = _meta(first)
    assert "create_return_branch" not in on_target
    _commit_scaffold(repo_root, first)

    # From a branch that is not the target: that branch stays checked out.
    _git(repo_root, "checkout", "-q", "-b", "elsewhere", _PROTECTED_TARGET)
    elsewhere = _meta(_payload(_invoke(repo_root, monkeypatch, "second", "--target-branch", _PROTECTED_TARGET).output))

    assert elsewhere["target_branch"] == _PROTECTED_TARGET
    assert "create_return_branch" not in elsewhere
    assert _git(repo_root, "branch", "--show-current") == "elsewhere"
    assert elsewhere["mission_branch"] != on_target["mission_branch"]


# ---------------------------------------------------------------------------
# research R-6 risk (IC-13): never target another Mission's topic branch
# ---------------------------------------------------------------------------


def test_create_target_never_resolves_to_another_missions_topic_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = _repo(tmp_path)
    first = _payload(_invoke(repo_root, monkeypatch, "alpha").output)
    first_topic = first["mission_branch"]
    _commit_scaffold(repo_root, first)
    _stand_on_the_mission_branch(repo_root, first)

    result = _invoke(repo_root, monkeypatch, "beta")

    assert result.exit_code == 0, result.output
    second = _payload(result.output)
    meta = _meta(second)
    assert meta["target_branch"] == _PROTECTED_TARGET
    assert meta["target_branch"] != first_topic
    second_topic = meta["mission_branch"]
    # The second topic branch is cut from the Primary Branch, not from alpha's topic branch.
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", first_topic, second_topic], cwd=repo_root, check=False)
    assert ancestor.returncode == 1, "the second Mission's topic branch must not carry the first Mission's commits"
    # R1: the replacement is reported, naming the replaced branch, its owner, the choice and the remedy.
    assert second["target_replacement"] == {
        "replaced_branch": first_topic,
        "owning_mission": first["mission_slug"],
        "target_branch": _PROTECTED_TARGET,
        "remedy": "Pass --target-branch <branch> to choose the target.",
    }


def test_create_target_replacement_is_announced_in_human_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R1: the human output names the replaced branch, its owning Mission, the target and the remedy."""
    from typer.testing import CliRunner

    from specify_cli.cli.commands.agent.mission import app

    repo_root = _repo(tmp_path)
    first = _payload(_invoke(repo_root, monkeypatch, "alpha").output)
    _commit_scaffold(repo_root, first)
    _stand_on_the_mission_branch(repo_root, first)

    result = CliRunner().invoke(app, ["create", "--mission-type", "software-dev", "beta"], terminal_width=400)

    assert result.exit_code == 0, result.output
    flat = " ".join(result.output.split())
    assert f"The checked-out branch {first['mission_branch']} is Mission {first['mission_slug']}'s branch" in flat
    assert f"this Mission targets {_PROTECTED_TARGET} instead" in flat
    assert "Pass --target-branch <branch> to choose the target." in flat


def test_create_without_replacement_reports_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Control: a create on an ordinary branch replaces nothing and reports no replacement."""
    repo_root = _repo(tmp_path)

    payload = _payload(_invoke(repo_root, monkeypatch, "alpha").output)

    assert payload["target_replacement"] is None


def test_target_branch_help_describes_the_guard() -> None:
    """R1: ``--target-branch`` help no longer claims the target always defaults to the current branch."""
    from typer.testing import CliRunner

    from specify_cli.cli.commands.agent.mission import app

    flat = " ".join(CliRunner().invoke(app, ["create", "--help"], env={"COLUMNS": "400"}).output.split())
    assert "defaults to current branch)" not in flat
    assert "another Mission's branch" in flat


def test_explicit_target_branch_naming_a_topic_branch_is_honoured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Control: the guard only replaces an IMPLICIT target; an explicit --target-branch wins."""
    repo_root = _repo(tmp_path)
    first = _payload(_invoke(repo_root, monkeypatch, "alpha").output)
    first_topic = first["mission_branch"]
    _commit_scaffold(repo_root, first)

    meta = _meta(_payload(_invoke(repo_root, monkeypatch, "beta", "--target-branch", first_topic).output))

    assert meta["target_branch"] == first_topic
