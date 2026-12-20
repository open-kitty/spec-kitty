---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T15:05:25Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP06
---

# WP06 review feedback (cycle 1): changes requested

Reviewer: claude::reviewer-renata. Range reviewed: 9d833b5a27..8d0f677ccf (the code part of the recorded range 0111910f4af2..8d0f677ccfcf).

## Blocking

### B1. Four mission-create golden cells are red, caused by WP06's message change

`src/specify_cli/core/mission_creation.py:285-290` (WP06 out-of-map edit) changed the `MISSION_DEFINITION_NOT_FOUND` text from
"Supply the definition explicitly; no Mission Type is defined by default. Nothing was written." to
"Supply it with `spec-kitty mission-type add <path>` (a mission-type directory or archive); no Mission Type is defined by default. Nothing was written."

The goldens still hold the old text (`tests/core/golden/mission_create_flat.json`, `tests/core/golden/mission_create_coord.json`, the `documentation` cells, which refuse because the pinned Open Packs revision has no documentation type). Red on the lane at 8d0f677ccf, green at 9d833b5a27 (the expected text in the diff is the pre-WP06 message):

- `tests/core/test_mission_creation_golden_flat.py::test_flat_create[documentation-single_branch]`
- `tests/core/test_mission_creation_golden_flat.py::test_flat_create[documentation-lanes]`
- `tests/core/test_mission_creation_golden_coord.py::test_coord_create[documentation-coord]`
- `tests/core/test_mission_creation_golden_coord.py::test_coord_create[documentation-lanes_with_coord]`

`tests/core` is in the per-PR CI matrix (`.github/ci-module-registry.yml:637`), so this reds CI. `tests/core` is the owning test directory of `core/mission_creation.py`, which the WP06 activity log does not list as run.

Fix: regenerate or update those four cells with the new message (an out-of-map edit of `tests/core/golden/*.json`; give the one-line rationale in the commit message), and run `tests/core/` in full.

## Non-blocking (fix while you are there, or record why not)

- N1. Refusals can name a staging path that has already been deleted, not the supply. Two examples:
  - a supplied directory with no definition reports `.../.kittify/.mission-type-supply-XXXX/0/<name> holds no *.mission-type.yaml file`;
  - a duplicate archive member reports `member '<absolute staging path>' appears twice` (`mission_definition.py`, `_stage_archive`, `exc.filename`).
  The operator cannot act on either path. Report the source and the member's path relative to the archive.
- N2. The tests' "nothing escaped" assertions for parent traversal cannot fail. `software-dev/../../planted-escape` resolves inside the staging directory, so `assert not (tmp_path / "planted-escape").exists()` passes even without the guard. The refusal-code assertion is the real check. A member with enough `..` to reach `tmp_path` would make the escape assertion meaningful.
- N3. `test_a_symlink_leaving_a_supplied_directory_is_refused` adds a new `skipif(os.name == "nt")`. The platform reason is legitimate. Record it in the WP history, because the DoD says no new skip.
- N4. `.kittify/mission-types` itself is not checked. If it is a symlink, supply follows it and writes outside the project: I checked that a committed symlink to an outside directory receives the definition. The check would be small: refuse when the destination or `.kittify` is a symlink.
- N5. `os.rename` onto an empty directory created between `_refuse_present` and the rename replaces it (a POSIX rename race). This is very unlikely, so record it as a residual rather than fixing it.
- N6. The spec edge case says "the existing `MISSION_DEFINITION_*` codes", but WP06 adds `MISSION_DEFINITION_ID_MISMATCH` and `MISSION_DEFINITION_SUPPLY_UNSAFE`. The contract (`contracts/cli-surface.md`: "existing family"; "final names are fixed when each code is implemented") and the squad remediation ("a stable code") support the new codes. Ask the coordinator to align the spec edge-case wording (family) so the drift is recorded.

## Confirmed acceptable (no change needed)

- Archive and directory safety:
  - The following are refused with nothing placed and no staging left: absolute, `..` and backslash traversal; Windows drive names; symlink, hard-link, device, FIFO and socket members (tar and zip); a directory symlink, or one leaving the supply; a FIFO in a directory.
  - A duplicate member or a file/directory collision gives MALFORMED, never an overwrite.
  - A simulated rename failure part-way through rolls back.
  - A duplicate id, an empty directory and a dangling symlink at the destination are each refused without change.
- Contract choices:
  - (2) MALFORMED becomes ID_MISMATCH: no reader of the old code exists (orchestrator-api, skills and docs only use the generic `MISSION_DEFINITION_*`), and the module is not in v4.0.0rc9.
  - (3) `mission-type add` does not commit; I checked that `agent mission create` succeeds with an uncommitted supply.
  - (4) the `mission add` alias comes from the existing group re-registration.
  - (5) `init --mission-type` on an initialized project refuses, which is actionable.
  - (6) a file symlink inside the supply is copied as a plain file.
- The journey test drives the real CLI from init to consolidate. Its sentinel shows the supply is copied rather than referenced. The precedence of the recorded definition over the supplied copy is already proven by `tests/next/test_recorded_definition_only.py`.
- `base_capture.py` carries the pins over; the destructive-op floor is 965, and the six removed modules are verified (975 to 969).
