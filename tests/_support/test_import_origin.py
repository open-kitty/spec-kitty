import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests._support.import_origin import (
    OWN_INSTALL,
    SANDBOX_INSTALL,
    assert_checkout_source,
    installed_direct_url,
    interpreter_install,
)
from tests.utils import REPO_ROOT

pytestmark = [pytest.mark.unit, pytest.mark.fast]


def test_checkout_source_accepts_own_src(tmp_path: Path) -> None:
    module = tmp_path / "src/specify_cli/__init__.py"
    module.parent.mkdir(parents=True)
    module.touch()
    assert_checkout_source(module, tmp_path)


@pytest.mark.parametrize("foreign", [True, False], ids=["foreign-src", "no-module-file"])
def test_checkout_source_rejects_foreign_src(tmp_path: Path, foreign: bool) -> None:
    module: Path | None = None
    if foreign:
        module = tmp_path / "other/src/specify_cli/__init__.py"
        module.parent.mkdir(parents=True)
        module.touch()
    with pytest.raises(RuntimeError, match="outside this checkout"):
        assert_checkout_source(module, tmp_path / "lane")


# ---------------------------------------------------------------------------
# The interpreter's editable install: source provenance (#7760)
# ---------------------------------------------------------------------------


def _editable(source: Path) -> str:
    return json.dumps({"url": source.as_uri(), "dir_info": {"editable": True}})


def _checkout(path: Path) -> Path:
    (path / ".git").mkdir(parents=True)
    return path


def test_own_editable_install_is_named_as_this_checkouts(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "root")
    assert interpreter_install(_editable(root), root, "python") == "this checkout (editable)" == OWN_INSTALL


def test_own_editable_install_is_recognised_through_a_symlink(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "root")
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(root, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available here")
    assert interpreter_install(_editable(alias), root, "python") == OWN_INSTALL


def test_editable_install_of_another_checkout_is_refused_naming_both(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "root")
    lane = _checkout(root / ".worktrees" / "demo-lane-a")
    with pytest.raises(pytest.UsageError) as refusal:
        interpreter_install(_editable(root), lane, root / ".venv/bin/python")
    message = str(refusal.value)
    assert f"installed from:      {root}" in message
    assert f"checkout under test: {lane}" in message
    assert str(root / ".venv/bin/python") in message
    assert f"cd {lane} && uv sync --frozen --all-extras" in message


def test_mutmut_sandbox_of_the_installed_checkout_is_accepted(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "root")
    sandbox = root / "mutants"
    sandbox.mkdir()
    assert interpreter_install(_editable(root), sandbox, "python") == SANDBOX_INSTALL
    assert SANDBOX_INSTALL == "the checkout this mutmut sandbox was copied from (editable)"


def test_a_checkout_named_mutants_is_not_a_sandbox(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "root")
    clone = _checkout(root / "mutants")
    with pytest.raises(pytest.UsageError, match="another checkout"):
        interpreter_install(_editable(root), clone, "python")


def test_sandbox_of_another_checkout_is_refused(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "root")
    sandbox = _checkout(tmp_path / "other") / "mutants"
    sandbox.mkdir()
    with pytest.raises(pytest.UsageError, match="another checkout"):
        interpreter_install(_editable(root), sandbox, "python")


_UNREADABLE = "not established (install record unreadable)"
_NOT_EDITABLE = "not established (not an editable install)"


@pytest.mark.parametrize(
    ("direct_url", "state"),
    [
        (None, "not established (no install record)"),
        ("", _UNREADABLE),
        ("{not json", _UNREADABLE),
        ("[]", _UNREADABLE),
        (json.dumps({"url": 7, "dir_info": {"editable": True}}), _UNREADABLE),
        (json.dumps({"url": "file:///somewhere/else", "dir_info": {}}), _NOT_EDITABLE),
        (json.dumps({"url": "file:///somewhere/else", "dir_info": {"editable": False}}), _NOT_EDITABLE),
        (json.dumps({"url": "file:///somewhere/spec_kitty_cli.whl", "archive_info": {}}), _NOT_EDITABLE),
        (json.dumps({"url": "https://example.invalid/checkout", "dir_info": {"editable": True}}), _NOT_EDITABLE),
    ],
    ids=["no-distribution-or-record", "empty", "not-json", "not-an-object", "bad-url", "local-build", "not-editable", "wheel", "not-a-local-directory"],
)
def test_an_install_of_unknown_origin_is_neither_refused_nor_called_this_checkouts(tmp_path: Path, direct_url: str | None, state: str) -> None:
    assert interpreter_install(direct_url, tmp_path, "python") == state != OWN_INSTALL


def test_a_distribution_that_is_not_installed_has_no_record() -> None:
    assert installed_direct_url("spec-kitty-no-such-distribution") is None


@pytest.mark.integration
def test_a_run_whose_interpreter_holds_another_checkouts_editable_install_is_refused_at_start(tmp_path: Path) -> None:
    """The conftest wiring, end to end: a real nested run is refused before it collects anything.

    The foreign install is a PEP 610 record, as pip and uv write it, found first on the
    nested interpreter's path; a real second venv is demonstrated in the change's evidence.
    """
    decoy = tmp_path / "another-checkout"
    record = tmp_path / "site" / "spec_kitty_cli-0.0.0.dist-info"
    record.mkdir(parents=True)
    decoy.mkdir()
    (record / "METADATA").write_text("Metadata-Version: 2.1\nName: spec-kitty-cli\nVersion: 0.0.0\n", encoding="utf-8")
    (record / "direct_url.json").write_text(_editable(decoy), encoding="utf-8")
    inherited = os.environ.get("PYTHONPATH")
    pythonpath = os.pathsep.join([str(record.parent), *([inherited] if inherited else [])])

    result = subprocess.run(
        # --collect-only: were the refusal ever removed, the nested run would list this file, not run it again.
        [sys.executable, "-m", "pytest", str(Path(__file__).resolve()), "--collect-only", "-p", "no:cacheprovider", "-n0", "-q"],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONPATH": pythonpath},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, result.stdout + result.stderr
    assert "editable install of another checkout" in result.stderr
    assert f"installed from:      {decoy}" in result.stderr
    assert "test_import_origin.py" not in result.stdout, result.stdout
