Op 01MAH3K1EQYAV1R4B9R5VK6G5A: record the Mission Type in three fixtures (Operation Shattered Glass II).

Before, on unmodified main f4038660 in a disposable clone, over the 73 test files static analysis says no CI lane collects: 748 passed, 15 failed, 4 skipped. The 15: tests/git_ops/test_atomic_status_commits_unit.py (9), tests/git_ops/test_git_state_detection_unit.py (5), tests/tasks/test_planning_workflow_integration.py::test_check_prerequisites_works_in_main (1); every message read was MISSION_DEFINITION_NOT_FOUND.
After, same 73 files on this branch: 763 passed, 4 skipped. tests/git_ops plus the tasks file: 201 passed. ruff check and format: clean.
Change: record_mission_type(feature_dir[, "research"]) after the fixture writes meta.json, as earlier repairs on main did. No product code and no CI lane changed.
Not done here: giving these files a CI lane (left for the CI reassessment).
