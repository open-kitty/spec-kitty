"""Persisted meta.json keys written outside the mission metadata TypedDicts."""

from enum import StrEnum

COORDINATION_BRANCH_KEY = "coordination_branch"
TOPOLOGY_KEY = "topology"
FLATTENED_KEY = "flattened"
PR_BOUND_KEY = "pr_bound"
MISSION_ID_KEY = "mission_id"
MISSION_NUMBER_KEY = "mission_number"

#: How the stored ``topology`` was chosen (ADR 2026-11-06-3 Decision 4). Absent means a
#: legacy Mission, and a legacy Mission counts as settled (FR-057).
TOPOLOGY_SOURCE_KEY = "topology_source"
#: ``false`` only while a ``topology_source: default`` Mission is provisional; settlement
#: at the first ``finalize-tasks`` sets it ``true``. Written only for default creates.
TOPOLOGY_SETTLED_KEY = "topology_settled"
#: The write-once settlement record ``{rule, wp_count, code_lane_count, from, to, ...}``.
TOPOLOGY_DECISION_KEY = "topology_decision"
#: The commit the Mission branch was cut from (#7560), written once where the Mission branch
#: is created (the topic/protected mint, or the coordination-branch create; for a coordination
#: create the value equals ``coordination_branch_creation_base``). Absent on
#: Missions created earlier; ``consolidation.mission_base`` derives it then.
MISSION_BASE_SHA_KEY = "mission_base_sha"

COORDINATION_KEYS: frozenset[str] = frozenset({COORDINATION_BRANCH_KEY, TOPOLOGY_KEY, FLATTENED_KEY, PR_BOUND_KEY})
IDENTITY_KEYS: frozenset[str] = frozenset({MISSION_ID_KEY, MISSION_NUMBER_KEY})


class TopologySource(StrEnum):
    """The stored values of :data:`TOPOLOGY_SOURCE_KEY`."""

    EXPLICIT = "explicit"
    OWNED_CHECKOUT = "owned_checkout"
    DEFAULT = "default"


#: The ONE ``--topology`` help text, shared by ``agent mission create`` and ``specify``
#: (FR-059).
TOPOLOGY_HELP = (
    "Mission shape: single_branch | lanes | coord | lanes_with_coord. "
    "Default (no --topology): create makes one Mission branch (kitty/mission-<slug>-<mid8>), "
    "on any target, and checks it out in the Mission's own worktree (.worktrees/<slug>-<mid8>-coord); "
    "your checkout stays as it is. The first finalize-tasks then settles the "
    "shape by size: single_branch for at most 2 work packages or at most 1 code lane, "
    "else lanes_with_coord with the topic branch as the coordination branch. "
    "lanes and coord are produced only by an explicit --topology. To work in your own checkout "
    "instead, pass --topology single_branch: on a protected target it switches the checkout to a "
    "Mission branch, on any other it writes straight to the target. An explicit value "
    "always wins and is settled at create (--owned-checkout implies single_branch)."
)
