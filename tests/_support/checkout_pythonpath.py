"""Children of the test run import the checkout under test (#7760).

``pytest.ini``'s ``pythonpath = src`` changes the path of the pytest process
only. A child started as ``[sys.executable, "-m", "specify_cli", ...]`` resolves
``specify_cli`` through its environment and the interpreter's own install.

``tests/conftest.py`` therefore puts this checkout's ``src`` first on
``PYTHONPATH`` once per process from ``pytest_configure``, so a child that
inherits the environment imports the same tree pytest does. Two cases still
need it now that a run under another checkout's editable install is refused at
start (``tests/_support/import_origin.py``); in each, without the export, a
test file whose children were broken in the checkout passed on the other code:

- the caller's ``PYTHONPATH`` names another source tree (a shell that exported
  it, a script that pins it): the child would import that tree;
- the interpreter's install is not an editable install of this checkout (the
  ``not established`` states of the report header): the child would import the
  installed copy.

Inherited entries are kept behind this checkout's, never dropped: a run may
need them (a plugin directory loaded with ``-p``, which every xdist worker must
import too), and an entry that names another checkout's ``src`` cannot win from
behind.

A child that runs an *installed* build (a wheel venv's interpreter or its
``spec-kitty`` script) must not inherit the variable: the venv's interpreter
honors ``PYTHONPATH`` ahead of its own site-packages, so it would load this
source and say nothing about the wheel. Such a test removes ``PYTHONPATH`` from
the environment it gives that child.

Commands started by name are not this module's concern: the product's merge
pipeline already puts the running interpreter's directory first on ``PATH``
(``specify_cli.lanes.consolidation.make_merge_env``), so git starts the
``spec-kitty`` that belongs to the interpreter running the tests.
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
