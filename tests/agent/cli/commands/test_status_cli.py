"""Integration tests for CLI status commands."""

from __future__ import annotations

import json
from kernel.clock import now_utc_iso
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from specify_cli.cli.commands.agent.status import app

pytestmark = pytest.mark.fast

runner = CliRunner()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_json(output: str) -> dict:
    """Extract the first JSON object from possibly multi-line output.

    The status fan-out and sync modules can print extra diagnostic lines
    to stdout. This helper finds the first line that parses as JSON.
    """
    for line in output.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError(f"No valid JSON found in output:\n{output}")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def feature_dir(tmp_path: Path) -> Path:
    """Create a minimal feature directory with kitty-specs structure."""
    fd = tmp_path / "kitty-specs" / "034-test-feature"
    fd.mkdir(parents=True)
    # #2091 (from #2462): the CoordinationWorkspace composition guard rejects a
    # non-empty mid8. This fixture predates the guard and had no meta.json — the
    # failure was latent because ``fast-tests-agent`` is skipped on main (no
    # agent-surface changes) and only ran once the read-surface mission touched
    # agent files. Seed a valid minted identity so the coord-name composition
    # succeeds (mission_id -> mid8).
    (fd / "meta.json").write_text(
        json.dumps(
            {
                "mission_id": "01KNXQS9ATWWFXS3K5ZJ9E5008",
                "mid8": "01KNXQS9",
                "mission_slug": "034-test-feature",
            }
        ),
        encoding="utf-8",
    )
    ensure_recorded_lifecycle(fd)
    # Create a tasks directory with at least one WP file (for realism)
    tasks_dir = fd / "tasks"
    tasks_dir.mkdir()
    wp_file = tasks_dir / "WP01-test-task.md"
    wp_file.write_text(
        "---\nwork_package_id: WP01\ntitle: Test Task\nlane: planned\nsubtasks: []\n---\n\n# WP01\n",
        encoding="utf-8",
    )
    return fd


from tests.status.conftest import seed_wp_to_planned as _seed_wp_to_planned
from specify_cli.status import CoreReadCode, StatusReadRefused
from tests._support.mission_definition import ensure_recorded_lifecycle
from tests._support.status_seed import seed_status_rows, status_rows


def _seed_planned(feature_dir: Path, wp_id: str = "WP01", slug: str = "034-test-feature") -> None:
    """Seed a WP out of the non-display 'genesis' state into 'planned'."""
    _seed_wp_to_planned(feature_dir, wp_id, slug=slug)


@pytest.fixture
def feature_dir_with_events(feature_dir: Path) -> Path:
    """Feature directory whose ledger holds a claim."""
    event = {
        "event_id": "01HXYZ0000000000000000TEST",
        "mission_slug": "034-test-feature",
        "wp_id": "WP01",
        "from_lane": "planned",
        "to_lane": "claimed",
        "at": "2026-02-08T12:00:00+00:00",
        "actor": "test-agent",
        "force": False,
        "execution_mode": "worktree",
        "reason": None,
        "review_ref": None,
        "evidence": None,
    }
    seed_status_rows(feature_dir, [event])
    return feature_dir


def _patch_detection(tmp_path: Path, mission_slug: str = "034-test-feature"):
    """Return a dictionary of patches for repo root lookup.

    After WP02 removed heuristic detection, detect_mission_slug no longer exists
    on the status module. All CLI invocations pass --mission explicitly, so
    _find_mission_slug delegates to require_explicit_feature (no mock needed).
    """
    return {
        "locate_project_root": patch(
            "specify_cli.cli.commands.agent.status.locate_project_root",
            return_value=tmp_path,
        ),
        "get_main_repo_root": patch(
            "specify_cli.cli.commands.agent.status.get_main_repo_root",
            return_value=tmp_path,
        ),
        "status_fan_out": patch(
            "specify_cli.status.emit._status_fan_out",
        ),
    }


# ---------------------------------------------------------------------------
# Emit tests
# ---------------------------------------------------------------------------


class TestEmitCommand:
    """Tests for ``spec-kitty agent status emit``."""

    @pytest.mark.parametrize(
        ("wp_args", "expected_error"),
        [
            (["--wp", "WP01"], None),
            (["WP01"], None),
            (["WP01", "--wp", "wp01"], None),
            (["WP01", "--wp", "WP02"], "must match"),
            ([], "work package ID is required"),
            (["--wp", "W1"], "expected WP<digits>"),
        ],
        ids=["wp-only", "positional-only", "both-matching", "both-mismatching", "neither", "bad-format"],
    )
    def test_emit_wp_argument_forms(self, tmp_path: Path, feature_dir: Path, wp_args: list[str], expected_error: str | None) -> None:
        _seed_planned(feature_dir)
        patches = _patch_detection(tmp_path)
        with patches["locate_project_root"], patches["get_main_repo_root"], patches["status_fan_out"]:
            result = runner.invoke(
                app,
                ["emit", *wp_args, "--to", "claimed", "--actor", "test-agent", "--mission", "034-test-feature"],
            )
        if expected_error is None:
            assert result.exit_code == 0, result.output
            assert "WP01" in result.output
        else:
            assert result.exit_code == 1
            assert expected_error in result.output

    def test_emit_valid_transition(self, tmp_path: Path, feature_dir: Path):
        """A valid planned -> claimed transition should succeed."""
        _seed_planned(feature_dir)
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            result = runner.invoke(
                app,
                [
                    "emit",
                    "WP01",
                    "--to",
                    "claimed",
                    "--actor",
                    "test-agent",
                    "--mission",
                    "034-test-feature",
                ],
            )

        assert result.exit_code == 0, f"stdout: {result.output}"
        assert "WP01" in result.output
        assert "claimed" in result.output

        assert [row["to_lane"] for row in status_rows(feature_dir) if "to_lane" in row] == ["planned", "claimed"]

    def test_emit_invalid_transition_exits_1(self, tmp_path: Path, feature_dir: Path):
        """An illegal transition (planned -> done without evidence) should fail."""
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            result = runner.invoke(
                app,
                [
                    "emit",
                    "WP01",
                    "--to",
                    "done",
                    "--actor",
                    "test-agent",
                    "--mission",
                    "034-test-feature",
                ],
            )

        assert result.exit_code == 1, f"stdout: {result.output}"
        # Should have some error output about invalid transition
        assert "Error" in result.output or "error" in result.output

    def test_emit_json_output(self, tmp_path: Path, feature_dir: Path):
        """--json flag should produce valid parseable JSON."""
        _seed_planned(feature_dir)
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            result = runner.invoke(
                app,
                [
                    "emit",
                    "WP01",
                    "--to",
                    "claimed",
                    "--actor",
                    "test-agent",
                    "--mission",
                    "034-test-feature",
                    "--json",
                ],
            )

        assert result.exit_code == 0, f"stdout: {result.output}"
        data = _extract_json(result.output)
        assert "event_id" in data
        assert data["wp_id"] == "WP01"
        assert data["to_lane"] == "claimed"
        assert data["actor"] == "test-agent"

    def test_emit_evidence_json_parsing(self, tmp_path: Path, feature_dir: Path):
        """Valid --evidence-json should be parsed and passed through."""
        _seed_planned(feature_dir)
        # #2160 gate (FR-002/FR-003): the in_progress -> for_review transition
        # requires provably-complete subtasks. Emit fails closed when tasks.md is
        # absent, so seed a realistic tasks.md whose WP01 section has all its
        # T### rows checked — this exercises the real completeness gate rather
        # than bypassing it with --force.
        (feature_dir / "tasks.md").write_text(
            "# Tasks: 034-test-feature\n\n"
            "## WP01 — Status emit evidence plumbing\n\n"
            "- [x] T001 Wire evidence-json parsing into the emit command\n"
            "- [x] T002 Persist evidence payload on the done transition\n"
            "- [x] T003 Cover evidence round-trip with an integration test\n",
            encoding="utf-8",
        )
        patches = _patch_detection(tmp_path)

        # Build up state: planned -> claimed -> in_progress -> for_review -> in_review
        transitions = [
            "claimed",
            "in_progress",
            "for_review",
            "in_review",
        ]
        for to_lane in transitions:
            with (
                patches["locate_project_root"],
                patches["get_main_repo_root"],
                patches["status_fan_out"],
            ):
                r = runner.invoke(
                    app,
                    [
                        "emit",
                        "WP01",
                        "--to",
                        to_lane,
                        "--actor",
                        "test-agent",
                        "--mission",
                        "034-test-feature",
                    ],
                )
                assert r.exit_code == 0, f"Failed at {to_lane}: {r.output}"

        # Now approve with evidence; --force bridges the approving edge's review-result guard.
        evidence = {
            "review": {
                "reviewer": "alice",
                "verdict": "approved",
                "reference": "PR#1",
            }
        }
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            result = runner.invoke(
                app,
                [
                    "emit",
                    "WP01",
                    "--to",
                    "approved",
                    "--actor",
                    "test-agent",
                    "--mission",
                    "034-test-feature",
                    "--evidence-json",
                    json.dumps(evidence),
                    "--force",
                    "--reason",
                    "test: bypassing review_result guard for evidence-json parsing test",
                    "--json",
                ],
            )

        assert result.exit_code == 0, f"stdout: {result.output}"
        data = _extract_json(result.output)
        assert data["to_lane"] == "approved"

    def test_emit_invalid_evidence_json(self, tmp_path: Path, feature_dir: Path):
        """Invalid --evidence-json should produce a clear error and exit 1."""
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            result = runner.invoke(
                app,
                [
                    "emit",
                    "WP01",
                    "--to",
                    "done",
                    "--actor",
                    "test-agent",
                    "--mission",
                    "034-test-feature",
                    "--evidence-json",
                    "not valid json",
                ],
            )

        assert result.exit_code == 1, f"stdout: {result.output}"
        assert "Invalid JSON" in result.output or "error" in result.output.lower()

    def test_emit_invalid_evidence_json_output_json(self, tmp_path: Path, feature_dir: Path):
        """Invalid --evidence-json with --json flag should produce JSON error."""
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            result = runner.invoke(
                app,
                [
                    "emit",
                    "WP01",
                    "--to",
                    "done",
                    "--actor",
                    "test-agent",
                    "--mission",
                    "034-test-feature",
                    "--evidence-json",
                    "{bad",
                    "--json",
                ],
            )

        assert result.exit_code == 1
        data = _extract_json(result.output)
        assert "error" in data

    def test_emit_force_transition(self, tmp_path: Path, feature_dir: Path):
        """--force bridges a guard of a declared edge: an approval with no review result."""
        _seed_planned(feature_dir)
        patches = _patch_detection(tmp_path)
        base = ["emit", "WP01", "--actor", "test-agent", "--mission", "034-test-feature"]
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patches["status_fan_out"],
        ):
            for to_lane in ("claimed", "in_progress", "for_review", "in_review"):
                assert runner.invoke(app, [*base, "--to", to_lane]).exit_code == 0
            unforced = runner.invoke(app, [*base, "--to", "approved"])
            result = runner.invoke(app, [*base, "--to", "approved", "--force", "--reason", "reviewed offline"])

        assert unforced.exit_code == 1, unforced.output
        assert result.exit_code == 0, f"stdout: {result.output}"


class TestLifecycleCommand:
    """Tests for ``spec-kitty agent status lifecycle``."""

    def _recent_feature(self, feature_dir: Path) -> None:
        event = {
            "event_id": "01HXYZ0000000000000000LIVE",
            "mission_slug": "034-test-feature",
            "wp_id": "WP01",
            "from_lane": "planned",
            "to_lane": "claimed",
            "at": now_utc_iso(),
            "actor": "test-agent",
            "force": False,
            "execution_mode": "worktree",
            "reason": None,
            "review_ref": None,
            "evidence": None,
        }
        seed_status_rows(feature_dir, [event])

    def test_lifecycle_command_human_output(self, tmp_path: Path, feature_dir: Path):
        self._recent_feature(feature_dir)
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
        ):
            result = runner.invoke(
                app,
                [
                    "lifecycle",
                    "--mission",
                    "034-test-feature",
                ],
            )

        assert result.exit_code == 0, f"stdout: {result.output}"
        assert "Mission" in result.output
        assert "034-test-feature" in result.output
        assert "active" in result.output

    def test_lifecycle_command_json_output(self, tmp_path: Path, feature_dir: Path):
        self._recent_feature(feature_dir)
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
        ):
            result = runner.invoke(
                app,
                [
                    "lifecycle",
                    "--mission",
                    "034-test-feature",
                    "--json",
                ],
            )

        assert result.exit_code == 0, f"stdout: {result.output}"
        data = _extract_json(result.output)
        assert data["mission_slug"] == "034-test-feature"
        assert data["state"] == "active"
        assert data["surface_state"] == "active"

    def test_lifecycle_json_reports_a_refused_status_read(
        self,
        tmp_path: Path,
        feature_dir: Path,
    ):
        """A status the read service refuses is an error by name, never an empty Mission."""
        refusal = StatusReadRefused(CoreReadCode.LEDGER_UNPARSEABLE, "1 line of the ledger cannot be read")
        patches = _patch_detection(tmp_path)
        with (
            patches["locate_project_root"],
            patches["get_main_repo_root"],
            patch("specify_cli.status.lane_reader.has_event_log", side_effect=refusal),
        ):
            result = runner.invoke(
                app,
                [
                    "lifecycle",
                    "--mission",
                    "034-test-feature",
                    "--json",
                ],
            )

        assert result.exit_code == 1
        data = _extract_json(result.output)
        assert "STATUS_LEDGER_UNPARSEABLE" in data["error"]
