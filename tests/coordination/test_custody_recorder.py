"""Core's side of recording a Mission's document through the custody service.

A real repository, the real commit router and client, and the contract stub as the service
(``tests/_support/custody_stub.py``). The subject is what Core decides before it asks, what it sends, and
what it says for each answer. That the service then writes the commit is its own tests' subject and the
composed journey's (``tests/cli/commands/test_setup_plan_custody_journey.py``).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from mission_runtime import CommitTarget, MissionArtifactKind
from specify_cli.coordination.commit_router import CommitRouterResult, commit_for_mission
from specify_cli.coordination.custody_recorder import CustodyRecordRefused, mission_records_among, record_documents
from specify_cli.git.protection_policy import ProtectionPolicy
from specify_cli.policy.hook_installer import install
from specify_cli.services.custody import WRITES_ENV, CustodyError, write_options, writes_enabled
from tests._support.custody_stub import CustodyStub, addressed_custody_stub, contract_example

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

MISSION_ID = "01KE2E0000000000000000DEMA"
SLUG = "demo-01KE2E00"
BRANCH = "kitty/mission-demo-01KE2E00"
PLAN = f"kitty-specs/{SLUG}/plan.md"
TEXT = "# Plan\n\nRecorded as written: é, trailing spaces  \n"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@dataclass
class Scene:
    root: Path
    service: CustodyStub

    @property
    def tip(self) -> str:
        return _git(self.root, "rev-parse", "HEAD")

    def commit_plan(self) -> CommitRouterResult:
        return commit_for_mission(
            repo_root=self.root,
            mission_slug=SLUG,
            files=(self.root / PLAN,),
            message="Add plan",
            policy=ProtectionPolicy.resolve(self.root),
            kind=MissionArtifactKind.FINALIZED_EXECUTION_PLAN,
            target_branch="main",
            through_custody=True,
        )

    def refused(self) -> tuple[str, str]:
        """The reason and the text of a refusal, after checking that it left the branch and the file alone."""
        before = self.tip
        result = self.commit_plan()
        assert result.status == "error"
        assert self.tip == before
        assert (self.root / PLAN).read_bytes() == TEXT.encode()
        return result.surfaces[0].refused[0].reason, str(result.diagnostic)


@pytest.fixture
def scene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Scene]:
    """A Mission branch, checked out, with an uncommitted plan, and a service that may write."""
    root = tmp_path / "repo"
    mission = root / "kitty-specs" / SLUG
    mission.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    for name, value in (("user.name", "Ada Example"), ("user.email", "ada@example.invalid"), ("commit.gpgsign", "false")):
        _git(root, "config", name, value)
    meta = {"mission_id": MISSION_ID, "mission_slug": SLUG, "mission_branch": BRANCH, "target_branch": "main", "topology": "single_branch"}
    (mission / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "scaffold")
    _git(root, "switch", "-qc", BRANCH)
    (mission / "plan.md").write_bytes(TEXT.encode())
    with addressed_custody_stub(root, tmp_path, monkeypatch) as service:
        service.writes = True
        service.hold(MISSION_ID, SLUG, f"refs/heads/{BRANCH}", meta)
        yield Scene(root, service)


# -- what is sent --------------------------------------------------------------


def test_the_request_carries_the_branch_its_tip_the_author_and_the_exact_text(scene: Scene) -> None:
    result = scene.commit_plan()

    assert (result.status, result.placement_ref) == ("committed", BRANCH)
    assert result.commit_hash == contract_example("RevisionReceipt.recorded")["revision"]
    assert scene.service.recorded == [
        {
            "ref": f"refs/heads/{BRANCH}",
            "expectedRevision": scene.tip,
            "message": "Add plan",
            "author": {"name": "Ada Example", "email": "ada@example.invalid"},
            "changes": [{"artefact": "plan.md", "content": TEXT}],
        }
    ]


def test_without_the_opt_in_git_commits_and_the_service_is_not_asked(scene: Scene) -> None:
    result = commit_for_mission(
        repo_root=scene.root,
        mission_slug=SLUG,
        files=(scene.root / PLAN,),
        message="Add plan",
        policy=ProtectionPolicy.resolve(scene.root),
        kind=MissionArtifactKind.FINALIZED_EXECUTION_PLAN,
        target_branch="main",
    )
    assert (result.status, result.commit_hash) == ("committed", scene.tip)
    assert scene.service.requests == []


@pytest.mark.parametrize(("value", "on"), [("1", True), ("true", False), ("0", False), ("", False)])
def test_only_the_value_1_opts_in(value: str, on: bool) -> None:
    assert writes_enabled({WRITES_ENV: value}) is on


def test_a_writing_service_is_started_with_cores_protected_branches(scene: Scene) -> None:
    config = scene.root / ".kittify" / "config.yaml"
    config.parent.mkdir()
    config.write_text("protection:\n  protected_branches: [release, main, 'not a branch']\n", encoding="utf-8")
    assert write_options(scene.root) == (
        "--writes",
        "--write-default-branch",
        "--protected-ref",
        "refs/heads/main",
        "--protected-ref",
        "refs/heads/release",
    )


# -- what Core refuses before it asks ------------------------------------------


def _sign(root: Path) -> None:
    _git(root, "config", "commit.gpgsign", "true")


def _own_hook(root: Path) -> None:
    hook = root / ".git" / "hooks" / "commit-msg"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hook.chmod(0o755)


def _executable(root: Path) -> None:
    (root / PLAN).chmod(0o755)


def _clean_filter(root: Path) -> None:
    _git(root, "config", "filter.shout.clean", "tr a-z A-Z")
    (root / ".git" / "info").mkdir(exist_ok=True)
    (root / ".git" / "info" / "attributes").write_text("*.md filter=shout\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("arrange", "names"),
    [(_sign, "commit.gpgsign"), (_own_hook, "commit-msg hook"), (_clean_filter, "clean filter"), (_executable, "executable")],
    ids=["signing", "hook", "filter", "executable"],
)
def test_what_the_service_would_silently_drop_is_refused(scene: Scene, arrange: Callable[[Path], None], names: str) -> None:
    arrange(scene.root)
    reason, text = scene.refused()
    assert reason == CustodyRecordRefused.UNSUPPORTED
    assert names in text and f"unset {WRITES_ENV}" in text
    assert scene.service.recorded == []


def test_spec_kittys_own_guard_hook_does_not_stand_in_the_way(scene: Scene) -> None:
    """Its rule, no write to a protected branch, is asked by the preflight of the same commit."""
    install(scene.root)
    assert scene.commit_plan().status == "committed"


def test_text_that_is_not_utf8_is_refused(scene: Scene) -> None:
    (scene.root / PLAN).write_bytes(b"# Plan \xff\n")
    result = scene.commit_plan()
    assert result.status == "error" and "not UTF-8" in str(result.diagnostic)
    assert scene.service.recorded == []


def test_a_checkout_on_another_branch_is_refused_by_cores_own_rule(scene: Scene) -> None:
    with pytest.raises(RuntimeError, match="main"):
        record_documents(repo_root=scene.root, worktree_root=scene.root, target=CommitTarget(ref="main"), message="m", paths=(scene.root / PLAN,))
    assert scene.service.requests == []


# -- what Core makes of each answer --------------------------------------------


def _problem(name: str) -> tuple[int, dict[str, object]]:
    problem = contract_example(f"Problem.{name}")
    return problem["status"], problem


@pytest.mark.parametrize("name", ["revision-conflict", "working-place-busy", "store-busy", "ref-protected", "draining"])
def test_a_refusal_keeps_the_services_code_and_says_nothing_was_recorded(scene: Scene, name: str) -> None:
    status, problem = _problem(name)
    scene.service.answer_record(status, problem)
    reason, text = scene.refused()
    assert reason == problem["code"]
    assert f"recorded nothing on {BRANCH}" in text
    assert len(scene.service.recorded) == 1  # asked once: Core does not retry for the operator


def test_a_draft_conflict_names_what_a_user_can_do_not_the_services_options(scene: Scene) -> None:
    scene.service.answer_record(*_problem("draft-conflict"))
    reason, text = scene.refused()
    assert reason == "draft_conflict"
    assert f"add -- {PLAN}" in text
    assert "fromWorkspace" not in text and "onDraft" not in text


def test_nothing_to_record_is_unchanged_not_an_error(scene: Scene) -> None:
    _git(scene.root, "add", PLAN)
    _git(scene.root, "commit", "-qm", "plan")
    scene.service.answer_record(*_problem("nothing-to-record"))
    result = scene.commit_plan()
    assert (result.status, result.commit_hash) == ("unchanged", None)


def _branch_moved_index_left_behind(root: Path) -> None:
    """What a service killed after it moved the branch leaves (LAUNCH.md, "After a crash")."""
    before = _git(root, "rev-parse", "HEAD")
    _git(root, "add", PLAN)
    _git(root, "commit", "-qm", "recorded by a service that died")
    _git(root, "read-tree", before)


def test_a_recorded_plan_that_the_next_commit_would_undo_is_not_reported_as_unchanged(scene: Scene) -> None:
    _branch_moved_index_left_behind(scene.root)
    scene.service.answer_record(*_problem("nothing-to-record"))
    reason, text = scene.refused()
    assert reason == CustodyRecordRefused.CHECKOUT_BEHIND

    subprocess.run(text.split("`")[3], shell=True, check=True, capture_output=True)  # the printed command, as printed
    assert _git(scene.root, "status", "--porcelain") == ""
    assert scene.commit_plan().status == "unchanged"


def test_a_lost_answer_after_the_branch_moved_says_what_to_do_before_committing(scene: Scene) -> None:
    def dies_after_moving_the_branch() -> None:
        _branch_moved_index_left_behind(scene.root)

    scene.service.drop_record(dies_after_moving_the_branch)
    result = scene.commit_plan()
    assert result.status == "error"
    text = str(result.diagnostic)
    assert "the branch moved from" in text and "before you commit anything here" in text and f"restore --staged -- {PLAN}" in text


@pytest.mark.parametrize("how", ["no answer", "internal error"])
def test_a_lost_outcome_is_reported_as_unknown_never_as_success_or_as_nothing_written(scene: Scene, how: str) -> None:
    if how == "no answer":
        scene.service.drop_record()
    else:
        scene.service.answer_record(*_problem("internal-error"))
    reason, text = scene.refused()
    assert reason == CustodyRecordRefused.OUTCOME_UNKNOWN
    assert "not known" in text and "the branch has not moved" in text and "Run the command again" in text
    assert "recorded nothing" not in text


def test_an_addressed_service_that_may_not_write_is_its_owners_to_restart(scene: Scene) -> None:
    """The way out for a service Core started is in the composed journey."""
    scene.service.writes = False
    reason, text = scene.refused()
    assert reason == "CUSTODY_NOT_WRITABLE"
    assert "restart the service SPEC_KITTY_CUSTODY_URL names" in text and "service stop" not in text


@pytest.mark.parametrize("exception", ["commit_to_target", "override"])
def test_a_protected_branch_core_makes_an_exception_for_is_refused_with_the_way_out(scene: Scene, monkeypatch: pytest.MonkeyPatch, exception: str) -> None:
    """git may commit there; the service is told one list for the repository, so a restart would change nothing."""
    meta = scene.root / "kitty-specs" / SLUG / "meta.json"
    recorded = json.loads(meta.read_text(encoding="utf-8")) | {"mission_branch": None, "target_branch": "main"}
    if exception == "commit_to_target":
        recorded["commit_to_target"] = True
    else:
        monkeypatch.setenv("SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS", "1")
    meta.write_text(json.dumps({key: value for key, value in recorded.items() if value is not None}), encoding="utf-8")
    _git(scene.root, "commit", "-qm", "meta", str(meta.relative_to(scene.root)))
    _git(scene.root, "switch", "-qC", "main")

    reason, text = scene.refused()

    assert reason == CustodyRecordRefused.UNSUPPORTED
    assert "main is a protected branch" in text and f"unset {WRITES_ENV}" in text
    assert scene.service.recorded == []


def test_a_protection_setting_that_cannot_be_read_is_a_named_reason_not_a_traceback(scene: Scene) -> None:
    config = scene.root / ".kittify" / "config.yaml"
    config.parent.mkdir()
    config.write_text("protection:\n  protected_branches: main\n", encoding="utf-8")
    with pytest.raises(CustodyError, match="protected branches cannot be read") as raised:
        write_options(scene.root)
    assert raised.value.error_code == CustodyError.UNAVAILABLE


def test_a_branch_the_service_protects_is_named(scene: Scene) -> None:
    scene.service.protected_refs.add(f"refs/heads/{BRANCH}")
    reason, text = scene.refused()
    assert reason == "CUSTODY_NOT_WRITABLE" and f"protects refs/heads/{BRANCH}" in text
    assert scene.service.recorded == []


def test_setup_plan_raises_with_the_code_and_advises_no_commit_by_hand(scene: Scene, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from specify_cli.cli.commands.agent.mission_setup_plan import _commit_to_branch

    monkeypatch.setenv(WRITES_ENV, "1")
    scene.service.writes = False
    with pytest.raises(RuntimeError, match="recorded nothing") as raised:
        _commit_to_branch(scene.root / PLAN, SLUG, "plan", scene.root, "main", False)
    assert getattr(raised.value, "error_code", None) == "CUSTODY_NOT_WRITABLE"
    said = capsys.readouterr().out
    assert "recorded nothing" in said and "commit manually" not in said


def test_an_unreachable_service_records_nothing_and_git_is_not_used_instead(scene: Scene) -> None:
    scene.service.stop()
    reason, text = scene.refused()
    assert reason == "CUSTODY_SERVICE_UNAVAILABLE"
    assert "recorded nothing" in text


@pytest.mark.parametrize("json_output", [True, False])
def test_a_checkout_the_service_could_not_bring_along_is_said_to_the_user(
    scene: Scene, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], json_output: bool
) -> None:
    from specify_cli.cli.commands.agent.mission_setup_plan import _commit_to_branch

    monkeypatch.setenv(WRITES_ENV, "1")
    receipt = contract_example("RevisionReceipt.recorded")
    receipt["workingPlaces"][0]["artefacts"][0]["outcome"] = "not_updated"
    scene.service.answer_record(201, receipt)
    result = _commit_to_branch(scene.root / PLAN, SLUG, "plan", scene.root, "main", json_output)
    assert result.status == "committed"
    assert "git restore --staged -- plan.md" in str(result.diagnostic)  # the JSON payload's commit_diagnostic; keeps what the user typed since
    assert ("git restore" in capsys.readouterr().out) is not json_output


@pytest.mark.parametrize("json_output", [True, False])
def test_spec_commit_records_any_document_and_passes_a_warning_on(
    scene: Scene, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], json_output: bool
) -> None:
    """A document no Mission Type of Open Packs names, through the command that commits whatever the author declared."""
    from specify_cli.cli.commands.spec_commit_cmd import _commit_spec_files, _render_spec_commit_result

    monkeypatch.setenv(WRITES_ENV, "1")
    (scene.root / PLAN).unlink()
    report = scene.root / "kitty-specs" / SLUG / "dossier" / "condition-report.md"
    report.parent.mkdir()
    report.write_text("# Condition\n", encoding="utf-8")
    receipt = contract_example("RevisionReceipt.recorded")
    receipt["workingPlaces"][0]["artefacts"][0]["outcome"] = "not_updated"
    scene.service.answer_record(201, receipt)

    result = _commit_spec_files(scene.root, SLUG, [report], "Examined", "main", None)
    _render_spec_commit_result(result, json_output=json_output, abs_files=[report], repo_root=scene.root)

    assert scene.service.recorded[0]["changes"] == [{"artefact": "dossier/condition-report.md", "content": "# Condition\n"}]
    assert "git restore" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("name", "record"),
    [
        ("meta.json", True),
        ("lanes.json", True),
        ("mission-type/templates/form.md", True),
        ("papers/meta.json", False),
        ("spec.md", False),
        ("mission-type.md", False),
    ],
)
def test_only_cores_own_records_are_told_from_documents(name: str, record: bool) -> None:
    assert mission_records_among([Path("/repo/kitty-specs") / SLUG / name]) == ((name,) if record else ())


@pytest.mark.parametrize("message", ["Subject\n\nBody.", "x" * 201])
def test_a_message_the_service_does_not_take_is_refused_with_the_way_out(scene: Scene, message: str) -> None:
    with pytest.raises(CustodyRecordRefused, match="one line and at most 200 characters; unset") as refused:
        record_documents(repo_root=scene.root, worktree_root=scene.root, target=CommitTarget(ref=BRANCH), message=message, paths=(scene.root / PLAN,))
    assert refused.value.error_code == CustodyRecordRefused.UNSUPPORTED
    assert scene.service.requests == []


def test_a_branch_without_the_missions_record_is_named_as_that_not_as_a_missing_identity(scene: Scene) -> None:
    """A separate coordination branch holds Mission files and no ``meta.json``."""
    _git(scene.root, "rm", "-q", f"kitty-specs/{SLUG}/meta.json")
    _git(scene.root, "commit", "-qm", "a branch without the record")

    with pytest.raises(CustodyRecordRefused) as refused:
        record_documents(repo_root=scene.root, worktree_root=scene.root, target=CommitTarget(ref=BRANCH), message="m", paths=(scene.root / PLAN,))

    assert refused.value.error_code == CustodyRecordRefused.UNSUPPORTED
    assert f"{BRANCH} does not hold the record (meta.json)" in str(refused.value)
    assert scene.service.recorded == []
