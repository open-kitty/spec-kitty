---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T19:02:21Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP07
---

# WP07 review feedback (cycle 1): changes requested

Reviewer: claude::reviewer-renata. Range: 3f29b26ff8..c8e6f9a3f5 on `kitty/mission-core-consumes-only-01MA3P9W-lane-a` (12 WP07 commits, d821551689..c8e6f9a3f5).

Most of the WP is sound: the closed-world reader, the six pinned definitions, the FR-014 capability derivation, the interim gate and its missing-definition refusal, the retirement of the override tier and its records, and the first-run test fixes. Two findings block approval. Both are regressions in guarantees that still apply, and both can be shown on the base revision (3f29b26ff8).

## 1. HIGH: `next --result` crashes on a recorded definition that cannot be read

`src/runtime/next/runtime_bridge.py:822-826` (`_dn_never_rewind_gate`) now calls `_io_seam.mission_is_code_producing(...)` before the run starts. It catches only `MissionDefinitionNotFoundError`. A malformed definition, an unsupported field or a reference error raises `MissionDefinitionError` out of `decide_next`. `_front_phase_applies` (`runtime_bridge.py:1135`) has the same uncaught call.

Evidence. I ran `spec-kitty next --mission <m> --agent claude --result success [--json]` through CliRunner on `tests/runtime/_next_mission_scaffold.scaffold_software_dev`, with the recorded `software-dev.mission-type.yaml` made unreadable (`steps: [` appended):
- **Base 3f29b26ff8:** exit 1 with a rendered `blocked` decision. The reason names the unreadable definition, `origin.mission_tier: recorded`.
- **Tip c8e6f9a3f5:** an uncaught `MissionDefinitionMalformedError` and a traceback. Nothing is rendered in JSON or human output.

The same happens with a finalized board (the `tests/next/test_finished_board_gate_7553._board` fixture). It also happens when the recorded definition carries `zz_unrecognised`: the tip raises `MissionDefinitionUnsupportedFieldError` uncaught. Because WP07 newly refuses unsupported fields, every Mission whose recorded definition carries a retired key (for example `requires_inputs`, `audit_steps` or `raci`, ruling (c)) hits this traceback. It does not get the named code that NFR-003 requires in human and `--json` output.

**Fix.** In `_dn_never_rewind_gate`, treat any `MissionDefinitionError` like `NotFound`: return `None`, so the run start that follows refuses with the definition's own code. Make `_front_phase_applies` safe the same way, or show that it cannot be reached with an unreadable definition. Add a test for `next --result success` (JSON and human) on a Mission whose recorded definition carries an unsupported field. It should expect a `blocked` decision that names `MISSION_DEFINITION_UNSUPPORTED_FIELD`, or the run start's established rendering of it, and no exception. The control is the same fixture with the pinned definition unedited.

## 2. MEDIUM-HIGH: declared blocking outputs of `implement`/`review` are no longer checked for work-package-driven definitions

`src/runtime/next/runtime_bridge_cores.py:835-836`: when `wp_driven` is true, `evaluate_guards` returns only `_evaluate_wp_iteration_guard(...)`. On the base, `evaluate_guards_strict` for a type outside the id table returned `wp_failures + sorted(missing declared blocking outputs)`.

The pinned Open Packs `qa` definition declares blocking outputs on `review` (`qa-traceability.yaml`, `test-report.md`).

Evidence: a direct probe with `ArtifactPresenceSnapshot(mission_family="qa", step_id="review", wp_driven=True, wp_advance_ready=True, blocking_artifact_names={qa-traceability.yaml, test-report.md}, present=∅)`:
- **Base:** `['qa-traceability.yaml', 'test-report.md']`.
- **Tip:** `[]`.

`implement` with a declared blocking output behaves the same way (base `['x.md']`, tip `[]`). Acceptance does not check those outputs for a code-producing Mission either: `_missing_artifacts` checks only spec, plan and tasks. So a qa Mission now advances past `review` without its declared review outputs. Nothing pinned this at base, so no test went red.

Read literally, the Operator's answer ("a step with no guard of its own checks the blocking outputs …") does not cover this case. But the change loosens what a definition declares, and FR-013 ("available means executed") is undermined: `blocking: true` is accepted on those outputs but never acted on.

**Fix.** Restore the base behaviour for `implement`/`review` under `wp_driven`: the work-package failures plus `_declared_blocking_outputs_missing(snapshot)`. Add a test with the pinned qa `review` step: missing outputs are refused, present outputs pass. If you read the Operator's answer as intending to drop these outputs, stop and list the question for the coordinator rather than ship the loosening.

## Lower findings (not blocking on their own; address or record)

3. **LOW: entries inside an artifact list are not closed-world.** `mission_definition.py:352` (`_Reader.artifacts`) ignores unknown keys inside `expected_*_artifacts` items. FR-013's acceptance names only the top and step levels, and every key in the six pinned definitions is known (`artifact_key`, `path_pattern`, `blocking`, `artifact_class`, `template_path`). It is still a third level where "available means executed" does not hold yet. Close it, or state the limit in the module docstring.
4. **LOW (existing pattern): query mode wraps the definition codes.** `next` in query mode reports `QUERY_MODE_VALIDATION_FAILED` with the definition error in prose. The new `MISSION_DEFINITION_UNSUPPORTED_FIELD` therefore does not appear as a code there. The base wrapped `MISSION_DEFINITION_MALFORMED` the same way. This is worth a note against NFR-003.
5. **LOW (record only): `--force` bypasses the readiness refusal.** `move-task --force` skips review readiness, so a malformed definition with `--force` passes the interim gate fail-open. This is within the coordinator decision, which relies on readiness refusing on the same move; that decision does not cover the forced move.
6. **LOW (record only): step names are shared across definitions.** With guards keyed on step ids, any definition that declares a step named `validate`, `publish`, `audit` or `design` gets the documentation-specific artifact check (for example `audit-report.md` and `release.md`). This follows from the Operator's answer; name it in the stated consequences.

## What I verified

- **FR-013:**
  - Top, step and on-demand-step refusals for `work_package_lifecycle`, `zz_unrecognised`, `requires_inputs`, `audit_steps` and `raci`.
  - `substeps` are carried as written.
  - `provenance.yaml` is accepted.
  - All six pinned definitions load and are byte-identical to the local Open Packs extract at `scratchpad/op138`. The `gh` read of open-kitty/open-packs was refused, so the comparison was not made against GitHub.
- **Software-dev guards:** messages and order are preserved, because the same helpers are called. The `accept`/`retrospect` changes for research and documentation follow the Operator's answer.
- **Never-rewind/board behaviour:**
  - It follows the declared steps (new-id and dropped-steps tests).
  - A missing definition is still refused: `next --result` gives a `blocked` decision naming the absent definition.
- **Artifact-only acceptance:** no Mission that should be refused is newly accepted. Research and documentation go to the non-WP path, which refuses them ("no review step"). On the base the WP path refused them with no work packages.
- **Override tier (ruling (b)):** no `src` reader of `.kittify/overrides/` remains except `workflow_registry` (kept per the coordinator decision). Nothing is deleted or rewritten. All 7+15 retirement records name the guarantee and the replacement.
- **Interim gate:** a missing definition is refused under `--force`, in JSON and human output. The control in the malformed-definition test is real.
- **fbc6271b26:** setup-only, and it strengthens the codex check.

## Tests run (lane tip c8e6f9a3f5)

- `tests/next tests/runtime tests/review tests/core tests/acceptance tests/tasks`: 4745 passed, 14 skipped.
- The 10 gate files: 278 passed, 1 failed. The failure is `test_governance_package_absent.py::test_incumbent_governance_material_changes_nothing_an_agent_sees`, which fails identically on base 3f29b26ff8, so it is not WP07's.
- `make test-fast`: 3053 passed, 7 skipped, 2 failed. Both are `test_startup_no_silent_agent_install` tests, red on base 3f29b26ff8 too and attributed to WP09.
- Touched-module tests outside those directories (`tests/specify_cli/runtime`, `test_config_show_origin_cli`, `test_validators_unit`, `test_init_minimal_integration`, `test_mission_type_supply`, `test_tasks_move_task_pre_review_identity_read`, `test_frozen_migration_template_sources`): 278 passed, 1 skipped, 2 failed (the same two startup tests).
- `tests/specify_cli/acceptance tests/specify_cli/review`: 543 passed, 1 skipped.
- `ruff format --check .`: clean. ruff, C901 and mypy on the touched files: clean. No new skip, xfail or suppression; the one `noqa` is the moved lazy import.
