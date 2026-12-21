"""Consumer-census routing gate (#6173, mission derived-consumer-census-01M4V5P5).

The durable replacement for hand-maintaining the CI fan-out: it reds when a
historical #6166 consumer is no longer routed to its test module under the current
router + registry, instead of letting the gap reach ``main``. It reads the committed
census (``.github/ci-consumer-census.json``), the single durable map of which test
module consumes which fan-out ``src/**`` path, built by
``scripts/ci/consumer_census.py``.

The guarantee, red-first (ADR 2026-07-17-1 / charter C-011):

* **The historical pin** — ``cli/commands/lifecycle.py → agent`` is reproduced: the
  census records it, and ``select_modules`` selects the module. The pin is proven
  red against a router with its routing glob stripped.

The pack-domain half of this gate (every recorded ``packs/built-in/missions/**``
consumer routable, the two runtime pack pins, the planted-pack-consumer probe and the
pin-lockfile re-key of #6480) was retired with the pack tree (mission
core-consumes-only-01MA3P9W, FR-002): core no longer ships, pins or reads packs, so
no diff can change pack content a test consumes. The retirements are recorded in
tests/architectural/data/removed_tests.json.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ci.consumer_census import load_census
from scripts.ci.gate_selection import (
    DEFAULT_ROUTER_PATH,
    GROUP_MODULE_FANOUT,
    Router,
    load_router,
    select_modules,
)

pytestmark = pytest.mark.architectural

_REPO_ROOT = Path(__file__).resolve().parents[2]

# The #6166 historical pin: (module, consumed path, the router glob line whose removal
# must red the pin).
_MODULE = "agent"
_PATH = "src/specify_cli/cli/commands/lifecycle.py"
_GLOB_LINE = "              - '**/specify_cli/cli/commands/lifecycle.py'\n"


@pytest.fixture(scope="module")
def census() -> dict[str, object]:
    return load_census()


@pytest.fixture(scope="module")
def router() -> Router:
    return load_router()


def test_historical_pin_is_recorded_and_routed(census: dict[str, object], router: Router) -> None:
    """The lifecycle command selects its consumer module (reproduces the #6166 pin),
    and the census records that consumer (so the map agrees with the routing)."""
    assert (_REPO_ROOT / _PATH).is_file(), f"{_PATH} is not on disk: the pin would be vacuous"
    assert _MODULE in GROUP_MODULE_FANOUT["cli_lifecycle"], f"#6166 regression: cli_lifecycle no longer fans out to {_MODULE!r}"
    assert _MODULE in select_modules([_PATH], router=router), f"#6166 regression: {_PATH} no longer selects {_MODULE!r}"
    modules = census["modules"]
    assert isinstance(modules, dict)
    recorded = {entry["path"] for entry in modules.get(_MODULE, {}).get("consumes", [])}
    assert _PATH in recorded, f"census does not record {_MODULE!r} consuming {_PATH}; recorded={sorted(recorded)}"


def test_pin_is_red_without_its_routing_glob(tmp_path: Path) -> None:
    """Red-first provenance: stripping the pin's routing glob from the router makes
    ``select_modules`` stop selecting the module — proving the glob is load-bearing
    and the pin is non-vacuous (the #6161 pre-fix state)."""
    text = DEFAULT_ROUTER_PATH.read_text(encoding="utf-8")
    assert _GLOB_LINE in text, f"router glob line not found verbatim (update the pin): {_GLOB_LINE!r}"
    router_copy = tmp_path / "ci-router.yml"
    router_copy.write_text(text.replace(_GLOB_LINE, ""), encoding="utf-8")
    stripped = load_router(router_copy)
    assert _MODULE not in select_modules([_PATH], router=stripped), f"stripping {_GLOB_LINE!r} did not drop {_MODULE!r} from the selection — the pin is vacuous"
