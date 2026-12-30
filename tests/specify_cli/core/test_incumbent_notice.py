"""``upgrade`` and ``init`` report what this release no longer consumes, informationally (FR-008, ruling (b)).

Mission core-consumes-only-01MA3P9W, WP10 (T044). On the released 3.2.7 fixture (which
holds a generated charter, a team-authored ``.kittify/charter-packs/`` directive and
glossary, and the pre-cutover ``.kittify/doctrine/`` layer):

* the notice lists exactly the incumbent governance paths that exist, in human output and
  among the ``warnings`` of ``--json``, plus override files the runtime no longer reads (never
  ``.kittify/overrides/workflows/``, which ``spec-kitty workflow`` still reads);
* every listed file is byte-identical afterwards, the run exits 0, and a second run
  lists the same paths again (no acknowledgement is stored);
* the control without those paths lists nothing and prints no notice.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from specify_cli.core.incumbent_notice import _CAVEAT, _GUIDE, _INCUMBENT_GOVERNANCE_PATHS, _RELEASE_NOTES
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, run_upgrade, upgrade_env

pytestmark = [pytest.mark.git_repo]

_FIXTURE = Path(__file__).resolve().parents[2] / "upgrade" / "fixtures" / "retirement" / "project-3.2.7.tgz"
_OVERRIDE = ".kittify/overrides/missions/software-dev/templates/spec-template.md"
_WORKFLOW = ".kittify/overrides/workflows/team-flow.yaml"
_HEADING = "no longer consumed by Spec Kitty"


def _project(tmp_path: Path, *, keep_incumbent: bool = True) -> tuple[Path, dict[str, str]]:
    prepare_home(tmp_path, "cold")
    env = upgrade_env(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    with tarfile.open(_FIXTURE) as archive:
        archive.extractall(project, filter="data")
    if keep_incumbent:
        for relative in (_OVERRIDE, _WORKFLOW):
            (project / relative).parent.mkdir(parents=True, exist_ok=True)
            (project / relative).write_text("team-authored\n", encoding="utf-8")
    else:
        for relative in (*_INCUMBENT_GOVERNANCE_PATHS, ".kittify/charter"):
            target = project / relative.rstrip("/")
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
    git(project, env, "init", "-q", "-b", "main")
    git(project, env, "config", "user.email", "fixture@example.com")
    git(project, env, "config", "user.name", "Fixture")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", "project as 3.2.7 left it")
    return project, env


def _existing(project: Path) -> list[str]:
    """The fixed list, filtered by existence on disk (computed independently of the notice)."""
    found = []
    for path in _INCUMBENT_GOVERNANCE_PATHS:
        target = project / path.rstrip("/")
        if target.is_dir() if path.endswith("/") else target.exists():
            found.append(path)
    return found


def _bytes_under(project: Path, roots: list[str]) -> dict[str, bytes]:
    snapshot: dict[str, bytes] = {}
    for root in roots:
        target = project / root.rstrip("/")
        paths = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
        snapshot.update({p.relative_to(project).as_posix(): p.read_bytes() for p in paths})
    return snapshot


def _notice_lines(result: object) -> list[str]:
    """The lines of the notice as ``--json`` carries them: among the run's warnings."""
    payload = json.loads(result.stdout)  # type: ignore[attr-defined]
    return [str(line) for line in payload["warnings"]]


def test_the_notice_lists_exactly_the_existing_paths_and_changes_nothing(tmp_path: Path) -> None:
    project, env = _project(tmp_path)
    expected = _existing(project)
    assert {".kittify/charter/charter.md", ".kittify/charter-packs/", ".kittify/glossaries/", ".kittify/doctrine/"} <= set(expected), expected
    watched = [*expected, ".kittify/overrides/"]
    before = _bytes_under(project, watched)

    first = run_upgrade(project, env, "--json")

    assert first.returncode == 0, first.stdout + first.stderr
    lines = _notice_lines(first)
    assert [line for line in lines if line.startswith("  - ")] == [f"  - {path}" for path in (*expected, _OVERRIDE)], "workflows/ is still read and never listed"
    assert any(_GUIDE in line for line in lines) and _CAVEAT in lines
    assert all(note in lines for note in _RELEASE_NOTES), "a 3.2.7 -> 4.0.0rc10 run carries ruling (c)'s note"
    assert _bytes_under(project, watched) == before

    second = run_upgrade(project, env)  # human output, already at this release: listed again, nothing stored

    output = second.stdout + second.stderr
    assert second.returncode == 0, output
    assert _HEADING in output and _GUIDE in output
    for path in (*expected, _OVERRIDE):
        assert f"  - {path}" in output, f"{path} not listed on the second run:\n{output}"
    assert _RELEASE_NOTES[0][:40] not in output, "the release note is for the run that crosses into 4.0.0rc10"
    assert _bytes_under(project, watched) == before


def test_init_on_an_existing_project_prints_the_notice_too(tmp_path: Path) -> None:
    """``init`` is the other way to bring a 3.2.7 project to this release, so it must say the same."""
    project, env = _project(tmp_path)
    expected = _existing(project)
    before = _bytes_under(project, [*expected, ".kittify/overrides/"])

    result = subprocess.run(
        [sys.executable, "-m", "specify_cli", "init", ".", "--non-interactive"],
        cwd=project,
        env=dict(env),
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert _HEADING in output and _GUIDE in output
    for path in (*expected, _OVERRIDE):
        assert f"  - {path}" in output
    assert _RELEASE_NOTES[2][:40] in output, "the run that crosses into 4.0.0rc10 carries the release notes"
    assert _bytes_under(project, [*expected, ".kittify/overrides/"]) == before


def test_the_json_preview_lists_the_same_paths_as_the_run(tmp_path: Path) -> None:
    """#8486: ``upgrade --dry-run --json`` carries the notice the real run reports, and writes nothing."""
    project, env = _project(tmp_path)
    expected = _existing(project)
    watched = [*expected, ".kittify/overrides/"]
    before = _bytes_under(project, watched)

    preview = run_upgrade(project, env, "--dry-run", "--json")

    assert preview.returncode == 0, preview.stdout + preview.stderr
    lines = _notice_lines(preview)
    assert [line for line in lines if line.startswith("  - ")] == [f"  - {path}" for path in (*expected, _OVERRIDE)]
    assert any(_GUIDE in line for line in lines)
    assert all(note in lines for note in _RELEASE_NOTES), "a 3.2.7 -> 4.0.0rc10 preview carries the note too"
    assert _bytes_under(project, watched) == before

    real = _notice_lines(run_upgrade(project, env, "--json"))
    assert [line for line in real if line.startswith("  - ")] == [line for line in lines if line.startswith("  - ")]


def test_control_without_the_paths_lists_nothing(tmp_path: Path) -> None:
    project, env = _project(tmp_path, keep_incumbent=False)
    assert _existing(project) == []
    preview = _notice_lines(run_upgrade(project, env, "--dry-run", "--json"))
    assert not any(_HEADING in line or _GUIDE in line and "kept unchanged" in line for line in preview)

    result = run_upgrade(project, env, "--json")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not any(_HEADING in line for line in _notice_lines(result))
    human = run_upgrade(project, env)
    assert human.returncode == 0 and _HEADING not in human.stdout + human.stderr


def test_the_release_note_says_the_orchestrator_api_interface_is_withdrawn(tmp_path: Path) -> None:
    """The note tells programmatic readers the interface is gone and where to read from (#8569, FR-003).

    It points at ``--json`` on ordinary commands today, and never presents the Mission Status Read
    API as runnable now: the CLI does not launch it (it is pinned for CI conformance only).
    """
    from specify_cli.core.incumbent_notice import collect_notice

    notes = " ".join(collect_notice(tmp_path, crosses_release=True).release_notes)

    assert "`spec-kitty orchestrator-api` interface is withdrawn" in notes
    assert "`--json` on the ordinary commands" in notes
    assert "when it is offered" in notes
    assert "serves contract" not in notes, "no contract version is served any more"
