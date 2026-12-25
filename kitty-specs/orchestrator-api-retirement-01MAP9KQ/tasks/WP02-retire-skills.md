---
work_package_id: WP02
title: Retire the two bundled orchestrator-api skills
dependencies:
- WP01
requirement_refs:
- FR-008
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T007
- T008
- T009
- T010
phase: Phase 2 - Skills
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/assets/skills/
create_intent: []
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/assets/skills/spec-kitty-orchestrator-api-operator/**
- src/specify_cli/assets/skills/spk-integrate-orchestrator-api/**
- src/specify_cli/assets/skills/README.md
- src/specify_cli/assets/skills/spk-meta-skill-map/references/spk-skill-map.md
- src/specify_cli/skills/retired.py
- tests/_support/base_capture.py
- tests/specify_cli/assets/golden/declared_diffs.json
- tests/specify_cli/assets/golden/install_hashes.json
- tests/architectural/data/delivered_surface_base.json
- tests/specify_cli/assets/test_spk_skill_pack.py
- tests/specify_cli/skills/test_backup_path_budget_6295.py
- tests/core/test_windows_deep_root_backup_6295.py
- tests/specify_cli/skills/test_retired_skill_completeness.py
- docs/api/skills/README.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 – Retire the two bundled orchestrator-api skills

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

If the profile cannot be loaded (for example `CHARTER_PROVIDER_NOT_ESTABLISHED`), run `spec-kitty agent profile show python-pedro` and follow what it returns, or say that it is unavailable.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status --mission orchestrator-api-retirement-01MAP9KQ`).
- **You must address all feedback** before your work is complete.
- **Report progress** with `spec-kitty agent tasks add-history WP02 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

`spec-kitty-orchestrator-api-operator` and `spk-integrate-orchestrator-api` no longer ship. They are retired through the retired-skill path, so the global and project skill syncs remove unedited installed copies (FR-008). No migration is added or edited.

Done when these pass:
- `tests/specify_cli/skills/test_retired_skill_completeness.py`
- `tests/specify_cli/assets/test_spk_skill_pack.py`
- `tests/architectural/test_declared_install_diffs.py`
- the two long-path tests
- `tests/specify_cli/skills/`
- `tests/specify_cli/assets/`

## Context & Constraints

**How retirement works** (verified, research.md decision 13):
- `src/specify_cli/skills/retired.py` holds `RETIRED_CANONICAL_SKILL_NAMES`.
- `runtime/agent_skills.py:331` retires global copies, with render proof.
- `tool_surface/providers/managed_skills.py:454` retires project copies.
- The proof compares bytes against `skills/data/historical_skill_renders.json`, which already holds the current bytes of all four files. Do not regenerate it unless a test says it is stale.
- An edited copy is kept and reported as `edited_retired`.
- **Precedent:** `spk-charter-glossary`, with its `retired.py` entry and the `RULED_RETIREMENTS` / `_RULED_PATTERNS` rows in `tests/_support/base_capture.py` (around :271-298).

This must land **before** WP05: once the commands are declared removed, the removed-command scan refuses any tracked text under `src/` that names them.

## Subtasks & Detailed Guidance

### Subtask T007 – Declare both names retired

- Add both names to `RETIRED_CANONICAL_SKILL_NAMES` in `src/specify_cli/skills/retired.py`, under a comment naming the withdrawal (#8569).
- Both names are already in `EVER_SHIPPED_SKILL_NAMES` in the completeness test. Do not edit that frozen set.

### Subtask T008 – Delete the skill trees and their rows

- Delete:
  - `src/specify_cli/assets/skills/spec-kitty-orchestrator-api-operator/` (`SKILL.md` and `references/host-boundary-rules.md`, `references/orchestrator-api-contract.md`);
  - `src/specify_cli/assets/skills/spk-integrate-orchestrator-api/`.
- Remove their rows from:
  - `src/specify_cli/assets/skills/README.md` (around :108, :122);
  - `spk-meta-skill-map/references/spk-skill-map.md` (around :51, :64);
  - `docs/api/skills/README.md` (around :110).
- Check that no other shipped skill names either skill. The completeness test enforces this.

### Subtask T009 – Ruled retirements and baselines

- In `tests/_support/base_capture.py`:
  - add `RULED_RETIREMENTS` `DiffRule("retired", "skill <name>", ...)` rows and `_RULED_PATTERNS` entries for both skills;
  - drop the `edited` rule for the operator skill's references (around :332).
- Regenerate, with the generator the file names, never by hand:
  - `tests/specify_cli/assets/golden/declared_diffs.json`;
  - `install_hashes.json`;
  - `tests/architectural/data/delivered_surface_base.json`.
  If no generator exists for one, edit only the rows of these two skills, and say so.

### Subtask T010 – Skill-pack sets and long-path tests

- `tests/specify_cli/assets/test_spk_skill_pack.py`: remove both names from `LEGACY_ALIAS_SKILLS` / `SPK_SKILLS` (around :24, :50).
- `tests/specify_cli/skills/test_backup_path_budget_6295.py:35` and `tests/core/test_windows_deep_root_backup_6295.py:34` use the operator skill's reference file as their long path.
  - Pick another installed member whose path is at least as long, so the budget the test proves does not shrink. State the before and after lengths in `add-history`.

## Test Strategy

Run the files above, plus `tests/specify_cli/skills/`, `tests/specify_cli/assets/` and `tests/architectural/test_declared_install_diffs.py`. Then run `make test-fast`.

## Risks & Mitigations

- **Hand-edited golden files drift.** Use the generators.
- **A shorter long-path loses the Windows budget proof.** Compare the lengths.

## Review Guidance

- No migration was added or edited.
- `historical_skill_renders.json` is unchanged, or regenerated with a reason.
- The retired copies are proven by the completeness test.

## Branch Strategy

- **Strategy**: `single_branch`. This work package runs in the write checkout on `kitty/mission-orchestrator-api-retirement-01MAP9KQ`. There are no lanes and no worktree.
- **Planning base branch**: `main`
- **Merge target branch**: `main`. The Mission lands as one PR (#8569), and the Operator merges it.

> These fields are populated by `spec-kitty agent mission finalize-tasks`.

## Standing rules for every work package of this Mission

- **Read first.** Read [spec.md](../spec.md), [plan.md](../plan.md) and [research.md](../research.md), including the adversarial review dispositions. Read the charter, `.kittify/charter/charter.md`.
- **Re-grep before editing.** Every file list here was taken at `050d77c8`, before S1 (#8565) merged. Re-grep your surface, and record any drift with `add-history`.
- **No replacement** (C-001). No shim, no compatibility layer, no relocated `CONTRACT_VERSION`.
- **History is kept** (C-003). Never edit a shipped migration, released changelog or release notes, `docs/archive`, `docs/reports`, another Mission's `kitty-specs/`, or the body of an existing ADR.
- **Recorded data stays readable** (C-005). A recorded acceptance mode `"orchestrator"` and API-written status rows (claims with no `agent` key) stay readable.
- **Purpose before proxy** (DIRECTIVE_056).
  - Do not port a test whose only guarantee was that two doors agree.
  - Do not keep production code only so that tests have something to call.
  - Do not add a new gate to prove adherence.
- **Recording removed tests.** Each deleted test file, and each deleted test function, gets a row in `tests/architectural/data/removed_tests.json`, shaped like this:
  ```json
  {"file": "...", "kind": "retired", "subject": "...", "reason": "...", "mission": "orchestrator-api-retirement-01MAP9KQ", "work_package": "WPxx"}
  ```
  Add `"test": "Class::name"` for a single function.
- **Tests to run.**
  - `make test-fast`.
  - Every test file of each module you touched.
  - The owning subsystem directories named below.
  - The named architectural gate files only, never the bare `tests/architectural/` directory and never `make test-full` (`NO_FULL_HEAVY_SUITES_IN_MISSION`).
  - Run `uv sync --frozen --all-extras` first and use the checkout's `.venv`.
  - Classify any red with the baseline-red rule in AGENTS.md.
  - Record commands and pass/fail counts with `add-history`.
- **Lint and format.** `uv run --frozen ruff check <files>`, `uv run --frozen ruff format --check --force-exclude <files>`, and mypy on changed source files. Zero new issues, and no new suppressions.
- **Escalate** any decision you need through the orchestrator. It asks the Operator with AskUserQuestion, never only in prose.
