"""Architectural invariants for the InnerStateChanged annotation (WP01 / FR-001).

Pins the "annotation is never a lane transition" contract:
- recording an ``InnerStateChanged`` never changes ``lane`` / ``force_count``
  in the served status;
- ``is_non_lane_event`` surfaces an annotation (never skip-and-drops it), even
  one bearing a stray ``event_type`` key;
- a served annotation is read as an annotation, never as a lane transition;
- the sanctioned ``annotate()`` seam neither imports nor references
  ``validate_transition`` (it adds zero FSM edges, C-004).

The final test mutation-checks the invariant so it is provably non-vacuous.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from pathlib import Path

import pytest

from specify_cli.status import wp_state as wp_state_mod
from specify_cli.status.models import (
    InnerStateChanged,
    Lane,
    StatusEvent,
)
from specify_cli.status.reducer import materialize_snapshot
from specify_cli.status.store import (
    is_non_lane_event,
    read_event_stream,
)
from tests._support.status_seed import seed_status_events

pytestmark = pytest.mark.architectural


def _ulid(suffix: str) -> str:
    return ("01KX" + suffix).ljust(26, "0")[:26]


def _transition(event_id: str, from_lane: str, to_lane: str, at: str) -> StatusEvent:
    return StatusEvent(
        event_id=event_id,
        mission_slug="001-mission",
        wp_id="WP01",
        from_lane=Lane(from_lane),
        to_lane=Lane(to_lane),
        at=at,
        actor="alice",
        force=False,
        execution_mode="worktree",
    )


def _annotation_dict(event_id: str = _ulid("A01")) -> dict:
    return {
        "event_id": event_id,
        "kind": "annotation",
        "wp_id": "WP01",
        "at": "2026-01-01T00:01:00Z",
        "actor": "alice",
        "delta": {"shell_pid": 4242},
    }


def _mission_with_an_annotation(tmp_path: Path) -> Path:
    feature_dir = tmp_path / "001-mission"
    feature_dir.mkdir()
    move = _transition(_ulid("T01"), "genesis", "planned", "2026-01-01T00:00:00+00:00")
    seed_status_events(feature_dir, [move, InnerStateChanged.from_dict(_annotation_dict())])
    return feature_dir


@pytest.mark.usefixtures("real_events")
def test_annotation_never_changes_lane_or_force_count(tmp_path: Path) -> None:
    """The annotation writes its own slot of the served status and leaves the lane state alone."""
    state = materialize_snapshot(_mission_with_an_annotation(tmp_path)).work_packages["WP01"]

    assert (state["lane"], state["force_count"], state["shell_pid"]) == ("planned", 0, 4242)


def test_is_non_lane_event_surfaces_annotation_even_with_event_type() -> None:
    """An annotation is surfaced (not skipped) — and stays surfaced even if the
    envelope ever grows a stray ``event_type`` key."""
    assert is_non_lane_event(_annotation_dict()) is False

    with_event_type = {**_annotation_dict(), "event_type": "SomethingElse"}
    assert is_non_lane_event(with_event_type) is False

    # A genuine lane transition and a retrospective event classify as before.
    transition_dict = _transition(_ulid("T01"), "genesis", "planned", "2026-01-01T00:00:00Z").to_dict()
    assert is_non_lane_event(transition_dict) is False
    assert is_non_lane_event({"event_type": "DecisionPointOpened"}) is True
    assert is_non_lane_event({"event_name": "retrospective.requested"}) is True


@pytest.mark.usefixtures("real_events")
def test_served_annotation_is_never_read_as_a_transition(tmp_path: Path) -> None:
    stream = read_event_stream(_mission_with_an_annotation(tmp_path))

    assert [(row.wp_id, row.to_lane) for row in stream.transitions] == [("WP01", Lane.PLANNED)]
    assert [(row.wp_id, row.delta.shell_pid) for row in stream.annotations] == [("WP01", 4242)]


def _referenced_names(source: str) -> set[str]:
    """Return every identifier referenced in *source* as code (Name ids +
    Attribute attrs), excluding docstrings/comments/string literals."""
    tree = ast.parse(textwrap.dedent(source))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    return names


def test_annotate_seam_does_not_reference_validate_transition() -> None:
    """The sanctioned annotate() seam adds zero FSM edges: it neither imports
    nor references validate_transition in CODE (C-004). Prose mentions in the
    docstring are fine — the AST scan ignores string literals."""
    assert "validate_transition" not in _referenced_names(inspect.getsource(wp_state_mod.annotate))

    # The FSM-free discipline holds at module scope too: wp_state never imports
    # validate_transition into its namespace.
    assert not hasattr(wp_state_mod, "validate_transition")

    module_tree = ast.parse(inspect.getsource(wp_state_mod))
    imported: set[str] = set()
    for node in ast.walk(module_tree):
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            imported.update(alias.asname or alias.name for alias in node.names)
    assert "validate_transition" not in imported


def test_invariant_is_non_vacuous_naive_transition_fold_would_fail() -> None:
    """Mutation check: a naive reducer that folded an annotation dict as a lane
    transition would KeyError on the missing from_lane/to_lane — proving the
    invariant (annotations are never lane transitions) is real, not vacuous."""
    annotation_dict = _annotation_dict()

    with pytest.raises(KeyError):
        # This is exactly the failure the distinct annotation decode path avoids.
        StatusEvent.from_dict(annotation_dict)

    # And the sanctioned path decodes it cleanly instead.
    decoded = InnerStateChanged.from_dict(annotation_dict)
    assert isinstance(decoded, InnerStateChanged)
    assert decoded.delta.shell_pid == 4242
