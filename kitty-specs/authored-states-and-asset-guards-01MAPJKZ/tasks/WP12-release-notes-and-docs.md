---
work_package_id: WP12
title: Release notes, upgrade guide and docs
dependencies:
- WP07
- WP09
- WP10
- WP11
- WP15
- WP17
requirement_refs:
- FR-010
- FR-020
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T058
- T059
- T060
- T061
- T066
phase: Phase 5 - Release
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: release notes record the served-actor basis (FR-020, DM 01MASGBS5MJAZFXC1VDHY892CD), the meta.json marker and MISSION_LEDGER_MISSING, the retired MissionNextInvoked and ProjectInitialized rows, the storage and runtime facts; authority-on-rows claim held until #429 lands'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70): release notes state MISSION_LEDGER_NOT_FOUND with both routes, no marker; marker caveat on the manual route removed (a re-logged Mission has a ledger and reads; Core offers no route of its own); link Events LAUNCHER.md rewording (Core does not seed)'
agent_profile: scribe-sally
authoritative_surface: docs/
create_intent:
- docs/changelog/unreleased/8538-s1b-alpha-events-13.changed.md
- docs/changelog/unreleased/8538-s1b-alpha-asset-guards.added.md
execution_mode: code_change
model: ''
owned_files:
- CLAUDE.md
- docs/guides/how-to/installation/upgrade-to-4-0.md
- docs/architecture/definition-driven-execution.md
- docs/changelog/unreleased/8538-s1b-alpha-events-13.changed.md
- docs/changelog/unreleased/8538-s1b-alpha-asset-guards.added.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP12 – Release notes, upgrade guide and docs

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP12 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release (spec C-001), inherited through this WP's dependencies. Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- The upgrade guide and the changelog state the following (FR-010):
  - the move to Events 13;
  - status reads and writes go through the Events services, with the runtime they need (native build or Java 25);
  - close-and-keep: **every Mission made by any released Core before this one, rc9 included, is refused on this Core** (`MISSION_LEDGER_NOT_FOUND`), and the route is to finish or close it on a 12.x release (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). Say how Core tells, in one line: it asks the Events read service; when the service holds no ledger for the Mission, every status command refuses with that one code and writes nothing. The same code covers a Mission made on this Core whose ledger storage (`kitty-events/`) is not in the checkout: give both routes as the message does. Only `agent mission create` starts a ledger;
  - Core does not seed: Events' `LAUNCHER.md` ("Missions in progress at the upgrade") is being reworded at the Operator's request to say Core does not seed Missions in progress. Link Events' text rather than restating it;
  - **a recorded change of basis for review independence (FR-020; Operator ruling, 26 Dec 2026, Decision Moment 01MASGBS5MJAZFXC1VDHY892CD):** reads through the Events read service give the actor as `{tool, role, profile}`, with no model, so the independence check no longer tells apart two actors that differ only in model. State it plainly, as a deliberate change, in the changelog and the upgrade guide;
  - the storage and the runtime: the default ledger storage is `<main working tree>/kitty-events/`, which the user commits (an opt-in ledger worktree is Events' to document: link `LAUNCHER.md` "The storage folder in git"); the services run as a native build or on Java 25, and macOS natives were dropped (#352), so macOS needs Java 25; the read service is reached through its launcher contract (spec-kitty-events #434);
  - retired rows: `MissionNextInvoked` is no longer written, and `ProjectInitialized` and `.kittify/canonical-events.jsonl` are no longer written or read (the `canonical` kind of `events tail` is gone); a file already written is left as it is;
  - lead with the default (Operator ruling on #428, 26 Dec): **finish your open Missions before upgrading to the Events 13 line**. A "log them again" path may be described as consumer guidance only, never automated or offered by Core (#428's guidance: the first move starts with `from_step: null` at the Mission's current step, and its definition is the frozen ref or a `user-defined` marker labelled as re-logged; link Events' text rather than restating it). Say the same on #8581 when the PR lands (comment only with the Operator's go-ahead);
  - `--trust-assets` and project execution grants;
  - Missions without Work Packages, and the insufficient-definition refusal;
  - Work Packages from any step.
- `docs/architecture/definition-driven-execution.md` describes S1b-α as built and corrects its S4 migration line (`:249`, C-013 dropped).
- CLAUDE.md:
  - the Status Model section (the Events 13 continuity fold; Core decides legality; services only);
  - the Events services section (write-service pin, clients; correct the stale charter pin version);
  - the 9-lane machine description becomes the recorded lifecycle.
  The SaaS and Team Kitty sections are another Op's (coordinate; don't edit them).
- These notes are for the release candidate the Operator cuts after S1b-α and S1b-β land.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Changelog fragments** follow `docs/changelog/unreleased/README.md` (`<id>.<section>.md`, length limits). Never edit `CHANGELOG.md`.
- **Gates:** `pytest tests/architectural/test_no_legacy_terminology.py`, the docs tests (`grep -rl "docs/" tests/docs | head`), and Mission-not-feature wording.
- **Coordination.** The SaaS-residue cleanup Op edits CLAUDE.md's SaaS sections. Rebase onto it first if it has landed.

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
- None expected.

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP12 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T058 – Upgrade guide

- **Steps**:
  1. Add a section to `upgrade-to-4-0.md` covering:
     - what changed;
     - which Missions are refused, and how to finish or close them on 12.x (name the last 12.x release);
     - installing the service runtime;
     - granting execution to a pack;
     - what a Mission Type without a lifecycle now means;
     - `on_transition` actions: recorded, not executed until S4 (FR-016);
     - authority (FR-017 to FR-019): an edge's `authority` and a step's `role` under the activation's authority source; no source means asserted; a named source is unavailable because Core ships no resolver, which for now is reported and does not block (moves go through as asserted; refusals arrive with the first real resolver); rows record the authority from Events 13.0.0 (hold this claim until spec-kitty-events #429 has landed in the release; if 13.0.0 ships without it, say the authority is enforced and shown in output but not recorded on rows, DM 01MARNM05GCCZFW2KV7F85Q561); cancelling the undertaking needs `operator` authority, built in S4.
  2. Remove statements made false by this Mission, such as the transitional limitations S1 listed.

### Subtask T058b – Documenting the manual migration route (Operator ruling, 25 Dec 2026, DM 01MAQSHQMJ7TT3W42471YFXB33)

Close-and-keep stands, and Core builds no reader of old logs. The upgrade guide documents, for operators and users who want to carry a Mission forward rather than finish it on 12.x, how to do it by hand with **null-source transitions**:
1. Note each Work Package's held state on 12.x (`spec-kitty agent tasks status`).
2. On this Core, record the Mission Type with a `work_package_lifecycle`.
3. Write each Work Package's position as its first row, `from_lane: null` to the held state, through the service, following Events' re-log guidance. Core offers no CLI route for this: every Core status door refuses a Mission the service holds no ledger for (`MISSION_LEDGER_NOT_FOUND`), by design, so the re-log is made with Events' client, as Events documents.

State plainly that this is a manual operator act, that history before it is not carried, and that the old log stays as it is. Once re-logged, the Mission has a ledger and reads on this Core like any other; nothing else is needed. Link #428's re-log text for Mission-level rows (`NextStepIssued from_step: null` plus a `user-defined` marker) rather than restating it, and note the limit Events states: a storage `status.events.jsonl` holding Events 12 rows still gives `EVENTS_12_LOG`.

### Subtask T059 – Changelog fragments

- **Steps**: write two fragments, `changed` (Events 13, services, close-and-keep) and `added` (asset guards, grants, finalize from any step, notices, recorded transition actions, authority on edges and steps, Charter rc.12), each within the README's limits.
- **Parallel?**: yes.

### Subtask T060 – Architecture doc and CLAUDE.md

- **Steps**:
  1. Update `definition-driven-execution.md`: S1b-α as built, the residues left for S1b-β, and S4's remaining scope.
  2. Update the CLAUDE.md sections named above, editing only those sections. Keep each statement true to the code as merged.

### Subtask T066 – Retire D-6 wording; issue dispositions

- **Steps**:
  1. WP14 amended the charter, AGENTS.md's External Contract Packages text and ADR 2026-10-29-1. Check the docs this WP touches for any remaining D-6 wording, and align them.
  4. Issue dispositions, for the PR body. Don't close anything by hand before the PR merges:
     - #6195 (lane-transition cut-over): closed by S1b-α (WP05/WP06);
     - #6608 and #3893 (epics): comment on what S1b-α delivered, and retarget what remains;
     - #6609 and #6676 are already closed as overtaken (Operator, 25 Dec); don't list them.

- **Carry from WP17 (Charter rc.12).** After WP17, Core refuses an rc.10 Charter service. `docs/guides/how-to/governance/connect-to-a-charter-service.md`, `docs/guides/how-to/installation/upgrade-to-4-0.md` and the existing changelog fragments still name client and service rc.10. Update them to client 0.2.0rc12 and service-v0.1.0-rc.12. Where a recorded journey run names rc.10, say it was recorded on rc.10 rather than re-recording it, unless you can re-run it. `.kittify/release/shared-package-compatibility.json` does not record the Charter client, because the drift check covers only spec-kitty-events. Leave that file as it is, and note the gap in the PR.

- **Carry from Operation Alexandria (Operator-accepted; #8579, merged as d6be4e70).** Alexandria retired 62 ADRs into `docs/adr/RETIRED.md`, among them 2026-10-22-1 and 2026-10-27-1. AGENTS.md's "Events services (ADR 2026-10-29-1)" bullet (main d6be4e70, L741) still links the deleted ADR 2026-10-22-1 (twice). This WP repoints those links to `docs/adr/RETIRED.md`. `RETIRED.md` rows 2026-10-22-1 and 2026-10-27-1 cite ADR 2026-10-29-1's Amendment 2026-12-25 as pending (S1b-α). Neither retired ADR has an amendment of its own: "its" means ADR 2026-10-29-1 (Curator, 26 Dec). Reword both rows to name "ADR 2026-10-29-1 and its Amendment 2026-12-25" without "pending", since WP14's amendment lands with this Mission. `docs/adr/RETIRED.md` is in this WP's reach (out-of-map edit; note it). Rebase over main first.

### Subtask T061 – Gates

- **Steps**: run the terminology guard and the docs tests, and fix every finding.

## Test Strategy

- `python -m pytest tests/architectural/test_no_legacy_terminology.py tests/docs -q`.

## Risks & Mitigations

- **Overclaiming.** State what is not done (S1b-β, S4), and what is not enforced (`limits.network`, read-only repository access).

## Review Guidance

- The route for refused Missions is concrete.
- No claim outruns the code.
- Only the named CLAUDE.md sections changed.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP12 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
