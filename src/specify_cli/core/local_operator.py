"""Who is acting from this machine: the one place Core answers it (#7907).

Records such as ``MissionCreated`` are permanent and can be shared, so Core never works a
person's name out: not from git (``user.name``, ``user.email``), the host or the operating
system account. A person who wants to be named says so in ``SPEC_KITTY_OPERATOR``, usually
once, in a ``.kitty.env`` file (``bootstrap.env_file``) that is their own and not committed.
Everybody else is recorded as ``operator`` (Operator ruling, 1 January 2027).

The name is what the person states. It proves nothing and gives no authority. It is also not
the identity a work package is claimed or reviewed under (``--agent``): the stand-ins used
there (``user``, ``implement-command``) tell the review guards that nobody was named.
"""

from __future__ import annotations

import os
import warnings

__all__ = ["NEUTRAL_OPERATOR", "OPERATOR_ENV_VAR", "local_actor", "local_operator", "operator_name_problem", "recognised_agent"]

OPERATOR_ENV_VAR = "SPEC_KITTY_OPERATOR"

#: Recorded when the person gave no name.
NEUTRAL_OPERATOR = "operator"


def operator_name_problem(name: str) -> str | None:
    """Why *name* cannot be recorded as the operator's, or ``None`` when it can."""
    if ":" in name or not " ".join(name.split()).isprintable():
        return f"{OPERATOR_ENV_VAR} is not used: a name cannot hold ':' or unprintable characters. '{NEUTRAL_OPERATOR}' is recorded instead."
    return None


def local_operator() -> str:
    """The name the local operator configured, else ``operator``. Never raises.

    Runs of white space become one space. A name with a ``:`` or an unprintable character is
    not used: ``:`` separates the parts of an agent identity and marks a migration's rows. That
    is a warning and not an error, because a name is needed in the middle of operations (a
    landing, for example) that must not fail over it.
    """
    name = " ".join(os.environ.get(OPERATOR_ENV_VAR, "").split())
    if not name:
        return NEUTRAL_OPERATOR
    problem = operator_name_problem(name)
    if problem:
        warnings.warn(problem, UserWarning, stacklevel=2)
        return NEUTRAL_OPERATOR
    return name


def recognised_agent() -> str | None:
    """The agent harness this command runs in, or ``None`` where none can be recognised."""
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude"
    if os.environ.get("CODEX_CLI"):
        return "codex"
    return None


def local_actor() -> str:
    """The agent harness this command runs in, where it can be recognised, else :func:`local_operator`."""
    return recognised_agent() or local_operator()
