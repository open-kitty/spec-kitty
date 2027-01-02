# Discovery findings

Basis: three read-only sweeps of the source (create/finalize/accept/consolidate; implement/review/status; prompts, docs and tests) and my own reading of the modules named below. Statements marked *inferred* were read from code, not reproduced. An earlier spike (Mission branch held by `.worktrees/<slug>-<mid8>-coord`, root on `main`) reproduced R-3 and R-4.

## Decisions

- **R-1. The Mission branch gets its checkout at create, at the path the coordination worktree already uses** (`CoordinationWorkspace`, `.worktrees/<slug>-<mid8>-coord`). Readers already find a Mission there (`coord_worktree_mission_names`, `_coord_worktree_mission_dir`); the spike showed that another path is not recognised. Settling to `lanes_with_coord` then needs no checkout move: the worktree that settlement would build exists.
- **R-2. Which checkout applies is read from git, not stored.** `non_lane_checkout_holding_branch` answers which checkout holds the Mission branch. Root holds it: a Mission created by an earlier release, or an explicit one; everything keeps today's behaviour. No new `meta.json` key. `create_return_branch` is recorded only when create moved the root checkout, so its absence already tells the two layouts apart when no checkout holds the branch.
- **R-3. The explicit way to work in the root checkout is `--topology single_branch`, which exists.** It already says "one branch, no worktree", already records `topology_source: explicit`, and its switch was ruled on 2026-12-03 (#7979, #7980). A second option would add a third layout to keep working. Rejected: a new flag `--in-root-checkout`.
- **R-4. `--start-branch <b>` and an explicit topology still switch the root checkout.** The user names the branch there; that is the explicit authorisation the ruling of 2026-12-10 asks for.
- **R-5. Readers first, create last.** Files, status and commits already follow the holder. Work-package execution, accept, consolidate, settlement's undo and discard do not. Changing create before them would let a landing miss uncommitted code and let settlement's undo remove the Mission's only checkout.
- **R-6. The `--owned-checkout` seam is not reused.** It refuses a registered `-coord` worktree (`OWNED_CHECKOUT_IS_MISSION_WORKTREE`), refuses `agent action implement`, and requires the caller to stand in the worktree. The reusable seam is `planning_lane_target` with `MISSION_BRANCH_CHECKOUT_KIND`.

## Evidence: what does not follow the holder today

| Area | Site | Consequence when a worktree holds the branch |
|---|---|---|
| Status identity | `status/read_surface.py::_locate_mission` | holder known for explicit Missions only; finalize of a one-WP Mission fails "names no mission_id" (reproduced) |
| Settlement | `lanes/topology_settlement.py::_check_branches`, `_check_coord_worktree_absent`, `_CoordPlan` | refuses a large Mission (reproduced); its undo would remove the worktree (*inferred*) |
| Work packages | `workspace/context.py::planning_mission_branch_target` exempts `single_branch` | every WP resolves to root; implement refuses `WRITE_CHECKOUT_WRONG_BRANCH` and advises a checkout git refuses |
| Occupancy | `lanes/checkout_occupancy.py::_writers_in_write_checkout` returns nothing for any checkout but root | two WPs of a Mission can run in one checkout unseen |
| Target branch | `_ensure_target_branch_checked_out` (workflow, tasks_shared) returns root's branch | pre-review diff and done-ancestry judged against the user's branch |
| Accept | `acceptance/__init__.py` code-dirt check reads root | uncommitted code in the worktree is not seen |
| Consolidate | `entry_preflight.py` cleanliness; `phase_advance.py` re-anchor; `phase_teardown.py` cleanup | uncommitted work omitted silently; landed metadata may miss the target; worktree and branch leak |
| Discard | `cli/commands/mission_type.py::_discard_minted_single_branch` | may switch root; branch delete refused by git |
| Verdict | `mission_branch_context.py` `matches_target` compares the caller's checkout | the recorded tasks prompt stops when it is false; existing Missions carry a copy of that prompt, so Core must answer for the checkout that holds the branch |
| Duplicates | `mission_creation_duplicates.py` reads root's `kitty-specs` | a second Mission with the same slug is not noticed |

## Open questions

- Whether the locator fix alone makes a one-WP finalize pass: settled by the first work package's test.
- Upstream: about 30 location lines in Open Packs' step prompts become false ("no worktree is created"). They are advice, and a recorded Mission keeps its copy; changed in Open Packs separately.
