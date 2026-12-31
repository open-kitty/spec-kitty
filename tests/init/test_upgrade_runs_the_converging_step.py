"""``spec-kitty upgrade`` in a project is ``spec-kitty init``'s converging step, plus one commit.

The fixture is the project released ``spec-kitty-cli==3.2.7`` wrote (see
``test_init_converges_released_project``), never one the code under test produced.
Every run is the real command in its own process. What is pinned here:

* ``upgrade`` leaves the project as ``init`` leaves it, and commits exactly the files it
  changed that git shows: never a file that was ignored or had uncommitted changes before;
* a second run changes nothing and makes no commit;
* ``--dry-run`` writes nothing, in the project or the home folder;
* ``--json`` answers with one object: versions, changes, kept files, warnings, the commit;
* a project that records no version is refused and told what to do; the floor, too-new and
  unreadable-metadata refusals keep their exit codes; every refusal leaves the project untouched
  (the options that went with the migration chain are usage errors of the command's own
  parser: ``tests/runtime/test_upgrade_preview_bootstrap.py``);
* on a Mission branch the recovery names the branch the Mission lands on, and says to commit
  or stash first;
* a file the user edited is kept and named, and the run exits 0;
* Missions an earlier release created get one notice with their number, on the run that brings
  the project across and on no later run; none is named and none is changed;
* a link that leads outside the project, a linked agent file and a damaged manifest stop the
  run before the release is recorded and before anything is committed; the two links stop it
  before the first write;
* a commit git refuses is reported with git's reason and the files it left, and a later run
  names the managed files that are still uncommitted;
* a commit that could not put the user's staged work back exits 1 with its code and says
  where that work is.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml

from specify_cli.migration.schema_version import CURRENT_SCHEMA_VERSION
from specify_cli.version_utils import get_version
from tests.init.test_init_converges_released_project import (
    _COMMAND_ARCHIVE,
    _EDITED_PROFILE,
    _EARLIER_MISSIONS,
    _SKILLS_MANIFEST,
    _TEAM_FILE,
    _add_codex_as_3_2_7_left_it,
    _add_earlier_release_missions,
    _cli,
    _init,
    _recorded_version,
    _released_project,
)
from tests.upgrade._legacy_upgrade_fixture import git

pytestmark = [pytest.mark.integration, pytest.mark.git_repo, pytest.mark.non_sandbox]

#: Lines that carry the time of the run; everything else must be equal between the two arms.
_TIMESTAMP_LINE = re.compile(rb'^.*("installed_at"|"updated_at"|"created_at"|last_upgraded_at).*$', re.MULTILINE)
#: A backup folder is named for the second it was made in.
_BACKUP_STAMP = re.compile(r"\.backup-\d{8}T\d{6}Z(-\d+)?")
_EDITED_SKILL = ".claude/skills/spec-kitty-runtime-next/SKILL.md"
_TEAM_EDIT = b"\nOur team's own paragraph.\n"
_METADATA = ".kittify/metadata.yaml"


def _tree(root: Path, *, skip: tuple[str, ...] = (".git",)) -> dict[str, bytes]:
    """Every file under *root* (links by their target text), timestamps masked."""
    found: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        rel = _BACKUP_STAMP.sub(".backup-<time>", path.relative_to(root).as_posix())
        if any(rel == name or rel.startswith(name + "/") for name in skip):
            continue
        if path.is_symlink():
            found[rel] = b"link:" + str(path.readlink()).encode()
        elif path.is_file():
            found[rel] = _TIMESTAMP_LINE.sub(b"<time>", path.read_bytes())
    return found


def _git_state(project: Path, env: Mapping[str, str]) -> tuple[str, str, str, bytes]:
    """HEAD, the status, this clone's git settings and its exclude file."""
    exclude = project / ".git" / "info" / "exclude"
    return (
        git(project, env, "rev-parse", "HEAD").stdout,
        git(project, env, "status", "--porcelain", "--untracked-files=all").stdout,
        git(project, env, "config", "--local", "--list").stdout,
        exclude.read_bytes() if exclude.exists() else b"",
    )


def _status_paths(project: Path, env: Mapping[str, str]) -> set[str]:
    lines = git(project, env, "status", "--porcelain", "--untracked-files=all").stdout.splitlines()
    return {_BACKUP_STAMP.sub(".backup-<time>", line[3:]) for line in lines}


def _flat(result: object) -> str:
    return " ".join((result.stdout + result.stderr).split())  # type: ignore[attr-defined]


def _set_metadata(project: Path, env: Mapping[str, str], change: object) -> None:
    """Rewrite the ``spec_kitty`` block of ``metadata.yaml`` with *change* and commit it."""
    path = project / _METADATA
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data["spec_kitty"])  # type: ignore[operator]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    git(project, env, "commit", "-qam", "metadata as the case needs it")


def test_upgrade_leaves_what_init_leaves_and_commits_exactly_what_it_changed(tmp_path: Path) -> None:
    arms: dict[str, tuple[Path, dict[str, str]]] = {}
    for arm in ("init", "upgrade"):
        (tmp_path / arm).mkdir()
        project, env = _released_project(tmp_path / arm)
        # The team's own key in the metadata file must survive the recorded release.
        _set_metadata(project, env, lambda block: block.update(team_note="keep me"))
        arms[arm] = (project, env)
    reference, reference_env = arms["init"]
    project, env = arms["upgrade"]
    ignored_before = {path for path in (_TEAM_FILE, ".claude/commands/spec-kitty.implement.md") if (project / path).exists()}
    assert ignored_before, "fixture: 3.2.7 ignored the whole .claude/ folder"
    (project / "scratch.txt").write_text("the operator's own untracked file\n", encoding="utf-8")
    (reference / "scratch.txt").write_text("the operator's own untracked file\n", encoding="utf-8")
    head = git(project, env, "rev-parse", "HEAD").stdout.strip()

    initialised = _init(reference, reference_env, ai=None)
    upgraded = _cli(project, env, "upgrade", "--yes")

    assert initialised.returncode == 0, initialised.stdout + initialised.stderr
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    # The same files, byte for byte, in the project and in the home folder.
    assert _tree(project) == _tree(reference)
    # (The install lock in the home folder is named for a hash of the project's path.)
    lock = (".kittify-cold-install",)
    assert _tree(tmp_path / "upgrade" / "home", skip=lock) == _tree(tmp_path / "init" / "home", skip=lock)
    assert _recorded_version(project) == get_version()
    assert yaml.safe_load((project / _METADATA).read_text(encoding="utf-8"))["spec_kitty"]["team_note"] == "keep me"
    assert not (project / "dist").exists(), "optional plugin bundles are never staged by this step"

    # One commit, on the branch that was checked out, holding what `init` left modified.
    commits = git(project, env, "rev-list", f"{head}..HEAD").stdout.split()
    assert len(commits) == 1, upgraded.stdout
    committed = set(git(project, env, "show", "--name-only", "--format=", "HEAD").stdout.split())
    left_by_init = _status_paths(reference, reference_env)
    assert committed and committed <= left_by_init
    assert _status_paths(project, env) == left_by_init - committed
    assert {".gitignore", ".gitattributes", _METADATA} <= committed
    # Never: the operator's untracked file, a file the old rules ignored, a backup of one.
    assert "scratch.txt" not in committed
    assert not committed & ignored_before
    assert not any(path.startswith((".claude/", _COMMAND_ARCHIVE)) for path in committed), committed
    assert any(path.startswith(_COMMAND_ARCHIVE) for path in _tree(project)), "the edited command file was moved, not deleted"
    output = _flat(upgraded)
    assert f"Committed {len(committed)} file(s)" in output
    assert "from an earlier Spec Kitty release" not in output, "a project with no Mission gets no notice"
    assert _EDITED_PROFILE in output, "the profile copy the team edited is kept and named"

    # A second run finds nothing to change and commits nothing.
    state = _git_state(project, env)
    again = _cli(project, env, "upgrade")
    assert again.returncode == 0, again.stdout + again.stderr
    assert "nothing to change" in _flat(again)
    assert _git_state(project, env) == state
    assert _tree(project) == _tree(reference)


def test_upgrade_does_not_commit_a_file_that_had_uncommitted_changes_and_names_it(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    attributes = project / ".gitattributes"
    attributes.write_text(attributes.read_text(encoding="utf-8") + "*.pdf binary\n", encoding="utf-8")
    head = git(project, env, "rev-parse", "HEAD").stdout.strip()

    result = _cli(project, env, "upgrade")

    assert result.returncode == 0, result.stdout + result.stderr
    committed = set(git(project, env, "show", "--name-only", "--format=", "HEAD").stdout.split())
    assert git(project, env, "rev-parse", "HEAD").stdout.strip() != head
    assert ".gitattributes" not in committed and ".gitignore" in committed
    # Both the operator's line and this run's lines are in the working tree, uncommitted.
    text = attributes.read_text(encoding="utf-8")
    assert "*.pdf binary" in text and "issue-matrix.json merge=" in text
    assert " M .gitattributes" in git(project, env, "status", "--porcelain").stdout
    output = _flat(result)
    assert "already had uncommitted changes" in output and ".gitattributes" in output


def test_upgrade_leaves_its_changes_uncommitted_when_auto_commit_is_off_or_there_is_no_repository(tmp_path: Path) -> None:
    (tmp_path / "off").mkdir()
    project, env = _released_project(tmp_path / "off")
    config_path = project / ".kittify" / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["agents"]["auto_commit"] = False
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    git(project, env, "commit", "-qam", "auto_commit off")
    head = git(project, env, "rev-parse", "HEAD").stdout

    result = _cli(project, env, "upgrade", "--json")

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["commit"] is None and payload["committed_paths"] == []
    assert any("auto_commit is disabled" in warning for warning in payload["warnings"])
    assert git(project, env, "rev-parse", "HEAD").stdout == head
    assert " M .gitignore" in git(project, env, "status", "--porcelain").stdout
    assert _recorded_version(project) == get_version()

    # Outside a git repository there is nothing to commit to; the project still converges.
    (tmp_path / "plain").mkdir()
    plain, plain_env = _released_project(tmp_path / "plain")
    git_dir = plain / ".git"
    git_dir.rename(tmp_path / "plain" / "removed-git-dir")
    outside = _cli(plain, plain_env, "upgrade", "--json")
    assert outside.returncode == 0, outside.stdout + outside.stderr
    answer = json.loads(outside.stdout)
    assert answer["commit"] is None and answer["version_after"] == get_version()
    assert _recorded_version(plain) == get_version()


def test_a_dry_run_writes_nothing_and_says_what_a_real_run_would_change(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    home = tmp_path / "home"
    before = (_tree(project), _tree(home), _git_state(project, env))

    human = _cli(project, env, "upgrade", "--dry-run")
    machine = _cli(project, env, "upgrade", "--dry-run", "--json")

    assert human.returncode == 0, human.stdout + human.stderr
    assert machine.returncode == 0, machine.stdout + machine.stderr
    assert (_tree(project), _tree(home), _git_state(project, env)) == before
    output = _flat(human)
    assert f"Would record Spec Kitty {get_version()} in .kittify/metadata.yaml (was 3.2.7)" in output
    assert "Would remove the whole-folder agent ignore lines" in output and "Would update .gitattributes" in output
    assert "nothing was written" in output
    payload = json.loads(machine.stdout)
    assert payload["dry_run"] is True and payload["success"] is True
    assert payload["version_before"] == "3.2.7" and payload["version_after"] == get_version()
    assert payload["changed"] and payload["commit"] is None and payload["committed_paths"] == []
    assert any(_EDITED_PROFILE in line for line in payload["warnings"]), "a kept copy is named in a preview too"

    real = json.loads(_cli(project, env, "upgrade", "--json").stdout)
    counts = [[re.findall(r"\d+ (?:updated|added|removed)", line) for line in answer["changed"] if " updated, " in line] for answer in (payload, real)]
    assert counts[0] and counts[0] == counts[1], "the preview counts what the real run counts"


def test_json_reports_the_versions_the_changes_the_kept_file_and_the_commit(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    with (project / _EDITED_SKILL).open("ab") as skill:
        skill.write(_TEAM_EDIT)
    edited = (project / _EDITED_SKILL).read_bytes()

    result = _cli(project, env, "upgrade", "--json")

    # Keeping a file the user edited is the intended result, not a failure.
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)  # the whole of stdout is the one object
    assert payload["success"] is True and payload["error_code"] is None and payload["errors"] == []
    assert payload["version_before"] == "3.2.7" and payload["version_after"] == get_version()
    assert any(".gitignore" in line for line in payload["changed"])
    assert any(_EDITED_SKILL in line for line in payload["kept"]), payload["kept"]
    assert (project / _EDITED_SKILL).read_bytes() == edited
    assert payload["commit"] == git(project, env, "rev-parse", "HEAD").stdout.strip()
    assert sorted(payload["committed_paths"]) == sorted(git(project, env, "show", "--name-only", "--format=", "HEAD").stdout.split())


def _no_version(block: dict[str, object]) -> None:
    del block["version"]


@pytest.mark.parametrize(
    ("damage", "exit_code", "code", "says"),
    [
        (lambda project, env: _set_metadata(project, env, _no_version), 1, "UPGRADE_FLOOR_REFUSED", "git checkout <commit> -- .kittify/metadata.yaml"),
        (
            lambda project, env: git(project, env, "rm", "-q", _METADATA) and git(project, env, "commit", "-qm", "no metadata"),
            1,
            "UPGRADE_FLOOR_REFUSED",
            "git log",
        ),
        (lambda project, env: _set_metadata(project, env, lambda block: block.update(version="3.2.6")), 1, "UPGRADE_FLOOR_REFUSED", "spec-kitty-cli==3.2.7"),
        (lambda project, env: _set_metadata(project, env, lambda block: block.update(version="99.0.0")), 1, None, "Refusing to downgrade"),
        (lambda project, env: _set_metadata(project, env, lambda block: block.update(schema_version=99)), 5, "PROJECT_TOO_NEW", "Upgrade your CLI"),
        (lambda project, env: (project / _METADATA).write_text("spec_kitty: [unclosed\n", encoding="utf-8"), 6, "BLOCK_PROJECT_CORRUPT", "git checkout HEAD"),
        (lambda project, env: git(project, env, "switch", "-qc", "kitty/mission-demo-01ABCDEF"), 1, "UPGRADE_ON_MISSION_BRANCH", "git merge main"),
        (lambda project, env: git(project, env, "switch", "-q", "--detach"), 1, "UPGRADE_ON_DETACHED_HEAD", "Switch to a branch"),
    ],
    ids=["no-version", "no-metadata", "below-floor", "recorded-later-than-cli", "too-new", "unreadable-metadata", "mission-branch", "detached-head"],
)
def test_a_refused_project_is_told_why_and_what_to_do_and_is_left_untouched(tmp_path: Path, damage: object, exit_code: int, code: str | None, says: str) -> None:
    project, env = _released_project(tmp_path)
    damage(project, env)  # type: ignore[operator]
    before = (_tree(project), _tree(tmp_path / "home"), _git_state(project, env))

    human = _cli(project, env, "upgrade", "--yes")
    machine = _cli(project, env, "upgrade", "--json")

    assert human.returncode == exit_code and machine.returncode == exit_code, human.stdout + human.stderr
    output = _flat(human)
    assert says in output, output
    assert "Traceback" not in output
    payload = json.loads(machine.stdout)
    assert payload["success"] is False and payload["error_code"] == code and payload["commit"] is None
    assert says in " ".join(payload["errors"])
    if code is not None:
        assert code in output
    assert (_tree(project), _tree(tmp_path / "home"), _git_state(project, env)) == before, "a refusal writes and commits nothing"


def test_a_no_version_refusal_names_commands_that_exist_and_the_fix_works(tmp_path: Path) -> None:
    """The refusal's own advice (record the release that last upgraded the project) gets the project through."""
    project, env = _released_project(tmp_path)
    _set_metadata(project, env, _no_version)

    refused = _cli(project, env, "upgrade")
    output = _flat(refused)
    assert refused.returncode == 1 and "records no Spec Kitty version" in output
    for command in ("git log -- .kittify/metadata.yaml", "git checkout <commit> -- .kittify/metadata.yaml", "spec-kitty upgrade"):
        assert command in output

    # "set spec_kitty.version in it to the Spec Kitty release that last upgraded the project"
    _set_metadata(project, env, lambda block: block.update(version="3.2.7"))
    fixed = _cli(project, env, "upgrade")
    assert fixed.returncode == 0, fixed.stdout + fixed.stderr
    assert _recorded_version(project) == get_version()


def test_the_mission_branch_recovery_names_the_branch_the_mission_lands_on_and_says_to_commit_first(tmp_path: Path) -> None:
    """Consolidation exempts only commits the Mission's *target* reaches, so the recovery must name that branch."""
    project, env = _released_project(tmp_path)
    mission = project / "kitty-specs" / "demo-01ABCDEF"
    mission.mkdir(parents=True)
    meta = {"mission_slug": "demo-01ABCDEF", "mission_branch": "kitty/mission-demo-01ABCDEF", "target_branch": "develop"}
    (mission / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-qm", "a Mission that lands on develop")
    git(project, env, "switch", "-qc", "kitty/mission-demo-01ABCDEF")
    before = (_tree(project), _git_state(project, env))

    refused = _cli(project, env, "upgrade", "--json")

    assert refused.returncode == 1, refused.stdout + refused.stderr
    payload = json.loads(refused.stdout)
    text = " ".join(payload["errors"])
    assert payload["error_code"] == "UPGRADE_ON_MISSION_BRANCH"
    assert "git switch develop" in text and "git merge develop" in text and "git merge main" not in text
    # `git merge` stops over a staged file the merge would write, so the recovery starts with this.
    assert text.index("commit or stash your work") < text.index("git switch develop")
    assert (_tree(project), _git_state(project, env)) == before

    # A record that cannot be read names no branch: the recovery falls back to the primary branch.
    (mission / "meta.json").write_text("{ not json", encoding="utf-8")
    git(project, env, "commit", "-qam", "the record is damaged")
    fallback = _flat(_cli(project, env, "upgrade"))
    assert "git merge main" in fallback and "commit or stash your work" in fallback


def test_upgrade_under_dot_worktrees_is_refused_and_points_at_the_root_checkout(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    git(project, env, "worktree", "add", "-q", ".worktrees/side", "-b", "side")
    worktree = project / ".worktrees" / "side"
    before = _tree(worktree)

    result = _cli(worktree, env, "upgrade", "--yes")

    assert result.returncode == 1, result.stdout + result.stderr
    output = _flat(result)
    assert "UPGRADE_IN_WORKTREE" in output and f"cd {project}" in output
    assert _tree(worktree) == before


def test_upgrade_records_the_project_schema_the_command_gate_asks_for(tmp_path: Path) -> None:
    """The gate refuses mutating commands in a project with no schema stamp and names ``upgrade``; ``upgrade`` must then cure it."""
    project, env = _released_project(tmp_path)

    def no_schema(block: dict[str, object]) -> None:
        del block["schema_version"]

    _set_metadata(project, env, no_schema)
    gated = _cli(project, env, "agent", "config", "add", "codex")
    assert gated.returncode == 4 and "spec-kitty upgrade" in _flat(gated), gated.stdout + gated.stderr

    result = _cli(project, env, "upgrade")

    assert result.returncode == 0, result.stdout + result.stderr
    assert yaml.safe_load((project / _METADATA).read_text(encoding="utf-8"))["spec_kitty"]["schema_version"] == CURRENT_SCHEMA_VERSION
    assert f"recorded {CURRENT_SCHEMA_VERSION}" in _flat(result)
    after = _cli(project, env, "agent", "config", "list")
    assert after.returncode == 0, after.stdout + after.stderr


def test_a_link_out_of_the_project_stops_the_run_before_anything_is_written_through_it(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    outside = tmp_path / "shared-attributes"
    outside.write_text("*.bin binary\n", encoding="utf-8")
    (project / ".gitattributes").unlink()
    (project / ".gitattributes").symlink_to(outside)
    git(project, env, "commit", "-qam", "the team links .gitattributes to a shared file")
    head = git(project, env, "rev-parse", "HEAD").stdout
    ignore_before = (project / ".gitignore").read_bytes()

    result = _cli(project, env, "upgrade", "--json")

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["error_code"] == "UPGRADE_INCOMPLETE" and ".gitattributes is a link" in payload["errors"][0]
    assert outside.read_text(encoding="utf-8") == "*.bin binary\n", "nothing outside the project changed"
    assert (project / ".gitignore").read_bytes() == ignore_before, "the refusal came before the first write of the step"
    assert git(project, env, "rev-parse", "HEAD").stdout == head and payload["commit"] is None
    assert _recorded_version(project) == "3.2.7", "a run that could not finish does not record the release"


@pytest.mark.parametrize("manifest", [_SKILLS_MANIFEST, ".kittify/command-skills-manifest.json"])
def test_a_damaged_manifest_stops_the_run_names_the_file_and_commits_nothing(tmp_path: Path, manifest: str) -> None:
    project, env = _released_project(tmp_path)
    _add_codex_as_3_2_7_left_it(project, env)  # the command-skills manifest is read for a command-skill agent
    (project / manifest).write_text("{ not json", encoding="utf-8")
    edited_profile = (project / _EDITED_PROFILE).read_bytes()
    head = git(project, env, "rev-parse", "HEAD").stdout

    result = _cli(project, env, "upgrade")

    assert result.returncode == 1, result.stdout + result.stderr
    output = _flat(result)
    assert "UPGRADE_INCOMPLETE" in output and manifest in output and "Traceback" not in output
    assert "The release was not recorded and nothing was committed" in output
    assert git(project, env, "rev-parse", "HEAD").stdout == head
    assert _recorded_version(project) == "3.2.7"
    assert (project / _EDITED_PROFILE).read_bytes() == edited_profile, "the edited copy is still there"


def test_a_linked_agent_file_stops_the_run_before_the_first_write_and_names_the_fix(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    _add_codex_as_3_2_7_left_it(project, env)  # Codex reads the root AGENTS.md
    (project / "CLAUDE.md").write_text("# What the team tells every agent\n", encoding="utf-8")
    (project / "AGENTS.md").unlink(missing_ok=True)
    (project / "AGENTS.md").symlink_to("CLAUDE.md")
    git(project, env, "add", "-A")
    git(project, env, "commit", "-qm", "the team links AGENTS.md to CLAUDE.md")
    before = (_tree(project), _git_state(project, env))

    result = _cli(project, env, "upgrade", "--json")

    assert result.returncode == 1, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["error_code"] == "UPGRADE_INCOMPLETE"
    assert "AGENTS.md is a link" in payload["errors"][0] and "Replace the link with a plain copy" in payload["errors"][0]
    assert (_tree(project), _git_state(project, env)) == before, "the refusal came before the first write of the step"

    # The named fix gets the project through.
    (project / "AGENTS.md").unlink()
    (project / "AGENTS.md").write_bytes((project / "CLAUDE.md").read_bytes())
    git(project, env, "commit", "-qam", "a plain copy")
    fixed = _cli(project, env, "upgrade")
    assert fixed.returncode == 0, fixed.stdout + fixed.stderr
    assert _recorded_version(project) == get_version()


def test_a_refused_commit_gives_gits_reason_and_the_files_left_uncommitted_are_named_until_committed(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    hook = project / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'the team hook says no' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    head = git(project, env, "rev-parse", "HEAD").stdout

    refused = _cli(project, env, "upgrade")

    # The project is upgraded; only the commit did not happen.
    assert refused.returncode == 0, refused.stdout + refused.stderr
    assert git(project, env, "rev-parse", "HEAD").stdout == head
    assert _recorded_version(project) == get_version()
    output = _flat(refused)
    assert "could not be committed" in output and "the team hook says no" in output
    assert ".gitignore" in output.split("commit them yourself:")[-1], "the files left in the working tree are named"
    assert "Committed" not in output

    # A later run changes nothing more, so its commit rule picks nothing up: it must still name them.
    hook.unlink()
    again = _cli(project, env, "upgrade", "--json")
    assert again.returncode == 0, again.stdout + again.stderr
    payload = json.loads(again.stdout)
    assert payload["commit"] is None and git(project, env, "rev-parse", "HEAD").stdout == head
    named = [line for line in payload["warnings"] if "still have uncommitted changes" in line]
    assert len(named) == 1
    for path in (".gitignore", ".gitattributes", _METADATA):
        assert path in named[0]

    # Once the user commits them, nothing is left to name.
    git(project, env, "add", ".gitignore", ".gitattributes", ".kittify")
    git(project, env, "commit", "-qm", "the upgrade's files")
    clean = json.loads(_cli(project, env, "upgrade", "--json").stdout)
    assert not [line for line in clean["warnings"] if "still have uncommitted changes" in line]


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_commit_that_could_not_restore_the_staged_work_exits_1_and_says_where_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], as_json: bool
) -> None:
    """#4888: the user's staged work sits in a stash, so the run must not end as a success.

    In this process, because the failure cannot be staged from outside: the commit helper
    (the boundary) is made to fail the way it does when it cannot put the staging back.
    """
    import typer

    from specify_cli.cli.commands.upgrade import upgrade
    from specify_cli.git import baseline_commit
    from specify_cli.git.commit_helpers import SafeCommitRecoveryFailed

    project, _env = _released_project(tmp_path)

    def cannot_restore(*_args: object, **_kwargs: object) -> None:
        raise SafeCommitRecoveryFailed("the stash could not be applied", orphan_stash_ref="stash@{0}", commit_sha="abc1234")

    monkeypatch.setattr(baseline_commit, "commit_touched_checkout", cannot_restore)
    monkeypatch.chdir(project)
    monkeypatch.setenv("COLUMNS", "400")

    with pytest.raises(typer.Exit) as stopped:
        upgrade(
            dry_run=False,
            force=False,
            json_output=as_json,
            verbose=False,
            cli=False,
            project=False,
            yes=False,
            no_nag=False,
            agent_check=False,
            agent_choice=None,
            agent_latest=None,
        )

    assert stopped.value.exit_code == 1
    out = capsys.readouterr().out
    if as_json:
        payload = json.loads(out)
        assert payload["success"] is False and payload["error_code"] == "SAFE_COMMIT_RECOVERY_FAILED"
        text = " ".join(payload["errors"])
        assert payload["commit"] == "abc1234" and payload["version_after"] == get_version()
    else:
        text = " ".join(out.split())
        assert "Error: SAFE_COMMIT_RECOVERY_FAILED" in text
    assert "Commit abc1234 did land." in text
    assert "stash@{0}" in text and "git stash pop --index stash@{0}" in text


def test_missions_from_an_earlier_release_get_one_notice_with_their_number_and_no_names(tmp_path: Path) -> None:
    project, env = _released_project(tmp_path)
    before = _add_earlier_release_missions(project, env)

    preview = json.loads(_cli(project, env, "upgrade", "--dry-run", "--json").stdout)
    result = _cli(project, env, "upgrade")

    assert preview["earlier_release_missions"] == 2 and "unfinished_missions" not in preview
    assert result.returncode == 0, result.stdout + result.stderr
    output = _flat(result)
    assert output.count("2 Missions come from an earlier Spec Kitty release") == 1
    assert "keeps them as an archive" in output and "finish any that are still open with Spec Kitty 3.2.7, or start them again" in output
    assert not any(slug in output for slug in _EARLIER_MISSIONS), "no Mission is named"
    assert {path: (project / path).read_bytes() for path in before} == before, "nothing was changed in them"
    assert not any(path.startswith("kitty-specs/") for path in git(project, env, "show", "--name-only", "--format=", "HEAD").stdout.split())

    # The release is recorded now: the notice is not repeated.
    again = _cli(project, env, "upgrade", "--json")
    assert again.returncode == 0, again.stdout + again.stderr
    payload = json.loads(again.stdout)
    assert "unfinished_missions" not in payload and payload["earlier_release_missions"] == 0
    assert not any("earlier Spec Kitty release" in line for line in payload["warnings"])


def test_upgrade_removes_the_dashboard_banner_3_2_7_left_untracked_and_asks_for_no_commit_of_it(tmp_path: Path) -> None:
    """3.2.7 never ignored ``.kittify/preflight-warning.json``: it is removed, and nothing is left to review."""
    project, env = _released_project(tmp_path)
    banner = project / ".kittify" / "preflight-warning.json"
    banner.write_text('{"blocked_reason": "project charter is not initialized"}', encoding="utf-8")
    assert "?? .kittify/preflight-warning.json" in git(project, env, "status", "--porcelain").stdout

    result = _cli(project, env, "upgrade")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not banner.exists()
    output = _flat(result)
    assert "Removed .kittify/preflight-warning.json" in output
    assert output.count("preflight-warning.json") == 1, "the removed file is named once, and never as left to commit"
    assert "preflight-warning.json" not in git(project, env, "status", "--porcelain").stdout
