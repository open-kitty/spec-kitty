"""Project-level path-convention override reader (#3016, per-type sections #7748).

Reads the ``project.path_conventions`` subkey of ``.kittify/config.yaml`` and returns a validated,
remap-only override. Resolved AHEAD of mission-type doctrine defaults by
``validators.paths.validate_mission_paths`` (see ADR project-path-convention-override-precedes-doctrine),
the override lets a project whose real source layout is not ``src/`` (Django ``apps/``, Go ``internal/``,
a content repository's ``packs/``) be accepted honestly -- WITHOUT changing the blocking-by-default policy
established by #3783.

Two shapes live side by side under ``project.path_conventions``:

* **flat** -- ``<path-key>: <directory>``: applies to every mission type that declares the key;
* **per-type section** (#7748) -- ``<mission-type-id>: {<path-key>: <directory>, ...}``: applies to
  Missions of that type only. Per key the resolved directory is the per-type value, else the flat value,
  else the mission default; the merge itself happens at the accept seam
  (:meth:`ProjectPathConventions.for_mission_type`).

Fail-closed policy (FR-008): a malformed ``path_conventions`` *section* -- present but not a mapping, a
non-string / null value, an unknown key, or a malformed section for the Mission being accepted -- raises
:class:`PathConventionsConfigError`. Only the configuration relevant to that Mission is judged: the flat
overrides and the section keyed by its recorded Mission Type. Sections keyed by other ids are not judged,
and no roster of Mission Types is read (Afterimage R2, Operator ruling 24 Dec 2026): checking every id
against a catalogue needed the local ``.kittify/mission-types/`` store, which a governed project does not
use, or a live Charter, which acceptance must not need, and a Mission's own section must not turn invalid
because Charter later stops offering its type. A mistyped section id simply never applies. This is scoped to the section shape only: an absent
key, or a whole ``config.yaml`` that is missing/unreadable, returns an empty override (lenient), matching
the co-resident section readers (e.g. ``charter_runtime/preflight/config.py``).

Transitional limitation (4.0.0, Operator answer 21 December 2026): this project-local override,
including its per-type sections, takes precedence over the path conventions the Mission's recorded
definition declares at acceptance. It is project layout, not governance, and is kept for 4.0 as a
recorded exception to "a Mission runs only from its recorded definition".
"""

from __future__ import annotations

import warnings
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from specify_cli.mission import VALID_PATH_KEYS

# Only the runtime entry point and its return type are exported. ``ARTIFACT_ROUTED_KEYS`` is a
# module-internal constant and ``PathConventionsConfigError`` propagates as a typed exception (SC-007)
# rather than being caught by a co-resident src caller; both stay importable by name (tests reference
# them directly) without entering the exported surface, keeping the symbol-level dead-code gate honest.
__all__ = ["ProjectPathConventions", "load_project_path_conventions"]

# Keys whose mission default value is a mission artifact token (they resolve on the mission's
# ``feature_dir`` rather than the repo root). Overriding one would flip its resolution surface and drop
# the mission-surface artifact check — ``validators.paths`` decides routing from ``declared[key]`` — so
# they are excluded from the override vocabulary (C-010). ``deliverables`` (default value ``contracts/``)
# is the one such key: Core carries no built-in Mission Types any more (ADR-0007 I-2), so the set names the
# key a supplied definition's ``paths`` routes to a Mission artifact, not a census of bundled types.
ARTIFACT_ROUTED_KEYS: frozenset[str] = frozenset({"deliverables"})

# The section key, hoisted so the error/warning f-strings below don't repeat the literal (Sonar S1192).
_SECTION = "project.path_conventions"


class PathConventionsConfigError(ValueError):
    """Raised when the ``project.path_conventions`` section is malformed (FR-008)."""


class ProjectPathConventions(dict[str, str]):
    """The validated override: the flat mapping (this dict's content) plus per-type sections.

    A ``dict`` subclass so the flat form compares and copies exactly as the plain mapping this reader
    returned before per-type sections existed (backward compatible, NFR-002).
    """

    def __init__(
        self,
        flat: Mapping[str, str] | None = None,
        per_type: Mapping[str, Mapping[str, str]] | None = None,
    ) -> None:
        super().__init__(flat or {})
        self._per_type: Mapping[str, Mapping[str, str]] = MappingProxyType(
            {type_id: MappingProxyType(dict(section)) for type_id, section in (per_type or {}).items()}
        )

    @property
    def per_type(self) -> Mapping[str, Mapping[str, str]]:
        """Read-only per-mission-type sections, keyed by mission-type id."""
        return self._per_type

    def for_mission_type(self, mission_type: str | None) -> dict[str, str]:
        """The overrides for a Mission of ``mission_type``: per-type over flat, key by key.

        ``None`` (or a type with no section) yields the flat overrides only.
        """
        resolved = dict(self)
        if mission_type is not None:
            resolved.update(self._per_type.get(mission_type, {}))
        return resolved


def _validated_value(label: str, value: object) -> str:
    """Validate one override value; ``label`` is ``key`` (flat) or ``type.key`` (per-type)."""
    if not isinstance(value, str):
        raise PathConventionsConfigError(f"{_SECTION}.{label} must be a string directory, got {type(value).__name__}.")
    if not value.strip():
        # An empty/blank value collapses `Path("")` to the repo root under
        # `validate_mission_paths`, which always exists — silently defeating strict
        # enforcement (SC-006/SC-007) instead of naming the missing directory.
        raise PathConventionsConfigError(f"{_SECTION}.{label} must not be empty or blank.")
    normalized_value = value.strip()
    candidate = Path(normalized_value)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise PathConventionsConfigError(f"{_SECTION}.{label} must be a repo-relative path with no '..' traversal, got {value!r}.")
    return normalized_value


#: ``warnings.warn`` stack depths that point a deliverables warning at the caller of
#: :func:`load_project_path_conventions` (flat: warn <- _is_artifact_routed <- _split_section <-
#: load <- caller; per-type: one frame deeper, through _validated_per_type).
_FLAT_WARN_STACKLEVEL = 4
_SECTION_WARN_STACKLEVEL = 5


def _is_artifact_routed(key: str, label: str, *, stacklevel: int) -> bool:
    """Warn about (and report) an artifact-routed key, which is never overridable (C-010)."""
    if key not in ARTIFACT_ROUTED_KEYS:
        return False
    warnings.warn(
        f"{_SECTION}.{label} is ignored: {key!r} is artifact-routed and cannot be "
        "overridden (it would flip the artifact-resolution surface). See ADR "
        "project-path-convention-override-precedes-doctrine.",
        stacklevel=stacklevel,
    )
    return True


def _validated_section(type_id: str, section: object) -> dict[str, str]:
    """Validate one per-type section's inner keys and values (FR-004)."""
    if not isinstance(section, dict):
        raise PathConventionsConfigError(f"{_SECTION}.{type_id} must be a mapping of path-convention key to directory, got {type(section).__name__}.")
    validated: dict[str, str] = {}
    for key, value in section.items():
        label = f"{type_id}.{key}"
        if key not in VALID_PATH_KEYS:
            raise PathConventionsConfigError(f"Unknown path-convention key {label!r} in {_SECTION}. Known keys: {sorted(VALID_PATH_KEYS)}.")
        if _is_artifact_routed(str(key), label, stacklevel=_SECTION_WARN_STACKLEVEL):
            continue
        validated[str(key)] = _validated_value(label, value)
    return validated


def _is_section_candidate(key: object, value: object) -> bool:
    """Decide by the value's shape whether an entry is a per-type section (review cycle 1).

    A flat value is always a string, so every mapping value is a per-type section -- also under a
    key that is a path key as well (``documentation`` is both a path key and a mission-type id). A
    non-string under a key that is not a path key is a malformed section, never a flat typo.
    """
    return isinstance(value, dict) or (key not in VALID_PATH_KEYS and not isinstance(value, str))


def _split_section(section: Mapping[Any, Any]) -> tuple[dict[str, str], dict[str, object]]:
    """Split the section into validated flat overrides and raw per-type candidates."""
    flat: dict[str, str] = {}
    candidates: dict[str, object] = {}
    for key, value in section.items():
        if _is_section_candidate(key, value):
            candidates[str(key)] = value
            continue
        if key not in VALID_PATH_KEYS:
            raise PathConventionsConfigError(f"Unknown path-convention key {key!r} in {_SECTION}. Known keys: {sorted(VALID_PATH_KEYS)}.")
        if _is_artifact_routed(str(key), str(key), stacklevel=_FLAT_WARN_STACKLEVEL):
            continue
        flat[str(key)] = _validated_value(str(key), value)
    return flat, candidates


def _read_section(repo_root: Path) -> object:
    """Return the raw ``project.path_conventions`` value, or ``None`` when absent/unreadable (lenient)."""
    config_path = repo_root / ".kittify" / "config.yaml"
    if not config_path.exists():
        return None
    try:
        from ruamel.yaml import YAML

        yaml = YAML(typ="safe")
        data = yaml.load(config_path)
    except Exception:  # noqa: BLE001 — best-effort file read; a corrupt file never breaks accept.
        return None
    if not isinstance(data, dict):
        return None
    project = data.get("project")
    if not isinstance(project, dict):
        return None
    return project.get("path_conventions")


def load_project_path_conventions(repo_root: Path, *, mission_type: str | None = None) -> ProjectPathConventions:
    """Return the validated project ``path_conventions`` override (empty when absent).

    Reads ONLY the ``project.path_conventions`` subkey — never the whole ``project:`` block, which
    carries identity fields (``uuid``/``slug``, and ``node_id``/``build_id`` from an earlier release) that must not be rejected (C-011).
    Remap-only: an artifact-routed key (``deliverables``) is warned-and-ignored (C-010), flat or per-type;
    filtering to keys a given mission actually declares happens at the merge site in
    ``validate_mission_paths``.

    Args:
        repo_root: Repository root containing ``.kittify/config.yaml``.
        mission_type: The recorded Mission Type of the Mission being accepted; only its section is read
            and judged. ``None`` reads the flat overrides alone.

    Returns:
        The flat overrides (the mapping content) plus the Mission's own section (``per_type``).

    Raises:
        PathConventionsConfigError: the section is present but not a mapping, names a key outside
            :data:`specify_cli.mission.VALID_PATH_KEYS` (a typo), carries a non-string/null value, an
            empty/blank-string value (a bare ``Path("")`` collapses to the repo root, which always
            exists, silently defeating strict enforcement), or a value that is an absolute path or
            contains a ``..`` traversal segment (override values are repo-relative layout dirs only);
            or the Mission's own section is not a mapping or breaks any of the value rules above.
            Section-shape only — a missing or unreadable ``config.yaml`` is lenient and returns empty.
    """
    section = _read_section(repo_root)
    if section is None:
        return ProjectPathConventions()
    if not isinstance(section, dict):
        raise PathConventionsConfigError(f"{_SECTION} must be a mapping of path-convention key to directory, got {type(section).__name__}.")
    flat, candidates = _split_section(section)
    own = {mission_type: _validated_section(mission_type, candidates[mission_type])} if mission_type in candidates else {}
    return ProjectPathConventions(flat, own)
