"""The run's one status location: every write-location refusal is a clean abort before any state change."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import specify_cli.status  # noqa: F401  # import-order guard: status before any coordination submodule
from specify_cli.consolidation import executor as ex

pytestmark = [pytest.mark.fast]


class _RaisingSeam:
    """A ``PlacementSeam`` stand-in whose ``write_dir`` raises *exc* (the refusal under test)."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def write_dir(self, kind: object) -> object:
        raise self._exc


def _branch_refusal_kwargs(tmp_path: Path) -> dict[str, Any]:
    return {
        "repo_root": tmp_path,
        "mission_slug": "m-01ABCDEF",
        "mid8": "01ABCDEF",
        "coordination_branch": "kitty/mission-m-01ABCDEF",
        "coord_candidate": tmp_path / ".worktrees" / "m-coord",
        "primary_candidate": tmp_path / "kitty-specs" / "m-01ABCDEF",
    }


def _status_dir_refusals(tmp_path: Path) -> list[tuple[Exception, str]]:
    from specify_cli.coordination.surface_resolver import CoordinationBranchDeleted, CoordinationWorktreeUnmaterialized
    from specify_cli.status.locking import FeatureStatusLockTimeoutError

    return [
        (CoordinationBranchDeleted(**_branch_refusal_kwargs(tmp_path)), "Recover the mission's status authority"),
        (CoordinationWorktreeUnmaterialized(**_branch_refusal_kwargs(tmp_path)), "Create the local coordination branch from its remote"),
        (FeatureStatusLockTimeoutError("status lock held", lock_path=tmp_path / "lock"), "Wait for the other status writer"),
    ]


@pytest.mark.parametrize("index", range(3))
def test_resolve_run_status_dir_aborts_cleanly_on_every_write_location_refusal(tmp_path: Path, capsys: pytest.CaptureFixture[str], index: int) -> None:
    """Each refusal renders its own message plus the clean-no-op notice and exits 1 -- no traceback."""
    import typer

    exc, hint = _status_dir_refusals(tmp_path)[index]
    seam: Any = _RaisingSeam(exc)

    with pytest.raises(typer.Exit) as raised:
        ex._resolve_run_status_dir(seam)

    assert raised.value.exit_code == 1
    output = " ".join(capsys.readouterr().out.split())
    assert str(exc).split()[0] in output
    assert "Merge aborted before any state change." in output
    assert hint in output
    assert raised.value.__cause__ is exc


def test_resolve_run_status_dir_returns_the_write_location_path(tmp_path: Path) -> None:
    from types import SimpleNamespace

    class _Seam:
        def write_dir(self, kind: object) -> object:
            return SimpleNamespace(path=tmp_path / "kitty-specs" / "m")

    seam: Any = _Seam()
    assert ex._resolve_run_status_dir(seam) == tmp_path / "kitty-specs" / "m"


def test_landed_signal_reads_the_merge_marker_and_never_raises(tmp_path: Path) -> None:
    """The landed signal is the merge marker in ``meta.json``."""
    import json

    from mission_runtime import mission_has_landed

    assert mission_has_landed(tmp_path) is False  # no meta.json
    (tmp_path / "meta.json").write_text("{not json", encoding="utf-8")
    assert mission_has_landed(tmp_path) is False  # corrupt meta reads as not merged
    (tmp_path / "meta.json").write_text(json.dumps({"mission_slug": "m"}), encoding="utf-8")
    assert mission_has_landed(tmp_path) is False
    (tmp_path / "meta.json").write_text(json.dumps({"mission_slug": "m", "merged_at": "2026-10-02T12:00:00+00:00"}), encoding="utf-8")
    assert mission_has_landed(tmp_path) is True
