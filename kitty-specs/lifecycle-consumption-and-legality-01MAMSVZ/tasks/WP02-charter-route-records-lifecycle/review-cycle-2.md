---
affected_files: []
cycle_number: 2
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
reproduction_command:
reviewed_at: '2026-12-25T08:04:14Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata:reviewer
wp_id: WP02
---

# WP02 re-cycle: lane is stale against main's #8541

The acceptance verifier could not build the combined tree. lane-b (1dcad4ff) conflicts with the Mission branch tip ba322fe3, which now includes origin/main 8ac64c4e and with it #8541 (531b9693, "one governed-definition read, with the served-id check, for every surface").

Conflicts:
1. `src/specify_cli/core/mission_creation.py`, `_require_supplied_definition`. Main replaced the inline `provided_definition(...)` read and the hand-built provenance with `served_definition(...)` (`core/governance_provider.py`), which also carries the id-mismatch check. lane-b adds `provenance["lifecycle_pack"]` to the old inline dict.
   - Required: take main's `mission_creation.py`. Add `lifecycle_pack` (when `recorded.lifecycle_pack is not None`) to the provenance `served_definition` builds in `governance_provider.py`, so every surface records it. Don't reintroduce the inline read or a second id check.
2. `tests/core/test_governed_mission_create.py`: both sides add a test at the same place (main: `test_a_definition_served_under_another_id_refuses_the_create`; lane-b: `test_a_served_foundation_lifecycle_is_recorded_in_the_mission`). Keep both, and merge the import lines.

Also:
- `mission_creation.py` is outside lane-b's declared write scope. After this change, lane-b's edit should sit in `governance_provider.py` instead. Say in the commit which out-of-map file you edit, and why.
- On the combined tree without lane-b, 4 tests fail: test_charter_provider `[lifecycle|moves|completes-when]` refusals and `test_a_served_work_package_lifecycle_refuses_the_create_by_name`. lane-b rewrites them. Make sure they pass after the merge.
- Push the lane branch when done (it has never been pushed).
