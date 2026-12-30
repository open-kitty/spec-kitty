"""Verdict matrix, policy and opt-out of :mod:`specify_cli.git.origin_freshness` (FR-006/007/009/010/017).

Every classification test drives REAL git: a bare remote, clone A (the repository
under check) and clone B (the second clone that pushes ahead of A). The policy
tests build :class:`FreshnessVerdict` values directly because the policy is a
pure function of them.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from kernel.git import GitCommandError
from kernel.git.remote import tracking_ref
from kernel.git import remote as kernel_remote
from tests._support.default_ledger import use_empty_services
from tests._support.status_seed import seed_status_rows
from specify_cli.git.origin_freshness import (
    ORIGIN_CHECK_ENV,
    ORIGIN_LANE_DIVERGED,
    ORIGIN_LANE_STALE,
    ORIGIN_COMPARE_FAILED,
    ORIGIN_REMOTE_AMBIGUOUS,
    ORIGIN_UNREACHABLE,
    FreshnessState,
    FreshnessVerdict,
    OriginCheckMode,
    OriginCheckSetting,
    OriginFreshnessRefused,
    ReviewLaneKind,
    approved_lane_branches,
    check_branches,
    enforce_merge_gate,
    plan_review_lane,
    resolve_origin_check_mode,
)
from specify_cli.lanes.persistence import read_lanes_json
from tests.terminus.conftest import _cancel_event
from tests.terminus.lanes_fixture import build_lanes_mission
from tests._support.two_clone import (
    attach_and_push,
    clone_from,
    isolated_git_env,
    make_bare_remote,
    unreachable_remote,
)

pytestmark = [pytest.mark.git_repo]

_FLAG_WARN_SETTING = OriginCheckSetting(OriginCheckMode.WARN, "flag")
_ENFORCE_SETTING = OriginCheckSetting(OriginCheckMode.ENFORCE, "default")
_OPT_OUT_LINE = "Opt out (not recommended): --origin-check warn, or SPEC_KITTY_ORIGIN_CHECK=warn."


@pytest.fixture(autouse=True)
def _origin_check_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """An operator's exported ``SPEC_KITTY_ORIGIN_CHECK`` must not flip the default-mode assertions here."""
    monkeypatch.delenv(ORIGIN_CHECK_ENV, raising=False)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, name: str, content: str = "x", message: str | None = None) -> str:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message or f"add {name}")
    return _git(repo, "rev-parse", "HEAD")


@dataclass
class World:
    """A bare remote plus two clones of its ``main`` branch."""

    bare: Path
    a: Path
    b: Path


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    isolated_git_env(monkeypatch, tmp_path)
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True, capture_output=True)
    _git(seed, "config", "user.name", "Test User")
    _git(seed, "config", "user.email", "test@example.com")
    _commit(seed, "README.md", "seed")
    bare = make_bare_remote(tmp_path)
    attach_and_push(seed, bare, ["main"])
    return World(bare=bare, a=clone_from(bare, tmp_path / "a"), b=clone_from(bare, tmp_path / "b"))


def _push_branch(clone: Path, branch: str, name: str) -> None:
    _git(clone, "checkout", "-q", "-B", branch)
    _commit(clone, name)
    _git(clone, "push", "-q", "origin", f"{branch}:{branch}")
    _git(clone, "checkout", "-q", "main")


def _only(verdicts: list[FreshnessVerdict]) -> FreshnessVerdict:
    assert len(verdicts) == 1
    return verdicts[0]


# --------------------------------------------------------------------------- check_branches


def test_no_remote_when_repository_has_no_remotes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolated_git_env(monkeypatch, tmp_path)
    repo = tmp_path / "solo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, capture_output=True)
    _git(repo, "config", "user.name", "T")
    _git(repo, "config", "user.email", "t@t.com")
    _commit(repo, "f")

    verdict = _only(check_branches(repo, ["main"]))

    assert verdict.state is FreshnessState.NO_REMOTE
    assert verdict.remote is None
    # A repository that never had a remote passes in silence ...
    assert _gate(lanes=(verdict,)) == []

    # ... but a clone whose origin was removed (tracking refs left behind) passes with one warning, never a refusal.
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    removed = _only(check_branches(repo, ["main"]))
    assert removed.state is FreshnessState.NO_REMOTE
    (note,) = _gate(lanes=(removed,))
    assert "remote was removed" in note

    # Remotes exist but none owns the branch (no branch.<b>.remote, not one remote, no origin): ambiguous, not "no remote".
    _git(repo, "remote", "add", "alpha", "/nonexistent-alpha")
    _git(repo, "remote", "add", "beta", "/nonexistent-beta")

    ambiguous = _only(check_branches(repo, ["main"]))

    assert ambiguous.state is FreshnessState.REMOTE_AMBIGUOUS
    assert ambiguous.remote is None
    assert ambiguous.detail == "alpha, beta"

    # Review prep keeps the lane and warns with the same code, rather than guessing a remote.
    action = plan_review_lane(repo, "main", _ENFORCE_SETTING)

    assert action.kind is ReviewLaneKind.WARN
    assert action.code == ORIGIN_REMOTE_AMBIGUOUS
    assert action.verdict is not None and action.verdict.state is FreshnessState.REMOTE_AMBIGUOUS


def test_remote_missing_when_the_remote_answers_without_the_branch(world: World) -> None:
    _git(world.a, "branch", "kitty/only-here")

    verdict = _only(check_branches(world.a, ["kitty/only-here"]))

    assert verdict.state is FreshnessState.REMOTE_MISSING
    assert verdict.remote == "origin"
    assert verdict.detail is None  # never seen on origin: nothing to say

    # A tracking ref proves it was on origin once; origin no longer lists it: warn, never refuse.
    _git(world.a, "update-ref", tracking_ref("origin", "kitty/only-here"), "main")
    vanished = _only(check_branches(world.a, ["kitty/only-here"]))
    assert vanished.state is FreshnessState.REMOTE_MISSING
    (note,) = _gate(lanes=(vanished,))
    assert "no longer lists kitty/only-here" in note and "deleted on origin" in note
    assert "no longer lists" in (plan_review_lane(world.a, "kitty/only-here").message or "")


def test_up_to_date_costs_one_round_trip_and_no_fetch(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    real_run_git = kernel_remote.run_git

    def recording(cwd: Path, *args: str, **kwargs: Any) -> Any:
        seen.append(args[0])
        return real_run_git(cwd, *args, **kwargs)

    monkeypatch.setattr(kernel_remote, "run_git", recording)

    verdict = _only(check_branches(world.a, ["main"]))

    assert (verdict.state, verdict.behind, verdict.ahead) == (FreshnessState.UP_TO_DATE, 0, 0)
    assert "ls-remote" in seen and "fetch" not in seen


def test_ahead_when_local_has_unpushed_commits(world: World) -> None:
    _commit(world.a, "local.txt")

    verdict = _only(check_branches(world.a, ["main"]))

    assert (verdict.state, verdict.behind, verdict.ahead) == (FreshnessState.AHEAD, 0, 1)


def test_behind_when_the_second_clone_pushed(world: World) -> None:
    _commit(world.b, "remote.txt")
    _git(world.b, "push", "-q", "origin", "main")
    # A tag named like the branch outranks refs/heads for a bare name; the verdict must still judge the branch.
    _git(world.a, "fetch", "-q", "origin")
    _git(world.a, "tag", "main", tracking_ref("origin", "main"))

    verdict = _only(check_branches(world.a, ["main"]))

    assert (verdict.state, verdict.behind, verdict.ahead) == (FreshnessState.BEHIND, 1, 0)
    assert _git(world.a, "rev-parse", tracking_ref("origin", "main")) == _git(world.b, "rev-parse", "HEAD")


def test_diverged_when_both_sides_have_commits(world: World) -> None:
    _commit(world.b, "remote.txt")
    _git(world.b, "push", "-q", "origin", "main")
    _commit(world.a, "local.txt")

    verdict = _only(check_branches(world.a, ["main"]))

    assert (verdict.state, verdict.behind, verdict.ahead) == (FreshnessState.DIVERGED, 1, 1)


def test_local_missing_when_only_the_remote_has_the_branch(world: World) -> None:
    _push_branch(world.b, "kitty/lane-x", "lane.txt")

    verdict = _only(check_branches(world.a, ["kitty/lane-x"]))

    assert verdict.state is FreshnessState.LOCAL_MISSING
    assert verdict.remote == "origin"


def test_unreachable_is_never_remote_missing_for_a_pushed_never_fetched_branch(world: World) -> None:
    """FR-006 key guard: a dead remote must not be read as 'the branch is absent'."""
    _push_branch(world.b, "kitty/lane-y", "lane.txt")
    _git(world.a, "branch", "kitty/lane-y", "main")
    unreachable_remote(world.a)

    verdict = _only(check_branches(world.a, ["kitty/lane-y"]))

    assert verdict.state is FreshnessState.UNREACHABLE
    assert verdict.detail


def test_a_non_origin_remote_is_named_in_the_verdict(world: World) -> None:
    _git(world.a, "remote", "rename", "origin", "upstream")
    _commit(world.b, "remote.txt")
    _git(world.b, "push", "-q", "origin", "main")

    verdict = _only(check_branches(world.a, ["main"]))

    assert verdict.remote == "upstream"
    assert verdict.state is FreshnessState.BEHIND


def test_check_branches_keeps_input_order_and_contacts_the_remote_once(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    _push_branch(world.b, "kitty/lane-z", "lane.txt")
    _git(world.a, "branch", "kitty/lane-z", "main")
    from specify_cli.git import origin_freshness

    calls = {"heads": 0, "fetch": 0}
    real_heads, real_fetch = kernel_remote.remote_heads, kernel_remote.fetch_branches

    def counting_heads(*args: Any, **kwargs: Any) -> dict[str, str]:
        calls["heads"] += 1
        return real_heads(*args, **kwargs)

    def counting_fetch(*args: Any, **kwargs: Any) -> None:
        calls["fetch"] += 1
        real_fetch(*args, **kwargs)

    monkeypatch.setattr(origin_freshness, "remote_heads", counting_heads)
    monkeypatch.setattr(origin_freshness, "fetch_branches", counting_fetch)

    verdicts = check_branches(world.a, ["kitty/lane-z", "main"])

    assert [v.branch for v in verdicts] == ["kitty/lane-z", "main"]
    assert calls == {"heads": 1, "fetch": 1}


def test_check_branches_empty_input_is_empty(world: World) -> None:
    assert check_branches(world.a, []) == []


# --------------------------------------------------------------------------- a lanes Mission


@dataclass
class MissionWorld:
    """A LANES mission under check (``repo``), its bare remote and a second clone."""

    repo: Path
    feature_dir: Path
    slug: str
    target_branch: str
    lane_branches: dict[str, str]
    second: Path


@pytest.fixture
def mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MissionWorld:
    """A LANES mission whose status lives on ``develop``, pushed to a bare remote with a second clone."""
    isolated_git_env(monkeypatch, tmp_path)
    built = build_lanes_mission(tmp_path / "m", wps=("WP01", "WP02"))
    bare = make_bare_remote(tmp_path)
    attach_and_push(built.repo, bare, [built.target_branch, *built.lane_branches.values()])
    _git(bare, "symbolic-ref", "HEAD", f"refs/heads/{built.target_branch}")
    return MissionWorld(
        repo=built.repo,
        feature_dir=built.feature_dir,
        slug=built.slug,
        target_branch=built.target_branch,
        lane_branches=built.lane_branches,
        second=clone_from(bare, tmp_path / "second"),
    )


# --------------------------------------------------------------------------- approved_lane_branches


def test_approved_lane_branches_selects_code_lanes_and_honours_resume(mission: MissionWorld) -> None:
    manifest = read_lanes_json(mission.feature_dir)
    assert manifest is not None

    selected = approved_lane_branches(mission.repo, mission.slug, manifest)
    assert selected == list(mission.lane_branches.values())

    resumed = approved_lane_branches(mission.repo, mission.slug, manifest, completed_wps=frozenset({"WP01"}))
    assert resumed == [mission.lane_branches["WP02"]]


def test_approved_lane_branches_skips_planning_and_fully_canceled_lanes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolated_git_env(monkeypatch, tmp_path)
    built = build_lanes_mission(tmp_path / "m", wps=("WP01", "WP02"), with_planning_lane_wp=True)
    seed_status_rows(built.feature_dir, [_cancel_event(built, "WP02", from_lane="approved")])
    manifest = read_lanes_json(built.feature_dir)
    assert manifest is not None

    assert approved_lane_branches(built.repo, built.slug, manifest) == [built.lane_branches["WP01"]]


def test_approved_lane_branches_over_selects_when_status_is_unreadable(mission: MissionWorld) -> None:
    use_empty_services()  # the read service no longer knows the Mission
    manifest = read_lanes_json(mission.feature_dir)
    assert manifest is not None

    assert approved_lane_branches(mission.repo, mission.slug, manifest) == list(mission.lane_branches.values())


# --------------------------------------------------------------------------- mode


def test_mode_flag_beats_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ORIGIN_CHECK_ENV, "warn")

    setting = resolve_origin_check_mode("enforce")

    assert (setting.mode, setting.source, setting.warning) == (OriginCheckMode.ENFORCE, "flag", None)


@pytest.mark.parametrize("value", ["warn", "off"])
def test_mode_environment_value(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(ORIGIN_CHECK_ENV, value)

    setting = resolve_origin_check_mode(None)

    assert (setting.mode, setting.source, setting.warning) == (OriginCheckMode(value), "environment", None)
    assert resolve_origin_check_mode(value).mode is OriginCheckMode(value)  # the flag takes the same values


def test_mode_default_is_enforce(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ORIGIN_CHECK_ENV, raising=False)

    setting = resolve_origin_check_mode(None)

    assert (setting.mode, setting.source, setting.warning) == (OriginCheckMode.ENFORCE, "default", None)


def test_mode_unknown_environment_value_enforces_with_a_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ORIGIN_CHECK_ENV, "bogus")

    setting = resolve_origin_check_mode(None)

    assert (setting.mode, setting.source) == (OriginCheckMode.ENFORCE, "environment-invalid")
    assert setting.warning is not None and "bogus" in setting.warning and ORIGIN_CHECK_ENV in setting.warning


def test_mode_unknown_flag_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="bogus"):
        resolve_origin_check_mode("bogus")


# --------------------------------------------------------------------------- enforce_merge_gate


def _verdict(state: FreshnessState, branch: str = "kitty/lane-a", *, behind: int = 0, ahead: int = 0, detail: str | None = None) -> FreshnessVerdict:
    return FreshnessVerdict(branch=branch, remote="origin", state=state, behind=behind, ahead=ahead, detail=detail)


def _gate(
    *,
    lanes: tuple[FreshnessVerdict, ...] = (),
    setting: OriginCheckSetting = _ENFORCE_SETTING,
) -> list[str]:
    warnings: list[str] = enforce_merge_gate(lanes, setting)
    return warnings


@pytest.mark.parametrize("state", [FreshnessState.UP_TO_DATE, FreshnessState.AHEAD, FreshnessState.REMOTE_MISSING])
def test_gate_passes_for_non_stale_states(state: FreshnessState) -> None:
    assert _gate(lanes=(_verdict(state),)) == []


def test_gate_with_nothing_to_check_passes() -> None:
    assert _gate() == []


@pytest.mark.parametrize("state", [FreshnessState.BEHIND, FreshnessState.DIVERGED, FreshnessState.LOCAL_MISSING])
def test_gate_refuses_stale_lanes(state: FreshnessState) -> None:
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(_verdict(state, behind=3),))

    assert caught.value.error_code == ORIGIN_LANE_STALE


def test_gate_names_one_code_once_for_several_unreachable_lanes() -> None:
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(_verdict(FreshnessState.UNREACHABLE, "kitty/lane-b", detail="timed out"), _verdict(FreshnessState.UNREACHABLE, detail="timed out")))

    assert caught.value.error_code == ORIGIN_UNREACHABLE
    assert caught.value.error_codes == [ORIGIN_UNREACHABLE]
    assert "timed out" in str(caught.value)


def test_gate_refuses_an_ambiguous_remote_and_only_warns_in_warn_mode() -> None:
    """Remotes exist but none owns the branch: freshness cannot be judged, so enforce refuses (2026-10-07 ruling)."""
    ambiguous = FreshnessVerdict("develop", None, FreshnessState.REMOTE_AMBIGUOUS, detail="alpha, beta")

    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(ambiguous,))

    assert caught.value.error_codes == [ORIGIN_REMOTE_AMBIGUOUS]
    text = str(caught.value)
    assert "git config branch.develop.remote <name>" in text
    assert "alpha, beta" in text
    assert text.splitlines()[-1] == _OPT_OUT_LINE
    (warning,) = _gate(lanes=(ambiguous,), setting=_FLAG_WARN_SETTING)
    assert warning.startswith(f"{ORIGIN_REMOTE_AMBIGUOUS}: develop")


def test_gate_lists_every_distinct_code_in_lane_order() -> None:
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(
            lanes=(
                _verdict(FreshnessState.UNREACHABLE, "kitty/lane-c", detail="timed out"),
                _verdict(FreshnessState.BEHIND, "kitty/lane-a", behind=2),
                _verdict(FreshnessState.BEHIND, "kitty/lane-b", behind=1),
            ),
        )

    assert caught.value.error_codes == [ORIGIN_UNREACHABLE, ORIGIN_LANE_STALE]
    assert caught.value.error_code == ORIGIN_UNREACHABLE
    assert len(caught.value.verdicts) == 3


def test_lane_refusal_text_gives_fetch_and_branch_force_remedy() -> None:
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(_verdict(FreshnessState.BEHIND, "kitty/lane-a", behind=1),))

    text = str(caught.value)
    assert text.splitlines()[0].startswith(f"{ORIGIN_LANE_STALE}: kitty/lane-a is behind (1 behind / 0 ahead of origin/kitty/lane-a)")
    assert "git fetch origin kitty/lane-a" in text
    assert "git branch -f kitty/lane-a origin/kitty/lane-a" in text


def test_unreachable_refusal_text_points_at_network_and_credentials() -> None:
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(_verdict(FreshnessState.UNREACHABLE, "develop", detail="remote origin unreachable: timed out"),))

    text = str(caught.value)
    assert text.startswith(f"{ORIGIN_UNREACHABLE}: develop is unreachable")
    assert "network" in text and "credentials" in text and "did not answer" not in text
    # Askpass CI is pointed at a credential helper first; the origin-check opt-out is only a fallback.
    assert "GIT_ASKPASS and SSH_ASKPASS for every remote contact" in text
    assert "credential.helper" in text and "http.extraHeader" in text
    assert text.index("credential.helper") < text.index(f"{ORIGIN_CHECK_ENV}=warn")
    assert "fallback" in text

    # A timeout is "slow", not "down": the text names the bound and says to retry before opting out.
    slow = FreshnessVerdict("develop", "origin", FreshnessState.UNREACHABLE, detail="remote origin unreachable: timed out", timeout_seconds=15.0)
    with pytest.raises(OriginFreshnessRefused) as timed_out:
        _gate(lanes=(slow,))
    assert "did not answer within 15 s" in str(timed_out.value) and "retry" in str(timed_out.value)
    assert f"{ORIGIN_CHECK_ENV}=off" in str(timed_out.value)


def test_warn_mode_returns_warnings_naming_verdict_and_source_instead_of_raising() -> None:
    warnings = _gate(
        lanes=(_verdict(FreshnessState.BEHIND, "kitty/lane-b", behind=1), _verdict(FreshnessState.UNREACHABLE, detail="timed out")),
        setting=_FLAG_WARN_SETTING,
    )

    assert len(warnings) == 2
    assert all("flag" in warning for warning in warnings)
    assert ORIGIN_LANE_STALE in warnings[0] and "kitty/lane-b" in warnings[0]
    assert ORIGIN_UNREACHABLE in warnings[1]


def test_warn_mode_names_the_environment_source() -> None:
    warnings = _gate(lanes=(_verdict(FreshnessState.BEHIND, behind=1),), setting=OriginCheckSetting(OriginCheckMode.WARN, "environment"))

    assert "environment" in warnings[0]


def test_enforce_mode_surfaces_the_setting_warning() -> None:
    setting = OriginCheckSetting(OriginCheckMode.ENFORCE, "default", warning="unknown value 'bogus'")

    assert _gate(setting=setting) == ["unknown value 'bogus'"]

    # When the gate then refuses, the refusal opens with that diagnostic and the headline stays the finding.
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(_verdict(FreshnessState.BEHIND, behind=1),), setting=setting)
    assert str(caught.value).splitlines()[0] == "unknown value 'bogus'"
    assert caught.value.headline.startswith(f"{ORIGIN_LANE_STALE}: kitty/lane-a is behind")


# --------------------------------------------------------------------------- plan_review_lane


def test_review_lane_keep_for_an_up_to_date_lane(world: World) -> None:
    _git(world.a, "branch", "lane-current", "main")
    _git(world.a, "push", "-q", "origin", "lane-current:lane-current")

    assert plan_review_lane(world.a, "lane-current").kind is ReviewLaneKind.KEEP


def test_review_lane_keep_when_remote_has_no_such_branch(world: World) -> None:
    _git(world.a, "branch", "lane-local-only", "main")

    assert plan_review_lane(world.a, "lane-local-only").kind is ReviewLaneKind.KEEP


@pytest.mark.parametrize("surface", ["merge_gate", "review"])
def test_a_ref_comparison_git_cannot_make_fails_closed_instead_of_escaping(world: World, monkeypatch: pytest.MonkeyPatch, surface: str) -> None:
    """A shallow boundary or corrupt ref makes ``rev-list`` fail: the verdict refuses (merge path) or warns (review), never a raw traceback."""
    _git(world.a, "branch", "lane-cmp", "main")
    _git(world.a, "push", "-q", "origin", "lane-cmp:lane-cmp")

    def _broken(cwd: Path, local: str, remote_ref: str, *, paths: tuple[str, ...] = ()) -> Any:
        raise GitCommandError(argv=("rev-list",), cwd=cwd, returncode=128, stderr="fatal: bad object", timed_out=False)

    monkeypatch.setattr("specify_cli.git.origin_freshness.divergence", _broken)

    if surface == "review":
        action = plan_review_lane(world.a, "lane-cmp", _ENFORCE_SETTING)
        assert (action.kind, action.code) == (ReviewLaneKind.WARN, ORIGIN_COMPARE_FAILED)
        assert action.message is not None and "bad object" in action.message
        return
    verdict = _only(check_branches(world.a, ["lane-cmp"]))
    assert verdict.state is FreshnessState.COMPARE_FAILED
    with pytest.raises(OriginFreshnessRefused) as caught:
        _gate(lanes=(verdict,))
    assert caught.value.error_codes == [ORIGIN_COMPARE_FAILED]
    assert "origin/lane-cmp" in str(caught.value) and "bad object" in str(caught.value)
    (warning,) = _gate(lanes=(verdict,), setting=_FLAG_WARN_SETTING)
    assert warning.startswith(f"{ORIGIN_COMPARE_FAILED}: lane-cmp")


def test_review_lane_fast_forward_carries_the_remote_sha(world: World) -> None:
    _git(world.a, "branch", "lane-ff", "main")
    _git(world.a, "push", "-q", "origin", "lane-ff:lane-ff")
    _push_branch(world.b, "lane-ff", "lane.txt")
    _git(world.b, "checkout", "-q", "lane-ff")
    remote_sha = _git(world.b, "rev-parse", "HEAD")
    _git(world.b, "checkout", "-q", "main")

    action = plan_review_lane(world.a, "lane-ff")

    assert action.kind is ReviewLaneKind.FAST_FORWARD
    assert action.remote_sha == remote_sha
    assert action.remote_ref == tracking_ref("origin", "lane-ff")


def test_review_lane_create_from_the_tracking_ref_when_only_remote_has_it(world: World) -> None:
    _push_branch(world.b, "lane-new", "lane.txt")

    action = plan_review_lane(world.a, "lane-new")

    assert action.kind is ReviewLaneKind.CREATE_FROM
    assert action.remote_ref == tracking_ref("origin", "lane-new")


def test_review_lane_refuses_a_diverged_lane(world: World) -> None:
    _git(world.a, "branch", "lane-d", "main")
    _git(world.a, "push", "-q", "origin", "lane-d:lane-d")
    _push_branch(world.b, "lane-d", "remote.txt")
    _git(world.a, "checkout", "-q", "lane-d")
    _commit(world.a, "local.txt")
    _git(world.a, "checkout", "-q", "main")

    action = plan_review_lane(world.a, "lane-d")

    assert action.kind is ReviewLaneKind.REFUSE
    assert action.code == ORIGIN_LANE_DIVERGED
    assert "lane-d" in (action.message or "")


def test_review_lane_diverged_refusal_names_both_recoveries(world: World) -> None:
    _git(world.a, "branch", "lane-r", "main")
    _git(world.a, "push", "-q", "origin", "lane-r:lane-r")
    _push_branch(world.b, "lane-r", "remote.txt")
    _git(world.a, "checkout", "-q", "lane-r")
    _commit(world.a, "local.txt")
    _git(world.a, "checkout", "-q", "main")

    message = plan_review_lane(world.a, "lane-r").message or ""

    assert "merge origin/lane-r" in message
    assert "merge or rebase it onto origin/lane-r first, then git push origin lane-r" in message
    assert "--force-with-lease" in message and "discard" in message
    assert "SPEC_KITTY_ORIGIN_CHECK=warn" in message


def test_review_lane_keeps_a_diverged_lane_in_warn_mode(world: World) -> None:
    _git(world.a, "branch", "lane-w", "main")
    _git(world.a, "push", "-q", "origin", "lane-w:lane-w")
    _push_branch(world.b, "lane-w", "remote.txt")
    _git(world.a, "checkout", "-q", "lane-w")
    _commit(world.a, "local.txt")
    _git(world.a, "checkout", "-q", "main")

    action = plan_review_lane(world.a, "lane-w", OriginCheckSetting(OriginCheckMode.WARN, "environment"))

    assert action.kind is ReviewLaneKind.WARN
    assert action.code == ORIGIN_LANE_DIVERGED
    assert "origin check is warn, source: environment" in (action.message or "")


def test_review_lane_warns_when_the_remote_is_unreachable(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    _git(world.a, "branch", "lane-u", "main")
    unreachable_remote(world.a)

    action = plan_review_lane(world.a, "lane-u")

    assert action.kind is ReviewLaneKind.WARN
    assert action.code == ORIGIN_UNREACHABLE
    assert action.verdict is not None and action.verdict.state is FreshnessState.UNREACHABLE

    # off: the same dead remote is not even asked; the lane is kept with the not-checked warning.
    monkeypatch.setattr(kernel_remote, "_contact", lambda *args, **kwargs: pytest.fail("off contacted the remote"))
    off = plan_review_lane(world.a, "lane-u", resolve_origin_check_mode("off"))
    assert off.kind is ReviewLaneKind.WARN and off.verdict.state is FreshnessState.NOT_CHECKED
    assert off.message is not None and "not checked" in off.message
