---
work_package_id: WP13
title: Research-inquiry journey and specimen matrix
dependencies:
- WP04
- WP07
- WP10
- WP11
- WP15
requirement_refs:
- C-001
- FR-009
- FR-010
- FR-011
- FR-024
- FR-025
- NFR-001
- NFR-003
- SC-001
planning_base_branch: feat/authored-states-and-asset-guards
merge_target_branch: feat/authored-states-and-asset-guards
branch_strategy: Planning artifacts for this mission were generated on feat/authored-states-and-asset-guards. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/authored-states-and-asset-guards unless the human explicitly redirects the landing branch.
subtasks:
- T062
- T063
- T064
- T065
- T103
phase: Phase 5 - Release
history:
- at: '2026-12-25T19:40:00Z'
  actor: claude
  action: Prompt generated via /spec-kitty.tasks
- at: '2026-12-26T16:00:00Z'
  actor: claude
  action: 'Events 13 readiness amendment: closed-Mission journey keyed on the meta.json marker (DM 01MASGBXV8RNGBYRT2MYCZR486); "nothing written" read from WorkPackageHistory.records or transitionCount'
- at: '2026-12-26T16:30:00Z'
  actor: claude
  action: 'One-code amendment (DM 01MASHVV1J2M2XNFXT3SX6YT70): marker-keyed branch removed; one negative journey, a Mission the service holds no ledger for, refused MISSION_LEDGER_NOT_FOUND with nothing written'
- at: '2026-12-26T18:30:00Z'
  actor: claude
  action: 'Events 13 full cut (Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1): T103 added, the final v13.0.0 pins and a re-run of the journeys on them (gate: the v13.0.0 tag); ''nothing written'' read from the served history or transitionCount; journeys run against the real pinned services'
- at: '2026-12-26T19:30:00Z'
  actor: claude
  action: 'Guarantee review applied (DMs 01MASSAXYSRYH01CRHPMT1Q9T5, 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1, 01MASSD87T65KYFAC7CHP35E02, 01MASSDEFA844XX33R5JWQA7AR, 01MASSDN0Q7VZ1BD3S90NTC0B6): negative journeys add a forced move across an undeclared edge (FR-009); the software-dev control asserts the acceptance-coverage invariant and the interim checks (hand-off refused) instead of the retired heuristics'
- at: '2026-12-26T21:00:00Z'
  actor: claude
  action: 'Operator rulings applied (26 Dec 2026): S1 escape-route journeys refused until Open Packs authors the edges within #531, then taken along the authored edge (DM 01MASTTMMYDYFRQFSMWGHN0QE3); the kept CANCELED_REACHABLE_VIA_DEPENDENCY in the software-dev journey (DM 01MASTTDMKW2N6WMJKJYDT6YP7); clients and services pinned at the same 13.x version (T103)'
- at: '2026-12-26T22:30:00Z'
  actor: claude
  action: 'Operator rulings applied (26 Dec 2026): Both, keep attribution (DM 01MASV9YAKVJ52D6WBXNSCMFQV): a shared-lane journey added to the software-dev control journey, asserting the canceled Work Package''s content is refused even inside the accepted tip. Terminal means terminal (DM 01MASVE6ABTG14NRCDNFDK1V94, narrowing DM 01MASTTMMYDYFRQFSMWGHN0QE3): leaving done or canceled is always refused, authored edge or not; the escape-route journeys are the withdrawal and the reopen approved -> planned on operator authority.'
agent_profile: python-pedro
authoritative_surface: tests/integration/
create_intent:
- tests/integration/test_research_inquiry_journey.py
- tests/integration/test_software_dev_control_journey.py
execution_mode: code_change
model: ''
owned_files:
- tests/integration/test_research_inquiry_journey.py
- tests/integration/test_software_dev_control_journey.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP13 – Research-inquiry journey and specimen matrix

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile in the frontmatter (or a user-defined profile), and follow its guidance before reading the rest of this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: assigned at claim time

If no profile is specified, run `spec-kitty agent profile list` and choose the best match for this WP's `task_type` and `authoritative_surface`.

---

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the feedback reference is in the status event log (`spec-kitty agent tasks status`). Address every item, and record what you changed with `spec-kitty agent tasks add-history WP13 --note "..."`.

---

> **External gate.** The joint Events 13.0.0 release (spec C-001), inherited through this WP's dependencies. Do not claim this WP until it holds; if it does not, stop and report.

## Objectives & Success Criteria

- On the released Open Packs 0.5.0 specimen (pinned by WP01), research-inquiry runs through Core's public CLI, as `quickstart.md` describes:
  - supply with `--trust-assets`;
  - create;
  - `finalize-tasks` opens lines of inquiry in `proposed`;
  - `proposed -> investigating`;
  - `evidence-cited` admits `investigating -> challenged`;
  - `opposed-review-recorded` (`more-evidence`) admits the back-edge to `investigating`;
  - lines end `accepted` and `rejected`;
  - step transitions reach `end`.
- Rows carry authored names and `definition`, read through the read service (SC-001).
- Negative journeys are refused by name, with nothing written (NFR-001):
  - ungranted pack: `GUARD_UNAUTHORISED`;
  - missing `source:` line: `GUARD_FAILED`;
  - guard over its limit: `GUARD_UNAVAILABLE`;
  - a Mission the Events services hold no ledger for (one made before S1b): `MISSION_LEDGER_NOT_FOUND`, and the service still holds no ledger for it afterwards (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). WP07 covers the other cause (storage absent from the checkout) with the same code; do not repeat it here.
- More negative journeys: a forced move across an edge the lifecycle does not declare (for example `accepted -> proposed` on research-inquiry, or `done -> planned` on software-dev) is refused with nothing written (FR-009).
- Terminal means terminal (Operator ruling, 26 Dec 2026, Decision Moment 01MASVE6ABTG14NRCDNFDK1V94): on any pin, a forced `done -> planned`, a forced move out of `canceled` and a forced `canceled -> canceled` are each refused with nothing written. These journeys never flip to an authored edge: no edge leaves a terminal state.
- The S1 escape routes on the pinned Open Packs specimen (Operator rulings "Author them in Open Packs", Decision Moment 01MASTTMMYDYFRQFSMWGHN0QE3, narrowed by 01MASVE6ABTG14NRCDNFDK1V94): the withdrawal from review (`for_review -> in_progress`, event `withdraw`, `authority: operator`, guard `review-ref`) and the reopen from the accepting state (`approved -> planned`, `operator` authority, with a reason). While the pinned foundation lifecycle does not author them, a forced withdrawal and a forced `approved -> planned` are each refused with nothing written. When WP01's pin (or T103's) carries the Open Packs release with #531's two edges, the journey takes each along its authored edge instead, and asserts the edge's authority is reported (FR-019); record which case ran in the history. Do not author the edges in a test fixture to make the journey pass.
- The software-dev journey passes on the foundation lifecycle (NFR-003). It also shows the guarantee review's outcome:
  - a post-acceptance commit is refused at consolidation (FR-024);
  - a hand-off approval (A claims, B implements, B approves) is refused `REVIEW_NOT_INDEPENDENT` (FR-025);
  - a hollow approval is refused `IMPLEMENTATION_MISSING` (FR-025);
  - a fully canceled dependency lane's content carried by an approved lane is refused `CANCELED_REACHABLE_VIA_DEPENDENCY` at consolidation (FR-024; Decision Moment 01MASTTDMKW2N6WMJKJYDT6YP7);
  - **shared lane:** two Work Packages on one lane, one approved and one canceled, where the canceled one committed content that the approved one's reviewed tip reaches and no approved work superseded: consolidation refuses (`Divergence.canceled_content`), the target is unchanged, and the refusal names the canceled Work Package and the path (FR-024; Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV).
  No retired warning or attestation is asserted.
- The specimen matrix shows no refusal before `end`, and its output is recorded in the WP history (FR-011).

## Context & Constraints

Read the Mission's `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/` and `quickstart.md` before you start. The Operator's planning rulings are in `decisions/` (Decision Moments 01MAQ8GM7J4SYNS2RZWYRC04YZ, 01MAQ8GQ5DNTMH7QM6CN9CBEGG, 01MAQ8GS5EB8686Q97H7MN4SK3, 01MAQ8GV65419AA7GFK3SQ01Q4, 01MAQ93ANZXV38N132XNQ5M67K and 01MAQAGA9YH0R5RM8AV8S597AN).

- **Steps and edges:** research R-8 and the asset research (lifecycle and step table).
- **Guard inputs:** `parameters.mission_directory` and `parameters.work_package_id` (Decision Moment 01MAQAGA9YH0R5RM8AV8S597AN).
- **Evidence files:**
  - `<mission dir>/evidence/<wp>.md` with a `source:` line;
  - `<mission dir>/challenges/<wp>/*.review.md` with `stance: opposed`, `verdict: <wanted>` and `evidence-sha256:` matching the current evidence.
- **Out of scope here:**
  - landing through consolidate (S4);
  - non-review activities after the initial state performed without the `review` verb (S1b-β): the review-verb steps may be driven by `move-task` here;
  - reviewer independence for research (Charter #882).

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
- `pyproject.toml`, `uv.lock`, `.kittify/release/shared-package-compatibility.json`, `pins/write-service.source.yaml`, `pins/read-service.source.yaml` (WP05's): the final pins (T103)

## Branch Strategy

- **Strategy**: set by `finalize-tasks`
- **Planning base branch**: `feat/authored-states-and-asset-guards`
- **Merge target branch**: `feat/authored-states-and-asset-guards`, then a PR to `main` (the Operator merges)

Execution worktrees are allocated per computed lane from `lanes.json`. Start with:

```bash
spec-kitty agent action implement WP13 --agent <name> --mission authored-states-and-asset-guards-01MAPJKZ
```

## Subtasks & Detailed Guidance

### Subtask T062 – Research-inquiry acceptance journey

- **Steps**:
  1. In `tests/integration/test_research_inquiry_journey.py`, drive the journey above with the CLI runner in a temp repository, with the real pinned Events services from WP05's harness (`tests/_support/events_services.py`).
  2. Assert after each step: the state read through the read service, `definition` on the rows, and the authored names.
  3. Assert that the Mission's `next` reaches `end`.

### Subtask T063 – Negative journeys

- **Steps**: in the same file, one test per refusal listed above. Assert the code, the guard or Mission named, and that nothing was written (the WP's history length is unchanged: read the served history (`wp_history`) length, or `transitionCount`, which counts transition ids only).
- **Parallel?**: yes.

### Subtask T064 – Software-dev control journey

- **Steps**: in `tests/integration/test_software_dev_control_journey.py`, run software-dev from create through tasks, implement, review and approve on the re-pinned foundation lifecycle. Assert the S1 behaviours still hold, including the guards on approval, and the guarantee-review outcomes listed above (the shared-lane and fully canceled dependency lane refusals included), through public entry points (`move-task`, `consolidate`).
- **Parallel?**: yes.

### Subtask T065 – Run the specimen matrix

- **Steps**:
  1. Run `python -m tests._support.specimen_matrix --json`.
  2. Record the table in the WP history with `add-history`, and paste it into the PR's Tests run section.
  3. If any step is refused before `end`, report it as a deficiency, naming the code. Do not paper over it.

### Subtask T103 – Final pins: Events `v13.0.0` (new; re-plan, 26 Dec 2026)

- **Gate**: Events tags `v13.0.0` (the Operator's act, after Core's rc integration). This is the last step of the sequence `v13.0.0-rc.N` → Core integrates (WP05–WP15) → `v13.0.0` → this subtask. Events never waits on a Core release, so there is no circular dependency: Core's rc feedback can only delay Events' final tag.
- **Steps**:
  1. Move both clients to `>=13,<14` resolving `13.0.0` from core's release index, hash-locked against the release's checksums; update `shared-package-compatibility.json`. The clients and both services stay pinned at the same 13.x version (WP05 T023 step 6).
  2. `spec-kitty service vendor --service write-service --tag v13.0.0` and the same for `read-service`.
  3. Re-run this WP's journeys (T062–T064) and the specimen matrix (T065) on the final pins, and record the results.
  4. If anything in the final differs from the rc in a way Core sees, stop and report; do not adapt silently.

## Test Strategy

- `python -m pytest tests/integration/test_research_inquiry_journey.py tests/integration/test_software_dev_control_journey.py -q`, plus `make test-fast`.

## Risks & Mitigations

- **Specimen drift.** Pin exactly what WP01 pinned.
- **A real refusal** is a finding, not a test to weaken.

## Review Guidance

- The journey runs on the real specimen, through public entry points only.
- The negative journeys write nothing.
- The matrix output is recorded.

- Confirm that the implementer ran `ruff`, `ruff format --check` and `mypy` on the touched files, and that the recorded test counts match.

## Progress & Status

Progress and status live in `status.events.jsonl`, never in this file.

- Record a note: `spec-kitty agent tasks add-history WP13 --note "<what you did>"`
- Mark subtasks: `spec-kitty agent tasks mark-status <Txxx> --status done`
- See status: `spec-kitty agent tasks status --mission authored-states-and-asset-guards-01MAPJKZ`
