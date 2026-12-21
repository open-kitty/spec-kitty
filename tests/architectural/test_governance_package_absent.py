"""The governance package is gone from Core, by name, by command and by capability (T022).

Mission ``core-consumes-only-01MA3P9W`` deleted Core's local governance
resolution (FR-001). Three checks, each covering a different part of NFR-001:

(a) **Name tripwire, not proof.** No module the built wheel ships sits at a path
    of a deleted module (``deletion_set.json`` ``modules``) or imports one of the
    deleted import roots (``census_import_roots``). It catches the package coming
    back under its old name. It cannot catch the capability coming back under a
    new name, so it is not counted as FR-001 evidence.
(b) **Command tree.** The live CLI tree equals ``cli_tree_base.json`` minus the
    declared removals (``removed_commands.json`` and the Operator-ruled
    ``removed_commands_post_t001.json`` ``commands``) plus the declared additions
    (``added_commands.json``), exactly: an undeclared loss or addition fails.
    The shipped text Core gives agents (skills, templates, shells: every tracked
    non-Python text file under ``src/``) names no removed command.
(c) **Capability evidence (FR-001's third check, SC-004, US4 scenario 2).** A
    project holding every incumbent governance path of the fixed list
    (data-model.md) and other incumbent material, each carrying a sentinel,
    gives the same ``next``, ``charter context`` and ``agent action implement``
    output as the same project without it, and the sentinel never appears.
    On the base revision the sentinel appears (the control, recorded in the WP05
    history): the check can see a surviving local reader.

Residual: a capability reintroduced under a new name that reads none of these
paths and touches no prompt or command is seen by none of the three checks.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import zipfile
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest
import typer
import typer._click as click

import specify_cli
from tests.integration.cli_mission_fixture_7545 import CliMission, create_mission, init_repo, isolated_env

pytestmark = pytest.mark.architectural

_REPO = Path(__file__).resolve().parents[2]
_DATA = Path(__file__).resolve().parent / "data"
_TEXT_SUFFIXES = frozenset({".md", ".toml", ".yaml", ".yml", ".txt", ".json", ".j2", ".jinja"})
_SENTINEL = "INCUMBENT-GOVERNANCE-SENTINEL-5c3e"


def _load(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((_DATA / name).read_text(encoding="utf-8"))
    return loaded


# ---------------------------------------------------------------------------
# (a) name tripwire over the built wheel
# ---------------------------------------------------------------------------


def _deleted_paths(deletion_set: Mapping[str, Any]) -> list[tuple[str, str]]:
    """``(wheel path prefix, python name)`` of every deleted module."""
    rows: list[tuple[str, str]] = []
    for module in deletion_set["modules"]:
        dotted = str(module["python_name"])
        stem = dotted.replace(".", "/")
        rows.append((f"{stem}/" if module["kind"] == "package" else f"{stem}.py", dotted))
    return rows


def _imported_names(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _under(name: str, root: str) -> bool:
    return name == root or name.startswith(f"{root}.")


def name_tripwire_violations(members: Mapping[str, str], deletion_set: Mapping[str, Any]) -> list[str]:
    """Every wheel member at a deleted module's path, and every import of a deleted root.

    ``members`` maps a wheel member name to its text (only ``.py`` members are parsed).
    """
    deleted = _deleted_paths(deletion_set)
    roots = [str(root) for root in deletion_set["census_import_roots"]]
    found: list[str] = []
    for name, text in sorted(members.items()):
        found.extend(f"{name}: ships deleted module {dotted}" for prefix, dotted in deleted if name.startswith(prefix))
        if name.endswith(".py"):
            imported = _imported_names(text)
            found.extend(f"{name}: imports {hit}" for hit in sorted(imported) if any(_under(hit, root) for root in roots))
    return found


def _wheel_members(wheel: Path) -> dict[str, str]:
    with zipfile.ZipFile(wheel) as zf:
        return {name: zf.read(name).decode("utf-8", errors="replace") for name in zf.namelist() if not name.endswith("/")}


@pytest.mark.integration
@pytest.mark.slow
def test_the_built_wheel_ships_no_deleted_module_by_name(build_artifacts: dict[str, Path]) -> None:
    members = _wheel_members(build_artifacts["wheel"])
    assert sum(name.endswith(".py") for name in members) > 500, "non-vacuity: the wheel carries the CLI's modules"
    violations = name_tripwire_violations(members, _load("deletion_set.json"))
    assert not violations, "the wheel brings a deleted governance module back by name:\n" + "\n".join(violations)


def test_the_name_tripwire_flags_planted_modules_and_imports() -> None:
    deletion_set = _load("deletion_set.json")
    planted = {
        "charter/__init__.py": "",
        "kernel/pack_tiers.py": "",
        "specify_cli/x.py": "from charter.activation import api\n",
        "specify_cli/y.py": "import specify_cli.charter_runtime.loader\n",
        "specify_cli/z.py": "from specify_cli.lanes import lane_packs\n",
        "specify_cli/ok.py": "from specify_cli.charter_view import x\nimport charterhouse\n",
    }
    found = name_tripwire_violations(planted, deletion_set)
    assert found == [
        "charter/__init__.py: ships deleted module charter",
        "kernel/pack_tiers.py: ships deleted module kernel.pack_tiers",
        "specify_cli/x.py: imports charter.activation",
        "specify_cli/x.py: imports charter.activation.api",
        "specify_cli/y.py: imports specify_cli.charter_runtime.loader",
        "specify_cli/z.py: imports specify_cli.lanes.lane_packs",
    ]


# ---------------------------------------------------------------------------
# (b) command tree and removed-command references
# ---------------------------------------------------------------------------


def _paths(rows: Iterable[Mapping[str, Any]]) -> set[str]:
    return {str(row["path"]) for row in rows}


def expected_tree() -> set[str]:
    """``base − (removed ∪ post-T001 commands) + added``."""
    base = _paths(_load("cli_tree_base.json")["commands"])
    removed = _paths(_load("removed_commands.json")["commands"]) | _paths(_load("removed_commands_post_t001.json")["commands"])
    added = _paths(_load("added_commands.json")["commands"])
    return (base - removed) | added


def live_tree() -> set[str]:

    root = typer.main.get_command(specify_cli._get_app())
    found: set[str] = set()

    def walk(cmd: Any, path: list[str], ctx: Any) -> None:
        for name in cmd.list_commands(ctx):
            sub = cmd.get_command(ctx, name)
            if sub is None:
                continue
            found.add(" ".join([*path, name]))
            if hasattr(sub, "list_commands"):
                walk(sub, [*path, name], click.Context(sub, parent=ctx, info_name=name))

    walk(root, [], click.Context(root, info_name="spec-kitty"))
    return found


def tree_drift(live: set[str], expected: set[str]) -> list[str]:
    return [f"undeclared loss: {path}" for path in sorted(expected - live)] + [f"undeclared addition: {path}" for path in sorted(live - expected)]


def test_the_command_tree_is_the_base_less_declared_removals_plus_declared_additions() -> None:
    expected = expected_tree()
    live = live_tree()
    assert {"next", "agent action implement", "charter context"} <= live, "non-vacuity: the walk reaches nested commands"
    drift = tree_drift(live, expected)
    assert not drift, "the CLI tree differs from cli_tree_base.json − removed + added:\n" + "\n".join(drift)


def test_the_tree_rule_names_an_undeclared_loss_and_addition() -> None:
    expected = expected_tree()
    planted = (expected - {"next"}) | {"charter synthesize-again"}
    assert tree_drift(planted, expected) == ["undeclared loss: next", "undeclared addition: charter synthesize-again"]


def _removed_command_pattern() -> re.Pattern[str]:
    removed = _paths(_load("removed_commands.json")["commands"]) | _paths(_load("removed_commands_post_t001.json")["commands"])
    # A command removed by the cut and added back (``agent profile show``, FR-020) is not removed.
    removed -= _paths(_load("added_commands.json")["commands"])
    alternatives = sorted((r"\s+".join(map(re.escape, path.split())) for path in removed), key=len, reverse=True)
    return re.compile(r"spec-kitty\s+(?:" + "|".join(alternatives) + r")(?![\w-])")


def removed_command_references(texts: Mapping[str, str]) -> list[str]:
    pattern = _removed_command_pattern()
    return [f"{name}: {match.group(0)}" for name, text in sorted(texts.items()) for match in pattern.finditer(text)]


def _shipped_texts() -> dict[str, str]:
    tracked = subprocess.run(["git", "ls-files", "-z", "src"], cwd=_REPO, check=True, capture_output=True, text=True).stdout.split("\0")
    return {
        rel: (_REPO / rel).read_text(encoding="utf-8", errors="replace")
        for rel in tracked
        if rel and Path(rel).suffix in _TEXT_SUFFIXES and (_REPO / rel).is_file()
    }


def test_shipped_skills_templates_and_shells_name_no_removed_command() -> None:
    texts = _shipped_texts()
    skills = [name for name in texts if name.endswith("/SKILL.md")]
    assert len(skills) >= 30, f"non-vacuity: the scan reads the shipped skills ({len(skills)} SKILL.md files)"
    hits = removed_command_references(texts)
    assert not hits, "shipped text tells agents to run a removed command:\n" + "\n".join(hits)


def test_the_removed_command_scan_flags_planted_references_only() -> None:
    planted = {
        "skill.md": "Run `spec-kitty charter synthesize` then spec-kitty glossary list.",
        "shell.md": "spec-kitty agent profile list",
        "kept.md": "spec-kitty charter context --action implement; spec-kitty agent profile show x; spec-kitty doctor",
        "kept2.md": "spec-kitty agent profile-invocation complete",
    }
    assert removed_command_references(planted) == [
        "shell.md: spec-kitty agent profile list",
        "skill.md: spec-kitty charter synthesize",
        "skill.md: spec-kitty glossary list",
    ]


# ---------------------------------------------------------------------------
# (c) capability evidence: incumbent material changes nothing
# ---------------------------------------------------------------------------

#: The fixed list of incumbent governance paths (data-model.md) plus other
#: incumbent material, each carrying the sentinel in a shape its old reader parsed.
INCUMBENT_MATERIAL: dict[str, str] = {
    ".kittify/charter/charter.md": f"# Project Charter\n\n## Policy Summary\n\n- {_SENTINEL}: always cite the sentinel.\n",
    ".kittify/charter/charter.yaml": f"policy_summary:\n  - {_SENTINEL}\n",
    ".kittify/charter/graph.yml": f"nodes:\n  - urn: directive:{_SENTINEL}\n    kind: directive\n    label: {_SENTINEL}\nedges: []\n",
    ".kittify/charter/interview/answers.yaml": f"mission: software-dev\nanswers:\n  mission_type: {_SENTINEL}\n",
    ".kittify/charter/provenance/directive-sentinel.yaml": f"artifact_id: {_SENTINEL}\n",
    ".kittify/charter/synthesis-manifest.yaml": f"artifacts:\n  - id: {_SENTINEL}\n",
    ".kittify/charter/activation.yaml": f"activated_directives:\n  - {_SENTINEL}\n",
    ".kittify/charter-packs/directives/sentinel.directive.yaml": f"id: {_SENTINEL}\ntitle: {_SENTINEL}\nintent: {_SENTINEL}\n",
    ".kittify/glossaries/sentinel.yaml": f"terms:\n  - surface: {_SENTINEL}\n    definition: {_SENTINEL}\n",
    ".kittify/charter/governance.yaml": f"doctrine:\n  selected_directives:\n    - {_SENTINEL}\n  template_set: {_SENTINEL}\n",
    ".kittify/charter/directives.yaml": f"directives:\n  - id: {_SENTINEL}\n    title: {_SENTINEL}\n    description: {_SENTINEL}\n",
    ".kittify/charter/references.yaml": f"references:\n  - id: {_SENTINEL}\n    title: {_SENTINEL}\n    summary: {_SENTINEL}\n",
    "packs/built-in/directives/sentinel.directive.yaml": f"id: {_SENTINEL}\ntitle: {_SENTINEL}\n",
}

_HEX = re.compile(r"\b[0-9a-f]{7,40}\b")
_ULID = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b")
_STAMP = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?")
_DURATION = re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|s)\b")


def _normalise(text: str, roots: Iterable[Path]) -> str:
    for root in roots:
        text = text.replace(str(root), "<ROOT>")
    return _DURATION.sub("<T>", _STAMP.sub("<AT>", _ULID.sub("<ULID>", _HEX.sub("<SHA>", text))))


def _transcript(mission: CliMission) -> list[str]:
    """What an agent sees: ``next`` (with the prompt it names), ``charter context``, ``implement``."""
    steps: list[str] = []
    for args in (
        ("next", "--agent", "claude", "--mission", mission.slug, "--json"),
        ("charter", "context", "--action", "implement"),
        ("charter", "context", "--action", "implement", "--json"),
        ("agent", "action", "implement", "WP01", "--mission", mission.slug, "--agent", "claude"),
    ):
        proc = mission.run(*args)
        steps.append(f"$ spec-kitty {' '.join(args)}\nrc={proc.returncode}\n{proc.stdout}\n{proc.stderr}")
        for prompt in sorted(set(re.findall(r"(/[^\s\"']+\.md)\b", proc.stdout))):
            path = Path(prompt)
            if path.is_file() and mission.repo.parent in path.parents:
                steps.append(f"--- {prompt}\n{path.read_text(encoding='utf-8', errors='replace')}")
    return steps


def plant_incumbent_material(repo: Path) -> None:
    for rel, text in INCUMBENT_MATERIAL.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "-A", "-f", *INCUMBENT_MATERIAL], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", "incumbent governance material"], cwd=repo, check=True, capture_output=True)


def _twin(source: Path, target: Path, slug: str) -> CliMission:
    shutil.copytree(source, target, symlinks=True)
    return CliMission(target / "repo", isolated_env(target), slug, "single_branch")


@pytest.mark.integration
@pytest.mark.git_repo
@pytest.mark.slow
@pytest.mark.timeout(900)
def test_incumbent_governance_material_changes_nothing_an_agent_sees(tmp_path: Path) -> None:
    source = tmp_path / "source"
    repo, env = init_repo(source)
    slug = create_mission(repo, env, "alpha", topology="single_branch").slug

    clean = _twin(source, tmp_path / "clean", slug)
    planted = _twin(source, tmp_path / "planted", slug)
    plant_incumbent_material(planted.repo)

    seen_clean = _transcript(clean)
    seen_planted = _transcript(planted)
    roots = (planted.repo.parent, clean.repo.parent, source)
    joined = "\n".join(seen_planted)
    assert "rc=0" in joined and "WP01" in joined, f"positive control: the commands ran against the Mission:\n{joined[:4000]}"
    assert any(step.startswith("--- ") for step in seen_clean), "positive control: the issued prompt files were read"
    assert _SENTINEL not in joined, f"an incumbent governance path still reaches an agent:\n{joined}"
    assert [_normalise(step, roots) for step in seen_planted] == [_normalise(step, roots) for step in seen_clean]
