"""The inputs of the review-context block, built once for both review entry points (#7578, FR-012).

``spec-kitty next`` (``runtime.next.prompt_builder``) and ``agent action review``
(``cli.commands.agent.workflow_executor``) print the same block. :func:`review_context_inputs`
is the one builder of what it renders: the work package's review range and its cited
requirements. The Mission's ``spec.md`` is read through the placement seam with the caller's
owned checkout, so an owned Mission is read from its own checkout on both paths. A spec that
cannot be read cites nothing as declared (NFR-004); nothing here raises for it.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from mission_runtime import MissionArtifactKind, OwnedCheckout, placement_seam
from runtime.next.mission_definition import MissionDefinitionError
from specify_cli.requirement_mapping import RequirementKinds
from specify_cli.requirement_mapping.text import CitedRequirement, Resolution, resolve_requirement_texts
from specify_cli.review.wp_range import WpReviewRange, resolve_wp_review_range

__all__ = ["cited_requirements", "review_context_inputs"]

_SPEC_FILENAME = "spec.md"


def _spec_text(repo_root: Path, mission_slug: str, owned: OwnedCheckout | None) -> tuple[str, Path | None]:
    """The Mission's ``spec.md`` through the placement seam and its directory, or ``("", None)`` when it cannot be read."""
    try:
        spec_dir = placement_seam(repo_root, mission_slug, owned=owned).read_dir(MissionArtifactKind.SPEC)
        return (spec_dir / _SPEC_FILENAME).read_text(encoding="utf-8"), spec_dir
    except (OSError, UnicodeError, ValueError):
        return "", None


def cited_requirements(
    repo_root: Path,
    mission_slug: str,
    requirement_refs: Sequence[str],
    *,
    owned: OwnedCheckout | None = None,
) -> tuple[CitedRequirement, ...]:
    """*requirement_refs* resolved against the Mission's spec and declared kinds.

    An unreadable spec cites nothing as declared (NFR-004). An unreadable
    recorded definition is shown as such on every citation (#8389): its
    kinds are unknown, so no citation is presented as undeclared.
    """
    spec_text, spec_dir = _spec_text(repo_root, mission_slug, owned)
    try:
        kinds = RequirementKinds.for_mission(spec_dir) if spec_dir is not None else RequirementKinds()
    except MissionDefinitionError as exc:
        return tuple(dict.fromkeys(CitedRequirement(ref=ref, resolution=Resolution.DEFINITION_UNREADABLE, text=str(exc)) for ref in requirement_refs))
    cited: tuple[CitedRequirement, ...] = resolve_requirement_texts(spec_text, list(requirement_refs), kinds=kinds)
    return cited


def review_context_inputs(
    repo_root: Path,
    mission_slug: str,
    wp_id: str,
    *,
    owned_files: Sequence[str],
    requirement_refs: Sequence[str],
    owned: OwnedCheckout | None = None,
) -> tuple[WpReviewRange, tuple[CitedRequirement, ...]]:
    """The review range of *wp_id* and its cited requirements: what the review-context block renders."""
    review_range = resolve_wp_review_range(repo_root, mission_slug, wp_id, owned_files=owned_files, owned=owned)
    cited = cited_requirements(repo_root, mission_slug, requirement_refs, owned=owned)
    return review_range, cited
