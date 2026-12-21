"""Tests for the command-skill renderer (WP02 — T011).

Core ships no mission-step prompt templates (the built-in pack pin was removed;
the step commands render from Core's command shells, FR-011), so these tests
render a template they write themselves and verify the renderer's own contract:
frontmatter, the user-input block, determinism, command-name rewriting and the
error cases.
"""

from __future__ import annotations


import textwrap
from pathlib import Path

import pytest

from specify_cli.skills._user_input_block import REPLACEMENT_BLOCK, identify, rewrite
from specify_cli.skills.command_renderer import (
    SUPPORTED_AGENTS,
    RenderedSkill,
    SkillRenderError,
    ensure_skill_frontmatter,
    render,
)
from specify_cli.skills.render_versions import FIXTURE_SKILL_RENDER_VERSION

# ---------------------------------------------------------------------------
# Test constants
# ---------------------------------------------------------------------------

pytestmark = [pytest.mark.unit, pytest.mark.fast]


# Old command-templates path — must NOT exist after WP02 migration.
_LEGACY_COMMAND_TEMPLATES_DIR = Path(__file__).parent.parent.parent.parent / "src" / "specify_cli" / "missions" / "software-dev" / "command-templates"


# Fixed version string used for all snapshot renders so the output is stable.
# Sourced from the shared pin so this suite and the parity fixtures can never
# diverge (#3447, FR-005).
_TEST_VERSION = FIXTURE_SKILL_RENDER_VERSION

_SAMPLE_TEMPLATE = (
    "---\ndescription: A sample command\n---\n## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
    "You **MUST** consider the user input before proceeding (if not empty).\n\n"
    "## Next\n\nRun `/spec-kitty.plan` when done.\n"
)


@pytest.fixture
def sample_template(tmp_path: Path) -> Path:
    """A command prompt template; Core ships none until WP09, so the tests bring their own."""
    template = tmp_path / "sample" / "prompt.md"
    template.parent.mkdir()
    template.write_text(_SAMPLE_TEMPLATE, encoding="utf-8")
    return template


# ---------------------------------------------------------------------------
# Determinism tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("agent_key", SUPPORTED_AGENTS)
def test_deterministic(sample_template: Path, agent_key: str) -> None:
    """Rendering the same template twice produces byte-identical output."""
    first = render(sample_template, agent_key, _TEST_VERSION).to_skill_md()
    second = render(sample_template, agent_key, _TEST_VERSION).to_skill_md()
    assert first == second, f"Non-deterministic output ({agent_key})"


# ---------------------------------------------------------------------------
# Error handling tests
# ---------------------------------------------------------------------------


def test_unsupported_agent(sample_template: Path) -> None:
    """Passing an unsupported agent key raises SkillRenderError(unsupported_agent)."""
    tmpl = sample_template
    with pytest.raises(SkillRenderError) as exc_info:
        render(tmpl, "claude", _TEST_VERSION)
    assert exc_info.value.code == "unsupported_agent"
    assert exc_info.value.context["agent_key"] == "claude"


def test_render_includes_agent_upgrade_check(sample_template: Path) -> None:
    skill = render(sample_template, "codex", _TEST_VERSION)

    assert skill.body.startswith("## Startup Upgrade Check")
    assert "at most once per active agent session" in skill.body
    assert "spec-kitty upgrade --agent-check --json" in skill.body
    assert "spec-kitty upgrade --agent-choice" in skill.body


def test_template_not_found(tmp_path: Path) -> None:
    """Pointing to a non-existent template raises SkillRenderError(template_not_found)."""
    missing = tmp_path / "nonexistent.md"
    with pytest.raises(SkillRenderError) as exc_info:
        render(missing, "codex", _TEST_VERSION)
    assert exc_info.value.code == "template_not_found"


def test_ensure_skill_frontmatter_adds_metadata_for_plain_markdown() -> None:
    content = "# spec-kitty\n\nGet governance context for an action.\n"

    normalized = ensure_skill_frontmatter(content, "spec-kitty")

    assert normalized.startswith("---\n")
    assert "name: spec-kitty\n" in normalized
    assert "description: Get governance context for an action.\n" in normalized
    assert normalized.endswith(content)


def test_ensure_skill_frontmatter_preserves_existing_frontmatter() -> None:
    content = "---\nname: existing\n---\n# Existing\n"

    assert ensure_skill_frontmatter(content, "spec-kitty") == content


def test_user_input_block_missing(tmp_path: Path) -> None:
    """A template without '## User Input' raises SkillRenderError(user_input_block_missing)."""
    template = tmp_path / "no-user-input.md"
    template.write_text(
        "---\ndescription: A test template\n---\n# Test Template\n\n## Purpose\n\nDoes something useful.\n\n## Steps\n\nDo the thing.\n",
        encoding="utf-8",
    )
    with pytest.raises(SkillRenderError) as exc_info:
        render(template, "codex", _TEST_VERSION)
    assert exc_info.value.code == "user_input_block_missing"


def test_stray_arguments_token(tmp_path: Path) -> None:
    """A template with $ARGUMENTS outside the User-Input block raises stray_arguments_token."""
    template = tmp_path / "stray.md"
    template.write_text(
        "---\ndescription: A stray args template\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n\n"
        "## Context\n\n"
        "Use $ARGUMENTS to decide what to do.\n",
        encoding="utf-8",
    )
    with pytest.raises(SkillRenderError) as exc_info:
        render(template, "codex", _TEST_VERSION)
    err = exc_info.value
    assert err.code == "stray_arguments_token"
    assert "line" in err.context
    assert "$ARGUMENTS" in err.context["excerpt"]
    # The line number should be 1-indexed and > 1 (it's after the User Input block).
    assert err.context["line"] >= 1


def test_stray_arguments_token_variant(tmp_path: Path) -> None:
    """Stray token check catches variants like $ARGUMENTS.strip() too."""
    template = tmp_path / "variant.md"
    template.write_text(
        "---\ndescription: Variant test\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n\n"
        "## Notes\n\n"
        "Process via $ARGUMENTS.strip() if needed.\n",
        encoding="utf-8",
    )
    with pytest.raises(SkillRenderError) as exc_info:
        render(template, "vibe", _TEST_VERSION)
    assert exc_info.value.code == "stray_arguments_token"
    assert "$ARGUMENTS" in exc_info.value.context["excerpt"]


# ---------------------------------------------------------------------------
# Frontmatter stability tests
# ---------------------------------------------------------------------------


def test_frontmatter_key_order(tmp_path: Path) -> None:
    """Frontmatter keys must appear in the exact order: name, description, metadata (spec-only, #6475)."""
    template = tmp_path / "order-test.md"
    template.write_text(
        "---\ndescription: Order test\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n\n"
        "## Purpose\n\nA test command.\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    keys = list(skill.frontmatter.keys())
    assert keys == ["name", "description", "metadata"], f"Unexpected frontmatter key order: {keys}"


def test_frontmatter_user_invocable_true(tmp_path: Path) -> None:
    """``user-invocable`` is always the string ``"true"`` under ``metadata`` for every agent (FR-012)."""
    template = tmp_path / "invocable-test.md"
    template.write_text(
        "---\ndescription: Invocable test\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n",
        encoding="utf-8",
    )
    for agent in SUPPORTED_AGENTS:
        skill = render(template, agent, _TEST_VERSION)
        assert skill.frontmatter["metadata"] == {"user-invocable": "true"}
        assert "user-invocable" not in skill.frontmatter


def test_frontmatter_no_extra_keys(tmp_path: Path) -> None:
    """Frontmatter must contain exactly three spec keys — no allowed-tools, license, top-level user-invocable."""
    template = tmp_path / "extra-keys.md"
    template.write_text(
        "---\ndescription: Extra keys test\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert set(skill.frontmatter.keys()) == {"name", "description", "metadata"}


def test_frontmatter_serialisation_with_colon_in_description(tmp_path: Path) -> None:
    """A description containing a colon must be emitted without corruption."""
    template = tmp_path / "colon-desc.md"
    # Override description via frontmatter to ensure a colon is present.
    template.write_text(
        "---\ndescription: 'Cross-artifact: consistency and quality'\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    skill_md = skill.to_skill_md()
    # The description value must round-trip faithfully.
    assert "Cross-artifact: consistency and quality" in skill_md
    # Must not produce a broken YAML line like ``description: Cross-artifact:``
    lines = skill_md.splitlines()
    desc_line = next(l for l in lines if l.startswith("description:"))
    # The colon after "Cross-artifact" should be preserved inside quotes or bare.
    assert "Cross-artifact" in desc_line
    assert "consistency and quality" in desc_line


# ---------------------------------------------------------------------------
# Description fallback tests
# ---------------------------------------------------------------------------


def test_description_from_purpose_section(tmp_path: Path) -> None:
    """When a ## Purpose section exists (and no frontmatter description), use its first sentence."""
    template = tmp_path / "purpose.md"
    template.write_text(
        # No YAML frontmatter description field
        "---\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n\n"
        "## Purpose\n\nExecute the workflow step by step. This is a long description.\n\n"
        "## Steps\n\nDo work.\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert skill.frontmatter["description"] == "Execute the workflow step by step"


def test_description_fallback_to_canonical(tmp_path: Path) -> None:
    """When neither frontmatter description nor ## Purpose exists, fall back to canonical string."""
    template = tmp_path / "fallback.md"
    template.write_text(
        # No description in frontmatter, no ## Purpose section.
        "---\n---\n## User Input\n\n```text\n$ARGUMENTS\n```\n\nYou **MUST** consider the user input before proceeding (if not empty).\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert skill.frontmatter["description"] == "Spec Kitty fallback workflow"


def test_description_from_frontmatter_takes_priority(tmp_path: Path) -> None:
    """Frontmatter description takes priority over ## Purpose section."""
    template = tmp_path / "fm-priority.md"
    template.write_text(
        "---\ndescription: Frontmatter wins\n---\n"
        "## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "You **MUST** consider the user input before proceeding (if not empty).\n\n"
        "## Purpose\n\nShould not appear in description.\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert skill.frontmatter["description"] == "Frontmatter wins"


# ---------------------------------------------------------------------------
# RenderedSkill dataclass tests
# ---------------------------------------------------------------------------


def test_rendered_skill_name(tmp_path: Path) -> None:
    """RenderedSkill.name must be 'spec-kitty-<command>' (Agent Skills grammar, #6475)."""
    template = tmp_path / "my-command.md"
    template.write_text(
        "---\ndescription: A command\n---\n## User Input\n\n```text\n$ARGUMENTS\n```\n\nYou **MUST** consider the user input before proceeding (if not empty).\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert skill.name == "spec-kitty-my-command"
    assert skill.frontmatter["name"] == skill.name
    assert skill.to_skill_md().startswith("---\nname: spec-kitty-my-command\n")


def test_rendered_body_rewrites_command_invocations_to_the_skill_name(tmp_path: Path) -> None:
    """Pack sources keep ``/spec-kitty.<cmd>``; a skill body names the skill (#6475, answer A)."""
    template = tmp_path / "my-command.md"
    template.write_text(
        "---\ndescription: A command\n---\n## User Input\n\n```text\n$ARGUMENTS\n```\n\n"
        "## Next\n\nRun `/spec-kitty.plan`, then `$spec-kitty.tasks-outline` or /skill:spec-kitty.review.\n"
        "Keep https://spec-kitty.example, spec-kitty.analysis-report and .claude/commands/spec-kitty.plan.md.\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert "Run `/spec-kitty-plan`, then `$spec-kitty-tasks-outline` or /skill:spec-kitty-review." in skill.body
    assert "Keep https://spec-kitty.example, spec-kitty.analysis-report and .claude/commands/spec-kitty.plan.md." in skill.body


def test_rendered_body_rewrite_is_agent_independent(sample_template: Path) -> None:
    """Every command-skill agent gets byte-identical bodies (shared ``.agents/skills`` batch)."""
    from specify_cli.skills.command_renderer import SUPPORTED_AGENTS

    template = sample_template
    bodies = {render(template, agent, _TEST_VERSION).body for agent in SUPPORTED_AGENTS}
    assert len(bodies) == 1
    (body,) = bodies
    assert "/spec-kitty-plan" in body
    assert "/spec-kitty.plan`" not in body


def test_rendered_skill_no_arguments_in_body(sample_template: Path) -> None:
    """The rendered body must not contain $ARGUMENTS."""
    skill = render(sample_template, "codex", _TEST_VERSION)
    assert "$ARGUMENTS" not in skill.body


def test_rendered_skill_source_hash(tmp_path: Path) -> None:
    """source_hash must be a SHA-256 hex string (64 chars)."""
    template = tmp_path / "hash-test.md"
    template.write_text(
        "---\ndescription: Hash test\n---\n## User Input\n\n```text\n$ARGUMENTS\n```\n\nYou **MUST** consider the user input before proceeding (if not empty).\n",
        encoding="utf-8",
    )
    skill = render(template, "codex", _TEST_VERSION)
    assert len(skill.source_hash) == 64
    assert all(c in "0123456789abcdef" for c in skill.source_hash)


def test_rendered_skill_frozen(sample_template: Path) -> None:
    """RenderedSkill must be immutable (frozen dataclass)."""
    tmpl = sample_template
    skill = render(tmpl, "codex", _TEST_VERSION)
    with pytest.raises((AttributeError, TypeError)):
        skill.name = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# _user_input_block module tests
# ---------------------------------------------------------------------------


def test_identify_returns_correct_span() -> None:
    """identify() returns the correct (start, end) span for the block."""
    body = textwrap.dedent("""\
        ## Preamble

        Some text.

        ## User Input

        ```text
        $ARGUMENTS
        ```

        You MUST consider this.

        ## Next Section

        More content.
    """)
    span = identify(body)
    assert span is not None
    start, end = span
    # The block starts at the '## User Input' line.
    assert body[start : start + 14] == "## User Input\n"
    # The block ends just before '## Next Section'.
    assert body[end : end + 16] == "## Next Section\n"


def test_identify_returns_none_when_missing() -> None:
    """identify() returns None when there is no ## User Input heading."""
    body = "## Purpose\n\nDoes stuff.\n\n## Steps\n\nDo work.\n"
    assert identify(body) is None


def test_identify_block_at_end_of_document() -> None:
    """identify() handles a User-Input block that runs to end of file."""
    body = "## Other\n\nContent.\n\n## User Input\n\nContent here.\n"
    span = identify(body)
    assert span is not None
    start, end = span
    assert end == len(body)


def test_rewrite_produces_replacement_block() -> None:
    """rewrite() replaces the User-Input block with REPLACEMENT_BLOCK."""
    body = textwrap.dedent("""\
        ## Before

        Text.

        ## User Input

        ```text
        $ARGUMENTS
        ```

        You MUST consider this.

        ## After

        More text.
    """)
    result = rewrite(body)
    assert REPLACEMENT_BLOCK in result
    assert "$ARGUMENTS" not in result
    assert "## Before" in result
    assert "## After" in result


def test_rewrite_raises_on_missing_block(tmp_path: Path) -> None:
    """rewrite() raises SkillRenderError(user_input_block_missing) when no block exists."""
    body = "## Purpose\n\nDoes stuff.\n"
    with pytest.raises(SkillRenderError) as exc_info:
        rewrite(body)
    assert exc_info.value.code == "user_input_block_missing"


def test_replacement_block_constant_unchanged() -> None:
    """The REPLACEMENT_BLOCK constant matches its locked value (snapshot guard)."""
    expected = (
        "## User Input\n\n"
        "The content of the user's message that invoked this skill "
        "(everything after the skill invocation token, e.g. after "
        "`/spec-kitty-<command>` or `$spec-kitty-<command>`) is the User Input "
        "referenced elsewhere in these instructions.\n\n"
        "You **MUST** consider this user input before proceeding (if not empty).\n\n"
    )
    assert expected == REPLACEMENT_BLOCK, (
        "REPLACEMENT_BLOCK has drifted from its locked value. This is a load-bearing constant — any change requires a deliberate version bump."
    )


# ---------------------------------------------------------------------------
# NFR-004 gate tests: doctrine mission-steps path (T052)
# ---------------------------------------------------------------------------


def test_nfr004_legacy_command_templates_absent() -> None:
    """NFR-004: The old command-templates/ path must NOT exist after WP02 migration.

    The template source of truth is now ``src/charter/offering/missions/mission-steps/``.
    If the old path still exists, the migration was incomplete.
    """
    assert not _LEGACY_COMMAND_TEMPLATES_DIR.exists(), (
        f"Legacy command-templates directory still exists: {_LEGACY_COMMAND_TEMPLATES_DIR}\n"
        "WP02 should have removed it; template source is now doctrine/missions/mission-steps/."
    )
