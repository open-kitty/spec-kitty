"""Fail before collection when pytest would run another checkout's source.

Source provenance, and only that. Two facts are checked in
``tests/conftest.py::pytest_configure``:

* :func:`assert_checkout_source`: the test process imports ``specify_cli`` from
  this checkout's ``src`` (``pytest.ini``'s ``pythonpath = src`` arranges that);
* :func:`interpreter_install`: the interpreter's installed ``spec-kitty-cli`` is
  not an editable install of another checkout. ``pythonpath = src`` reaches the
  test process only: a child started as ``python -m specify_cli`` or
  ``spec-kitty`` imports the source the interpreter's install points at, so a
  lane or second checkout tested with the repository root checkout's ``.venv``
  passed on the root's source (#7760).

An install record that is absent or unreadable, or that is not an editable
install, establishes nothing either way: it is not refused and not called
verified, and the run's report header says so (``tests/conftest.py::pytest_report_header``).

Not checked here: whether the installed dependencies, package metadata and entry
points are the ones this checkout's lock intends (an install of the right
checkout can be out of step with ``uv.lock``; ``uv sync --frozen --all-extras
--check`` tells), and who owns the mutable resources a run shares with others
(temp root, caches, the git state of linked worktrees).

The guard deliberately has no opt-out: a lane that tests an installed wheel
must still run under pytest.ini's ``pythonpath = src``.
"""

import importlib.metadata
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

import pytest

DISTRIBUTION = "spec-kitty-cli"
OWN_INSTALL = "this checkout (editable)"
SANDBOX_INSTALL = "the checkout this mutmut sandbox was copied from (editable)"


def assert_checkout_source(module_file: str | Path | None, checkout: Path) -> None:
    expected = (checkout / "src/specify_cli/__init__.py").resolve()
    actual = Path(module_file).resolve() if module_file is not None else None
    if actual != expected:
        raise RuntimeError(
            f"specify_cli imported from outside this checkout: {actual}; expected {expected}. "
            "Run pytest with this checkout's interpreter and test dependencies "
            "(for example, uv run --extra test python -m pytest)."
        )


def installed_direct_url(distribution: str = DISTRIBUTION) -> str | None:
    """The text of the installed distribution's ``direct_url.json`` (PEP 610), if it has one."""
    try:
        return importlib.metadata.distribution(distribution).read_text("direct_url.json")
    except (importlib.metadata.PackageNotFoundError, OSError, ValueError):
        return None


def editable_install_source(direct_url: str | None) -> Path | str:
    """The directory an editable install was made from, or why *direct_url* establishes none."""
    if direct_url is None:
        return "no install record"
    try:
        record = json.loads(direct_url)
        url, editable = record["url"], record.get("dir_info", {}).get("editable")
        parts = urlsplit(url)
    except (ValueError, KeyError, TypeError, AttributeError):
        return "install record unreadable"
    if editable is not True or parts.scheme != "file":
        return "not an editable install"
    return Path(url2pathname(parts.path))


def _same_directory(left: Path, right: Path) -> bool:
    try:
        return os.path.samefile(left, right)
    except OSError:
        return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def _is_mutmut_sandbox_of(source: Path, checkout: Path) -> bool:
    """Whether *checkout* is the ``mutants`` tree mutmut generated inside *source*.

    mutmut runs pytest there with the interpreter of the checkout it copied; the
    tree is no git checkout, so a clone or worktree named ``mutants`` is not one.
    """
    return checkout.name == "mutants" and not (checkout / ".git").exists() and _same_directory(source, checkout.parent)


def interpreter_install(direct_url: str | None, checkout: Path, interpreter: str | Path) -> str:
    """Refuse an editable install of another checkout; otherwise name the state the run is in.

    The two states that are not refused: the install is this checkout's (for
    mutmut's sandbox, the checkout it was copied from), or its origin is not
    established (and why). The second is uncertainty, not a pass.
    """
    source = editable_install_source(direct_url)
    if isinstance(source, str):
        return f"not established ({source})"
    if _same_directory(source, checkout):
        return OWN_INSTALL
    if _is_mutmut_sandbox_of(source, checkout):
        return SANDBOX_INSTALL
    raise pytest.UsageError(
        f"this interpreter's {DISTRIBUTION} is an editable install of another checkout.\n"
        f"  interpreter:         {interpreter}\n"
        f"  installed from:      {source}\n"
        f"  checkout under test: {checkout}\n"
        f"Child processes the tests start (python -m specify_cli, spec-kitty) would get {source}'s install\n"
        "(its metadata and entry points), and its source wherever this checkout's PYTHONPATH export does not reach them.\n"
        "Give the checkout under test its own environment and run through uv, which puts its .venv/bin on PATH:\n"
        f"  cd {checkout} && uv sync --frozen --all-extras && uv run --frozen pytest ...   (or make test-fast)\n"
        "with UV_PROJECT_ENVIRONMENT and VIRTUAL_ENV unset (either one points uv back at the shared environment).\n"
        "Running .venv/bin/python -m pytest directly uses that environment's interpreter but leaves .venv/bin off PATH,\n"
        "so a child spec-kitty (the merge drivers) may resolve to another CLI on PATH."
    )
