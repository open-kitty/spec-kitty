"""Unit tests for the FR-012 operator attestation record (#5046 landing).

``specify_cli.consolidation.canceled_attestation`` — the record reader
(:func:`attestation_stamps`), the request validation, and the shape of
the annotation it writes. End to end: ``tests/terminus/test_mixed_lane_fail_recovery_and_attestation.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import typer

from specify_cli.consolidation import canceled_attestation as ca
from specify_cli.consolidation import executor
from specify_cli.core import authority
from specify_cli.status import InnerStateChanged, Lane, StatusEvent, materialize_snapshot, read_event_stream
from specify_cli.status.operator_acts import DISCONTINUED_KEY
from tests._support.operator_acts import attestation
from tests.terminus.post_approval_support import build_post_approval_mission, cancel_wp02

pytestmark = [pytest.mark.unit]

_OPERATOR = "operator"


def _event(seq: int, wp_id: str, from_lane: Lane, to_lane: Lane, *, actor: str = "claude") -> StatusEvent:
    return StatusEvent(
        event_id=f"01HXYZ{seq:020d}",
        mission_slug="m",
        wp_id=wp_id,
        from_lane=from_lane,
        to_lane=to_lane,
        at=f"2026-09-29T00:00:{seq:02d}+00:00",
        actor=actor,
        force=False,
        execution_mode="worktree",
        reason="r",
        reason_source=_OPERATOR,
    )


def _attestation(seq: int, wp_id: str = "WP02", **changes: Any) -> InnerStateChanged:
    return attestation(wp_id, event_id=f"01HXYZ{seq:020d}", **changes)


_CANCELED = _event(1, "WP02", Lane.IN_PROGRESS, Lane.CANCELED)


def test_valid_attestation_is_recognised_with_its_stamp_or_none() -> None:
    assert ca.attestation_stamps([_CANCELED], [_attestation(2, lane_head="abc123")]) == {"WP02": "abc123"}
    assert ca.attestation_stamps([_CANCELED], [_attestation(2)]) == {"WP02": None}


@pytest.mark.parametrize(
    "annotation",
    [
        _attestation(2, policy_metadata=None),
        _attestation(2, policy_metadata={ca.ATTESTATION_KEY: "something_else"}),
        _attestation(2, authority=None),
        _attestation(2, authority={"kind": "reviewer", "basis": "asserted"}),
    ],
    ids=["no marker", "another marker", "no authority", "another authority"],
)
def test_non_attestation_shapes_are_not_recognised(annotation: InnerStateChanged) -> None:
    assert ca.attestation_stamps([_CANCELED], [annotation]) == {}


def test_a_later_move_voids_the_attestation() -> None:
    assert ca.attestation_stamps([_CANCELED, _event(3, "WP02", Lane.CANCELED, Lane.IN_PROGRESS)], [_attestation(2)]) == {}


def test_taking_discontinued_work_up_again_voids_the_attestation() -> None:
    """What the operator checked says nothing about the work that follows, also once it is discontinued again."""
    stopped, resumed = (_attestation(seq, policy_metadata={DISCONTINUED_KEY: value}) for seq, value in ((2, True), (4, False)))
    stopped_again = _attestation(5, policy_metadata={DISCONTINUED_KEY: True})

    assert set(ca.attestation_stamps([], [stopped, _attestation(3)])) == {"WP02"}
    assert ca.attestation_stamps([], [stopped, _attestation(3), resumed, stopped_again]) == {}


def test_a_migration_row_or_another_work_packages_move_does_not_void_it() -> None:
    migrated = _event(3, "WP02", Lane.PLANNED, Lane.CLAIMED, actor="migration:backfill_runtime_state")
    other = _event(4, "WP01", Lane.APPROVED, Lane.DONE)

    assert set(ca.attestation_stamps([_CANCELED, migrated, other], [_attestation(2)])) == {"WP02"}


def test_the_latest_attestation_wins() -> None:
    """A re-attestation advances the stamp (each explicit attestation is a new operator act)."""
    assert ca.attestation_stamps([_CANCELED], [_attestation(2, lane_head="old"), _attestation(3, lane_head="new")]) == {"WP02": "new"}


def test_validate_dedupes_and_allows_empty() -> None:
    assert ca.validate_attestation_request(["WP02", "WP02"], "checked", acceptably_canceled=frozenset({"WP02"})) == ("WP02",)
    assert ca.validate_attestation_request([], None, acceptably_canceled=frozenset()) == ()


@pytest.mark.usefixtures("real_events")
def test_the_attestation_is_recorded_as_an_operators_act_and_moves_nothing(tmp_path: Path) -> None:
    """Through the real services: the reason, the authority as asserted, the lane head; the work package's row is unchanged."""
    mission = build_post_approval_mission(tmp_path, "lanes")
    cancel_wp02(mission)
    before = materialize_snapshot(mission.feature_dir).work_packages["WP02"]
    (decision,) = ca.authorise_attestations(["WP02"], "ivan", mission.repo)

    ca.record_canceled_superseded_attestation(
        repo_root=mission.repo,
        feature_dir=mission.feature_dir,
        mission_slug=mission.slug,
        wp_id="WP02",
        reason="  verified by hand: file removed on the lane  ",
        decision=decision,
    )

    stream = read_event_stream(mission.feature_dir)
    act = stream.annotations[-1]
    head = mission.rev(mission.lane_branches["WP02"])
    assert act.delta.note == "verified by hand: file removed on the lane"
    assert act.authority == {"kind": "operator", "basis": "asserted"}
    assert act.actor["tool"] == "ivan"
    assert ca.attestation_stamps(stream.transitions, stream.annotations) == {"WP02": head}
    assert materialize_snapshot(mission.feature_dir).work_packages["WP02"] == before


def test_an_authority_source_that_denies_the_operator_refuses_before_anything_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class _Denies:
        def holds(self, *_args: object) -> authority.Holding:
            return authority.Holding.DOES_NOT_HOLD

    monkeypatch.setattr(authority, "source_situation", lambda _root: authority.AuthoritySource("roster:team"))
    monkeypatch.setattr(
        "specify_cli.coordination.status_transition.emit_inner_state_changed_transactional", lambda *_a, **_k: pytest.fail("nothing may be recorded")
    )

    with authority.resolver_registered("roster", _Denies()), pytest.raises(typer.Exit) as excinfo:
        executor._record_operator_attestations(tmp_path, "m", wp_ids=("WP02",), reason="checked", acceptably_canceled=frozenset({"WP02"}))

    assert excinfo.value.exit_code == 1
    assert "AUTHORITY_NOT_HELD" in capsys.readouterr().out


def test_cli_boundary_requires_reason_with_the_flag() -> None:
    from specify_cli.cli.commands.consolidate import _validated_attestation_flags

    with pytest.raises(typer.Exit) as excinfo:
        _validated_attestation_flags(["WP02"], "   ")
    assert excinfo.value.exit_code == 2


def test_cli_boundary_dedupes_and_tolerates_a_lone_reason() -> None:
    from specify_cli.cli.commands.consolidate import _validated_attestation_flags

    assert _validated_attestation_flags(["WP02", " WP02 ", "WP03"], "checked") == ("WP02", "WP03")
    assert _validated_attestation_flags(None, "inert reason") == ()
    assert _validated_attestation_flags(None, None) == ()


def test_cli_boundary_treats_unresolved_typer_defaults_as_absent() -> None:
    """A direct ``consolidate()`` call that omits the flags passes ``OptionInfo`` sentinels."""
    from specify_cli.cli.commands.consolidate import _validated_attestation_flags

    assert _validated_attestation_flags(typer.Option(None), typer.Option(None)) == ()


# --------------------------------------------------------------------------- #
# Unit-level homes of the attestation rejection / dry-run notice contracts
# (formerly only reachable through the mixed-lane fail/attestation e2e)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_validate_refuses_a_missing_or_blank_reason_and_names_both_flags(reason: str | None) -> None:
    with pytest.raises(ca.AttestationError) as excinfo:
        ca.validate_attestation_request(["WP02"], reason, acceptably_canceled=frozenset({"WP02"}))
    assert ca.ATTEST_FLAG in str(excinfo.value)
    assert ca.ATTEST_REASON_FLAG in str(excinfo.value)


@pytest.mark.parametrize("wp_id", ["WP01", "WP99"], ids=["not-canceled", "unknown-wp"])
def test_validate_refuses_a_wp_that_is_not_acceptably_canceled_and_says_nothing_was_recorded(wp_id: str) -> None:
    """The request is all-or-nothing: one offender beside a valid WP refuses the whole request and names only the offender."""
    with pytest.raises(ca.AttestationError) as excinfo:
        ca.validate_attestation_request(["WP02", wp_id], "checked", acceptably_canceled=frozenset({"WP02"}))
    message = str(excinfo.value)
    assert f"not one: {wp_id}" in message
    assert "WP02" not in message
    assert "Nothing was recorded." in message


@pytest.mark.git_repo
def test_dry_run_cli_prints_the_attestation_notice_and_still_forecasts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The ONE CLI smoke for the FR-012 dry-run notice (#5653).

    Drives the real ``consolidate`` Typer command in a real git repository with
    one real Mission directory. Only the true downstream boundary is stubbed: the
    dry-run forecast, captured so the test can see it still runs after the
    notice. The notice's decision table lives in the unit tests below.
    """
    import json
    import subprocess

    import typer
    from typer.testing import CliRunner

    from specify_cli.cli.commands import consolidate as consolidate_module

    slug = "attest-smoke-01M43DRV"
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    (repo / ".kittify").mkdir()
    mission_dir = repo / "kitty-specs" / slug
    mission_dir.mkdir(parents=True)
    meta = {
        "mission_id": "01M43DRVZZZZZZZZZZZZZZZZZZ",
        "mid8": "01M43DRV",
        "mission_slug": slug,
        "slug": slug,
        "friendly_name": "Attestation smoke",
        "mission_type": "software-dev",
        "target_branch": "main",
        "created_at": "2026-10-04T00:00:00Z",
        "topology": "single_branch",
    }
    (mission_dir / "meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "init")
    monkeypatch.chdir(repo)
    forecasts: list[dict[str, object]] = []
    monkeypatch.setattr(consolidate_module, "run_dry_run_forecast", lambda **kwargs: forecasts.append(kwargs))
    app = typer.Typer()
    app.command()(consolidate_module.consolidate)

    result = CliRunner().invoke(app, ["--dry-run", "--mission", slug, ca.ATTEST_FLAG, "WP02", ca.ATTEST_REASON_FLAG, "checked"])

    assert result.exit_code == 0, result.output
    assert ca.dry_run_attestation_notice(("WP02",), dry_run=True, json_output=False) in " ".join(result.output.split())
    assert len(forecasts) == 1  # the notice does not replace the forecast


# #5653: the ``consolidate --dry-run`` "attestation not applied" notice is a pure
# decision, unit-tested here instead of through the CLI's call graph. One CLI
# smoke (``test_dry_run_cli_prints_the_attestation_notice_and_still_forecasts``,
# directly above) keeps the wiring honest.
_DRY_RUN_NOTICE = "--attest-canceled-superseded is not applied with --dry-run: nothing is recorded, and the forecast does not evaluate mixed-lane attribution."


def test_dry_run_notice_names_the_flag_for_a_human_dry_run() -> None:
    notice = ca.dry_run_attestation_notice(("WP02",), dry_run=True, json_output=False)

    # Byte-identical to the pre-extraction inline text, built from ATTEST_FLAG.
    assert notice == _DRY_RUN_NOTICE


@pytest.mark.parametrize(
    ("attested_wps", "dry_run", "json_output"),
    [
        pytest.param((), True, False, id="no-attestation"),
        pytest.param(("WP02",), False, False, id="real-run-records-it"),
        pytest.param(("WP02",), True, True, id="json-output-stays-clean"),
    ],
)
def test_dry_run_notice_is_silent_otherwise(attested_wps: tuple[str, ...], dry_run: bool, json_output: bool) -> None:
    assert ca.dry_run_attestation_notice(attested_wps, dry_run=dry_run, json_output=json_output) is None
