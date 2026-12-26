"""The orientation block names every harness's ``specify`` invocation (#6475, #6470).

WP09 review cycle 1 item 5: the block hard-coded ``/spec-kitty.specify`` for every
harness, which is wrong for command-skill agents (Codex ``$spec-kitty-specify``,
Antigravity ``/spec-kitty-specify``). The block names every form, so it stays one
text for every harness (``AGENTS.md`` is shared; the frozen rc39 refresh compares
with one ``render()``).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from specify_cli.session_presence.content import SessionPresenceContent
from specify_cli.session_presence.invocation import orientation_invocation
from specify_cli.session_presence.writers.markdown_rules import MarkdownRulesWriter
from specify_cli.session_presence.writers.registry import get_writer

pytestmark = [pytest.mark.unit, pytest.mark.fast]

#: The only form the orientation block carried before #6475 (every harness), frozen.
_LEGACY_SPECIFY_INVOCATION = "`/spec-kitty.specify`"

_ALL_FORMS = (
    "`/spec-kitty.specify` (slash-command agents), `$spec-kitty-specify` (codex), "
    "`/skill:spec-kitty-specify` (pi) or `/spec-kitty-specify` (antigravity, devin, letta, vibe)"
)


def _content(version: str = "4.0.0") -> SessionPresenceContent:
    return SessionPresenceContent(version, "demo", "healthy", None)


def test_orientation_invocation_names_every_form() -> None:
    assert orientation_invocation() == _ALL_FORMS


def test_render_names_every_form() -> None:
    assert f"  -> run {_ALL_FORMS}\n" in _content().render()


@pytest.mark.parametrize("first, second", [("antigravity", "codex"), ("codex", "opencode"), ("pi", "letta")])
def test_agents_md_writers_render_identical_bytes(tmp_path: Path, first: str, second: str) -> None:
    get_writer(first).write(tmp_path, _content())
    assert f"  -> run {_ALL_FORMS}\n" in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")

    assert not get_writer(second).prepare(tmp_path, _content()).changed


@pytest.mark.parametrize("version", ["4.0.0", "3.2.0"])
def test_a_pre_6475_block_is_refreshed(tmp_path: Path, version: str) -> None:
    """Same version or older: a block with the old slash-only line is Spec Kitty's and is rewritten."""
    legacy = SessionPresenceContent(version, "demo", "healthy", None, _LEGACY_SPECIFY_INVOCATION).render()
    (tmp_path / "AGENTS.md").write_text(f"# Notes\n\n{legacy}", encoding="utf-8")

    get_writer("antigravity").write(tmp_path, _content())

    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text.startswith("# Notes\n\n")
    assert f"  -> run {_ALL_FORMS}\n" in text
    assert text.count("<!-- spec-kitty:orientation -->") == 1


@pytest.mark.parametrize("version", ["4.0.0", "3.2.0"])
def test_a_pre_5757_glyph_block_is_refreshed(tmp_path: Path, version: str) -> None:
    """#5757: a block written before the ASCII render carries the warning glyph, em
    dash and arrow. It is still provably Spec Kitty's, so it is refreshed to the
    ASCII render instead of preserved as "edited"."""
    glyph_block = _content(version).render()
    for ascii_form, glyph in (("[!] ", "⚠ "), (" - ", " — "), (" -> ", " → ")):
        glyph_block = glyph_block.replace(ascii_form, glyph)
    (tmp_path / "AGENTS.md").write_text(f"# Notes\n\n{glyph_block}", encoding="utf-8")

    get_writer("codex").write(tmp_path, _content())

    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text.startswith("# Notes\n\n")
    assert _content().render().rstrip("\n") in text
    assert "→" not in text and "—" not in text and "⚠" not in text
    assert text.count("<!-- spec-kitty:orientation -->") == 1


#: The invocation line ``main`` rendered before ``devin`` joined the roster (#2551),
#: frozen: the roster the 4.0.0rc9 release shipped.
_FORMS_BEFORE_DEVIN = (
    "`/spec-kitty.specify` (slash-command agents), `$spec-kitty-specify` (codex), "
    "`/skill:spec-kitty-specify` (pi) or `/spec-kitty-specify` (antigravity, letta, vibe)"
)


@pytest.mark.parametrize("version", ["4.0.0", "4.0.0rc9"])
def test_a_block_written_before_devin_joined_is_refreshed(tmp_path: Path, version: str) -> None:
    """#2551: adding an agent changes the invocation line. A block that names the
    roster without it is still Spec Kitty's and is rewritten, not preserved as edited."""
    before = SessionPresenceContent(version, "demo", "healthy", None, _FORMS_BEFORE_DEVIN).render()
    (tmp_path / "AGENTS.md").write_text(f"# Notes\n\n{before}", encoding="utf-8")

    get_writer("codex").write(tmp_path, _content())

    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text.startswith("# Notes\n\n")
    assert _content().render().rstrip("\n") in text
    assert text.count("<!-- spec-kitty:orientation -->") == 1


#: A block exactly as the released 4.0.0rc9 wrote it: its invocation line names
#: the roster before devin joined, and its dispatch paragraph predates the
#: record-the-Op wording (c31d2fa3a).
_RC9_BLOCK = (
    "<!-- spec-kitty:orientation -->\n"
    "**Spec Kitty v4.0.0rc9** - project: demo (healthy)\n"
    "\n"
    "Two usage patterns:\n"
    "- **Full mission** (spec -> plan -> tasks -> implement -> review -> merge):\n"
    '  trigger: "spec out", "create a mission", "write a spec", "plan this"\n'
    f"  -> run {_FORMS_BEFORE_DEVIN}\n"
    "- **Lightweight dispatch** (ad-hoc fix, question, or advice - no mission created):\n"
    '  trigger: "hey spec kitty", "use spec kitty to", "spec kitty <anything>"\n'
    '  -> **ALWAYS run `spec-kitty dispatch "<request verbatim>"` - do NOT answer directly.**\n'
    "  If you know the right profile, pass it to skip routing:\n"
    '  `spec-kitty dispatch "<request verbatim>" --profile <profile-id>`\n'
    "  Reason: `spec-kitty dispatch` loads governance context, routes the request,\n"
    "  and opens the Op. Skipping it produces ungoverned, untracked responses.\n"
    "  After finishing the work, close the Op with the command printed in the capsule\n"
    "  (`spec-kitty profile-invocation complete --invocation-id <id> --outcome <done|failed|abandoned>`).\n"
    "<!-- /spec-kitty:orientation -->\n"
)


def test_a_block_written_by_rc9_is_refreshed(tmp_path: Path) -> None:
    """The released 4.0.0rc9 block, byte for byte, is Spec Kitty's and is rewritten."""
    (tmp_path / "AGENTS.md").write_text(f"# Notes\n\n{_RC9_BLOCK}", encoding="utf-8")

    get_writer("codex").write(tmp_path, _content())

    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text == f"# Notes\n\n{_content().render()}"


def test_legacy_dispatch_lines_map_onto_the_current_render() -> None:
    """Each frozen rewrite lands on text today's block still carries; a paragraph
    change that forgets to append its old form fails here, not in the field."""
    from specify_cli.session_presence.writers.markdown_rules import _LEGACY_LINES

    for _old, current in _LEGACY_LINES:
        assert current in _content().render()


def test_a_block_naming_another_roster_is_refreshed(tmp_path: Path) -> None:
    """Any roster the renderer could have produced is Spec Kitty's, so the next
    agent added or removed needs no new frozen form."""
    other = "`/spec-kitty.specify` (slash-command agents), `$spec-kitty-specify` (codex) or `/spec-kitty-specify` (vibe, zed)"
    (tmp_path / "AGENTS.md").write_text(SessionPresenceContent("4.0.0", "demo", "healthy", None, other).render(), encoding="utf-8")

    assert get_writer("codex").prepare(tmp_path, _content()).disposition != "preserve"


@pytest.mark.parametrize(
    "edited",
    [
        "`/spec-kitty.specify` (my agents)",
        "`/spec-kitty.specify` (slash-command agents) or `/spec-kitty-specify` (vibe, codex)",
        "`/spec-kitty.specify` (slash-command agents) or `$spec-kitty-specify` (vibe)",
    ],
)
def test_an_edited_invocation_line_is_preserved(tmp_path: Path, edited: str) -> None:
    """A line the renderer would not produce for any roster (free text, unsorted
    agents, a wrong sigil) was edited by hand and is preserved."""
    (tmp_path / "AGENTS.md").write_text(SessionPresenceContent("4.0.0", "demo", "healthy", None, edited).render(), encoding="utf-8")

    assert get_writer("codex").prepare(tmp_path, _content()).disposition == "preserve"


def test_an_edited_block_is_still_preserved(tmp_path: Path) -> None:
    edited = _content().render().replace("Two usage patterns", "My patterns")
    (tmp_path / "AGENTS.md").write_text(edited, encoding="utf-8")

    assert get_writer("codex").prepare(tmp_path, _content()).disposition == "preserve"


def test_slash_rules_file_gets_the_same_block(tmp_path: Path) -> None:
    MarkdownRulesWriter("gemini", "GEMINI.md", append_mode=True).write(tmp_path, _content())
    assert (tmp_path / "GEMINI.md").read_text(encoding="utf-8") == _content().render()
