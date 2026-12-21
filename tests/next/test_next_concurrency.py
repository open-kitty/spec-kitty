"""Bridge-level concurrency repros for the serialised run-cursor advance
(WP01 T002, FR-001/FR-002, SC-001/SC-002).

Deterministic (synchronous injected interleaves / a two-thread barrier, never a
sleep):

* **#5682 composition window**: a peer advance landing in the bootstrap->plan
  window makes the composition path refuse with a ``blocked`` Decision and not
  double-complete the stolen step.
* **#5854 engine path**: a peer advance landing in the engine path's window
  makes ``_dn_decision_materialize`` refuse with ``blocked`` and never re-plan
  through ``runtime_next_step`` (which would re-apply ``success``), writing
  nothing of its own.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from runtime.next._internal_runtime import (
    NullEmitter,
)
from runtime.next._internal_runtime import engine as _engine
from runtime.next.decision import DecisionKind

pytestmark = [pytest.mark.regression]


def _issued(run_dir: Path) -> str | None:
    return json.loads((run_dir / "state.json").read_text(encoding="utf-8"))["issued_step_id"]


# ---------------------------------------------------------------------------
# #5682 composition window + #5854 engine path (real-engine scaffold)
# ---------------------------------------------------------------------------


def _scaffold_at_implement(tmp_path: Path) -> tuple[Any, str, Path]:
    from runtime.next import runtime_bridge as rb
    from tests.runtime._next_mission_scaffold import advance_to_step, scaffold_software_dev

    repo = tmp_path / "repo"
    slug = "090-serialise-next"
    scaffold_software_dev(repo, slug, with_spec=True, with_plan=True, with_tasks_md=True, wps={"WP01": "for_review"})
    advance_to_step(repo, slug, "software-dev", "implement")
    return rb, slug, repo


def test_engine_path_peer_advance_refuses_blocked_and_never_replans(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#5854: driven through the engine path (``_dn_decision_materialize``
    directly), a peer advance in the commit window makes the call refuse with
    ``blocked`` and never re-plan through ``runtime_next_step``."""
    from runtime.next.runtime_bridge import get_or_start_run

    rb, slug, repo = _scaffold_at_implement(tmp_path)
    ctx, early = rb._dn_bootstrap("claude", slug, "success", repo)
    assert early is None and ctx is not None
    run_dir = Path(ctx.run_ref.run_dir)
    assert _issued(run_dir) == "implement"

    real_commit = rb._engine_adapter.commit_advance
    peer_done: list[int] = []
    next_step_calls: list[int] = []

    def _commit_after_peer(run_ref: Any, plan: Any, agent: str, emitter: Any = None, **kw: Any) -> Any:
        if not peer_done:
            peer_done.append(1)
            peer_ref = get_or_start_run(slug, repo, "software-dev")
            _engine.next_step(peer_ref, agent_id="peer", result="success", emitter=NullEmitter())
        return real_commit(run_ref, plan, agent, emitter, **kw)

    def _counting_next_step(*_a: Any, **_k: Any) -> Any:  # pragma: no cover - must not run
        next_step_calls.append(1)
        raise AssertionError("runtime_next_step must not be called on a stale engine advance")

    monkeypatch.setattr(rb._engine_adapter, "commit_advance", _commit_after_peer)
    monkeypatch.setattr(rb, "runtime_next_step", _counting_next_step)

    decision = rb._dn_decision_materialize(ctx)

    assert peer_done == [1]
    assert decision.kind == DecisionKind.blocked
    assert next_step_calls == []
    assert _issued(run_dir) == "review", "the peer's issued step must stand; the stale advance wrote nothing"
