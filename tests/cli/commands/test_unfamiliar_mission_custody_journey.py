"""One executor, a Mission Type it has never seen: ``instrument-conservation``, from supply to landing.

The type (``tests/_support/fixtures/workshop_pack``) is authored for this test and shares nothing with the
software-development one: its steps, the events between them, the states of its work, its roles, the names,
directories and formats of its artefacts and its templates are all its own. It has no ``spec.md`` and no
``plan.md``. The commands are the ones every Mission uses. If this needs a change in ``src/`` that knows the
type, the executor has learnt a methodology it should have read.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from specify_cli.services.custody import CUSTODY_ADDRESS_ENV, CUSTODY_SERVICE, WRITES_ENV
from specify_cli.services.launcher import ServiceLauncher
from tests._support.mission_layout import checkout_of, mission_dir_of
from tests._support.custody_jar import custody_jar, custody_java
from tests.integration.cli_mission_fixture_7545 import dirty, flat, git, init_repo, json_of, run_sk

pytestmark = [
    pytest.mark.usefixtures("real_events"),
    pytest.mark.integration,
    pytest.mark.e2e,
    pytest.mark.git_repo,
    pytest.mark.timeout(900),
]

_PACK = Path(__file__).resolve().parents[2] / "_support" / "fixtures" / "workshop_pack"
_TYPE = "instrument-conservation"
_PART = """---
work_package_id: "{wp}"
title: "{part}"
dependencies: []
subtasks: []
owned_files:
  - "kitty-specs/{slug}/bench/{part}/**"
authoritative_surface: "kitty-specs/{slug}/bench/{part}/"
---

# {part}
"""


@dataclass
class _Workshop:
    repo: Path
    env: dict[str, str]
    slug: str = ""

    def run(self, *args: str, fails: bool = False) -> dict[str, object]:
        proc = run_sk(self.repo, self.env, *args)
        assert (proc.returncode != 0) is fails, flat(proc)[-3000:]
        return json_of(proc) if "--json" in args else {"said": flat(proc)}

    def next(self, *event: str, fails: bool = False) -> dict[str, object]:
        return self.run("next", "--agent", "claude", "--mission", self.slug, "--json", "--result", "success", *event, fails=fails)

    def write(self, name: str, text: str) -> str:
        path = mission_dir_of(self.repo, self.slug) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return f"kitty-specs/{self.slug}/{name}"

    def record(self, *names: str) -> str:
        """Record documents the author declared, and say who made the commit."""
        said = self.run("spec-commit", *names, "--mission", self.slug, "-m", "Record the papers", "--json")
        assert said["committed"] is True
        assert git(checkout_of(self.repo, self.slug), "show", "--name-only", "--format=", "HEAD").splitlines() == sorted(names)
        return git(checkout_of(self.repo, self.slug), "show", "-s", "--format=%(trailers:key=Recorded-By,valueonly)", "HEAD")

    def move(self, wp: str, state: str) -> None:
        self.run("agent", "tasks", "move-task", wp, "--to", state, "--mission", self.slug, "--agent", "claude", "--note", state)


@pytest.fixture(params=["git", pytest.param("custody", marks=pytest.mark.custody_jar)])
def workshop(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[_Workshop]:
    """A project that supplies the type; its documents are recorded by git, or by the real custody service."""
    jar, java = (custody_jar(), Path(custody_java()).resolve()) if request.param == "custody" else (None, None)
    repo, env = init_repo(tmp_path)
    for variable in (*CUSTODY_ADDRESS_ENV, WRITES_ENV):
        env.pop(variable, None)
    if jar is not None and java is not None:
        env.update(
            {
                WRITES_ENV: "1",
                "SPEC_KITTY_CUSTODY_SERVICE_BINARY": str(jar),
                "SPEC_KITTY_SERVICE_UNPINNED": "1",
                "SPEC_KITTY_SERVICE_START_TIMEOUT": "60",
                "JAVA_HOME": str(java.parent.parent),
            }
        )
    run_sk(repo, env, "mission-type", "add", str(_PACK), "--mission-type", _TYPE, "--json", check=True)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "supply the workshop's Mission Type")
    try:
        yield _Workshop(repo, env)
    finally:
        if jar is not None:
            ServiceLauncher().stop(CUSTODY_SERVICE.service, repo)


def _create(workshop: _Workshop) -> dict[str, object]:
    created = workshop.run(*("agent", "mission", "create", "viola", "--mission-type", _TYPE, "--target-branch", "dev"), "--json")
    workshop.slug = str(created["mission_slug"])
    return created


def test_an_unfamiliar_mission_type_runs_from_supply_to_landing(workshop: _Workshop, request: pytest.FixtureRequest) -> None:
    recorder = "undertaking-custody-api" if "custody" in request.node.callspec.id else ""
    created = _create(workshop)
    mission_dir = mission_dir_of(workshop.repo, workshop.slug)

    # Nothing of another methodology is put there, claimed or recommended.
    assert (created["spec_file"], created["plan_guard"], created["uncommitted_artifacts"]) == (None, None, [])
    assert all(Path(str(path)).is_file() for path in created["created_files"])  # type: ignore[attr-defined]
    assert "spec-kitty next" in str(created["next_step"])
    assert "specify" not in str(created["next_step"])

    assert workshop.next()["step_id"] == "examine"
    missing = workshop.next()
    assert (missing["step_id"], missing["guard_failures"]) == ("examine", ["Required artifact missing: dossier/condition-report.md"])

    template = (mission_dir / "mission-type" / "templates" / "forms" / "condition-report.md").read_text(encoding="utf-8")
    report = workshop.write("dossier/condition-report.md", template + "\nA crack in the belly.\n")
    measured = workshop.write("dossier/measurements/neck.csv", "where,mm\nnut,24\n")
    assert recorder in workshop.record(report, measured)

    agreeing = workshop.next()
    assert agreeing["step_id"] == "agree-treatment"
    assert {str(event["event"]) for event in agreeing["events"]} == {"agreed", "look-again"}  # type: ignore[attr-defined]
    assert recorder in workshop.record(workshop.write("agreement.adoc", "= Treatment agreement\n\nGlue the crack; leave the scroll.\n"))
    assert workshop.next("--event", "look-again")["step_id"] == "examine"
    assert workshop.next()["step_id"] == "agree-treatment"
    workshop.next("--event", "agreed", fails=True)  # the step hands out work, and none is written yet

    workshop.write("tasks.md", "# Parts\n\n## Work Package WP01: belly\n\n## Work Package WP02: scroll\n")
    for wp, part in (("WP01", "belly"), ("WP02", "scroll")):
        workshop.write(f"tasks/{wp}-{part}.md", _PART.format(wp=wp, part=part, slug=workshop.slug))
    workshop.run("agent", "mission", "finalize-tasks", "--mission", workshop.slug, "--json")
    workshop.move("WP01", "on-bench")
    assert recorder in workshop.record(workshop.write("bench/belly/day-1.log.md", "# Glued and cleated\n"))
    workshop.move("WP01", "curing")
    workshop.move("WP01", "sound")
    workshop.move("WP02", "left-as-found")

    assert workshop.next()["step_id"] == "hand-back"
    assert recorder in workshop.record(workshop.write("papers/return-note.md", "# Returned\n\nThe scroll was left as found.\n"))
    assert workshop.next()["kind"] == "terminal"

    workshop.run("accept", "--mission", workshop.slug, "--json")
    workshop.run("consolidate", "--mission", workshop.slug)
    landed = set(git(workshop.repo, "ls-tree", "-r", "--name-only", "dev", f"kitty-specs/{workshop.slug}").splitlines())
    declared = ("agreement.adoc", "bench/belly/day-1.log.md", "dossier/condition-report.md", "dossier/measurements/neck.csv", "papers/return-note.md")
    assert {f"kitty-specs/{workshop.slug}/{name}" for name in declared} <= landed
    assert not {f"kitty-specs/{workshop.slug}/{name}" for name in ("spec.md", "plan.md")} & landed
    assert [path for path in dirty(workshop.repo) if not path.startswith("kitty-ops/")] == []


@pytest.mark.parametrize("workshop", ["git"], indirect=True)
def test_a_batch_that_holds_more_than_documents_is_not_sent_to_custody(workshop: _Workshop) -> None:
    """``meta.json`` or an ordinary project file beside a document: git makes the commit, and the user is told. No service is asked."""
    _create(workshop)
    workshop.env[WRITES_ENV] = "1"
    held = checkout_of(workshop.repo, workshop.slug)
    meta = mission_dir_of(workshop.repo, workshop.slug) / "meta.json"
    meta.write_text(meta.read_text(encoding="utf-8").replace('"viola"', '"viola d\'amore"'), encoding="utf-8")
    agreement = workshop.write("agreement.adoc", "= Treatment agreement\n")
    (held / "opening-hours.md").write_text("# Opening hours\n", encoding="utf-8")
    batch = (agreement, str(meta.relative_to(held)), "opening-hours.md")

    proc = run_sk(workshop.repo, workshop.env, "spec-commit", *batch, "--mission", workshop.slug, "-m", "All", "--json")

    assert json_of(proc)["committed"] is True, flat(proc)
    assert "Recorded-By" not in git(held, "show", "-s", "--format=%B", "HEAD")
    assert "goes through git, not the custody service" in flat(proc) and "meta.json, opening-hours.md" in flat(proc)


@pytest.mark.parametrize("workshop", ["git"], indirect=True)
def test_a_mission_with_committed_papers_is_not_taken_for_an_abandoned_one(workshop: _Workshop) -> None:
    """Without a ``spec.md`` to look for, the committed documents say that someone worked on it."""
    create = ("agent", "mission", "create", "viola", "--mission-type", _TYPE, "--target-branch", "dev", "--topology", "coord", "--json")
    workshop.run(*create)
    workshop.slug = str(workshop.run(*create)["mission_slug"])  # nothing was written in the first: no flag needed
    workshop.record(workshop.write("agreement.adoc", "= Treatment agreement\n"))

    assert workshop.run(*create, fails=True)["error_code"] == "MISSION_ALREADY_EXISTS"


@pytest.mark.parametrize("workshop", ["git"], indirect=True)
def test_specify_does_not_speak_of_a_spec_the_mission_does_not_have(workshop: _Workshop) -> None:
    said = str(workshop.run("specify", "viola", "--mission-type", _TYPE)["said"])

    assert "spec-kitty next" in said
    assert "spec.md" not in said
    assert dirty(workshop.repo) == []
