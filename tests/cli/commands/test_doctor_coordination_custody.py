"""``doctor coordination`` reads the Missions only a Mission branch holds through the custody service (#8841).

Driven through the real ``doctor`` Typer app, in real git repositories, with the custody service stubbed
at the contract (``tests/_support/custody_stub.py``): the stub says which refs hold which Mission, as the
service would. What the command owns is assured here:

* which holders it takes (a local ``kitty/mission-*`` branch that the Mission's own record names; not a
  lane branch, a remote-tracking branch or a branch that merely inherited the directory; #7552 FR-006/FR-007);
* a Mission is known by its ``mission_id``, so one a checkout holds is never reported as branch-only;
* ``--fix`` restores a branch-only Mission's worktree only under ``--mission``;
* what it reports when the service could not read a branch, or cannot be used at all: the scan is named
  as not performed, ``--fix`` does nothing for branch-only Missions, and nothing reads the branches instead.

How refs are read is the service's, assured by its own tests (``execution-service/``).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands import _coordination_doctor as cd
from specify_cli.cli.commands.doctor import app as doctor_app
from specify_cli.services import resolution
from specify_cli.services.custody import CUSTODY_ADDRESS_ENV
from tests._support.custody_stub import CustodyStub, addressed_custody_stub, contract_example

pytestmark = [pytest.mark.unit, pytest.mark.git_repo]

_RUNNER = CliRunner()

A_SLUG = "alpha-mission-01J6XW9K"
A_ID = "01J6XW9KABCDEFGHJKMNPQRSTV"
C_SLUG = "charlie-mission-01J7AAAA"
C_ID = "01J7AAAAABCDEFGHJKMNPQRSTV"
C_BRANCH = f"kitty/mission-{C_SLUG}"
C_REF = f"refs/heads/{C_BRANCH}"
C_META: dict[str, Any] = {
    "mission_slug": C_SLUG,
    "mission_id": C_ID,
    "mission_branch": C_BRANCH,
    "coordination_branch": C_BRANCH,
    "target_branch": "main",
    "topology": "lanes_with_coord",
    "topology_source": "default",
}
D_SLUG = "delta-mission-01J7BBBB"
D_ID = "01J7BBBBABCDEFGHJKMNPQRSTV"
D_BRANCH = "kitty/mission-elsewhere-01J7BBBB"
D_META = {"mission_slug": D_SLUG, "mission_id": D_ID, "mission_branch": D_BRANCH, "coordination_branch": D_BRANCH}
_LIST = "/api/v1/undertakings"
_NOT_PERFORMED = "COORDINATION_BRANCH_SCAN_NOT_PERFORMED"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def _commit_mission(repo: Path, meta: dict[str, Any]) -> None:
    mission_dir = repo / "kitty-specs" / meta["mission_slug"]
    mission_dir.mkdir(parents=True)
    (mission_dir / "spec.md").write_text("# spec\n")
    (mission_dir / "meta.json").write_text(json.dumps(meta))
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", meta["mission_slug"])


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository where Mission C exists only on its own Mission branch; no checkout holds that branch."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    for key, value in (("user.email", "t@x.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
        _git(root, "config", key, value)
    (root / "README.md").write_text("seed\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "seed")
    _git(root, "checkout", "-q", "-b", C_BRANCH)
    _commit_mission(root, C_META)
    _git(root, "checkout", "-q", "main")
    monkeypatch.setattr(cd, "locate_project_root", lambda: root)
    monkeypatch.chdir(root)
    for variable in CUSTODY_ADDRESS_ENV:
        monkeypatch.delenv(variable, raising=False)
    # A CLI that pins no custody build: without the stub no service can be started, whatever this checkout pins.
    monkeypatch.setattr(resolution, "pins_dir", lambda: None)
    return root


@pytest.fixture
def custody(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[CustodyStub]:
    """The custody service of *repo*, answering what the refs hold: Mission C on its branch, and D inherited there."""
    with addressed_custody_stub(repo, tmp_path, monkeypatch) as stub:
        stub.hold(C_ID, C_SLUG, C_REF, C_META)
        stub.hold(D_ID, D_SLUG, C_REF, D_META)  # a directory C's branch merely carries: D's record names another branch
        yield stub


def _invoke(*args: str) -> tuple[int, str]:
    result = _RUNNER.invoke(doctor_app, ["coordination", *args])
    return result.exit_code, result.output


def _findings(*args: str) -> tuple[int, list[dict[str, Any]]]:
    code, output = _invoke(*args, "--json")
    payload = json.loads(output)
    assert isinstance(payload, list), output
    return code, payload


def _codes(findings: list[dict[str, Any]]) -> list[str]:
    return [f["error_code"] for f in findings if f["error_code"]]


def _held_branches(repo: Path) -> str:
    return _git(repo, "worktree", "list", "--porcelain")


# ---------------------------------------------------------------------------
# The service answers: which Missions are branch-only, and what is done for them
# ---------------------------------------------------------------------------


def test_a_branch_only_mission_is_reported_with_its_missing_worktree(repo: Path, custody: CustodyStub) -> None:
    code, findings = _findings()

    missing = [f for f in findings if f["error_code"] == "COORDINATION_WORKTREE_MISSING"]
    assert [f["extra"].get("mission_slug") for f in missing] == [C_SLUG]
    assert D_SLUG not in json.dumps(findings)  # FR-007: an inherited directory is not attributed to C's branch
    assert _NOT_PERFORMED not in _codes(findings)
    assert code == 0
    assert not (repo / ".worktrees").exists()  # the report is read-only


def test_only_a_local_mission_branch_that_the_record_names_counts_as_its_holder(repo: Path, custody: CustodyStub) -> None:
    """A lane branch, a remote-tracking branch and any other branch hold the Mission without making it branch-only."""
    meta = {**C_META, "mission_slug": A_SLUG, "mission_id": A_ID, "mission_branch": f"kitty/mission-{A_SLUG}", "coordination_branch": f"kitty/mission-{A_SLUG}"}
    for ref in (f"refs/heads/kitty/mission-{A_SLUG}-lane-a", f"refs/remotes/origin/kitty/mission-{A_SLUG}", "refs/heads/release/4.0"):
        custody.hold(A_ID, A_SLUG, ref, meta)

    _code, findings = _findings()

    assert A_SLUG not in json.dumps(findings)
    assert not [path for path in custody.data_requests() if A_ID in path and "artefacts" in path]  # their records are not even read


def test_a_mission_a_checkout_holds_is_not_branch_only_whatever_its_directory_is_called(repo: Path, custody: CustodyStub) -> None:
    """Missions are compared by ``mission_id``: the root checkout holds C under another directory name."""
    _commit_mission(repo, {**C_META, "mission_slug": "renamed-directory"})

    _code, findings = _findings()

    missing = [f for f in findings if f["error_code"] == "COORDINATION_WORKTREE_MISSING"]
    assert [f["extra"].get("branch_only", False) for f in missing] == [False]  # reported once, as the checkout's Mission
    assert not [path for path in custody.data_requests() if path == f"{_LIST}/{C_ID}"]  # its holders are not asked for


@pytest.mark.parametrize("handle", [C_ID, C_ID[:8], C_SLUG])
def test_fix_with_mission_materializes_the_branch_only_missions_worktree(repo: Path, custody: CustodyStub, monkeypatch: pytest.MonkeyPatch, handle: str) -> None:
    code, output = _invoke("--fix", "--mission", handle)

    assert f"branch refs/heads/{C_BRANCH}" in _held_branches(repo), output
    assert code == 0, output

    # Once its coordination worktree holds it, the Mission is read from there and is no longer branch-only (FR-005).
    code, findings = _findings()
    assert "COORDINATION_WORKTREE_MISSING" not in _codes(findings)
    assert any(C_SLUG in f["message"] for f in findings if f["severity"] == "ok")
    assert code == 0

    # Without a service, a checkout's Mission is still named in full; only a mid8 leaves a namesake not ruled out.
    for variable in CUSTODY_ADDRESS_ENV:
        monkeypatch.delenv(variable)
    _code, findings = _findings("--mission", handle)
    assert (_NOT_PERFORMED in _codes(findings)) == (handle == C_ID[:8])


def test_all_missions_fix_does_not_restore_a_branch_only_worktree(repo: Path, custody: CustodyStub) -> None:
    """The worktree may have been removed on purpose, with the branch kept."""
    code, output = _invoke("--fix", "--all-missions", "--json")

    assert f"branch refs/heads/{C_BRANCH}" not in _held_branches(repo)
    assert f"--fix --mission {C_SLUG}" in output
    assert "COORDINATION_WORKTREE_NOT_RESTORED" in output
    assert code == 0, output


def test_a_mid8_shared_by_a_root_and_a_branch_only_mission_is_ambiguous(repo: Path, custody: CustodyStub) -> None:
    """A mid8 naming a root Mission and a branch-only one must not silently pick the root one."""
    root_meta = {"mission_slug": "root-mission-01J7AAAA", "mission_id": C_ID[:8] + "ZZZZZZZZZZZZZZZZZZ", "coordination_branch": "kitty/mission-never-created"}
    _commit_mission(repo, root_meta)
    before = (repo / "kitty-specs" / "root-mission-01J7AAAA" / "meta.json").read_bytes()

    code, output = _invoke("--fix", "--mission", C_ID[:8], "--json")

    assert code == 1, output
    assert "AMBIGUOUS_HANDLE" in output
    assert (repo / "kitty-specs" / "root-mission-01J7AAAA" / "meta.json").read_bytes() == before


def test_a_handle_nothing_answers_to_is_not_found_when_the_scan_was_performed(repo: Path, custody: CustodyStub) -> None:
    code, output = _invoke("--mission", "nope", "--json")

    assert code == 1
    assert json.loads(output)["error"]["code"] == "MISSION_NOT_FOUND"


# ---------------------------------------------------------------------------
# The service answers, but not for everything
# ---------------------------------------------------------------------------


def test_a_mission_branch_the_service_could_not_read_is_a_named_warning(repo: Path, custody: CustodyStub) -> None:
    """``incompleteRefs``: a Mission only such a branch holds is missing from the list, so the run says which branches."""
    custody.incomplete_refs.extend(["refs/heads/kitty/mission-broken-01J7CCCC", "refs/heads/kitty/mission-broken-01J7CCCC-lane-a", "refs/remotes/origin/old"])

    code, findings = _findings()

    (incomplete,) = [f for f in findings if f["error_code"] == "COORDINATION_BRANCH_SCAN_INCOMPLETE"]
    assert incomplete["severity"] == "warning"
    assert incomplete["extra"]["branches"] == ["kitty/mission-broken-01J7CCCC"]  # only the branches this scan asks about
    assert "COORDINATION_WORKTREE_MISSING" in _codes(findings)  # what could be read is still reported
    assert code == 0

    # A Mission that was not found may be on the unread branch: that is an error, never "not found".
    code, findings = _findings("--mission", "nope")
    assert [f["severity"] for f in findings if f["error_code"] == "COORDINATION_BRANCH_SCAN_INCOMPLETE"] == ["error", "warning"]
    assert code == 1

    # Nor is a namesake of a mid8 ruled out, whether a branch or the root checkout holds the match.
    _commit_mission(repo, {"mission_slug": A_SLUG, "mission_id": A_ID})
    for handle in (C_ID[:8], A_ID[:8]):
        _code, findings = _findings("--mission", handle)
        assert "COORDINATION_BRANCH_SCAN_INCOMPLETE" in _codes(findings), handle


@pytest.mark.parametrize("how", ["undecodable", "not_served", "held_twice"])
def test_a_record_that_cannot_be_read_on_a_mission_branch_is_a_warning_never_a_repair(repo: Path, custody: CustodyStub, how: str) -> None:
    content = f"{_LIST}/{C_ID}/artefacts/content?artefact=meta.json&revision={custody.revision_of(C_REF)}"
    if how == "undecodable":
        custody.answer(content, 200, b"{not json")
    elif how == "not_served":
        custody.answer(content, 415, contract_example("Problem.not-text"))
    else:
        custody.hold(C_ID, C_SLUG, C_REF, C_META, twice=True)

    code, findings = _findings("--fix", "--all-missions")

    unreadable = [f for f in findings if f["error_code"] == "COORDINATION_BRANCH_META_UNREADABLE"]
    assert [f["extra"]["branch"] for f in unreadable] == [C_BRANCH]
    assert "COORDINATION_WORKTREE_MISSING" not in _codes(findings)
    assert f"branch refs/heads/{C_BRANCH}" not in _held_branches(repo)
    assert code == 0

    code, findings = _findings("--fix", "--mission", C_SLUG)
    assert {(f["severity"], f["error_code"]) for f in findings} >= {
        ("error", "COORDINATION_BRANCH_SCAN_INCOMPLETE"),
        ("warning", "COORDINATION_BRANCH_META_UNREADABLE"),
    }
    assert code == 1


# ---------------------------------------------------------------------------
# No service: the scan is not performed, and nothing stands in for it
# ---------------------------------------------------------------------------


def test_without_a_service_the_report_says_the_scan_was_not_performed(repo: Path) -> None:
    code, output = _invoke()

    flat = " ".join(output.split())
    assert "was NOT performed" in flat
    assert "CUSTODY_SERVICE_UNAVAILABLE" in flat
    assert "no pin lockfile for custody-service was found" in flat  # the cause, from the launcher that tried to start one
    assert "execution-service/tools/install-local.sh" in flat and "SPEC_KITTY_CUSTODY_SERVICE_BINARY" in flat  # what does work until a build is released
    assert "SPEC_KITTY_CUSTODY_URL" in flat and "SPEC_KITTY_CUSTODY_TOKEN_FILE" in flat
    assert "git worktree add .worktrees/<slug>-coord <branch>" in flat  # restoring by hand needs no service
    assert C_SLUG not in flat  # the branch is there, and Core does not read it itself
    assert code == 0

    _code, findings = _findings()
    (not_performed,) = [f for f in findings if f["error_code"] == _NOT_PERFORMED]
    assert not_performed["severity"] == "warning"
    assert not_performed["extra"]["custody_code"] == "CUSTODY_SERVICE_UNAVAILABLE"


def test_a_repository_without_a_mission_branch_needs_no_service(repo: Path) -> None:
    """Nothing to look for: the command starts nothing and needs no Java (a lane branch is not a Mission branch)."""
    _git(repo, "branch", "-m", C_BRANCH, f"{C_BRANCH}-lane-a")

    code, findings = _findings()

    assert _NOT_PERFORMED not in _codes(findings)
    assert not (repo / ".git" / "spec-kitty-custody-service").exists()
    assert code == 0


def test_without_a_service_an_unscoped_fix_restores_nothing_and_says_why(repo: Path) -> None:
    code, findings = _findings("--fix", "--all-missions")

    assert _NOT_PERFORMED in _codes(findings)
    assert "COORDINATION_WORKTREE_NOT_RESTORED" not in _codes(findings)
    assert f"branch refs/heads/{C_BRANCH}" not in _held_branches(repo)
    assert not (repo / ".worktrees").exists()
    assert code == 0


@pytest.mark.parametrize("handle", [C_SLUG, "nope"])
def test_without_a_service_a_mission_no_checkout_holds_is_an_error_not_not_found(repo: Path, handle: str) -> None:
    """The run could not look, so it says that: neither "not found" nor a repair of a Mission it did not read."""
    code, findings = _findings("--fix", "--mission", handle)

    (could_not_look,) = [f for f in findings if f["error_code"] == _NOT_PERFORMED]
    assert could_not_look["severity"] == "error"
    assert could_not_look["extra"]["handle"] == handle
    assert "MISSION_NOT_FOUND" not in json.dumps(findings)
    assert f"branch refs/heads/{C_BRANCH}" not in _held_branches(repo)
    assert code == 1


def test_without_a_service_a_mission_the_root_checkout_holds_is_still_checked(repo: Path) -> None:
    """Naming a root Mission by slug needs no branch scan; by mid8 it is checked with the gap said."""
    _commit_mission(repo, {"mission_slug": A_SLUG, "mission_id": A_ID, "coordination_branch": "kitty/mission-never-created-aaaaaaaa"})

    _code, by_slug = _findings("--mission", A_SLUG)
    _code, by_mid8 = _findings("--mission", A_ID[:8])

    assert "COORDINATION_WORKTREE_NEVER_CREATED" in _codes(by_slug) and _NOT_PERFORMED not in _codes(by_slug)
    assert "COORDINATION_WORKTREE_NEVER_CREATED" in _codes(by_mid8)
    assert [f["severity"] for f in by_mid8 if f["error_code"] == _NOT_PERFORMED] == ["warning"]  # a branch-only namesake was not ruled out


@pytest.mark.parametrize(
    ("asked", "status", "problem"),
    [("detail", 503, "draining"), ("content", 503, "draining"), ("content", 401, "token-invalid")],
)
def test_a_service_that_stops_answering_mid_scan_leaves_the_scan_not_performed(repo: Path, custody: CustodyStub, asked: str, status: int, problem: str) -> None:
    """Half an answer is not an answer: nothing is reported as branch-only from a scan that did not finish."""
    path = f"{_LIST}/{C_ID}"
    if asked == "content":
        path = f"{path}/artefacts/content?artefact=meta.json&revision={custody.revision_of(C_REF)}"
    answer = contract_example(f"Problem.{problem}")
    custody.answer(path, status, answer)

    code, findings = _findings("--fix", "--all-missions")

    (not_performed,) = [f for f in findings if f["error_code"] == _NOT_PERFORMED]
    assert not_performed["extra"]["custody_code"] == answer["code"]
    assert "unset SPEC_KITTY_CUSTODY_URL" in not_performed["next_step"]  # an addressed service: Core did not start it
    assert "service stop" not in not_performed["next_step"]  # so it cannot stop it
    assert "COORDINATION_BRANCH_META_UNREADABLE" not in _codes(findings)  # the record is not at fault
    assert "COORDINATION_WORKTREE_MISSING" not in _codes(findings)
    assert f"branch refs/heads/{C_BRANCH}" not in _held_branches(repo)
    assert code == 0
