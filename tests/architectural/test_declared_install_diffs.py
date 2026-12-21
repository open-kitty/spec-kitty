"""The declared install differences are well formed, and the comparison catches what they do not declare (T023).

``declared_diffs.json`` says which files of the base install the cut may lose
or edit. These tests check the committed declarations (every reason present;
every ``edited`` reason names the WP, ruling or commit behind the edit) and the
one comparison that judges an install against them
(:func:`tests._support.install_diff.compare`), including its negative controls:
an undeclared edit and an undeclared loss are flagged, a further edit of a
declared-edited file (bytes other than the pinned ``expected_sha256``) is flagged,
and an ``edited`` declaration for a file that is identical or absent is itself a
failure.

The comparison of a real install (``init --ai`` claude, codex and opencode from
a wheel built on a fresh clone) runs in the T023 qualification, not here: it
needs a wheel build.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests._support.base_capture import OUTPUTS
from tests._support.install_diff import EDITED, EXPECTED, compare, declaration_problems

pytestmark = [pytest.mark.architectural, pytest.mark.fast]

_REPO = Path(__file__).resolve().parents[2]


def _committed(key: str) -> dict[str, object]:
    payload = json.loads((_REPO / OUTPUTS[key]).read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def test_committed_declarations_are_well_formed() -> None:
    diffs = _committed("declared_diffs")["diffs"]
    assert isinstance(diffs, list)
    assert declaration_problems(diffs) == []
    assert any(entry["kind"] == EDITED for entry in diffs), "the edits the cut made are declared"


def test_source_checkout_memory_is_not_pinned() -> None:
    agents = _committed("install_hashes")["agents"]
    assert isinstance(agents, dict)
    pinned = [rel for files in agents.values() for rel in files if rel.startswith("project/.kittify/memory/")]
    assert pinned == []


_SHA_X = "0" * 64
_PIN_X = {EXPECTED: {"claude:project/x": _SHA_X}}


@pytest.mark.parametrize(
    ("entry", "problem"),
    [
        ({"kind": EDITED, "selector": "project/x", "reason": "", "files": ["claude:project/x"], **_PIN_X}, "no reason"),
        ({"kind": EDITED, "selector": "project/x", "reason": "tidied", "files": ["claude:project/x"], **_PIN_X}, "must name"),
        ({"kind": EDITED, "selector": "project/x", "reason": "WP03 abcdef1234", "files": []}, "names no file"),
        ({"kind": EDITED, "selector": "project/x", "reason": "WP03 abcdef1234", "files": ["claude:project/x"]}, "must pin"),
        (
            {"kind": EDITED, "selector": "project/x", "reason": "WP03 abcdef1234", "files": ["claude:project/x", "codex:project/x"], **_PIN_X},
            "exactly the declared files",
        ),
        (
            {"kind": EDITED, "selector": "project/x", "reason": "WP03 abcdef1234", "files": ["claude:project/x"], EXPECTED: {"claude:project/x": "B"}},
            "not a sha256",
        ),
        ({"kind": "changed", "selector": "project/x", "reason": "WP03", "files": ["claude:project/x"]}, "unknown kind"),
    ],
)
def test_a_malformed_declaration_is_reported(entry: dict[str, object], problem: str) -> None:
    problems = declaration_problems([entry])
    assert len(problems) == 1
    assert problem in problems[0]


_GOLDEN = {"project/kept": "a", "project/edited": "b", "project/lost": "c"}
_EDIT = {
    "kind": EDITED,
    "selector": "project/edited",
    "reason": "WP03 abcdef1234",
    "files": ["claude:project/edited"],
    EXPECTED: {"claude:project/edited": "B"},
}
_LOSS = {"kind": "ended", "selector": "project/lost", "reason": "removed with its package", "files": ["claude:project/lost"]}


def test_declared_edit_and_loss_pass() -> None:
    result = compare("claude", _GOLDEN, {"project/kept": "a", "project/edited": "B"}, [_EDIT, _LOSS])
    assert result.ok
    assert result.identical == 1


def test_an_undeclared_edit_is_flagged() -> None:
    result = compare("claude", _GOLDEN, {"project/kept": "A", "project/edited": "B"}, [_EDIT, _LOSS])
    assert result.undeclared == ("project/kept (changed)",)


def test_a_further_edit_of_a_declared_edited_file_is_flagged() -> None:
    result = compare("claude", _GOLDEN, {"project/kept": "a", "project/edited": "C"}, [_EDIT, _LOSS])
    assert result.undeclared == ("project/edited (changed beyond its declared edit)",)
    assert not result.ok


def test_an_undeclared_loss_is_flagged() -> None:
    result = compare("claude", _GOLDEN, {"project/edited": "B"}, [_EDIT, _LOSS])
    assert result.undeclared == ("project/kept (absent)",)


def test_an_edit_declaration_does_not_excuse_a_loss() -> None:
    result = compare("claude", _GOLDEN, {"project/kept": "a"}, [_EDIT, _LOSS])
    assert result.stale_edits == ("project/edited (no longer installed)",)
    assert not result.ok


def test_an_edit_declaration_for_an_identical_file_is_stale() -> None:
    result = compare("claude", _GOLDEN, {"project/kept": "a", "project/edited": "b"}, [_EDIT, _LOSS])
    assert result.stale_edits == ("project/edited (identical to the base)",)
    assert not result.ok


def test_declarations_are_per_agent() -> None:
    result = compare("codex", _GOLDEN, {"project/kept": "a", "project/edited": "B"}, [_EDIT, _LOSS])
    assert set(result.undeclared) == {"project/edited (changed)", "project/lost (absent)"}
