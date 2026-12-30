"""A step transition's asset guard that never ran refuses, whatever ``on_indeterminate`` says.

``next`` judges a guarded step transition with ``runtime_bridge_engine.step_guard_check``. An
asset guard there is *not evaluated* when there is no site to run it in, the Mission's recorded
definition cannot be read, or that definition carries no such guard (or implements it otherwise
than as an asset). The status door refuses that case whatever the guard's ``on_indeterminate``
says (``evaluation._NOT_EVALUATED``); the step path does the same. A guard that did run is judged
by the recorded definition's ``on_indeterminate``, not the frozen template's.

The recorded definition is a stand-in carrying only what the step path reads (``guards``,
``root``), and the runner is replaced, so these tests judge the decision, not guard execution
(``tests/status/guards`` and ``test_asset_guard_moves`` run real guards).
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import specify_cli.status as status_facade
from runtime.next._internal_runtime.schema import PromptTransition, PromptTransitionGuard
from runtime.next.lifecycle_definition import GuardDefinition
from runtime.next.runtime_bridge_engine import StepGuardSite, step_guard_check
from specify_cli.status import AssetVerdict, GuardResult

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_GUARD = "evidence-cited"
_ASSET = "asset:evidence_cited_guard.py"


def _transition(*, on_indeterminate: str | None = "pass", implemented_by: str = _ASSET) -> PromptTransition:
    guard = PromptTransitionGuard(ref=_GUARD, implemented_by=implemented_by, on_indeterminate=on_indeterminate)
    return PromptTransition(to="conclude", event="settle", guards=[guard])


def _site(tmp_path: Path, definition: Any, unreadable: str | None = None) -> StepGuardSite:
    site = StepGuardSite(repo_root=tmp_path, mission_slug="demo")
    site._definition = (definition, unreadable)
    return site


def _recorded(tmp_path: Path, *guards: GuardDefinition) -> Any:
    return SimpleNamespace(guards={guard.id: guard for guard in guards}, root=tmp_path / "mission-type")


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[GuardDefinition]:
    """Replace the asset run with an ``unavailable`` verdict, recording the definition it ran."""
    calls: list[GuardDefinition] = []

    def _run(_entry: Any, guard: GuardDefinition, _inputs: Any, **_kwargs: Any) -> AssetVerdict:
        calls.append(guard)
        return AssetVerdict(GuardResult.INDETERMINATE, cause="guard could not evaluate (exit 2)")

    monkeypatch.setattr(status_facade, "run_asset_guard_on", _run)
    return calls


def _findings(site: StepGuardSite | None, transition: PromptTransition) -> tuple[str, ...]:
    return step_guard_check("claude", site)("decide", "settle", transition).refusals


@pytest.mark.parametrize(
    ("make_site", "cause"),
    [
        (lambda tmp: None, "this caller names no Mission to run it in"),
        (lambda tmp: _site(tmp, None, "the Mission's recorded definition cannot be read (digest mismatch)"), "digest mismatch"),
        (lambda tmp: _site(tmp, _recorded(tmp)), f"the recorded definition carries no guard {_GUARD!r}"),
        (
            lambda tmp: _site(tmp, _recorded(tmp, GuardDefinition(id=_GUARD, implemented_by="builtin:actor-named", on_indeterminate="pass"))),
            "not an asset",
        ),
    ],
    ids=["no-site", "recorded-unreadable-or-tampered", "guard-missing-from-recorded", "recorded-implements-it-otherwise"],
)
def test_an_asset_guard_that_was_not_evaluated_refuses_although_on_indeterminate_is_pass(
    tmp_path: Path, ran: list[GuardDefinition], make_site: Any, cause: str
) -> None:
    findings = _findings(make_site(tmp_path), _transition(on_indeterminate="pass"))

    assert len(findings) == 1
    assert findings[0].startswith("[GUARD_UNAVAILABLE]")
    assert "not evaluated" in findings[0] and cause in findings[0]
    assert ran == []


def test_a_guard_judged_indeterminate_is_judged_by_the_recorded_definition_not_the_template(tmp_path: Path, ran: list[GuardDefinition]) -> None:
    # The frozen template says the guard is another asset whose indeterminate verdict passes; the
    # recorded definition, which is what runs, says an indeterminate verdict blocks.
    recorded = GuardDefinition(id=_GUARD, implemented_by="asset:recorded_guard.py", on_indeterminate="block")
    site = _site(tmp_path, _recorded(tmp_path, recorded))

    findings = _findings(site, _transition(on_indeterminate="pass", implemented_by=_ASSET))

    assert ran == [recorded]
    assert len(findings) == 1 and findings[0].startswith("[GUARD_UNAVAILABLE]")
    assert "could not evaluate (exit 2)" in findings[0]


def test_a_guard_that_ran_indeterminate_still_passes_under_the_recorded_on_indeterminate_pass(tmp_path: Path, ran: list[GuardDefinition]) -> None:
    recorded = GuardDefinition(id=_GUARD, implemented_by=_ASSET, on_indeterminate="pass")
    site = _site(tmp_path, _recorded(tmp_path, recorded))

    assert _findings(site, _transition(on_indeterminate="block")) == ()
    assert ran == [recorded]


def test_a_non_blocking_guard_that_was_not_evaluated_does_not_refuse_as_at_the_status_door(ran: list[GuardDefinition]) -> None:
    transition = PromptTransition(to="conclude", event="settle", guards=[PromptTransitionGuard(ref=_GUARD, implemented_by=_ASSET, blocking=False)])

    assert _findings(None, transition) == ()
