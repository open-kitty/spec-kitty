"""Core's row decoders refuse the scalars the Events contract does not type.

``StatusEvent.from_dict`` and ``InnerStateChanged.from_dict`` refuse (operator rulings
2026-11-29 and 2026-12-01; read side spec-kitty-events #328, "Read side follows"):

* a JSON float in a transition's ``event_id``, ``wp_id`` or ``at``, or in an
  annotation's ``wp_id`` or ``at``;
* a ``wp_id`` that is not a string, on a transition or an annotation;
* a ``delta.release_runtime_claim`` that is neither a boolean nor ``null``.

Every row the read service serves is decoded through these two.
"""

from __future__ import annotations

from typing import Any

import pytest

from specify_cli.status.models import InnerStateChanged, StatusEvent

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_SLUG = "reader-contract-typed-scalars"


def _transition(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "actor": "claude",
        "at": "2026-12-01T10:00:00+00:00",
        "event_id": "01KXTRANS0000000000000000A",
        "evidence": None,
        "execution_mode": "worktree",
        "force": False,
        "from_lane": "planned",
        "mission_slug": _SLUG,
        "reason": None,
        "review_ref": None,
        "to_lane": "claimed",
        "wp_id": "WP01",
    }
    row.update(overrides)
    return row


def _annotation(delta: dict[str, Any] | None = None, /, **overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "actor": "claude",
        "at": "2026-12-01T10:01:00+00:00",
        "delta": delta if delta is not None else {"note": "x"},
        "event_id": "01KXANN0T0000000000000000A",
        "kind": "annotation",
        "wp_id": "WP01",
    }
    row.update(overrides)
    return row


@pytest.mark.parametrize(("flag", "released"), [(True, True), (False, False), (None, False)])
def test_well_formed_rows_still_read(flag: bool | None, released: bool) -> None:
    """Contract-typed rows decode unchanged, including both release-flag spellings that are not a release."""
    assert StatusEvent.from_dict(_transition()).wp_id == "WP01"

    annotation = InnerStateChanged.from_dict(_annotation({"release_runtime_claim": flag}))
    assert annotation.wp_id == "WP01"
    assert annotation.delta.release_runtime_claim is released


@pytest.mark.parametrize("field", ["event_id", "wp_id", "at"])
def test_float_scalar_in_a_transition_is_refused(field: str) -> None:
    row = _transition(**{field: 1e16})

    with pytest.raises((TypeError, ValueError), match=rf"StatusEvent\.{field} must not be a JSON float"):
        StatusEvent.from_dict(row)


@pytest.mark.parametrize("field", ["wp_id", "at"])
def test_float_scalar_in_an_annotation_is_refused(field: str) -> None:
    row = _annotation(**{field: 1e-05})

    with pytest.raises((TypeError, ValueError), match=rf"InnerStateChanged\.{field} must not be a JSON float"):
        InnerStateChanged.from_dict(row)


@pytest.mark.parametrize("wp_id", [1, True, None, ["WP01"], {"id": "WP01"}], ids=["int", "bool", "null", "list", "object"])
def test_non_string_wp_id_in_a_transition_is_refused(wp_id: Any) -> None:
    row = _transition(wp_id=wp_id)

    with pytest.raises((TypeError, ValueError), match=r"StatusEvent\.wp_id must be a string"):
        StatusEvent.from_dict(row)


@pytest.mark.parametrize("wp_id", [1, True, None, ["WP01"]], ids=["int", "bool", "null", "list"])
def test_non_string_wp_id_in_an_annotation_is_refused(wp_id: Any) -> None:
    """Before, an annotation's ``wp_id`` was ``str()``-coerced, so ``1`` keyed a work package ``'1'``."""
    row = _annotation(wp_id=wp_id)

    with pytest.raises((TypeError, ValueError), match=r"InnerStateChanged\.wp_id must be a string"):
        InnerStateChanged.from_dict(row)


@pytest.mark.parametrize("flag", [1, "yes", 0, ""], ids=["one", "yes", "zero", "empty"])
def test_non_boolean_release_runtime_claim_is_refused(flag: Any) -> None:
    """Before, the flag was read with ``bool()``: ``1``/``"yes"`` released the claim, ``0``/``""`` did not."""
    row = _annotation({"release_runtime_claim": flag})

    with pytest.raises((TypeError, ValueError), match=r"release_runtime_claim must be a boolean"):
        InnerStateChanged.from_dict(row)
