"""Skill allowlist — the consumer-facing skills.

Only skills in ``CONSUMER_SKILLS`` are written to agent shim directories
during ``generate_all_shims()``.

Consumer skills are further sub-classified as either *prompt-driven* or
*CLI-driven*:

- **Prompt-driven** commands (``PROMPT_DRIVEN_COMMANDS``) are handled
  entirely by their full prompt template files.  No thin shim files are
  generated for them.
- **CLI-driven** commands (``CLI_DRIVEN_COMMANDS``) are dispatched through
  canonical ``spec-kitty`` CLI commands and receive thin command files.

The two sets are disjoint and their union equals ``CONSUMER_SKILLS``.
"""

from __future__ import annotations

# Skills that project teams interact with directly via their AI agent's
# slash-command interface.
CONSUMER_SKILLS: frozenset[str] = frozenset(
    {
        "specify",
        "plan",
        "tasks",
        "tasks-outline",
        "tasks-packages",
        "tasks-finalize",
        "implement",
        "review",
        "accept",
        "consolidate",
        "status",
        "analyze",
        "research",
        "charter",
    }
)

# Consumer skills whose workflow is driven entirely by a full prompt
# template file.  No thin shim files are generated for these commands;
# the agent invokes their prompt directly.
PROMPT_DRIVEN_COMMANDS: frozenset[str] = frozenset(
    {
        "specify",
        "plan",
        "tasks",
        "tasks-outline",
        "tasks-packages",
        "analyze",
        "research",
        "charter",
    }
)

# Consumer skills whose workflow is driven by the spec-kitty CLI via a
# thin shim file.  Exactly one shim file is generated per agent for each
# of these commands.
CLI_DRIVEN_COMMANDS: frozenset[str] = frozenset(
    {
        "implement",
        "review",
        "accept",
        "consolidate",
        "status",
        "tasks-finalize",
    }
)

#: The one-line description of each CLI-driven command: the slash-command picker
#: text of its command file and the heading of its command skill.
CLI_COMMAND_DESCRIPTIONS: dict[str, str] = {
    "accept": "Validate an approved mission before merge",
    "consolidate": "Consolidate an accepted mission",
    "implement": "Execute a work package implementation",
    "review": "Review a work package implementation",
    "status": "Show mission and work package status",
    "tasks-finalize": "Finalize a mission's work packages",
}

#: The canonical CLI call of each CLI-driven command, for its command file and its
#: command skill: ``{args}`` stands for the user's arguments, ``{agent}`` for the agent key.
CLI_COMMAND_CALLS: dict[str, str] = {
    "accept": "spec-kitty agent mission accept {args}",
    "consolidate": "spec-kitty consolidate {args}",
    "implement": "spec-kitty agent action implement {args} --agent {agent}",
    "review": "spec-kitty agent action review {args} --agent {agent}",
    "status": "spec-kitty agent tasks status {args}",
    "tasks-finalize": "spec-kitty agent mission finalize-tasks {args}",
}

class CommandRegistryInconsistent(RuntimeError):
    """The command tables below disagree with each other: a programming error in this module."""


def _check_command_tables() -> None:
    """Hold the tables' invariants at import, also under ``python -O`` (which drops ``assert``)."""
    if not set(CLI_COMMAND_DESCRIPTIONS) == set(CLI_COMMAND_CALLS) == CLI_DRIVEN_COMMANDS:
        raise CommandRegistryInconsistent("Every CLI-driven command has exactly one description and one canonical call")
    # The two classification sets cover all consumer skills exactly (no gaps, no overlaps).
    if PROMPT_DRIVEN_COMMANDS | CLI_DRIVEN_COMMANDS != CONSUMER_SKILLS:
        raise CommandRegistryInconsistent("Command classification sets must cover all consumer skills exactly")
    if PROMPT_DRIVEN_COMMANDS & CLI_DRIVEN_COMMANDS:
        raise CommandRegistryInconsistent("PROMPT_DRIVEN_COMMANDS and CLI_DRIVEN_COMMANDS must be disjoint")


_check_command_tables()

#: Consumer commands Core renders nothing for. ``charter`` has no shell: the
#: thin guidance command ``spec-kitty charter context`` is a CLI command, and
#: the charter workflow its old prompt drove left Core with the governance
#: package (Mission core-consumes-only-01MA3P9W, WP09 T034, R-6). The name
#: stays recognised as Spec Kitty's (ownership, legacy names).
UNRENDERED_COMMANDS: frozenset[str] = frozenset({"charter"})

#: The prompt-driven commands Core renders from its own command shells
#: (``specify_cli.assets.commands_root()``, one ``<command>.md`` each). A shell
#: says how to drive Spec Kitty; the step guidance reaches the agent at run time
#: from the Mission's recorded definition (FR-011).
SHELL_COMMANDS: frozenset[str] = PROMPT_DRIVEN_COMMANDS - UNRENDERED_COMMANDS

#: The slash commands Core renders into agent command directories: the
#: CLI-driven shims and the command shells. Every renderer and every health
#: check of the global command directories reads this one set.
RENDERED_SLASH_COMMANDS: frozenset[str] = CLI_DRIVEN_COMMANDS | SHELL_COMMANDS


def is_prompt_driven(skill_name: str) -> bool:
    """Return True if *skill_name* is handled by a full prompt template.

    Prompt-driven commands do not receive thin shim files.  Their
    complete workflow logic is embedded in the prompt template itself.

    Args:
        skill_name: Skill identifier (e.g. ``"specify"``).

    Returns:
        True when the skill appears in :data:`PROMPT_DRIVEN_COMMANDS`.
    """
    return skill_name in PROMPT_DRIVEN_COMMANDS


def is_cli_driven(skill_name: str) -> bool:
    """Return True if *skill_name* is dispatched through the CLI shim path.

    CLI-driven commands receive thin 3-line shim files and are dispatched
    via direct canonical ``spec-kitty`` CLI commands.

    Args:
        skill_name: Skill identifier (e.g. ``"implement"``).

    Returns:
        True when the skill appears in :data:`CLI_DRIVEN_COMMANDS`.
    """
    return skill_name in CLI_DRIVEN_COMMANDS


