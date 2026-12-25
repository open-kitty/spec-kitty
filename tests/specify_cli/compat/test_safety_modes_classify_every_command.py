"""Every ``doctor`` subcommand is classified on purpose (#8132).

The compat gate blocks UNSAFE commands on a project with a stale schema or below the upgrade
floor. An unregistered ``doctor`` subcommand used to fall through to UNSAFE, which blocked
read-only diagnostics there. These checks read the live typer app, so a new subcommand fails
here until someone classifies it.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import typer
import typer.main

from specify_cli.cli.commands import doctor as doctor_module
from specify_cli.compat.safety import Safety, classify
from specify_cli.compat.safety_modes import _DOCTOR_REPORT_SUBCOMMANDS

pytestmark = [pytest.mark.unit, pytest.mark.fast]

#: Doctor subcommands with their own mode predicate, not the shared report rule.
_OWN_PREDICATE = {"mission-state", "sparse-checkout"}


def _names(app: typer.Typer) -> set[str]:
    return set(typer.main.get_group(app).commands)


def _invocation(*argv: str) -> SimpleNamespace:
    path = tuple(arg for arg in argv if not arg.startswith("-"))
    return SimpleNamespace(command_path=path, raw_args=argv)


def test_every_doctor_subcommand_is_classified() -> None:
    assert _names(doctor_module.app) == _DOCTOR_REPORT_SUBCOMMANDS | _OWN_PREDICATE


@pytest.mark.parametrize("flag", ["--fix", "--apply", "--prune", "--repair", "--close-stale"])
def test_a_doctor_writing_flag_is_unsafe(flag: str) -> None:
    assert classify(_invocation("doctor", "ops", flag)) is Safety.UNSAFE
    assert classify(_invocation("doctor", "workspaces", flag)) is Safety.UNSAFE


def test_a_doctor_report_is_safe() -> None:
    assert classify(_invocation("doctor", "env-file")) is Safety.SAFE
    assert classify(_invocation("doctor", "ops", "--json")) is Safety.SAFE


_READ_ONLY_REPORTS = [("agent", "config", "list"), ("agent", "config", "status"), ("verify-setup",), ("service", "status")]


@pytest.mark.parametrize("path", _READ_ONLY_REPORTS, ids=" ".join)
def test_a_read_only_report_is_safe_only_where_the_project_is_readable(path: tuple[str, ...]) -> None:
    """Below the floor on a supported schema it runs; under a schema mismatch it stays blocked, as before."""
    invocation = SimpleNamespace(command_path=path, raw_args=path)
    assert classify(invocation, project_readable=True) is Safety.SAFE
    assert classify(invocation, project_readable=False) is Safety.UNSAFE
    assert classify(invocation) is Safety.UNSAFE


def test_an_unregistered_command_stays_unsafe_on_a_readable_project() -> None:
    invocation = SimpleNamespace(command_path=("charter", "lint"), raw_args=("charter", "lint"))
    assert classify(invocation, project_readable=True) is Safety.UNSAFE
