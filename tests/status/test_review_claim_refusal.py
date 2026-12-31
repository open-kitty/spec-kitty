"""#8770: a review claim is refused when the recorded lifecycle's own guard could never let its approval through."""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.status.models import Lane, StatusEvent
from specify_cli.status.store import read_events
from specify_cli.status.work_package_lifecycle import WorkPackageStartRejected, start_review_status
from tests._support.mission_definition import record_mission_type, record_without_guards
from tests._support.status_seed import seed_status_events, start_ledger

pytestmark = pytest.mark.fast

_SLUG = "099-review-claim"
_PEDRO = "claude::python-pedro"
_RENATA = "claude::reviewer-renata"
_CLAIM_AGAIN = f"agent action implement WP01 --mission {_SLUG} --agent <tool>::<implementer-profile>"


def _as(identity: str, role: str) -> str:
    """*identity* as the CLI records it: with the role it acts in."""
    return ":".join([*identity.split(":"), "", ""][:3]) + f":{role}"


def _handed_in(tmp_path: Path, implementer: str, *, held_by: str | None = None, guarded: bool = True) -> Path:
    """A Mission whose WP01 *implementer* handed in, and whose review *held_by* claimed."""
    feature_dir = tmp_path / "kitty-specs" / _SLUG
    feature_dir.mkdir(parents=True)
    if guarded:
        record_mission_type(feature_dir)
    else:
        record_without_guards(feature_dir, ("review-independent",))
    start_ledger(feature_dir)
    moves = [(Lane.PLANNED, Lane.CLAIMED), (Lane.CLAIMED, Lane.IN_PROGRESS), (Lane.IN_PROGRESS, Lane.FOR_REVIEW)]
    actors = [_as(implementer, "implementer")] * 3
    if held_by is not None:
        moves.append((Lane.FOR_REVIEW, Lane.IN_REVIEW))
        actors.append(_as(held_by, "reviewer"))
    seed_status_events(
        feature_dir,
        [
            StatusEvent(
                event_id=f"01REVCLA{number:018d}",
                mission_slug=_SLUG,
                wp_id="WP01",
                from_lane=source,
                to_lane=target,
                at=f"2026-12-31T10:00:{number:02d}+00:00",
                actor=actor,
                force=False,
                execution_mode="worktree",
            )
            for number, ((source, target), actor) in enumerate(zip(moves, actors, strict=True))
        ],
        record_definition=False,
    )
    return feature_dir


def _claim(feature_dir: Path, actor: str) -> str:
    return str(
        start_review_status(
            feature_dir=feature_dir,
            mission_slug=_SLUG,
            wp_id="WP01",
            actor=_as(actor, "reviewer"),
            workspace_context="review:/nonexistent/repo",
            execution_mode="worktree",
            repo_root=feature_dir.parents[1],
        ).to_lane
    )


@pytest.mark.parametrize(
    ("implementer", "held_by", "claimant", "says", "says_not"),
    [
        pytest.param(_PEDRO, None, _PEDRO, "must claim this review", "move-task", id="own-work"),
        pytest.param("claude:opus:python-pedro", None, "claude:sonnet:python-pedro", "must claim this review", "move-task", id="only-the-model-differs"),
        pytest.param("claude", None, _RENATA, "--to in_review\n", "must claim this review", id="implementer-without-a-profile"),
        pytest.param(_PEDRO, _PEDRO, _RENATA, "nobody can approve WP01 in this review", "--to in_review", id="implementer-already-holds-it"),
        pytest.param(_PEDRO, _RENATA, _PEDRO, f"{_RENATA} holds this review", "nobody can approve", id="implementer-joins-another-reviewers-review"),
    ],
)
def test_a_claim_that_cannot_end_in_an_approval_is_refused_with_the_way_forward(
    tmp_path: Path, implementer: str, held_by: str | None, claimant: str, says: str, says_not: str
) -> None:
    feature_dir = _handed_in(tmp_path, implementer, held_by=held_by)
    before = read_events(feature_dir)

    with pytest.raises(WorkPackageStartRejected) as refused:
        _claim(feature_dir, claimant)

    message = str(refused.value)
    assert message.startswith("REVIEW_CLAIM_NOT_SEPARATED: ") and says in message and says_not not in message, message
    somebody_can_approve = "must claim this review" in message or "holds this review" in message
    assert ("--to planned" in message) == (_CLAIM_AGAIN in message) == (not somebody_can_approve), message
    assert read_events(feature_dir) == before


@pytest.mark.parametrize(
    ("claimant", "guarded"),
    [pytest.param(_RENATA, True, id="another-profile"), pytest.param("codex", True, id="another-tool"), pytest.param(_PEDRO, False, id="no-guard-declared")],
)
def test_a_reviewer_the_lifecycle_would_let_approve_claims(tmp_path: Path, claimant: str, guarded: bool) -> None:
    assert _claim(_handed_in(tmp_path, _PEDRO, guarded=guarded), claimant) == Lane.IN_REVIEW


@pytest.mark.parametrize("asking", [pytest.param("claude", id="holder-without-its-profile"), pytest.param("claude::reviewer-rob", id="another-reviewer")])
def test_a_review_under_way_is_open_to_its_holder_and_to_another_reviewer(tmp_path: Path, asking: str) -> None:
    """The bare tool could not approve on its own; it is not shown to be someone else than the holder, whose verdict it records."""
    assert _claim(_handed_in(tmp_path, _PEDRO, held_by=_RENATA), asking) == Lane.IN_REVIEW
