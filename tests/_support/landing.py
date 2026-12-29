"""The incorporation a fixture passes to take a ``land``-carrying edge, as ``consolidate`` would (#8538)."""

from __future__ import annotations

from specify_cli.status import Incorporation

#: Stands in for a consolidation's landing; it names no real commit.
LANDED = Incorporation(consolidation_id="fixture-consolidation", content_revision="0" * 40, target="main")
