---
work_package_id: WP02
title: Process-tree helper and guard/1 runner
dependencies: []
requirement_refs:
- C-003
- FR-006
- NFR-002
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: e2a272145cbbf31cc888c5d430b8578f06c4ada5
created_at: '2026-12-25T20:45:25.930399+00:00'
subtasks:
- T006
- T007
- T008
- T009
- T010
phase: Phase 1 - Asset guards
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/status/guards/
create_intent:
- src/kernel/process_tree.py
- src/specify_cli/status/guards/asset_runner.py
- tests/kernel/test_process_tree.py
- tests/status/guards/test_asset_runner.py
execution_mode: code_change
model: ''
owned_files:
- src/kernel/process_tree.py
- src/specify_cli/review/pre_review_gate.py
- src/specify_cli/status/guards/asset_runner.py
- tests/kernel/test_process_tree.py
- tests/status/guards/test_asset_runner.py
- tests/_support/fixtures/charter_contract_packs/**
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 – Process-tree helper and guard/1 runner

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP02 --note "..."`.

---

## Objectives & Success Criteria

- `src/kernel/process_tree.py` owns launching a child in its own process group or session, killing it as a tree, and reaping it within a bound. `review/pre_review_gate.py` uses it, with unchanged behaviour.
- `src/specify_cli/status/guards/asset_runner.py` runs one asset guard to Charter's released guard/1 interface and returns a typed outcome: `passed`, `failed` or `unavailable`. `unauthorised` is decided by the caller in WP04, before the runner is called.
- A guard is stopped within `limits.timeout_seconds + 2 s` (NFR-002). With no limit, the default is 30 s.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Contract.** Charter tag `contract-packs-v0.1.0-rc.6` (commit 1f4775e):
  - `contracts/packs/interfaces/guard-1.input.schema.json` and `guard-1.output.schema.json`;
  - ADR-0054 decisions 4, 5 and 7, as amended 25 Dec 2026.
  See `contracts/guard-runner.md` and data-model.md, "Guard evaluation".
- **Existing pattern.** `review/pre_review_gate.py:304-436` has `_launch_scoped_process`, `_signal_owned_process_tree` and `_terminate_and_reap` (`start_new_session=True`, or `CREATE_NEW_PROCESS_GROUP` on Windows; `killpg` TERM then KILL, or `taskkill /T /F`). `services/launcher.py:125-128` uses the same flags.
- **Layers.** `kernel` may not import `specify_cli` or `runtime`.
- **No new third-party dependency.** If schema validation needs `jsonschema` and it is not already a dependency, validate the output shape by hand: verdict enum, findings list of `{message, path?, severity?}`. The vendored schemas are for tests.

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
- `.github/workflows/ci-windows.yml`: enrol the runner and process-tree tests, if path-filtered (T010)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP02 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T006 – Hoist the process-tree helper into `kernel`

- **Purpose**: one implementation of a bounded child process, shared by the pre-review gate and the guard runner.
- **Steps**:
  1. Move the three functions into `src/kernel/process_tree.py` behind a small API, for example `run_bounded(argv, *, stdin_bytes, cwd, env, timeout_s, stdout_cap, grace_s=1.0) -> BoundedResult(returncode | None, stdout: bytes, timed_out: bool, truncated: bool, elapsed_s)`.
  2. `pre_review_gate.py` calls it. Keep its observable behaviour (exit codes, messages, timing) identical.
  3. `tests/kernel/test_process_tree.py`: timeout kills the tree (a child that spawns a sleeping grandchild that holds stdout); the stdout cap; the non-zero exit passes through.
- **Files**: `src/kernel/process_tree.py`, `src/specify_cli/review/pre_review_gate.py`, `tests/kernel/test_process_tree.py`.
- **Notes**: the pre-review gate's existing tests must pass unmodified. If one asserts a private name you moved, it asserted structure; update the import only, and say so.

### Subtask T007 – Vendor Charter's guard/1 schemas

- **Steps**: copy `guard-1.input.schema.json`, `guard-1.output.schema.json`, `action-1.input.schema.json` and `guard.schema.json` from the tag into `tests/_support/fixtures/charter_contract_packs/`, with a `SOURCE.md` naming the tag, commit and sha256 of each file.
- **Parallel?**: yes.

### Subtask T008 – Guard request, executable and outcome types

- **Steps**: in `asset_runner.py`, define frozen dataclasses:
  - `AssetExecutable(runtime: str, min_version: str, entry: str, args: tuple[str, ...], assets_dir: Path)`;
  - `GuardRequest(guard: Ref, mission_type: Ref, lifecycle: Ref | None, step: str | None, from_state: str | None, to_state: str, event: str, config: dict | None, parameters: Mapping[str, scalar | list[scalar]])`, and `to_input() -> dict` exactly per `guard-1.input` (`interface: "guard/1"`; exactly one of `lifecycle` or `step`; snake_case keys of at most 64 characters, scalar or list values; omit absent facts);
  - `GuardOutcome(kind: Literal["passed","failed","unavailable"], findings: tuple[Finding, ...], cause: str | None)`.
- **Notes**: no Mission-Type key may be added here (C-004).

### Subtask T009 – Run an asset guard

- **Steps**:
  1. Resolve the runtime: `python` means `sys.executable` when `sys.version_info >= min_version`. Otherwise, or for an unknown runtime, return `unavailable` with that cause.
  2. argv is `[exe, entry, *args]`, with no shell. Check that `entry` resolves inside `assets_dir` and contains no `..`.
  3. `cwd=assets_dir`. env is minimal: `PATH`, `LANG`/`LC_ALL` and `SYSTEMROOT` on Windows, with no credentials or `SPEC_KITTY_*`.
  4. stdin is the JSON input, capped (for example 1 MiB; refuse as unavailable if larger). stdout is capped (for example 1 MiB).
  5. Use the T006 helper with `limits.timeout_seconds` (default 30).
  6. Map the result per `contracts/guard-runner.md`. Exit 0 with verdict `pass` is passed; exit 1 with `fail` is failed. Anything else is unavailable, with a precise cause: exit code, timeout, malformed JSON, oversize, or verdict/exit mismatch.
- **Notes**: findings are shown to the user verbatim. Truncate long messages for display only.

### Subtask T010 – Runner tests

- **Steps**: `tests/status/guards/test_asset_runner.py` with small Python guard scripts written into `tmp_path`:
  - pass, fail with findings, exit 2, exit 3, a timeout (sleep), a crash (raise), malformed stdout, oversize stdout, a verdict/exit mismatch;
  - a `min_version` above the running interpreter;
  - an `entry` that escapes `assets/`;
  - a grandchild holding the pipe.
  Assert that the outcome kind and cause are named. For the timeout, assert elapsed < `timeout + 2 s`, using a 1 s limit. Validate a built input against the vendored `guard-1.input` schema; use `jsonschema` only if it is already available in the test env.
- **Windows**: mark the process-tree cases to run in `ci-windows.yml`'s path-filtered set if that workflow enrols by path. That is an out-of-map edit to the workflow, so note it.

## Test Strategy

- `python -m pytest tests/kernel/test_process_tree.py tests/status/guards -q`, plus the pre-review gate's tests (`grep -rl pre_review_gate tests/`), plus `make test-fast`.

## Risks & Mitigations

- **Running pack code.** This WP only runs what it's told to; the grant check is WP04's. Never call the runner from load or supply.
- **Flaky timing.** Use generous margins: a 1 s limit, and assert < 3 s.

## Review Guidance

- `pre_review_gate.py`'s behaviour is unchanged, and its tests pass unmodified.
- Every non-pass path yields `unavailable` or `failed` with a cause. None is silently `passed`.
- There is no shell and no inherited secrets in env.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP02 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
