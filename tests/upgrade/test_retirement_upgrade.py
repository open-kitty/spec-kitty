"""Projects set up by released 3.2.7, rc8 and rc9 are brought to this release by ``spec-kitty upgrade``.

SC-003, FR-006, FR-007, FR-019 of Mission core-consumes-only-01MA3P9W, re-pointed at the
converging step ``upgrade`` now runs (operator decision 29 December 2026: no migration
chain). Each fixture under ``fixtures/retirement/`` is a project a RELEASED spec-kitty set
up (``generate.sh`` records how), with a charter it generated and team-authored files
under the incumbent governance paths. On each:

* ``spec-kitty upgrade`` completes, records this release and commits what it changed;
* every incumbent governance path is byte-identical before and after the whole upgrade
  (nothing rewrites or removes them; spec FR-006/FR-008);
* a second run changes nothing and makes no commit;
* a project below the 3.2.7 floor is refused with ``UPGRADE_FLOOR_REFUSED``.

The release-candidate fixtures carry a migration ledger and, in one case, a
``migrations.applied`` list in ``metadata.yaml``: both are left alone and stop nothing.

On the rc9 fixture the skills surface is checked too: the two diagramming guides dropped
from ``spk-practice-show-me`` and the retired skills are removed when their bytes are a
recorded render, and kept and reported as a warning (exit 0, not drift) when the user
edited them (Operator round 12, 2026-12-19).

On the 3.2.7 fixture the user-level command files are checked (#8818): the file 3.2.7
wrote for a command this release retired is removed when it is unedited, and kept and
named when it was edited or is a link.
"""

from __future__ import annotations

import json
import stat
import subprocess
import sys
import tarfile
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml

from specify_cli.compat.floor import UPGRADE_FLOOR_REFUSED
from specify_cli.version_utils import get_version
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, run_upgrade, upgrade_env

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

_HERE = Path(__file__).resolve().parent
_FIXTURES = _HERE / "fixtures" / "retirement"

#: The incumbent governance paths (spec, "Incumbent governance paths"): exactly these.
INCUMBENT_GOVERNANCE_PATHS = (
    ".kittify/charter/charter.md",
    ".kittify/charter/charter.yaml",
    ".kittify/charter/graph.yml",
    ".kittify/charter/interview",
    ".kittify/charter/provenance",
    ".kittify/charter/synthesis-manifest.yaml",
    ".kittify/charter/activation.yaml",
    ".kittify/charter-packs",
    ".kittify/glossaries",
)
#: The pre-cutover pack root a 3.2.7 project may hold; the retired cutover used to move it.
_LEGACY_PACK_ROOT = ".kittify/doctrine"

#: Fixture name -> archive. ``3.2.7-partial`` is the 3.2.7 project with a ``metadata.yaml``
#: that records one migration as applied, as a project upgraded to 3.2.7 from an older release does.
_ARCHIVES = {
    "3.2.7": "project-3.2.7.tgz",
    "3.2.7-partial": "project-3.2.7.tgz",
    "4.0.0rc8": "project-4.0.0rc8.tgz",
    "4.0.0rc9": "project-4.0.0rc9.tgz",
}
_PARTIAL_RECORDED = "unify_charter_activation_promote_answers"

_SHOW_ME = "spk-practice-show-me"
_DROPPED_GUIDES = ("assets/MERMAID_DIAGRAMMING.md", "assets/PLANTUML_DIAGRAMMING.md")
#: Skills an rc9 install carries that Core no longer ships (``skills/retired.py``).
_RETIRED_SKILLS_IN_RC9 = ("spk-charter-glossary", "spk-charter-governance", "spk-charter-spdd-reasons", "spec-kitty-runtime-next")
_SKILL_ROOT = ".claude/skills"
#: The user-level command files a 3.2.7 install wrote for the commands this release retired
#: (``generate.sh`` records how they were taken): the proof of ownership is these bytes.
_GLOBAL_COMMANDS_3_2_7 = _FIXTURES / "global-commands-3.2.7"


def _record_partial_metadata(project: Path) -> None:
    metadata_path = project / ".kittify" / "metadata.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["migrations"] = {"applied": [{"id": _PARTIAL_RECORDED, "applied_at": "2026-06-01T00:00:00+00:00", "result": "success"}]}
    metadata_path.write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")


def _project(tmp_path: Path, fixture: str) -> tuple[Path, dict[str, str]]:
    """Unpack *fixture* into a committed git project and return it with the hermetic child env."""
    prepare_home(tmp_path, "cold")
    env = upgrade_env(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    with tarfile.open(_FIXTURES / _ARCHIVES[fixture]) as archive:
        archive.extractall(project, filter="data")
    if fixture == "3.2.7-partial":
        _record_partial_metadata(project)
    git(project, env, "init", "-q", "-b", "main")
    git(project, env, "config", "user.email", "fixture@example.com")
    git(project, env, "config", "user.name", "Fixture")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-q", "-m", f"project as {fixture} left it")
    return project, env


def _tree_bytes(project: Path, paths: tuple[str, ...]) -> dict[str, bytes | None]:
    """Every file under *paths* with its bytes; a path that does not exist maps to ``None``."""
    snapshot: dict[str, bytes | None] = {}
    for relative in paths:
        root = project / relative
        if root.is_file():
            snapshot[relative] = root.read_bytes()
        elif root.is_dir():
            snapshot[relative] = b"<dir>"
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    snapshot[path.relative_to(project).as_posix()] = path.read_bytes()
        else:
            snapshot[relative] = None
    return snapshot


def _head(project: Path, env: Mapping[str, str]) -> str:
    return git(project, env, "rev-parse", "HEAD").stdout.strip()


def _recorded_version(project: Path) -> str:
    return str(yaml.safe_load((project / ".kittify" / "metadata.yaml").read_text(encoding="utf-8"))["spec_kitty"]["version"])


def test_the_fixtures_hold_what_the_checks_need() -> None:
    """Non-vacuity: governance files exist to compare, and the candidates carry a ledger."""
    for fixture in ("4.0.0rc8", "4.0.0rc9"):
        with tarfile.open(_FIXTURES / _ARCHIVES[fixture]) as archive:
            names = {name.removeprefix("./") for name in archive.getnames()}
        assert {".kittify/charter/charter.md", ".kittify/charter/activation.yaml", ".kittify/glossaries/team.glossary.yaml"} <= names
        assert ".kittify/migration-ledger.jsonl" in names


@pytest.mark.parametrize("fixture", list(_ARCHIVES))
def test_upgrade_completes_keeps_governance_and_a_second_run_changes_nothing(fixture: str, tmp_path: Path) -> None:
    project, env = _project(tmp_path, fixture)
    governance_before = _tree_bytes(project, (*INCUMBENT_GOVERNANCE_PATHS, _LEGACY_PACK_ROOT))
    assert any(content not in (None, b"<dir>") for content in governance_before.values()), "no governance file to compare"
    ledger = project / ".kittify" / "migration-ledger.jsonl"
    ledger_before = ledger.read_bytes() if ledger.exists() else None
    head = _head(project, env)

    result = run_upgrade(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _recorded_version(project) == get_version()
    assert _head(project, env) != head, "the changes were committed"
    assert _tree_bytes(project, (*INCUMBENT_GOVERNANCE_PATHS, _LEGACY_PACK_ROOT)) == governance_before
    # The ledger a release candidate wrote is neither read nor written any more.
    assert (ledger.read_bytes() if ledger.exists() else None) == ledger_before
    # A second upgrade finds nothing to change and commits nothing.
    head = _head(project, env)
    status = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout
    again = run_upgrade(project, env)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "nothing to change" in " ".join(again.stdout.split())
    assert _head(project, env) == head
    assert git(project, env, "status", "--porcelain", "--untracked-files=all").stdout == status
    assert governance_before == _tree_bytes(project, (*INCUMBENT_GOVERNANCE_PATHS, _LEGACY_PACK_ROOT))


def test_a_project_below_the_floor_is_refused(tmp_path: Path) -> None:
    """The floor stays 3.2.7: the same project recorded at 3.2.6 is refused (3.2.7 passes above)."""
    project, env = _project(tmp_path, "3.2.7")
    metadata_path = project / ".kittify" / "metadata.yaml"
    metadata_path.write_text(metadata_path.read_text(encoding="utf-8").replace("version: 3.2.7", "version: 3.2.6"), encoding="utf-8")
    git(project, env, "commit", "-q", "-am", "recorded at 3.2.6")

    result = run_upgrade(project, env)

    assert result.returncode != 0
    assert UPGRADE_FLOOR_REFUSED in result.stdout + result.stderr


def _skill_files(project: Path, skill: str) -> list[Path]:
    root = project / _SKILL_ROOT / skill
    return sorted(path for path in root.rglob("*") if path.is_file()) if root.is_dir() else []


def test_rc9_skills_dropped_guides_and_retired_skills_are_retired(tmp_path: Path) -> None:
    project, env = _project(tmp_path, "4.0.0rc9")
    for guide in _DROPPED_GUIDES:
        assert (project / _SKILL_ROOT / _SHOW_ME / guide).is_file(), guide
    for skill in _RETIRED_SKILLS_IN_RC9:
        assert _skill_files(project, skill), skill

    result = run_upgrade(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    for guide in _DROPPED_GUIDES:
        assert not (project / _SKILL_ROOT / _SHOW_ME / guide).exists(), guide
    assert (project / _SKILL_ROOT / _SHOW_ME / "SKILL.md").is_file(), "the skill itself still ships"
    for skill in _RETIRED_SKILLS_IN_RC9:
        assert not _skill_files(project, skill), skill


def test_rc9_edited_guide_and_retired_skill_are_kept_with_a_warning(tmp_path: Path) -> None:
    project, env = _project(tmp_path, "4.0.0rc9")
    edited_guide = project / _SKILL_ROOT / _SHOW_ME / _DROPPED_GUIDES[0]
    edited_skill = project / _SKILL_ROOT / _RETIRED_SKILLS_IN_RC9[0] / "SKILL.md"
    for path in (edited_guide, edited_skill):
        # Installed copies may be read-only (managed skills install 0444); a user
        # restores owner-write before editing. Root ignores the mode.
        path.chmod(stat.S_IMODE(path.stat().st_mode) | stat.S_IWUSR)
        path.write_text(path.read_text(encoding="utf-8") + "\nA line the team added.\n", encoding="utf-8")
    git(project, env, "add", "-A", "--force")
    git(project, env, "commit", "-q", "-m", "edit two installed skill files")
    edited = {path: path.read_bytes() for path in (edited_guide, edited_skill)}

    result = run_upgrade(project, env)

    output = result.stdout + result.stderr
    assert result.returncode == 0, output  # Operator round 12: an edited leftover is a warning, not a failure
    warning_lines = [line for line in output.splitlines() if "was kept" in line]
    for path, content in edited.items():
        assert path.read_bytes() == content, f"{path} was not kept"
        relative = path.relative_to(project).as_posix()
        assert any(relative in line for line in warning_lines), f"{relative} was not reported as kept:\n{output}"
        assert f"Not updated, your local edit was kept: {relative}" not in output, "reported as drift awaiting consent"
    assert not (project / _SKILL_ROOT / _SHOW_ME / _DROPPED_GUIDES[1]).exists(), "the unedited guide is still retired"

    again = run_upgrade(project, env)  # a re-run keeps the edited copies and still succeeds
    assert again.returncode == 0, again.stdout + again.stderr
    for path, content in edited.items():
        assert path.read_bytes() == content, f"{path} was not kept on the second run"


def test_3_2_7_retired_command_files_are_removed_when_unedited_and_kept_when_not(tmp_path: Path) -> None:
    """#8818: `/spec-kitty.merge`, `.charter` and `.dashboard` have no command behind them in this release."""
    project, env = _project(tmp_path, "3.2.7")
    commands = Path(env["HOME"]) / ".claude" / "commands"
    commands.mkdir(parents=True)
    released = {name: (_GLOBAL_COMMANDS_3_2_7 / name).read_bytes() for name in ("spec-kitty.merge.md", "spec-kitty.charter.md", "spec-kitty.dashboard.md")}
    unedited, linked, edited = (commands / name for name in released)
    unedited.write_bytes(released[unedited.name])
    elsewhere = tmp_path / "elsewhere" / "charter.md"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(released[linked.name])
    linked.symlink_to(elsewhere)
    edited_bytes = released[edited.name] + b"\nA line the user added.\n"
    edited.write_bytes(edited_bytes)
    # The project configures Claude only: Gemini's directory is not this upgrade's to clean.
    unconfigured = Path(env["HOME"]) / ".gemini" / "commands" / "spec-kitty.merge.toml"
    unconfigured.parent.mkdir(parents=True)
    unconfigured.write_bytes((_GLOBAL_COMMANDS_3_2_7 / unconfigured.name).read_bytes())

    preview = run_upgrade(project, env, "--dry-run")  # removes nothing, and does not call the unedited file kept
    assert preview.returncode == 0, preview.stdout + preview.stderr
    assert unedited.read_bytes() == released[unedited.name]
    assert str(edited) in preview.stdout and str(unedited) not in preview.stdout

    result = run_upgrade(project, env)

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert not unedited.exists(), "the unedited 3.2.7 file was not removed"
    assert (commands / "spec-kitty.consolidate.md").is_file(), "this release's commands were not installed"
    assert edited.read_bytes() == edited_bytes
    assert linked.is_symlink() and elsewhere.read_bytes() == released[linked.name], "a link is kept and never followed"
    kept_lines = [line for line in output.splitlines() if line.startswith("Kept ")]
    for path in (edited, linked):
        assert any(str(path) in line for line in kept_lines), f"{path} was not named as kept:\n{output}"
    assert str(unedited) not in output
    assert unconfigured.read_bytes() == (_GLOBAL_COMMANDS_3_2_7 / unconfigured.name).read_bytes()

    doctor = subprocess.run(
        [sys.executable, "-m", "specify_cli", "doctor", "command-files", "--json"],
        cwd=project,
        env=dict(env),
        text=True,
        capture_output=True,
        timeout=300,
        check=False,
    )
    assert doctor.returncode == 1, doctor.stdout + doctor.stderr
    rows = json.loads(doctor.stdout)
    assert sorted((row["command"], row["file"], row["severity"]) for row in rows) == [
        ("charter", str(linked), "warning"),
        ("dashboard", str(edited), "warning"),
    ]

    before = {path.name: path.lstat().st_mtime_ns for path in commands.iterdir()}
    again = run_upgrade(project, env)  # a second run removes nothing more and still names the kept files
    assert again.returncode == 0, again.stdout + again.stderr
    assert "nothing to change" in " ".join(again.stdout.split())
    assert {path.name: path.lstat().st_mtime_ns for path in commands.iterdir()} == before
    assert edited.read_bytes() == edited_bytes
