"""Kernel WP-iteration rule."""

from __future__ import annotations

from kernel.mission_runtime_shape import step_ids_declare_wp_iteration


def test_wp_iteration_rule() -> None:
    assert step_ids_declare_wp_iteration(["specify", "plan", "implement", "review"]) is True
    assert step_ids_declare_wp_iteration(["specify", "research", "plan", "review"]) is False
    assert step_ids_declare_wp_iteration([]) is False
