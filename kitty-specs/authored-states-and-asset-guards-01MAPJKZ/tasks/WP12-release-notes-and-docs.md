---
work_package_id: WP12
title: Release notes, upgrade guide and docs
dependencies:
- WP07
- WP08
- WP09
- WP10
- WP11
- WP15
- WP17
requirement_refs:
- C-010
- FR-010
- FR-020
- FR-009
- FR-021
- FR-022
- FR-023
- FR-024
- FR-025
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T058
- T059
- T060
- T061
- T066
- T102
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
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Re-planned for the Events 13.0.0 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): breaks documented honestly (generated clients, no Python package, no reducer, event_id record order, retired rows and guards, STATUS_LEDGER_UNPARSEABLE and doctor --fix, storage unredacted and not to be published); Core does not seed (item 13 overridden; consumer guidance only, linked); FR-020 revised (full actor served, DM 01MASHG67 rule); T102 added: reconcile WP14''s ADR 2026-10-29-1 amendment, the charter and AGENTS.md with Wayfinder 612f2bf and Events ADR-0011 (charter wording needs the Operator''s confirmation); depends on WP08 too'
- at: '2026-12-26T19:30:00Z'
  actor: claude
  action: 'Guarantee review applied (DMs 01MASSAXYSRYH01CRHPMT1Q9T5, 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1, 01MASSD87T65KYFAC7CHP35E02, 01MASSDEFA844XX33R5JWQA7AR, 01MASSDN0Q7VZ1BD3S90NTC0B6): T058 step 3 and T059 state each retirement as a break, honestly; T060 rewrites the CLAUDE.md consolidation sections to the one acceptance-coverage invariant and the two interim checks; issue dispositions add Charter #897 and Open Packs #531'
- at: '2026-12-26T21:00:00Z'
  actor: claude
  action: 'Operator rulings applied (26 Dec 2026): the CANCELED_REACHABLE_VIA_DEPENDENCY break statement removed, the refusal stated as kept and re-keyed (DM 01MASTTDMKW2N6WMJKJYDT6YP7); ACCEPTANCE_NOT_DECLARED stated as ruled (DM 01MASTTH4ZTWK1D8WMW98P6M1H); the S1 escape routes stated as refused until Open Packs authors them within #531 (DM 01MASTTMMYDYFRQFSMWGHN0QE3)'
- at: '2026-12-26T22:30:00Z'
  actor: claude
  action: 'Operator rulings applied (26 Dec 2026): Both, keep attribution (DM 01MASV9YAKVJ52D6WBXNSCMFQV, superseding DM 01MASSD87T65KYFAC7CHP35E02): the break statement for canceled-content and line attribution and for shared lanes removed; both canceled refusals stated as kept and re-keyed; the canceled-superseded attestation stated as an open question. Terminal means terminal (DM 01MASVE6ABTG14NRCDNFDK1V94, narrowing DM 01MASTTMMYDYFRQFSMWGHN0QE3): done and canceled are terminal; a reopen runs from approved only, on operator authority.'
- at: '2026-12-26T23:30:00Z'
  actor: claude
  action: 'Operator ruling applied (26 Dec 2026): Keep as an authorised annotation (DM 01MASX80TY8X3N49VD3BSHH2XX): T058 states that consolidate --attest-canceled-superseded is kept and how its recording changed (annotation on the canceled Work Package, operator authority, reason required; same lift and scope), with the Events-dependency fallback from WP06 history.'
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


> **Re-planned 26 Dec 2026 for the Events 13.0.0 full cut** (Operator ruling, Option C; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1): "breaking changes are documented honestly", and the governance documents are reconciled with Wayfinder, the Events charter and Events ADR-0011. "The proposal" is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`); Events' own break list is its `COMPATIBILITY.md` (Events WP06). Link Events' text; don't restate it.

## Objectives & Success Criteria

- The upgrade guide and the changelog state, plainly and as breaks where they are breaks (FR-010):
  - **Events 13 is a full cut.** Core consumes Events only through the generated clients `openkitty-events-mission-write-client` and `openkitty-events-mission-status-client`; the Python `spec-kitty-events` package is no longer a dependency. Both services run as a native build or on Java 25 (macOS natives were dropped, #352, so macOS needs Java 25), started by Core under the launcher contract (#434);
  - **close-and-keep:** every Mission made by any released Core before this one, rc9 included, is refused on this Core (`MISSION_LEDGER_NOT_FOUND`); the route is to finish or close it on a 12.x release. How Core tells, in one line: it asks the read service; when the service holds no ledger for the Mission, every status command refuses with that one code and writes nothing. The same code covers a Mission made on this Core whose ledger storage (`kitty-events/`) is not in the checkout: give both routes as the message does. Only `agent mission create` starts a ledger;
  - **Core does not seed.** Finishing open Missions before upgrading is the default. Re-logging a Mission by hand is consumer guidance only, Events' to document (proposal §9 item 13 was overridden by the Core owner; Events was asked to reword it). Link Events' text, and say Core offers no route of its own;
  - an unparseable ledger line is refused `STATUS_LEDGER_UNPARSEABLE` and repaired by hand; `spec-kitty doctor --fix` repairs a torn tail through Events' repair route (FR-023);
  - **what Core now reads:** the projections Events serves; Core keeps no reducer of its own. Records are ordered by `event_id` (the same as append order in a ledger only the service wrote); `reviewResult` stays until a later transition carries a new one; cancellation provenance is the last applied transition's;
  - **review independence (FR-020, revised):** the served actor is the full actor as written; the rule is the Operator's: independent when the roles differ and the profile or the tool differs; a role difference alone never separates. Remove the earlier "the model is not served" statement if any draft carries it;
  - **storage and publication:** the default ledger storage is `<main working tree>/kitty-events/`, which the user commits; Events serves ledgers unredacted and says ledgers are not to be published. Core writes into them what it already committed in `status.events.jsonl` before (actors, SHAs, review references) and no host or developer value of its own; say so, and link Events' warning;
  - **retired:** `MissionNextInvoked`, `ProjectInitialized` and `.kittify/canonical-events.jsonl` (the `canonical` kind of `events tail` is gone), `mission-events.jsonl` and `decisions.events.jsonl` writes, the dossier emitters, the status-log merge driver and the status-log-loss guards (FR-004, C-008, Core-owner decision on item 10), the `doing` alias; files already written are left as they are;
  - the writer-side changes a reader of a ledger may notice (FR-022): claims as annotations, `implementer` recorded at claim, `lane_head` on every transition, no `mission_slug` on rows, Retrospective rows on the Mission ledger;
  - authority (FR-017 to FR-019): recorded on transition rows (`authority {kind, basis, source}`); a step's `role` authority is enforced and shown but not recorded on Mission rows, which carry no such member (DM 01MARNM05GCCZFW2KV7F85Q561 fallback);
  - `--trust-assets` and project execution grants; Missions without Work Packages and the insufficient-definition refusal; Work Packages from any step; `on_transition` actions recorded, not executed.
- `docs/architecture/definition-driven-execution.md` describes S1b-α as built and corrects its S4 migration line (C-013 dropped).
- CLAUDE.md's Status Model, Events services and Shared Package Boundary sections, and the 9-lane machine description, match the code as merged (T060). The SaaS and Team Kitty sections are another Op's.
- The governance follow-ups from the approved WP14 are drafted (T102).
- These notes are for the release candidate the Operator cuts after S1b-α and S1b-β land, on Events `v13.0.0`.

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md` (R-11), `data-model.md` and `contracts/` before you start.

- **Changelog fragments** follow `docs/changelog/unreleased/README.md` (`<id>.<section>.md`, length limits). Never edit `CHANGELOG.md`.
- **Gates:** `pytest tests/architectural/test_no_legacy_terminology.py`, the docs tests (`grep -rl "docs/" tests/docs | head`), and Mission-not-feature wording.
- **Coordination.** The SaaS-residue cleanup Op edits CLAUDE.md's SaaS sections. Rebase onto it first if it has landed.
- **Charter wording** is confirmed by the Operator before it lands, as WP14's was; draft it, put it in the PR body and the history, and do not merge an unconfirmed charter change.

**Working rules (all WPs)**
- Purpose before proxy (CLAUDE.md, DIRECTIVE_056). Verify behaviour at public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`), and assert no private structure. Write no coverage-only tests. Keep the negative cases.
- Use acceptance-first where it gives feedback, and report the real sequence of what you did.
- No Mission-Type-specific rule (C-004): never branch on `research-inquiry`, `software-dev` or a state or step name.
- **No compatibility machinery** (spec C-010; Operator ruling, Option C, Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1): no adapter, fallback reader, duplicate writer, Events 12 reading or migration of old ledgers. Core consumes Events only through the generated clients and does not re-fold the ledger: it reads the projections Events serves and interprets them. A break is documented (WP12), not bridged.
- Run the tests you write or change, your blast radius, and `make test-fast`. Never run the whole suite (`NO_FULL_HEAVY_SUITES_IN_MISSION`). Record the commands and pass/fail counts in the WP history.
- `ruff check`, `ruff format --check --force-exclude <files>` and `mypy` must be clean on every file you touch, with no new suppressions. Keep complexity ≤ 15.
- Run `uv sync --frozen --all-extras` in your lane checkout and test with its own `.venv`.
- If you need an Operator decision, permission or guidance, ask with AskUserQuestion, never only in prose. Merge and release authority stays with the Operator.

**Out-of-map edits this WP is expected to make** (record a one-line rationale in the WP history when you make them):
- `docs/adr/4.x/2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events.md`, `.kittify/charter/charter.md`, `AGENTS.md` (WP14's): the reconciliation amendment (T102)
- `docs/adr/RETIRED.md`, `docs/guides/how-to/governance/connect-to-a-charter-service.md`: the carries in T066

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
  1. Add a section to `upgrade-to-4-0.md` covering every item above: what changed, which Missions are refused and how to finish or close them on 12.x (name the last 12.x release), installing the service runtime, granting execution to a pack, what a Mission Type without a lifecycle means, transition actions, authority.
  2. Remove statements made false by this Mission (the transitional limitations S1 listed; any "Events validates transitions" or Python-package wording).
  3. **Breaking changes from the guarantee review** (Operator rulings, 26 Dec 2026; plan "Guarantee review"). State each one plainly: what stops, what replaces it, and what a user does instead. Do not call a retirement a simplification without saying what it no longer catches.
     - **Force bridges guards only.** A forced move across an edge the lifecycle does not declare is refused, for example an operator's forced withdrawal from review where the lifecycle has no such edge. The route is an authored edge, usually with authority.
     - **Terminal means terminal.** `done` and `canceled` are terminal: no move leaves them, forced or authored, a self-transition included (Operator ruling "terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority", 26 Dec 2026, Decision Moment 01MASVE6ABTG14NRCDNFDK1V94). A `done` Work Package is not reopened and a canceled one is not revived; state this as a break (`--force` used to leave them). Reopening runs from `approved` only: the authored edge `approved -> planned`, on `operator` authority, with a reason. Open Packs #531 authors it beside the withdrawal (`for_review -> in_progress`, event `withdraw`, `authority: operator`, guard `review-ref`) ("Author them in Open Packs", Decision Moment 01MASTTMMYDYFRQFSMWGHN0QE3, narrowed by 01MASVE6ABTG14NRCDNFDK1V94). On Open Packs v0.5.0 both are refused until a pinned definition carries them. Name the Open Packs release that carries them if it has shipped when you write; otherwise say what a user does meanwhile (finish the Work Package along its declared edges, or cancel along a declared edge, knowing cancellation is final) and use WP06 T104's report for any other forced path whose outcome changed.
     - **Retired, with no replacement check:**
       - the approval lift;
       - "an unforced `in_review -> done` counts as approval";
       - the hollow-review and force-count warning and the forced-approval warning;
       - the arbiter-override classification;
       - commit-to-target stamp stripping. Commit-to-target `single_branch` Missions are now bounded like every other Mission; say what that can newly refuse.
     - **Retired attestations:**
       - `consolidate --attest-approved-reviewed` (a forced acceptance now counts, with its authority recorded);
       - `accept` / `consolidate --attest-no-implementation`, moved onto the accepting move as `move-task --attest-no-implementation --reason`.
     - **Canceled content is not a break.** A canceled Work Package's content is still refused even inside an accepted tip, both through a fully canceled dependency lane (`CANCELED_REACHABLE_VIA_DEPENDENCY`) and on a lane it shared with an accepted Work Package (`Divergence.canceled_content` and the mixed-lane attribution refusals; per-WP and line attribution, #5046, #6309, kept) (Operator rulings "Keep the canceled refusal" and "Both, keep attribution", Decision Moments 01MASTTDMKW2N6WMJKJYDT6YP7, 01MASV9YAKVJ52D6WBXNSCMFQV). The one change to state: "canceled" is read from the definition's canceled outcome, not from the state name.
     - **`consolidate --attest-canceled-superseded` is kept; its recording changed** (Operator ruling "Keep as an authorised annotation", Decision Moment 01MASX80TY8X3N49VD3BSHH2XX). It used to write a forced `canceled -> canceled` self-transition, which is now refused (terminal means terminal). It now writes an annotation on the canceled Work Package, never a transition; it is admitted only on `operator` authority (asserted while no authority resolver answers, recorded on the annotation) and `--attest-reason` is required. What it lifts is unchanged: only the attribution-evidence refusals, never a FAIL and never unreadable history, and only lane commits up to the `lane_head` stamped on the annotation. State what WP06's history reports when you write: if the pinned Events rc had no room for the annotation's record (plan C-001), say the flag is refused by name until that Events release and the remedy meanwhile is rework.
     - **Kept, re-keyed:**
       - only content covered by a recorded acceptance lands (`LANE_MOVED_AFTER_APPROVAL`, `APPROVAL_STAMP_MISSING`, `RESOLUTION_MERGE_UNREVIEWED`), keyed on the authored accepting edge and the execution grant;
       - a definition without `land` declares no acceptance, so consolidate refuses its code-lane content `ACCEPTANCE_NOT_DECLARED` (Operator ruling "Yes, refuse by name", Decision Moment 01MASTTH4ZTWK1D8WMW98P6M1H);
       - `CANCELED_REACHABLE_VIA_DEPENDENCY` and the shared-lane canceled-content refusals, re-keyed as above;
       - the review range shows the whole window, without the owned-path filter.
     - **Interim:** `REVIEW_NOT_INDEPENDENT` (now also refusing a hand-off: A claims, B implements, B approves), `IMPLEMENTATION_MISSING` and `OWNERSHIP_UNRESOLVED`. Each is retired once a definition declares the guard (Charter #897, Open Packs #531).

### Subtask T058b – The manual route for a Mission in flight (consumer guidance only)

Close-and-keep stands, and Core builds no reader or seeder of old ledgers (C-007, C-010). For users who want to carry a Mission forward rather than finish it on 12.x, point at Events' re-log guidance (the first row of each Work Package `from_lane: null` to its held state, the first Mission row `from_step: null`, written with Events' client). State plainly: it is a manual act outside Core; history before it is not carried; the old log stays as it is; once re-logged, the Mission has a ledger and reads on this Core like any other. Core's status doors refuse a Mission with no ledger by design, so Core offers no CLI route.

### Subtask T059 – Changelog fragments

- **Steps**: two fragments, `changed` (Events 13 full cut, generated clients, services, close-and-keep, the retired rows and guards, the independence rule, and the guarantee review's breaks of T058 step 3: force on declared edges only, terminal means terminal and the reopen from `approved`, the retired attestations and warnings, the re-keyed acceptance coverage and canceled-content refusals, the interim checks) and `added` (asset guards, grants, finalize from any step, notices, recorded transition actions, authority on edges and steps, Charter rc.12, `doctor --fix` status-log repair), each within the README's limits.
- **Parallel?**: yes.

### Subtask T060 – Architecture doc and CLAUDE.md

- **Steps**:
  1. `definition-driven-execution.md`: S1b-α as built, the residues left for S1b-β, S4's remaining scope.
  2. CLAUDE.md, only these sections: Status Model (Events serves the projections; Core interprets them and decides legality; no reducer; services only; record order by `event_id`; the "one reducer orders by wall clock" paragraph becomes history); the Events services section (both pins, the `v13.0.0` line, the clients; the read service is launched); Shared Package Boundary (no `spec-kitty-events` dependency; the generated clients from the release index; the drift check covers them); the coordination status-write guard paragraph (retired); the 9-lane machine description (the recorded lifecycle; "`canceled` reachable from all; force required to leave" becomes "a terminal is never left; a reopen runs from the accepting state along an authored edge on operator authority; force bridges guards only"); the Consolidation sections on mixed lanes (#5046, line attribution #6309: kept, re-keyed onto the definition's canceled outcome and the served history), the approval bound (#5668, #5721), work-package windows (#7403) and owned-file evidence (#6715), rewritten to the one acceptance-coverage invariant, the kept canceled-content refusals and the two interim checks, with the retired flags and codes removed. Keep each statement true to the code as merged.

### Subtask T066 – Retire D-6 wording; carries; issue dispositions

- **Steps**:
  1. Check the docs this WP touches for remaining D-6 wording, and align them.
  2. **Carry from WP17:** client 0.2.0rc12 and service-v0.1.0-rc.12 in `connect-to-a-charter-service.md`, the upgrade guide and the changelog fragments; a recorded journey on rc.10 is said to be recorded on rc.10.
  3. **Carry from Operation Alexandria (#8579):** repoint AGENTS.md's links to the retired ADR 2026-10-22-1 to `docs/adr/RETIRED.md`, and reword its rows 2026-10-22-1 and 2026-10-27-1 to name "ADR 2026-10-29-1 and its Amendment 2026-12-25" without "pending".
  4. Issue dispositions for the PR body (don't close anything by hand before the PR merges): #6195 closed by S1b-α (WP06); #6608 and #3893 commented and retargeted; #6609 and #6676 are already closed; Charter #897 and Open Packs #531 open, carrying the interim checks' retirement (follow-up).

### Subtask T102 – Reconcile WP14's amendment with the full cut (new)

- **Why**: WP14 (approved) amended ADR 2026-10-29-1 and the charter for "services own status ledgers" before the full-cut ruling. The ruling asks Core to reconcile with Wayfinder (`docs/context/architect-ruling-2026-12-26-events-full-cut.md` at wayfinder `612f2bf`, "Projections, not judgement"), the Events charter and Events ADR-0011.
- **Steps**:
  1. ADR 2026-10-29-1: add an amendment that records, citing the Wayfinder record and Events ADR-0011: Events releases on one `v*` line (`service-v*` ends; Events ADR-0004 superseded), covering the services, the three contract bundles and the generated client wheels; Events has no Python domain package, so Core consumes only the generated clients and pins the services through `spec-kitty service vendor`; launching is kept apart from the ledger (`contracts/service-launch`); Core does not re-fold the ledger. Name the earlier clauses it overrides (the body's Python-package and `service-vX.Y.Z` wording, the D-9 history), each left as written.
  2. Charter, External Contract Packages: replace the `spec-kitty-events` package consumption (bounded SemVer range of the Python package, hash-locked) with the generated clients; check the "client side that stays in core" list (the EventBridge port, the launcher, the pinned clients) against what WP06 decided about the EventBridge. Draft only; the Operator confirms the wording.
  3. AGENTS.md: the same alignment.
  4. Wayfinder: if Core's ADR now records something Wayfinder does not, draft a note for Wayfinder's lander following Wayfinder's practice; don't push to Wayfinder from this WP.

### Subtask T061 – Gates

- **Steps**: run the terminology guard and the docs tests, and fix every finding.

## Test Strategy

- `python -m pytest tests/architectural/test_no_legacy_terminology.py tests/docs -q`.

## Risks & Mitigations

- **Overclaiming.** State what is not done (S1b-β, S4), and what is not enforced (`limits.network`, read-only repository access, authority on Mission rows).
- **Restating Events.** Link Events' `COMPATIBILITY.md` and guides; Core's notes say what changes for a Core user.

## Review Guidance

- Every break is stated as a break; the route for refused Missions is concrete; Core offers no seeding.
- No claim outruns the code; the independence rule is the Operator's.
- Only the named CLAUDE.md sections changed; the charter change waits for the Operator's confirmation.

## Progress & Status

Progress and status live in the Mission's status log, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP12 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
