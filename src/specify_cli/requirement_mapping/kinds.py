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
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from runtime.next.mission_definition import MissionDefinition, RequirementKind

__all__ = [
    "NO_REQUIREMENT_KINDS_NOTICE",
    "RequirementKinds",
]

#: The coverage values a declared kind may carry (Charter ADR-0092).
_GATED = "gated"
_REPORTED = "reported"
_UNTRACKED = "untracked"

#: Said whenever a Mission declares no requirement kinds, so coverage is never reported as complete over nothing.
NO_REQUIREMENT_KINDS_NOTICE = "This Mission Type declares no requirement kinds, so nothing in spec.md is a requirement ID and no work-package coverage applies."


@dataclass(frozen=True)
class RequirementKinds:
    """The requirement kinds one Mission declares, in declared order."""

    declared: tuple[RequirementKind, ...] = ()

    @classmethod
    def of(cls, definition: MissionDefinition | None) -> RequirementKinds:
        """The kinds ``definition`` declares; none when there is no definition."""
        return cls(definition.requirement_kinds if definition is not None else ())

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

    @property
    def prefixes(self) -> frozenset[str]:
        """Every declared ID prefix: the only kinds the grammar recognises for this Mission."""
        return frozenset(kind.prefix for kind in self.declared)

    def _with_coverage(self, coverage: str) -> frozenset[str]:
        return frozenset(kind.prefix for kind in self.declared if kind.coverage == coverage)

    @property
    def gated(self) -> frozenset[str]:
        return self._with_coverage(_GATED)

    @property
    def reported(self) -> frozenset[str]:
        return self._with_coverage(_REPORTED)

    @property
    def untracked(self) -> frozenset[str]:
        return self._with_coverage(_UNTRACKED)

    @property
    def is_empty(self) -> bool:
        return not self.declared

    def listing(self) -> str:
        """The declared prefixes for a message, in declared order: ``"FR, NFR, C or SC"``."""
        prefixes = [kind.prefix for kind in self.declared]
        if len(prefixes) <= 1:
            return "".join(prefixes)
        return f"{', '.join(prefixes[:-1])} or {prefixes[-1]}"

    def as_payload(self) -> list[dict[str, str]]:
        """The declared kinds as JSON-ready entries (``prefix``, ``term``, ``coverage``)."""
        return [{"prefix": kind.prefix, "term": kind.term, "coverage": kind.coverage} for kind in self.declared]
