---
work_package_id: WP14
title: 'Charter and ADR amendment: services own status ledgers'
dependencies: []
requirement_refs:
- FR-001
- C-008
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: 4670ff32e01590ed06e2691f011e64ad6c4fce4e
created_at: '2026-12-25T20:47:36.135157+00:00'
subtasks:
- T067
- T068
- T069
phase: Phase 0 - Foundations
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
agent_profile: scribe-sally
authoritative_surface: .kittify/charter/
create_intent: []
execution_mode: code_change
model: ''
owned_files:
- .kittify/charter/charter.md
- docs/adr/4.x/2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP14 – Charter and ADR amendment: services own status ledgers

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP14 --note "..."`.

---

## Objectives & Success Criteria

- The charter's External Contract Packages section states the Operator's 25 Dec 2026 rulings, in the exact wording the Operator approved (analysis findings C1 and C2):

  > Core reads and writes status only through the Events read and write services and their released clients. The CLI launches both, bounded by a configured root, and never addresses ledger files, their location or their persistence, which the services own (Operator rulings, 25 Dec 2026). The client side that stays in core: the EventBridge port, the service launcher and the pinned clients.

- ADR 2026-10-29-1 carries a dated amendment superseding D-6.
- AGENTS.md's Events services bullet agrees with both.
- No code changes. WP05 depends on this WP, so the code never runs ahead of the governance text.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Charter** `.kittify/charter/charter.md`, lines about 427-430:
  - replace "The read service is pinned for CI conformance only, and the CLI never launches it." with the approved text;
  - replace the "client side stays in core: the EventBridge port, `write_service_protocol`, the launcher, `kernel.locks`, and the Python oracle tests" list with the approved list.
  Keep the rest of the paragraph, and update its "Still open" sentence only where the approved text makes it false.
- **ADR.** Add an "Amendment 2026-12-25" section to `docs/adr/4.x/2026-10-29-1-…md`: D-6 is superseded, services are bounded by a configured root, reads and writes go through the services, Events owns persistence (spec C-008). Cite the Decision Moments 01MAQ93ANZXV38N132XNQ5M67K, 01MAQE78YVFPFHC1SV2XDPKB4P and 01MAQE7HSRH8VBEY1CEB12AAJY.
- **AGENTS.md** (CLAUDE.md is a symlink to it): change the Events services bullet's "never launched by the CLI" and read-service-pin statements to match. This is an out-of-map edit; WP12 later edits other sections of the same file. Rebase onto `claude/core-saas-residue-cleanup` if it has landed.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `AGENTS.md (CLAUDE.md symlink)`: Events services bullet aligned with the amendment (T069)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP14 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T067 – Charter amendment

- **Steps**: apply the approved wording verbatim. Don't paraphrase it, and add no other change to the charter.

### Subtask T068 – ADR 2026-10-29-1 amendment

- **Steps**: append a dated amendment following the ADR's existing amendment style. Keep the original text (ADRs are history).

### Subtask T069 – AGENTS.md alignment and gates

- **Steps**:
  1. Align the Events services bullet in AGENTS.md.
  2. Run `pytest tests/architectural/test_no_legacy_terminology.py`, and any charter or docs consistency tests (`grep -rl "charter.md" tests/architectural tests/docs | head`).

## Test Strategy

- The terminology guard, plus the charter and docs tests the grep finds.

## Risks & Mitigations

- **Wording drift.** Apply the approved text exactly. Any further change needs the Operator (AskUserQuestion).

## Review Guidance

- The charter text matches the approved wording verbatim.
- The ADR amendment is dated and cites the rulings.
- No code changed.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP14 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
