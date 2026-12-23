"""Agent-specific asset rendering helpers."""

from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Mapping


from specify_cli.core.config import AGENT_COMMAND_CONFIG
from specify_cli.agent_upgrade_prompt import prepend_agent_upgrade_check
from specify_cli.template.renderer import render_template_text, rewrite_paths


def _get_cli_version() -> str:
    """Return the current CLI version string."""
    try:
        from importlib.metadata import version

        return str(version("spec-kitty-cli"))
    except Exception:
        from specify_cli import __version__

        return str(__version__)


def _toml_basic_string(value: str) -> str:
    """Return a TOML basic-string literal for a single-line value."""
    return json.dumps(value, ensure_ascii=False)


def render_command_template(
    template_path: Path,
    script_type: str,
    agent_key: str,
    arg_format: str,
    extension: str,
    *,
    repo_root: Path | None = None,
    version: str | None = None,
) -> str:
    """Render a single command template for an agent.

    SPDD block substitution has ended (research R-11): the template text is
    rendered as authored, with no conditional fragment processing. ``repo_root``
    is accepted for callers' compatibility and no longer read.

    ``version`` pins the ``spec-kitty-command-version`` marker to an explicit
    string instead of the live CLI version (mission #3447, FR-005). It lets the
    fixture-parity test render byte-identical committed baselines from the
    shared pin without monkeypatching ``_get_cli_version``.
    When ``None`` the live CLI version is used, preserving existing behaviour.
    """
    del repo_root  # SPDD block substitution ended (R-11); nothing reads the project here any more
    template_text = template_path.read_text(encoding="utf-8-sig").replace("\r", "")
    requires_script = "{SCRIPT}" in template_text

    def build_variables(metadata: dict[str, object]) -> Mapping[str, str]:
        scripts = metadata.get("scripts") or {}
        agent_scripts = metadata.get("agent_scripts") or {}
        if not isinstance(scripts, dict):
            scripts = {}
        if not isinstance(agent_scripts, dict):
            agent_scripts = {}
        script_command = scripts.get(script_type)
        if requires_script and not script_command:
            raise ValueError(f"Template {template_path} requires scripts.{script_type} but none was provided.")
        agent_script_command = agent_scripts.get(script_type)
        return {
            "{SCRIPT}": script_command or "",
            "{AGENT_SCRIPT}": agent_script_command or "",
            "{ARGS}": arg_format,
            "__AGENT__": agent_key,
        }

    metadata, rendered_body, raw_frontmatter = render_template_text(
        template_text,
        variables=build_variables,
    )
    description = str(metadata.get("description", "")).strip()

    frontmatter_clean = _filter_frontmatter(raw_frontmatter)
    if frontmatter_clean:
        frontmatter_clean = rewrite_paths(frontmatter_clean)

    version_marker = f"<!-- spec-kitty-command-version: {version or _get_cli_version()} -->\n"

    if agent_key in AGENT_COMMAND_CONFIG:
        rendered_body = prepend_agent_upgrade_check(rendered_body)

    if extension == "toml":
        # Convert Markdown variable syntax to TOML/Gemini variable syntax
        # Gemini CLI uses {{args}} instead of $ARGUMENTS
        # See: https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/custom-commands.md
        rendered_body = _convert_markdown_syntax_to_format(rendered_body, "toml")

        description_value = description
        if description_value.startswith('"') and description_value.endswith('"'):
            description_value = description_value[1:-1]
        description_literal = _toml_basic_string(description_value)
        body_text = rendered_body
        if not body_text.endswith("\n"):
            body_text += "\n"
        body_text = body_text.replace("\\", "\\\\").replace('"""', '""\\"')
        # For TOML files, embed the version marker as a comment in the prompt body
        return f'description = {description_literal}\n\nprompt = """\n{version_marker}{body_text}"""\n'

    # Markdown output: preserve the template's YAML frontmatter on line 1 so
    # agents (e.g. Claude Code) can read the `description` field for their
    # slash-command picker UI.  The HTML version marker goes *after* the
    # frontmatter block — placing it before would push the `---` off line 1
    # and break YAML frontmatter parsing.  Migrations and doctor scans look
    # for the marker within the file head, not only on line 1.
    result = f"---\n{frontmatter_clean}\n---\n{version_marker}\n{rendered_body}" if frontmatter_clean else f"{version_marker}\n{rendered_body}"
    if not result.endswith("\n"):
        result += "\n"
    return result


def _convert_markdown_syntax_to_format(content: str, target_format: str) -> str:
    """Convert Markdown variable syntax to target format syntax.

    Args:
        content: Rendered template content in Markdown syntax
        target_format: Target format (e.g., "toml" for Gemini)

    Returns:
        Content with variable syntax converted to target format

    Conversion rules:
    - Markdown (Claude/Codex): $ARGUMENTS, $AGENT_SCRIPT
    - TOML (Gemini): {{args}} (per https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/custom-commands.md)
    """
    if target_format == "toml":
        # Convert Claude/Codex Markdown variable syntax to Gemini TOML syntax
        # $ARGUMENTS → {{args}}
        content = content.replace("$ARGUMENTS", "{{args}}")
        return content

    # For other formats, return unchanged
    return content


def _filter_frontmatter(frontmatter_text: str) -> str:
    filtered_lines: list[str] = []
    skipping_block = False
    for line in frontmatter_text.splitlines():
        stripped = line.strip()
        if skipping_block:
            if line.startswith((" ", "\t")):
                continue
            skipping_block = False
        if stripped in {"scripts:", "agent_scripts:"}:
            skipping_block = True
            continue
        filtered_lines.append(line)
    return "\n".join(filtered_lines)


__all__ = [
    "render_command_template",
    "_convert_markdown_syntax_to_format",
]
