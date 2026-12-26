---
work_package_id: WP16
title: Lifecycle transitions record their actions
dependencies:
- WP11
requirement_refs:
- FR-016
- FR-008
- SC-006
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: a24823b80905cce7de522986e93e7fc6f355fe9e
created_at: '2026-12-26T08:11:08.250950+00:00'
subtasks:
- T074
- T075
- T076
- T077
phase: Phase 0 - Foundations
history:
- at: '2026-12-26T09:00:00Z'
  actor: claude
  action: Prompt generated for the 26 Dec planning amendment (Decision Moment 01MARNKGS9YAJR4JMPRTN23ZGD)
agent_profile: python-pedro
authoritative_surface: src/runtime/next/transition_actions.py
create_intent:
- src/runtime/next/transition_actions.py
- tests/next/test_transition_actions_recorded.py
execution_mode: code_change
model: ''
owned_files:
- src/runtime/next/transition_actions.py
- tests/next/test_transition_actions_recorded.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP16 – Lifecycle transitions record their actions

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP16 --note "..."`.

---

> **No external gate.** This WP can start now. WP01's re-pin depends on it.

## Objectives & Success Criteria

- Core supplies a work-package lifecycle whose edges carry `on_transition` actions, and executes none of them (FR-016; Operator ruling 26 Dec 2026, "Record, don't execute", Decision Moment 01MARNKGS9YAJR4JMPRTN23ZGD). Execution is S4's (spec C-009).
- The released Open Packs v0.5.0 software-dev (1db6950a43), whose `approved -> done` edge carries `on_transition: [{executor_action: land}]`, is supplied unmodified, with no `MISSION_DEFINITION_UNSUPPORTED_FIELD`.
- Supply prints `TRANSITION_ACTION_RECORDED` for each action, human and JSON: "recorded, not executed until S4" (contracts/cli.md).
- The supplied path and the Charter-served path record the same actions.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md` (IC-10), `research.md` (R-9, D-8), `data-model.md` ("Lifecycle transition"), `contracts/cli.md` and `quickstart.md` before you start. The Operator's rulings are in `decisions/`.

- **Today:**
  - `LIFECYCLE_TRANSITION_FIELDS` (`src/runtime/next/lifecycle_definition.py:101`) is `{from, to, event, guard}`, and the transition reader closes on it (`:570`), so `on_transition` is refused.
  - The served path writes the lifecycle from `MissionLifecycleTransition` (`charter_provider._lifecycle`, about `:693-720`) and drops `transition.actions` (served since Charter rc.11). A served definition would therefore lose its actions silently, which this WP fixes.
  - `definition_notices.py` (WP11, approved) has no `TRANSITION_ACTION_RECORDED`: WP11 made it conditional on WP04 accepting `on_transition`, and WP04 did not.
- **The contract** (packs rc.6, unchanged in rc.7; Charter ADR-0096): `on_transition` is an ordered list; each entry is exactly one of
  - `executor_action: <id>` with an optional `config` (the closed list starts with `land`);
  - `run: {asset, config?}` (a code asset run under action/1; the asset may be `<pack>::asset:<id>`);
  - `emit: <event>` (resolved against an event registry).
  Read the vendored `tests/_support/fixtures/charter_contract_packs/` (WP02) and Charter's `contracts/packs/schemas/lifecycle.schema.json` at `contract-packs-v0.1.0-rc.7` for the exact shape. Do not invent members.
- **Record, don't execute.** Nothing on a move path reads the actions. No grant is checked for a `run` asset here: nothing runs it. S4 checks when it executes.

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
- `src/runtime/next/lifecycle_definition.py`: accept `on_transition` on a transition and keep the actions on the edge (T074); WP09 owns the file, so keep the change to the transition reader and the edge model
- `src/specify_cli/core/charter_provider.py`: re-emit served `actions` as `on_transition` (T075)
- `src/runtime/next/definition_notices.py`: the `TRANSITION_ACTION_RECORDED` notice (T076)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP16 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T074 – Read and record `on_transition`

- **Steps**:
  1. In `transition_actions.py`, define the action model (one frozen type per kind, or one type with a kind) and a reader that takes one authored list and returns the actions in authored order. Each entry must be exactly one kind; an entry with none, two, or an unknown member is refused by name (`MISSION_DEFINITION_*`, following the reader's existing refusal style).
  2. Add `on_transition` to `LIFECYCLE_TRANSITION_FIELDS` and keep the actions on the edge model. A `"*"` or list `from` carries them onto every edge it expands to, as guards are carried.
  3. The recorded copy is the authored YAML, so the actions are already under the fingerprint; check that `frozen_definition` reads them back unchanged.

### Subtask T075 – The served path keeps the actions

- **Steps**: in `charter_provider._lifecycle`, write each served transition's `actions` as `on_transition` in the authored shape, in served order. Read the generated client's `MissionLifecycleTransition` for the member names. An action shape the client serves that the reader would refuse is `CONTRACT_MISMATCH`, like other served faults.

### Subtask T076 – The notice

- **Steps**: add `TRANSITION_ACTION_RECORDED` to `notices_for`, one per edge and action kind, with the edge (`from -> to`) as subject and "recorded, not executed until S4" in the message. Keep the function pure and its order deterministic, and add the code to the module docstring.

### Subtask T077 – Tests

- **Steps**: in `tests/next/test_transition_actions_recorded.py`:
  - a `tmp_path` pack whose edge carries one action of each kind is supplied through `mission-type add`; the recorded copy keeps them in order;
  - a malformed action (two kinds in one entry, an unknown member) is refused at supply by name, and nothing is recorded;
  - supply prints `TRANSITION_ACTION_RECORDED`, human and `--json`;
  - a `move-task` across the edge writes the row and runs nothing (an `executor_action` has no executor in Core; a `run` asset that would write a marker file leaves none);
  - the served path: a served lifecycle with actions records the same `on_transition` (follow the existing served-path test helpers in `tests/core/test_charter_provider.py`).
  - If WP01 has not landed, also supply the v0.5.0 `packs/foundation` software-dev from a clone, once, by hand, and record the result in the history. WP01's fixtures then exercise it permanently.

## Test Strategy

- `python -m pytest tests/next/test_transition_actions_recorded.py tests/next/test_definition_notices.py tests/next/test_lifecycle_definition.py tests/core/test_charter_provider.py -q`, plus `make test-fast`.

## Risks & Mitigations

- **Silent drop on the served path.** Today a served definition loses its actions without a word. The served-path test is the guard against it.
- **Wording must stay true.** When S4 executes an action, its notice goes in the same change.

## Review Guidance

- No move path reads the actions; nothing runs.
- Both paths record the same actions.
- A malformed action is refused, not dropped.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP16 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
