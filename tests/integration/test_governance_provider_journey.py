"""A governed project's operations when its governance provider cannot be asked.

Drives the REAL CLI in an isolated HOME. A Mission is created ungoverned from a
supplied definition, then the project names a governance provider with the
tracked pointer ``.kittify/charter/charter-service.json``. No Charter can be asked
from this installation, so the provider is established and unavailable:

* under ``on_unavailable: refuse`` the hand-offs to a performer (advancing
  ``next``, ``agent action implement``) refuse with a named code before any
  state changes, while query-mode ``next`` and the status read are unaffected;
* under ``on_unavailable: report`` the hand-off proceeds and the prompt states
  the gap;
* ``agent mission create`` refuses whatever the statement says, because the
  Mission Type definition is a required input, and the supplied local definition
  is not used in its place.

One test answers through the Charter test double instead, installed in the CLI's own
process: ``agent mission create`` refuses a definition Charter served under another
Mission Type id, and creates when it is served under the requested one.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.slow, pytest.mark.timeout(900), pytest.mark.usefixtures("stubbed_events")]

_CLI = [sys.executable, "-m", "specify_cli"]
_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "mission_definitions" / "checks"
_POINTER = Path(".kittify") / "charter" / "charter-service.json"
# No Charter endpoint is configured here, so the provider cannot be asked: without the
# client installed that is CHARTER_CLIENT_MISSING, with it CHARTER_NOT_CONFIGURED.
_UNAVAILABLE = {"CHARTER_CLIENT_MISSING", "CHARTER_NOT_CONFIGURED"}
_WP = (
    "---\nwork_package_id: WP01\ntitle: WP01\ndependencies: []\nrequirement_refs: [FR-001]\n"
    "authoritative_surface: src/demo/\nowned_files:\n  - src/demo/**\nsubtasks:\n  - T001\n---\n# WP01\n\n- [ ] T001 do\n"
)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _commit_all(repo: Path, message: str) -> None:
    if _git(repo, "status", "--porcelain"):
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", message)


def _json(proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    text = proc.stdout
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(text[text.index("{") :])[0]
    return loaded


class _Project:
    def __init__(self, tmp_path: Path) -> None:
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        self.env = dict(os.environ)
        self.env.update(
            HOME=str(tmp_path / "home"), XDG_CONFIG_HOME=str(tmp_path / "xc"), XDG_CACHE_HOME=str(tmp_path / "xcache"),
            XDG_DATA_HOME=str(tmp_path / "xd"), SPEC_KITTY_NO_UPGRADE_CHECK="1", SPEC_KITTY_NON_INTERACTIVE="1",
            SPEC_KITTY_WORKTREE_REMOVAL_DELAY="0", COLUMNS="500", NO_COLOR="1",
        )  # fmt: skip
        self.env.pop("SPEC_KITTY_CHARTER_URL", None)
        for args in (
            ("init", "-q", "-b", "trunk"),
            ("config", "user.name", "QA"),
            ("config", "user.email", "qa@example.invalid"),
            ("config", "commit.gpgsign", "false"),
            ("commit", "-q", "--allow-empty", "-m", "root"),
        ):
            _git(self.repo, *args)
        self.sk("init", "--ai", "claude", "--non-interactive", check=True)
        shutil.copytree(_FIXTURE, self.repo / ".kittify" / "mission-types" / "checks")
        _commit_all(self.repo, "init")
        _git(self.repo, "checkout", "-qb", "dev")

    def sk(self, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
        proc = subprocess.run([*_CLI, *args], cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=400)
        if check and proc.returncode != 0:
            raise AssertionError(f"spec-kitty {' '.join(args)}\nrc={proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")
        return proc

    def create(self, name: str) -> subprocess.CompletedProcess[str]:
        return self.sk(
            "agent", "mission", "create", name, "--mission-type", "checks", "--topology", "single_branch",
            "--target-branch", "dev", "--friendly-name", name, "--purpose-tldr", name, "--purpose-context", "Fixture.", "--json",
        )  # fmt: skip

    def govern(self, **extra: str) -> None:
        path = self.repo / _POINTER
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"activation_id": "proj", "revision": "r1", "arrangement": "prepared", **extra}), encoding="utf-8")
        _commit_all(self.repo, "govern through Charter")

    def wp01_lane(self, slug: str) -> str:
        status = _json(self.sk("agent", "tasks", "status", "--mission", slug, "--json", check=True))
        return json.dumps(status)


def _ready_for_implement(project: _Project) -> str:
    """An ungoverned Mission with one finalized work package, ready to implement."""
    created = project.create("demo")
    assert created.returncode == 0, created.stdout + created.stderr
    slug = str(_json(created)["mission_slug"])
    feature_dir = project.repo / "kitty-specs" / slug
    (feature_dir / "spec.md").write_text("# Spec\n\n## Requirements\n\n- **FR-001**: things work.\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text(
        "# Tasks\n\n## Work Package WP01: WP01\n\n**Dependencies**: None\n\nRequirement refs: FR-001\n\n- [ ] T001 do\n\n", encoding="utf-8"
    )
    (feature_dir / "tasks" / "WP01-a.md").write_text(_WP, encoding="utf-8")
    _commit_all(project.repo, "planning")
    project.sk("agent", "mission", "finalize-tasks", "--mission", slug, "--json", check=True)
    _commit_all(project.repo, "finalize")
    return slug


def test_an_unavailable_provider_under_refuse_stops_hand_offs_before_any_change(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    slug = _ready_for_implement(project)
    project.govern()
    head = _git(project.repo, "rev-parse", "HEAD")

    implement = project.sk("agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude")
    advance = project.sk("next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")

    assert implement.returncode == 1
    assert any(code in implement.stdout for code in _UNAVAILABLE)
    assert advance.returncode == 1
    assert _json(advance)["error_code"] in _UNAVAILABLE
    # Nothing moved: no claim, and the only commit is next's record of its own invocation.
    assert _git(project.repo, "diff", "--name-only", head, "HEAD").splitlines() == [f"kitty-specs/{slug}/mission-events.jsonl"]
    assert '"planned"' in project.wp01_lane(slug)
    # Operations that hand nothing to a performer never ask.
    assert project.sk("next", "--agent", "claude", "--mission", slug, "--json").returncode == 0


def _query_state(project: _Project, slug: str) -> str:
    return str(_json(project.sk("next", "--agent", "claude", "--mission", slug, "--json", check=True))["mission_state"])


def _created(project: _Project) -> str:
    created = project.create("steps")
    assert created.returncode == 0, created.stdout + created.stderr
    _commit_all(project.repo, "create")
    return str(_json(created)["mission_slug"])


def test_next_asks_about_the_step_it_would_issue_before_advancing_to_it(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    slug = _created(project)
    before = _query_state(project, slug)
    project.govern()

    advance = project.sk("next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")

    assert advance.returncode == 1
    assert _query_state(project, slug) == before
    refusal = _json(advance)
    assert refusal["kind"] == "blocked"
    assert refusal["error_code"] in _UNAVAILABLE
    assert "The run was not advanced" in refusal["reason"]


def test_next_under_report_advances_and_says_the_governance_is_missing(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    slug = _created(project)
    before = _query_state(project, slug)
    project.govern(on_unavailable="report")

    advance = project.sk("next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")

    assert advance.returncode == 0, advance.stdout + advance.stderr
    assert _json(advance)["kind"] == "step"
    assert _query_state(project, slug) != before
    assert "continues WITHOUT the governance of Charter activation proj" in advance.stderr
    assert "Governance: UNAVAILABLE" in Path(_json(advance)["prompt_file"]).read_text(encoding="utf-8")


def test_an_unavailable_provider_under_report_proceeds_with_the_gap_stated(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    slug = _ready_for_implement(project)
    project.govern(on_unavailable="report")

    implement = project.sk("agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude", check=True)

    prompt_file = next(line.split("cat ", 1)[1].strip() for line in implement.stdout.splitlines() if line.strip().startswith("cat "))
    prompt = Path(prompt_file).read_text(encoding="utf-8")
    assert "Governance: UNAVAILABLE" in prompt
    assert "Charter activation proj" in prompt
    # The operator is told too: governed work does not go on ungoverned unannounced.
    assert "continues WITHOUT the governance of Charter activation proj" in implement.stderr
    assert '"claimed"' in project.wp01_lane(slug) or '"in_progress"' in project.wp01_lane(slug)


def test_a_governed_project_cannot_create_a_mission_from_local_material(tmp_path: Path) -> None:
    project = _Project(tmp_path)
    project.govern(on_unavailable="report")

    created = project.create("other")

    assert created.returncode != 0
    assert any(code in created.stdout + created.stderr for code in _UNAVAILABLE)
    assert "A local definition is not used in its place" in created.stdout + created.stderr
    assert not list((project.repo / "kitty-specs").glob("other-*"))


_CHECKOUT = Path(__file__).resolve().parents[2]


def _with_charter_double(base_env: dict[str, str], tmp_path: Path, *, served_id: str | None) -> dict[str, str]:
    """An env under which the real CLI process consults the Charter test double of ``tests/core/test_charter_provider``.

    The double replaces ``openkitty_charter_client`` in-process (the client is consumed, not owned), so it is
    installed in the CLI's own interpreter through a ``sitecustomize`` module on its ``PYTHONPATH``. The
    endpoint is never contacted: the double answers every read. *served_id* is the id the served
    definition carries; ``None`` serves the requested id.
    """
    site = tmp_path / f"charter-double-{served_id or 'requested'}"
    site.mkdir()
    (site / "sitecustomize.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(_CHECKOUT)!r})\n"
        "from tests.core.test_charter_provider import _Service, _client_module\n"
        f"sys.modules['openkitty_charter_client'] = _client_module(_Service(served_id={served_id!r}))\n",
        encoding="utf-8",
    )
    env = dict(base_env)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(site), env.get("PYTHONPATH", "")]))
    env["SPEC_KITTY_CHARTER_URL"] = "http://127.0.0.1:9"
    return env


def test_a_governed_create_refuses_a_definition_charter_served_under_another_id(tmp_path: Path) -> None:
    """FR-006 through the real CLI: Charter serves a ``research`` definition when ``checks`` is asked for (#8541).

    The Mission would record the type it asked for while running another type's definition, so the
    create refuses by name and changes nothing. Same project, served under the requested id: it creates.
    """
    project = _Project(tmp_path)
    project.govern()
    head, branches = _git(project.repo, "rev-parse", "HEAD"), _git(project.repo, "branch", "--list")
    base_env = dict(project.env)

    project.env = _with_charter_double(base_env, tmp_path, served_id="research")
    refused = project.create("demo")

    assert refused.returncode != 0, refused.stdout + refused.stderr
    assert "MISSION_DEFINITION_ID_MISMATCH" in refused.stdout + refused.stderr
    assert "'research' for 'checks'" in refused.stdout + refused.stderr
    assert not list((project.repo / "kitty-specs").glob("*"))
    assert (_git(project.repo, "rev-parse", "HEAD"), _git(project.repo, "branch", "--list")) == (head, branches)

    project.env = _with_charter_double(base_env, tmp_path, served_id=None)
    created = project.create("demo")

    assert created.returncode == 0, created.stdout + created.stderr
    slug = str(_json(created)["mission_slug"])
    assert [entry.name for entry in (project.repo / "kitty-specs").iterdir()] == [slug]
