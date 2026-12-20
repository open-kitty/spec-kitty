---
affected_files: []
cycle_number: 2
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T19:34:23Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP07
---

# WP07 review feedback (cycle 2): changes requested, one narrow fix

Reviewer: claude::reviewer-renata. Fixes reviewed: c8e6f9a3f5..28a18d6c3a (fa33b3fc95, 40fc453dc6, 28a18d6c3a). The lane is now at d588a892b6, a merge of the coordination branch made by the review tool, which I pushed.

Cycle-1 findings 1 and 2 are fixed, and findings 3–6 are recorded or decided. One defect remains in the new `GUARD_COVERS` mechanism. It is the same kind of problem as cycle-1 finding 2: a blocking output the definition declares is not checked, without notice. It also goes against the Operator's confirmation that "declared blocking outputs are always checked, in addition to any step guard".

## 1. MEDIUM: `GUARD_COVERS` skips declared outputs that the step's guard does not check

`src/runtime/next/runtime_bridge_cores.py`, in `GUARD_COVERS`, gives every step in the tasks family the same set `_TASKS_ARTIFACTS = {tasks.md, wps.yaml, tasks/WP*.md}`. The guards themselves each check something different:

| step key | what its guard checks | covered, but not checked by that guard |
|---|---|---|
| `tasks_outline` (`_evaluate_cli_tasks_guard`) | `wps.yaml` only | `tasks.md`, `tasks/WP*.md` |
| `tasks_packages` (`_evaluate_tasks_packages_guard`) | WP files only | `tasks.md`, `wps.yaml` |
| `tasks_finalize` (`_evaluate_tasks_finalize_guard`) | `tasks.md` and WP files | `wps.yaml` |
| `tasks` (composed; `legacy_step_id` is always None in production, so it runs the terminal guard) | `tasks.md` and WP files | `wps.yaml` |

I probed `evaluate_guards` at 28a18d6c3a with each step's own guard passing:
- `tasks-outline` declaring `tasks.md` as blocking (absent) returns `[]`.
- `tasks-packages` declaring `tasks.md` (absent) returns `[]`.
- `tasks-finalize` declaring `wps.yaml` (absent) returns `[]`.
- `tasks` declaring `wps.yaml` (absent) returns `[]`.
- Control: `specify` declaring `x.md` (absent) returns `['Required artifact missing: x.md']`.

None of the six pinned definitions declares one of these combinations. That is why the software-dev comparison (2048 cases, 0 differences) and `test_software_devs_declared_outputs_add_nothing_its_guards_do_not_already_check` pass. That test asserts that each declared output is in `GUARD_COVERS`, not that the guard checks it. Because the cover table is wrong, the test cannot detect the gap. A supplied definition (a new id, or a later Open Packs revision) that declares any of these outputs gets no check and no notice.

**Fix:**
- Make each cover set exactly what that step's guard checks:
  - `tasks_outline`: `{wps.yaml}`
  - `tasks_packages`: `{tasks/WP*.md}`
  - `tasks_finalize` and composed `tasks`: `{tasks.md, tasks/WP*.md}`
  - For composed `tasks`, take the branch from `legacy_step_id` if you keep that path.
- Add a test that would fail on a wrong cover entry. For each `STEP_GUARDS` key and each pattern in `GUARD_COVERS[key]`, build a snapshot where every other fact passes and only that pattern (or its presence tag, such as `tasks_wp_files`) is absent. Assert that `evaluate_guards` reports a failure for it. As the control, the same snapshot with the pattern present passes.

## 2. LOW (not caused by WP07; route it): the `gathering` guard looks at a path the research definition does not use

The `gathering` guard checks the presence tag `source-register.csv`. Presence tags come only from the recorded definition's patterns (plus `tasks.md` and `wps.yaml`). The pinned research definition declares `research/source-register.csv`, so the tag `source-register.csv` is never present. A probe with `research/source-register.csv` present still returns `Required artifact missing: source-register.csv`. As far as I can tell from the code, the research `gathering` step can never pass with the pinned definition. The guard is unchanged since base, so this is not a WP07 regression.

The `GUARD_COVERS` comment says the two names are the same artifact under different names, but the guard does not read the declared path. Either fix the guard's tag so it reads the declared path, or file it and correct the comment.

## Verified as fixed

- **Cycle-1 finding 1:** `tests/next/test_unreadable_definition_next.py` covers `next --result` before a run exists and after one exists, in JSON and human output. Each case is a rendered `blocked` decision with error code `MISSION_DEFINITION_UNSUPPORTED_FIELD` and exit 1, with no exception. A control with the unedited definition passes. The never-rewind gate now catches all `MissionDefinitionError`, and the front phase renders `_definition_unreadable_decision`.
- **Cycle-1 finding 2:** I re-ran my cycle-1 probe. The qa `review` step reports `qa-traceability.yaml` and `test-report.md` again, and `implement` reports its declared output.
- **Interim gate:** a malformed definition and one with an unsupported field are both refused even with `--force`, and nothing is recorded. The `RuntimeError` control still lets the move through with a warning. Two retired tests are recorded in `removed_tests.json` with coordinator-decision reasons. The `--force` gap from cycle-1 finding 5 is closed.
- **Activity Log:** it records findings 3, 4 and 6, and the planning records hold the Operator's "both apply" confirmation and the coordinator's decisions.

## Tests run (lane 28a18d6c3a, followed by the tool merge d588a892b6, which changes no src or tests)

- `tests/next tests/runtime tests/review tests/core tests/acceptance tests/tasks tests/specify_cli/acceptance tests/specify_cli/review` plus `test_tasks_move_task_pre_review_gate_observability.py`: 5338 passed, 17 skipped.
- The 10 gate files: 278 passed, 1 failed. The failure is `test_governance_package_absent::test_incumbent_governance_material_changes_nothing_an_agent_sees`, which was red on the WP07 base too.
- `make test-fast`: 3053 passed, 7 skipped, 2 failed. Both are the WP09-attributed startup tests, which were red on the WP07 base.
- `ruff format --check .` is clean, and ruff and mypy are clean on the changed files. No new skip, xfail or suppression was added.
