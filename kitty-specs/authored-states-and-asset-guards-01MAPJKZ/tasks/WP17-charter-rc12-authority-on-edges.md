---
work_package_id: WP17
title: 'Charter rc.12: authority on edges and steps'
dependencies:
- WP16
requirement_refs:
- FR-017
- FR-018
- C-003
- NFR-001
- SC-006
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-authored-states-and-asset-guards-01MAPJKZ
base_commit: d2588a88180e34353b2e80b6e13d45ea48a890fb
created_at: '2026-12-26T08:48:09.021565+00:00'
subtasks:
- T078
- T015
- T079
- T080
- T081
- T082
- T083
- T084
phase: Phase 1 - Authority
history:
- at: '2026-12-26T09:00:00Z'
  actor: claude
  action: Prompt generated for the 26 Dec planning amendment (Decision Moments 01MARNKS01TWY42JTRY1GEGD1V, 01MARNKWJJGMX9DCW8A5HH0S5V)
agent_profile: python-pedro
authoritative_surface: src/specify_cli/core/authority.py
create_intent:
- src/specify_cli/core/authority.py
- tests/status/test_authority_on_edges.py
- tests/next/test_step_role_authority.py
execution_mode: code_change
model: ''
owned_files:
- src/specify_cli/core/authority.py
- pins/charter-service.source.yaml
- tests/status/test_authority_on_edges.py
- tests/next/test_step_role_authority.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP17 – Charter rc.12: authority on edges and steps

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP17 --note "..."`.

---

> **No external gate beyond the Charter releases, which are out** (26 Dec 2026, all at 96419b4): `contract-charter-v0.2.0-rc.12`, `contract-packs-v0.1.0-rc.7`, `service-v0.1.0-rc.12`; `openkitty-charter-client==0.2.0rc12` is on core's release index. The row record (FR-019) is not here: WP05 writes it when it adopts Events 13.0.0, which carries spec-kitty-events #429.

## Objectives & Success Criteria

- Core consumes Charter rc.12 (spec C-003; Decision Moment 01MARNKS01TWY42JTRY1GEGD1V): the client is `openkitty-charter-client==0.2.0rc12`, the service pin is `service-v0.1.0-rc.12`, and the vendored packs fixtures are `contract-packs-v0.1.0-rc.7`.
- A lifecycle edge's `authority` and a step's `role` are applied as ADR-0097 decision 5 and Keystone D7 say (FR-017):
  - no authority source named: the move is taken, asserted by the actor;
  - source named and answering: an actor that does not hold the kind is refused `AUTHORITY_NOT_HELD`; one that holds it is admitted, verified;
  - source named and unavailable (no resolver, or no answer): the move goes through as asserted, with the reported notice `AUTHORITY_SOURCE_UNAVAILABLE` (not a refusal); a provider that is down keeps the seam's `on_unavailable` handling and the move goes through as asserted with the gap stated, with no new refusal. Transitional departure from ADR-0097 d5 / Keystone D7, retired with the first real resolver (Operator ruling 26 Dec 2026, "Never block for now"; Decision Moment 01MARP9T6N420K2ANDKEMJ41ED);
  - `AUTHORITY_NOT_HELD` is exercised only through a test-registered resolver; it becomes live with the first real resolver, future work outside S1b-α;
  - never inferred from a step name, a state, a passed guard, a capability, a profile or a role pin.
- The source is read from the activation through the provider seam and resolved only through a resolver port keyed by URI scheme. Core ships no resolver, so any named source is unavailable today, reported and not blocking (FR-018; Decision Moment 01MARNKWJJGMX9DCW8A5HH0S5V).
- An admitted move that required an authority reports `authority: {kind, basis, source?}` in its output (human and `--json`). Until Events 13.0.0 is adopted (WP05), the row does not carry it.
- Refusals write nothing.

## Context & Constraints

Read the Mission's `spec.md` (US5, FR-017 to FR-019, C-003, C-009), `plan.md` (IC-11), `research.md` (R-10, D-9 to D-11), `data-model.md` ("Lifecycle transition", "Authority source") and `contracts/cli.md` before you start. Read Charter ADR-0097 and the two contract changelogs (`contracts/charter/CHANGELOG.md` 0.2.0-rc.12, `contracts/packs/CHANGELOG.md` 0.1.0-rc.7) in open-kitty/spec-kitty-charter at 96419b4.

- **The doors.** WP04 decides asset guards in four status doors, before any lock: flat single (`status/emit.py`, about `:1130`), flat batch (`emit.py`, about `:1314`), transactional single (`coordination/status_transition.py`, about `:1711`) and transactional batch (about `:2010`), all through `emit._asset_guard_verdicts`. `move-task`, `agent status emit` and the `agent action implement/review` moves reach them. Decide authority in the same place, before any lock.
- **Steps.** Step transitions go through `runtime_bridge_engine.py` (WP04's step-guard path). The moves a step declares in `work_package_moves` are made by `agent action implement/review` in α. Those are the two places Core performs a step, so a step's `role` applies there, together with the edge's authority for a move (ADR-0097 decision 2). `move-task` and `agent status emit` are not step acts: only the edge's authority applies. S1b-β's generic step execution inherits this.
- **The source.** `ActivationConfig.authoritySource {uri}` is served by `getActivation` only (not `listActivations`), and is covered by the activation's revision, which the project's pointer pins. Read it inside the operation's one consultation (CLAUDE.md, "Governance Provider"). No pointer: no source. A provider that is unavailable is a different case from a named source that is unavailable: it keeps the seam's existing `on_unavailable` handling, an authority move goes through as asserted with the gap stated, and the notice says which case applies. Core adds no new refusal for it, though D7 would refuse: the Operator ruled "Never block for now" (26 Dec 2026, Decision Moment 01MARP9T6N420K2ANDKEMJ41ED), a transitional departure retired with the first real resolver.
- **The actor.** Pass the move's actor as stated to the resolver. Core never treats the label as authority.
- **Layers.** The decision lives in `specify_cli.core.authority`. `runtime` may reach it only within the `runtime` allowlist in `tests/architectural/test_layer_rules.py`; if the step path needs a new edge, inject the check instead of widening the allowlist.
- **Out of scope:** cancelling the undertaking always requires `operator` (ADR-0097, open question 1); undertaking cancellation is S4's (spec C-009). Do not build it. Work Package cancellation by an authorised operator is S1b-β's. The row record is WP05's.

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
- `pyproject.toml`, `uv.lock`, `.kittify/release/shared-package-compatibility.json`: the Charter client to 0.2.0rc12 (T078); WP05 owns them and depends on this WP
- `pins/README.md`, `docs/development/how-to/service-pins.md`: service-pin wording (T015)
- `tests/_support/fixtures/charter_contract_packs/**`: rc.7 and `lifecycle.schema.json` (T079); WP02 owns them
- `src/runtime/next/lifecycle_definition.py`: `authority` on a transition (T080); WP09 owns it
- `src/specify_cli/core/charter_provider.py`, `src/specify_cli/core/governance_provider.py`: served `authority`, and `authoritySource` from the activation (T080, T081)
- `src/specify_cli/status/emit.py`, `src/specify_cli/coordination/status_transition.py`, `src/specify_cli/cli/commands/agent/tasks_move_task.py`: the decision at the four doors, and its rendering (T082)
- `src/runtime/next/runtime_bridge_engine.py` and the `agent action` move path: step `role` (T083)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP17 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T078 – The Charter client to 0.2.0rc12

- **Steps**:
  1. Set the `charter` extra to `openkitty-charter-client==0.2.0rc12` and run `uv lock` against core's release index. Record the hash in `.kittify/release/shared-package-compatibility.json`.
  2. Check that the locked hash equals the wheel's published sha256 on the `contract-charter-v0.2.0-rc.12` release.
  3. The client regenerates two closed schemas (`MissionLifecycleTransition.authority`, `ActivationConfig.authoritySource`). Fix every Core reader the regenerate breaks; the served-path tests (`tests/core/test_charter_provider.py`) show where.
  4. Run `scripts/release/check_shared_package_drift.py` and `pytest tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py`.
- **Notes**: no direct reference, no `[tool.uv.sources]`.

### Subtask T015 – Charter service pin to `service-v0.1.0-rc.12` (moved from WP05)

- **Steps**:
  1. Run `spec-kitty service vendor --service charter-service --tag service-v0.1.0-rc.12`. The attestation check needs GitHub API access to open-kitty/spec-kitty-charter; the planning session has it (26 Dec 2026), so an implementer session attached the same way can run it.
  2. Confirm the jar sha256 against the release's `SHA256SUMS`: `55365a5570d5d6c989ffc358409a501e88aefda96205ee01333cc6b18c8844d9  spec-kitty-charter-service-0.1.0-rc.12.jar`.
  3. Never hand-edit the pin.
  4. Update `pins/README.md` and `docs/development/how-to/service-pins.md`, which still say the read service is CI-only (review finding on WP14). The CLAUDE.md pin sentence is WP12's.
- **Why here**: the pin needs no Events 13, and this WP already edits the Charter client pin in the same files. WP05 depends on this WP, so the edits to `pyproject.toml` and `uv.lock` are sequential.

### Subtask T079 – The vendored packs fixtures to rc.7

- **Steps**: copy, unchanged, from `contract-packs-v0.1.0-rc.7` (96419b4) into `tests/_support/fixtures/charter_contract_packs/`: the four files WP02 vendored (byte-identical to rc.6; confirm the sha256) and `contracts/packs/schemas/lifecycle.schema.json`. Update `SOURCE.md` (tag, commit, the sha256 table).

### Subtask T080 – Read `authority` on a transition

- **Steps**:
  1. Accept `authority` in `LIFECYCLE_TRANSITION_FIELDS` (WP16 added `on_transition` there). Validate it as the `RoleToken` of rc.7's `lifecycle.schema.json`, the same pattern as a step's `role`: `generic` and `Operator` are refused by name.
  2. Carry it onto every edge a `"*"` or list `from` expands to, and keep it on the edge model.
  3. On the served path, write `MissionLifecycleTransition.authority` into the lifecycle document (`charter_provider._lifecycle`).
  4. A step's `role` is already read (`mission_definition.py`); it gains no new shape.

### Subtask T081 – The source and the resolver port

- **Steps**:
  1. In `core/authority.py`:
     - `AuthorityRequirement` (kind, and whether it comes from an edge or a step);
     - `AuthoritySource` (`uri`) and the `AuthorityResolver` protocol: given the kind, the actor and the source, answer holds, does not hold, or no answer;
     - a registry keyed by URI scheme, empty in Core; tests register a fake;
     - one decision function returning `asserted` (with the notice `AUTHORITY_SOURCE_UNAVAILABLE` when a named source cannot be queried), `verified`, or a refusal with code `AUTHORITY_NOT_HELD`, naming the kind, the edge or step, the actor and the source. The basis stays `asserted` / `verified`; the notice is not a row field.
  2. Read `authoritySource` from the activation the pointer names, through `governance_provider` / `charter_provider`, within the operation's one consultation. No pointer: no source. Provider unavailable: the seam's existing handling, named as that case; an authority move is then asserted with the gap stated, no new refusal.
  3. A requirement with no source is `asserted`. A named source whose scheme has no resolver, or whose resolver does not answer, is `asserted` with the reported notice `AUTHORITY_SOURCE_UNAVAILABLE`, whose message says the source is named but could not be queried (Core ships no resolver for that scheme). It never refuses (Decision Moment 01MARP9T6N420K2ANDKEMJ41ED).
  4. Return the decision as a value WP05 can put on the row (`kind`, `basis`, `source`), so the record needs no second decision.

### Subtask T082 – Enforce at the four status doors

- **Steps**:
  1. Next to `_asset_guard_verdicts`, before any lock, decide authority for each requested edge that declares one. Edges without `authority` are untouched, whatever the source's state.
  2. A refusal is a `TransitionError` with the named code, rendered like the guard refusals in `move-task` (human and `--json`), keeping `code: invalid_transition` and exposing the named code the way WP04's rework did (WP04 review cycle 1, issue 2). Nothing is written.
  3. An admitted move that required an authority reports `authority: {kind, basis, source?}` in its output.
  4. A forced move does not bypass authority: `force` bridges guards, not the decision's authority (ADR-0097 decision 5). Confirmed by Operator ruling, 26 Dec 2026, "Force doesn't bypass (Recommended)" (Decision Moment 01MARP9XKE14B02Z3YSTZFY29G); today it bites only under a test-registered resolver. If an existing forced path cannot carry an actor to check, stop and ask.

### Subtask T083 – Step `role` where Core performs a step

- **Steps**:
  1. At `next`'s step transitions (`runtime_bridge_engine.py`), a step with a `role` requires that kind, decided by the same function.
  2. At the moves `agent action implement/review` make for a step's `work_package_moves`, both the step's `role` and the edge's `authority` apply; refuse on the first that fails, naming which.
  3. Never select or check authority through profile selection, role pins or a profile's `performer` (ADR-0097 decision 1).

### Subtask T084 – Tests

- **Steps**:
  - `tests/status/test_authority_on_edges.py`, through `move-task` and `agent status emit` on a `tmp_path` pack whose edge declares `authority: operator`:
    - no pointer: admitted, output says asserted;
    - a source with a test resolver that answers holds / does not hold: admitted verified / `AUTHORITY_NOT_HELD`, nothing written;
    - a source whose scheme has no resolver, and a test resolver that does not answer: admitted as asserted, written, output carries the notice `AUTHORITY_SOURCE_UNAVAILABLE`; a move across an edge with no `authority` in the same Mission is admitted with no notice;
    - a forced move under a test resolver that answers "does not hold": refused `AUTHORITY_NOT_HELD`;
    - `authority: generic` refused at supply;
    - a batch where one edge is refused writes nothing.
  - `tests/next/test_step_role_authority.py`: a step with a `role` under a test resolver that answers "does not hold" is refused at `next`; under an unavailable source it proceeds as asserted with the notice; a step without one proceeds.
  - The served path: a served transition's `authority` is recorded; a served activation's `authoritySource` is read (follow the existing served-path helpers).

## Test Strategy

- `python -m pytest tests/status/test_authority_on_edges.py tests/next/test_step_role_authority.py tests/status/guards tests/core/test_charter_provider.py tests/next/test_lifecycle_definition.py tests/architectural/test_pyproject_shape.py tests/architectural/test_shared_package_boundary.py tests/architectural/test_layer_rules.py -q`, plus `make test-fast`.

## Risks & Mitigations

- **A named source cannot be queried.** Core ships no resolver, so every named source is unavailable; under the "Never block for now" ruling the move is asserted and the notice names the scheme. Authority enforcement is therefore inert outside tests until the first real resolver.
- **Two "unavailable" cases.** A provider that is down and a named source that has no resolver are reported differently.
- **No row record yet.** Until 13.0.0 is adopted (WP05), only the output carries the authority; say so in the history.

## Review Guidance

- No authority is inferred from a step, state, guard, capability or profile.
- Edges without `authority` behave exactly as before, whatever the source.
- The pins are from the release index and the release's `SHA256SUMS`.
- Undertaking cancellation is not built here.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP17 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
