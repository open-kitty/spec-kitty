"""The one claim-sidecar builder (#5781)."""

from __future__ import annotations

import pytest

from specify_cli.status import claim_policy_metadata

pytestmark = pytest.mark.fast


def test_claim_sidecar_without_a_shell_records_only_the_agent() -> None:
    assert claim_policy_metadata(None, "claude") == {"agent": "claude", "implementer": "claude"}


def test_claim_sidecar_merges_extra_under_the_claim_keys() -> None:
    sidecar = claim_policy_metadata(None, "claude", extra={"orchestrator_id": "orch", "agent": "spoof", "implementer": "spoof", "shell_pid": 1})

    assert sidecar == {"orchestrator_id": "orch", "agent": "claude", "implementer": "claude"}


def test_claim_sidecar_with_a_shell_keeps_the_host_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    import specify_cli.core.process_liveness as liveness

    monkeypatch.setattr(liveness, "capture_creation_time_baseline", lambda pid: "2026-11-20T00:00:00+00:00")

    assert claim_policy_metadata(42, "claude") == {"shell_pid": 42, "shell_pid_created_at": "2026-11-20T00:00:00+00:00", "agent": "claude", "implementer": "claude"}
