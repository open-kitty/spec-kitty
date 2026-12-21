"""A typed Mission Type that nothing defines surfaces visibly (#3831-adjacent).

The org-pack, override, legacy and packaged resolution chain these regression
tests once covered (#3831, #4088) is gone: Core defines no Mission Type and a
Mission runs only from the definition recorded in it at create (FR-003). What
remains is the visible failure for a type nothing supplies.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from specify_cli.mission import MissionNotFoundError, get_mission_for_feature

pytestmark = [pytest.mark.regression]


class TestTypedUnknownMissionTypeSurfacesVisibly:
    """T022 (FR-007/SC-003): a typed-but-unregistered mission type must raise."""

    def test_typed_unknown_mission_type_raises_not_found(self, tmp_path: Path) -> None:
        """A ``mission_type`` that matches neither a ``mission.yaml`` at any
        resolver tier nor a registered org mission type must surface a
        visible ``MissionNotFoundError`` -- never a silent warn-and-
        substitute to software-dev (the pre-fix #3831-adjacent defect on
        this same code path).
        """
        import json

        kittify_dir = tmp_path / ".kittify"
        kittify_dir.mkdir()
        feature_dir = tmp_path / "kitty-specs" / "001-typed-unknown"
        feature_dir.mkdir(parents=True)
        (feature_dir / "meta.json").write_text(json.dumps({"mission_type": "totally-unregistered-type"}))

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with pytest.raises(MissionNotFoundError, match="totally-unregistered-type"):
                get_mission_for_feature(feature_dir)

        assert not caught, f"unexpected warning(s) for a typed-unknown mission type: {[str(w.message) for w in caught]}"
