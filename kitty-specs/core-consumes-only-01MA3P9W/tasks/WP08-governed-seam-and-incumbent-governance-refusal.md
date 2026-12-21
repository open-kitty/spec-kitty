---
work_package_id: WP08
title: Governed seam and the thin guidance command
dependencies:
- WP05
requirement_refs:
- FR-012
- FR-017
- NFR-002
- NFR-003
- SC-004
- FR-020
- FR-015
planning_base_branch: feat/core-consumes-only
merge_target_branch: feat/core-consumes-only
branch_strategy: Planning artifacts for this mission were generated on feat/core-consumes-only. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/core-consumes-only unless the human explicitly redirects the landing branch.
subtasks:
- T032
- T033
- T043
- T045
- T046
- T047
phase: Phase 2 - Replacement
history:
- at: '2026-12-18T05:46:43Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: python-pedro
authoritative_surface: src/specify_cli/core/governance_provider.py
create_intent:
- tests/invocation/test_dispatch_provider_options.py
- src/specify_cli/cli/commands/agent/profile.py
- tests/core/provider_double.py
- tests/integration/test_governed_seam.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/core/governance_provider.py
- src/specify_cli/core/mission_creation.py
- src/specify_cli/cli/commands/charter/**
- src/specify_cli/cli/commands/next_cmd.py
- src/specify_cli/cli/commands/agent/workflow.py
- src/specify_cli/cli/commands/agent/workflow_executor.py
- src/specify_cli/cli/commands/agent/mission_create.py
- src/runtime/next/prompt_builder.py
- src/runtime/next/runtime_bridge.py
- src/runtime/next/runtime_bridge_engine.py
- tests/core/test_governance_provider.py
- tests/core/provider_double.py
- tests/integration/test_governed_seam.py
- src/specify_cli/services/policies.py
- src/specify_cli/cli/commands/agent/profile.py
- src/specify_cli/cli/commands/dispatch.py
- tests/invocation/test_dispatch_provider_options.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP08 – Governed seam and the thin guidance command

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `claude`

Then load the action context yourself: `spec-kitty charter context --action implement --profile python-pedro`. Read the referenced sources directly; this prompt points at them, it does not reproduce them.

---

## ⚠️ IMPORTANT: Review Feedback

- **Has review feedback?** Check the `review_ref` field in the event log (`spec-kitty agent tasks status`).
- Address every feedback item before your work is complete; record progress with `spec-kitty agent tasks add-history <WPID> --note "..."`.

---

## Objectives & Success Criteria

- D-3 holds against a contract double: operations requiring the provider's input refuse while it is unavailable (absent `on_unavailable` == `refuse`), inspection and recovery stay usable, one step-scoped consultation happens before the advance, and `charter context` answers nothing locally.
- FR-008's refusal is retired (Operator, round 4): incumbent governance paths are only reported by `upgrade` (WP10). This WP builds no incumbent detection, predicate, seeds or refusal code.

## Context & Constraints

- Spec: `kitty-specs/core-consumes-only-01MA3P9W/spec.md` (requirements this WP serves are listed in its frontmatter `requirement_refs` after finalize).
- Plan: `plan.md` (Implementation Concern Map), `research.md` (R-01..R-11), `data-model.md`, `contracts/cli-surface.md`, `quickstart.md`, `occurrence_map.yaml` (this Mission is a bulk edit: every `charter` import you touch is classified there; record per-file outcomes in your commit messages).
- Squad dispositions: `research/post-spec-squad.md`.
- Direction: Wayfinder ADR-0007 (Core executes and consumes; no local resolution, layering, default or fallback; three provider situations); Wayfinder PR #74 proposal §9 (deletion first). Read them yourself; do not rely on this summary.
- Constraint C-003: build nothing that only keeps the incumbent working. Phase 1 (WP01–WP05) is the cut: WP01 deletes the package, WP02–WP04 make the tree import and run again by removing Core's use of it (answering "none", the provider, or the recorded definition), WP05 qualifies the cut. The tree may be red between WP01 and WP05 (spec Assumptions; RC9 is the instrument). Phase 2 (WP06–WP11) adds replacement behaviour on the qualified tree.
- Constraint C-002: PRs #8333 and #8334 stay untouched; if you edit a file #8334 also edits, keep the provider interface (`core/governance_provider.py` public functions) stable.
- Test policy: `make test-fast`, the owning subsystems' test directories, and the specific architectural gate files you touch (CLAUDE.md "Test policy"). Every refusal or absence assertion is paired with a positive control on the same fixture (tactic `acceptance-criteria-non-vacuity`). ruff, mypy and `make format-check-files` clean; no new suppressions; complexity <= 15.
- Ownership: phase-1 WPs are codebase-wide (they reach every importer, including tests, CI and scripts); phase-2 WPs stay inside `owned_files`, and a small out-of-map edit needs a one-line rationale in the commit message.

## Branch Strategy

- **Strategy**: lane-based execution; `finalize-tasks` computes lanes from the declared dependencies.
- **Planning base branch**: `feat/core-consumes-only`
- **Merge target branch**: `feat/core-consumes-only`
- Prepare the workspace only with `spec-kitty agent action implement WP08 --mission core-consumes-only-01MA3P9W --agent <name>`; never hand-pick a base branch.

**Dependencies**: WP05 (a claim gate: they must be approved or done).

## Subtasks & Detailed Guidance

### Subtask T032 – The provider states (R-3 as refined by the `on_unavailable` ruling)

Purpose: FR-017. Operator's ruling (dispatcher, 2026-12-18; spec Decisions recorded; open-kitty/wayfinder#83): "distinguish operational failure handling from governance exemptions. Core may own the former, not the latter. For the current integration, absence and explicit `refuse` should have equivalent semantics for operations requiring the unavailable input. Unrelated inspection and recovery remain usable."

- Operations requiring the provider's input (create; next, implement, review) refuse while the provider is unavailable, whether `on_unavailable` is absent or `refuse`.
- An explicit provider refusal refuses; an unreadable pointer is unavailable.
- `status`, `doctor`, `upgrade`, `migrate ledger` and `charter context` (reporting the unavailability) stay usable on the same fixture.
- Core adds no policy keys and no exemption semantics. Do not implement a `report`/"proceed with the gap" mode; record it as referred to Charter/First Contact (wayfinder#83).
- Creation needs the provider's definition and refuses until #8334 supplies one; SC-004's create case is covered by that refusal (settled in squad §5 row 21).

### Subtask T033 – Thin `charter context` and the bound

Purpose: FR-012, NFR-002. `charter context` answers from the provider or "no provider established"; sentinel fixture, base-revision control. A contract double that answers, refuses, hangs until released, and counts calls; the 3 s bound measured through the CLI so production code enforces the timeout; at most one consultation per operation.

### Subtask T043 – One step-scoped consultation, before the advance

Purpose: governed work never silently proceeds as ungoverned (input from SG-3 via the dispatcher, 2026-12-18). Today `next` asks a project-level question before advancing and the prompt builder asks the step's question after the run has advanced. A refusal or failure at the second question only reaches the prompt: it is not announced to the operator and not refused under `on_unavailable: refuse`. `implement`/`review` ask twice.

Steps:
- Resolve the step first.
- Ask the provider once, for that step, before the run advances.
- Apply refusal or unavailability (T032) to that one answer.
- Then advance and render the same answer into the prompt.

No second consultation (NFR-002: at most one per operation).

Tests:
- With a double that answers the project question but refuses the step question, `next` refuses before advancing, and the run state is unchanged.
- `implement` and `review` consult once (the counting double).

### Subtask T045 – `agent profile show` through the provider (FR-020)

Add `spec-kitty agent profile show <id>` (human and `--json`). Governed: read the profile in force in the pointer's activation through the provider seam (Charter `GET /api/v1/activations/{activation}/artifacts/agent_profile/{id}`); add that one read to `core/governance_provider.py` beside `consult`, keeping existing public functions stable (C-002). No provider: "no provider established" with the stable code `CHARTER_PROVIDER_NOT_ESTABLISHED`, which `charter context` (FR-012) also uses, added to the provider states family (NFR-003), non-zero exit. Unavailable: the `CHARTER_*` code, refuse (on_unavailable ruling). No local store, list or browse. Append both `agent profile` (group) and `agent profile show` to `tests/architectural/data/added_commands.json` (WP06 creates it and runs before WP08 in lane order; if it is absent, create it; WP05's rule is `tree == base − removed + added`, and `removed_commands.json` holds both). Tests with the contract double: answers, absent, unavailable; an ungoverned fixture with a stale local profile and a sentinel never shows the sentinel.

### Subtask T046 – `analyze` without a provider; Charter launch residue

- Core delivers `analyze` the governance it consults through T043's consultation (one complementary route among direct Charter consultation and native guidance; Operator qualification 2026-12-19). When no provider is established, **only the analyze step** (step id `analyze` in the recorded definition) renders the line "No provider established: no governance alignment checked." (Operator ruling, round 6: analyze only; other ungoverned steps stay silent, `render(NotEstablished)` keeps returning None). This is a step-specific rule in Core keyed on the step id, chosen by the Operator knowing it is not a declared capability (FR-014 tension recorded in spec Decisions). Test: ungoverned `next` at the analyze step shows the line; another ungoverned step does not; governed shows the provider's answer instead. Core holds no alignment or severity rule.
- `analysis_report.py` keys report staleness on `charter.yaml`/`charter.md` (incumbent paths no longer consumed). Drop them as staleness inputs: governed staleness follows the provider's answer, not local files.
- Remove the never-enabled `CHARTER_SERVICE` launch policy and `_charter_service_args` from `src/specify_cli/services/policies.py`, and any test pinning it; write and read service policies unchanged.

## Implementation Guidance

Keep `governance_provider.py`'s public functions stable for #8334 (C-002).

## Pre-implement squad remediations (2026-12-18)

Sources: `analysis-report.md`, `research/post-spec-squad.md` §6–§7. These bind.

- **Base revision for retained evidence checks:** the WP05-approved tip of `feat/core-consumes-only` (the qualified tree), recorded by SHA in the WP history.
- **FR-017 / T043 evidence (retained under the ATDD waiver):** show the "step refusal leaves run state unchanged" test failing on that base for the behavioural reason (the run advances, then asks), not by import error or missing code; record the run.
- **T032 evidence:** the unavailable double with `on_unavailable` absent refuses exactly as with `refuse`; a control shows `status` and `doctor` run on the same fixture.
- **NFR-002:** the 3 s bound is enforced in `src/`, measured through the CLI with a hanging double.
- **Ownership:** `prompt_builder.py` and the advance path (`runtime_bridge.py`, `runtime_bridge_engine.py`) are this WP's; `runtime_bridge_cores.py` and `runtime_bridge_composition.py` are WP07's (out-of-map edit with rationale if needed).
- **Tests to run:** `tests/core/test_governance_provider.py`, `tests/integration/test_governed_seam.py`, `tests/next/`, `tests/runtime/`, and the test files of every module touched.

- **Charter launch residue (Operator ruling 2026-12-18: Charter retires native-image and ships a JVM jar; Charter's own installer provisions it).** Remove the `CHARTER_SERVICE` launch policy recorded "for shape only" (`launchable=False`) in `src/specify_cli/services/policies.py`, with its `_charter_service_args` and any test that pins it. This Mission adds no Core-managed start and no Charter pin or provisioning; Charter is reached through the pointer. A Core- or aggregator-managed start stays a permitted future arrangement (Wayfinder strategic direction, 12 December), deferred, not foreclosed (Operator, 2026-12-19). Keep the write and read service policies unchanged.

- **`analyze` and governance (Operator ruling 2026-12-18, round 5).** Core delivers `analyze` the governance it consults through this WP's one step-scoped consultation (T043), like any other step (not the only route: Operator qualification 2026-12-19). Ungoverned: its report says plainly "no provider established: no governance alignment checked". Core keeps no charter-alignment or severity rule of its own; a rule such as "governance conflicts are CRITICAL" lives in the governance material the provider returns.
- **Thin profile read (Operator ruling 2026-12-18, round 5).** Add `spec-kitty agent profile show <id>`: governed, it asks the provider for that profile and prints it (human and `--json`); with no provider it says "no provider established" and exits non-zero with `CHARTER_PROVIDER_NOT_ESTABLISHED`; an unavailable provider follows the `on_unavailable` ruling (refuse). No local profile store, no list or browse. Append both `agent profile` (group) and `agent profile show` to `tests/architectural/data/added_commands.json` (see T045). Test with the contract double: provider answers, provider absent, provider unavailable.

- **Complementary routes (Operator qualification, 2026-12-19).** T043 is how Core delivers the governance it consults for a step; it is not the exclusive route. Rendered guidance must not tell the agent that Core's rendering is the only governance it may use, nor discourage consulting Charter directly or using native guidance. The analyze no-provider line states only that *Core* checked no alignment; it does not claim no governance exists elsewhere. Severity and alignment semantics stay in governance material.

### Subtask T047 – `dispatch --dry-run` and `--brief` through the provider (Operator ruling, round 8)

Restore both options on the record-only `dispatch`: governed, one provider consultation (the same seam as T043; NFR-002 one per operation) supplies the routing preview (`--dry-run`, which records nothing) or the short brief (`--brief`); ungoverned, each says "no provider established" with `CHARTER_PROVIDER_NOT_ESTABLISHED`; unavailable, the `CHARTER_*` code (refuse, on_unavailable ruling). Core holds no routing or briefing logic. Append both options to `added_commands.json` (`{path, option, wp}`; out-of-map edit of WP06's file, rationale: the tree rule needs the added options). Tests go in `tests/invocation/test_dispatch_provider_options.py`. Tests with the contract double: answers, absent, unavailable; `--dry-run` writes no Op record.

- **Claim-binding profile (WP03 review):** a supplied `--profile` on a work-package claim is marked unverified on the Op record the claim links (`--invocation-id`, which already carries `profile_verified: false` per FR-015). Do not add a field to `ResolvedBinding`: it is folded by `spec_kitty_events.diary`, which drops unknown keys, and extending it needs an events release. Test: a claim with an unverified profile shows `profile_verified: false` on its Op record; a claim with no profile records none.

- **Clock:** `kernel.clock.now_epoch` is retired on main (#8365); use `now_utc().timestamp()` in new code.

## Planning refresh (2026-12-19, handover)

- **Ruling (a), 20 December 2026:** T045 and T047 are retained within G as adaptations of existing capabilities. Charter supplies profiles and guidance; Core keeps operational dispatch and its presentation. Do not reintroduce local governance resolution, override tiers, an independent profile-selection algorithm or a parallel dispatch implementation. Two explicit checks: (1) ungoverned, `agent profile show` and `dispatch --dry-run`/`--brief` say no provider is established (`CHARTER_PROVIDER_NOT_ESTABLISHED`), with no local fallback (test it); (2) if either needs a contract field Charter does not serve today, or a provider capability the contract double lacks, stop and report the specifics to the coordinator before building it.
- **Claim binding:** a supplied `--profile` on a claim is recorded unverified: mark `profile_verified: false` on the Op record it links (`--invocation-id`), as dispatch does (FR-015, R-7). The events-owned `ResolvedBinding` is not extended.
- **Pointer wording:** Core reaches Charter through the First Contact pointer (which names the activation) plus `SPEC_KITTY_CHARTER_URL` / `SPEC_KITTY_CHARTER_TOKEN_FILE` and the `charter` extra (#8334's journey). Never write "the endpoint the pointer names".
- **A2:** the contract-double seam is this Mission's acceptance; the release gate is governed execution against an actual released Charter (#8334). Add no Charter installation, launch or lifecycle work.

- **Operator answer (20 December 2026, given directly in the coordinating session): `dispatch --dry-run` and `--brief`, "Retire both".** This reverses ruling (a) for these two options only (`agent profile show` stays retained). Remove both options and record them in `removed_commands_post_t001.json` (`removed_behaviours`) under FR-015 and FR-001; retire their tests with `removed_tests.json` records; regenerate the completion manifest and CLI reference. Free-text routing is a later request to Charter (its contract selects profiles only by role or by Mission Type and step). T047 is done when the two options are gone and recorded.
- **Coordinator decisions (20 December 2026):** governed analysis staleness does not record a provider fingerprint (no new consultation or machinery, G); the charter-service pin and vendor support stay as they are (outside this Mission).

- **Operator ruling (20 December 2026, relayed by the dispatcher): "Align with #8334 now."** Do not ship refuse-when-unavailable on every step. Reconcile WP08's provider behaviour with #8334 as it is on Core main: step-scoped consultation, its qualified strict/permissive behaviour, and the governance context resolved before the consequence of a refusal is decided ("no universal refusal policy contrary to the established distinction between operations requiring provider input and those that do not", 20 Dec §1). Keep main's tested behaviour and its #8334 tests rather than the lane's parallel version, and bring the lane to the `openkitty-charter-client` rc6 that main pins. Done within WP08 (port with `git cherry-pick -x` of #8334's commits, not a rebase onto main), before WP08 is approved.

- **Operator answers (20 December 2026, given directly in the coordinating session) on the #8334 alignment:** (1) the `charter` extra and the `openkitty-charter-client` 0.2.0rc6 pin come in at the closeout rebase, together with main's spec-kitty-events 12 bump ("At closeout rebase"); WP08 is approved on its behaviour, and the one mypy `import-not-found` for `openkitty_charter_client` in `charter_provider.py` is an owned, recorded red that the closeout rebase must clear. (2) "Main's timeouts, relax NFR-002": drop the lane's 2.5 s wall-clock deadline and use main's client timeouts (3.05 s connect, 30 s read); NFR-002 is amended so the 3 s bound covers an unreachable provider only.

## Definition of Done

- [ ] T047: `dispatch --dry-run`/`--brief` tests pass with the double; options in `added_commands.json`.
- [ ] FR-012, FR-017, NFR-002 tests pass with controls, through the CLI.
- [ ] No incumbent-governance detection, seeds or refusal code exist in Core.
- [ ] T043's base-revision run is recorded with the behavioural failure reason.
- [ ] Ruling (a) checks: ungoverned behaviour tested for T045/T047; no new provider contract field or double capability introduced (or escalated first).
- [ ] T045: `agent profile show` tests pass with the double (answers, absent, unavailable, sentinel control); both paths in `added_commands.json`.
- [ ] T046: ungoverned analyze guidance carries the no-alignment line (test); `CHARTER_SERVICE` gone.

## Risks

- Merge conflict with #8334: whichever lands second rebases.

## Reviewer Guidance

Check absent and explicit `refuse` behave the same; check the timeout is enforced in production code; check no `report` mode or incumbent detection was added.

## Activity Log

- 2026-12-18T05:46:43Z – system – Prompt created.
- 2026-12-21T03:00:00Z – claude::python-pedro – T032/T033/T043/T045/T046 implemented on lane-a (422d8c3937, 983e4d3ac4, 4225cede22, d54ee3beed, 40dbb38d21; pushed). T046: incumbent charter files no longer key analysis-report currency (input, owned charter root and the recorder's charter-dirt gate removed; a saved `charter` input is ignored) -> test_incumbent_governance_material_changes_nothing_an_agent_sees green; the never-enabled CHARTER_SERVICE launch policy is gone (a known service with no policy is not launchable; charter-service pin/vendor support left in place); ungoverned, only the analyze prompt carries "No provider established: no governance alignment checked." T032/T033: every provider read is bounded at 2.5 s in governance_provider (CHARTER_NO_ANSWER), measured through the CLI with a hanging double (< 3 s); absent on_unavailable refuses exactly as `refuse` for next/implement/review; status and doctor run on the same fixture. T043: next asks the step-scoped question (mission type + action) before the advance (runtime_bridge._dn_governance_gate, shaped like main's #8334 gate); one_consultation_per_operation makes next/implement/review ask once and render that answer. Base evidence at WP08 start 7606416a9e: the step-refusal test fails with `('plan', 'step') != ('specify', 'blocked')` (the run advanced, then asked); implement asked twice. T045: `agent profile show <id> [--json]` through governance_provider.read_profile (contract: get_effective_agent_profile); added_commands.json, completion manifest and CLI reference updated. T047 NOT built: stopped for the coordinator (dispatch --dry-run's routing preview needs a free-text routing read Charter does not serve; see report). Tests: seam 14 passed; tests/core tests/next tests/runtime tests/agent tests/invocation + journey 4228 passed; agent CLI/services/analysis blast radius 3744 passed; named gates 279 passed; tests/acceptance 126 passed; make test-fast 3053 passed, 2 failed (test_startup_no_silent_agent_install x2, WP09); ruff check/format . clean; mypy clean. Not moved to for_review.
- 2026-12-21T06:00:00Z – claude::python-pedro – T047 (768dc0c3c7): dispatch --dry-run/--brief recorded as retired in removed_commands_post_t001.json removed_behaviours (Operator, "Retire both"); the options and their tests were already gone since WP03 (its removed_tests.json records cover them); nothing in src, skills or orchestrator-api names them; no CHARTER_PROVIDER_NOT_ESTABLISHED path existed for them. Claim-binding tests added (a claim linking an Op keeps its stated profile profile_verified: false; control: no profile, no Op). Note: no product path writes a claim-correlatable Op today (dispatch records action "dispatch" with no mission_id/wp_id), so the linked case is reached only with an Op record written for the claim. Residual checked: when the engine previews no advance (the first `next` on a finalized board), the gate does not run; the prompt's consultation refuses with the provider's code; the run is started (state.json, one MissionRunStarted event, issued_step_id None, nothing completed) and not advanced; the query state is unchanged.
- 2026-12-21T07:30:00Z – claude::python-pedro – Aligned with #8334 (Operator, "Align with #8334 now"): cherry-picked -x 5b9a99c383, 846532c4b3, 1b283a0e22, 21c729b672, 9b421e7c39, a4d78fc1e2, bd5203d94b, 7f000c1ce9, f5ab197d4c, e8389ff1e1, 7a3b906f58, dd36ad14ff, f82b614b2c, 72de66dfab, c7d98088c2 and 754771487d (lane b79b5879a4..49c17b42b9), then reconciled (b1d9449b55): main's gate, report/gap notice, provided_definition, charter_provider; this Mission's removals kept (composition path, charter fallback, decision input); kept on top: 2.5 s read deadline, one consultation per operation, analyze no-provider line, read_profile (now through charter_provider.getEffectiveAgentProfile). Two lane tests retired for main's (removed_tests.json). NOT ported, stopped for the coordinator: 58b7427381 and 0e750a8ca7 (charter extra, rc6 pin): main's release index before PyPI shadows this lane's spec-kitty-events <12; an explicit index needs a [tool.uv.sources] entry test_pyproject_shape forbids; consequence: mypy reports openkitty_charter_client import-not-found in charter_provider.py. Also open: the 2.5 s wall-clock deadline vs main's (3.05, 30) s request timeout. Tests: owning dirs 4282 passed; blast radius 4267 passed; gates 293 passed; acceptance 126 passed; make test-fast 3053 passed, 2 failed (WP09 startup); ruff check/format clean. Not moved to for_review.
- 2026-12-21T09:00:00Z – claude::python-pedro – Operator answers applied (lane 48200b00a3, pushed). (1) Main's timeouts: the 2.5 s wall-clock deadline is removed; provider reads are bounded by charter_provider.REQUEST_TIMEOUT (3.05 s connect, 30 s read, retries off), covered by main's test_charter_provider.py (every request carries REQUEST_TIMEOUT; a transport failure is CHARTER_NO_ANSWER), so no new test; 4 deadline tests retired (removed_tests.json); one consultation per operation kept. (2) Pin at closeout rebase: 58b7427381/0e750a8ca7 not ported. OWNED RED until the closeout rebase (with main's spec-kitty-events 12 bump): mypy `import-not-found` for openkitty_charter_client at src/specify_cli/core/charter_provider.py:176. The Charter how-to now installs openkitty-charter-client 0.2.0rc6 beside spec-kitty-cli instead of promising the `charter` extra; the changelog fragment names the client, not the extra (the pre-existing release-index-charter-client.internal.md fragment, from base 53553740fa, still mentions the extra; left for the closeout). Also fixed a red of 422d8c3937: the archived agent-memory manifest named the retired charter.yaml staleness test. Tests: owning dirs 4278 passed; gates 290 passed; tests/acceptance + tests/docs: 1 of my reds fixed, 6 docs reds also red at 7606416a9e (dead links, workflow manifest, charter selection keys, clean-wheel asset resolution); make test-fast 3053 passed, 2 failed (WP09); ruff clean; mypy 1 error (above).
- For WP11: docs/api/profile-invocation.md:82, docs/architecture/governed-profile-invocation.md and docs/guides/how-to/governance/troubleshoot-charter.md still describe the retired `dispatch --dry-run`/`--brief`. Claim-binding finding: no product path writes an Op a claim can correlate with (dispatch records action "dispatch" with no mission_id/wp_id, while the claim requires the claim's action, Mission and WP), so `--invocation-id` on a claim can only link an Op written for it elsewhere.
- 2026-12-21T12:00:00Z – claude::python-pedro – Review cycle 1 fixes on lane-a (6999bd2e18, b040a6c0b3; pushed). Reclaim `agent action implement WP08` was REFUSED (analysis_report_required: stale_analysis_report, stale input spec.md after the coordinator's FR-017 amendment); work done on the existing lane, WP08 left in planned. B1: the profile-read, `agent profile show` and `charter context` client-missing tests force `sys.modules["openkitty_charter_client"] = None` (main's pattern); the governance set passes with and without an importable stub client (92 passed each). N2: the vacuous claim test is replaced (claim records the linked Op's profile and leaves the Op record byte-identical; a mismatched --profile refuses with nothing recorded); retired test recorded. N3: `# fmt: skip` removed. Item 4, the six tests/docs reds, attributed to WP01/WP03 (green at 09c76ee62f): relative-link gate x2 = obsolete links (20 links in 7 docs to deleted packs/built-in, src/charter, tests/charter, commands/charter/_widen.py turned into code spans; the full docs pass stays WP11's); workflow manifest on-disk check = obsolete assumption (retired, recorded); charter selection-key teaching = obsolete assumption (deleted skill dropped from its surfaces, three docs still checked); asset resolution wheel x2 = retired functionality (`charter pack asset path`, recorded). Owned red until the closeout rebase: mypy import-not-found at src/specify_cli/core/charter_provider.py:176. Tests: owning dirs + tests/docs + tests/acceptance + services/analysis 6981 passed; gates 290 passed; make test-fast 3053 passed, 2 failed (WP09); ruff check/format clean; mypy 1 recorded error.
