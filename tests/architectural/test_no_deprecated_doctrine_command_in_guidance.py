"""No living surface names a removed ``spec-kitty doctrine`` command (#4836, #3732).

The ``spec-kitty doctrine`` group was removed in mission
``charter-pack-cutover-01M491G6`` (#3732, FR-007): every former command has a
``charter`` home (FR-006) and the old spelling exits 2 as an unknown command.
Guidance that still names it sends an operator or an agent to a command that
does not exist, so this gate forbids it everywhere guidance lives:

* ``spec-kitty doctrine`` followed by anything (the retired invocation);
* the bare backticked or RST form of a removed command, e.g.
  ``\\`doctrine asset list\\``` (the closed list ``_REMOVED`` below; the group
  can no longer be introspected).

Scope: the skills and templates Core ships (``src/specify_cli/assets``), ``packs/``,
the living docs, the CI workflows, ``Makefile``, ``AGENTS.md``, ``CLAUDE.md``,
``README.md`` and the full text of every Python file under ``src/`` and
``scripts/``, docstrings and comments included (the group they used to describe
no longer exists). The walk is compared with git's tracked files, not with a
count (#8399). There is no allowlist; the out-of-scope
roots are listed in ``_EXCLUDED_PREFIXES`` and ``_EXCLUDED_GLOBS`` with a
reason each (see docs/development/reference/terminology-exemptions.md).
"""

from __future__ import annotations

import re
from fnmatch import fnmatch
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli import app
from tests._support.terminology_scope import FORBIDDEN_SCAN_ROOTS
from tests.architectural._scan_non_vacuity import scan_coverage_gaps, tracked_files

pytestmark = [pytest.mark.fast, pytest.mark.doctrine]

_REPO_ROOT = Path(__file__).resolve().parents[2]

#: The former commands and sub-groups of the removed ``doctrine`` group (FR-006 table).
_REMOVED = ("fetch", "new", "validate", "org", "pack", "regenerate-graph", "asset", "mission-type")

#: The retired invocation: ``spec-kitty doctrine`` not followed by a word character
#: or a hyphen (so a hyphenated name such as ``doctrine-daphne`` is not an invocation).
_INVOCATION = re.compile(r"spec-kitty doctrine(?![\w-])")
#: The bare backticked (Markdown) or double-backticked (RST) form of a removed command.
_BARE = re.compile(r"`{1,2}doctrine (?:" + "|".join(re.escape(name) for name in _REMOVED) + r")(?![\w-])")

#: Text trees scanned for guidance (text suffixes only).
#: ``src/charter/offering`` and the fetched ``packs/built-in`` tree left Core with the governance
#: package (core-consumes-only WP01); the guidance Core still ships moved to
#: ``src/specify_cli/assets`` (skills and templates).
_TEXT_ROOTS = ("src/specify_cli/assets", "packs", "docs", ".github/workflows")
_TEXT_SUFFIXES = frozenset({".md", ".yaml", ".yml", ".txt", ".toml", ".json"})
#: Single living files outside those trees.
_SINGLE_FILES = ("Makefile", "AGENTS.md", "CLAUDE.md", "README.md")
#: Python trees scanned in full text (string literals, docstrings, comments).
_PYTHON_ROOTS = ("src", "scripts")

#: Out of scope, each for a reason:
#: - FORBIDDEN_SCAN_ROOTS: the shared terminology-exempt roots (historical records,
#:   ADRs, archives, migrations runbooks, missions, tests, .kittify/).
#: - docs/plans/: plans record how past work was planned and delivered.
#: - docs/changelog/: released sections and the FR-017 Before/After quote the old
#:   spelling (the section-aware treatment is FR-018's).
#: - docs/development/docs-retrieval-index.yaml: generated from every docs page,
#:   the historical roots included.
_EXCLUDED_PREFIXES = (
    *FORBIDDEN_SCAN_ROOTS,
    "docs/plans/",
    "docs/changelog/",
    "docs/development/docs-retrieval-index.yaml",
)
#: The cutover migration must spell the legacy literals it rewrites (occurrence-map exception).
_EXCLUDED_GLOBS = ("src/specify_cli/upgrade/migrations/m_*charter_pack_cutover*.py",)

#: The scope the module docstring promises, written out independently of the walk's
#: constants above: each entry must contribute at least one scanned file. A root ending in
#: ``/`` is a tree, otherwise a single file; a suffix narrows the entry to that file type,
#: so the Python roots are proven by ``*.py`` files and not by text files under ``src/``.
#: The git census below derives "in scope" from the walk's own constants, so it cannot see
#: a root dropped from them; this list can.
_REQUIRED_ROOTS: tuple[tuple[str, str | None], ...] = (
    ("src/specify_cli/assets/", None),
    ("packs/", None),
    ("docs/", None),
    (".github/workflows/", None),
    ("src/", ".py"),
    ("scripts/", ".py"),
    ("Makefile", None),
    ("AGENTS.md", None),
    ("CLAUDE.md", None),
    ("README.md", None),
)


def _offenders(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        found.extend((lineno, match.group(0)) for pattern in (_INVOCATION, _BARE) for match in pattern.finditer(line))
    return found


def _is_excluded(rel: str) -> bool:
    return rel.startswith(_EXCLUDED_PREFIXES) or any(fnmatch(rel, glob) for glob in _EXCLUDED_GLOBS)


def _candidates(text_roots: tuple[str, ...], python_roots: tuple[str, ...], single_files: tuple[str, ...]) -> list[Path]:
    paths = [path for root in text_roots for path in (_REPO_ROOT / root).rglob("*") if path.suffix in _TEXT_SUFFIXES]
    paths += [path for root in python_roots for path in (_REPO_ROOT / root).rglob("*.py")]
    paths += [_REPO_ROOT / name for name in single_files]
    return paths


def _scanned_files(
    text_roots: tuple[str, ...] = _TEXT_ROOTS,
    python_roots: tuple[str, ...] = _PYTHON_ROOTS,
    single_files: tuple[str, ...] = _SINGLE_FILES,
) -> list[Path]:
    return sorted(
        {path for path in _candidates(text_roots, python_roots, single_files) if path.is_file() and not _is_excluded(path.relative_to(_REPO_ROOT).as_posix())},
    )


def _empty_required_roots(scanned: list[Path]) -> list[str]:
    """The ``_REQUIRED_ROOTS`` entries that no file of *scanned* falls under."""
    rels = [path.relative_to(_REPO_ROOT).as_posix() for path in scanned]

    def contributes(root: str, suffix: str | None, rel: str) -> bool:
        under = rel.startswith(root) if root.endswith("/") else rel == root
        return under and (suffix is None or rel.endswith(suffix))

    return [f"{root}{'*' + suffix if suffix else ''}" for root, suffix in _REQUIRED_ROOTS if not any(contributes(root, suffix, rel) for rel in rels)]


def test_no_living_surface_names_a_removed_doctrine_command() -> None:
    violations = [
        f"{path.relative_to(_REPO_ROOT).as_posix()}:{lineno}  {token}"
        for path in _scanned_files()
        for lineno, token in _offenders(path.read_text(encoding="utf-8", errors="replace"))
    ]
    assert not violations, "`spec-kitty doctrine` was removed (#3732, FR-007); name the `spec-kitty charter` home from the FR-006 table:\n  " + "\n  ".join(
        violations
    )


def _tracked_in_scope() -> set[Path]:
    """Every file git tracks that the scope names: text-tree files by suffix, Python-tree ``*.py``, the single files."""
    tracked: set[Path] = set()
    for root in _TEXT_ROOTS:
        for suffix in _TEXT_SUFFIXES:
            tracked |= tracked_files(_REPO_ROOT / root, suffix=suffix)
    for root in _PYTHON_ROOTS:
        tracked |= tracked_files(_REPO_ROOT / root, suffix=".py")
    tracked |= {(_REPO_ROOT / name).resolve() for name in _SINGLE_FILES}
    return tracked


def test_gate_reaches_every_tracked_file_in_scope() -> None:
    """The walk reads every tracked in-scope file and none it excludes: compared with git, not a count (#8399)."""
    missed, wrongly_scanned = scan_coverage_gaps(
        _scanned_files(),
        _tracked_in_scope(),
        excluded=lambda path: _is_excluded(path.relative_to(_REPO_ROOT.resolve()).as_posix()),
    )
    assert not missed, f"the walk skipped tracked in-scope files, e.g.: {[str(p) for p in missed[:10]]}"
    assert not wrongly_scanned, f"the walk read excluded files: {[str(p) for p in wrongly_scanned[:10]]}"


def test_every_promised_scope_root_contributes_a_scanned_file() -> None:
    """Each root the docstring promises is read: the census above cannot see a root dropped from the walk's constants."""
    assert _empty_required_roots(_scanned_files()) == []


@pytest.mark.parametrize(
    ("reduced", "expected_empty"),
    [
        ({"python_roots": ()}, ["src/*.py", "scripts/*.py"]),
        ({"text_roots": ("src/specify_cli/assets", "docs", ".github/workflows")}, ["packs/"]),
        ({"single_files": ("Makefile", "AGENTS.md", "README.md")}, ["CLAUDE.md"]),
    ],
)
def test_required_roots_check_catches_a_dropped_root(reduced: dict[str, tuple[str, ...]], expected_empty: list[str]) -> None:
    """Negative control: a walk that loses a promised root is reported by name."""
    assert _empty_required_roots(_scanned_files(**reduced)) == expected_empty


def test_gate_flags_a_planted_invocation() -> None:
    assert _offenders("Run `spec-kitty doctrine fetch --pack acme` before committing.")


def test_gate_flags_the_bare_backticked_form() -> None:
    assert _offenders("List them with `doctrine asset list`.")
    assert _offenders("RST spelling: ``doctrine validate``.")


def test_gate_flags_a_formerly_doctrine_only_command() -> None:
    assert _offenders("spec-kitty doctrine regenerate-graph --check")


def test_gate_flags_the_retired_token_in_prose() -> None:
    assert _offenders("Rich agent profile schema for spec-kitty doctrine framework")


def test_gate_flags_a_planted_python_docstring_and_comment() -> None:
    source = 'def hint(path):\n    """Mirrors ``spec-kitty doctrine validate``."""\n    # see `doctrine pack assemble`\n    return path\n'
    assert [lineno for lineno, _ in _offenders(source)] == [2, 3]


@pytest.mark.parametrize(
    "text",
    [
        "Load the doctrine-daphne profile.",
        "agent_profile:doctrine-daphne",
        "Author doctrine artifacts under the project pack.",
        "The doctrine validate step of the old flow",
        "spec-kitty charter pack regenerate-graph --check",
    ],
)
def test_gate_does_not_flag_content_sense_or_c004_names(text: str) -> None:
    assert _offenders(text) == []


#: Container-sense wording the cutover renamed ("doctrine tree" -> charter pack tree). "doctrine
#: artifacts" stays legal: it is the content sense, see the parametrized control above.
_CONTAINER_SENSE = re.compile(r"\bdoctrine (?:assets|tree|missions)\b", re.IGNORECASE)


def test_cli_help_does_not_call_the_pack_container_doctrine() -> None:
    commands = _REPO_ROOT / "src" / "specify_cli" / "cli" / "commands"
    violations = [
        f"{path.relative_to(_REPO_ROOT).as_posix()}:{lineno}  {match.group(0)}"
        for path in sorted(commands.rglob("*.py"))
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        for match in _CONTAINER_SENSE.finditer(line)
    ]
    assert not violations, "name the charter pack / charter offering, not 'doctrine', in CLI help:\n  " + "\n  ".join(violations)


@pytest.mark.parametrize("name", _REMOVED)
def test_removed_list_matches_the_cli(name: str) -> None:
    """Positive control: every name in the closed list is an unknown command today."""
    result = CliRunner().invoke(app, ["doctrine", name, "--help"])
    assert result.exit_code == 2, result.output


def test_doctrine_group_is_unknown() -> None:
    result = CliRunner().invoke(app, ["doctrine", "--help"])
    assert result.exit_code == 2, result.output
