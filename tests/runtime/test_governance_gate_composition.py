"""``next`` asks the governance provider before a composed step leaves anything behind.

On a step that goes through composition (the built-in ``software-dev`` actions),
``next`` records the completed action's invocations and then advances the run. A
refusal for the step it would issue must come before both: the refused ``next``
leaves the working tree and the run exactly as they were. Real engine, real
composition; only the provider's answer is stood in.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from runtime.next.decision import DecisionKind
from runtime.next.runtime_bridge import decide_next_via_runtime
from specify_cli.core import governance_provider as gp
from tests.runtime._next_mission_scaffold import advance_to_step, scaffold_software_dev

pytestmark = pytest.mark.fast

_SLUG = "042-governed-composition"


def _tree(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            path = Path(dirpath) / name
            files[str(path.relative_to(root))] = path.read_bytes()
    return files


@pytest.fixture
def governed_mission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    scaffold_software_dev(tmp_path, _SLUG, with_spec=True)
    advance_to_step(tmp_path, _SLUG, "software-dev", "specify")
    monkeypatch.setattr(gp, "provider_state", lambda _root: gp.Established(pointer=None))
    return tmp_path


def test_a_refusal_for_the_next_step_leaves_nothing_behind(governed_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[tuple[str | None, str | None]] = []

    def _refuse(_root: Path, *, mission_type: str | None, action: str | None, operation: str, outcome: str = gp.NOTHING_CHANGED) -> gp.Guidance:
        asked.append((mission_type, action))
        raise gp.GovernanceRefusal("CHARTER_REFUSED", f"Charter refused {operation}. {outcome}")

    monkeypatch.setattr(gp, "preflight", _refuse)
    before = _tree(governed_mission)

    decision = decide_next_via_runtime("codex", _SLUG, "success", governed_mission)

    assert decision.kind == DecisionKind.blocked
    assert decision.error_code == "CHARTER_REFUSED"
    assert asked == [("software-dev", "plan")]
    after = _tree(governed_mission)
    assert sorted(set(after) ^ set(before)) == []
    assert [path for path in before if before[path] != after[path]] == []


def test_without_a_refusal_the_composed_step_is_recorded_and_the_run_advances(governed_mission: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gp, "preflight", lambda _root, **_kw: gp.NothingApplies(activation="proj", revision="sha256:r", governance_fingerprint="sha256:f"))
    before = _tree(governed_mission)

    decision = decide_next_via_runtime("codex", _SLUG, "success", governed_mission)

    assert decision.kind != DecisionKind.blocked, decision.reason
    assert decision.step_id == "plan"
    assert _tree(governed_mission) != before
