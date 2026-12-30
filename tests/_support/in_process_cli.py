"""The real ``spec-kitty`` command, run in the test's own process.

It has the shape of the ``subprocess.run`` it replaces. The coverage gate counts what the test
process executes, so a journey run this way is counted; one run as a child process is not. The
working directory and the environment belong to the whole process, so a test that runs two
commands at once must run one of them as a child process.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner


def run_cli(repo: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    """``spec-kitty *args`` in *repo* under exactly *env*."""
    from specify_cli import app

    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(repo)
        for name in set(os.environ) - set(env):
            patch.delenv(name)
        for name, value in env.items():
            patch.setenv(name, value)
        result = CliRunner().invoke(app, list(args), catch_exceptions=False)
    return subprocess.CompletedProcess(list(args), result.exit_code, result.stdout, result.stderr)
