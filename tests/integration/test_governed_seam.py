"""The governed seam through the CLI, against a contract double (FR-012, FR-017, FR-020, NFR-002).

The double stands at the provider seam (``tests/core/provider_double.py``); every
command runs through the production CLI in-process, so the one-consultation
rule, refusal and rendering are Core's own code.

Verified here:

* ``next`` asks the provider one step-scoped question before the run advances,
  and the prompt carries that same answer. The refusal of that question, and
  the run left as it was, are #8334's tests
  (``tests/runtime/test_governance_gate_composition.py``,
  ``tests/integration/test_governance_provider_journey.py``).
* ``agent action implement`` and ``review`` ask once, and the prompt carries
  that answer; when the live activation no longer puts the Mission's type in
  force, both go on with the gap stated on stderr and in the prompt (#8455).
* An unavailable provider with ``on_unavailable`` absent refuses exactly as with
  ``refuse``; ``status`` and ``doctor`` run on the same fixture (T032).
* ``agent profile show`` passes the provider's profile through, says no provider
  is established, or names the unavailability; a stale local profile is never
  shown (T045).
* Ungoverned, only the analyze step's prompt says that Core checked no
  governance alignment (T046).
"""

from __future__ import annotations

import contextlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from specify_cli import app as cli_app
from tests._support.status_seed import status_rows
from tests.core.provider_double import ProviderDouble, answers, establish, refuses, unavailable

pytestmark = [pytest.mark.usefixtures("real_events"), pytest.mark.integration, pytest.mark.git_repo]

runner = CliRunner()
_SENTINEL = "SENTINEL_LOCAL_PROFILE_5f3a"
_ANALYZE_LINE = "No provider established: no governance alignment checked."


def _cli(repo: Path, *args: str) -> Any:
    with contextlib.chdir(repo):
        return runner.invoke(cli_app, list(args), terminal_width=400)


def _json(output: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.JSONDecoder().raw_decode(output[output.index("{") :])[0]
    return loaded


def _commit(repo: Path, message: str) -> None:
    from tests.runtime._next_mission_scaffold import commit_all

    commit_all(repo, message)


# ---------------------------------------------------------------------------
# next: one step-scoped consultation, before the advance (T043)
# ---------------------------------------------------------------------------

_SLUG = "042-governed-seam"


@pytest.fixture()
def at_specify(tmp_path: Path) -> Path:
    """A software-dev Mission whose run has issued ``specify``."""
    from tests.runtime._next_mission_scaffold import advance_to_step, scaffold_software_dev

    repo = tmp_path / "repo"
    repo.mkdir()
    scaffold_software_dev(repo, _SLUG, with_spec=True)
    advance_to_step(repo, _SLUG, "software-dev", "specify")
    return repo


def _issued_step(repo: Path) -> str | None:
    from runtime.next._internal_runtime.engine import _read_snapshot
    from runtime.next.runtime_bridge import get_or_start_run

    run_ref = get_or_start_run(_SLUG, repo, "software-dev")
    return _read_snapshot(Path(run_ref.run_dir)).issued_step_id


def test_an_answered_step_question_is_asked_once_and_reaches_the_prompt(at_specify: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = at_specify
    establish(repo)
    _commit(repo, "govern")
    double = ProviderDouble(answers("- directive D-STEP [required]")).install(monkeypatch)

    result = _cli(repo, "next", "--agent", "codex", "--mission", _SLUG, "--result", "success", "--json")

    payload = _json(result.output)
    assert (payload["kind"], payload["action"]) == ("step", "plan"), payload
    assert _issued_step(repo) == "plan"
    assert "D-STEP" in Path(payload["prompt_file"]).read_text(encoding="utf-8")
    assert "governance_gap" not in payload
    assert double.questions == [("software-dev", "plan")]


def test_a_mission_in_flight_advances_with_a_stated_gap_when_its_type_is_no_longer_in_force(
    at_specify: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """#8455, the Architect's ruling of 23 Dec 2026: the live activation dropped the Mission's type.
    The Mission advances under its recorded definition, the operator is warned and the prompt says
    no live governance is delivered. (Create still refuses: tests/core/test_governance_provider.py.)"""
    repo = at_specify
    establish(repo)
    _commit(repo, "govern")
    double = ProviderDouble(refuses("CHARTER_MISSION_TYPE_NOT_IN_FORCE", "mission type 'software-dev' is not in force")).install(monkeypatch)

    result = _cli(repo, "next", "--agent", "codex", "--mission", _SLUG, "--result", "success", "--json")

    payload = _json(result.output)
    assert (payload["kind"], payload["action"]) == ("step", "plan"), payload
    assert _issued_step(repo) == "plan"
    prompt = Path(payload["prompt_file"]).read_text(encoding="utf-8")
    assert "NOT IN FORCE" in prompt and "recorded at its creation" in prompt
    assert "CHARTER_MISSION_TYPE_NOT_IN_FORCE" in result.output + capsys.readouterr().err
    # The stderr warning, machine-readable in the JSON result, for an orchestrator reading stdout.
    assert payload["governance_gap"] == {"code": "CHARTER_MISSION_TYPE_NOT_IN_FORCE", "activation": "proj", "detail": "mission type 'software-dev' is not in force"}
    assert double.questions == [("software-dev", "plan")]


# ---------------------------------------------------------------------------
# analyze: the no-provider line, and only there (T046)
# ---------------------------------------------------------------------------


def _issued_prompt(repo: Path, slug: str) -> str:
    payload = _json(_cli(repo, "next", "--agent", "codex", "--mission", slug, "--result", "success", "--json").output)
    assert payload["kind"] == "step", payload
    return Path(payload["prompt_file"]).read_text(encoding="utf-8")


def _analyze_project(tmp_path: Path) -> tuple[Path, str]:
    from tests._support.mission_definition import pinned_with_analysis_report
    from tests.next.test_next_command_integration import _add_wp_files, _scaffold_project
    from tests.runtime._next_mission_scaffold import advance_to_step

    slug = "043-analyze"
    repo = _scaffold_project(tmp_path, slug, definition=pinned_with_analysis_report(tmp_path / "software-dev-definition"))
    feature_dir = repo / "kitty-specs" / slug
    (feature_dir / "spec.md").write_text("# Spec\n\nFR-001.\n", encoding="utf-8")
    (feature_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (feature_dir / "tasks.md").write_text("## WP01 Test\n\n- [x] T001 Placeholder task\n", encoding="utf-8")
    _add_wp_files(feature_dir, {"WP01": "planned"})
    advance_to_step(repo, slug, "software-dev", "analyze")
    return repo, slug


def test_ungoverned_only_the_analyze_step_says_no_alignment_was_checked(tmp_path: Path, at_specify: Path) -> None:
    repo, slug = _analyze_project(tmp_path)
    analyze = _issued_prompt(repo, slug)
    assert _ANALYZE_LINE in analyze

    plan = _issued_prompt(at_specify, _SLUG)
    assert _ANALYZE_LINE not in plan and "no governance alignment" not in plan


def test_governed_the_analyze_step_carries_the_providers_answer_instead(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, slug = _analyze_project(tmp_path)
    establish(repo)
    _commit(repo, "govern")
    double = ProviderDouble(answers("- directive D-ANALYZE [required]")).install(monkeypatch)

    prompt = _issued_prompt(repo, slug)

    assert "D-ANALYZE" in prompt and _ANALYZE_LINE not in prompt
    assert double.questions == [("software-dev", "analyze")]


# ---------------------------------------------------------------------------
# implement and review: one consultation each; inspection stays usable (T032, T043)
# ---------------------------------------------------------------------------


@pytest.fixture()
def ready(tmp_path: Path) -> Iterator[tuple[Path, str]]:
    """An ungoverned ``checks`` Mission with one finalized work package (the journey test's fixture)."""
    from tests.integration.test_governance_provider_journey import _Project, _ready_for_implement

    project = _Project(tmp_path)
    yield project.repo, _ready_for_implement(project)


def _prompt_of(output: str) -> str:
    path = next(line.split("cat ", 1)[1].strip() for line in output.splitlines() if line.strip().startswith("cat "))
    return Path(path).read_text(encoding="utf-8")


def _move_to_for_review(repo: Path, slug: str) -> None:
    from specify_cli.status import materialize_snapshot
    from specify_cli.status.emit import emit_status_transition

    feature_dir = repo / "kitty-specs" / slug
    onward = ("planned", "claimed", "in_progress", "for_review")
    current = str(materialize_snapshot(feature_dir).work_packages.get("WP01", {}).get("lane", "planned"))
    for lane in onward[onward.index(current) + 1 :]:
        emit_status_transition(feature_dir=feature_dir, mission_slug=slug, wp_id="WP01", to_lane=lane, actor="fixture", force=True, reason="fixture")


@pytest.mark.parametrize(
    ("responder", "in_prompt", "gap"),
    [
        (answers("- directive D-WORK [required]"), "D-WORK", False),
        # #8455, the Architect's ruling of 23 Dec 2026: the live activation dropped the Mission's type.
        # The hand-off goes on under the recorded definition; the operator is warned, the prompt states the gap.
        (refuses("CHARTER_MISSION_TYPE_NOT_IN_FORCE", "mission type 'checks' is not in force"), "NOT IN FORCE", True),
    ],
    ids=["answered", "not-in-force"],
)
def test_implement_and_review_each_ask_once_and_render_that_answer(
    ready: tuple[Path, str], monkeypatch: pytest.MonkeyPatch, responder: Any, in_prompt: str, gap: bool
) -> None:
    repo, slug = ready
    establish(repo)
    _commit(repo, "govern")
    double = ProviderDouble(responder).install(monkeypatch)

    implement = _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude")
    assert implement.exit_code == 0, implement.output
    assert in_prompt in _prompt_of(implement.output)
    assert ("Warning: CHARTER_MISSION_TYPE_NOT_IN_FORCE" in implement.stderr) is gap, implement.stderr
    assert double.questions == [("checks", "implement")]

    _move_to_for_review(repo, slug)
    review = _cli(repo, "agent", "action", "review", "WP01", "--mission", slug, "--agent", "reviewer")
    assert review.exit_code == 0, review.output
    assert in_prompt in _prompt_of(review.output)
    assert ("Warning: CHARTER_MISSION_TYPE_NOT_IN_FORCE" in review.stderr) is gap, review.stderr
    assert double.questions == [("checks", "implement"), ("checks", "review")]


@pytest.mark.parametrize("governed", [True, False], ids=["governed", "ungoverned"])
def test_the_rework_prompt_carries_the_section_the_first_prompt_does(ready: tuple[Path, str], monkeypatch: pytest.MonkeyPatch, governed: bool) -> None:
    """#8769: after a rejection ``implement`` writes the Fix Mode prompt, with the same single consultation."""
    repo, slug = ready
    if governed:
        establish(repo)
        _commit(repo, "govern")
    double = ProviderDouble(answers("- directive D-WORK [required]")).install(monkeypatch)
    _move_to_for_review(repo, slug)
    assert _cli(repo, "agent", "action", "review", "WP01", "--mission", slug, "--agent", "reviewer").exit_code == 0
    feedback = repo.parent / "feedback.md"
    feedback.write_text("Handle the empty case.\n", encoding="utf-8")
    sent_back = _cli(repo, *("agent", "tasks", "move-task", "WP01", "--to", "planned", "--mission", slug), *("--review-feedback-file", str(feedback)))
    assert sent_back.exit_code == 0, sent_back.output
    double.questions.clear()

    rework = _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude")

    assert rework.exit_code == 0, rework.output
    prompt = _prompt_of(rework.output)
    assert "# Fix Mode" in prompt and "Handle the empty case." in prompt
    assert ("D-WORK" in prompt) is governed
    assert governed or "governance" not in prompt.lower()
    assert double.questions == ([("checks", "implement")] if governed else [])


@pytest.mark.parametrize("statement", [{}, {"on_unavailable": "refuse"}], ids=["absent", "refuse"])
def test_unavailable_refuses_the_hand_offs_while_inspection_runs(ready: tuple[Path, str], monkeypatch: pytest.MonkeyPatch, statement: dict[str, str]) -> None:
    repo, slug = ready
    ungoverned_doctor = _cli(repo, "doctor")
    establish(repo, **statement)
    _commit(repo, "govern")
    ProviderDouble(unavailable()).install(monkeypatch)

    implement = _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude")
    assert implement.exit_code == 1
    assert "CHARTER_NO_ANSWER" in implement.output

    _move_to_for_review(repo, slug)
    review = _cli(repo, "agent", "action", "review", "WP01", "--mission", slug, "--agent", "reviewer")
    assert review.exit_code == 1
    assert "CHARTER_NO_ANSWER" in review.output

    status = _cli(repo, "agent", "tasks", "status", "--mission", slug, "--json")
    doctor = _cli(repo, "doctor")
    context = _cli(repo, "charter", "context", "--action", "implement")
    assert status.exit_code == 0, status.output
    assert '"for_review"' in status.output
    assert doctor.exit_code == ungoverned_doctor.exit_code, doctor.output
    assert "CHARTER_NO_ANSWER" not in doctor.output
    assert (context.exit_code, "Error (CHARTER_NO_ANSWER)" in context.output) == (1, True)


# ---------------------------------------------------------------------------
# agent profile show (T045, FR-020)
# ---------------------------------------------------------------------------


@pytest.fixture()
def stale_local_profile(tmp_path: Path) -> Path:
    """A project carrying an incumbent local profile with a sentinel; nothing may show it."""
    from tests.runtime._next_mission_scaffold import init_git_repo

    init_git_repo(tmp_path)
    profile = tmp_path / ".kittify" / "charter-packs" / "agent_profiles" / "python-pedro.agent.yaml"
    profile.parent.mkdir(parents=True)
    profile.write_text(f"profile-id: python-pedro\nname: {_SENTINEL}\nrole: implementer\npurpose: {_SENTINEL}\n", encoding="utf-8")
    return tmp_path


def test_profile_show_without_a_provider_shows_nothing_local(stale_local_profile: Path) -> None:
    human = _cli(stale_local_profile, "agent", "profile", "show", "python-pedro")
    machine = _cli(stale_local_profile, "agent", "profile", "show", "python-pedro", "--json")

    assert human.exit_code == 1 and "Error (CHARTER_PROVIDER_NOT_ESTABLISHED)" in human.output
    assert machine.exit_code == 1 and _json(machine.output)["code"] == "CHARTER_PROVIDER_NOT_ESTABLISHED"
    assert _SENTINEL not in human.output + machine.output


def test_profile_show_passes_the_providers_profile_through(stale_local_profile: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = stale_local_profile
    establish(repo)
    served = {"profileId": "python-pedro", "name": "Python Pedro", "role": "implementer", "purpose": "Implements from Charter"}
    double = ProviderDouble(answers(""), profiles={"python-pedro": served}).install(monkeypatch)

    human = _cli(repo, "agent", "profile", "show", "python-pedro")
    machine = _cli(repo, "agent", "profile", "show", "python-pedro", "--json")

    assert human.exit_code == 0, human.output
    assert "Implements from Charter" in human.output and "Charter activation proj" in human.output
    payload = _json(machine.output)
    assert (payload["activation"], payload["profile"]) == ("proj", served)
    assert _SENTINEL not in human.output + machine.output
    assert double.profile_reads == ["python-pedro", "python-pedro"]
    assert double.questions == []


def test_profile_show_names_an_unavailable_or_refusing_provider(stale_local_profile: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = stale_local_profile
    establish(repo)

    monkeypatch.setitem(sys.modules, "openkitty_charter_client", None)  # the client is not installed, whatever this environment has
    unreachable = _cli(repo, "agent", "profile", "show", "python-pedro")
    assert unreachable.exit_code == 1 and "Error (CHARTER_CLIENT_MISSING)" in unreachable.output

    ProviderDouble(answers("")).install(monkeypatch)
    not_in_force = _cli(repo, "agent", "profile", "show", "python-pedro", "--json")
    assert not_in_force.exit_code == 1 and _json(not_in_force.output)["code"] == "CHARTER_ARTIFACT_NOT_FOUND"
    assert _SENTINEL not in unreachable.output + not_in_force.output


# ---------------------------------------------------------------------------
# A stated --profile on a claim stays unverified (FR-015, WP03 review)
# ---------------------------------------------------------------------------


def _open_correlated_op(repo: Path, slug: str, *, profile: str) -> str:
    """An Op record correlated to WP01's implement claim, carrying a stated profile.

    Written through the production writer: ``dispatch`` itself records no Mission
    correlation, so a claim-linked Op comes from whoever opened it for the claim.
    """
    from specify_cli.invocation.record import OpStartedEvent
    from specify_cli.invocation.writer import InvocationWriter

    meta = json.loads((repo / "kitty-specs" / slug / "meta.json").read_text(encoding="utf-8"))
    op_id = "01MAB0000000000000000000ZZ"
    InvocationWriter(repo).write_started(
        OpStartedEvent(
            invocation_id=op_id,
            profile_id=profile,
            profile_verified=False,
            action="implement",
            request_text="implement WP01",
            actor="claude",
            mode_of_work="task_execution",
            governance_context_available=False,
            started_at="2026-12-21T00:00:00+00:00",
            mission_id=meta["mission_id"],
            wp_id="WP01",
        )
    )
    return op_id


def _claim_events(repo: Path, slug: str) -> str:
    return "\n".join(json.dumps(row, sort_keys=True) for row in status_rows(repo / "kitty-specs" / slug))


def test_a_claim_linking_an_op_records_its_profile_and_leaves_the_op_unverified(ready: tuple[Path, str]) -> None:
    """The claim takes the profile from the Op it links and never rewrites that Op's evidence.

    The Op says the profile was stated, not verified; a claim that marked it
    verified, dropped it or rewrote the record in any way fails the byte check.
    """
    repo, slug = ready
    op_id = _open_correlated_op(repo, slug, profile="python-pedro")
    _commit(repo, "open Op")
    op_record = repo / "kitty-ops" / f"{op_id}.jsonl"
    started_before = op_record.read_text(encoding="utf-8").splitlines()[0]

    claim = _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude", "--profile", "python-pedro", "--invocation-id", op_id)

    assert claim.exit_code == 0, claim.output
    started_after = op_record.read_text(encoding="utf-8").splitlines()[0]
    assert started_after == started_before
    assert (json.loads(started_after)["profile_id"], json.loads(started_after)["profile_verified"]) == ("python-pedro", False)
    assert "python-pedro" in _claim_events(repo, slug)


def test_a_claim_stating_another_profile_than_its_op_is_refused(ready: tuple[Path, str]) -> None:
    """A stated --profile never overrides the linked Op's provenance: the claim refuses and records nothing."""
    repo, slug = ready
    op_id = _open_correlated_op(repo, slug, profile="python-pedro")
    _commit(repo, "open Op")
    events_before = _claim_events(repo, slug)

    claim = _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude", "--profile", "someone-else", "--invocation-id", op_id)

    assert claim.exit_code != 0
    assert "does not match --profile" in claim.output
    assert _claim_events(repo, slug) == events_before


def test_a_claim_with_no_stated_profile_records_none(ready: tuple[Path, str]) -> None:
    repo, slug = ready

    claim = _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude")

    assert claim.exit_code == 0, claim.output
    assert "python-pedro" not in _claim_events(repo, slug)
    assert not list(repo.glob("kitty-ops/*.jsonl")), "a claim with no --invocation-id opens no Op"


def test_the_implementer_may_claim_the_review_where_the_lifecycle_has_no_independence_guard(ready: tuple[Path, str]) -> None:
    """#8770: the ``checks`` lifecycle names no ``review-independent`` guard, so Core adds no rule of its own."""
    repo, slug = ready
    assert _cli(repo, "agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude::python-pedro").exit_code == 0
    _move_to_for_review(repo, slug)

    review = _cli(repo, "agent", "action", "review", "WP01", "--mission", slug, "--agent", "claude::python-pedro")

    assert review.exit_code == 0 and "✓ Claimed WP01" in review.output, review.output
