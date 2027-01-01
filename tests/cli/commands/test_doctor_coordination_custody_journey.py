"""Composed journeys: ``doctor coordination`` against the real custody service (#8841).

The stubbed tests beside this file assure Core's side, and the service's own tests assure how refs are
read. These check what crosses the boundary: that a real service, started for a real repository as
its launch contract says, by someone else or by Core's own launcher when none runs, is found, accepted
and left running for the next command, and that what it answers is enough for the command to report and
restore a Mission only its Mission branch holds.

It needs a built service and a Java 25 runtime or later, and is skipped with the reason when either is
missing. The jar is a candidate build, never the pinned one.

* the jar: ``SPEC_KITTY_CUSTODY_JAR``, else the newest under ``~/.local/share/custody-service/``
  (where ``execution-service/tools/install-local.sh`` puts it);
* Java: ``SPEC_KITTY_CUSTODY_JAVA``, else ``java`` on ``PATH``.
"""

from __future__ import annotations

import json
import os
import pwd
import re
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands import _coordination_doctor as cd
from specify_cli.cli.commands.doctor import app as doctor_app
from specify_cli.services.custody import CUSTODY_ADDRESS_ENV, CUSTODY_SERVICE
from specify_cli.services.host import find_java
from specify_cli.services.launcher import ServiceLauncher, StopOutcome

pytestmark = [pytest.mark.integration, pytest.mark.e2e, pytest.mark.git_repo]

C_SLUG = "charlie-mission-01J7AAAA"
C_ID = "01J7AAAAABCDEFGHJKMNPQRSTV"
C_BRANCH = f"kitty/mission-{C_SLUG}"
_START_BUDGET_S = 60.0


def _jar() -> Path:
    named = os.environ.get("SPEC_KITTY_CUSTODY_JAR")
    if named:
        return Path(named)
    # The account's own home: the test session's HOME is an isolated directory.
    installed = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "share" / "custody-service"
    jars = sorted(installed.glob("*/undertaking-custody-api-*.jar"), key=lambda jar: jar.stat().st_mtime)
    if not jars:
        pytest.skip(f"no custody service jar: set SPEC_KITTY_CUSTODY_JAR, or install one under {installed} (execution-service/tools/install-local.sh)")
    return jars[-1]


def _java() -> str:
    java = os.environ.get("SPEC_KITTY_CUSTODY_JAVA") or shutil.which("java")
    if not java:
        pytest.skip("no Java runtime: set SPEC_KITTY_CUSTODY_JAVA to a Java 25 (or later) `java`")
    said = subprocess.run([java, "-version"], capture_output=True, text=True, check=False).stderr
    major = re.search(r'version "(\d+)', said)
    if major is None or int(major.group(1)) < 25:
        pytest.skip(f"the custody service needs Java 25 or later; {java} is not (set SPEC_KITTY_CUSTODY_JAVA)")
    return java


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A real repository where Mission C exists only on its own Mission branch."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    for key, value in (("user.email", "t@x.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
        _git(root, "config", key, value)
    (root / "README.md").write_text("seed\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "seed")
    _git(root, "checkout", "-q", "-b", C_BRANCH)
    mission_dir = root / "kitty-specs" / C_SLUG
    mission_dir.mkdir(parents=True)
    (mission_dir / "spec.md").write_text("# spec\n")
    meta = {
        "mission_slug": C_SLUG,
        "mission_id": C_ID,
        "mission_branch": C_BRANCH,
        "coordination_branch": C_BRANCH,
        "target_branch": "main",
        "topology": "lanes_with_coord",
        "topology_source": "default",
    }
    (mission_dir / "meta.json").write_text(json.dumps(meta))
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "mission C")
    _git(root, "checkout", "-q", "main")
    monkeypatch.setattr(cd, "locate_project_root", lambda: root)
    monkeypatch.chdir(root)
    for variable in CUSTODY_ADDRESS_ENV:
        monkeypatch.delenv(variable, raising=False)
    return root


@pytest.fixture
def endpoint_file(repo: Path) -> Iterator[Path]:
    """The real service, started for *repo* as LAUNCH.md says; stopped (SIGTERM) at the end."""
    java, jar = _java(), _jar()
    state_dir = repo.resolve() / ".git" / CUSTODY_SERVICE.state_directory
    argv = [java, "-Xmx256m", "-jar", str(jar), "serve", "--root", str(repo.resolve()), "--state-dir", str(state_dir), "--idle-timeout", "120"]
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    published = state_dir / "endpoint.json"
    try:
        deadline = time.monotonic() + _START_BUDGET_S
        while not published.exists():
            assert process.poll() is None, f"the custody service exited {process.returncode} before it published its endpoint"
            assert time.monotonic() < deadline, "the custody service did not publish its endpoint in time"
            time.sleep(0.1)
        yield published
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=15)


def _missing_worktrees(*args: str) -> list[dict[str, object]]:
    result = CliRunner().invoke(doctor_app, ["coordination", *args, "--json"])
    findings = json.loads(result.stdout)  # the unpinned-build warning goes to stderr
    assert "COORDINATION_BRANCH_SCAN_NOT_PERFORMED" not in result.output, result.output
    return [f["extra"] for f in findings if f["error_code"] == "COORDINATION_WORKTREE_MISSING"]


def test_the_real_service_tells_the_command_which_mission_only_its_branch_holds(
    repo: Path, endpoint_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Found by the endpoint file of the repository's state directory.
    (running,) = _missing_worktrees()
    assert (running["mission_slug"], running["branch_only"]) == (C_SLUG, True)

    # Addressed by the two variables: the same answer.
    published = json.loads(endpoint_file.read_text(encoding="utf-8"))
    token_file = tmp_path / "custody.token"
    token_file.touch(mode=0o600)
    token_file.write_text(published["token"], encoding="utf-8")
    monkeypatch.setenv(CUSTODY_ADDRESS_ENV[0], f"http://127.0.0.1:{published['port']}")
    monkeypatch.setenv(CUSTODY_ADDRESS_ENV[1], str(token_file))
    (addressed,) = _missing_worktrees()
    assert (addressed["mission_slug"], addressed["branch_only"]) == (C_SLUG, True)

    # What the service served of the Mission's record is enough to restore its worktree.
    fixed = CliRunner().invoke(doctor_app, ["coordination", "--fix", "--mission", C_ID])
    assert fixed.exit_code == 0, fixed.output
    assert f"branch refs/heads/{C_BRANCH}" in _git(repo, "worktree", "list", "--porcelain")
    assert _missing_worktrees() == []  # a checkout holds it now; the service still lists it, and it is known by its id


def test_the_command_starts_the_service_when_none_runs_and_the_next_one_reuses_it(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jar, java = _jar(), Path(_java()).resolve()
    monkeypatch.setenv("SPEC_KITTY_CUSTODY_SERVICE_BINARY", str(jar))
    monkeypatch.setenv("SPEC_KITTY_SERVICE_UNPINNED", "1")
    monkeypatch.setenv("JAVA_HOME", str(java.parent.parent))
    monkeypatch.setenv("SPEC_KITTY_SERVICE_START_TIMEOUT", str(_START_BUDGET_S))
    published = repo / ".git" / CUSTODY_SERVICE.state_directory / "endpoint.json"
    try:
        (started,) = _missing_worktrees()
        first = json.loads(published.read_text(encoding="utf-8"))
        (again,) = _missing_worktrees()

        assert started["mission_slug"] == again["mission_slug"] == C_SLUG
        assert json.loads(published.read_text(encoding="utf-8"))["instance_id"] == first["instance_id"]
        assert _git(repo, "status", "--porcelain") == ""
    finally:
        outcome = ServiceLauncher().stop(CUSTODY_SERVICE.service, repo)
    assert outcome is StopOutcome.STOPPED
    assert not published.exists()


def test_without_java_the_command_says_so_and_starts_nothing(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A jar and no runtime for it: a named refusal with what to install, and a command that still runs."""
    monkeypatch.setenv("SPEC_KITTY_CUSTODY_SERVICE_BINARY", str(_jar()))
    monkeypatch.setenv("SPEC_KITTY_SERVICE_UNPINNED", "1")
    git = shutil.which("git")
    assert git is not None
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "git").symlink_to(git)
    monkeypatch.setenv("PATH", str(tools))
    monkeypatch.delenv("JAVA_HOME", raising=False)
    assert find_java() is None

    result = CliRunner().invoke(doctor_app, ["coordination", "--json"])

    (finding,) = [f for f in json.loads(result.stdout) if f["error_code"] == "COORDINATION_BRANCH_SCAN_NOT_PERFORMED"]
    assert result.exit_code == 0
    assert "no Java 25+ runtime was found" in finding["message"]
    assert "Install a Java 25" in finding["next_step"]
    assert not (repo / ".git" / CUSTODY_SERVICE.state_directory).exists()
