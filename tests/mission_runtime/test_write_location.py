"""Value-object tests for the write-location accessor (mission coord-artifact-single-home-01M3V4BE, WP03 T012).

``WriteLocation`` / ``Establishment`` are used through the
``mission_runtime`` package root (MR-1/MR-2). The submodule is imported so
the module stays reachable to the source-reachability guard.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

import mission_runtime.write_location
from mission_runtime import Establishment, TopologySurface, WriteLocation


class TestEstablishment:
    def test_members(self) -> None:
        assert {member.value for member in Establishment} == {
            "none",
            "worktree_materialized",
            "restored_from_branch",
        }

    def test_does_not_collide_with_coord_state_materialized_by_name(self) -> None:
        """Binding correction: avoid the ``Establishment.MATERIALIZED`` vs
        ``CoordState.MATERIALIZED`` name collision."""
        assert not hasattr(Establishment, "MATERIALIZED")
        assert Establishment.WORKTREE_MATERIALIZED.value == "worktree_materialized"


class TestWriteLocation:
    def test_frozen(self) -> None:
        location = WriteLocation(
            path=Path("/worktrees/fixture/a"),
            surface_root=Path("/worktrees/fixture"),
            surface=TopologySurface.PRIMARY,
            coord_state_before=None,
            establishment=Establishment.NONE,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            location.path = Path("/worktrees/fixture/b")  # type: ignore[misc]

    def test_checkout_root_field_exists_and_is_kw_only(self) -> None:
        fields = {f.name for f in dataclasses.fields(WriteLocation)}
        assert "surface_root" in fields
        location = WriteLocation(
            path=Path("/worktrees/demo-coord/kitty-specs/demo-01ABCDEF"),
            surface_root=Path("/worktrees/demo-coord"),
            surface=TopologySurface.COORD,
            coord_state_before=None,
            establishment=Establishment.WORKTREE_MATERIALIZED,
        )
        assert location.surface_root == Path("/worktrees/demo-coord")
        assert WriteLocation is mission_runtime.write_location.WriteLocation

    def test_surface_is_the_topology_surface_enum_not_a_literal_string(self) -> None:
        """Binding correction: prefer ``TopologySurface`` over ``Literal`` strings."""
        location = WriteLocation(
            path=Path("/worktrees/fixture/a"),
            surface_root=Path("/worktrees/fixture"),
            surface=TopologySurface.COORD,
            coord_state_before=None,
            establishment=Establishment.NONE,
        )
        assert isinstance(location.surface, TopologySurface)
        assert location.surface is TopologySurface.COORD
