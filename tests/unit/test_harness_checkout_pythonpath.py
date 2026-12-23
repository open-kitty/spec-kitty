"""Children of the test run import the checkout under test (#7760).

``pytest.ini``'s ``pythonpath = src`` reaches the pytest process only. A child
started as ``[sys.executable, "-m", "specify_cli", ...]`` with the inherited
environment resolves ``specify_cli`` through the interpreter's own install, and
in a lane worktree that shares the repository root checkout's ``.venv`` that is
the root's source: a suite passed there against code it was not testing.

The harness puts this checkout's ``src`` first on ``PYTHONPATH`` at configure
time. The module is marked ``fast``. The nested run also carries ``integration``: it
starts a pytest run that inherits *another* tree's source on ``PYTHONPATH`` and
has one of its tests spawn a child, so it fails without the export wherever it
runs, including a host whose install already points at this checkout. What it
does not show is the order between ``PYTHONPATH`` and site-packages; that is the
interpreter's own rule.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests._support.checkout_pythonpath import PYTHONPATH_ENV, export_checkout_source
from tests.utils import REPO_ROOT

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_PROBE_ENV = "SPEC_KITTY_CHECKOUT_PYTHONPATH_PROBE"
_SRC = REPO_ROOT / "src"


def test_the_checkout_goes_first_and_inherited_entries_stay_behind(tmp_path: Path) -> None:
    # Kept, not dropped: a plugin directory loaded with ``-p`` must stay importable in
    # every xdist worker. Behind, not ahead: another checkout's source must not win.
    elsewhere = str(tmp_path / "elsewhere" / "src")
    plugins = str(tmp_path / "plugins")
    own = str(tmp_path / "src")
    environ = {PYTHONPATH_ENV: os.pathsep.join([elsewhere, own, plugins])}

    export_checkout_source(tmp_path, environ)
    export_checkout_source(tmp_path, environ)  # a worker or a nested run configures again

    assert environ[PYTHONPATH_ENV].split(os.pathsep) == [own, elsewhere, plugins]


def test_an_unset_or_empty_variable_becomes_the_checkout_alone(tmp_path: Path) -> None:
    # No empty entry: Python reads one as the current directory.
    for environ in ({}, {PYTHONPATH_ENV: ""}):
        export_checkout_source(tmp_path, environ)
        assert environ == {PYTHONPATH_ENV: str(tmp_path / "src")}


def test_this_session_lists_this_checkout_first() -> None:
    """The conftest wiring, observed in-process."""
    assert os.environ[PYTHONPATH_ENV].split(os.pathsep)[0] == str(_SRC)


# ---------------------------------------------------------------------------
# End-to-end wiring: a real nested pytest run that inherits another tree's source
# ---------------------------------------------------------------------------


def test_probe_child_imports_this_checkout(tmp_path: Path) -> None:
    """Runs only as the probe spawned by the integration test below."""
    foreign = os.environ.get(_PROBE_ENV)
    if not foreign:
        pytest.skip("probe of test_a_child_imports_this_checkout_when_the_run_inherits_another_source_tree")
    # Non-vacuity: the foreign tree is still on the child's path, so without this
    # checkout ahead of it the child below would import the foreign package.
    assert foreign in os.environ[PYTHONPATH_ENV].split(os.pathsep)

    # The inherited environment, and a working directory that holds no source.
    child = subprocess.run(
        [sys.executable, "-c", "import specify_cli; print(specify_cli.__file__)"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )

    assert Path(child.stdout.strip()).resolve() == (_SRC / "specify_cli" / "__init__.py").resolve()


@pytest.mark.integration
def test_a_child_imports_this_checkout_when_the_run_inherits_another_source_tree(tmp_path: Path) -> None:
    """The #7760 shape, made independent of where the interpreter's install points."""
    if os.environ.get(_PROBE_ENV):
        pytest.skip("the probe must not recurse")
    foreign = tmp_path / "other-checkout" / "src"
    (foreign / "specify_cli").mkdir(parents=True)
    (foreign / "specify_cli" / "__init__.py").write_text("", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(Path(__file__).resolve()),
            "-k",
            "probe",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:randomly",
            "-n0",
            "--tb=short",
            "-q",
        ],
        cwd=REPO_ROOT,
        env={**os.environ, PYTHONPATH_ENV: str(foreign), _PROBE_ENV: str(foreign)},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "1 passed" in output, output
