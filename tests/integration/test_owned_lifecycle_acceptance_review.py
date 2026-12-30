"""Red-first acceptance for the unified claim-commit review base (FR-010, FR-025).

Mission ``owned-checkout-lifecycle-authority-01M3M2ZB``, WP12 (T064).

Every row is driven through a pre-existing entry point (``spec-kitty next``
via ``CliRunner`` over ``next_cmd.next_step``; ``agent action review`` via the
workflow app) so the defect is reproduced before any fix (C-007):

* FR-025, repository-root (non-owned) planning-artifact WP: ``agent action
  review`` must name the claim commit as the review base. On the WP19 result the
  subject matcher cannot match the event-only ``move-task`` commit, so the review
  context has no base. (The non-owned ``next`` prompt is NOT a row: every
  non-owned workspace carries a lane id, so ``prompt_builder``'s lane-less
  subject-matcher arm was unreachable for non-owned missions; see WP12 hand-back.)
* US3-AS4, owned: the review prompt prints the WP review range (window open ..
  submission) scoped to ``<WP owned_files>`` and never names a sibling WP's
  files (#7578 re-pin of the former ``claim..HEAD`` text).
* US3-AS5, owned (operator ruling Q7, FR-013): no owned_files, or a scoped
  review range that is genuinely unavailable, each end in a ``blocked``
  decision carrying ``OWNED_REVIEW_BASE_UNAVAILABLE`` and never an unscoped
  whole-checkout diff.
* Repository-root ``agent action review``: the printed review context names
  the claim commit as its base.
* FR-009 prompt governance: a P-only project-local mission-type governance
  marker is rendered into the owned implement and review prompts; R's marker is
  absent.

The claim commit is computed independently of the helper under test, from the
last ``claimed`` event id and ``git log -S<event_id>``; no assertion depends
on commit-subject wording.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from mission_runtime import OwnedRefusalCode
from specify_cli.cli.commands import next_cmd
from specify_cli.cli.commands.agent import workflow as workflow_module
from specify_cli.cli.commands.agent.mission import app as mission_app
from specify_cli.cli.commands.agent.tasks import app as tasks_app
from tests._factories import provision_test_charter
from tests._owned_fixtures import RSnapshotter
from tests.integration.conftest import OwnedCheckouts, _init_repo, _write_mission, _write_single_lane_manifest
from tests.integration.review.review_range_fixtures import make_owned_range_unavailable, recorded_window_ends, run_printed_command
from tests.integration.test_owned_next_runtime import _finalize, _mint, _provision_charter
from tests.runtime._next_mission_scaffold import advance_to_step, analysis_is_current

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()
next_app = typer.Typer()
next_app.command(name="next")(next_cmd.next_step)

_NON_OWNED_SLUG = "flat-review-01M2D901"
_NON_OWNED_MISSION_ID = "01M2D901000000000000000001"
_NON_OWNED_TARGET = "codex/flat"
#: The cited FR-001 line both review entry points print from the Mission's spec.md (one builder, ``review.context_inputs``).
_CITED_FR_001 = "  FR-001 — Use owned checkout: Correct path"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _analysis_gate_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """These rows are about the owned review base, not the analysis report (#5885): the wrapper's check reports a current report."""
    monkeypatch.setattr(next_cmd, "analysis_currency_for", lambda *_a, **_k: analysis_is_current)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def _commit_all(root: Path, message: str) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)


def _payload(result: Any) -> dict[str, Any]:
    data, _end = json.JSONDecoder().raw_decode(result.output[result.output.index("{") :])
    assert isinstance(data, dict), result.output
    return data


def _move(monkeypatch: pytest.MonkeyPatch, cwd: Path, slug: str, wp_id: str, to: str, *extra: str, agent: str = "claude") -> None:
    monkeypatch.delenv("SPECIFY_REPO_ROOT", raising=False)
    monkeypatch.setenv("SPEC_KITTY_SKIP_PRE_REVIEW_GATE", "1")
    monkeypatch.chdir(cwd)
    result = runner.invoke(tasks_app, ["move-task", wp_id, "--to", to, "--mission", slug, "--agent", agent, *extra, "--json"])
    assert result.exit_code == 0, result.output


def _write_and_commit(root: Path, name: str, text: str) -> None:
    (root / name).write_text(text, encoding="utf-8")
    _commit_all(root, f"work on {name}")


def _next_success(cwd: Path, slug: str, *extra: str, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.delenv("SPECIFY_REPO_ROOT", raising=False)
    monkeypatch.chdir(cwd)
    return runner.invoke(next_app, ["--agent", "claude", *extra, "--mission", slug, "--result", "success", "--json"])


def _ignore_derived_views(root: Path) -> None:
    """Mirror the ``spec-kitty init`` ignore contract: derived board views are never tracked."""
    (root / ".gitignore").write_text(".kittify/derived/\n", encoding="utf-8")
    _commit_all(root, "ignore derived views")


def _owned_at_tasks(checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> None:
    """Finalized owned mission whose run is parked at the ``analyze`` step (the DAG's step between ``tasks`` and ``implement``)."""
    _provision_charter(checkouts)
    _ignore_derived_views(checkouts.owned_root)
    _finalize(checkouts, monkeypatch)
    advance_to_step(checkouts.owned_root, checkouts.mission_slug, "software-dev", "analyze", owned=_mint(checkouts))


def _owned_review_ready(checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> None:
    """:func:`_owned_at_tasks`, then WP01 and WP02 each carry one commit and are ``for_review``."""
    _owned_at_tasks(checkouts, monkeypatch)
    _owned_make_review_ready(checkouts, monkeypatch)


def _owned_make_review_ready(checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> None:
    owned = ("--owned-checkout", str(checkouts.owned_root))
    slug, root = checkouts.mission_slug, checkouts.owned_root
    for wp_id in ("WP01", "WP02"):
        _move(monkeypatch, root, slug, wp_id, "claimed", *owned)
        _move(monkeypatch, root, slug, wp_id, "in_progress", *owned)
    _write_and_commit(root, "wp01.py", "# WP01 implemented\n")
    _write_and_commit(root, "wp02.py", "# WP02 implemented\n")
    _move(monkeypatch, root, slug, "WP01", "for_review", *owned)
    _move(monkeypatch, root, slug, "WP02", "for_review", *owned)


def _owned_next(checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    result = _next_success(checkouts.repository_root, checkouts.mission_slug, "--owned-checkout", str(checkouts.owned_root), monkeypatch=monkeypatch)
    return _payload(result)


def _prompt(payload: dict[str, Any]) -> str:
    assert payload["kind"] == "step", payload
    return Path(payload["prompt_file"]).read_text(encoding="utf-8")


def _non_owned_review_ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A repository-root (non-owned) single_branch mission whose WP01 is ``for_review``."""
    repo = tmp_path / "flat"
    _init_repo(repo)
    _git(repo, "checkout", "-qb", _NON_OWNED_TARGET)
    provision_test_charter(repo)
    _ignore_derived_views(repo)
    mission_dir = repo / "kitty-specs" / _NON_OWNED_SLUG
    _write_mission(mission_dir, mission_id=_NON_OWNED_MISSION_ID, slug=_NON_OWNED_SLUG, topology="single_branch", target_branch=_NON_OWNED_TARGET, wp_ids=("WP01",))
    _write_single_lane_manifest(mission_dir, mission_slug=_NON_OWNED_SLUG, mission_id=_NON_OWNED_MISSION_ID, target_branch=_NON_OWNED_TARGET, wp_ids=("WP01",))
    wp_file = mission_dir / "tasks" / "WP01-owned.md"
    wp_file.write_text(
        wp_file.read_text(encoding="utf-8")
        .replace("owned_files: []", "owned_files: [wp01.py]")
        .replace("app.py", "wp01.py")
        .replace("execution_mode: code_change", "execution_mode: planning_artifact"),
        encoding="utf-8",
    )
    (repo / "wp01.py").write_text("# WP01\n", encoding="utf-8")
    (mission_dir / "tasks.md").write_text("# Tasks\n\n## Work Package WP01\n\n**Dependencies**: None\n", encoding="utf-8")
    _commit_all(repo, "flat mission")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(repo))
    finalized = runner.invoke(mission_app, ["finalize-tasks", "--mission", _NON_OWNED_SLUG, "--json"])
    assert finalized.exit_code == 0, finalized.output
    advance_to_step(repo, _NON_OWNED_SLUG, "software-dev", "tasks")
    _move(monkeypatch, repo, _NON_OWNED_SLUG, "WP01", "claimed")
    _move(monkeypatch, repo, _NON_OWNED_SLUG, "WP01", "in_progress")
    _write_and_commit(repo, "wp01.py", "# WP01 implemented\n")
    _move(monkeypatch, repo, _NON_OWNED_SLUG, "WP01", "for_review")
    return repo, mission_dir


# ---------------------------------------------------------------------------
# FR-025: repository-root (non-owned) review base
# ---------------------------------------------------------------------------


class TestFr025RepositoryRootReviewBase:
    @pytest.mark.usefixtures("real_events")
    def test_agent_action_review_context_names_the_claim_commit(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """FR-025: the repository-root ``agent action review`` names a deterministic review base.

        Re-pin (#7578, IC-05, DIRECTIVE_041): the base is the WP review range's window open, not the
        claim commit; the printed ``git log <base>..<tip>`` is scoped to the WP's owned files and
        runs as written.
        """
        repo, mission_dir = _non_owned_review_ready(tmp_path, monkeypatch)
        base, tip = recorded_window_ends(mission_dir, "WP01")
        monkeypatch.chdir(repo)
        monkeypatch.setenv("SPECIFY_REPO_ROOT", str(repo))

        result = runner.invoke(workflow_module.app, ["review", "WP01", "--mission", _NON_OWNED_SLUG, "--agent", "claude"])

        assert result.exit_code == 0, result.output
        log_line = f"  git log --oneline {base}..{tip} -- wp01.py"
        assert log_line in result.output.splitlines(), result.output
        prompt_path = re.search(r"cat (\S+\.md)", result.output)
        assert prompt_path is not None, result.output
        assert _CITED_FR_001 in Path(prompt_path.group(1)).read_text(encoding="utf-8").splitlines()
        assert "work on wp01.py" in run_printed_command(repo, log_line)


# ---------------------------------------------------------------------------
# US3-AS4: owned review base is the claim commit, scoped to the WP's files
# ---------------------------------------------------------------------------


class TestUs3As4OwnedReviewBase:
    @pytest.mark.usefixtures("real_events")
    def test_review_prompt_is_scoped_to_wp_owned_files(self, owned_checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> None:
        """re-pin (IC-05, DIRECTIVE_041): ``claim..HEAD`` text replaced by the WP review range."""
        _owned_review_ready(owned_checkouts, monkeypatch)
        base, tip = recorded_window_ends(owned_checkouts.mission_dir, "WP01")
        snapshot = RSnapshotter(owned_checkouts.repository_root, owned_checkouts.owned_root, None)
        before = snapshot.take()

        payload = _owned_next(owned_checkouts, monkeypatch)

        assert payload["action"] == "review" and payload["wp_id"] == "WP01", payload
        prompt = _prompt(payload)
        assert f"REVIEW RANGE (WP01): {base[:12]}..{tip[:12]}  [recorded]" in prompt
        diff_line = f"  git diff {base}..{tip} -- wp01.py"
        assert diff_line in prompt.splitlines()
        assert _CITED_FR_001 in prompt.splitlines(), (
            "the owned review cites the requirement text read from the owned checkout's spec.md, as `agent action review` does"
        )
        block = prompt.split("REVIEW RANGE (WP01)")[1].split("CITED REQUIREMENTS:")[0].splitlines()
        # The sibling WP's file is never listed or diffed; the contract flags it as outside the owned files.
        assert [line for line in block if "wp02.py" in line] == [
            "  OUTSIDE OWNED FILES (1 path(s) changed in the range; 1 commit(s) touch no owned file; review rationale required): wp02.py"
        ]
        printed = run_printed_command(owned_checkouts.owned_root, diff_line)
        assert "wp01.py" in printed and "wp02.py" not in printed
        snapshot.assert_unchanged(before, snapshot.take(), tolerate_status_mutex_for=owned_checkouts.mission_slug)


# ---------------------------------------------------------------------------
# US3-AS5: a missing review base is a typed block, never an unscoped diff
# ---------------------------------------------------------------------------


def _assert_review_base_blocked(payload: dict[str, Any]) -> None:
    summary = {key: payload.get(key) for key in ("kind", "action", "reason", "error_code", "prompt_file")}
    assert payload["kind"] == "blocked", summary
    assert payload.get("error_code") == OwnedRefusalCode.OWNED_REVIEW_BASE_UNAVAILABLE, summary
    prompt_file = payload.get("prompt_file")
    if prompt_file:
        assert "..HEAD" not in Path(prompt_file).read_text(encoding="utf-8")


class TestUs3As5OwnedReviewBaseUnavailable:
    @pytest.mark.usefixtures("real_events")
    def test_no_owned_files_is_blocked(self, owned_checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> None:
        _owned_review_ready(owned_checkouts, monkeypatch)
        wp_file = owned_checkouts.mission_dir / "tasks" / "WP01-owned.md"
        wp_file.write_text(wp_file.read_text(encoding="utf-8").replace("owned_files:\n- wp01.py", "owned_files: []"), encoding="utf-8")
        _commit_all(owned_checkouts.owned_root, "drop owned_files")

        _assert_review_base_blocked(_owned_next(owned_checkouts, monkeypatch))

    @pytest.mark.usefixtures("real_events")
    def test_unresolvable_scoped_range_is_blocked(self, owned_checkouts: OwnedCheckouts, monkeypatch: pytest.MonkeyPatch) -> None:
        """Operator ruling Q7 (FR-013): an owned checkout whose scoped review range is genuinely unavailable is blocked.

        WP01's history carries no stamps and its claim-base ref is dropped, so the range has no
        recorded end and no claim-base ref. The block keeps
        ``OWNED_REVIEW_BASE_UNAVAILABLE`` and prints no unscoped diff.
        """
        _owned_review_ready(owned_checkouts, monkeypatch)
        make_owned_range_unavailable(owned_checkouts.owned_root, owned_checkouts.mission_dir, owned_checkouts.mission_slug, "WP01")

        _assert_review_base_blocked(_owned_next(owned_checkouts, monkeypatch))
