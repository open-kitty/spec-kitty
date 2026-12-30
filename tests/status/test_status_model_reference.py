"""The status reference states the gated rewind family (#6955, #6514).

Docs rot silently. These are grep-level pins on the published reference page: if a
future edit drops the gated rewinds or the writer table, this fails.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests._support.mission_definition import foundation_lifecycle

pytestmark = pytest.mark.fast

_PAGE = Path(__file__).resolve().parents[2] / "docs" / "architecture" / "status-model.md"


@pytest.fixture(scope="module")
def page() -> str:
    return _PAGE.read_text(encoding="utf-8")


def test_the_page_names_the_gated_family(page: str) -> None:
    """Every gated edge's ``from -> to`` spelling is on the page, read off the authority.

    Read off the foundation lifecycle's ``review-ref`` guards, which the page describes.
    """
    assert "Forced rewinds out of review" in page
    lifecycle = foundation_lifecycle()
    gated = [edge for edge in lifecycle.edges if lifecycle.work.cites_review(*edge)]
    assert gated
    for from_lane, to_lane in gated:
        spelling = f"`{from_lane} -> {to_lane}`"
        assert spelling in page, f"{spelling} missing from the reference page"


def test_the_page_states_which_each_writer_supplies(page: str) -> None:
    """Every write door is named with the pointer it records."""
    for writer in (
        "spec-kitty agent status emit --to in_progress",
        "spec-kitty agent tasks move-task --to in_progress",
        "spec-kitty agent action implement",
    ):
        assert writer in page, writer
