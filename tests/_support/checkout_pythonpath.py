"""Children of the test run import the checkout under test (#7760).

``pytest.ini``'s ``pythonpath = src`` changes the path of the pytest process
only. A child started as ``[sys.executable, "-m", "specify_cli", ...]`` resolves
``specify_cli`` through the interpreter's own install, and in a lane worktree or
a second checkout that shares the repository root checkout's ``.venv`` that
install is the *root's* source: the in-process half of a test then exercises one
tree and its child another.

``tests/conftest.py`` therefore puts this checkout's ``src`` first on
``PYTHONPATH`` once per process from ``pytest_configure``, so a child that
inherits the environment imports the same tree pytest does. Inherited entries
are kept behind it, never dropped: a run may need them (a plugin directory
loaded with ``-p``, which every xdist worker must import too), and an entry that
names another checkout's ``src`` cannot win from behind.

A child that runs an *installed* build (a wheel venv's interpreter or its
``spec-kitty`` script) must not inherit the variable: the venv's interpreter
honors ``PYTHONPATH`` ahead of its own site-packages, so it would load this
source and say nothing about the wheel. Such a test removes ``PYTHONPATH`` from
the environment it gives that child.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path

PYTHONPATH_ENV = "PYTHONPATH"


def export_checkout_source(checkout: Path, environ: MutableMapping[str, str]) -> None:
    """Put *checkout*'s ``src`` first on ``PYTHONPATH`` in *environ*, idempotently."""
    source = str(checkout / "src")
    inherited = [entry for entry in environ.get(PYTHONPATH_ENV, "").split(os.pathsep) if entry and entry != source]
    environ[PYTHONPATH_ENV] = os.pathsep.join([source, *inherited])
