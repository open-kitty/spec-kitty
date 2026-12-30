"""#8525: a commit no review window can ever cover is refused when a work package is submitted, not at consolidate.

A ``single_branch`` Mission's approval windows (S8, #7283) open at each work package's claim, and an
approval moves only a window's end. A content commit made before every work package's claim lies in
no window whatever review follows, so ``consolidate`` refused it with ``LANE_MOVED_AFTER_APPROVAL``
only after both reviews. The ``for_review`` gate asks the same window rule at submission, every claimed
work package counted as approvable at the current tip, so it refuses only what consolidate is bound to
refuse (operator ruling 2026-12-24) and names the commit before anyone reviews. A commit made after an
earlier approval is left to consolidate, which clears it once that work package is approved again.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.cli.commands.agent.tasks import app as tasks_app
from tests.integration.single_branch_window_support import (
    Mission,
    Template,
    _invoke,
    _sk,
    approve,
    build_and_approve,
    build_template,
    consolidate,
    emit,
    settle,
    commit_file,
    implement,
)
from tests.integration.test_single_branch_approval_windows import checkout

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo]

_CODE = "COMMIT_IN_NO_REVIEW_WINDOW"


@pytest.fixture(scope="module")
def template(module_real_events: None, tmp_path_factory: pytest.TempPathFactory) -> Template:
    return Template.of(*build_template(tmp_path_factory.mktemp("minted"), commit_to_target=False))


@pytest.fixture
def mission(template: Template, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mission:
    return checkout(template, tmp_path, monkeypatch)


def _claim(m: Mission, wp: str) -> None:
    """The claim the implement prompt prescribes: ``agent action implement`` records the claim base and opens the window."""
    _sk(m.repo, m.env, "agent", "action", "implement", wp, "--mission", m.slug, "--agent", "alice")
    settle(m.repo)


def _for_review(m: Mission, wp: str) -> tuple[int, str]:
    code, out = _invoke(tasks_app, ["move-task", wp, "--to", "for_review", "--agent", "alice", "--note", "Ready for review", "--mission", m.slug])
    return code, " ".join(out.split())  # the console wraps long lines


def test_a_commit_made_before_the_claim_is_refused_at_submission(mission: Mission) -> None:
    pre_claim = commit_file(mission, "src/m1/real.py", "VALUE = 'early'\n", "feat(WP01): written before the claim")
    _claim(mission, "WP01")
    implement(mission, "WP01")

    code, out = _for_review(mission, "WP01")

    assert code != 0, f"submission must refuse a commit no review window can cover:\n{out}"
    assert _CODE in out
    assert pre_claim[:7] in out, f"the refusal names the commit:\n{out}"
    # The remedy keeps the refused commit out: a pushed branch is published rebuilt, never merged back.
    assert "git push --force-with-lease" in out and "would bring the commit back" in out, out
    # A rebuild rewrites later approval stamps, so the recovery says to approve such work packages again.
    assert "approved again" in out, out


def test_a_commit_after_an_earlier_approval_is_left_to_consolidate(mission: Mission) -> None:
    # Approving WP01 again would cover it, so submission does not refuse it; consolidate still does.
    build_and_approve(mission, "WP01")
    between = commit_file(mission, "src/m2/early.py", "EARLY = 1\n", "feat: after WP01's approval, before WP02's claim")
    _claim(mission, "WP02")
    implement(mission, "WP02")

    code, out = _for_review(mission, "WP02")
    assert code == 0, out
    emit(mission, "WP02", "in_review", "bob")
    approve(mission, "WP02")
    rc, consolidated = consolidate(mission)

    assert rc == 1 and "LANE_MOVED_AFTER_APPROVAL" in consolidated and between[:7] in consolidated, consolidated


@pytest.mark.parametrize("earlier", ["in_review", "sent_back"])
def test_an_earlier_work_package_still_under_review_is_not_refused(mission: Mission, earlier: str) -> None:
    # The review's false refusal: WP01's own commits precede WP02's claim, but WP01's window covers them once
    # it is approved, so consolidate accepts; submission must not refuse them (nor tell the user to delete them).
    _claim(mission, "WP01")
    implement(mission, "WP01")
    assert _for_review(mission, "WP01")[0] == 0
    settle(mission.repo)
    emit(mission, "WP01", "in_review", "bob")
    if earlier == "sent_back":
        feedback = mission.repo.parent / "feedback.md"
        feedback.write_text("**Issue 1**: rework the module.\n", encoding="utf-8")
        code, out = _invoke(
            tasks_app, ["move-task", "WP01", "--to", "planned", "--agent", "bob", "--review-feedback-file", str(feedback), "--mission", mission.slug, "--force"]
        )
        assert code == 0, out
        settle(mission.repo)
    _claim(mission, "WP02")
    implement(mission, "WP02")

    code, out = _for_review(mission, "WP02")

    assert code == 0 and _CODE not in out, out
    if earlier == "in_review":
        approve(mission, "WP01")
        emit(mission, "WP02", "in_review", "bob")
        approve(mission, "WP02")
        rc, consolidated = consolidate(mission)
        assert rc == 0, consolidated


def test_work_committed_after_the_claim_is_submitted(mission: Mission) -> None:
    # The positive control: the journey the prompt prescribes (claim, then commit) passes the gate.
    build_and_approve(mission, "WP01")
    _claim(mission, "WP02")
    implement(mission, "WP02")

    code, out = _for_review(mission, "WP02")

    assert code == 0, out
    assert _CODE not in out
