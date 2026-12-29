"""``spec-kitty agent release prep`` fails cleanly on a status it cannot read (#6612).

The changelog reader's loud failures (a Mission whose status cannot be read, a
deleted coordination branch) must surface as a clean one-line error and
exit 1 — like every other status reader — never a raw traceback.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

pytestmark = [pytest.mark.integration]


def test_agent_release_prep_with_an_unreadable_status_exits_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A Mission whose ledger the service cannot read fails prep with the mission named, exit 1."""
    from specify_cli.status import read_client

    def _unreadable(*_args: object, **_kwargs: object) -> object:
        raise read_client.StatusReadRefused(read_client.CoreReadCode.LEDGER_UNREADABLE, "the ledger could not be read")

    monkeypatch.setattr("specify_cli.status.served_status.read_seam", _unreadable)
    from specify_cli import app

    repo = tmp_path / "repo"
    (repo / "kitty-specs" / "012-unreadable" / "tasks").mkdir(parents=True)
    (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "4.0.0"\n', encoding="utf-8")
    mission_dir = repo / "kitty-specs" / "012-unreadable"
    (mission_dir / "meta.json").write_text(json.dumps({"mission_id": "01KNXQSBGG0000000000000003"}), encoding="utf-8")
    (mission_dir / "tasks" / "WP01.md").write_text(
        "---\nwork_package_id: WP01\nstatus: in_progress\n---\n\n## WP01\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["agent", "release", "prep", "--channel", "alpha", "--repo", str(repo)])

    assert result.exit_code == 1
    output = (result.stdout or "") + (result.stderr or "")
    assert "012-unreadable" in output, output
    assert "STATUS_LEDGER_UNREADABLE" in output, output
    assert "Traceback" not in output, output
