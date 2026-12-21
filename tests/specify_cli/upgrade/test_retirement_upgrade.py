"""Projects set up by released 3.2.7, rc8 and rc9 upgrade on the cut tree (Mission core-consumes-only-01MA3P9W, WP04).

SC-003, FR-006, FR-007, FR-019. The migrations the governance package's deletion broke
are retired (``data/retired_migrations.json`` is the census of them; the same table is in the
ledger ADR, Amendment 2026-12-19). Each fixture under ``fixtures/retirement/`` is a
project a RELEASED spec-kitty set up (``generate.sh`` records how), with a charter it
generated and team-authored files under the incumbent governance paths. On each:

* ``spec-kitty upgrade`` completes with the production registry;
* every incumbent governance path is byte-identical before and after the whole upgrade
  (nothing rewrites or removes them; spec FR-006/FR-008);
* ``spec-kitty migrate ledger`` lists, as retired, exactly the census ids the project
  had recorded (derived from the fixture, never a fixed count), with their history;
* a project below the 3.2.7 floor is refused with ``UPGRADE_FLOOR_REFUSED``.

On the rc9 fixture the skills surface is checked too: the two diagramming guides dropped
from ``spk-practice-show-me`` and the retired skills are removed when their bytes are a
recorded render, and kept and reported as a warning (exit 0, not drift) when the user
edited them (Operator round 12, 2026-12-19).
"""

from __future__ import annotations

import stat

import json
import subprocess
import sys
import tarfile
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml

from specify_cli.upgrade.floor import UPGRADE_FLOOR_REFUSED
from tests.upgrade._legacy_upgrade_fixture import git, prepare_home, run_upgrade, upgrade_env

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

_HERE = Path(__file__).resolve().parent
_FIXTURES = _HERE / "fixtures" / "retirement"
_CENSUS = json.loads((_HERE / "data" / "retired_migrations.json").read_text(encoding="utf-8"))
RETIRED_IDS = frozenset(entry["id"] for entry in _CENSUS["retired"])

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
#: that records one retired migration and lacks the other retired ids.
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


def _recorded_ids(project: Path) -> set[str]:
    """Ids the project records before the upgrade: both ledger partitions plus ``metadata.yaml``."""
    ids: set[str] = set()
    for relative in (".kittify/migration-ledger.jsonl", ".kittify/migrations/clone-local.jsonl"):
        path = project / relative
        if path.is_file():
            ids.update(json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    metadata = yaml.safe_load((project / ".kittify" / "metadata.yaml").read_text(encoding="utf-8"))
    applied = ((metadata or {}).get("migrations") or {}).get("applied") or []
    ids.update(entry["id"] for entry in applied if isinstance(entry, dict) and "id" in entry)
    return ids


def _cli(project: Path, env: Mapping[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "specify_cli", *args], cwd=project, env=dict(env), text=True, capture_output=True, timeout=300, check=False)


def _ledger_ids(project: Path, env: Mapping[str, str], key: str) -> set[str]:
    """The ids of the ``migrate ledger --json`` rows under *key* (``steps`` or ``retired``)."""
    result = _cli(project, env, "migrate", "ledger", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    rows = json.loads(result.stdout)[key]
    assert isinstance(rows, list)
    return {str(row["id"]) for row in rows}


def test_the_fixtures_hold_what_the_checks_need() -> None:
    """Non-vacuity: governance files exist to compare, and rc8/rc9 recorded every retired id."""
    for fixture in ("4.0.0rc8", "4.0.0rc9"):
        with tarfile.open(_FIXTURES / _ARCHIVES[fixture]) as archive:
            names = {name.removeprefix("./") for name in archive.getnames()}
            ledger = archive.extractfile("./.kittify/migration-ledger.jsonl")
            assert ledger is not None
            recorded = {json.loads(line)["id"] for line in ledger.read().decode("utf-8").splitlines() if line.strip()}
        assert {".kittify/charter/charter.md", ".kittify/charter/activation.yaml", ".kittify/glossaries/team.glossary.yaml"} <= names
        assert recorded >= RETIRED_IDS, f"{fixture} lacks {sorted(RETIRED_IDS - recorded)}"
    assert len(RETIRED_IDS) == len(_CENSUS["retired"]), "duplicate ids in the census"


@pytest.mark.parametrize("fixture", list(_ARCHIVES))
def test_upgrade_completes_keeps_governance_and_lists_retired_history(fixture: str, tmp_path: Path) -> None:
    project, env = _project(tmp_path, fixture)
    governance_before = _tree_bytes(project, (*INCUMBENT_GOVERNANCE_PATHS, _LEGACY_PACK_ROOT))
    assert any(content not in (None, b"<dir>") for content in governance_before.values()), "no governance file to compare"
    expected_retired = RETIRED_IDS & _recorded_ids(project)

    result = run_upgrade(project, env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _tree_bytes(project, (*INCUMBENT_GOVERNANCE_PATHS, _LEGACY_PACK_ROOT)) == governance_before
    retired_ids = _ledger_ids(project, env, "retired")
    assert retired_ids & RETIRED_IDS == expected_retired
    if fixture == "3.2.7-partial":
        assert expected_retired == {_PARTIAL_RECORDED}
    elif fixture.startswith("4.0.0"):
        assert expected_retired == RETIRED_IDS
    declared = _ledger_ids(project, env, "steps")
    assert not declared & RETIRED_IDS, "a retired migration is still declared"
    # A second upgrade still completes, and the retired history neither grows nor re-opens.
    # (Whether it applies nothing is not this test's claim: on the rc8 fixture the agent-file
    # report migration applies on the second run, because the first run's gitignore block no
    # longer lists the projected agent-profile files; reported to the coordinator.)
    again = run_upgrade(project, env)
    assert again.returncode == 0, again.stdout + again.stderr
    assert _ledger_ids(project, env, "retired") == retired_ids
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
