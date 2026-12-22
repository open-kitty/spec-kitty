"""Red-first reproduction of OPEN P0 #8386: the documented pip route for the ``charter`` extra can resolve a squatted PyPI package.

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

Marked ``p0_repro`` (ADR 2026-07-17-1): held out of every per-PR lane and run only
in the nightly ``p0-repro`` job. Run it locally with
``SPEC_KITTY_RUN_P0_REPRO=1 uv run --frozen pytest tests/docs/test_p0_repro_8386_charter_pip_route.py -q``.
The fix PR removes the marker.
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


def _exposed_routes() -> list[str]:
    hits: list[str] = []
    for page in _DOCUMENTED:
        for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), start=1):
            if _PIP_COMMAND.search(line) and _CHARTER_EXTRA.search(line) and "--extra-index-url" in line:
                hits.append(f"{page.relative_to(_REPO_ROOT)}:{number}: {line.strip()}")
    return hits


@pytest.mark.p0_repro(issue=8386)
def test_documented_pip_route_for_the_charter_extra_cannot_fall_back_to_pypi() -> None:
    assert _DOCUMENTED[0].is_file() and len(_DOCUMENTED) > 1, "fixture: README.md and docs/guides/ are present"

    exposed = _exposed_routes()

    assert not exposed, (
        "P0 #8386: these documented pip/pipx routes install the `charter` extra (openkitty-charter-client, a name "
        "with no owner on PyPI) with `--extra-index-url`, which merges PyPI with the release index at equal priority, "
        "so a squatted PyPI upload of the same name and version could be installed:\n" + "\n".join(exposed)
    )
