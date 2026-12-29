"""#4275 (second finding): the version-stamp boundary. A failed ``spec-kitty upgrade`` must not leave the new version stamped.

The runner (or the no-migrations stamp) writes ``version`` / ``last_upgraded_at`` /
``schema_version`` before the CLI's final surface repair runs. When that repair fails the
project must read exactly as it did before the run, so the next ``upgrade`` re-drives it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from specify_cli.cli.commands import upgrade as upgrade_module
from specify_cli.core.project_metadata import VersionStamp
from specify_cli.upgrade.outcome import UpgradeOutcome
from specify_cli.upgrade.runner import UpgradeResult
from specify_cli.upgrade.version_stamp_boundary import version_stamp_boundary

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


_test_app = typer.Typer(add_completion=False)
_test_app.command()(upgrade_module.upgrade)


_BASE = (
    "spec_kitty:\n  version: '1.0.0'\n  initialized_at: '2026-01-01T00:00:00+00:00'\n"
    "  last_upgraded_at: '2026-01-02T00:00:00+00:00'\n  schema_version: 3\n"
    "environment:\n  python_version: '3.12'\nmigrations:\n  applied: []\n"
)


def _kittify(tmp_path: Path, text: str | None) -> Path:
    kittify = tmp_path / ".kittify"
    kittify.mkdir()
    if text is not None:
        (kittify / "metadata.yaml").write_text(text, encoding="utf-8")
    return kittify


# --- version_stamp_boundary -------------------------------------------------


def _outcome(*, success: bool, drift: bool = False) -> UpgradeOutcome:
    result = UpgradeResult(success=success, from_version="1.0.0", to_version="2.0.0", dry_run=False)
    return UpgradeOutcome(result=result, drifted_paths=[Path("x")] if drift else [])


def _bump(kittify: Path) -> None:
    (kittify / "metadata.yaml").write_text(_BASE.replace("1.0.0", "2.0.0"), encoding="utf-8")


def test_boundary_restores_when_the_settled_outcome_failed(tmp_path: Path) -> None:
    kittify = _kittify(tmp_path, _BASE)
    with version_stamp_boundary(kittify, dry_run=False) as settle:
        _bump(kittify)
        settle(_outcome(success=False))
    assert (kittify / "metadata.yaml").read_text(encoding="utf-8") == _BASE


def test_boundary_announces_an_actual_restore_of_a_failed_outcome(tmp_path: Path) -> None:
    kittify = _kittify(tmp_path, _BASE)
    notices: list[str] = []
    with version_stamp_boundary(kittify, dry_run=False, on_restored=notices.append) as settle:
        _bump(kittify)
        settle(_outcome(success=False))
    assert notices == [".kittify/metadata.yaml restored to 1.0.0; the change is uncommitted"]


def test_boundary_is_silent_when_a_failed_outcome_changed_nothing_to_restore(tmp_path: Path) -> None:
    kittify = _kittify(tmp_path, _BASE)
    notices: list[str] = []
    with version_stamp_boundary(kittify, dry_run=False, on_restored=notices.append) as settle:
        settle(_outcome(success=False))
    assert notices == []


def test_boundary_is_silent_when_the_outcome_succeeded(tmp_path: Path) -> None:
    kittify = _kittify(tmp_path, _BASE)
    notices: list[str] = []
    with version_stamp_boundary(kittify, dry_run=False, on_restored=notices.append) as settle:
        _bump(kittify)
        settle(_outcome(success=True))
    assert notices == []


@pytest.mark.parametrize("drift", [False, True], ids=["applied", "drift-unresolved"])
def test_boundary_keeps_the_stamp_when_the_run_did_not_fail(tmp_path: Path, drift: bool) -> None:
    kittify = _kittify(tmp_path, _BASE)
    with version_stamp_boundary(kittify, dry_run=False) as settle:
        _bump(kittify)
        settle(_outcome(success=True, drift=drift))
    assert "2.0.0" in (kittify / "metadata.yaml").read_text(encoding="utf-8")


def test_boundary_restores_and_reraises_when_the_body_raises(tmp_path: Path) -> None:
    kittify = _kittify(tmp_path, _BASE)

    def _body() -> None:
        with version_stamp_boundary(kittify, dry_run=False):
            _bump(kittify)
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        _body()
    assert (kittify / "metadata.yaml").read_text(encoding="utf-8") == _BASE


@pytest.mark.parametrize(
    "exc,restored",
    [
        (typer.Exit(0), False),
        (typer.Exit(1), True),
        (typer.Abort(), True),
        (KeyboardInterrupt(), True),
    ],
    ids=["exit-0-kept", "exit-1", "abort", "interrupt"],
)
def test_boundary_keeps_the_stamp_only_for_an_orderly_exit(tmp_path: Path, exc: BaseException, restored: bool) -> None:
    kittify = _kittify(tmp_path, _BASE)

    def _body() -> None:
        with version_stamp_boundary(kittify, dry_run=False):
            _bump(kittify)
            raise exc

    with pytest.raises(type(exc)):
        _body()
    assert ((kittify / "metadata.yaml").read_text(encoding="utf-8") == _BASE) is restored


def test_boundary_keeps_the_original_error_when_the_restore_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    kittify = _kittify(tmp_path, _BASE)

    def _restore_fails(self: object, _: Path) -> bool:
        raise OSError("read-only file system")

    monkeypatch.setattr(VersionStamp, "restore", _restore_fails)

    def _body() -> None:
        with version_stamp_boundary(kittify, dry_run=False):
            _bump(kittify)
            raise RuntimeError("boom")

    with caplog.at_level("WARNING"), pytest.raises(RuntimeError, match="boom"):
        _body()
    assert "Could not restore" in caplog.text


def test_boundary_logs_a_failed_restore_of_a_failed_outcome_without_raising(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    kittify = _kittify(tmp_path, _BASE)
    notices: list[str] = []

    def _restore_fails(self: object, _: Path) -> bool:
        raise OSError("read-only file system")

    monkeypatch.setattr(VersionStamp, "restore", _restore_fails)

    with caplog.at_level("WARNING"), version_stamp_boundary(kittify, dry_run=False, on_restored=notices.append) as settle:
        _bump(kittify)
        settle(_outcome(success=False))

    assert "Could not restore" in caplog.text
    assert notices == []


def test_boundary_never_restores_a_dry_run(tmp_path: Path) -> None:
    kittify = _kittify(tmp_path, _BASE)
    with version_stamp_boundary(kittify, dry_run=True) as settle:
        _bump(kittify)
        settle(_outcome(success=False))
    assert "2.0.0" in (kittify / "metadata.yaml").read_text(encoding="utf-8")

    def _dry_body() -> None:
        with version_stamp_boundary(kittify, dry_run=True):
            raise RuntimeError("dry")

    with pytest.raises(RuntimeError):
        _dry_body()
