"""Guard for P0 #8386 (fixed): no documented pip route for the ``charter`` extra can resolve a squatted PyPI package.

Core's ``charter`` extra requires ``openkitty-charter-client``, a name served only
by Core's release index (``https://open-kitty.github.io/spec-kitty/simple/``). The
name does not exist on PyPI and nobody owns it there. A pip or pipx command that
adds the release index with ``--extra-index-url`` gives pip PyPI and the release
index as equals, with no priority between them, so an upload of the same name and
version to PyPI could be installed instead. ADR 2026-12-15-1 accepts that merge
only for names under maintainer control on PyPI; this one is not. The uv route,
where ``--index`` / ``[[tool.uv.index]]`` takes priority over PyPI, is not exposed
and is not judged here.

The oracle reads the user-facing install documentation (``README.md`` and
``docs/guides/``): no documented pip or pipx command that installs the ``charter``
extra may reach the release index through ``--extra-index-url``. It names the
exposed route; it does not prescribe which safe route replaces it.

It was the red-first reproduction of #8386 and runs per PR since the fix, which documents
the extra with uv only (``uv tool install`` and ``uv pip install``, ADR 2026-12-15-1
Amendment 2026-12-22).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.fast]

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOCUMENTED = [_REPO_ROOT / "README.md", *sorted((_REPO_ROOT / "docs" / "guides").rglob("*.md"))]

#: A pip or pipx command line (``python -m pip``, ``py -3.13 -m pipx`` and the like included).
_PIP_COMMAND = re.compile(r"\bpipx?\b.*\b(install|upgrade)\b")
#: The command installs the ``charter`` extra, so it resolves ``openkitty-charter-client``.
_CHARTER_EXTRA = re.compile(r"\[[^\]]*\bcharter\b[^\]]*\]|openkitty-charter-client")


def _commands(text: str) -> list[tuple[int, str]]:
    """``(first line number, command)`` per logical line: a line ending in ``\\`` continues on the next."""
    commands: list[tuple[int, str]] = []
    pending: list[str] = []
    start = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if not pending:
            start = number
        stripped = line.rstrip()
        if stripped.endswith("\\"):
            pending.append(stripped[:-1].strip())
            continue
        commands.append((start, " ".join([*pending, line.strip()])))
        pending = []
    if pending:
        commands.append((start, " ".join(pending)))
    return commands


def _exposed_in(text: str) -> list[tuple[int, str]]:
    return [
        (number, command)
        for number, command in _commands(text)
        if _PIP_COMMAND.search(command) and _CHARTER_EXTRA.search(command) and "--extra-index-url" in command
    ]


def _exposed_routes() -> list[str]:
    return [f"{page.relative_to(_REPO_ROOT)}:{number}: {command}" for page in _DOCUMENTED for number, command in _exposed_in(page.read_text(encoding="utf-8"))]


def test_the_oracle_reads_a_command_continued_over_several_lines() -> None:
    # A shell command split with backslash continuations is one command: the extra and the index flag may sit on different lines.
    text = '```bash\npip install --pre \\\n  --extra-index-url https://example.invalid/simple/ \\\n  "spec-kitty-cli[charter]"\n```\n'

    assert [number for number, _command in _exposed_in(text)] == [2]
    assert _exposed_in('pip install --pre --index-url https://example.invalid/simple/ \\\n  "spec-kitty-cli[charter]"\n') == []


def test_documented_pip_route_for_the_charter_extra_cannot_fall_back_to_pypi() -> None:
    assert _DOCUMENTED[0].is_file() and len(_DOCUMENTED) > 1, "fixture: README.md and docs/guides/ are present"

    exposed = _exposed_routes()

    assert not exposed, (
        "#8386: these documented pip/pipx routes install the `charter` extra (openkitty-charter-client, a name "
        "with no owner on PyPI) with `--extra-index-url`, which merges PyPI with the release index at equal priority, "
        "so a squatted PyPI upload of the same name and version could be installed:\n" + "\n".join(exposed)
    )
