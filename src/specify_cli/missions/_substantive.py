"""Substantive-content gate for spec/plan auto-commit (issue #846).

Section-presence-only signal — there is no byte-length OR fallback.
A scaffold + arbitrary prose without the required structural rows
remains NON-substantive.

Used by ``mission create`` and ``setup-plan`` in
``specify_cli.cli.commands.agent.mission`` to decide whether
``spec.md`` / ``plan.md`` should be auto-committed.

See:
- ``kitty-specs/charter-e2e-827-followups-01KQAJA0/contracts/specify-plan-commit-boundary.md``
- ``research.md`` R7 (revised) and R8.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from kernel.git import GitCommandError, is_tracked
from kernel.paths import repo_tree_path
from runtime.next.mission_definition import MissionDefinition, frozen_definition
from specify_cli.requirement_mapping import grammar

Kind = Literal["spec", "plan"]

# Template placeholder patterns — content composed entirely of these is NOT
# substantive. Conservative on purpose: matches the scaffolds shipped by the
# spec/plan templates without snagging real prose that incidentally includes
# square-bracket text.
_PLACEHOLDER_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\[NEEDS CLARIFICATION[^\]]*\]"),
    re.compile(r"\[e\.g\.,[^\]]*\]"),
    re.compile(r"\[FEATURE\]"),
    re.compile(r"\[###-feature[^\]]*\]"),
    re.compile(r"\[Short title\]"),
    re.compile(r"\[Measurable threshold[^\]]*\]"),
    re.compile(r"\[role\]"),
    re.compile(r"\[goal\]"),
    re.compile(r"\[benefit\]"),
    re.compile(r"\[specific capability[^\]]*\]"),
    re.compile(r"\[key interaction[^\]]*\]"),
    re.compile(r"\[data requirement[^\]]*\]"),
    re.compile(r"\[behavior[^\]]*\]"),
    re.compile(r"\[domain-specific[^\]]*\]"),
    re.compile(r"\[if applicable[^\]]*\]"),
    re.compile(r"\[Project-specific[^\]]*\]"),
    re.compile(r"\[single/web/mobile[^\]]*\]"),
)


def _strip_placeholders(s: str) -> str:
    """Remove template placeholders so their text does not count as content."""
    for pattern in _PLACEHOLDER_PATTERNS:
        s = pattern.sub("", s)
    return s


# Functional Requirements rows can show up in two source-template shapes:
# - Markdown table:  | FR-001 | <title> | <description> | <priority> | <status> |
# - Bulleted list:   - **FR-001**: <description>
# Either qualifies as long as the description is non-empty after placeholder
# stripping AND is not the literal "As a [role], I want [goal]..." scaffold.
#
# #5387: which lines count as FR rows is the requirement-ID grammar's call
# (ADR 2026-09-29-1), not a pattern of this module's own. A row qualifies
# when its lead is a local functional id the grammar declares in that shape
# (``grammar.DECLARED_TABLE_ROW`` / ``grammar.DECLARED_LIST_ITEM``), so a
# letter-suffixed (``FR-006a``) or wider (``FR-1001``) id counts, while a
# commented-out row, a dotted or compound tail, or a non-FR kind does not.


def _row_cells_have_substantive_content(
    rest: str,
    *,
    skip_leading_columns: int = 0,
    take_columns: int | None = None,
) -> bool:
    """Return True iff the pipe-delimited cells in ``rest`` carry real content."""
    columns = [c.strip() for c in rest.rstrip("|").split("|")]
    columns = columns[skip_leading_columns:]
    descriptive_cols = columns if take_columns is None else columns[:take_columns]
    return any(_is_substantive_text(c) for c in descriptive_cols)


def _is_local_fr(token: str) -> bool:
    """True when the grammar reads ``token`` as a local functional requirement id."""
    requirement_id = grammar.parse(token)
    return requirement_id is not None and requirement_id.is_functional and not requirement_id.is_foreign


def _fr_table_row_cells(line: str) -> str | None:
    """The cells after the id cell when ``line`` is a declared FR table row."""
    match = grammar.DECLARED_TABLE_ROW.match(line)
    if match is None or not _is_local_fr(match.group(1)):
        return None
    return line[match.end() :]


def _has_substantive_fr_row(body: str) -> bool:
    """Return True iff the body contains at least one populated FR row.

    Substantive means: one of the descriptive columns (Title or Description in
    a Markdown table; the single description segment in a bullet) has
    non-placeholder content. Priority / Status columns (`High`, `Open`, etc.)
    do **not** qualify a row on their own — those values are present in the
    raw scaffold rows. HTML comments are blanked first, as the grammar's own
    declared-id scan does, so a commented-out example row never counts.

    Decision 5 (#3832): this remains the SOLE ``kind="spec"`` detector —
    ``mission_check_prerequisites.py``'s guard keeps calling this function
    exactly as before.
    """
    lines = grammar.blank_html_comments(body).splitlines()
    for line in lines:
        # Table-form rows: FR-### | <title> | <description> | <priority> | <status> |
        cells = _fr_table_row_cells(line)
        if cells is not None and _row_cells_have_substantive_content(cells, take_columns=2):
            return True
        # Bullet-form rows: - **FR-###**: <description>
        desc = _extract_fr_bullet_description(line)
        if desc is not None and _is_substantive_text(desc):
            return True
    return False


def _recorded_spec_template_lines(mission_dir: Path) -> dict[str, str]:
    """The requirement rows of the spec template the Mission's recorded definition names.

    The template comes only from the definition recorded in the Mission at
    create (``<mission>/mission-type/``, FR-003); Core reads no pack. A Mission
    whose definition names no spec template has no scaffold rows to compare
    against, so the comparison is skipped. An unreadable recorded definition is
    refused by its loader, never read as an absent one.
    """
    definition = frozen_definition(mission_dir)
    template = definition.spec_template() if definition is not None else None
    if template is None:
        return {}
    template_lines: dict[str, str] = {}
    for template_line in template.read_text(encoding="utf-8").splitlines():
        template_match = grammar.declared_shape_patterns("research")[2].match(template_line)
        if template_match is not None:
            template_lines[template_match.group(1)] = template_line.strip()
    return template_lines


def _has_substantive_research_spec(body: str, mission_dir: Path) -> bool:
    """Require a populated research question and scope with native requirements.

    A requirement row identical to the recorded spec template's own row is
    scaffold, not content.
    """
    template_lines = _recorded_spec_template_lines(mission_dir)
    section = _extract_section_body(body, "Research Question & Scope")
    if section is None:
        return False
    if re.search(r"(?m)^\s*\*\*Scope\*\*:\s*$", section) is None:
        return False
    for label in ("Primary Research Question", "In Scope"):
        match = re.search(rf"(?m)^\s*(?:-\s*)?\*\*{re.escape(label)}\*\*:\s*(.+)$", section)
        if match is None or "[" in match.group(1) or not _is_substantive_text(match.group(1)):
            return False

    requirements = _extract_section_body(body, "Research Requirements")
    if requirements is None:
        return False
    found: set[str] = set()
    for line in grammar.blank_html_comments(requirements).splitlines():
        match = grammar.declared_shape_patterns("research")[2].match(line)
        if match is None or grammar.is_compound_tail(line, match.end(1)):
            continue
        requirement_id = grammar.parse(match.group(1), mission_type="research")
        if requirement_id is None or requirement_id.kind not in {"DR", "AR", "QR"}:
            continue
        description = line[match.end(1) :].lstrip("* :\t-")
        if description and "[" not in description and _is_substantive_text(description) and line.strip() != template_lines.get(requirement_id.canonical):
            found.add(requirement_id.kind)
    return found == {"DR", "AR", "QR"}


def _extract_fr_bullet_description(line: str) -> str | None:
    """Return a bullet FR description when ``line`` is a declared FR list item."""
    match = grammar.DECLARED_LIST_ITEM.match(line)
    if match is None or not _is_local_fr(match.group(1)):
        return None
    if grammar.is_compound_tail(line, match.end(1)):
        return None
    suffix = line[match.end(1) :]
    if line[: match.start(1)].endswith("**"):
        if not suffix.startswith("**"):
            return None
        suffix = suffix[2:]
    suffix = suffix.lstrip()
    if not suffix or suffix[0] not in ":-":
        return None
    desc = suffix[1:].strip()
    return desc or None


# Recognises the empty user-story scaffold ("As a , I want  so that .") that
# remains after placeholder stripping. Permits the single-letter article and
# tolerates trailing punctuation/whitespace.
_EMPTY_USER_STORY_SCAFFOLDS: Final[frozenset[str]] = frozenset(
    {
        "as a i want so that",
        "as an i want so that",
    }
)


def _is_substantive_text(raw: str) -> bool:
    """Return True iff ``raw`` has real content after placeholder stripping."""
    cleaned = _strip_placeholders(raw).strip()
    if not cleaned:
        return False
    normalized = " ".join(cleaned.rstrip(".").replace(",", " ").split()).lower()
    return normalized not in _EMPTY_USER_STORY_SCAFFOLDS


def _extract_section_body(body: str, heading: str) -> str | None:
    """Return the body text under ``## {heading}`` up to the next TRUE ``##``, or None.

    ``(?!##(?!#))`` stops only at a genuine level-2 heading (``## X``, not
    followed by a third ``#``) — a naive ``(?!##)`` also matches at the start
    of a nested ``### X`` sub-heading (since ``###`` itself starts with
    ``##``), which would truncate a container's body before any nested
    ``###`` content it holds (e.g. ``research``'s ``## Methodology`` container
    holding ``### Data Sources`` — found while building T008's fixture
    matrix).
    """
    section = re.search(
        rf"##\s+{re.escape(heading)}\s*\n(?P<body>(?:[^\n]|\n(?!##(?!#)))*)",
        body,
        flags=re.DOTALL,
    )
    return section.group("body") if section is not None else None


# --- The plan-filled-in judgement (Operator answer, 21 December 2026, pre-PR review).
#
# Core holds no per-Mission-Type field table: it judges ``plan.md`` only from
# what the Mission's recorded definition declares about it. A step that
# declares ``plan.md`` as a blocking expected output makes it a required
# output; the template that output names is its scaffold. A required output
# is filled in when it exists, keeps none of its template's placeholder lines
# and carries content of its own. A definition that declares no such
# requirement gets none invented for it.

#: The artifact the plan judgement reads.
PLAN_ARTIFACT: Final = "plan.md"

#: A bracketed placeholder span, ``[like this]``, that is not a Markdown link.
_PLACEHOLDER_SPAN: Final[re.Pattern[str]] = re.compile(r"\[[^\[\]\n]+\](?!\()")
#: A leading bold label, ``**Label**:``, optionally bulleted.
_BOLD_LABEL: Final[re.Pattern[str]] = re.compile(r"^(?:[-*+]\s+)?\*\*[^*\n]+\*\*\s*:?")
_HTML_COMMENT: Final[re.Pattern[str]] = re.compile(r"<!--.*?-->", re.DOTALL)


@dataclass(frozen=True)
class PlanRequirement:
    """What the recorded definition declares about ``plan.md``."""

    step_id: str
    template: Path | None


def plan_requirement(definition: MissionDefinition) -> PlanRequirement | None:
    """The step that declares ``plan.md`` a blocking output, with its template; ``None`` when none does."""
    for step in (*definition.steps, *definition.on_demand_steps):
        for artifact in step.expected_outputs:
            if artifact.path_pattern == PLAN_ARTIFACT and artifact.blocking:
                template = definition.root / artifact.template_path if artifact.template_path and definition.root is not None else None
                return PlanRequirement(step_id=step.id, template=template)
    return None


def _placeholder_lines(template_text: str) -> frozenset[str]:
    """The template's lines that carry a placeholder span, stripped."""
    return frozenset(line.strip() for line in template_text.splitlines() if _PLACEHOLDER_SPAN.search(line))


def _is_authored(line: str, template_lines: frozenset[str]) -> bool:
    """True when ``line`` is content of the author's own: not the template's, a heading or a placeholder."""
    stripped = line.strip()
    if not stripped or stripped in template_lines or stripped.startswith("#"):
        return False
    remainder = _PLACEHOLDER_SPAN.sub("", _BOLD_LABEL.sub("", stripped))
    return re.search(r"\w", remainder) is not None


def describe_plan_gap(plan_file: Path, definition: MissionDefinition | None) -> str | None:
    """Why ``plan_file`` does not yet meet its declared requirement; ``None`` when it does.

    Without a recorded definition there is no authority to judge against, so
    the plan is not accepted. A definition that declares no blocking
    ``plan.md`` output sets no requirement, and none is invented.
    """
    if definition is None:
        return "The Mission has no recorded definition, so plan.md has no declared requirement to be judged against."
    requirement = plan_requirement(definition)
    if requirement is None:
        return None
    if not plan_file.is_file():
        return f"plan.md is a required output of step {requirement.step_id!r} and does not exist."
    body = _HTML_COMMENT.sub("", plan_file.read_text(encoding="utf-8"))
    template_text = requirement.template.read_text(encoding="utf-8") if requirement.template is not None else ""
    retained = sorted(_placeholder_lines(template_text) & {line.strip() for line in body.splitlines()})
    if retained:
        return f"plan.md still carries {len(retained)} placeholder line(s) of its template, for example: {retained[0]}"
    template_lines = frozenset(line.strip() for line in _HTML_COMMENT.sub("", template_text).splitlines())
    if not any(_is_authored(line, template_lines) for line in body.splitlines()):
        return "plan.md carries no content of its own beyond its template."
    return None


def is_pristine_scaffold(content: str, template_content: str) -> bool:
    """Return True iff ``content`` is byte-identical to a freshly-copied scaffold.

    FR-009 / #2566: distinguishes the FIRST happy-path scaffold write (an
    artifact that has never been touched since the template was copied) from
    populated-but-insufficient content (someone started editing but has not
    yet filled in the required substantive fields). The comparison is
    intentionally strict byte-equality: any edit — even whitespace-only — moves
    the file out of "pristine" and into the (still exercised)
    populated-but-insufficient path, which stays ``blocked`` (K-1 / NFR-005).

    Args:
        content: The current on-disk content of the artifact being checked.
        template_content: The content of the template that was copied to
            scaffold the artifact.

    Returns:
        True iff ``content == template_content``.
    """
    return content == template_content


def is_substantive(
    file_path: Path,
    kind: Kind,
    *,
    mission_type: str = "software-dev",
    mission_dir: Path | None = None,
) -> bool:
    """Whether ``file_path`` holds the content its kind requires.

    Args:
        file_path: Path to the artifact file (spec.md or plan.md).
        kind: ``"spec"`` or ``"plan"``.
        mission_type: Selects the research question/scope and DR/AR/QR gate
            for research specs (a transitional, type-specific spec rule).
            Not read for plans.
        mission_dir: The Mission directory whose recorded definition the
            judgement reads; defaults to ``file_path``'s directory.

    Returns:
        For a spec, True iff it carries at least one structurally-required,
        non-placeholder requirement row. For a plan, True iff it meets what
        the recorded definition declares about ``plan.md``
        (:func:`describe_plan_gap`).

    Raises:
        ValueError: If ``kind`` is not one of ``{"spec", "plan"}``.
        OSError: If the file cannot be read.
    """
    mission_dir = file_path.parent if mission_dir is None else mission_dir
    if kind == "plan":
        return describe_plan_gap(file_path, frozen_definition(mission_dir)) is None
    if kind != "spec":
        raise ValueError(f"Unknown kind: {kind!r}")
    body = file_path.read_text(encoding="utf-8")
    # Transitional: the research spec gate is chosen by the Mission Type id
    # (a definition cannot yet declare what makes its spec filled in).
    if mission_type == "research":
        return _has_substantive_research_spec(body, mission_dir)
    return _has_substantive_fr_row(body)


def _git_commit_check_context(file_path: Path, repo_root: Path) -> tuple[Path, str] | None:
    """Return ``(git_cwd, tree_path)`` for committedness checks, or ``None``.

    Thin wrapper over the shared kernel seam :func:`kernel.paths.repo_tree_path`
    that maps the "file outside the repo" case (``ValueError``) to ``None`` — the
    sentinel ``is_committed`` reads as "cannot check, treat as uncommitted". The
    worktree-strip and forward-slash normalization (#2836) live in the kernel so
    this module and ``mission_finalize`` cannot drift.
    """
    try:
        return repo_tree_path(file_path, repo_root)
    except ValueError:
        return None


def _head_carries_path(git_cwd: Path, tree_path: str) -> bool:
    """Return True iff ``tree_path`` is tracked AND present at ``HEAD``."""
    try:
        if not is_tracked(git_cwd, tree_path):
            return False
        subprocess.run(
            ["git", "-C", str(git_cwd), "cat-file", "-e", f"HEAD:{tree_path}"],
            check=True,
            capture_output=True,
        )
        return True
    except (GitCommandError, subprocess.CalledProcessError, FileNotFoundError):
        # Committedness probe: any git failure reads as "not committed" (the
        # caller's documented "cannot check, treat as uncommitted").
        return False


def is_committed(
    file_path: Path,
    repo_root: Path,
    *,
    diagnostics: list[str] | None = None,
) -> bool:
    """Return True iff ``file_path`` is committed on the git surface it lives on.

    Single-surface check (FR-011): a file is "committed" iff it is tracked AND
    present at the ``HEAD`` of the git surface it physically resides on. The
    surface is derived from ``file_path`` itself via
    :func:`_git_commit_check_context` — a linked worktree (``.worktrees/<name>/``)
    is checked against that worktree's branch tree, the primary checkout against
    primary ``HEAD``.

    This collapses the former 3-leg OR (coordination-ref / HEAD /
    primary-target-branch). The OR was load-bearing only when a caller fed the
    PRIMARY-checkout path while the spec lived solely on the coordination
    branch — but the sole non-test caller (setup-plan) already feeds the
    READ-resolved ``spec_file``: since #2106 (gate-read-surface-completion)
    re-partitioned SPEC as a primary-kind, the caller now resolves SPEC to the
    PRIMARY dir for ALL topologies — both the coord-topology case (the coord
    worktree carries status events only, no planning artifacts) and the #1718
    create-window. The #1848 coord-deleted case never
    reaches this function — the read-path resolution upstream raises
    ``CoordinationBranchDeleted`` (a ``StatusReadPathNotFound``) and the caller
    exits before the commit check. So the read-resolved surface converges with
    the retired OR on every reachable cell (proven via the parametrized
    envelope + a live repro, NFR-003 behaviour-preserving).

    Args:
        file_path: The file to check for commit presence.
        repo_root: The repository root used to derive ``file_path``'s git
            surface (worktree-vs-primary) for the ``HEAD`` check.
        diagnostics: Optional sink — when provided, one human-readable line
            describing the surface checked is appended, annotated with
            hit/miss.

    Returns:
        ``True`` iff ``file_path`` is tracked and present at ``HEAD`` of its own
        git surface.
    """
    check_context = _git_commit_check_context(file_path, repo_root)
    if check_context is None:
        if diagnostics is not None:
            diagnostics.append(f"file outside repo_root {repo_root}: not committed")
        return False
    git_cwd, tree_path = check_context

    head_hit = _head_carries_path(git_cwd, tree_path)
    if diagnostics is not None:
        diagnostics.append(f"HEAD:{tree_path} (cwd={git_cwd}): {'hit' if head_hit else 'miss'}")
    return head_hit


# Kind: demoted — used only within this module; no cross-module src/
# from-import callers (WP01 harden-dead-symbol-gate-01KW0RJR).
__all__ = [
    "PLAN_ARTIFACT",
    "PlanRequirement",
    "describe_plan_gap",
    "is_committed",
    "is_pristine_scaffold",
    "is_substantive",
    "plan_requirement",
]
