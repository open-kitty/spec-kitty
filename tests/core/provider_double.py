"""A contract double for an established governance provider (Charter).

It stands in at the provider seam of ``specify_cli.core.governance_provider``:
the step-scoped consultation (``_ask``) and the profile read (``_read_profile``),
the two places Core's Charter client answers. Everything above the seam -- the
pointer, the deadline, the one-consultation-per-operation rule, refusal and
rendering -- is production code, so a test through the CLI exercises it.

The double answers, refuses, reports itself unavailable, or hangs until
released, per question, and counts every question it was asked. It serves only
reads the Charter contract serves (``get_effective_action_context`` /
``get_effective_consultation_context`` for a consultation,
``get_effective_agent_profile`` for a profile), mapped as Core maps them.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from specify_cli.core import governance_provider as gp

ACTIVATION = "proj"
REVISION = "r1"
FINGERPRINT = "fp-1"

#: A question as Core asks it: ``(mission_type, action)``; both ``None`` is the project question.
Question = tuple[str | None, str | None]
Responder = Callable[[gp.Established, Question], gp.Guidance]


def establish(project_root: Path, **extra: object) -> None:
    """Write the tracked pointer that makes ``project_root`` governed (First Contact's file)."""
    path = project_root / gp.POINTER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"activation_id": ACTIVATION, "revision": REVISION, "arrangement": "prepared", **extra}), encoding="utf-8")


def answers(text: str) -> Responder:
    return lambda state, _q: gp.Answered(state.activation, REVISION, FINGERPRINT, text)


def refuses(code: str = "CHARTER_REFUSED", detail: str = "not in force") -> Responder:
    return lambda state, _q: gp.ProviderRefused(state.activation, code, detail)


def unavailable(code: gp.UnavailableCode = gp.UnavailableCode.NO_ANSWER) -> Responder:
    return lambda state, _q: gp.Unavailable(state.activation, code, "the double does not answer", state.on_unavailable)


@dataclass
class ProviderDouble:
    """The provider seam, answering through ``responder`` and counting what it was asked."""

    responder: Responder
    profiles: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    profile_responder: Callable[[gp.Established, str], gp.ProfileRead] | None = None
    questions: list[Question] = field(default_factory=list)
    profile_reads: list[str] = field(default_factory=list)
    hang: bool = False
    released: threading.Event = field(default_factory=threading.Event)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> ProviderDouble:
        monkeypatch.setattr(gp, "_ask", self._ask)
        monkeypatch.setattr(gp, "_read_profile", self._read_profile)
        return self

    def release(self) -> None:
        self.released.set()

    def _wait_if_hanging(self) -> None:
        if self.hang:
            self.released.wait(timeout=60)

    def _ask(self, state: gp.Established, *, mission_type: str | None, action: str | None) -> gp.Guidance:
        self.questions.append((mission_type, action))
        self._wait_if_hanging()
        return self.responder(state, (mission_type, action))

    def _read_profile(self, state: gp.Established, profile_id: str) -> gp.ProfileRead:
        self.profile_reads.append(profile_id)
        self._wait_if_hanging()
        if self.profile_responder is not None:
            return self.profile_responder(state, profile_id)
        served = self.profiles.get(profile_id)
        if served is None:
            # Charter answers an id not in force with a 404 Problem; Core maps a 4xx to a refusal.
            return gp.ProviderRefused(state.activation, "CHARTER_ARTIFACT_NOT_FOUND", f"agent_profile {profile_id!r} is not in force")
        return gp.ProfileAnswered(state.activation, REVISION, FINGERPRINT, profile_id, dict(served))
