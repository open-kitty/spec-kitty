"""An authored ``owned_files: []`` declares that a work package owes no implementation; an absent key declares nothing.

Operator ruling of 28 Dec 2026 ("Empty owned_files = owes none"; Open Packs #553). Through the real
``move-task`` door on the rework-loop Mission, which records the pinned software-dev definition
(Open Packs v0.6.0): ``implementation-ready`` guards the move to review and every approving move.
A work package whose task file authors ``owned_files: []`` and commits nothing reaches review,
approval and ``done`` without force. One whose task file omits the key and commits nothing does not
reach ``approved`` unforced: the guard judges its work window, which holds no change.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.tasks import app as tasks_app
from specify_cli.status import OwnedFilesDeclaration, owned_files_declaration, read_authored_wp_frontmatter
from tests.specify_cli.cli.commands.agent import _rework_loop_harness as h

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]

_DECLARED_SCOPE = "owned_files:\n  - src/**\n"


@pytest.fixture(autouse=True)
def _disable_emit_side_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    import specify_cli.status.emit as status_emit

    monkeypatch.setattr(status_emit, "_status_fan_out", lambda *args, **kwargs: None)


def _declare(m: h.ReworkMission, replacement: str) -> None:
    task = m.wp_dir / "WP01-core.md"
    text = task.read_text(encoding="utf-8")
    assert _DECLARED_SCOPE in text, "fixture: WP01 declares src/**"
    task.write_text(text.replace(_DECLARED_SCOPE, replacement), encoding="utf-8")


def _start(m: h.ReworkMission) -> None:
    for target in ("claimed", "in_progress"):
        result = h.move(m, h.WP, target, h.IMPLEMENTER)
        assert result.exit_code == 0, f"{target}: {result.output}"


def _lanes(m: h.ReworkMission) -> list[str]:
    return [str(event["to_lane"]) for event in h.events(m) if "to_lane" in event]


def test_an_authored_empty_list_reaches_done_without_force(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _declare(m, "owned_files: []\n")
    _start(m)

    for target, agent, extra in (
        ("for_review", h.IMPLEMENTER, ()),
        ("in_review", h.REVIEWER, ()),
        ("approved", h.REVIEWER, ()),
        ("done", h.REVIEWER, ("--done-override-reason", "nothing to land: the work package owes no implementation")),
    ):
        result = h.move(m, h.WP, target, agent, *extra)
        assert result.exit_code == 0, f"{target}: {result.output}"

    moves = [event for event in h.events(m) if "to_lane" in event]
    assert [str(event["to_lane"]) for event in moves][-4:] == ["for_review", "in_review", "approved", "done"]
    assert not any(event.get("force") for event in moves[-4:]), "no move was forced"


def test_an_absent_key_declares_nothing_and_does_not_reach_approved_unforced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = h.build_mission(tmp_path, monkeypatch)
    _declare(m, "")
    _start(m)

    refused = h.move(m, h.WP, "for_review", h.IMPLEMENTER)

    assert refused.exit_code != 0, refused.output
    assert "guard 'implementation-ready' fail: IMPLEMENTATION_MISSING" in " ".join(refused.output.split())
    # Handed to review by force, the approval itself is still judged and refused.
    assert h.move(m, h.WP, "for_review", h.IMPLEMENTER, "--force", "--note", "hand off").exit_code == 0
    assert h.move(m, h.WP, "in_review", h.REVIEWER).exit_code == 0
    approval = h.move(m, h.WP, "approved", h.REVIEWER)

    assert approval.exit_code != 0, approval.output
    assert "guard 'implementation-ready' fail: IMPLEMENTATION_MISSING" in " ".join(approval.output.split())
    assert "approved" not in _lanes(m)


def test_finalizing_dependencies_does_not_declare_an_absent_key_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A tool rewrite of the task file must not turn an omitted ``owned_files`` into the author's empty declaration."""
    m = h.build_mission(tmp_path, monkeypatch)
    dependent = m.wp_dir / "WP02-next.md"
    dependent.write_text("---\nwork_package_id: WP02\ntitle: Next\nsubtasks: []\n---\n\n# WP02\n", encoding="utf-8")
    tasks_md = m.feature_dir / "tasks.md"
    tasks_md.write_text(tasks_md.read_text(encoding="utf-8") + "\n## WP02 - Next\n\nDepends on WP01\n", encoding="utf-8")

    result = CliRunner().invoke(tasks_app, ["finalize-tasks", "--mission", m.mission_slug, "--json"])

    assert result.exit_code == 0, result.output
    metadata, _body = read_authored_wp_frontmatter(dependent)
    assert metadata.dependencies == ["WP01"], "fixture: finalize-tasks rewrote the task file"
    assert owned_files_declaration(metadata) is OwnedFilesDeclaration.ABSENT
