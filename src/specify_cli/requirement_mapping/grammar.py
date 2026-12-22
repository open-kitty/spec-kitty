"""The single requirement-ID grammar authority (C-001).

Every product-code surface that recognises, canonicalises or tokenises a
requirement ID -- the planning hand-off, ``map-requirements``,
``finalize-tasks`` (including its tasks.md fallback reader), the runtime
readiness check and the merge-cleanup retention reader's constraint-row
check -- reads IDs through this module and this module alone. No other
product module may compile a requirement-ID pattern, change an ID's case,
or tokenise a ``requirement_refs`` value; that boundary is enforced by
``tests/architectural/test_requirement_id_grammar_single_source.py``.

See ``kitty-specs/requirement-id-grammar-01M3NRCA/data-model.md`` and
``kitty-specs/requirement-id-grammar-01M3NRCA/contracts/grammar.md`` for the
grammar contract:

    id         := [qualifier "#"] kind "-" digits [suffix]
    kind       := a prefix the Mission's Mission Type declares
                  (``requirement_kinds``, Charter ADR-0092; #8389)
                                                        ; input case-insensitive
    digits     := DIGIT+                              ; verbatim, width significant
    suffix     := LOWER_LETTER                         ; spec scan: lowercase only
                                                        ; ref matching: either case
    qualifier  := slug                                 ; foreign citation, never resolved
    slug       := [a-z0-9][a-z0-9-]* ["-" 8[0-9A-Z]]    ; optional mid8 tail

Core holds no requirement kind of its own. Every function below takes the
declared prefix set (:attr:`specify_cli.requirement_mapping.kinds.
RequirementKinds.prefixes`), and every pattern is generated from it by
:func:`_patterns` and compiled once per prefix set through
:mod:`kernel._safe_re` (RE2, C-005): no lookbehind, no lookahead, no
backreferences. An empty prefix set matches nothing: there is no default
kind set. Case-insensitivity is scoped to the kind only (``(?i:...)``);
nothing here passes a global ``IGNORECASE`` flag, because that would leak
into the suffix and the qualifier's slug/mid8 classes.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from kernel._safe_re import re
from kernel.requirement_kind_vocabulary import REQUIREMENT_PREFIX_PATTERN

if TYPE_CHECKING:
    from collections.abc import Set as AbstractSet
    from re import Match, Pattern

__all__ = [
    "RequirementId",
    "Accepted",
    "Rejected",
    "RefVerdict",
    "parse",
    "canonical",
    "find_all",
    "is_compound_tail",
    "tokenize_refs",
    "blank_html_comments",
    "classify",
    "declared_shape_patterns",
    "declared_table_row",
    "declared_heading",
    "declared_list_item",
    "malformed_declared_lead",
    "MALFORMED",
    "UNDECLARED_KIND",
    "UNKNOWN_SPEC_ID",
    "FOREIGN_QUALIFIED",
    "FAILING_REASONS",
    "RULE_TEXT",
]

#: A requirement kind is the ID prefix a Mission Type declares (``[A-Z]{1,8}``).
Kind = str

#: The shape a declared prefix must have (the definition reader refuses any
#: other); checked again here because a prefix is spliced into a pattern.
_PREFIX_SHAPE: Pattern[str] = re.compile(REQUIREMENT_PREFIX_PATTERN)

#: The kind alternation when the Mission declares no kind: a class no
#: character belongs to, so every pattern built from it matches nothing.
_NO_KIND = r"[^\s\S]"

#: Requirement-ID slug qualifier: lowercase-word-joined, optional 8-char mid8 tail.
_SLUG = r"[a-z0-9][a-z0-9-]*(?:-[0-9A-Z]{8})?"

#: The leads of the four declared shapes, in :func:`declared_shape_patterns`
#: order: a table row's id cell (optional **bold**/~~strike~~ wrapper), a
#: heading naming the id, a bulleted / numbered list item (bold optional),
#: and a bold id leading a bare paragraph.
_TABLE_LEAD = r"^\s*\|\s*(?:\*\*|~~){0,2}"
_HEADING_LEAD = r"^#{1,6}\s*"
_LIST_LEAD = r"^\s*(?:[-*]|\d+\.)\s*\*{0,2}"
_BOLD_LEAD = r"^\s*\*\*"


@dataclass(frozen=True)
class _Patterns:
    """Every compiled pattern of one declared prefix set."""

    strict_ref: Pattern[str]
    token_lower_suffix: Pattern[str]
    token_any_suffix: Pattern[str]
    declared_shapes: tuple[Pattern[str], ...]
    malformed_lead: Pattern[str]


def _prefix_key(prefixes: AbstractSet[str]) -> tuple[str, ...]:
    """The prefix set as a cache key, longest first so no prefix shadows a longer one."""
    for prefix in prefixes:
        if _PREFIX_SHAPE.fullmatch(prefix) is None:
            raise ValueError(f"requirement-ID prefix {prefix!r} must be 1 to 8 capital letters")
    return tuple(sorted(prefixes, key=lambda prefix: (-len(prefix), prefix)))


@lru_cache(maxsize=64)
def _patterns(key: tuple[str, ...]) -> _Patterns:
    """Compile every requirement-ID pattern for the declared prefixes ``key`` (the one generator, C-001)."""
    kind_alt = "|".join(key) if key else _NO_KIND
    qualified = rf"(?:(?P<mission>{_SLUG})#)?(?P<kind>(?i:{kind_alt}))-(?P<digits>\d+)"
    declared_core = rf"(?i:{kind_alt})-\d+(?:[a-z])?"
    return _Patterns(
        strict_ref=re.compile(rf"^{qualified}(?P<suffix>[a-zA-Z])?$"),
        token_lower_suffix=re.compile(rf"\b{qualified}(?P<suffix>(?-i:[a-z]))?\b"),
        token_any_suffix=re.compile(rf"\b{qualified}(?P<suffix>[a-zA-Z])?\b"),
        declared_shapes=(
            # The match ends after the id cell's closing ``|``, so
            # ``line[match.end():]`` is the row's remaining cells.
            re.compile(rf"{_TABLE_LEAD}({declared_core})(?:\*\*|~~){{0,2}}\s*\|"),
            re.compile(rf"{_HEADING_LEAD}({declared_core})\b"),
            re.compile(rf"{_LIST_LEAD}({declared_core})\b"),
            re.compile(rf"{_BOLD_LEAD}({declared_core})\b"),
        ),
        # A kind-prefixed lead in a declared position, uppercase-kind-only and
        # case-sensitive (FR-013). This is a LOCATOR: it finds the candidate
        # lead token; a caller then checks ``parse(lead) is None`` to decide
        # malformed-ness (RE2 has no negative lookahead, so "does not
        # full-match" cannot live inside the pattern itself). The captured
        # charset ``[A-Za-z0-9_.-]`` stops at the first other character
        # (analysis B6), so ``FR-009's``, ``FR-001/FR-002`` and
        # ``FR-002–FR-006`` each capture a well-formed lead and do not error.
        malformed_lead=re.compile(
            rf"^(?:{_TABLE_LEAD[1:]}|{_HEADING_LEAD[1:]}|{_LIST_LEAD[1:]}|{_BOLD_LEAD[1:]})"
            rf"(?P<lead>(?:{kind_alt})[-_][0-9A-Z][A-Za-z0-9_.\-]*)"
        ),
    )


def _compiled(prefixes: AbstractSet[str]) -> _Patterns:
    return _patterns(_prefix_key(prefixes))


# --------------------------------------------------------------------------- #
# RequirementId value object.
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class RequirementId:
    """A parsed requirement ID (C-001 value object).

    Equality and hashing are the dataclass default over the canonical tuple
    ``(kind, digits, suffix, mission)`` -- exactly the fields declared here,
    per ``data-model.md``. ``kind`` is the declared prefix, uppercase.
    """

    kind: Kind
    digits: str
    suffix: str | None = None
    mission: str | None = None

    @property
    def canonical(self) -> str:
        """The unqualified canonical string: kind uppercase, suffix lowercase."""
        return f"{self.kind}-{self.digits}{self.suffix or ''}"

    @property
    def is_foreign(self) -> bool:
        return self.mission is not None

    def __str__(self) -> str:
        """The qualified form when foreign, else the bare canonical string."""
        if self.mission is not None:
            return f"{self.mission}#{self.canonical}"
        return self.canonical


def _requirement_id(match: Match[str]) -> RequirementId:
    suffix = match.group("suffix")
    return RequirementId(
        kind=match.group("kind").upper(),
        digits=match.group("digits"),
        suffix=suffix.lower() if suffix else None,
        mission=match.group("mission"),
    )


# --------------------------------------------------------------------------- #
# parse / canonical -- ref-matching (suffix case-tolerant either way).
# --------------------------------------------------------------------------- #


def parse(token: str, *, prefixes: AbstractSet[str]) -> RequirementId | None:
    """Strict full-match on *token* (qualifier optional, suffix case-tolerant).

    Only a declared prefix is a kind: ``FR-001`` is not a requirement ID of a
    Mission that does not declare ``FR``. Used for ``map-requirements``
    input, WP ref classification, and the consolidation retention
    constraint-row check.
    """
    match = _compiled(prefixes).strict_ref.fullmatch(token)
    return _requirement_id(match) if match is not None else None


def canonical(token: str, *, prefixes: AbstractSet[str]) -> str | None:
    """The canonical string for *token* (qualified when *token* was), or ``None``."""
    requirement_id = parse(token, prefixes=prefixes)
    return str(requirement_id) if requirement_id is not None else None


# --------------------------------------------------------------------------- #
# find_all -- token-boundary scan over free text (declared/prose/refs).
# --------------------------------------------------------------------------- #

_COMPOUND_TAIL: Pattern[str] = re.compile(r"^[-.][A-Za-z0-9]")
_INVALID_QUALIFIER_LEAD: Pattern[str] = re.compile(r"[#.]$")


def is_compound_tail(text: str, end: int) -> bool:
    """True when a token boundary is immediately followed by a
    ``-<letter|digit>`` or a ``.<letter|digit>``.

    ``FR-008-mandated`` is not an ID in prose and not well-formed in a
    declared position (contract: token boundary + in-code compound check,
    no lookahead). ``FR-002.3`` is likewise not an ID: the grammar has no
    dotted-tail form, so a following ``.`` + alphanumeric (a dotted
    sub-requirement id, e.g. ``FR-002.3``, ``### FR-001.1 Title``,
    ``**FR-004.1** x``) must drop the whole token rather than silently
    truncate it to the well-formed prefix (``FR-002``) -- truncation would
    let a spec-scan/declared-id consumer accept a token the setup-plan lint
    (:mod:`specify_cli.requirement_mapping.lint`, which reads the same
    ``.``-inclusive lead charset) refuses as malformed, disagreeing about
    what the document declares. A sentence-final period is NOT a dotted
    tail: ``.`` followed by whitespace or end-of-string (``see FR-001.``)
    leaves nothing alphanumeric for this check to match, so it still yields
    ``FR-001``. Public: reused by :func:`find_all` and by the
    declared-shape scan in ``requirement_mapping/__init__.py``.
    """
    return _COMPOUND_TAIL.match(text[end : end + 2]) is not None


def _has_invalid_qualifier_prefix(text: str, match: Match[str]) -> bool:
    """True when *match*'s start reveals a leaked or truncated qualifier (FR-009).

    ``#`` is itself a non-word character, so ``\\b`` holds right after it: when
    a slug fails the qualifier grammar (an uppercase letter, an underscore,
    ...), the optional qualifier group backs off to zero-width and the match
    silently restarts as a LOCAL id right after the dropped ``#``
    (``Other-Mission#FR-001`` / ``other_mission#FR-001`` -> local ``FR-001``).
    And when a qualifier DID capture (``match.group("mission")`` is set), a
    leading ``.`` right before the captured slug means a longer run was
    silently truncated to a shorter, wrong qualifier (``x.y#FR-001`` ->
    foreign ``y#FR-001`` instead of not-an-id). Mirrors :func:`is_compound_tail`:
    plain text indexing, no lookbehind.
    """
    if match.start() == 0:
        return False
    lead = text[match.start() - 1 : match.start()]
    if _INVALID_QUALIFIER_LEAD.match(lead) is None:
        return False
    return lead == "#" or match.group("mission") is not None


def find_all(text: str, *, spec_scan: bool, prefixes: AbstractSet[str]) -> list[RequirementId]:
    """Every ID token of a declared kind in *text*, with the qualifier consumed.

    ``spec_scan=True`` recognises only a lowercase suffix (spec scanning);
    ``spec_scan=False`` is case-tolerant on the suffix (ref-item matching).
    A compound tail (``-mandated``, ``-mission``) drops the token entirely,
    and so does a leaked or truncated qualifier (FR-009): a match whose
    start is preceded by ``#`` (a failed qualifier attempt silently
    dropped), or whose captured qualifier is preceded by ``.`` (a truncated
    slug), is never a local or foreign id -- the whole ``...#ID`` run is
    dropped. A token whose prefix is not declared is not found at all.
    """
    patterns = _compiled(prefixes)
    pattern = patterns.token_lower_suffix if spec_scan else patterns.token_any_suffix
    return [
        _requirement_id(match) for match in pattern.finditer(text) if not is_compound_tail(text, match.end()) and not _has_invalid_qualifier_prefix(text, match)
    ]


# --------------------------------------------------------------------------- #
# tokenize_refs -- raw frontmatter value -> raw string tokens (case preserved).
# --------------------------------------------------------------------------- #

_TOKEN_SPLIT: Pattern[str] = re.compile(r"[,\s]+")


def _split_scalar(value: str) -> list[str]:
    return [token for token in _TOKEN_SPLIT.split(value) if token.strip()]


def tokenize_refs(value: object) -> list[str]:
    """Raw tokens from a frontmatter ``requirement_refs`` value.

    A list keeps its ``str`` items verbatim; a non-``str`` item becomes
    ``<NON_STRING:...>``. A scalar string is split on ``[,\\s]+``. Case is
    preserved so diagnostics can show exactly what was written.
    """
    tokens: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                tokens.extend(_split_scalar(item))
            else:
                tokens.append(f"<NON_STRING:{item}>")
    elif isinstance(value, str):
        tokens.extend(_split_scalar(value))
    return tokens


# --------------------------------------------------------------------------- #
# Declared shapes + the malformed-declared-lead locator.
# --------------------------------------------------------------------------- #


def declared_shape_patterns(prefixes: AbstractSet[str]) -> tuple[Pattern[str], ...]:
    """The four declared shapes over the declared prefixes, the id in group 1.

    In order: a table row (:func:`declared_table_row`), an id-naming heading
    (``### FR-001`` / ``### FR-001: Title``, :func:`declared_heading`), a
    bulleted / numbered list item (:func:`declared_list_item`), and a bold id
    leading a bare paragraph.
    """
    return _compiled(prefixes).declared_shapes


def declared_table_row(prefixes: AbstractSet[str]) -> Pattern[str]:
    """A table row whose id cell is group 1; the match ends after the id cell's closing ``|``."""
    return declared_shape_patterns(prefixes)[0]


def declared_heading(prefixes: AbstractSet[str]) -> Pattern[str]:
    """A heading whose lead is the id, group 1."""
    return declared_shape_patterns(prefixes)[1]


def declared_list_item(prefixes: AbstractSet[str]) -> Pattern[str]:
    """A bulleted / numbered list item whose lead (bold optional) is the id, group 1."""
    return declared_shape_patterns(prefixes)[2]


def malformed_declared_lead(prefixes: AbstractSet[str]) -> Pattern[str]:
    """The locator of a declared-kind lead in a declared position (group ``lead``), FR-013."""
    return _compiled(prefixes).malformed_lead


# --------------------------------------------------------------------------- #
# blank_html_comments -- position-preserving comment blanking.
# --------------------------------------------------------------------------- #

_HTML_COMMENT_TERMINATED: Pattern[str] = re.compile(r"(?s)<!--.*?-->")
_HTML_COMMENT_UNTERMINATED: Pattern[str] = re.compile(r"(?s)<!--.*")


def _blank_span(match: Match[str]) -> str:
    return "".join(ch if ch == "\n" else " " for ch in match.group(0))


def blank_html_comments(text: str) -> str:
    """*text* with every ``<!-- ... -->`` span replaced by spaces.

    Newlines inside the span are kept, so line count and character
    positions are preserved. An unterminated ``<!--`` blanks to the end of
    the text.
    """
    text = _HTML_COMMENT_TERMINATED.sub(_blank_span, text)
    return _HTML_COMMENT_UNTERMINATED.sub(_blank_span, text)


# --------------------------------------------------------------------------- #
# classify / RefVerdict -- the shared FR-019 verdict table.
# --------------------------------------------------------------------------- #

MALFORMED = "malformed"
#: Well-formed under the ID shape every Mission Type shares (a ``[A-Z]{1,8}``
#: prefix), but its prefix is not a kind this Mission's type declares (#8389).
UNDECLARED_KIND = "undeclared_kind"
UNKNOWN_SPEC_ID = "unknown_spec_id"
FOREIGN_QUALIFIED = "foreign_qualified"
FAILING_REASONS: frozenset[str] = frozenset({MALFORMED, UNDECLARED_KIND, UNKNOWN_SPEC_ID})

#: The ID shape of any kind a Mission Type could declare: the declared-prefix
#: rule in place of the declared alternation. Read only to tell an undeclared
#: kind from a malformed token; it never makes a token a requirement ID.
_ANY_DECLARABLE_ID: Pattern[str] = re.compile(rf"^(?:(?P<mission>{_SLUG})#)?(?i:{REQUIREMENT_PREFIX_PATTERN})-\d+[a-zA-Z]?$")

RULE_TEXT = "<kind>-<digits>[<lowercase letter>]"


@dataclass(frozen=True)
class Accepted:
    """A ref that parsed, is unqualified and is in the declared set."""

    requirement_id: RequirementId


@dataclass(frozen=True)
class Rejected:
    """A ref the grammar could not accept, with exactly one reason."""

    raw: str
    reason: str


RefVerdict = Accepted | Rejected


def classify(raw: str, declared: AbstractSet[str], *, prefixes: AbstractSet[str]) -> RefVerdict:
    """Apply the FR-019 verdict table to *raw* against the *declared* canonical-ID set.

    Order: does not parse under the declared kinds -> ``foreign_qualified``
    when it is a qualified citation of any declarable kind (another Mission's
    kinds are its own; never fails), ``undeclared_kind`` when it is
    well-formed for a kind this Mission's type does not declare, else
    ``malformed``; has a qualifier -> ``foreign_qualified``; not in
    ``declared`` by canonical form -> ``unknown_spec_id``; otherwise accepted.
    """
    requirement_id = parse(raw, prefixes=prefixes)
    if requirement_id is None:
        shape = _ANY_DECLARABLE_ID.fullmatch(raw)
        if shape is None:
            return Rejected(raw, MALFORMED)
        return Rejected(raw, FOREIGN_QUALIFIED if shape.group("mission") else UNDECLARED_KIND)
    if requirement_id.mission is not None:
        return Rejected(raw, FOREIGN_QUALIFIED)
    if requirement_id.canonical not in declared:
        return Rejected(raw, UNKNOWN_SPEC_ID)
    return Accepted(requirement_id)
