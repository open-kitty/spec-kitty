"""The structured status actor and its readers (#6400, FR-004, FR-006, FR-012..FR-014).

Writers emit ``{tool, role, profile, profile_source, model}`` (#6721).

* :func:`build_status_actor` — ``profile`` from the dispatch binding, else the compact
  ``--agent`` profile segment, else a default whose source is ``unknown``; only the bare tool
  reaches ``tool``. ``status.emit``'s builders are thin delegates to it.
* :func:`role_for_hop` — the role comes from the action, never from the profile.
* :func:`decode_actor` — accepts a string, the 4-key dict and the 5-key dict;
  refuses every other shape (no silent ``repr`` flattening).
* :func:`actor_full_identity` — a frontmatter-filled profile is planned, not proven:
  it never takes part in identity, so every legacy identity stays byte-identical.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from specify_cli.status.actor import (
    ActorRole,
    actor_from_option,
    build_status_actor,
    build_system_actor,
    compose_status_actor,
    recorded_identity,
    role_for_hop,
    role_for_wp,
    with_planned_profile,
)
from specify_cli.status.emit import build_resolved_actor, build_self_asserting_actor
from specify_cli.status.models import (
    EventStream,
    InnerStateChanged,
    Lane,
    ProfileSource,
    StatusEvent,
    WPInnerStateDelta,
    actor_full_identity,
    actor_identities_independent,
    decode_actor,
    is_migration_actor,
)
from specify_cli.status.resolved_binding import ResolvedBinding
from tests._support.status_seed import seed_status_event, start_ledger
from tests._support.mission_definition import foundation_lifecycle, record_mission_type

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_ACTOR_KEYS = {"tool", "role", "profile", "profile_source", "model"}

_BINDING = ResolvedBinding(agent_profile="op-profile", model="op-model", profile_source=ProfileSource.INVOCATION)
_EMPTY_BINDING = ResolvedBinding()


def test_profile_source_values_are_the_contract_set() -> None:
    assert {member.value for member in ProfileSource} == {"invocation", "flag", "agent_string", "wp_frontmatter", "unknown"}


# ---------------------------------------------------------------------------
# role_for_hop — the role from the action (FR-006)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("from_lane", "to_lane", "expected"),
    [
        ("in_review", "planned", "reviewer"),
        ("in_review", "in_progress", "reviewer"),
        ("in_review", "blocked", "reviewer"),
        ("in_review", "canceled", "reviewer"),
        ("for_review", "in_review", "reviewer"),
        ("in_review", "approved", "reviewer"),
        ("approved", "done", "reviewer"),
        ("in_progress", "for_review", "implementer"),
        ("planned", "claimed", "implementer"),
        ("claimed", "in_progress", "implementer"),
        ("in_progress", "blocked", "implementer"),
        ("blocked", "planned", "implementer"),
        (None, "planned", "implementer"),
        (Lane.IN_REVIEW, Lane.PLANNED, "reviewer"),
        (Lane.PLANNED, Lane.CLAIMED, "implementer"),
        (" In_Review ", "planned", "reviewer"),
    ],
)
def test_role_for_hop(from_lane: str | Lane | None, to_lane: str | Lane, expected: str) -> None:
    assert role_for_hop(foundation_lifecycle().work, from_lane, to_lane) == expected


@pytest.mark.parametrize(("from_lane", "to_lane"), [("for_review", "planned"), ("for_review", "in_progress"), ("approved", "planned")])
def test_a_hop_recording_a_review_verdict_is_a_reviewer_act(from_lane: str, to_lane: str) -> None:
    """#8099: the role agrees with the event's own ``review_result``; without a verdict the hop stays ``implementer`` (#6955)."""
    assert role_for_hop(foundation_lifecycle().work, from_lane, to_lane, records_review_verdict=True) == "reviewer"
    assert role_for_hop(foundation_lifecycle().work, from_lane, to_lane) == "implementer"


def test_actor_role_values() -> None:
    # #6722 adds the third value: `system` for the writes the program makes itself.
    assert {member.value for member in ActorRole} == {"implementer", "reviewer", "system"}


# ---------------------------------------------------------------------------
# build_status_actor — the value writers emit (FR-004, C-006)
# ---------------------------------------------------------------------------


def test_build_status_actor_parses_compact_agent() -> None:
    actor = build_status_actor(
        role="implementer",
        agent="claude:opus:python-pedro:implementer",
        fallback_tool="user",
        binding=None,
    )
    assert actor == {"tool": "claude", "role": "implementer", "profile": "python-pedro", "profile_source": "agent_string", "model": "opus"}


def test_build_status_actor_binding_wins_over_agent_segments() -> None:
    actor = build_status_actor(role="reviewer", agent="claude:sonnet:seg", fallback_tool=None, binding=_BINDING)
    assert actor == {"tool": "claude", "role": "reviewer", "profile": "op-profile", "profile_source": "invocation", "model": "op-model"}


def test_build_status_actor_profileless_binding_falls_through_to_agent_segment() -> None:
    actor = build_status_actor(role="implementer", agent="claude::seg", fallback_tool=None, binding=_EMPTY_BINDING)
    assert actor == {"tool": "claude", "role": "implementer", "profile": "seg", "profile_source": "agent_string", "model": None}


def test_build_status_actor_falls_back_to_default_tool() -> None:
    """With no ``--agent`` a person acts: the stand-in ``user`` records profile ``human`` (DM 01MAVAQ05FVZTF92BXMWVY8KN1)."""
    actor = build_status_actor(role="implementer", agent=None, fallback_tool="user", binding=None)
    assert actor == {"tool": "user", "role": "implementer", "profile": "human", "profile_source": "unknown", "model": None}


@pytest.mark.parametrize(("tool", "profile"), [("user", "human"), ("operator", "operator")])
def test_a_person_stand_in_records_its_person_profile(tool: str, profile: str) -> None:
    """A person acting with no agent profile records ``human``, or ``operator`` on operator authority (DM 01MAVAQ05FVZTF92BXMWVY8KN1)."""
    assert compose_status_actor(role="reviewer", tool=tool, binding=None)["profile"] == profile


def test_an_asserted_profile_wins_over_the_person_profile() -> None:
    """The person profile fills only a gap: a profile the binding or ``--agent`` asserts is kept."""
    assert compose_status_actor(role="reviewer", tool="user", binding=None, agent_profile="reviewer-renata")["profile"] == "reviewer-renata"


@pytest.mark.parametrize("tool", ["claude", "operator-x", "finalize-tasks", None])
def test_an_agent_with_no_profile_records_the_unknown_placeholder(tool: str | None) -> None:
    """An agent or person actor nobody described records ``unknown`` (Operator ruling, 28 Dec 2026); the model stays unset."""
    actor = compose_status_actor(role="implementer", tool=tool, binding=None)
    assert actor["profile"] == "unknown"
    assert actor["model"] is None


@pytest.mark.parametrize("tool", ["operator", "user", "finalize-tasks"])
def test_a_system_write_records_the_system_placeholder_whatever_its_tool(tool: str) -> None:
    """A system write records ``system``, never a person profile, even when its tool is a person's stand-in."""
    assert build_system_actor(tool)["profile"] == "system"


def test_build_status_actor_empty_tool_segment_raises() -> None:
    with pytest.raises(ValueError, match="Empty agent tool"):
        build_status_actor(role="implementer", agent=":opus", fallback_tool="user", binding=None)


@pytest.mark.parametrize(
    ("binding", "agent"),
    [
        (None, None),
        (None, "claude"),
        (_BINDING, "claude::seg"),
        (_EMPTY_BINDING, "claude"),
        (None, "claude:opus:seg:reviewer"),
    ],
)
def test_build_status_actor_is_what_the_decoder_accepts(binding: ResolvedBinding | None, agent: str | None) -> None:
    """Every written actor is a shape the decoder accepts."""
    actor = build_status_actor(role="implementer", agent=agent, fallback_tool="user", binding=binding)
    assert set(actor) == _ACTOR_KEYS
    assert decode_actor(actor) == actor


def test_delegating_builders_emit_the_same_value() -> None:
    """``status.emit`` builders are thin delegates: one actor-building authority, same keys and values."""
    resolved = build_resolved_actor(role="implementer", tool="claude", binding=None, self_profile="seg", self_model="opus")
    assert resolved == {"tool": "claude", "role": "implementer", "profile": "seg", "profile_source": "agent_string", "model": "opus"}

    from_binding = build_resolved_actor(role="reviewer", tool="claude", binding=_BINDING, self_profile="seg", self_model="opus")
    assert from_binding == {"tool": "claude", "role": "reviewer", "profile": "op-profile", "profile_source": "invocation", "model": "op-model"}

    self_asserting = build_self_asserting_actor(role="reviewer", agent="claude:opus:seg", fallback_tool="user", binding=None)
    assert self_asserting == build_status_actor(role="reviewer", agent="claude:opus:seg", fallback_tool="user", binding=None)
    assert self_asserting == {"tool": "claude", "role": "reviewer", "profile": "seg", "profile_source": "agent_string", "model": "opus"}


def _feature_dir_at(tmp_path: Path, lane: Lane | None) -> Path:
    """A Mission dir whose WP01 sits in ``lane`` (``None``: a ledger without work packages)."""
    feature_dir = tmp_path / "kitty-specs" / "m"
    feature_dir.mkdir(parents=True)
    record_mission_type(feature_dir)
    start_ledger(feature_dir)
    if lane is not None:
        seed_status_event(
            feature_dir,
            StatusEvent(
                event_id="01ROLE00000000000000000001",
                mission_slug="m",
                wp_id="WP01",
                from_lane=Lane.PLANNED,
                to_lane=lane,
                at="2026-01-01T00:00:00+00:00",
                actor="test",
                force=True,
                execution_mode="worktree",
            ),
        )
    return feature_dir


@pytest.mark.parametrize(
    ("lane", "to_lane", "expected"),
    [
        pytest.param(None, None, "implementer", id="note-not-placed"),
        pytest.param(Lane.IN_PROGRESS, None, "implementer", id="note-in-progress"),
        pytest.param(Lane.FOR_REVIEW, None, "implementer", id="note-for-review"),
        pytest.param(Lane.IN_REVIEW, None, "reviewer", id="note-in-review"),
        pytest.param(None, Lane.CLAIMED, "implementer", id="hop-not-placed"),
        pytest.param(Lane.FOR_REVIEW, Lane.IN_REVIEW, "reviewer", id="hop-review-claim"),
        pytest.param(Lane.IN_REVIEW, Lane.IN_PROGRESS, "reviewer", id="hop-leaving-review"),
        pytest.param(Lane.CLAIMED, Lane.IN_PROGRESS, "implementer", id="hop-start"),
    ],
)
def test_role_for_wp_reads_the_current_lane(tmp_path: Path, lane: Lane | None, to_lane: Lane | None, expected: str) -> None:
    assert role_for_wp(_feature_dir_at(tmp_path, lane), "WP01", to_lane) == expected


# ---------------------------------------------------------------------------
# actor_from_option — the lenient builder (free text and recorded identities)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param("claude", ("claude", None, "unknown", "unknown"), id="bare-tool"),
        pytest.param("claude:opus:python-pedro:reviewer", ("claude", "opus", "python-pedro", "agent_string"), id="compact-role-segment-ignored"),
        pytest.param("a:b:c:d:e", ("a:b:c:d:e", None, "unknown", "unknown"), id="more-than-four-segments-kept-whole"),
        pytest.param(":x", (":x", None, "unknown", "unknown"), id="unparseable-kept-whole"),
    ],
)
def test_actor_from_option_parses_or_keeps_the_value_whole(value: str, expected: tuple[str, str | None, str, str]) -> None:
    tool, model, profile, profile_source = expected
    assert actor_from_option(value, ActorRole.IMPLEMENTER) == {
        "role": "implementer",
        "profile": profile,
        "profile_source": profile_source,
        "tool": tool,
        "model": model,
    }


def test_actor_from_option_refuses_a_caller_supplied_seed() -> None:
    """#6754: a ``migration:`` value is no longer kept whole for a caller; it is refused."""
    with pytest.raises(ValueError, match="must not start with"):
        actor_from_option("migration:backfill", ActorRole.IMPLEMENTER)


def test_actor_from_option_replays_a_recorded_seed_whole() -> None:
    """A value read back out of the log (``recorded=True``) keeps its seed status."""
    actor = actor_from_option("migration:backfill", ActorRole.IMPLEMENTER, recorded=True)

    assert actor == {"role": "implementer", "profile": "unknown", "profile_source": "unknown", "tool": "migration:backfill", "model": None}
    assert is_migration_actor(actor) is True


@pytest.mark.parametrize("value", ["claude:opus:ivan", ":x"])
def test_actor_from_option_binding_wins_for_profile_and_model(value: str) -> None:
    actor = actor_from_option(value, ActorRole.REVIEWER, binding=_BINDING)
    assert (actor["profile"], actor["model"], actor["role"]) == ("op-profile", "op-model", "reviewer")


def test_a_replayed_profile_keeps_the_source_its_row_recorded(tmp_path: Path) -> None:
    """The caller of a replay named no profile, so ``agent_string`` would be false (#6721)."""
    flagged = compose_status_actor(role="reviewer", tool="codex", binding=ResolvedBinding(agent_profile="renata", profile_source=ProfileSource.FLAG))
    older = {key: value for key, value in flagged.items() if key != "profile_source"}

    def source(actor: dict[str, str | None], wp_id: str = "WP01") -> ProfileSource:
        return recorded_identity(EventStream([_event(actor)]), wp_id, "codex::renata", "reviewer")[1]

    assert source(flagged) == "flag"
    assert source(older) == "unknown"
    assert source(flagged, "WP02") == "unknown"
    assert actor_from_option("codex::renata", "reviewer", recorded=True, recorded_source=source(flagged)) == flagged
    assert actor_from_option("codex::renata", "reviewer", recorded=True)["profile_source"] == "unknown"


@pytest.mark.parametrize("served", ["claude", "claude::ivan"], ids=["profile-named-by-a-flag", "compact-claim"])
def test_a_replayed_agent_is_who_its_newest_row_says(tmp_path: Path, served: str) -> None:
    """The served agent string is who claimed the work; the newest row says who has it now (#6721, #8764)."""

    def by(profile: str | None, role: str = "implementer") -> dict[str, str | None]:
        return compose_status_actor(
            role=role, tool="claude", binding=ResolvedBinding(agent_profile=profile, profile_source=ProfileSource.FLAG if profile else None)
        )

    def replay(*moves: dict[str, str | None], note: dict[str, str | None] | None = None) -> tuple[str, str]:
        """The rows in order; *note* is the newest and, as a resume does, moves nothing."""
        ids = iter(f"01ROLE0000000000000000000{n}" for n in range(1, 9))
        transitions = [replace(_event(actor), event_id=next(ids)) for actor in moves]
        notes = [InnerStateChanged(next(ids), "WP01", "2026-01-01T00:00:00+00:00", note, WPInnerStateDelta(note="resumed"))] if note else []
        return recorded_identity(EventStream(transitions, notes), "WP01", served, "implementer")

    unnamed = ("claude", "unknown")
    plan = with_planned_profile(by(None), _planning(tmp_path, "agent_profile: python-pedro\n"), "WP01")
    assert isinstance(plan, dict)

    assert replay(by("ivan")) == ("claude::ivan", "flag")
    assert replay(by("ivan"), by("jenny")) == ("claude::jenny", "flag")
    assert replay(by("ivan"), note=by("jenny")) == ("claude::jenny", "flag")
    # Whoever took the work up since is not the earlier agent, and a plan is not a name.
    assert replay(by("ivan"), by(None)) == replay(by("ivan"), plan) == replay(by("ivan"), note=by(None)) == unnamed
    assert replay(by("ivan"), by("renata", "reviewer")) == unnamed


def _event(actor: dict[str, str | None]) -> StatusEvent:
    return StatusEvent(
        event_id="01ROLE00000000000000000001",
        mission_slug="m",
        wp_id="WP01",
        from_lane=Lane.PLANNED,
        to_lane=Lane.CLAIMED,
        at="2026-01-01T00:00:00+00:00",
        actor=actor,
        force=False,
        execution_mode="worktree",
    )


# ---------------------------------------------------------------------------
# with_planned_profile — the work package's planned profile (#6721)
# ---------------------------------------------------------------------------


def _planning(tmp_path: Path, frontmatter: str) -> Path:
    (tmp_path / "tasks").mkdir()
    (tmp_path / "tasks" / "WP01-demo.md").write_text(f"---\nwork_package_id: WP01\n{frontmatter}---\n\n# WP01\n", encoding="utf-8")
    return tmp_path


def test_an_actor_nobody_described_records_the_planned_profile(tmp_path: Path) -> None:
    actor = build_status_actor(role="implementer", agent="claude", fallback_tool=None, binding=None)

    planned = with_planned_profile(actor, _planning(tmp_path, "agent_profile: python-pedro\n"), "WP01")

    assert planned == {**actor, "profile": "python-pedro", "profile_source": "wp_frontmatter"}
    assert actor_full_identity(planned) == actor_full_identity(actor), "a planned profile never adds identity"
    assert with_planned_profile(actor, tmp_path, "WP02") == actor, "another work package's plan is not this one's"


@pytest.mark.parametrize(
    "actor",
    [
        pytest.param(compose_status_actor(role="implementer", tool="user", binding=None), id="a-person"),
        pytest.param(build_system_actor("merge"), id="a-system-write"),
        pytest.param(compose_status_actor(role="implementer", tool="claude", binding=None, agent_profile="ivan"), id="a-named-profile"),
        pytest.param(compose_status_actor(role="implementer", tool="claude", binding=None, agent_profile="unknown"), id="unknown-named-by-the-caller"),
        pytest.param("claude", id="a-plain-string"),
    ],
)
def test_the_plan_replaces_nothing_else(tmp_path: Path, actor: dict[str, str | None] | str) -> None:
    assert with_planned_profile(actor, _planning(tmp_path, "agent_profile: python-pedro\n"), "WP01") == actor


@pytest.mark.parametrize("frontmatter", ["", "agent_profile: ''\n", "agent_profile: [\n", "no_such_field: 1\n"])
def test_a_work_package_file_that_plans_no_readable_profile_changes_nothing(tmp_path: Path, frontmatter: str) -> None:
    actor = compose_status_actor(role="implementer", tool="claude", binding=None)
    mission = _planning(tmp_path, frontmatter)

    assert with_planned_profile(actor, mission, "WP01") == actor
    assert with_planned_profile(actor, mission, "WP02") == actor


# ---------------------------------------------------------------------------
# decode_actor — accepts exactly three shapes (FR-012)
# ---------------------------------------------------------------------------


def test_decode_actor_round_trips_the_five_key_dict() -> None:
    value = {"tool": "claude", "role": "implementer", "profile": "python-pedro", "profile_source": "wp_frontmatter", "model": None}
    decoded = decode_actor(value)
    assert decoded == value
    assert decoded is not value


def test_decode_actor_accepts_legacy_four_key_dict_and_strings() -> None:
    legacy = {"tool": "claude", "role": "reviewer", "profile": None, "model": "opus"}
    assert decode_actor(legacy) == legacy
    assert decode_actor("claude") == "claude"
    assert decode_actor("claude:opus:ivan:reviewer") == "claude:opus:ivan:reviewer"


@pytest.mark.parametrize(
    "value",
    [
        pytest.param({"tool": "claude", "role": "implementer", "profile": None}, id="three-keys"),
        pytest.param(
            {"tool": "claude", "role": "implementer", "profile": "p", "profile_source": "flag", "model": None, "extra": None},
            id="six-keys",
        ),
        pytest.param({"tool": "claude", "role": "implementer", "profile": "p", "profile_source": "guess", "model": None}, id="unknown-source"),
        pytest.param({"tool": "claude", "role": "implementer", "profile": None, "profile_source": "flag", "model": None}, id="source-without-profile"),
        pytest.param({"tool": "claude", "role": "implementer", "profile": "p", "profile_source": None, "model": None}, id="profile-without-source"),
        pytest.param({"tool": "claude", "role": "implementer", "profile": "p", "profile_source": "flag", "model": 3}, id="non-string-value"),
        pytest.param({"tool": "claude", "role": 1, "profile": None, "model": None}, id="legacy-non-string-value"),
    ],
)
def test_decode_actor_refuses_malformed_dicts(value: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="structured actor"):
        decode_actor(value)


# ---------------------------------------------------------------------------
# actor_full_identity — frontmatter never asserts identity (FR-013, C-004)
# ---------------------------------------------------------------------------


def _five(profile: str | None, source: str | None) -> dict[str, str | None]:
    return {"tool": "claude", "role": "reviewer", "profile": profile, "profile_source": source, "model": None}


def test_actor_full_identity_drops_a_frontmatter_profile() -> None:
    assert actor_full_identity(_five("python-pedro", "wp_frontmatter")) == "claude::"


@pytest.mark.parametrize("source", ["invocation", "flag", "agent_string"])
def test_actor_full_identity_keeps_an_asserted_profile(source: str) -> None:
    assert actor_full_identity(_five("python-pedro", source)) == "claude::python-pedro"


def test_actor_full_identity_frontmatter_fill_equals_bare_tool() -> None:
    """A same-tool pair: a frontmatter fill compares equal to the bare tool, an asserted profile does not."""
    filled = actor_full_identity(_five("reviewer-renata", "wp_frontmatter"))
    asserted = actor_full_identity(_five("python-pedro", "agent_string"))
    assert filled == actor_full_identity("claude")
    assert asserted != actor_full_identity("claude")


@pytest.mark.parametrize(
    ("actor", "expected"),
    [
        pytest.param({"tool": "claude", "model": "opus", "profile": "ivan", "role": "implementer"}, "claude:opus:ivan", id="dict-drops-role"),
        pytest.param("claude:opus:ivan:reviewer", "claude:opus:ivan", id="compact-drops-role"),
        pytest.param("claude", "claude::", id="bare-tool"),
        pytest.param({"tool": "claude", "role": "reviewer"}, "claude::", id="dict-tool-only"),
        pytest.param(None, None, id="missing"),
    ],
)
def test_actor_full_identity_legacy_shapes_unchanged(actor: object, expected: str | None) -> None:
    """Ratchet copied from the #5340 identity table: legacy identities stay byte-identical."""
    assert actor_full_identity(actor) == expected


@pytest.mark.parametrize("placeholder", ["unknown", "system"])
def test_a_placeholder_profile_never_proves_two_identities_independent(placeholder: str) -> None:
    """The interim evidence checks compare full identities: a placeholder is left out, so it separates nothing."""
    placeholder_actor = {"tool": "claude", "role": "reviewer", "profile": placeholder, "model": None}
    profiled = {"tool": "claude", "role": "implementer", "profile": "python-pedro", "model": None}

    assert actor_full_identity(placeholder_actor) == "claude::"
    assert actor_full_identity(f"claude::{placeholder}") == "claude::"
    assert actor_identities_independent(actor_full_identity(placeholder_actor), actor_full_identity(profiled)) is False
    assert actor_identities_independent(actor_full_identity({**placeholder_actor, "profile": "reviewer-renata"}), actor_full_identity(profiled)) is True
