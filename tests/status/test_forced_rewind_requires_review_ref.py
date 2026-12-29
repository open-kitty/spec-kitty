"""A rewind out of review cites its review feedback, or is forced across an edge the Mission's lifecycle declares.

#6514: a forced ``for_review -> in_progress`` once appended a row with ``review_ref: null``
that ``agent status validate`` then refused for good. The requirement is Core's integrity check
on an unforced rewind (``status.wp_state.integrity_refusal``). A forced one bridges the authored
``review-ref`` guard of its declared edge (Operator ruling, 26 Dec 2026) and records the
operator-rewind marker, because the Events contract requires a pointer forced or not. No force crosses an undeclared edge (FR-009,
``tests/status/test_recorded_lifecycle_legality.py``).
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from spec_kitty_events import StatusTransitionPayload
from spec_kitty_events import validate_transition as validate_wire_transition
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.status import app
from specify_cli.status.models import GuardContext
from specify_cli.status.transitions import validate_transition
from specify_cli.status.wp_state import REVIEW_REF_REQUIRED_EDGES
from tests._support.mission_definition import foundation_lifecycle

pytestmark = pytest.mark.fast

runner = CliRunner()

_MISSION_SLUG = "017-test-feature"


def _decide(from_lane: str, to_lane: str, ctx: GuardContext) -> tuple[bool, str | None]:
    """The move's decision under the foundation lifecycle the pinned software-dev records."""
    return validate_transition(from_lane, to_lane, ctx, lifecycle=foundation_lifecycle())


@pytest.fixture(autouse=True)
def _disable_emit_side_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep these tests on local persistence: the fan-out is not under test here."""
    import specify_cli.status.emit as status_emit

    monkeypatch.setattr(status_emit, "_status_fan_out", lambda *args, **kwargs: None)


_HOP_EXTRA: dict[str, list[str]] = {
    "claimed": [],
    "in_progress": [],
    "for_review": ["--subtasks-complete", "--implementation-evidence-present"],
    "in_review": [],
    "approved": ["--review-result-json", '{"reviewer": "reviewer-renata", "verdict": "approved", "reference": "review-cycle://WP01/1"}'],
}


def _advance_to(feature_dir: Path, target: str) -> None:
    """Seed ``planned`` then walk the WP to *target* through the real ``emit`` command."""
    from tests.status.conftest import seed_wp_to_planned

    seed_wp_to_planned(feature_dir, "WP01", slug=_MISSION_SLUG)
    lanes = ["claimed", "in_progress", "for_review", "in_review", "approved"]
    for to_lane in lanes[: lanes.index(target) + 1]:
        result = runner.invoke(
            app,
            ["emit", "WP01", "--to", to_lane, "--actor", "codex", "--mission", _MISSION_SLUG, "--json", *_HOP_EXTRA[to_lane]],
        )
        assert result.exit_code == 0, f"seed hop to {to_lane} failed: {result.stdout}"


def _invoke(repo: Path, argv: list[str]):
    with (
        patch("specify_cli.cli.commands.agent.status.locate_project_root", return_value=repo),
        patch("specify_cli.cli.commands.agent.status._find_mission_slug", return_value=_MISSION_SLUG),
    ):
        return runner.invoke(app, argv)


def _forced_rewind(repo: Path, *extra: str):
    return _invoke(
        repo,
        [
            "emit",
            "WP01",
            "--to",
            "in_progress",
            "--actor",
            "codex",
            "--mission",
            _MISSION_SLUG,
            "--force",
            "--reason",
            "source boundary changed",
            "--json",
            *extra,
        ],
    )


def _rows(feature_dir: Path) -> list[dict]:
    return [json.loads(line) for line in feature_dir.joinpath("status.events.jsonl").read_text().splitlines() if line.strip()]


def _lane_rows(rows: list[dict]) -> list[dict]:
    return [row for row in rows if "from_lane" in row]


def _assert_validate_clean(repo: Path) -> None:
    result = _invoke(repo, ["validate", "--mission", _MISSION_SLUG, "--json"])
    payload = json.loads(result.stdout)
    assert payload["passed"] is True, payload["errors"]
    assert result.exit_code == 0, result.stdout


def _repo_at(tmp_path: Path, lane: str) -> Path:
    """A mission whose WP01 sits in *lane*, driven through the real ``emit`` command."""
    repo = tmp_path / "repo"
    feature_dir = repo / "kitty-specs" / _MISSION_SLUG
    feature_dir.mkdir(parents=True)
    (repo / ".kittify").mkdir()
    with (
        patch("specify_cli.cli.commands.agent.status.locate_project_root", return_value=repo),
        patch("specify_cli.cli.commands.agent.status._find_mission_slug", return_value=_MISSION_SLUG),
    ):
        _advance_to(feature_dir, lane)
    return repo


@pytest.fixture(params=["for_review", "in_review", "approved"])
def repo_in_gated_lane(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[Path, str]:
    """A mission whose WP01 sits in a lane of the gated family (#6514, #6955, #7080)."""
    lane = str(request.param)
    return _repo_at(tmp_path, lane), lane


@pytest.mark.regression
def test_a_forced_gated_rewind_on_a_declared_edge_yields_to_its_authored_guard(repo_in_gated_lane: tuple[Path, str]) -> None:
    """The lifecycle declares ``-> in_progress`` from this lane under its ``review-ref`` guard: force bridges that guard,
    and the row records the operator-rewind marker, so the Events contract and ``agent status validate`` accept it."""
    repo, lane = repo_in_gated_lane
    feature_dir = repo / "kitty-specs" / _MISSION_SLUG
    rows_before = len(_rows(feature_dir))

    result = _forced_rewind(repo)

    assert result.exit_code == 0, result.stdout
    assert len(_rows(feature_dir)) == rows_before + 1
    appended = _lane_rows(_rows(feature_dir))[-1]
    assert (appended["from_lane"], appended["to_lane"], appended["force"]) == (lane, "in_progress", True)
    assert appended["review_ref"] == "force-override"
    contract = validate_wire_transition(
        StatusTransitionPayload.model_validate({key: appended[key] for key in StatusTransitionPayload.model_fields if key in appended})
    )
    assert contract.valid, contract.violations
    payload = json.loads(_invoke(repo, ["validate", "--mission", _MISSION_SLUG, "--json"]).stdout)
    assert payload["errors"] == [], payload


@pytest.mark.regression
def test_pointer_carrying_gated_rewind_still_appends(repo_in_gated_lane: tuple[Path, str]) -> None:
    """Positive control on the same fixture: the identical request plus a pointer appends."""
    repo, lane = repo_in_gated_lane
    feature_dir = repo / "kitty-specs" / _MISSION_SLUG
    before = len(_rows(feature_dir))

    result = _forced_rewind(repo, "--review-ref", "force-override")

    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["to_lane"] == "in_progress"
    rows = _rows(feature_dir)
    assert len(rows) == before + 1
    appended = _lane_rows(rows)[-1]
    assert (appended["from_lane"], appended["to_lane"]) == (lane, "in_progress")
    assert appended["force"] is True
    assert appended["review_ref"] == "force-override"
    _assert_validate_clean(repo)


# ---------------------------------------------------------------------------
# Unit pins: the requirement lives on the FSM edge, and only on that edge
# ---------------------------------------------------------------------------


def _ctx(**overrides: object):
    from specify_cli.status.models import GuardContext

    base: dict[str, object] = {"force": True, "actor": "codex", "reason": "source boundary changed"}
    base.update(overrides)
    return GuardContext(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("from_lane", "to_lane"),
    [
        ("for_review", "in_progress"),
        # #6955: a pointerless forced rewind from `approved` also recorded a row
        # hosted sync rejects.
        ("approved", "in_progress"),
        # #7080 closed the #6955 deferral. ``in_review -> in_progress`` is admitted here
        # only when the request carries a pointer, and the status emit path now derives
        # that pointer from the structured review result. The deferral was pinned as
        # still admitted so it could not flip silently; this is that deliberate flip.
        ("in_review", "in_progress"),
    ],
)
def test_requires_review_ref_covers_the_gated_family(from_lane: str, to_lane: str) -> None:
    from specify_cli.status.wp_state import requires_review_ref

    assert requires_review_ref(from_lane, to_lane) is True


@pytest.mark.parametrize(
    ("from_lane", "to_lane"),
    [
        ("for_review", "planned"),
        ("for_review", "in_review"),
        ("in_review", "planned"),
        ("in_review", "approved"),
        ("approved", "planned"),
        ("approved", "done"),
        ("done", "in_progress"),
        ("canceled", "planned"),
        ("planned", "in_progress"),
        ("nonsense-lane", "in_progress"),
    ],
)
def test_requires_review_ref_excludes_every_other_edge(from_lane: str, to_lane: str) -> None:
    """The requirement is scoped to the gated family; a malformed lane is not a member, never a raise."""
    from specify_cli.status.wp_state import requires_review_ref

    assert requires_review_ref(from_lane, to_lane) is False


@pytest.mark.parametrize("review_ref", ["force-override", "review-cycle://WP01/1"])
def test_a_forced_rewind_with_a_pointer_is_admitted(review_ref: str) -> None:
    assert _decide("for_review", "in_progress", _ctx(review_ref=review_ref)) == (True, None)


@pytest.mark.parametrize("review_ref", ["", "   ", None])
def test_a_blank_pointer_does_not_satisfy_the_requirement(review_ref: str | None) -> None:
    ok, error = _decide("for_review", "in_progress", GuardContext(actor="codex", review_ref=review_ref))

    assert (ok, error) == (False, "Transition requires review_ref (review feedback reference)")


@pytest.mark.parametrize(
    ("from_lane", "to_lane"),
    sorted((from_lane.value, to_lane.value) for from_lane, to_lane in REVIEW_REF_REQUIRED_EDGES),
)
def test_every_gated_edge_refuses_an_unforced_pointerless_attempt(from_lane: str, to_lane: str) -> None:
    """An unforced, pointerless attempt on every member of ``REVIEW_REF_REQUIRED_EDGES`` is refused, declared edge or not."""
    ok, error = _decide(from_lane, to_lane, GuardContext(actor="codex"))

    assert ok is False
    assert error is not None and "review_ref" in error


def test_validator_reads_the_same_requirement() -> None:
    """The auditor's finding appears exactly when the writer's rule refuses."""
    from specify_cli.status.validate import validate_event_schema

    base = {
        "event_id": "01M68J63NCYKK6X90EG8HYNE6K",
        "mission_slug": _MISSION_SLUG,
        "wp_id": "WP01",
        "from_lane": "for_review",
        "to_lane": "in_progress",
        "at": "2026-10-31T08:00:00+00:00",
        "actor": "codex",
        "force": True,
        "reason": "source boundary changed",
        "execution_mode": "worktree",
    }

    blank = validate_event_schema(dict(base, review_ref=None))
    spaced = validate_event_schema(dict(base, review_ref="   "))
    cited = validate_event_schema(dict(base, review_ref="review-cycle://WP01/1"))

    assert blank == ["Event 01M68J63NCYKK6X90EG8HYNE6K: for_review->in_progress without review_ref"]
    assert spaced == blank, "a whitespace-only pointer must not satisfy the auditor either"
    assert cited == []


def test_move_task_plan_supplies_the_sentinel_on_the_auto_promoted_rewind() -> None:
    """#6514: the backward move is promoted to a forced rewind, so it must cite one.

    Before this, ``move-task`` set the ``force-override`` sentinel only for an explicit
    ``--force``. An unforced ``for_review -> in_progress`` was auto-promoted to
    ``emit_force=True`` with ``review_ref=None`` -- the same row ``status validate``
    refuses. Both force routes now carry the one sentinel.
    """
    from specify_cli.cli.commands.agent.tasks_transition_core import build_transition_plan

    for explicit_force in (False, True):
        plan = build_transition_plan(
            old_lane="for_review",
            target_lane="in_progress",
            force=explicit_force,
            review_feedback_pointer=None,
            arb_review_ref=None,
            note_text=None,
        )
        assert plan.emit_force is True, f"force={explicit_force}: the rewind is no longer forced"
        assert plan.emit_review_ref == "force-override", f"force={explicit_force}: no pointer on a forced rewind"


@pytest.mark.parametrize("review_ref", [0, 5, ["ref"], {"ref": 1}, 3.5])
def test_a_non_string_pointer_is_not_a_pointer(review_ref: object) -> None:
    """A corrupt log must produce a finding, never a crash, in both authorities."""
    from specify_cli.status.validate import validate_event_schema
    from specify_cli.status.wp_state import has_review_ref

    assert has_review_ref(review_ref) is False
    ok, _ = _decide("for_review", "in_progress", GuardContext(actor="codex", review_ref=review_ref))  # type: ignore[arg-type]
    assert ok is False

    findings = validate_event_schema(
        {
            "event_id": "01M68J63NCYKK6X90EG8HYNE6K",
            "mission_slug": _MISSION_SLUG,
            "wp_id": "WP01",
            "from_lane": "for_review",
            "to_lane": "in_progress",
            "at": "2026-10-31T08:00:00+00:00",
            "actor": "codex",
            "force": True,
            "reason": "source boundary changed",
            "execution_mode": "worktree",
            "review_ref": review_ref,
        }
    )
    assert findings == ["Event 01M68J63NCYKK6X90EG8HYNE6K: for_review->in_progress without review_ref"]


@pytest.mark.parametrize(
    ("from_lane", "to_lane"),
    [
        ("in_review", "planned"),
        ("approved", "planned"),
        ("in_progress", "planned"),
        ("blocked", "in_progress"),
        # ``in_review -> in_progress`` moved OUT of this list in #7080: it is a gated
        # edge now, and its pointer-carrying arm is pinned by the #7080 tests below.
        # This list stays the "still admitted with only actor + reason" set.
    ],
)
def test_force_elsewhere_is_unchanged(from_lane: str, to_lane: str) -> None:
    """T008: every forced declared edge outside the requirement set still admits actor + reason.

    ``in_review -> in_progress`` moved OUT of this list in #7080 (it is a gated edge
    now, and its pointer-carrying arm is pinned below). ``approved -> planned`` and
    ``in_progress -> planned`` stay: they are review-rejection edges, not the gated
    rewind family.
    """
    from specify_cli.status.wp_state import requires_review_ref

    assert requires_review_ref(from_lane, to_lane) is False
    ctx = GuardContext(force=True, actor="admin", reason="operator override")

    ok, error = _decide(from_lane, to_lane, ctx)

    assert (ok, error) == (True, None), f"{from_lane} -> {to_lane} changed: {error}"


def test_migration_actor_is_exempt_from_the_requirement() -> None:
    """A ``migration:`` actor reconstructs state; it follows the #5446 exemption, an operator does not."""
    migration = _decide("for_review", "in_progress", GuardContext(actor="migration:backfill"))
    assert "guard 'review-ref' fail" in str(migration[1])  # Core's own check let it through; the authored guard has no exemption
    assert _decide("for_review", "in_progress", GuardContext(actor="codex")) == (False, "Transition requires review_ref (review feedback reference)")


def test_move_task_for_review_to_planned_is_not_given_the_sentinel_by_the_edge_rule() -> None:
    """The #6514 sentinel fill follows the owning edge set, not a wider copy of it.

    ``for_review -> planned`` is not in ``REVIEW_REF_REQUIRED_EDGES`` (the validator does not
    flag it). An explicit ``--force`` still gets ``force-override`` from the command's
    long-standing rule; an auto-promoted move gets none from the new rule.
    """
    from specify_cli.cli.commands.agent.tasks_transition_core import build_transition_plan

    def plan(force: bool):
        return build_transition_plan(
            old_lane="for_review",
            target_lane="planned",
            force=force,
            review_feedback_pointer=None,
            arb_review_ref=None,
            note_text="reset",
        )

    assert plan(True).emit_review_ref == "force-override"
    auto = plan(False)
    assert auto.emit_force is True
    assert auto.emit_review_ref is None


# ---------------------------------------------------------------------------
# #6955: the emitter, the local set and the pinned contract must agree
# ---------------------------------------------------------------------------


def _plan(old_lane: str, target_lane: str = "in_progress", *, pointer: str | None = None, force: bool = False):
    from specify_cli.cli.commands.agent.tasks_transition_core import build_transition_plan

    return build_transition_plan(
        old_lane=old_lane,
        target_lane=target_lane,
        force=force,
        review_feedback_pointer=pointer,
        arb_review_ref=None,
        note_text=None,
        lifecycle=foundation_lifecycle(),
    )


@pytest.mark.parametrize("old_lane", ["for_review", "approved"])
def test_emitted_forced_family_rewind_cites_the_sentinel(old_lane: str) -> None:
    """#6955: a forced rewind with no pointer still emits a wire-valid row."""
    plan = _plan(old_lane)

    assert plan.emit_force is True
    assert plan.emit_review_ref == "force-override"


def test_approved_reopen_with_a_pointer_stays_force_free_and_cites_it(tmp_path: Path) -> None:
    """The #6845 arm, unchanged: usable evidence wins over the sentinel."""
    pointer = str(tmp_path / "review-feedback.md")
    plan = _plan("approved", pointer=pointer)

    assert plan.emit_force is False
    assert plan.emit_review_ref == pointer


def _wire_payload(from_lane: str, to_lane: str, *, force: bool, review_ref: str | None, reason: str = "rewind"):
    from spec_kitty_events.status import ExecutionMode, Lane, StatusTransitionPayload

    return StatusTransitionPayload(
        mission_slug=_MISSION_SLUG,
        wp_id="WP01",
        from_lane=Lane(from_lane),
        to_lane=Lane(to_lane),
        actor="codex",
        force=force,
        reason=reason,
        execution_mode=ExecutionMode("direct_repo"),
        review_ref=review_ref,
        evidence=None,
    )


def test_local_edge_set_equals_the_contract_members_it_claims() -> None:
    """`SC-003`/`FR-009`: one local set, holding exactly the contract's gated family.

    The per-member half is the non-vacuity control: each member is proven to be a
    real requirement of the *pinned dependency* (a pointerless payload is rejected,
    its sentinel-carrying twin accepted), so the local set cannot be narrowed
    without this failing -- and a member added beyond the contract fails here too.

    #6955 pinned this as two members with ``in_review -> in_progress`` deliberately
    absent, because the emit path did not turn a structured ``review_result`` into
    a ``review_ref`` (follow-up #7080). That derivation now exists, so the third
    member is here: the deferral flipped deliberately, in the pin that guarded it.
    """
    from spec_kitty_events.status import validate_transition
    from specify_cli.status.wp_state import REVIEW_REF_REQUIRED_EDGES

    expected = {
        ("for_review", "in_progress"),
        ("approved", "in_progress"),
        ("in_review", "in_progress"),
    }
    assert {(from_lane.value, to_lane.value) for from_lane, to_lane in REVIEW_REF_REQUIRED_EDGES} == expected

    for from_lane, to_lane in sorted(expected):
        assert validate_transition(_wire_payload(from_lane, to_lane, force=True, review_ref=None)).valid is False, (
            f"{from_lane} -> {to_lane}: the pinned contract no longer requires a review_ref, so the local set is now wider than the contract"
        )
        assert validate_transition(_wire_payload(from_lane, to_lane, force=True, review_ref="force-override")).valid is True


def test_the_contract_is_the_released_pin_not_a_local_patch() -> None:
    """`FR-009`: the fix conforms the payload; it never edits or re-pins the dependency."""
    from importlib.metadata import version
    from pathlib import Path

    import spec_kitty_events
    from packaging.requirements import Requirement
    from packaging.version import Version

    installed = version("spec-kitty-events")
    package_path = Path(spec_kitty_events.__file__).resolve()
    assert "site-packages" in package_path.parts, f"spec_kitty_events is not the installed package: {package_path}"

    declared = [
        Requirement(line.strip().strip(",").strip('"'))
        for line in (Path("pyproject.toml").read_text(encoding="utf-8").splitlines())
        if "spec-kitty-events" in line and line.strip().startswith('"')
    ]
    assert declared, "pyproject.toml no longer declares spec-kitty-events"
    assert any(Version(installed) in req.specifier for req in declared), (
        f"installed spec-kitty-events {installed} is outside the declared range {[str(r.specifier) for r in declared]}"
    )


@pytest.mark.parametrize("old_lane", ["for_review", "approved"])
def test_the_planner_reads_no_io_on_the_gated_family(old_lane: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """`NFR-002`: the widened predicate is a membership test, not a new read.

    The probe patches the production planner's would-be I/O seams to fail, then
    calls the real entry point -- so a future edit that starts resolving a
    pointer, a pin or a file here turns red instead of silently adding a read.
    """
    import subprocess

    def _no_io(*args: object, **kwargs: object):
        raise AssertionError("build_transition_plan performed I/O on the gated family")

    monkeypatch.setattr(Path, "read_text", _no_io)
    monkeypatch.setattr(Path, "open", _no_io)
    monkeypatch.setattr(subprocess, "run", _no_io)

    pointer = str(tmp_path / "review-feedback.md")
    plan = _plan(old_lane, pointer=pointer)

    # ``approved`` reads the supplied pointer; ``for_review``/``in_review`` take the
    # sentinel (their pointer arms are the rejection writer's). Either way, the plan
    # is produced with a wire-valid pointer and no I/O.
    assert plan.emit_review_ref in (pointer, "force-override")


# ---------------------------------------------------------------------------
# #6955: the writer's verdicts (unit) and the auditor's finding
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("from_lane", ["in_review", "approved"])
def test_force_bridges_the_authored_review_ref_guard_on_the_added_edges(from_lane: str) -> None:
    """On an edge the lifecycle declares, a forced rewind yields to its authored ``review-ref`` guard, which force bridges."""
    assert _decide(from_lane, "in_progress", _ctx()) == (True, None)
    # ... while the unforced, pointerless twin is refused.
    assert _decide(from_lane, "in_progress", GuardContext(actor="codex", reason="why"))[0] is False


@pytest.mark.parametrize("from_lane", ["in_review", "approved"])
def test_auditor_reports_a_pointerless_family_row(from_lane: str) -> None:
    """`FR-002`: the auditor reads the same set, so the stored row is reported."""
    from specify_cli.status.validate import validate_event_schema

    event = {
        "event_id": "01M68J63NCYKK6X90EG8HYNE6K",
        "mission_slug": _MISSION_SLUG,
        "wp_id": "WP01",
        "from_lane": from_lane,
        "to_lane": "in_progress",
        "at": "2026-10-31T08:00:00+00:00",
        "actor": "codex",
        "force": True,
        "reason": "operator rewind",
        "execution_mode": "worktree",
        "review_ref": None,
    }

    assert validate_event_schema(event) == [f"Event 01M68J63NCYKK6X90EG8HYNE6K: {from_lane}->in_progress without review_ref"]
    # Positive control on the same row: the sentinel-carrying twin is clean.
    assert validate_event_schema({**event, "review_ref": "force-override"}) == []


# ---------------------------------------------------------------------------
# #7080: the contract's third gated rewind, ``in_review -> in_progress``
#
# Its evidence is a STRUCTURED review result, which the status emit path never
# turned into a ``review_ref`` (#6955 deferred the edge for exactly this reason).
# The pointerless refusal is covered by the gated-lane fixture above; these pin
# that the structured reference becomes the recorded, wire-valid pointer.
# ---------------------------------------------------------------------------

_REVIEW_RESULT_JSON = json.dumps({"reviewer": "reviewer-renata", "verdict": "changes_requested", "reference": "review-cycle://WP01/7"})


@pytest.fixture
def repo_in_in_review(tmp_path: Path) -> Path:
    return _repo_at(tmp_path, "in_review")


def _assert_wire_valid(row: dict) -> None:
    """Rebuild the recorded row as the shared wire payload and validate it (#7080).

    Hosted sync enforces this contract, so a row it rejects is a row that never
    propagates. This is the issue's own complaint, not a proxy.
    """
    from spec_kitty_events.status import ExecutionMode, Lane, StatusTransitionPayload, validate_transition

    payload = StatusTransitionPayload(
        mission_slug=row["mission_slug"],
        wp_id=row["wp_id"],
        from_lane=Lane(row["from_lane"]),
        to_lane=Lane(row["to_lane"]),
        actor=row["actor"] if isinstance(row["actor"], str) else "unknown",
        force=row["force"],
        reason=row["reason"],
        execution_mode=ExecutionMode(row["execution_mode"]),
        review_ref=row["review_ref"],
        evidence=None,
    )
    result = validate_transition(payload)
    assert result.valid is True, (row, getattr(result, "violations", None))


@pytest.mark.regression
@pytest.mark.parametrize("force", [True, False], ids=["forced", "review-loop"])
def test_structured_review_result_threads_the_pointer_onto_the_wire(repo_in_in_review: Path, force: bool) -> None:
    """#7080: the recorded row cites the structured review's reference and validates.

    Before the fix the forced request appended ``review_ref: null`` -- wire-invalid
    even though the caller had supplied a reference in structured form. The unforced
    arm is the ordinary review loop (the legitimate write #6955 was protecting): the
    reviewer rejects and the structured result is the only evidence.
    """
    feature_dir = repo_in_in_review / "kitty-specs" / _MISSION_SLUG
    before = len(_rows(feature_dir))

    if force:
        result = _forced_rewind(repo_in_in_review, "--review-result-json", _REVIEW_RESULT_JSON)
    else:
        result = _invoke(
            repo_in_in_review,
            ["emit", "WP01", "--to", "in_progress", "--actor", "codex", "--mission", _MISSION_SLUG, "--review-result-json", _REVIEW_RESULT_JSON, "--json"],
        )

    assert result.exit_code == 0, result.stdout
    rows = _rows(feature_dir)
    assert len(rows) == before + 1
    appended = _lane_rows(rows)[-1]
    assert (appended["from_lane"], appended["to_lane"]) == ("in_review", "in_progress")
    assert appended["force"] is force
    assert appended["review_ref"] == "review-cycle://WP01/7", appended
    _assert_wire_valid(appended)
    _assert_validate_clean(repo_in_in_review)
