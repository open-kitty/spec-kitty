"""Missions an earlier release created: how many there are, and where one on its own branch lives.

Core 4.0.0 runs a Mission only from the definition recorded in it at create
(ADR-0007 I-1). A Mission an earlier release created records none. This release
keeps such a Mission as an archive and continues none of them; it does not work out
which of them were finished (Operator ruling, 30 December 2026): that would mean
reading the status files of an earlier release, and nothing here does.

* :func:`earlier_release_mission_count` counts them for the one notice ``spec-kitty
  upgrade`` and ``spec-kitty init`` print when they bring a project across to this
  release (:func:`specify_cli.cli.commands.init.converge_existing_project`). It
  reads names only: which folders under ``kitty-specs/`` hold a ``meta.json``, and
  whether each holds a complete ``mission-type/`` record.
* :func:`branch_missions` lists every Mission that lives on its own Mission branch
  (``refs/heads/kitty/mission-*``, lane branches excluded), read from the branch tip
  through git and never checked out. ``spec-kitty mission-type record`` uses it to
  say which branch to switch to.
* :class:`InFlightMission` is the row the retired migration chain's stop text is
  written for (``specify_cli.upgrade.in_flight_stop``); nothing builds one any more.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "InFlightMission",
    "branch_missions",
    "earlier_release_mission_count",
]


@dataclass(frozen=True)
class InFlightMission:
    """An unfinished Mission with no recorded definition, and why it is unfinished."""

    slug: str
    reason: str

    def to_json(self) -> dict[str, str]:
        return {"mission": self.slug, "reason": self.reason}


def earlier_release_mission_count(repo_root: Path) -> int:
    """How many Missions in this checkout an earlier release created.

    A Mission folder is a direct child of ``kitty-specs/`` that holds a ``meta.json``.
    It comes from an earlier release when it holds no complete recorded Mission Type
    definition (``mission-type/``): every Mission this release creates records one at
    create. No status file and no ``meta.json`` content is read, so nothing is said
    about which of them are finished.
    """
    from runtime.next.mission_definition import record_is_complete
    from specify_cli.context.mission_resolver import iter_kitty_specs_children

    return sum(1 for child in iter_kitty_specs_children(repo_root) if (child / "meta.json").is_file() and not record_is_complete(child))


@dataclass(frozen=True)
class _BranchMission:
    """A Mission read from its own Mission branch (no checkout)."""

    slug: str
    branch: str
    meta: Mapping[str, Any]
    records_definition: bool
    problem: str | None = None

    @property
    def ref(self) -> str:
        return f"refs/heads/{self.branch}"

    def matches(self, handle: str) -> bool:
        return handle in {self.slug, str(self.meta.get("mid8") or ""), str(self.meta.get("mission_id") or "")}


def branch_missions(repo_root: Path) -> tuple[_BranchMission, ...]:
    """Every Mission whose own Mission branch records it, read from the branch tips (no checkout)."""
    from kernel.git.runner import GitCommandError, run_git
    from specify_cli.lanes.branch_naming import mission_branch_ref_glob, mission_dir_of_branch

    try:
        listing = run_git(repo_root, "for-each-ref", "--format=%(refname)", mission_branch_ref_glob())
    except GitCommandError:
        return ()
    found: list[_BranchMission] = []
    for ref in listing.stdout.decode("utf-8", "replace").split():
        branch = ref.removeprefix("refs/heads/")
        mission_dir = mission_dir_of_branch(branch)
        if mission_dir is None:  # a lane branch
            continue
        found.extend(_missions_on(repo_root, branch, mission_dir))
    return tuple(found)


def _missions_on(repo_root: Path, branch: str, mission_dir: str) -> list[_BranchMission]:
    """The Missions on ``branch`` whose ``meta.json`` names ``branch`` as their Mission branch."""
    from kernel.git.listing import tree_paths
    from kernel.git.runner import GitCommandError, run_git
    from runtime.next.mission_definition import FROZEN_DEFINITION_DIRNAME, record_names_are_complete

    ref = f"refs/heads/{branch}"
    try:
        paths = tree_paths(repo_root, ref, pathspecs=("kitty-specs",))
    except GitCommandError as exc:
        return [_BranchMission(mission_dir, branch, {}, False, f"branch {branch} cannot be read ({exc})")]
    names = [str(path) for path in paths]
    slugs = sorted({path.parts[1] for path in paths if len(path.parts) == 3 and path.parts[2] == "meta.json"})
    found: list[_BranchMission] = []
    for slug in slugs:
        try:
            meta = json.loads(run_git(repo_root, "show", f"{ref}:kitty-specs/{slug}/meta.json").stdout)
        except (GitCommandError, ValueError) as exc:
            found.append(_BranchMission(slug, branch, {}, False, f"its meta.json on {branch} cannot be read ({exc})"))
            continue
        if not isinstance(meta, dict) or meta.get("mission_branch") != branch:
            continue
        recorded = record_names_are_complete(names, f"kitty-specs/{slug}/{FROZEN_DEFINITION_DIRNAME}/")
        found.append(_BranchMission(slug, branch, meta, recorded))
    return found
