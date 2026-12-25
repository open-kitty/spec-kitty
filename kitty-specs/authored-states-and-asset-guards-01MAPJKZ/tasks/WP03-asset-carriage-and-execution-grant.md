---
work_package_id: WP03
title: Asset carriage and the execution grant
dependencies: []
requirement_refs:
- C-003
- FR-007
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: e2f63ee4ae2b86fcad4a237786dbf2461c95525c
created_at: '2026-12-25T20:46:30.992978+00:00'
subtasks:
- T011
- T012
- T013
- T014
- T016
phase: Phase 1 - Asset guards
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/core/execution_grants.py
create_intent:
- src/specify_cli/core/execution_grants.py
- tests/next/test_asset_carriage.py
- tests/specify_cli/cli/commands/test_mission_type_execution_grant.py
execution_mode: code_change
model: ''
owned_files:
- src/runtime/next/mission_definition.py
- src/specify_cli/cli/commands/mission_type.py
- src/specify_cli/cli/commands/init.py
- src/specify_cli/core/charter_provider.py
- src/specify_cli/core/execution_grants.py
- tests/next/test_asset_carriage.py
- tests/specify_cli/cli/commands/test_mission_type_execution_grant.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP03 – Asset carriage and the execution grant

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP03 --note "..."`.

---

## Objectives & Success Criteria

- A Mission's recorded definition (`kitty-specs/<m>/mission-type/`) carries the assets its guards name, and the project's execution grant, both covered by the fingerprint `frozen_definition` verifies (FR-007; data-model.md, "Recorded definition").
- `mission-type add <path> --trust-assets` and `init --mission-type <path> --trust-assets` record a grant for that pack and revision.
- For a Charter-served pack, a project grant scoped to pack and revision is recorded by a command (contracts/cli.md). A Mission created afterwards records it with its copy. A Charter activation alone grants nothing (Architect ruling, 21 Dec §3; Operator ruling, Decision Moment 01MAQ8GM7J4SYNS2RZWYRC04YZ).
- The Charter service pin moves to `service-v0.1.0-rc.11`. The Charter client pin moves in WP05, which owns `pyproject.toml`.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Today:**
  - `freeze_definition` is at `mission_definition.py:691-711`;
  - the digest over `definition.files` is at `:664`;
  - `frozen_definition` verifies it at `:771-795`;
  - pack-root staging, `_stage_pack_mission_type` (`:1001-1031`), copies `lifecycles/` and `guards/` but not `assets/`.
- **Supply:**
  - `mission-type add` is at `cli/commands/mission_type.py:1891-1937` and calls `supply_definitions`;
  - `local_definition_refusal` refuses local supply in a governed project;
  - `init --mission-type` is `init.py:1098-1160` (`_supply_requested_mission_types`).
- **Charter-served definitions:**
  - `governance_provider.served_definition` (`:368-399`) sets `provenance.source = "charter"`;
  - `charter_provider.py:608` says the asset is "not fetched";
  - the client has `assets_api.get_pack_asset_payload`, and the service exposes `/activations/{id}/artifacts/asset/{artifactId}/payload`.
- **Asset sidecar** (ADR-0054 decision 5): `assets/<id>.asset.yaml` with `executable: {runtime, min_version, entry, args?}`; `entry` is relative to the pack's `assets/`.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- Before moving this WP to `for_review`, run `python -m tests._support.specimen_matrix --json` (once WP01 has landed), and record its table and first refusal with `add-history` (spec FR-011).
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `src/specify_cli/core/governance_provider.py`: pass the served pack, revision and asset references to the recording step (T013/T014)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP03 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T011 – Carry assets into the recorded copy

- **Steps**:
  1. When staging a pack-root Mission Type, copy into the recorded copy's `assets/` every asset that a guard of its lifecycle (or a step transition) names through `implemented_by: asset:<id>`: the sidecar and the file `entry` names. Copy nothing else.
  2. Add the copied files to `definition.files`, so the digest covers them.
  3. A named asset that is missing from the pack refuses supply by name, with the asset id and guard.
- **Files**: `src/runtime/next/mission_definition.py`.

### Subtask T012 – Record the execution grant from `--trust-assets`

- **Steps**:
  1. Add `--trust-assets` to `mission-type add` and to `init`'s `--mission-type` path, threaded through `supply_definitions`.
  2. Record `execution_grant` in the supplied directory's provenance, and then in the Mission's `provenance.yaml` at freeze: `granted`, `scope {pack, revision}`, `by: supply_flag`, `at`, `actor`. The revision is the supplied definition's digest.
  3. The grant must sit inside the integrity check. If `provenance.yaml` is outside `definition.files`, include the grant in the digest input explicitly.
  4. Without the flag, record `granted: false`, or no grant.
- **Files**: `mission_type.py`, `init.py`, `mission_definition.py`, and `src/specify_cli/core/execution_grants.py` (the grant value type, and reading and writing).

### Subtask T013 – Project grant for a Charter-served pack

- **Steps**:
  1. Add a command that records a project grant for `<pack>` at `--revision <rev>`, with an optional `--reason`. Name it per contracts/cli.md, for example `spec-kitty mission-type grant`; make its help say it grants execution in this project only.
  2. Store project grants in one project file under `.kittify/`. Choose the path, and document it in the command help and in WP12's guide note.
  3. At Mission create, when the served definition's pack and revision match a project grant, record `execution_grant` with `by: project_grant` in the Mission's copy.
  4. A later served revision is not covered.
- **Notes**: a grant is a recorded operator act. Never infer it from `provenance.source == "charter"`.

### Subtask T014 – Fetch a Charter-served pack's asset payloads

- **Steps**:
  1. When a served definition names asset guards, fetch each asset's payload through the Charter client (`get_pack_asset_payload`) into the recorded copy's `assets/`, under the digest.
  2. If a payload is unavailable, record the definition without it. WP04 then reports that guard as `unavailable` at the move.
  3. Replace the "not fetched" note at `charter_provider.py:608`.

### Subtask T015 – Charter service pin (moved to WP05, 25 Dec)

Moved: `service vendor` verifies the release attestation through the GitHub API for spec-kitty-charter, which WP03's session could not reach. WP05 already moves the Charter client pin, so both Charter pins move together there.

Original text:

- **Steps**:
  1. Run `spec-kitty service vendor --service charter-service --tag service-v0.1.0-rc.11`; never edit the pin by hand.
  2. Verify the jar's sha256 against the release's `SHA256SUMS` (`585c1083…` for `spec-kitty-charter-service-0.1.0-rc.11.jar`).
  3. Run the service pin tests: `grep -rl charter-service tests/`.
- **Parallel?**: yes.

### Subtask T016 – Tests

- **Steps**: in `tests/next/test_asset_carriage.py` and `tests/specify_cli/cli/commands/test_mission_type_execution_grant.py`:
  - supply a small pack with one asset guard, with and without `--trust-assets`, and assert the recorded grant;
  - edit a recorded asset byte, and assert `frozen_definition` refuses the record;
  - a missing named asset refuses supply;
  - record a project grant, create from a served definition at that revision (granted) and at another revision (not granted), using the existing Charter client test doubles.

## Test Strategy

- `python -m pytest tests/next tests/specify_cli/cli/commands/test_mission_type*.py tests/specify_cli/core -q` (find the Charter provider tests with `grep -rl charter_provider tests/`), plus `make test-fast`.

## Risks & Mitigations

- **A grant outside the digest** could be edited silently. T012's step 3 is the guard against that.
- **Governed projects.** Local supply is refused in a governed project (`local_definition_refusal`). Keep that.

## Review Guidance

- No path grants execution from where a pack came from.
- Grants are scoped to pack and revision, and covered by the fingerprint.
- Only the named assets are copied.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP03 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
