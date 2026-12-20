"""Core's command shells: installed for every harness, runnable, and free of step guidance (SC-005, FR-011).

Mission ``core-consumes-only-01MA3P9W`` WP09 (T036). Core no longer renders a
pack's mission-step prompts into agent commands. It renders its own shells
(``src/specify_cli/assets/commands/<command>.md``) and generated CLI wrappers;
the step guidance reaches the agent at run time from the Mission's recorded
definition. These tests check, each with a control that shows the check can fail:

* ``init`` for claude, codex and opencode, with no pack anywhere, installs every
  command and command skill Core renders;
* every ``spec-kitty`` invocation a shell gives parses against the named
  subcommand's Click parameters;
* no shipped command, command skill or skill names a removed command;
* no shell copies guidance from the Open Packs step-prompt corpus;
* no shell presents Core's step guidance as the only route to governance
  (Operator qualification, 2026-12-19);
* a sentinel in a recorded step prompt reaches the agent through ``next``, run
  exactly as the specify shell says.
"""

from __future__ import annotations

import contextlib
import re
import shlex
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest
import typer
import typer._click as click
from typer.testing import CliRunner

import specify_cli
from specify_cli.assets import commands_root, skills_root
from specify_cli.runtime.agent_commands import _render_agent_commands, get_global_command_dir
from specify_cli.shims.registry import RENDERED_SLASH_COMMANDS, SHELL_COMMANDS
from specify_cli.skills.command_installer import RENDERED_COMMANDS, _render_command_skill
from tests._support.mission_definition import PINNED_DEFINITIONS, write_definition
from tests.architectural.test_governance_package_absent import removed_command_references

pytestmark = [pytest.mark.integration]

_VERSION = "9.9.9"
#: Placeholders the shells use, and a value that parses for each.
_PLACEHOLDERS: dict[str, str] = {
    "<agent>": "claude",
    "<handle>": "demo-01ABCDEF",
    "<slug>": "demo",
    "<type>": "software-dev",
    "<path>": "{existing}",
    "<action>": "plan",
    "<report.md>": "{existing}",
    "<user-provided-args-if-any>": "",
}
_INVOCATION = re.compile(r"`(spec-kitty [^`\n]+)`|^\s*(spec-kitty [^\n]+)$", re.MULTILINE)


# ---------------------------------------------------------------------------
# What Core installs: the rendered commands and command skills
# ---------------------------------------------------------------------------


def _rendered_texts() -> dict[str, str]:
    """Every command file and command skill Core renders, by a readable name."""
    texts = {f"claude:{name}": content.decode("utf-8") for name, content in _render_agent_commands("claude")}
    texts |= {f"gemini:{name}": content.decode("utf-8") for name, content in _render_agent_commands("gemini")}
    texts |= {f"skill:{command}": _render_command_skill(Path("."), command, "codex", _VERSION).decode("utf-8") for command in RENDERED_COMMANDS}
    return texts


def _init(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, agent: str) -> tuple[Path, Path]:
    home = (tmp_path / "home").resolve()
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    for name in ("OPENCODE_CONFIG_DIR", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    project = (tmp_path / "project").resolve()
    project.mkdir()
    with contextlib.chdir(project):
        result = CliRunner().invoke(specify_cli.app, ["init", "--ai", agent, "--non-interactive"], catch_exceptions=False)
    assert result.exit_code == 0, result.output
    return project, home


@pytest.mark.slow
@pytest.mark.parametrize("agent", ["claude", "opencode"])
def test_init_installs_every_command_shell_for_slash_command_harnesses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, agent: str) -> None:
    assert not (Path(specify_cli.__file__).resolve().parents[2] / "packs" / "built-in" / "missions").exists(), "no pack is present"
    _init(tmp_path, monkeypatch, agent)

    commands = get_global_command_dir(agent)
    installed = {path.name for path in commands.glob("spec-kitty.*")}
    expected = {name for name, _content in _render_agent_commands(agent)}
    assert len(expected) == len(RENDERED_SLASH_COMMANDS) and installed == expected
    plan = next(path for path in commands.glob("spec-kitty.plan.*"))
    assert "spec-kitty next --agent <agent> --mission <handle> --result success" in plan.read_text(encoding="utf-8"), "the plan command is Core's shell"


@pytest.mark.slow
def test_init_installs_every_command_skill_for_codex(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project, _home = _init(tmp_path, monkeypatch, "codex")

    skills = project / ".agents" / "skills"
    installed = {path.parent.name for path in skills.glob("spec-kitty-*/SKILL.md") if path.parent.name.removeprefix("spec-kitty-") in RENDERED_COMMANDS}
    assert installed == {f"spec-kitty-{command}" for command in RENDERED_COMMANDS}
    assert set(SHELL_COMMANDS) < set(RENDERED_COMMANDS), "the step commands are among the installed skills"
    assert not (skills / "spec-kitty-charter").exists(), "charter has no shell (R-6)"


# ---------------------------------------------------------------------------
# Every invocation a shell gives parses against the named subcommand
# ---------------------------------------------------------------------------


def _invocations(texts: Mapping[str, str]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for name, text in texts.items():
        for match in _INVOCATION.finditer(text):
            line = (match.group(1) or match.group(2)).strip()
            found.setdefault(line, []).append(name)
    return found


def _concrete(invocation: str, existing: Path) -> list[str]:
    text = invocation
    for placeholder, value in _PLACEHOLDERS.items():
        text = text.replace(placeholder, value.format(existing=existing))
    text = text.replace("$ARGUMENTS", "").replace("{{args}}", "")
    return shlex.split(text)[1:]


def parse_problem(root: click.Command, args: list[str]) -> str | None:
    """Why ``args`` do not parse against the CLI tree under ``root``; ``None`` when they do."""
    command: Any = root
    ctx = click.Context(root, info_name="spec-kitty")
    rest = list(args)
    while hasattr(command, "get_command") and rest and not rest[0].startswith("-"):
        sub = command.get_command(ctx, rest[0])
        if sub is None:
            return f"no command {rest[0]!r} under {ctx.command_path!r}"
        ctx = click.Context(sub, parent=ctx, info_name=rest.pop(0))
        command = sub
    if hasattr(command, "get_command"):
        return f"{ctx.command_path!r} is a group, not a command"
    try:
        with command.make_context(ctx.info_name, rest, parent=ctx.parent):
            return None
    except click.ClickException as exc:
        return exc.format_message()


def _cli_root() -> click.Command:
    specify_cli._APP = None  # the memoized app may be narrowed to another argv
    return typer.main.get_command(specify_cli._get_app())


def test_every_shell_invocation_parses_against_its_subcommand(tmp_path: Path) -> None:
    existing = tmp_path / "exists.md"
    existing.write_text("x", encoding="utf-8")
    invocations = _invocations(_rendered_texts())
    named = {" ".join(word for word in inv.split()[1:4] if not word.startswith(("-", "<"))) for inv in invocations}
    assert {"next", "agent mission create", "agent action implement", "charter context"} <= named, (
        f"non-vacuity: the scan reads the shells' invocations ({sorted(named)})"
    )
    root = _cli_root()
    problems = [
        f"{inv} ({', '.join(sorted(set(names)))}): {problem}"
        for inv, names in sorted(invocations.items())
        if (problem := parse_problem(root, _concrete(inv, existing)))
    ]
    assert not problems, "a shell gives an invocation the CLI does not accept:\n" + "\n".join(problems)


def test_the_parse_check_rejects_a_wrong_invocation(tmp_path: Path) -> None:
    root = _cli_root()
    assert parse_problem(root, ["next", "--agent", "claude", "--mission", "m", "--result", "success"]) is None
    assert parse_problem(root, ["next", "--agnet", "claude"]) is not None
    assert parse_problem(root, ["agent", "mission", "create"]) is not None, "a missing required argument is a problem"
    assert parse_problem(root, ["agent", "no-such-group", "x"]) is not None
    assert parse_problem(root, ["agent", "mission"]) is not None, "a group is not a runnable command"


# ---------------------------------------------------------------------------
# No removed command, in the shells or in the shipped skills
# ---------------------------------------------------------------------------


def _shipped_skill_texts() -> dict[str, str]:
    return {str(path.relative_to(skills_root())): path.read_text(encoding="utf-8") for path in skills_root().rglob("*.md")}


def test_shells_and_shipped_skills_name_no_removed_command() -> None:
    texts = _rendered_texts() | _shipped_skill_texts()
    assert len([name for name in texts if name.endswith("SKILL.md")]) >= 30, "non-vacuity: the shipped skills are read"
    assert removed_command_references(texts) == []


def test_the_removed_command_scan_catches_a_planted_reference() -> None:
    texts = _rendered_texts()
    planted = {**texts, "skill:plan": texts["skill:plan"] + "\nThen run `spec-kitty charter interview`.\n"}
    assert removed_command_references(planted) == ["skill:plan: spec-kitty charter interview"]


# ---------------------------------------------------------------------------
# No copied step guidance (the Open Packs step-prompt corpus)
# ---------------------------------------------------------------------------

_SHINGLE = 10
#: Parts of a shell that are not prose guidance: the frontmatter (the picker
#: description), the sections every command carries by Core's renderer contract
#: (the User Input block, the agent upgrade check) and code, which names Core's
#: own CLI. A step prompt telling the agent to run the same ``spec-kitty`` command
#: is not guidance a shell copied from it.
_NOT_PROSE = re.compile(
    r"\A---\n.*?\n---\n|^## (?:User Input|Startup Upgrade Check)\n.*?(?=^#{1,2} |\Z)|^\s*```.*?^\s*```|`[^`\n]*`",
    re.MULTILINE | re.DOTALL,
)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _shingles(text: str) -> set[tuple[str, ...]]:
    words = _words(text)
    return {tuple(words[i : i + _SHINGLE]) for i in range(len(words) - _SHINGLE + 1)}


def _corpus() -> set[tuple[str, ...]]:
    prompts = sorted(PINNED_DEFINITIONS.glob("*/steps/*.md"))
    assert len(prompts) >= 40, f"non-vacuity: the step-prompt corpus is read ({len(prompts)} files)"
    shingles: set[tuple[str, ...]] = set()
    for prompt in prompts:
        shingles |= _shingles(prompt.read_text(encoding="utf-8"))
    return shingles


def copied_guidance(shells: Mapping[str, str], corpus: set[tuple[str, ...]]) -> list[str]:
    """Each shell with a run of ``_SHINGLE`` words that also occurs in a step prompt."""
    return sorted(name for name, text in shells.items() if _shingles(_NOT_PROSE.sub(" ", text)) & corpus)


def _shell_sources() -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(commands_root().glob("*.md"))}


def test_shells_carry_no_guidance_from_the_step_prompt_corpus() -> None:
    shells = _shell_sources()
    assert set(shells) == {f"{command}.md" for command in SHELL_COMMANDS}
    assert copied_guidance(shells, _corpus()) == []


def test_the_corpus_scan_catches_a_copied_passage() -> None:
    corpus = _corpus()
    prompt = (PINNED_DEFINITIONS / "software-dev" / "steps" / "plan.prompt.md").read_text(encoding="utf-8")
    passage = " ".join(_words(prompt)[200:230])
    shells = _shell_sources()
    planted = {**shells, "plan.md": shells["plan.md"] + "\n" + passage + "\n"}
    assert copied_guidance(planted, corpus) == ["plan.md"]


# ---------------------------------------------------------------------------
# Complementary routes: no shell claims Core's guidance is exclusive
# ---------------------------------------------------------------------------

_EXCLUSIVE_CLAIMS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:only|exclusive(?:ly)?|sole(?:ly)?)\b(?!\s+one\b)[^.\n]*\b(?:guidance|governance|charter|source)\b", re.IGNORECASE),
    re.compile(r"\b(?:do not|don't|never)\b[^.\n]*\b(?:consult|load|read|use)\b[^.\n]*\b(?:charter|governance|native guidance)\b", re.IGNORECASE),
    re.compile(r"\bcharter loads?\b", re.IGNORECASE),
)


def exclusivity_claims(texts: Mapping[str, str]) -> list[str]:
    return [f"{name}: {match.group(0)}" for name, text in sorted(texts.items()) for pattern in _EXCLUSIVE_CLAIMS for match in pattern.finditer(text)]


def test_no_shell_presents_core_guidance_as_the_only_route() -> None:
    from specify_cli.skills.command_installer import _FROZEN_WRAPPER_COMMANDS

    texts = _rendered_texts()
    # Held for the Operator: these two wrappers keep the bytes earlier releases
    # rendered (they prove unrecorded dotted copies), wording included. The hold
    # is visible here and fails if it grows.
    held = {f"skill:{command}" for command in _FROZEN_WRAPPER_COMMANDS}
    assert held == {"skill:consolidate", "skill:status"}
    assert exclusivity_claims({name: text for name, text in texts.items() if name not in held}) == []
    assert exclusivity_claims({name: texts[name] for name in held}) != [], "control: the held wording is the one the scan names"
    for command in SHELL_COMMANDS:
        assert "charter context" in texts[f"skill:{command}"], f"{command}: the shell names direct consultation as a route"


@pytest.mark.parametrize(
    "planted",
    [
        "Governance reaches a step only through this step guidance.",
        "Do not consult the Charter directly.",
        "Do not rediscover context from branches, files, prompt contents, or separate charter loads.",
        "This prompt is the sole source of governance.",
    ],
)
def test_the_exclusivity_scan_catches_a_planted_claim(planted: str) -> None:
    assert exclusivity_claims({"plan.md": planted}) != []


# ---------------------------------------------------------------------------
# A recorded step prompt reaches the agent through ``next``, as the shell says
# ---------------------------------------------------------------------------

_SENTINEL = "RECORDED-STEP-PROMPT-SENTINEL-9b41"


def _shell_command(shell: str, starts: str) -> list[str]:
    lines = [line.strip() for line in shell.splitlines() if line.strip().startswith(starts)]
    assert lines, f"the shell gives no `{starts}` invocation"
    return shlex.split(lines[0])


def _prompt_files(output: str) -> Iterable[Path]:
    for match in re.findall(r"(/[^\s\"']+\.md)\b", output):
        path = Path(match)
        if path.is_file():
            yield path


@pytest.mark.slow
@pytest.mark.git_repo
@pytest.mark.timeout(600)
def test_a_recorded_step_prompt_reaches_the_agent_through_next(tmp_path: Path) -> None:
    from tests.integration.cli_mission_fixture_7545 import git, init_repo, json_of, run_sk

    repo, env = init_repo(tmp_path)
    definition = write_definition(repo / ".kittify" / "mission-types" / "sentinel-type", "sentinel-type", ("specify", "plan"))
    (definition / "steps" / "specify.md").write_text(f"# specify\n\n{_SENTINEL}: do the specify step.\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "supply the sentinel definition")
    created = json_of(run_sk(repo, env, "agent", "mission", "create", "demo", "--mission-type", "sentinel-type", "--json", check=True))
    handle = str(created["mission_slug"])

    specify_shell = (Path(env["HOME"]) / ".claude" / "commands" / "spec-kitty.specify.md").read_text(encoding="utf-8")
    assert _SENTINEL not in specify_shell, "control: the sentinel is not in the shell itself"
    argv = [arg.replace("<agent>", "claude").replace("<handle>", handle) for arg in _shell_command(specify_shell, "spec-kitty next ")][1:]
    assert "--result" in argv, "the specify shell advances the Mission"
    issued = run_sk(repo, env, *argv, check=True)

    prompts = list(_prompt_files(issued.stdout))
    assert prompts, f"next names the step's prompt file:\n{issued.stdout}"
    assert any(_SENTINEL in prompt.read_text(encoding="utf-8") for prompt in prompts), "the recorded step prompt reaches the agent"


# ---------------------------------------------------------------------------
# A 4.0.0rc9 install: its pack-rendered step commands are replaced by the shells
# ---------------------------------------------------------------------------

#: Files ``spec-kitty init --ai claude,codex`` wrote with the released 4.0.0rc9 CLI
#: (pack-rendered mission-step prompts), with the command-skill manifest entry it
#: recorded for the plan skill.
_RC9 = Path(__file__).parent / "fixtures" / "rc9_install"


def test_an_rc9_global_step_command_is_replaced_by_its_shell(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    import specify_cli.runtime.agent_commands as agent_commands

    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SPEC_KITTY_HOME", str(home / ".kittify"))
    for name in ("CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    commands = get_global_command_dir("claude")
    shutil.copytree(_RC9 / "claude_commands", commands)
    rc9_plan = (commands / "spec-kitty.plan.md").read_bytes()
    assert b"spec-kitty-command-version: 4.0.0rc9" in rc9_plan, "fixture: an rc9 render"
    (commands / "spec-kitty.custom.md").write_text("my own command\n", encoding="utf-8")

    agent_commands.ensure_global_agent_commands(agent_keys=["claude"])

    expected = dict(_render_agent_commands("claude"))
    assert (commands / "spec-kitty.plan.md").read_bytes() == expected["spec-kitty.plan.md"], "the rc9 prompt is replaced by the shell"
    assert (commands / "spec-kitty.status.md").read_bytes() == expected["spec-kitty.status.md"]
    assert (commands / "spec-kitty.custom.md").read_text(encoding="utf-8") == "my own command\n", "a user's own command is kept"


def test_an_rc9_command_skill_recorded_in_the_manifest_is_replaced_by_its_shell(tmp_path: Path) -> None:
    import shutil

    from specify_cli.skills import command_installer, manifest_store

    project = tmp_path / "project"
    (project / ".kittify").mkdir(parents=True)
    (project / ".kittify" / "config.yaml").write_text("agents:\n  available:\n    - codex\n", encoding="utf-8")
    shutil.copy(_RC9 / "command-skills-manifest.json", project / ".kittify" / "command-skills-manifest.json")
    skill = project / ".agents" / "skills" / "spec-kitty-plan" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    shutil.copy(_RC9 / "skills" / "spec-kitty-plan" / "SKILL.md", skill)
    assert manifest_store.load(project).entries[0].content_hash == manifest_store.fingerprint(skill.read_bytes()), "fixture: recorded"

    command_installer.install(project, "codex")

    shell = _render_command_skill(project, "plan", "codex", command_installer._get_version())
    assert skill.read_bytes() == shell, "the recorded rc9 skill is replaced by the shell"
    entry = next(e for e in manifest_store.load(project).entries if e.path.endswith("spec-kitty-plan/SKILL.md"))
    assert entry.content_hash == manifest_store.fingerprint(shell)
