"""The ``specify`` invocation the orientation block names (#6475, #6470).

Slash-command agents run ``/spec-kitty.specify``; command-skill agents run the
``spec-kitty-specify`` skill with their own sigil (``$`` in Codex, ``/skill:`` in
Pi, ``/`` elsewhere), as ``command_skill_names.skill_invocation_token`` says.

The block names every form, grouped by token. One text for every harness keeps
the block harness-independent: ``AGENTS.md`` is shared by six writers, and the
frozen orientation-refresh migration (``m_3_2_0rc39``) compares each installed
block with one ``SessionPresenceContent.render()``.

The line names the command-skill roster, so adding or removing an agent changes
it (#2551). A block is still proven Spec Kitty's when its line is what this
renderer produces for *some* roster (:func:`roster_invocation`), so a roster
change needs no new frozen form. :data:`PAST_SPECIFY_INVOCATIONS` keeps the
forms a released build wrote, for lines no roster re-renders (an older token
shape).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

__all__ = ["PAST_SPECIFY_INVOCATIONS", "orientation_invocation", "roster_invocation"]

#: Every invocation line a released build wrote, oldest first. Frozen: never edit
#: an entry, only append one when the line's shape (not just its roster) changes.
PAST_SPECIFY_INVOCATIONS: tuple[str, ...] = (
    # The only form the block carried before #6475 (every harness).
    "`/spec-kitty.specify`",
    # 4.0.0rc9, before ``devin`` joined the roster (#2551).
    "`/spec-kitty.specify` (slash-command agents), `$spec-kitty-specify` (codex), "
    "`/skill:spec-kitty-specify` (pi) or `/spec-kitty-specify` (antigravity, letta, vibe)",
)
_SPECIFY = "specify"
_SLASH_LABEL = "slash-command agents"


_AGENT_GROUP = re.compile(r"\(([a-z][a-z0-9-]*(?:, [a-z][a-z0-9-]*)*)\)")


def orientation_invocation(agents: Iterable[str] | None = None) -> str:
    """Every way to start a full Mission: the slash form, then each skill token with its agents.

    *agents* defaults to today's command-skill roster.
    """
    from specify_cli.skills._agent_roster import SUPPORTED_AGENTS
    from specify_cli.skills.command_skill_names import skill_invocation_token

    roster = SUPPORTED_AGENTS if agents is None else tuple(agents)
    groups: dict[str, list[str]] = {}
    for agent in sorted(set(roster)):
        token: str = skill_invocation_token(agent, _SPECIFY, is_skill_agent=True)
        groups.setdefault(token, []).append(agent)
    slash: str = skill_invocation_token("claude", _SPECIFY, is_skill_agent=False)
    parts = [f"`{slash}` ({_SLASH_LABEL})", *(f"`{token}` ({', '.join(agents)})" for token, agents in sorted(groups.items()))]
    return f"{', '.join(parts[:-1])} or {parts[-1]}"


def roster_invocation(line: str) -> str | None:
    """Return *line* when :func:`orientation_invocation` renders it for some roster, else ``None``.

    The agents are read from the line's parenthesised groups and the line is
    rendered again from them; only an exact match counts, so free text, an
    unsorted group or a wrong sigil is still a hand edit.
    """
    agents = [agent for group in _AGENT_GROUP.finditer(line) for agent in group.group(1).split(", ")]
    if not agents:
        return None
    return line if orientation_invocation(agents) == line else None
