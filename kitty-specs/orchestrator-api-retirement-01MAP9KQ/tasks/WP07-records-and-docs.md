---
work_package_id: WP07
title: 'Records: ADR, charter, AGENTS.md, docs, changelog'
dependencies:
- WP06
requirement_refs:
- FR-010
- FR-011
- FR-013
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T031
- T032
- T033
- T034
- T035
phase: Phase 6 - Records
history:
- at: '2026-12-25T10:52:20Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: curator-carla
authoritative_surface: docs/
create_intent:
- docs/adr/4.x/2026-12-25-1-the-orchestrator-api-interface-is-withdrawn.md
- docs/changelog/unreleased/8569.breaking.md
execution_mode: code_change
model: ''
owned_files:
- docs/adr/4.x/2026-12-25-1-the-orchestrator-api-interface-is-withdrawn.md
- docs/adr/4.x/2026-10-07-2-governed-planning-application-seam.md
- docs/adr/4.x/2026-10-01-2-mission-status-read-api-and-dashboard-extraction.md
- docs/adr/4.x/2026-10-04-5-approval-stamp-bounds-the-approved-claim.md
- docs/adr/4.x/2026-10-06-3-evidence-gates-check-origin-freshness.md
- docs/adr/3.x/2026-09-19-1-*.md
- docs/adr/README.md
- .kittify/charter/charter.md
- AGENTS.md
- README.md
- docs/api/**
- docs/guides/**
- docs/architecture/**
- docs/context/**
- docs/migrations/**
- docs/development/**
- docs/convergence/landing.md
- site/moves.yaml
- site/legacy-redirects.json
- site/url-baseline.txt
- tests/docs/test_redirect_spine.py
- docs/changelog/unreleased/8569.breaking.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP07 – Records: ADR, charter, AGENTS.md, docs, changelog

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `curator-carla`
- **Role**: `implementer`
- **Agent/tool**: `claude`

If the profile cannot be loaded (for example `CHARTER_PROVIDER_NOT_ESTABLISHED`), run `spec-kitty agent profile show curator-carla` and follow what it returns, or say that it is unavailable.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status --mission orchestrator-api-retirement-01MAP9KQ`).
- **You must address all feedback** before your work is complete.
- **Report progress** with `spec-kitty agent tasks add-history WP07 --mission orchestrator-api-retirement-01MAP9KQ --note "..."`.

---

## Markdown Formatting

Wrap HTML/XML tags in backticks. Use language identifiers in code blocks.

## Objectives & Success Criteria

The records match the code (FR-010, FR-011, FR-013):
- a Core ADR records the withdrawal and supersedes ADR 4.x `2026-10-07-2`;
- related ADRs carry pointers;
- the charter states the `--feature` rule itself;
- AGENTS.md's 7 passages lose their API residuals;
- the four dedicated pages are deleted with redirects;
- about 35 live pages no longer describe the interface;
- a `.breaking` fragment announces it.

Done when these pass and no live doc page links to a deleted page:
- the docs gates: `tests/docs/`, `tests/architectural/test_docs_cli_reference_parity.py` and the docs frontmatter and link tests in `tests/docs`;
- the redirect spine;
- `tests/architectural/test_no_legacy_terminology.py`.

## Context & Constraints

- **History is untouched** (C-003). The bodies of existing ADRs, released changelog and release notes, `docs/archive`, `docs/reports`, `docs/plans` and other Missions' `kitty-specs/` stay as they are. Amendments are appended, dated 2026-12-25.
- **Generated files.** Do not regenerate `docs/development/page-inventory.yaml` or `docs-retrieval-index.yaml`; a bot does that after merge. Regenerate `docs/api/cli-commands.md`'s generated block (from around :4325) with its generator.
- **The successor, worded honestly.** Programmatic readers use `--json` on ordinary commands today (`agent tasks status --json`, `next --json`). The Mission Status Read API (ADR 4.x `2026-10-01-2`) is the intended read surface; it is pinned for CI conformance only and not launched by the CLI.
- **Wayfinder.** The Architect records the withdrawal there: open-kitty/wayfinder#150, proposed and not approved. Cite it as a proposal.
- **Terminology.** Write Mission, not feature; "consolidate", not a bare "merge"; and name the sense of "routing".

## Subtasks & Detailed Guidance

### Subtask T031 – The ADR

- **Create** `docs/adr/4.x/2026-12-25-1-the-orchestrator-api-interface-is-withdrawn.md`.
  - Follow the frontmatter and structure of the newest 4.x ADRs, for example `2026-12-17-1-the-tracker-integration-is-retired.md`.
  - **Status: Accepted?** No. Mark it **Proposed** unless the Operator says otherwise. The Operator decides acceptance at merge.
- **Content:**
  - **Context.** A second door with a weaker landing executor (no claim gate, no rollback door). Its consumers are archived (D2), and "Orchestrator 2" is not a client (D4).
  - **Decision.** Withdraw the interface, its contract (`3.3.0`), `contract_gate`, the API-only consolidation entry points and design authoring with its receipt gates (D3). No replacement write API and no compatibility layer. The Charter served-definition check stays at `agent mission create`.
  - **Consequences.**
    - Users who scripted `orchestrator-api` move to ordinary commands with `--json`.
    - API-authored Missions lose their receipt provenance check.
    - Leftover receipt and lock files are harmless.
    - The installed skills are retired by the sync.
  - **What was kept**, from inventory §4: the seams the API forced out (`next_invocation_lifecycle`, `_read_path_resolver`, `entry_preflight` / `origin_gate`, `done_bookkeeping`, `lane_cleanup`, `cross_mission_scope.landing_refusal`). Crossroads' list of what is kept whichever option is chosen still stands, except "a programmatic surface … that versions honestly".
  - **Supersedes** `2026-10-07-2`.
  - **Links:** #8569, Wayfinder #150, this Mission.
- **Existing ADRs:**
  - Add `Status: Superseded by 2026-12-25-1` to `2026-10-07-2`, keeping its frontmatter `status` field consistent with how other superseded ADRs do it (grep `Superseded` under `docs/adr/`).
  - Append a dated amendment note to `2026-10-01-2` (the `mission-state` / `list-ready` re-point promise is withdrawn), `2026-10-04-5`, `2026-10-06-3` and 3.x `2026-09-19-1`: their `orchestrator-api` and `consolidate-mission` parts are withdrawn. Do not rewrite their bodies.
  - Add the new ADR to `docs/adr/README.md` if it indexes ADRs.
  - **Added during WP03 by Operator decision.** Append a dated amendment note to ADR 3.x `2026-09-26-1-ci-coverage-honesty.md`. The shrink-only coverage-honesty guard (three tests, `.github/ci-foreign-coverage-baseline.json`, and the guard-only parts of `scripts/ci/coverage_guard_lib.py`) was retired on 2026-12-25 because "this is covered by Sonar". This is an out-of-map edit; record it.
  - **Upgrade-note wording, from the WP02 review.** Project copies of the retired skills are removed by `spec-kitty upgrade`. Global (HOME) copies are removed on the first ordinary command after the upgrade, not by `upgrade` itself. Edited copies are kept, with a warning.

### Subtask T032 – Charter line 700 and AGENTS.md

- **`.kittify/charter/charter.md`** (around :700). State the rule itself:
  > `--feature` is a forbidden CLI flag for new code; it is acceptable only as a hidden secondary alias.

  Drop the `upstream_contract.json` citation. The Operator decided this on 2026-12-25. Per the charter's amendment rule, state the convention that now holds and add no dated note.
- **`AGENTS.md`** (`CLAUDE.md` is a symlink to it). The 7 passages under "Consolidation & Preflight Patterns" are at around :624, :626, :640, :648, :652, :654 and :656. In each, delete the API residual sentences:
  - `orchestrator-api consolidate-mission`, `accept-mission`, `PREFLIGHT_FAILED`, `data.preflight_error_code(s)`, `teardown_error_code`;
  - the contract versions;
  - "the orchestrator-api path has no rollback door";
  - the API-only residual list items.
  Keep the rest of each passage intact. Re-read each passage after editing: it must still read as one coherent rule.

### Subtask T033 – Dedicated pages and redirects

- **Delete:**
  - `docs/api/orchestrator-api.md`;
  - `docs/guides/how-to/collaboration/run-external-orchestrator.md`;
  - `docs/guides/how-to/collaboration/build-custom-orchestrator.md`;
  - `docs/guides/tutorials/orchestrator-quickstart.md`.
- **Decide `docs/api/event-envelope.md`** (it describes `upstream_contract.json` and `contract_gate`): delete it with a redirect, or rewrite it if anything else in it is live (review finding 12).
- **Redirects.** Add entries in `site/moves.yaml`, `site/legacy-redirects.json` and `site/url-baseline.txt`, pointing at the nearest live page. Update `tests/docs/test_redirect_spine.py:227` (`reference/orchestrator-api.html`).
- **Indexes and links:**
  - indexes: `docs/api/README.md` (around :20, :42), `docs/guides/how-to/collaboration/README.md` (around :15-16), `docs/guides/tutorials/README.md` (around :17), root `README.md` (around :182, :194);
  - incoming links: `multi-agent-workflow.md`, `multi-agent-mission-development.md`, `run-an-autonomous-mission.md`, `parallel-development.md`, `docs/architecture/multi-agent-orchestration.md`.

### Subtask T034 – Live pages

Edit the pages listed in research/verification-2026-12-25.md, "Docs". The groups are `docs/api/*`, `docs/architecture/*`, `docs/context/orchestration.md`, the how-to guides, `docs/migrations/*`, `docs/development/*` (including `pr-landing.md:421`, which cites the JSON), `docs/convergence/landing.md` and `docs/assets/spec-kitty-evolution-v1-to-v3.html`.
- **Leave alone:** `docs/architecture/status-model.md` (WP05 changed it) and `docs/development/reference/optional-lamport-clock-consumers.md` (WP01 changed it). Re-check both read well.
- **Rewrite in place** a passage that describes behaviour that still exists through the CLI. Delete a passage that only describes the API.

### Notes from WP05

- **AGENTS.md (Status Model Patterns).** `emit_inner_state_changed` now has **five** call sites, not "six".
- **`tests/architectural/test_no_dead_src_path_literals`** is red on WP07-owned docs that name deleted source paths: `docs/api/event-envelope.md`, `docs/api/orchestrator-api.md`, `docs/context/orchestration.md`, `docs/architecture/04_implementation_mapping/README.md` and `docs/development/how-to/manage-issue-tracker.md`. WP07 must leave it green. Run it.
- **Upgrade note.** The incumbent notice (WP05) already says the interface is withdrawn with no replacement, and points to `--json` today and to the Mission Status Read API "when it is offered". Keep the changelog fragment consistent with it.

### Notes from WP06

- **`tests/architectural/test_docs_cli_reference_parity.py::test_visible_paths_match_reference`** is red: the CLI reference docs still list the removed `orchestrator-api` paths. Regenerate the generated block of `docs/api/cli-commands.md` with its generator, and make this test green.
- **AGENTS.md** still names `approved_bound_refusal`, which WP06 deleted. Remove it with the other API residue in the Consolidation & Preflight passages.

### Note from WP04 – the terminology guard

`tests/contract/test_terminology_guards.py::test_no_removed_orchestrator_api_command_names_in_live_docs` was kept unchanged. It forbids three long-removed subcommands, and its fix text still points at the now-removed verbs.
- **Do:** update the fix text so it no longer points at the removed interface. This is an out-of-map edit; record it.
- **Do not** add a new docs gate (orchestrator decision, DIRECTIVE_056).

### Subtask T035 – Changelog

- **Create `docs/changelog/unreleased/8569.breaking.md`.** One entry stating:
  - `spec-kitty orchestrator-api` and its verbs are withdrawn;
  - the two skills are retired;
  - design authoring and its receipt gates are removed;
  - what to use instead (`--json` on ordinary commands);
  - #8569.
- **Add an `.upgrade-notes` fragment as well** if the content calls for one: installed skills are removed by the sync, and leftover `spec-kitty-design` receipt and lock files are harmless.
- **Format:** follow `docs/changelog/unreleased/README.md`.

## Test Strategy

Run `tests/docs/`, `tests/architectural/test_no_legacy_terminology.py`, `test_docs_cli_reference_parity.py`, `tests/contract/test_terminology_guards.py` and any ADR, frontmatter or link checker under `tests/docs` or `scripts/docs`. Then run `make test-fast`.

## Review Guidance

- Existing ADR bodies are unchanged; only notes are appended.
- No live page names `orchestrator-api` as a usable command.
- Every redirect resolves.
- The charter line states the rule.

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
