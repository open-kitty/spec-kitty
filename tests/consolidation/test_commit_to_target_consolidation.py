"""What ``consolidate`` and ``accept`` decide for a ``single_branch`` Mission that commits straight to its target.

Its work is on the target before ``consolidate`` runs, so nothing is incorporated; the claim still reads the
recorded stamps, as on every topology. Lifecycle moves run in-process through the shared
``single_branch_window_support`` helpers; ``consolidate`` and ``accept`` run in-process through ``CliRunner``.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from tests._meta_write_support import record_fixture_acceptance
from tests._support.ansi import strip_ansi
from tests._support.status_seed import replace_status_rows, status_rows
from tests.consolidation.characterization_support import _ensure_bootstrapped_home
from tests.integration.single_branch_window_support import (
    TARGET,
    Mission,
    build_and_approve,
    build_template,
    claim,
    cli_env,
    commit_file,
    emit,
    git,
    implement,
    tip,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_BANNER = "Reconciliation verified"


# --------------------------------------------------------------------------- fixture and runners


@pytest.fixture(scope="module")
def ctt_template(module_real_events: None, tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str, tuple[dict[str, Any], ...]]:
    """One commit-to-target ``single_branch`` Mission (WP01 owns src/m1, WP02 src/m2), built once, with its history; copied per cell."""
    repo, slug = build_template(tmp_path_factory.mktemp("ctt-char"), commit_to_target=True)
    return repo, slug, tuple(status_rows(repo / "kitty-specs" / slug))


@pytest.fixture
def mission(ctt_template: tuple[Path, str, tuple[dict[str, Any], ...]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mission:
    source, slug, history = ctt_template
    repo = tmp_path / "repo"
    shutil.copytree(source, repo, symlinks=True)
    replace_status_rows(repo / "kitty-specs" / slug, history)
    monkeypatch.chdir(repo)
    for key, value in cli_env(tmp_path).items():
        if key.startswith(("HOME", "XDG_", "SPEC_KITTY_")):
            monkeypatch.setenv(key, value)
    for leaked in ("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "SPEC_KITTY_NO_NAG", "SPEC_KITTY_NON_INTERACTIVE"):
        monkeypatch.delenv(leaked, raising=False)
    _ensure_bootstrapped_home(tmp_path / "home")
    m = Mission(repo, slug, tmp_path)
    assert "mission_branch" not in (repo / "kitty-specs" / slug / "meta.json").read_text(encoding="utf-8"), "fixture: commit-to-target"
    return m


def run(*args: str) -> tuple[int, str]:
    """``spec-kitty <args>`` in this process: exit code and the whitespace-normalized output."""
    from specify_cli import app as cli_app

    result = CliRunner().invoke(cli_app, list(args))
    output = strip_ansi(result.output + (result.stderr if result.stderr_bytes is not None else ""))
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        output += f"\n{type(result.exception).__name__}: {result.exception}"
    return result.exit_code, " ".join(output.split())


def consolidate(m: Mission, *extra: str) -> tuple[int, str]:
    record_fixture_acceptance(m.repo, m.slug)
    return run("consolidate", "--mission", m.slug, "--yes", *extra)


# --------------------------------------------------------------------------- the verdicts


def test_approved_work_consolidates_and_is_accepted(mission: Mission) -> None:
    build_and_approve(mission, "WP01")
    build_and_approve(mission, "WP02")

    accept_rc, accept_out = run("accept", "--mission", mission.slug, "--no-commit", "--json")
    rc, out = consolidate(mission)

    # accept is blocked by the fixture's path conventions (no tests/, docs/, contracts/), never by the stamp.
    assert accept_rc == 1, accept_out
    assert '"all_done": true' in accept_out and '"ok": false' in accept_out, accept_out
    assert "expects tests path" in accept_out, accept_out
    assert rc == 0 and _BANNER in out, out


def _drop_wp02_after_its_work(mission: Mission) -> str:
    """WP01 is approved; WP02 committed to the target and was then canceled. Returns WP02's commit."""
    build_and_approve(mission, "WP01")
    claim(mission, "WP02")
    implement(mission, "WP02")
    commit = tip(mission, TARGET)
    emit(mission, "WP02", "canceled", "alice", "--force", "--reason", "dropped from scope")
    return commit


def test_canceled_work_still_on_the_target_is_refused_by_name(mission: Mission) -> None:
    _drop_wp02_after_its_work(mission)

    rc, out = consolidate(mission)

    assert rc == 1 and _BANNER not in out, out
    assert "WP02 is kept out of the landing, and its work is still on main" in out, out
    assert "src/m2/" in out and "src/m1/" not in out, out


def test_reverting_the_canceled_work_on_the_target_clears_the_refusal(mission: Mission) -> None:
    commit = _drop_wp02_after_its_work(mission)
    git(mission.repo, "revert", "--no-edit", commit)

    rc, out = consolidate(mission)

    assert rc == 0 and _BANNER in out, out


def test_a_commit_of_someone_else_during_canceled_work_is_lifted_by_the_operators_check(mission: Mission) -> None:
    """The branch is shared with everyone, so a work window cannot say who wrote what: an operator may."""
    build_and_approve(mission, "WP01")
    claim(mission, "WP02")
    commit_file(mission, "lib/other.py", "OTHER = 1\n", "a colleague's change")
    emit(mission, "WP02", "canceled", "alice", "--force", "--reason", "dropped from scope")

    rc, out = consolidate(mission)
    assert rc == 1 and "--attest-canceled-superseded WP02" in out and "lib/other.py" in out, out

    rc, out = consolidate(mission, "--attest-canceled-superseded", "WP02", "--attest-reason", "lib/other.py is a colleague's")
    assert rc == 0 and _BANNER in out, out
    assert (mission.repo / "lib/other.py").is_file()


def test_a_dependency_ref_merged_during_the_mission_is_accepted(mission: Mission) -> None:
    """The recorded stamps name Mission work; an external branch merged between them is not Mission work."""
    base = tip(mission, TARGET)
    git(mission.repo, "checkout", "-q", "-b", "ext/dependency", base)
    commit_file(mission, "vendor/dep.py", "DEP = 1\n", "feat: external dependency")
    git(mission.repo, "checkout", "-q", TARGET)
    build_and_approve(mission, "WP01")
    git(mission.repo, "merge", "-q", "--no-ff", "--no-edit", "ext/dependency")
    build_and_approve(mission, "WP02")

    rc, out = consolidate(mission, "--dependency-ref", "ext/dependency")

    assert rc == 0 and _BANNER in out, out
    assert "Declared dependency ref(s): ext/dependency" in out, out
