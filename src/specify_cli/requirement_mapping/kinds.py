"""The requirement kinds a Mission's Mission Type declares (Charter ADR-0092, #8389).

Core holds no requirement kind of its own. Which ID prefixes are requirement
IDs, and what coverage each kind asks for, comes only from the
``requirement_kinds`` list of the definition the Mission recorded at create
(:func:`runtime.next.mission_definition.frozen_definition`):

* ``gated``: every declared ID of the kind must be mapped to a work package
  before ``finalize-tasks`` passes;
* ``reported``: declared IDs are counted and shown with the work packages that
  cite them, and never block;
* ``untracked``: declared IDs are recognised and citable, with no coverage
  expectation.

A Mission Type that declares no kinds, or a Mission with no recorded
definition, has none: nothing is a requirement ID and there is no default set.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING

from kernel.requirement_kind_vocabulary import COVERAGE_GATED, COVERAGE_REPORTED, COVERAGE_UNTRACKED

if TYPE_CHECKING:
    from pathlib import Path

    from runtime.next.mission_definition import MissionDefinition, RequirementKind

__all__ = [
    "NO_RECORDED_DEFINITION_NOTICE",
    "NO_REQUIREMENT_KINDS_NOTICE",
    "RequirementKinds",
]

#: Said whenever a Mission's type declares no requirement kinds, so coverage is never reported as complete over nothing.
NO_REQUIREMENT_KINDS_NOTICE = "This Mission Type declares no requirement kinds, so nothing in spec.md is a requirement ID and no work-package coverage applies."
#: Said instead when the Mission recorded no Mission Type definition at all.
NO_RECORDED_DEFINITION_NOTICE = "This Mission recorded no Mission Type definition, so nothing in spec.md is a requirement ID and no work-package coverage applies."


@dataclass(frozen=True)
class RequirementKinds:
    """The requirement kinds one Mission declares, in declared order.

    Also the one home of what Core makes of the declared coverage (Charter
    ADR-0092): which kinds a work package must cite, which a substantive spec
    needs a row of, and which a bare-prose mention of is a lost requirement.
    ``recorded`` is False for a Mission that recorded no definition: it has no
    kinds either, but its notice says why.
    """

    declared: tuple[RequirementKind, ...] = ()
    recorded: bool = True

    @classmethod
    def of(cls, definition: MissionDefinition | None) -> RequirementKinds:
        """The kinds ``definition`` declares; none, and not recorded, when there is no definition."""
        if definition is None:
            return cls((), recorded=False)
        return cls(definition.requirement_kinds)

    @classmethod
    def for_mission(cls, feature_dir: Path) -> RequirementKinds:
        """The kinds the Mission in ``feature_dir`` recorded at create.

        Raises:
            runtime.next.mission_definition.MissionDefinitionError: the recorded
                definition cannot be read. An unreadable record is never read as
                a Mission that declares no kinds.
        """
        # Imported here: the definition reader's import chain reaches this package
        # (``specify_cli.status`` reads the grammar), so a module-level import cycles.
        from runtime.next.mission_definition import frozen_definition

        return cls.of(frozen_definition(feature_dir))

    @cached_property
    def prefixes(self) -> frozenset[str]:
        """Every declared ID prefix: the only kinds the grammar recognises for this Mission."""
        return frozenset(kind.prefix for kind in self.declared)

    def _with_coverage(self, *coverages: str) -> frozenset[str]:
        return frozenset(kind.prefix for kind in self.declared if kind.coverage in coverages)

    @cached_property
    def gated(self) -> frozenset[str]:
        """Kinds whose every declared ID must be mapped to a work package."""
        return self._with_coverage(COVERAGE_GATED)

    @cached_property
    def reported(self) -> frozenset[str]:
        """Kinds whose declared IDs are counted and shown, never blocking."""
        return self._with_coverage(COVERAGE_REPORTED)

    @cached_property
    def untracked(self) -> frozenset[str]:
        """Kinds whose declared IDs are citable, with no coverage expectation."""
        return self._with_coverage(COVERAGE_UNTRACKED)

    @property
    def requires_wp_citation(self) -> bool:
        """Whether every work package must cite at least one requirement: only where a kind is gated."""
        return bool(self.gated)

    @property
    def substantive_kinds(self) -> frozenset[str]:
        """The kinds a substantive spec needs one populated row of each (ADR-0092 decision 7): the gated ones."""
        return self.gated

    @cached_property
    def bare_prose_kinds(self) -> frozenset[str]:
        """The kinds whose undeclared bare-prose mention is a lost requirement: gated and untracked.

        A ``reported`` kind (a success criterion) is routinely mentioned in prose
        without being restated, so its mention is not a candidate.
        """
        return self._with_coverage(COVERAGE_GATED, COVERAGE_UNTRACKED)

    @property
    def is_empty(self) -> bool:
        return not self.declared

    @property
    def notice(self) -> str | None:
        """Why this Mission has no requirement ID, or ``None`` when it declares kinds."""
        if not self.is_empty:
            return None
        return NO_REQUIREMENT_KINDS_NOTICE if self.recorded else NO_RECORDED_DEFINITION_NOTICE

    def with_notice(self, warnings: list[str]) -> list[str]:
        """``warnings`` with :attr:`notice` first when the Mission has no requirement kinds."""
        return [self.notice, *warnings] if self.notice is not None else list(warnings)

    def listing(self, prefixes: frozenset[str] | None = None, *, conjunction: str = "or") -> str:
        """Declared prefixes for a message, in declared order: ``"FR, NFR, C or SC"``.

        ``prefixes`` narrows the listing to those kinds; ``conjunction`` joins the last two.
        """
        named = [kind.prefix for kind in self.declared if prefixes is None or kind.prefix in prefixes]
        if len(named) <= 1:
            return "".join(named)
        return f"{', '.join(named[:-1])} {conjunction} {named[-1]}"

    def as_payload(self) -> list[dict[str, str]]:
        """The declared kinds as JSON-ready entries (``prefix``, ``term``, ``coverage``)."""
        return [{"prefix": kind.prefix, "term": kind.term, "coverage": kind.coverage} for kind in self.declared]
